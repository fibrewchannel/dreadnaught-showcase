---
aliases: []
tags: []
---
# Precedence Hierarchy

```mermaid
flowchart BT
    Base[config.json] --> Model[Model Prefs]
    Model --> Prompt[Prompt Template]
    Prompt --> CLI[CLI Args]
    CLI --> Final[Final Value]
```

**Order**: CLI > Prompt > Model > Config (CLI always wins)

---

# Quick Reference: CLI Commands

```bash
# Standard run - calls Draw Things API
cd ~/dreadnaught/dreadnaught_refactor && ../venv/bin/python refactored_main.py

# Dry run - shows plan, no API calls, no files
../venv/bin/python refactored_main.py --dry-run

# Seed mode - generates PNGs with EXIF metadata, no API calls
../venv/bin/python refactored_main.py --seed-mode

# Export prompts - writes JSONL file with prompt/negative, no API
../venv/bin/python refactored_main.py --export-prompts

# Single model (no sweep)
../venv/bin/python refactored_main.py --no-sweep

# Specific model
../venv/bin/python refactored_main.py --model-name flux_1_dev_q5p.ckpt

# Multiple passes
../venv/bin/python refactored_main.py --num-runs 3

# Show what precedence system is doing
../venv/bin/python refactored_main.py --show-precedence
```

---

# 1. Entry Point & Initialization

**File**: `refactored_main.py`

```
main()
├── parse_arguments()           # CLI args parsed
├── validate_environment()      # Check PIL, etc.
├── ConfigManager()             # Load config.json
├── ModelManager()              # Load preferred_model_configs_v2.py
├── PromptManager()             # Load go_prompts.py
├── apply_cli_overrides()       # CLI args → precedence system
├── check_api_connectivity()    # Skip if dry-run/seed-mode/export
├── GenerationPlanner()         # Determine prompts × models × passes
└── GenerationPipeline()        # Execute the batch
```

---

# 2. Configuration Precedence (Lowest → Highest)

**File**: `core/configuration_precedence.py`

```
1. BASE_CONFIG       ← config.json defaults
2. MODEL_PREFERENCE  ← preferred_model_configs_v2.py per-model settings
3. PROMPT_TEMPLATE   ← go_prompts.py per-prompt overrides (aspect, size, etc.)
4. CLI_ARGUMENT      ← Command line flags (always wins)
```

**Tracked Settings**: `aspect`, `size`, `seed`, `batch_size`, `num_runs`, `negative_prompt`, `strength`

**Example**: If `config.json` says `aspect: square`, but prompt says `aspect: landscape`, and CLI says `--aspect portrait`, the result is **portrait**.

---

# 3. Prompt Selection

**File**: `core/prompt_manager.py`

## Default Behavior
1. Load all prompts from `rsrc/go_prompts.py`
2. Filter to only `active: true` prompts
3. Apply NSFW filter based on `--nsfw-mode` (default: "both")

## Override Behaviors
- **egOverride**: If `runtime.eg_override: true` in config AND a prompt has `egOverride: true`, ONLY that prompt runs. (Config uses `eg_override`, prompt uses `egOverride`.)
- **Specific keys**: Can pass specific prompt keys programmatically

## Prompt Structure

```python
{
    "prompt_key": {
        "active": true,                    # Must be true to run
        "subject": "...",                  # Main subject text
        "action": "...",                   # Action/pose
        "environment": "...",              # Setting/background
        "medium": "...",                   # Art style
        "lighting": "...",                 # Lighting description
        "camera": "{camera}",              # Can contain {placeholders}
        "mood": "...",
        "color": "...",
        "quality": "...",

        # Optional overrides
        "aspect": "landscape",             # Override canvas aspect
        "size": "lg",                      # Override canvas size
        "modelOverride": "flux_1_dev.ckpt", # Force specific model
        "modelOverrideCount": 3,           # Run N times with that model
        "negPromptOverride": "...",        # Override negative prompt
        "negativeStyle": "photoreal",      # Which negative prompt style

        # Test modes
        "testCFGmin": 3.0,                 # CFG sweep test
        "testCFGmax": 8.0,
        "testCFGsteps": 10,
        "testSTEPSmin": 15,                # Steps sweep test
        "testSTEPSmax": 50,
        "testSTEPSsteps": 8,
    }
}
```

---

# 4. Model Selection

**File**: `core/model_manager.py`

## Default Behavior (`sweep_models: true` in config.json)
1. Load all models from `rsrc/preferred_model_configs_v2.py`
2. Filter out models with `active: False`
3. Run each prompt against ALL active models

## Override Behaviors
- **`--no-sweep`**: Use only the FIRST model in the list
- **`--model-name X`**: Use only model X
- **`modelOverride` in prompt**: Force that model for that prompt
- **`modelOverrideCount`**: Repeat that model N times

## Model Config Structure

```python
preferred_model_configs_v2 = {
    "flux_1_dev_q5p.ckpt": {
        "active": True,                    # Set False to disable
        "steps": 36,
        "guidanceScale": 6.5,
        "sampler": "Euler A Trailing",
        "shift": 1.0,
        "clipSkip": 2,
        "strength": 1.0,
        "preferred_aspect": "square",
        "preferred_size": "lg",
        "max_resolution": 1024,            # Constraint for this model
        "insane": {                        # "Ultimate insanity" mode overrides
            "steps": 38,
            "guidanceScale": 7.2,
            "chaos_phrase_injection": True
        }
    }
}
```

---

# 5. Placeholder Resolution (Injection System)

**File**: `core/injection_resolver.py`

## Resolution Priority
1. **Context overrides** - passed directly
2. **Special handlers** - `{this_band}` → calls `build_band_description()`
3. **Generic prompt sets** - `{starwars_action}`, `{scp_subject}`, `{doolittle_environment}` → pick from `prompt_sets[...]`
4. **Simple variables** - `{camera}` → picks from `tag_to_array["camera"]`

## Coherent Selections
When `runtime.X_coherent: true`, selections from a prompt set are cached per-prompt so related placeholders get coherent values:
- `{king_subject}`, `{king_action}` → both from same "king" entry
- `{scp_subject}`, `{scp_action}` → both from same "scp" entry
- `{doolittle_subject}`, `{doolittle_environment}` → both from same "doolittle" entry
- Controlled by: `scp_coherent`, `ff_coherent`, `king_coherent` in config

## Data Sources
- `rsrc/dt_vars.py`:
  - `tag_to_array` - simple variable lists
  - `prompt_sets` - structured prompt sets with multiple fields
  - `negative_prompts` - style-based negative prompts

---

# 6. Generation Pipeline

**File**: `core/generation_pipeline.py`

## Execution Flow

```
GenerationPipeline.run_generation_batch()
├── For each pass (1..num_runs):
│   ├── For each prompt:
│   │   ├── For each model:
│   │   │   ├── assemble_prompt()           # Resolve all {placeholders}
│   │   │   ├── apply_prompt_overrides()    # aspect/size from prompt
│   │   │   ├── prepare_generation_config() # Model-specific params
│   │   │   ├── apply_chaos() [if enabled]  # Random mutations
│   │   │   ├── build_payload()             # Final API payload
│   │   │   └── EXECUTE:
│   │   │       ├── export_prompts? → write JSONL
│   │   │       ├── seed_mode? → write PNG with EXIF
│   │   │       ├── dry_run? → simulate
│   │   │       └── else → call API
│   │   │   └── process_response()          # Save images
│   │   │   └── generation_delay            # Pause between gens
│   └── batch_delay                         # Pause between passes
```

## Execution Modes

| Mode | Flag | API Call | Files Created |
|------|------|----------|---------------|
| Normal | (none) | Yes | Generated images |
| Dry Run | `--dry-run` | No | None |
| Export | `--export-prompts` | No | JSONL with prompts |
| Seed | `--seed-mode` | No | PNGs with EXIF metadata |

---

# 7. Chaos Engine

**File**: `core/chaos_engine.py`

## Activation
- `runtime.chaos_level > 0` in config.json
- `ultimateInsanity: true` in a prompt

## What It Does
1. **Parameter Mutation** (30% chance each):
   - Steps: ±20% within bounds (15-80)
   - Guidance Scale: ±20% within bounds (1.0-15.0)
   - Shift: ±20% within bounds (0.1-8.0)

2. **Phrase Injection** (10% chance):
   - Injects random phrase from `chaosPhrases` into prompt

3. **Extreme Mode** (`ultimateInsanity`):
   - 70% mutation probability
   - 50% parameter variance
   - 30% phrase injection rate
   - Can completely randomize parameters

## Current Issues (for Future re-engineering)
- Mutations applied AFTER model-specific config, can override careful tuning
- No per-model mutation bounds
- Phrase injection can break carefully crafted prompts
- No undo/preview capability

---

# 8. Output Modes

## Normal Mode
- Calls Draw Things API
- Saves generated images to `output/` directory
- Filename includes prompt key, model, seed

## Seed Mode (`--seed-mode`)
- Creates 64x64 placeholder PNGs
- Writes full Draw Things EXIF metadata
- Output: `~/Vaults/flatline-codex/_images/seeds/`
- Files can be loaded into Draw Things to restore all settings

## Export Mode (`--export-prompts`)
- Writes JSONL to `output/prompt_exports.jsonl`
- Each line: `{"prompt_key": "...", "model": "...", "prompt": "...", "negative_prompt": "..."}`

## Prompt File Export Mode
- Triggered with `--export-prompts --export-format prompt-file`
- Writes a clean delimited text file to `output/dreadnaught_prompt_file.txt`
- Each run can overwrite the file with `--overwrite-export-file`
- Web UI prompt-file runs add `--ignore-test-modes` so CFG/STEPS test branches do not collapse the export into one repeated test prompt
- Output mirrors the currently active prompt/model pool and stays useful as a random prompt bucket
- Intended downstream use: Raycast can pick one random prompt entry and paste it into the frontmost app

---

# 9. Key Config Files

| File | Purpose |
|------|---------|
| `config.json` | Base defaults, API settings, runtime flags |
| `rsrc/go_prompts.py` | Prompt definitions (sample showcase prompts) |
| `rsrc/preferred_model_configs_v2.py` | Model-specific parameters (sample showcase models) |
| `rsrc/dt_vars.py` | Variable lists, prompt sets, negative prompts |

---

# 10. Test Modes

## CFG Test Mode
If prompt has `testCFGmin`, `testCFGmax`, `testCFGsteps`:
- Generates N images at evenly-spaced CFG values
- Uses locked seed if `testCFGseed` provided
- Useful for finding optimal guidance scale

## Steps Test Mode
If prompt has `testSTEPSmin`, `testSTEPSmax`, `testSTEPSsteps`:
- Generates N images at evenly-spaced step counts
- Uses locked seed if `testSTEPSseed` provided
- Useful for finding optimal step count

---

# 11. Web UI

**File**: `webui/app.py`, `run_webui.py`

```bash
# Launch
cd ~/dreadnaught/dreadnaught_refactor
../venv/bin/python run_webui.py
# Open http://127.0.0.1:5001
```

## Features
- **Category Browser**: Prompts organized by prefix (book, goth, pinup, etc.)
- **Prompt Editor**: Edit all 14 fields per prompt
- **Model Panel**: Toggle models active/inactive
- **Generate Seeds**: One-click generation button
- **Write Prompt File**: One-click prompt export to the canonical snippet file
- **Write Prompt File (All Prompts)**: Export the full prompt library without changing saved active-prompt state
- **Write Prompt File (All Prompts, 1 Model Each)**: Same full-library export, but with model sweep disabled to keep the bucket smaller
- **Placeholders Modal**: Quick reference for `{placeholder}` values
- **Active Prompts Dropdown**: Quick jump to currently active prompts

## API Endpoints

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/categories` | GET | List all category names |
| `/api/category/<name>` | GET | Prompts in category |
| `/api/prompt/<key>` | GET | Full prompt details |
| `/api/prompt/<key>/save-all` | POST | Save all fields |
| `/api/prompt/<key>/toggle` | POST | Toggle active status |
| `/api/models` | GET | All models with status |
| `/api/model/<name>/toggle` | POST | Toggle model active |
| `/api/stats` | GET | Counts of active prompts/models |
| `/api/generate` | POST | Run seed generation |
| `/api/generate-prompt-file` | POST | Write prompt file instead of seed stubs |
| `/api/generate-prompt-file-all` | POST | Write prompt file from all prompts without altering active state |
| `/api/generate-prompt-file-all-single-model` | POST | Write prompt file from all prompts with a single-model pass |
| `/api/active-prompts` | GET | List active prompts |

---

# 12. State Overlay System

**File**: `webui/state.json`

## Problem Solved
UI changes need persistence without modifying source Python files (`go_prompts.py`).

## Solution
- Changes saved to `webui/state.json` as JSON overlay
- On load: base prompts merged with state overrides
- Source files remain untouched (clean git history)

## How It Works

```python
# In webui/app.py
def load_prompts():
    from rsrc.go_prompts import go_prompts
    state = _load_state()
    for key, overrides in state.get("prompts", {}).items():
        if key in go_prompts:
            go_prompts[key].update(overrides)
    return go_prompts

# In core/prompt_manager.py
def _load_prompts():
    # Also applies state.json overlays
    state_file = Path(__file__).parent.parent / "webui" / "state.json"
    if state_file.exists():
        state = json.loads(state_file.read_text())
        for key, overrides in state.get("prompts", {}).items():
            if key in raw_prompts:
                raw_prompts[key].update(overrides)
```

---

# 13. Draw Things Seed Renderer

**File**: `scripts/dt_render_seeds.js`

## Purpose
Render seed files in Draw Things using embedded metadata.

## Usage
1. Open Draw Things
2. Scripts menu → Load `dt_render_seeds.js`
3. Select seed PNGs via file picker
4. Configure options → Click "Render Seeds"

## Options
- **Clear canvas between renders**: Reset between each generation
- **Use embedded model**: Apply model from seed metadata
- **Cooldown (0-300s)**: Delay between renders (heat/memory management)
- **Dry run**: Preview metadata without rendering

## How It Works

```javascript
// Extract metadata from EXIF
const meta = extractSeedMetadata(base64Data);
// meta = { prompt, negativePrompt, config (v2 object), model, seed, steps, scale }

// Apply config
config.width = meta.config.width;
config.height = meta.config.height;
// ...

// Render
pipeline.run({
  configuration: config,
  prompt: meta.prompt,
  negativePrompt: meta.negativePrompt
});
```

## Metadata Format
Seeds contain JSON in EXIF UserComment:

```json
{
  "c": "prompt text",
  "uc": "negative prompt",
  "model": "flux_1_dev_q5p.ckpt",
  "seed": 123456789,
  "v2": {
    "width": 1024,
    "height": 1024,
    "steps": 28,
    "guidanceScale": 6.5,
    "sampler": 12,
    ...
  }
}
```

---

# 14. Model-Aware Prompt Assembly

**File**: `core/prompt_manager.py`

## Problem
Different models expect different prompt styles:
- **SDXL/Flux**: Tag-based, comma-separated
- **Qwen/HiDream**: Natural language, flowing prose

## Solution
Add `"natural_language": true` to model config:

```python
# rsrc/preferred_model_configs_v2.py
"qwen_image_1.0_q6p.ckpt": {
    "active": True,
    "natural_language": True,  # ← key flag
    "steps": 30,
    ...
}
```

## Assembly Modes

**Tag-based** (`natural_language: false` or absent):

```
subject, action, environment, medium, lighting, camera, mood, color, quality
```

**Natural language** (`natural_language: true`):

```
Subject performing action in environment. Medium style with lighting.
Camera angle. Mood atmosphere. Color palette. Quality descriptors.
```

## Implementation

```python
def assemble_prompt(self, template, model_config):
    if model_config.get("natural_language", False):
        return self._assemble_natural_language(template)
    else:
        return self._assemble_tag_based(template)
```

---

# 15. Graceful Error Handling

## Model Override Fallback
If a prompt specifies `modelOverride` for an inactive model:
- **Before**: Fatal error, generation stops
- **Now**: Warning logged, falls through to normal model selection

```python
if not self.model_manager.validate_model_override(model_override):
    logger.warning(f"Model override '{model_override}' not in active models - using normal selection")
    # Falls through to sweep/default behavior
```

---

# 16. Future Re-Engineering Targets

## Chaos Engine
- [ ] Per-model chaos bounds
- [ ] Preview mode before applying
- [ ] Mutation history/undo
- [ ] Separate "creative randomness" from "parameter chaos"

## Prompt System
- [ ] Simplify field structure (9 fields → 3-4?)
- [ ] Better model-style mapping
- [ ] Validation on load

## Configuration
- [ ] Merge model configs into single source
- [ ] Remove redundant precedence layers
- [ ] Schema validation

## General
- [x] ~~Remove numpy dependency~~ (now optional)
- [ ] Better error messages for missing variables
- [ ] Progress bar for long runs
- [ ] Web UI batch operations (select multiple prompts)
