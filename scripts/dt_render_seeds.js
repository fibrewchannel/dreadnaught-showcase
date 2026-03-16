//@api-1.0
//
// Dreadnaught Seed Renderer v1.0
// Author: Dreadnaught
//
// Select seed PNG files and render them using embedded metadata.
// Output auto-saves to Draw Things configured folder.
//

// === HELPER FUNCTIONS ===

function base64ToBinary(base64) {
  const chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
  let binary = '';
  let buffer = 0;
  let accumulatedBits = 0;
  for (let i = 0; i < base64.length; i++) {
    const char = base64.charAt(i);
    if (char === '=') break;
    const value = chars.indexOf(char);
    if (value === -1) continue;
    buffer = (buffer << 6) | value;
    accumulatedBits += 6;
    while (accumulatedBits >= 8) {
      accumulatedBits -= 8;
      binary += String.fromCharCode((buffer >> accumulatedBits) & 0xFF);
    }
  }
  return binary;
}

function extractSeedMetadata(base64Data) {
  /**
   * Extract prompt and config from EXIF UserComment.
   * Our seeds embed JSON with: c (prompt), uc (neg prompt), v2 (full config)
   */
  try {
    // Validate input
    if (!base64Data || base64Data.length < 100) {
      console.log("  ERROR: Empty or too short base64 data");
      return null;
    }

    // First, try ImageMetadata API for EXIF access
    const imgMeta = new ImageMetadata(base64Data);
    console.log("  ImageMetadata keys: " + Object.keys(imgMeta).join(", "));

    // Try various possible EXIF property names
    let exifJson = null;
    if (imgMeta.exif) {
      console.log("  Found imgMeta.exif");
      if (typeof imgMeta.exif === 'string') {
        exifJson = imgMeta.exif;
      } else if (imgMeta.exif.userComment) {
        exifJson = imgMeta.exif.userComment;
      } else if (imgMeta.exif.UserComment) {
        exifJson = imgMeta.exif.UserComment;
      } else {
        console.log("  exif object keys: " + Object.keys(imgMeta.exif).join(", "));
      }
    }
    if (!exifJson && imgMeta.userComment) {
      console.log("  Found imgMeta.userComment");
      exifJson = imgMeta.userComment;
    }
    if (!exifJson && imgMeta.UserComment) {
      console.log("  Found imgMeta.UserComment");
      exifJson = imgMeta.UserComment;
    }
    if (!exifJson && imgMeta.comment) {
      console.log("  Found imgMeta.comment");
      exifJson = imgMeta.comment;
    }
    if (!exifJson && imgMeta.metadata) {
      console.log("  Found imgMeta.metadata: " + JSON.stringify(imgMeta.metadata).substring(0, 200));
    }

    // If we got EXIF JSON directly, parse it
    if (exifJson) {
      console.log("  Got EXIF JSON directly, length: " + exifJson.length);
      let parsed;
      if (typeof exifJson === 'string') {
        // Find the JSON object in the string
        const jsonStart = exifJson.indexOf('{"c":');
        if (jsonStart !== -1) {
          exifJson = exifJson.substring(jsonStart);
        }
        parsed = JSON.parse(exifJson);
      } else {
        parsed = exifJson;
      }
      return {
        prompt: parsed.c || "",
        negativePrompt: parsed.uc || "",
        config: parsed.v2 || null,
        model: parsed.model || null,
        seed: parsed.seed || null,
        steps: parsed.steps || null,
        scale: parsed.scale || null
      };
    }

    console.log("  No EXIF via ImageMetadata, trying binary parse...");

    // Fallback: Handle both data URI format and raw base64
    let b64 = base64Data;
    if (base64Data.indexOf(',') !== -1) {
      b64 = base64Data.split(',')[1];
    }

    console.log("  Base64 length: " + b64.length);
    const binary = base64ToBinary(b64);
    console.log("  Binary length: " + binary.length);

    // Find JSON starting with {"c": - need to match balanced braces
    const startIdx = binary.indexOf('{"c":');
    if (startIdx === -1) {
      // Try alternate marker
      const altIdx = binary.indexOf('"c":');
      console.log("  No JSON marker found. Alt marker at: " + altIdx);
      return null;
    }
    console.log("  JSON marker found at index: " + startIdx);

    // Extract JSON by counting braces, but skip braces inside quoted strings
    let depth = 0;
    let endIdx = startIdx;
    let inString = false;
    let escape = false;

    for (let i = startIdx; i < binary.length && i < startIdx + 15000; i++) {
      const ch = binary.charAt(i);

      if (escape) {
        escape = false;
        continue;
      }

      if (ch === '\\') {
        escape = true;
        continue;
      }

      if (ch === '"') {
        inString = !inString;
        continue;
      }

      // Only count braces outside of strings
      if (!inString) {
        if (ch === '{') depth++;
        else if (ch === '}') {
          depth--;
          if (depth === 0) {
            endIdx = i + 1;
            break;
          }
        }
      }
    }

    if (endIdx <= startIdx) {
      console.log("  Could not find complete JSON (depth=" + depth + ", inString=" + inString + ")");
      return null;
    }

    const rawJson = binary.substring(startIdx, endIdx);
    console.log("  Raw JSON length: " + rawJson.length);

    // Sanitize JSON: escape literal control characters inside strings
    // JSON spec doesn't allow literal newlines/tabs inside strings - they must be escaped
    let jsonString = '';
    let inStr = false;
    let esc = false;
    for (let j = 0; j < rawJson.length; j++) {
      const ch = rawJson.charAt(j);
      const code = rawJson.charCodeAt(j);

      if (esc) {
        jsonString += ch;
        esc = false;
        continue;
      }

      if (ch === '\\' && inStr) {
        jsonString += ch;
        esc = true;
        continue;
      }

      if (ch === '"') {
        inStr = !inStr;
        jsonString += ch;
        continue;
      }

      // Inside a string, escape problematic control characters
      if (inStr && code < 32) {
        if (code === 10) {
          jsonString += '\\n';  // newline -> \n
        } else if (code === 13) {
          jsonString += '\\r';  // carriage return -> \r
        } else if (code === 9) {
          jsonString += '\\t';  // tab -> \t
        } else {
          // Other control chars - use unicode escape
          jsonString += '\\u' + ('0000' + code.toString(16)).slice(-4);
        }
        continue;
      }

      jsonString += ch;
    }

    console.log("  Sanitized JSON length: " + jsonString.length);
    console.log("  JSON start: " + jsonString.substring(0, 120));
    console.log("  JSON end: " + jsonString.substring(jsonString.length - 80));

    // Try to parse
    let parsed;
    try {
      parsed = JSON.parse(jsonString);
    } catch (parseErr) {
      console.log("  Parse error: " + parseErr);
      // Show context around any remaining issues
      const errMatch = parseErr.toString().match(/position (\d+)/i);
      if (errMatch) {
        const pos = parseInt(errMatch[1]);
        console.log("  Context at error: ..." + jsonString.substring(pos - 30, pos + 30) + "...");
      }
      throw parseErr;
    }

    return {
      prompt: parsed.c || "",
      negativePrompt: parsed.uc || "",
      config: parsed.v2 || null,
      model: parsed.model || null,
      seed: parsed.seed || null,
      steps: parsed.steps || null,
      scale: parsed.scale || null
    };
  } catch (e) {
    console.log("  Failed to parse metadata: " + e);
  }

  return null;
}

// === MAIN WORKFLOW ===

const version = "1.0";

// Debug: Check filesystem API availability
console.log("=== FILESYSTEM DEBUG ===");
console.log("typeof filesystem: " + typeof filesystem);
if (typeof filesystem !== 'undefined') {
  console.log("filesystem keys: " + Object.keys(filesystem).join(", "));
  if (filesystem.pictures) {
    console.log("filesystem.pictures: " + JSON.stringify(filesystem.pictures));
  }
  if (typeof filesystem.readEntries === 'function') {
    console.log("readEntries is available");
  } else {
    console.log("readEntries NOT available");
  }
  // Check for other read methods
  if (typeof filesystem.readFile === 'function') {
    console.log("readFile is available");
  }
  if (typeof filesystem.read === 'function') {
    console.log("read is available");
  }
  if (typeof filesystem.load === 'function') {
    console.log("load is available");
  }
} else {
  console.log("filesystem is UNDEFINED");
}

// Check pipeline for image loading
console.log("=== PIPELINE DEBUG ===");
if (typeof pipeline !== 'undefined') {
  console.log("pipeline keys: " + Object.keys(pipeline).join(", "));
}

// Check canvas for image loading
console.log("=== CANVAS DEBUG ===");
if (typeof canvas !== 'undefined') {
  console.log("canvas keys: " + Object.keys(canvas).join(", "));
  if (canvas.loadImage) console.log("canvas.loadImage available");
  if (canvas.load) console.log("canvas.load available");
}

// Check for global image loading functions
console.log("=== GLOBAL FUNCTIONS ===");
if (typeof loadImage === 'function') console.log("loadImage available");
if (typeof readImage === 'function') console.log("readImage available");
if (typeof openImage === 'function') console.log("openImage available");
if (typeof loadFile === 'function') console.log("loadFile available");

console.log("========================");

// Get Draw Things documents folder (Pictures is a symlink that doesn't work)
const dtDocsPath = (typeof filesystem !== 'undefined' && filesystem.pictures && filesystem.pictures.path)
  ? filesystem.pictures.path.replace('/Pictures', '/Documents')
  : "";

console.log("dtDocsPath resolved to: '" + dtDocsPath + "'");

// File selection dialog - use imageField to get base64 data directly
const userInput = requestFromUser(
  `Dreadnaught Seed Renderer ${version}`,
  "Render Seeds",
  function () {
    return [
      this.section(
        "Select Seed Files",
        "Select PNG seed files with embedded metadata.\nNavigate to your seeds folder and select images.",
        [
          this.imageField("Select seed PNG files", true),  // true = multiple selection
        ]
      ),
      this.section(
        "Options",
        "",
        [
          this.switch(true, "Clear canvas between renders"),
          this.switch(true, "Use embedded model (if available)"),
          this.switch(false, "Dry run (show info only)"),
        ]
      ),
      this.section(
        "Cooldown",
        "Seconds to wait between renders (helps with heat/memory)",
        [
          this.slider(60, this.slider.fractional(0), 0, 300, "seconds"),
        ]
      )
    ];
  }
);

// imageField returns array of base64 strings directly
const imgFilesRaw = userInput[0][0];
const clearBetween = userInput[1][0];
const useEmbeddedModel = userInput[1][1];
const dryRun = userInput[1][2];
const cooldownSeconds = userInput[2][0];

// Convert to our expected format
let imgFiles = [];
if (imgFilesRaw && imgFilesRaw.length > 0) {
  console.log("Received " + imgFilesRaw.length + " files from imageField");
  for (let i = 0; i < imgFilesRaw.length; i++) {
    const base64Data = imgFilesRaw[i];
    imgFiles.push({ path: "seed_" + (i + 1) + ".png", data: base64Data });
    console.log("  File " + (i + 1) + ": base64 length " + base64Data.length);
  }
} else {
  console.log("No files selected")
}

// Delay function (busy wait)
function sleep(seconds) {
  if (seconds <= 0) return;
  const start = Date.now();
  const ms = seconds * 1000;
  while (Date.now() - start < ms) {
    // tick
  }
}

if (imgFiles.length === 0) {
  requestFromUser(
    `Dreadnaught Seed Renderer ${version}`,
    "Exit",
    function () {
      return [
        this.section("No files selected", "Please select PNG seed files to render.", [])
      ];
    }
  );
} else {
  // Get current configuration as baseline
  const baseConfig = pipeline.configuration;
  const startTime = Date.now();
  let successCount = 0;
  let errorCount = 0;

  console.log(`Starting render of ${imgFiles.length} seed file(s)...`);

  for (var i = 0; i < imgFiles.length; i++) {
    const fileInfo = imgFiles[i];
    const base64Data = fileInfo.data;
    const meta = extractSeedMetadata(base64Data);

    // Get image dimensions
    const imgMeta = new ImageMetadata(base64Data);

    console.log(`\n[${i + 1}/${imgFiles.length}] Processing: ${fileInfo.path}`);

    if (!meta) {
      console.log("  ERROR: Could not extract metadata from this file");
      errorCount++;
      continue;
    }

    console.log(`  Prompt: ${meta.prompt.substring(0, 80)}...`);
    console.log(`  Model: ${meta.model || 'using current'}`);
    console.log(`  Size: ${imgMeta.width}x${imgMeta.height}`);

    if (dryRun) {
      console.log("  [DRY RUN] Would render this seed");
      successCount++;
      continue;
    }

    // Clear canvas if option enabled
    if (clearBetween) {
      canvas.clear();
    }

    // Build configuration from embedded data
    const config = Object.assign({}, baseConfig);

    if (meta.config) {
      // Apply embedded v2 config
      const v2 = meta.config;
      if (v2.width) config.width = v2.width;
      if (v2.height) config.height = v2.height;
      if (v2.steps) config.steps = v2.steps;
      if (v2.guidanceScale) config.guidanceScale = v2.guidanceScale;
      if (v2.seed !== undefined) config.seed = v2.seed;
      if (v2.sampler !== undefined) config.sampler = v2.sampler;
      if (v2.strength !== undefined) config.strength = v2.strength;
      if (v2.shift !== undefined) config.shift = v2.shift;
      if (v2.clipSkip !== undefined) config.clipSkip = v2.clipSkip;
      // Force single image per seed (ignore Draw Things batch settings)
      config.batchCount = 1;
      config.batchSize = 1;
      // Force full generation (not img2img)
      config.strength = 1.0;
      if (v2.seedMode !== undefined) config.seedMode = v2.seedMode;
      if (v2.resolutionDependentShift !== undefined) config.resolutionDependentShift = v2.resolutionDependentShift;
      if (v2.t5TextEncoder !== undefined) config.t5TextEncoder = v2.t5TextEncoder;
    } else {
      // Fallback to top-level metadata
      config.width = imgMeta.width;
      config.height = imgMeta.height;
      if (meta.steps) config.steps = meta.steps;
      if (meta.scale) config.guidanceScale = meta.scale;
      if (meta.seed) config.seed = meta.seed;
      // Force single image per seed
      config.batchCount = 1;
      config.batchSize = 1;
      // Force full generation (not img2img)
      config.strength = 1.0;
    }

    // Apply model override if requested
    if (useEmbeddedModel && meta.model) {
      config.model = meta.model;
    }

    // Update canvas size
    canvas.updateCanvasSize(config);

    // Calculate remaining time
    const elapsed = Date.now() - startTime;
    const avgTime = elapsed / (i + 1);
    const remaining = Math.floor(avgTime * (imgFiles.length - i - 1) / 1000);
    const mins = Math.floor(remaining / 60);
    const secs = remaining % 60;

    console.log(`  Rendering... (est. ${mins}:${secs < 10 ? '0' : ''}${secs} remaining)`);

    // Run generation
    try {
      pipeline.run({
        configuration: config,
        prompt: meta.prompt,
        negativePrompt: meta.negativePrompt || null
      });
      successCount++;
      console.log("  Done!");

      // Cooldown between renders (skip after last one)
      if (cooldownSeconds > 0 && i < imgFiles.length - 1) {
        console.log(`  Cooling down ${cooldownSeconds}s...`);
        sleep(cooldownSeconds);
      }
    } catch (e) {
      console.log("  ERROR: " + e);
      errorCount++;
    }
  }

  // Summary
  const totalTime = Math.floor((Date.now() - startTime) / 1000);
  const totalMins = Math.floor(totalTime / 60);
  const totalSecs = totalTime % 60;

  console.log(`\n=== COMPLETE ===`);
  console.log(`Rendered: ${successCount}/${imgFiles.length}`);
  console.log(`Errors: ${errorCount}`);
  console.log(`Total time: ${totalMins}:${totalSecs < 10 ? '0' : ''}${totalSecs}`);

  requestFromUser(
    `Dreadnaught Seed Renderer ${version}`,
    "Exit",
    function () {
      return [
        this.section(
          "Rendering Complete",
          `Successfully rendered ${successCount} of ${imgFiles.length} seeds.\n` +
          `Errors: ${errorCount}\n` +
          `Total time: ${totalMins}:${totalSecs < 10 ? '0' : ''}${totalSecs}`,
          []
        ),
        this.textField(
          "Output saved to your configured Draw Things output folder.",
          "",
          true,
          60
        )
      ];
    }
  );
}
