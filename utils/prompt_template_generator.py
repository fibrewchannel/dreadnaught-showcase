"""
Prompt Template Generator - Creates go_prompts templates with model-aware fallbacks.
"""

from typing import Dict, Optional, Tuple

# Model/style fallback skeletons. These are "starter bones" for quick authoring.
MODEL_FALLBACK_PROFILES = {
    "default": {
        "negativeStyle": "photoreal",
        "subject": "A {person}",
        "action": "standing naturally",
        "environment": "in a cinematic environment",
        "medium": "{medium}",
        "lighting": "soft cinematic key light",
        "camera": "35mm lens, medium shot",
        "mood": "focused and grounded",
        "color": "balanced cinematic tones",
        "quality": "{quality}",
    },
    "sdxl": {
        "negativeStyle": "photoreal",
        "subject": "A {person} with clear facial detail",
        "action": "performing a dynamic action pose",
        "environment": "in a richly detailed scene with depth",
        "medium": "cinematic digital illustration, high fidelity",
        "lighting": "volumetric cinematic lighting, soft rim light",
        "camera": "35mm lens, subject-centered composition",
        "mood": "dramatic, polished, intentional",
        "color": "rich contrast, controlled highlight rolloff",
        "quality": "ultra-detailed, clean anatomy, coherent background",
    },
    "dreamshaper": {
        "negativeStyle": "photoreal",
        "subject": "A {person} with expressive features",
        "action": "caught mid-motion",
        "environment": "in a stylized but believable environment",
        "medium": "DreamShaper style digital art, painterly realism",
        "lighting": "high-contrast cinematic lighting",
        "camera": "50mm lens, low-angle perspective",
        "mood": "energetic, cinematic, bold",
        "color": "vibrant palette with controlled shadows",
        "quality": "high detail, sharp focal subject, clean lines",
    },
    "realistic_vision": {
        "negativeStyle": "photoreal",
        "subject": "A realistic portrait of {person}",
        "action": "making subtle natural movement",
        "environment": "in a real-world location with depth",
        "medium": "photorealistic portrait photography style",
        "lighting": "natural soft light, skin-accurate highlights",
        "camera": "85mm lens, shallow depth of field",
        "mood": "calm, authentic, human",
        "color": "natural skin tones and neutral contrast",
        "quality": "photoreal detail, sharp eyes, realistic texture",
    },
    "sd2": {
        "negativeStyle": "photoreal",
        "subject": "A {person}",
        "action": "in a clear focused pose",
        "environment": "in a readable environment",
        "medium": "digital art with realistic grounding",
        "lighting": "clear directional light",
        "camera": "50mm lens, balanced framing",
        "mood": "intentional and focused",
        "color": "clean, controlled palette",
        "quality": "high detail, coherent composition",
    },
    "anime": {
        "negativeStyle": "anime",
        "subject": "An anime character {person}",
        "action": "in a dynamic anime action pose",
        "environment": "in a stylized anime setting",
        "medium": "anime key visual illustration",
        "lighting": "cel-shaded dramatic lighting",
        "camera": "dynamic perspective shot",
        "mood": "heroic and high-energy",
        "color": "saturated anime palette",
        "quality": "clean line art, crisp shading, high detail",
    },
    "pony": {
        "negativeStyle": "artistic",
        "subject": "A stylized character portrait of {person}",
        "action": "posing confidently",
        "environment": "simple stylized background",
        "medium": "stylized character art",
        "lighting": "soft even lighting",
        "camera": "portrait framing",
        "mood": "playful and expressive",
        "color": "bright stylized colors",
        "quality": "clean character focus, polished finish",
    },
    "flux": {
        "negativeStyle": "photoreal",
        "subject": "A highly detailed scene featuring {person}",
        "action": "captured at a decisive moment",
        "environment": "in a complex layered environment",
        "medium": "high-fidelity digital realism",
        "lighting": "cinematic global illumination",
        "camera": "cinematic framing with depth and context",
        "mood": "confident, modern, premium",
        "color": "deep tonal range with vivid accents",
        "quality": "coherent composition, high detail, realistic textures",
    },
    "hidream": {
        "negativeStyle": "artistic",
        "subject": "A vivid dreamlike depiction of {person}",
        "action": "moving through a surreal moment",
        "environment": "in an impossible but coherent dreamscape",
        "medium": "concept art with dream logic",
        "lighting": "ethereal mixed-source lighting",
        "camera": "wide cinematic perspective",
        "mood": "mysterious, introspective, surreal",
        "color": "iridescent and cinematic",
        "quality": "high detail, clear subject hierarchy",
    },
    "qwen": {
        "negativeStyle": "photoreal",
        "subject": "A detailed scene centered on {person}",
        "action": "interacting naturally with the scene",
        "environment": "in a realistic context with story cues",
        "medium": "cinematic illustration",
        "lighting": "motivated key and fill lighting",
        "camera": "story-focused composition",
        "mood": "narrative, thoughtful, grounded",
        "color": "natural palette with selective emphasis",
        "quality": "consistent anatomy, coherent details, refined finish",
    },
    "pixart": {
        "negativeStyle": "artistic",
        "subject": "A bold stylized subject {person}",
        "action": "in motion with clean silhouette",
        "environment": "graphic-forward stylized backdrop",
        "medium": "digital concept illustration",
        "lighting": "graphic high-impact lighting",
        "camera": "strong composition with clear focal hierarchy",
        "mood": "bold, modern, expressive",
        "color": "high-contrast stylized color blocks",
        "quality": "clean edges, coherent forms, visual clarity",
    },
}

# Style-to-profile mapping and keyword overrides for specific model families.
STYLE_TO_PROFILE_MAP = {
    "sdxl": "sdxl",
    "sd15": "dreamshaper",
    "sd1x": "dreamshaper",
    "sd2": "sd2",
    "anime": "anime",
    "pony": "pony",
    "flux": "flux",
    "hidream": "hidream",
    "qwen": "qwen",
    "pixart": "pixart",
    "lcm": "dreamshaper",
    "default": "default",
}

MODEL_KEYWORD_TO_PROFILE = (
    ("dreamshaper", "dreamshaper"),
    ("realistic_vision", "realistic_vision"),
    ("realvis", "realistic_vision"),
    ("epicrealism", "realistic_vision"),
    ("icatcher_realistic", "realistic_vision"),
    ("juggernaut", "sdxl"),
    ("anime", "anime"),
    ("pony", "pony"),
    ("flux", "flux"),
    ("hidream", "hidream"),
    ("qwen", "qwen"),
    ("pixart", "pixart"),
)


def _quote_or_none(value: Optional[str]) -> str:
    """Render Python value into go_prompts-friendly string token."""
    if value is None:
        return "None"
    escaped = value.replace('"', '\\"')
    return f'"{escaped}"'


def _render_template(prompt_key: str,
                     fields: Dict[str, str],
                     model_override: Optional[str] = None,
                     negative_style: str = "photoreal") -> str:
    """Render a prompt dictionary snippet using the standard schema."""
    return f'''    "{prompt_key}": {{
        # === ACTIVATION AND METADATA ===
        "active": False,                    # Set to True to include in generation
        "nsfw": False,                      # True for adult content
        
        # === CORE PROMPT FIELDS (assembled in this order) ===
        "subject": {_quote_or_none(fields.get("subject", ""))},                      # Main subject/character description
        "action": {_quote_or_none(fields.get("action", ""))},                       # What the subject is doing
        "environment": {_quote_or_none(fields.get("environment", ""))},                  # Setting/location/background
        "medium": {_quote_or_none(fields.get("medium", ""))},                       # Art style/medium (or use {{medium}} placeholder)
        "lighting": {_quote_or_none(fields.get("lighting", ""))},                     # Lighting conditions and atmosphere
        "camera": {_quote_or_none(fields.get("camera", ""))},                       # Camera angle/perspective
        "mood": {_quote_or_none(fields.get("mood", ""))},                         # Emotional tone/atmosphere
        "color": {_quote_or_none(fields.get("color", ""))},                        # Color palette description
        "quality": {_quote_or_none(fields.get("quality", ""))},                      # Quality modifiers (or use {{quality}} placeholder)
        
        # === GENERATION SETTINGS ===
        "modelOverride": {_quote_or_none(model_override)},              # Specific model for this prompt (optional)
        "aspect": None,                     # "portrait", "landscape", "square", "wide_portrait", etc.
        "size": None,                       # "sm", "md", "lg", "xl" 
        "faceRestoration": None,            # Model file for face restoration (e.g., "restoreformer_v1.0_f16.ckpt")

        # === NEGATIVE PROMPT SETTINGS ===
        "negativeStyle": {_quote_or_none(negative_style)},       # Style for negative prompt: "photoreal", "artistic", "anime", etc.
        "negPromptOverride": None,          # Custom negative prompt (optional)
        
        # === ADVANCED FEATURES ===
        "useControls": False,               # Enable ControlNet/additional controls
        "egOverride": False,                # High-priority prompt selection
        
        # === CFG TEST MODE SETTINGS ===
        # Uncomment and configure for CFG testing:
        # "testCFGmin": 7.0,                # Minimum CFG value
        # "testCFGmax": 14.0,               # Maximum CFG value  
        # "testCFGsteps": 8,                # Number of CFG steps to test
        # "testCFGseed": 784147337,         # Fixed seed for consistency
        
        # === STEPS TEST MODE SETTINGS ===
        # Uncomment and configure for STEPS testing:
        # "testSTEPSmin": 20,               # Minimum steps value
        # "testSTEPSmax": 50,               # Maximum steps value
        # "testSTEPSsteps": 5,              # Number of step counts to test
        # "testSTEPSseed": 784147337,       # Fixed seed for consistency
    }},
    
    '''


def _infer_profile_key(model_name: Optional[str] = None,
                       style_name: Optional[str] = None) -> Tuple[str, str]:
    """Infer fallback profile key and resolved style from model/style input."""
    resolved_style = (style_name or "").lower().strip()

    if not resolved_style and model_name:
        try:
            from rsrc.dt_vars import model_prompt_style_map
            resolved_style = (model_prompt_style_map.get(model_name) or "").lower().strip()
        except Exception:
            resolved_style = ""

    profile_key = STYLE_TO_PROFILE_MAP.get(resolved_style, "default")

    model_lower = (model_name or "").lower()
    for needle, profile in MODEL_KEYWORD_TO_PROFILE:
        if needle in model_lower:
            profile_key = profile
            break

    return profile_key, (resolved_style or "default")


def list_available_fallback_profiles():
    """List profile keys that can be used for fallback template generation."""
    return sorted(MODEL_FALLBACK_PROFILES.keys())


def generate_prompt_template(prompt_key: str = "new_prompt_template") -> str:
    """Generate a complete blank prompt template with all available fields."""
    blank = {
        "subject": "",
        "action": "",
        "environment": "",
        "medium": "",
        "lighting": "",
        "camera": "",
        "mood": "",
        "color": "",
        "quality": "",
    }
    return _render_template(prompt_key=prompt_key, fields=blank, model_override=None, negative_style="photoreal")


def generate_fallback_prompt_template(prompt_key: str = "fallback_prompt_template",
                                      model_name: Optional[str] = None,
                                      style_name: Optional[str] = None) -> str:
    """Generate a fallback skeleton template tuned to model family/style."""
    profile_key, resolved_style = _infer_profile_key(model_name=model_name, style_name=style_name)
    profile = MODEL_FALLBACK_PROFILES.get(profile_key, MODEL_FALLBACK_PROFILES["default"]).copy()
    negative_style = profile.pop("negativeStyle", "photoreal")
    template = _render_template(
        prompt_key=prompt_key,
        fields=profile,
        model_override=model_name,
        negative_style=negative_style,
    )
    header = (
        f"# Fallback skeleton profile: {profile_key}\n"
        f"# Resolved style: {resolved_style}\n"
        f"# Model: {model_name or 'None (style-only fallback)'}\n"
    )
    return f"{header}\n{template}"

def generate_example_template() -> str:
    """Generate an example prompt template with sample data."""
    
    return '''    "example_portrait": {
        "active": True,
        "nsfw": False,
        
        # Core prompt fields
        "subject": "A {person} with {hair_color} hair and {eye_color} eyes",
        "action": "looking directly at the camera with a subtle smile",
        "environment": "professional photography studio with soft backdrop",
        "medium": "{medium}",
        "lighting": "soft key light from the left, gentle fill from the right",
        "camera": "85mm lens, shallow depth of field",
        "mood": "confident, approachable, professional",
        "color": "warm tones, golden hour palette",
        "quality": "{quality}",
        
        # Settings
        "aspect": "portrait",
        "size": "md",
        "negativeStyle": "photoreal",
        
        # Advanced features disabled
        "useControls": False,
        "egOverride": False,
    },
    
    '''

def generate_test_mode_examples() -> str:
    """Generate examples of test mode configurations."""
    
    return '''
# === TEST MODE EXAMPLES ===

    "cfg_test_example": {
        "active": False,  # Set to True to run CFG test
        "subject": "A cyberpunk street scene with neon lights",
        "action": "bustling with activity",
        "environment": "dark urban alley with holographic advertisements",
        "medium": "digital art, cyberpunk style",
        "lighting": "neon lighting, dramatic shadows",
        "mood": "gritty, futuristic",
        "color": "electric blue, hot pink, deep purple",
        "quality": "high detail, sharp focus",
        
        # CFG Test Configuration
        "testCFGmin": 7.0,
        "testCFGmax": 14.0,
        "testCFGsteps": 8,
        "testCFGseed": 784147337,
        "modelOverride": "dreamshaper_xl_v2.1_turbo_f16.ckpt",
    },
    
    "steps_test_example": {
        "active": False,  # Set to True to run STEPS test
        "subject": "A majestic dragon",
        "action": "soaring through clouds",
        "environment": "mountain peaks at sunset",
        "medium": "fantasy art, detailed painting style",
        "lighting": "golden sunset lighting, dramatic backlighting",
        "mood": "epic, powerful, magical",
        "color": "warm golds, deep crimsons, azure blues",
        "quality": "intricate details, masterpiece quality",
        
        # STEPS Test Configuration  
        "testSTEPSmin": 20,
        "testSTEPSmax": 50,
        "testSTEPSsteps": 5,
        "testSTEPSseed": 784147337,
        "modelOverride": "dreamshaper_xl_v2.1_turbo_f16.ckpt",
    },

'''

def print_template_help():
    """Print comprehensive help for prompt template creation."""
    
    help_text = """
=== PROMPT TEMPLATE CREATION GUIDE ===

FIELD ORDER (assembled in this sequence):
1. subject     - Main focus of the image
2. action      - What's happening
3. environment - Setting/background
4. medium      - Art style/technique
5. lighting    - Light sources/atmosphere
6. camera      - Viewpoint/framing
7. mood        - Emotional tone
8. color       - Color scheme
9. quality     - Technical quality modifiers

PLACEHOLDER SYSTEM:
Use {placeholder} syntax for dynamic content:
- {person}     - Random person descriptor
- {hair_color} - Random hair color
- {eye_color}  - Random eye color  
- {medium}     - Random art medium
- {quality}    - Quality modifiers
- {color}      - Color palette
- And many more... (see dt_vars.py for full list)

TEST MODES:
- CFG Test: Tests different guidance scale values
- STEPS Test: Tests different step counts
- Both require modelOverride to be set
- Use consistent seeds across tests for comparison

MODEL FALLBACK SKELETONS:
- Use --prex-format fallback with --prex-model and/or --prex-style
- Example: --prex-format fallback --prex-model dreamshaper_xl_v2.1_turbo_f16.ckpt
- Example: --prex-format fallback --prex-model realistic_vision_v51_f16.ckpt
- Example: --prex-format fallback --prex-style sdxl
- Available profiles: default, sdxl, dreamshaper, realistic_vision, sd2, anime, pony, flux, hidream, qwen, pixart

PRECEDENCE SYSTEM:
Settings follow this precedence (lowest to highest):
1. Base Config (config.json)
2. Model Preferences (preferred_model_configs_v2.py)
3. Prompt Template Settings
4. CLI Arguments (highest priority)

ACTIVATION:
- Set "active": True to include in normal generation
- Use egOverride: True for high-priority selection
- Test modes automatically handle activation

"""
    
    return help_text

def add_prex_argument(parser):
    """Add the -prex argument to CLI parser."""
    parser.add_argument(
        '-prex', '--prompt-example',
        action='store_true',
        help='Output a complete prompt template example and exit'
    )
    
    parser.add_argument(
        '--prex-key',
        type=str,
        default='new_prompt_template',
        help='Template key name for -prex output (default: new_prompt_template)'
    )
    
    parser.add_argument(
        '--prex-format',
        choices=['basic', 'example', 'test', 'fallback', 'help'],
        default='basic',
        help='Template format: basic, example, test, fallback (model/style tuned), help'
    )

    parser.add_argument(
        '--prex-model',
        type=str,
        default=None,
        help='Model filename for fallback template resolution (e.g., realistic_vision_v51_f16.ckpt)'
    )

    parser.add_argument(
        '--prex-style',
        type=str,
        default=None,
        help='Optional explicit style for fallback template (e.g., sdxl, sd15, anime)'
    )

def handle_prex_command(args):
    """Handle the -prex command line option."""
    
    if not args.prompt_example:
        return False  # Not a -prex command
    
    print("=== DREADNAUGHT PROMPT TEMPLATE GENERATOR ===\n")
    
    if args.prex_format == 'help':
        print(print_template_help())
    elif args.prex_format == 'basic':
        print("# Basic prompt template (copy to go_prompts.py):")
        print(generate_prompt_template(args.prex_key))
    elif args.prex_format == 'example':
        print("# Example prompt template with sample data:")
        print(generate_example_template())
    elif args.prex_format == 'test':
        print("# Test mode examples:")
        print(generate_test_mode_examples())
    elif args.prex_format == 'fallback':
        print("# Model-aware fallback skeleton template:")
        print(
            generate_fallback_prompt_template(
                prompt_key=args.prex_key,
                model_name=args.prex_model,
                style_name=args.prex_style,
            )
        )
    
    print("# Add this template to rsrc/go_prompts.py inside the go_prompts dictionary")
    print("# Remember to set 'active': True when ready to use")
    
    return True  # Handled -prex, should exit
