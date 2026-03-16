"""
Dreadnaught System Constants
All magic numbers extracted to a single location for easy maintenance
"""

# this is FILE:constraints.py - TO THE EXTREME!
# =============================================================================
# API & NETWORKING CONSTANTS
# =============================================================================

DEFAULT_OUTPUT_DIR = "output"
DEFAULT_ERROR_DIR = "output/err"
DEFAULT_REJECTS_DIR = "output/rejects"
DEFAULT_UPSCALE_DIR = "output/upscale"
DEFAULT_PROMPT_EXPORT_FILE = "output/dreadnaught_prompt_file.txt"

# Resource file paths (relative to project root)
DEFAULT_PROMPT_FILE = "rsrc/go_prompts.py"
DEFAULT_MODELS_FILE = "rsrc/preferred_model_configs_v2.py"

# Default connection settings
DEFAULT_API_TIMEOUT = 300  # seconds
DEFAULT_API_RETRY_ATTEMPTS = 2
DEFAULT_CONNECTION_TEST_TIMEOUT = 5  # seconds for connectivity checks

# API response handling
MAX_RESPONSE_TEXT_PREVIEW = 200  # characters to show in error messages

# =============================================================================
# TIMING & DELAYS
# =============================================================================

# Generation flow timing
DEFAULT_GENERATION_DELAY = 0.5  # seconds between individual generations
DEFAULT_BATCH_DELAY = 0.0  # seconds between batches/passes
DEFAULT_MODEL_SWITCH_DELAY = 0.0  # extra delay when switching models
DEFAULT_ERROR_COOLDOWN = 2.0  # seconds to wait after errors

# Dry run simulation
DRY_RUN_SIMULATION_DELAY = 0.1  # seconds to simulate work

# =============================================================================
# VALIDATION LIMITS
# =============================================================================

# Generation parameter ranges
MIN_STEPS = 1
MAX_STEPS = 150
MIN_GUIDANCE_SCALE = 0.1
MAX_GUIDANCE_SCALE = 30.0
MIN_BATCH_SIZE = 1
MAX_BATCH_SIZE = 4

TIMESTAMP_PRECISION = 0  # no decimal places for timestamps
CFG_TEST_FILENAME_PREFIX = "cfg_test"
STEPS_TEST_FILENAME_PREFIX = "steps_test"  # ADD THIS LINE
DRY_RUN_FILENAME_PREFIX = "dry_run"

# CFG test mode validation
CFG_TEST_MIN_VALUE = 1.0
CFG_TEST_MAX_VALUE = 15.0
CFG_TEST_MIN_STEPS = 2
CFG_TEST_MAX_STEPS = 20
CFG_TEST_DECIMAL_PRECISION = 2  # decimal places for CFG values

# Resolution constraints
MAX_CANVAS_WIDTH = 2048
MAX_CANVAS_HEIGHT = 2048

# Hires fix constraints
HIRES_STRENGTH_MIN = 0.1
HIRES_STRENGTH_MAX = 1.0

# =============================================================================
# TEXT PROCESSING CONSTANTS
# =============================================================================

# Prompt text limits
MAX_PROMPT_PREVIEW_LENGTH = 50  # characters for debug logging
MAX_ERROR_TEXT_LENGTH = 200  # characters for error message truncation

# Text cleaning patterns
DEFAULT_FALLBACK_PROMPT = "abstract composition, high detail"

# =============================================================================
# FILE & PATH CONSTANTS
# =============================================================================

# Default file extensions
DEFAULT_IMAGE_EXTENSION = ".png"
DEFAULT_CONFIG_EXTENSION = ".json"

# Filename components
TIMESTAMP_PRECISION = 0  # no decimal places for timestamps
CFG_TEST_FILENAME_PREFIX = "cfg_test"
DRY_RUN_FILENAME_PREFIX = "dry_run"

# =============================================================================
# LOGGING & DEBUG CONSTANTS
# =============================================================================

# Log message truncation
MAX_LOG_ARRAY_PREVIEW = 5  # max items to show in arrays before truncating
MAX_DEBUG_CONTENT_LENGTH = 200  # characters for content previews

# Progress reporting
GENERATION_COUNTER_START = 1  # start counting from 1, not 0

# =============================================================================
# MODEL-SPECIFIC CONSTANTS
# =============================================================================

# Model constraint thresholds
PIXART_MAX_RESOLUTION = 512  # PixArt models are limited to 512x512
PIXART_TARGET_RESOLUTION = 512
SD21_MAX_RESOLUTION = 384  # SD 2.1 constraint system limit

# Model preference ranges
MIN_MODEL_GUIDANCE_OVERRIDE = 3.5  # minimum guidance for FLUX
MIN_MODEL_STEPS_OVERRIDE = 20  # minimum steps for quality
SD21_MIN_STEPS = 38  # minimum steps for SD 2.1 quality

# Model-specific settings
FLUX_HIGH_RES_THRESHOLD = 1024 * 1024  # pixels
PIXART_MAX_GUIDANCE = 4.5  # PixArt guidance limit

# =============================================================================
# SYSTEM LIMITS
# =============================================================================

# Concurrency limits
DEFAULT_MAX_CONCURRENT_REQUESTS = 1  # future: for parallel processing

# Memory and performance
MAX_COHERENT_SELECTIONS_CACHE = 100  # arbitrary limit for coherent selection caching

# Error handling
MAX_VALIDATION_ERRORS_DISPLAYED = 5  # limit error message flooding
MAX_FAILED_MODELS_DISPLAYED = 5  # limit in summary reports
MAX_FAILED_PROMPTS_DISPLAYED = 5  # limit in summary reports

# =============================================================================
# SUCCESS/FAILURE CRITERIA
# =============================================================================

# HTTP status code ranges
HTTP_SUCCESS_MIN = 200
HTTP_SUCCESS_MAX = 299
HTTP_CLIENT_ERROR_MIN = 400
HTTP_SERVER_ERROR_MIN = 500

# Success rate thresholds (as percentages)
ACCEPTABLE_SUCCESS_RATE = 80.0  # for batch completion reporting

# =============================================================================
# MATHEMATICAL CONSTANTS
# =============================================================================

# Rounding and precision
CANVAS_DIMENSION_MULTIPLE = 64  # round canvas dimensions to multiples of 64
HIRES_FIX_SCALE_FACTOR = 0.75  # reduce first stage by ~25%
HIRES_FIX_MIN_TARGET = 640  # max dimension for first stage

# =============================================================================
# PRECEDENCE SYSTEM CONSTANTS
# =============================================================================

# Configuration sources (for logging/debugging)
PRECEDENCE_SOURCE_LABELS = {
    1: "BASE_CONFIG",
    2: "MODEL_PREFERENCES", 
    3: "PROMPT_TEMPLATE",
    4: "CLI_ARGUMENT"
}

# =============================================================================
# USAGE EXAMPLES & MIGRATION GUIDE
# =============================================================================

"""
MIGRATION EXAMPLES:

Before:
    time.sleep(0.1)  # Brief pause to simulate work

After:
    from constants import DRY_RUN_SIMULATION_DELAY
    time.sleep(DRY_RUN_SIMULATION_DELAY)

Before:
    if 0.1 <= args.hires_strength <= 1.0:

After:
    from constants import HIRES_STRENGTH_MIN, HIRES_STRENGTH_MAX
    if HIRES_STRENGTH_MIN <= args.hires_strength <= HIRES_STRENGTH_MAX:

Before:
    cfg_values = [round(val, 2) for val in cfg_values]

After:
    from constants import CFG_TEST_DECIMAL_PRECISION
    cfg_values = [round(val, CFG_TEST_DECIMAL_PRECISION) for val in cfg_values]

Before:
    if not (1.0 <= cfg_min <= 15.0):

After:
    from constants import CFG_TEST_MIN_VALUE, CFG_TEST_MAX_VALUE
    if not (CFG_TEST_MIN_VALUE <= cfg_min <= CFG_TEST_MAX_VALUE):
"""
