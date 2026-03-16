"""
Configuration management for Dreadnaught - Integrated with Precedence System
Handles all settings, overrides, and validation
"""
import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, Any, Optional, List, Tuple
import argparse

from constants import (
    DEFAULT_OUTPUT_DIR, DEFAULT_ERROR_DIR, DEFAULT_REJECTS_DIR,
    DEFAULT_PROMPT_FILE, DEFAULT_MODELS_FILE, DEFAULT_PROMPT_EXPORT_FILE
)

from core.error_handling import OperationResult, ErrorDetail, ErrorCategory, ErrorSeverity, validate_numeric_range

from utils.logger import get_logger
from core.configuration_precedence import ConfigurationPrecedence, create_precedence_manager_from_args, apply_base_config_to_precedence

logger = get_logger(__name__)


@dataclass
class GenerationConfig:
    """Core generation parameters with hires fix support."""
    steps: int = 28
    num_runs: int = 1
    guidance_scale: float = 5.0
    shift: float = 1.0
    strength: float = 1.0
    batch_size: int = 1
    sampler: str = "DPM++ 2M Karras"
    clip_skip: int = 1
    
    # Canvas settings
    width: int = 768
    height: int = 768
    aspect: str = "square"
    size: str = "md"
    
    # Hires fix settings
    hires_fix: bool = False
    first_stage_size: Optional[str] = None  # e.g., "512x512"
    second_stage_strength: float = 0.7
    
    face_restoration: Optional[str] = None  # Model filename or None to disable

    
    # Advanced options
    negative_prompt: str = ""
    seed: Optional[int] = None
    
@dataclass
class APIConfig:
    """API endpoint and connection settings."""
    base_url: str = "http://127.0.0.1:3000/sdapi/v1"
    timeout: int = 120
    retry_attempts: int = 2
    
    @property
    def txt2img_endpoint(self) -> str:
        """Get txt2img endpoint URL."""
        return f"{self.base_url}/txt2img"
    
    @property
    def img2img_endpoint(self) -> str:
        """Get img2img endpoint URL."""
        return f"{self.base_url}/img2img"
    
    @property
    def options_endpoint(self) -> str:
        """Get options endpoint URL."""
        return f"{self.base_url}/options"
    
    @property
    def samplers_endpoint(self) -> str:
        """Get samplers endpoint URL."""
        return f"{self.base_url}/samplers"


@dataclass
class PathConfig:
    """Output and resource paths."""
    output_dir: str = DEFAULT_OUTPUT_DIR
    error_dir: str = DEFAULT_ERROR_DIR
    rejects_dir: str = DEFAULT_REJECTS_DIR
    prompt_file: str = DEFAULT_PROMPT_FILE
    models_file: str = DEFAULT_MODELS_FILE
    prompt_export_file: str = DEFAULT_PROMPT_EXPORT_FILE


@dataclass
class RuntimeConfig:
    # Generic prompt set settings
    king_coherent: bool = True
    king_key: Optional[str] = None
    ff_coherent: bool = True
    ff_key: Optional[str] = None
    mm_coherent: bool = True
    mm_key: Optional[str] = None
    creepypasta_coherent: bool = True
    creepypasta_key: Optional[str] = None
    cryptid_coherent: bool = True
    cryptid_key: Optional[str] = None
    
    # Timing and throttling controls
    generation_delay: float = 30
    batch_delay: float = 0.0
    model_switch_delay: float = 0.0
    cooldown_on_error: float = 2.0
    api_timeout: float = 300.0     # API request timeout (also in APIConfig but this is runtime override)
    
    # Rate limiting
    max_concurrent_requests: int = 1  # Future: for parallel processing

    sweep_models: bool = True
    nsfw_mode: str = "both"  # "both", "sfw_only", "nsfw_only"
    zero_negative_prompt: bool = False
    creative_upscale: str = "off"  # "off", "2x", "4x"
    madwoman_mode: bool = False

    # Quality gates
    low_info_gate: bool = True
    enforce_unique_suffixes: bool = False
    
    # SCP settings
    scp_coherent: bool = True
    scp_randomize: bool = True
    scp_key: Optional[str] = None
    
    # EG override support
    eg_override: bool = False
    shuffle_band: bool = False


class ConfigManager:
    """Central configuration management with precedence system."""
    
    def __init__(self, config_path: Optional[Path] = None):
        self.config_path = config_path or Path("config.json")
        
        # Initialize default configurations
        self.generation = GenerationConfig()
        self.api = APIConfig()
        self.paths = PathConfig()
        self.runtime = RuntimeConfig()
        
        # Initialize precedence system
        self.precedence = ConfigurationPrecedence()
        
        # Load configuration if file exists
        if self.config_path.exists():
            self._load_config()
        else:
            logger.info(f"No config file found at {self.config_path}, using defaults")
        
        # Apply base config values to precedence system
        self._initialize_precedence_with_base_config()
    
    @property
    def base_url(self) -> str:
        """Backward compatibility property."""
        return self.api.base_url
    
    def _load_config(self) -> None:
        """Load configuration from JSON file."""
        try:
            with open(self.config_path, 'r') as f:
                data = json.load(f)
            
            # Update configurations with loaded data
            if "generation" in data:
                self._update_dataclass(self.generation, data["generation"])
            if "api" in data:
                self._update_dataclass(self.api, data["api"])
            if "paths" in data:
                self._update_dataclass(self.paths, data["paths"])
            if "runtime" in data:
                self._update_dataclass(self.runtime, data["runtime"])
                
            logger.info(f"Configuration loaded from {self.config_path}")
            
        except Exception as e:
            logger.warning(f"Failed to load config from {self.config_path}: {e}")
    
    def _update_dataclass(self, target: Any, data: Dict[str, Any]) -> None:
        """Update dataclass fields with data from dict."""
        for key, value in data.items():
            if hasattr(target, key):
                # Handle nested properties properly
                if key in ["txt2img_endpoint", "img2img_endpoint", "options_endpoint", "samplers_endpoint"]:
                    continue  # Skip these - they're computed properties now
                setattr(target, key, value)
            else:
                logger.warning(f"Unknown config key: {key}")
    
    def _initialize_precedence_with_base_config(self) -> None:
        """Initialize precedence system with base configuration values."""
        apply_base_config_to_precedence(self.precedence, self.generation)
    
    def save_config(self) -> None:
        """Save current configuration to file."""
        try:
            config_data = {
                "generation": asdict(self.generation),
                "api": {
                    "base_url": self.api.base_url,
                    "timeout": self.api.timeout,
                    "retry_attempts": self.api.retry_attempts
                },
                "paths": asdict(self.paths),
                "runtime": asdict(self.runtime)
            }
            
            # Ensure config directory exists
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            
            with open(self.config_path, 'w') as f:
                json.dump(config_data, f, indent=2)
                
            logger.info(f"Configuration saved to {self.config_path}")
            
        except Exception as e:
            logger.error(f"Failed to save config: {e}")
    
    def get_resolved_paths(self) -> Dict[str, str]:
        """Get all paths resolved to absolute paths for debugging."""
        from pathlib import Path
        
        return {
            "output_dir": str(Path(self.paths.output_dir).resolve()),
            "error_dir": str(Path(self.paths.error_dir).resolve()),
            "rejects_dir": str(Path(self.paths.rejects_dir).resolve()),
            "upscale_dir": str(Path(self.paths.output_dir).resolve() / "upscale"),
            "prompt_file": str(Path(self.paths.prompt_file).resolve()),
            "models_file": str(Path(self.paths.models_file).resolve()),
            "prompt_export_file": str(Path(self.paths.prompt_export_file).resolve())
        }

    def apply_cli_overrides(self, args: argparse.Namespace) -> None:
        """Apply command line argument overrides using precedence system."""
        
        
        
        # Create and populate precedence manager from CLI args
        self.precedence = create_precedence_manager_from_args(args)
        
        # Re-apply base config to precedence (in case precedence was reset)
        apply_base_config_to_precedence(self.precedence, self.generation)
        
        # Hires fix CLI overrides
        if hasattr(args, 'hires_fix') and args.hires_fix:
            self.generation.hires_fix = True
            logger.info("Enabled hires fix via CLI")
            
        if hasattr(args, 'first_stage') and args.first_stage:
            if self._validate_size_format(args.first_stage):
                self.generation.first_stage_size = args.first_stage
                logger.info(f"Set first stage size to {args.first_stage} via CLI")
            else:
                logger.warning(f"Invalid first stage size format: {args.first_stage} (expected WIDTHxHEIGHT)")
                
        if hasattr(args, 'face_restoration') and args.face_restoration:
            self.generation.face_restoration = args.face_restoration
            logger.info(f"Enabled face restoration via CLI: {args.face_restoration}")


        if hasattr(args, 'hires_strength') and args.hires_strength is not None:
            if 0.1 <= args.hires_strength <= 1.0:
                self.generation.second_stage_strength = args.hires_strength
                logger.info(f"Set hires fix strength to {args.hires_strength} via CLI")
            else:
                logger.warning(f"Invalid hires strength: {args.hires_strength} (must be 0.1-1.0)")

        # Re-apply CLI overrides to ensure they have highest precedence
        if hasattr(args, 'aspect') and args.aspect:
            self.precedence.set_cli_argument_value('aspect', args.aspect, '--aspect')
        if hasattr(args, 'size') and args.size:
            self.precedence.set_cli_argument_value('size', args.size, '--size')
        if hasattr(args, 'seed') and args.seed is not None:
            self.precedence.set_cli_argument_value('seed', args.seed, '--seed')
        if hasattr(args, 'batch_size') and args.batch_size:
            self.precedence.set_cli_argument_value('batch_size', args.batch_size, '--batch-size')
        if hasattr(args, 'num_runs') and args.num_runs:
            self.precedence.set_cli_argument_value('num_runs', args.num_runs, '--num-runs')
        if hasattr(args, 'neg_prompt') and args.neg_prompt:
            self.precedence.set_cli_argument_value('negative_prompt', args.neg_prompt, '--neg-prompt')
            
        if hasattr(args, 'generation_delay') and args.generation_delay is not None:
            self.runtime.generation_delay = args.generation_delay
            
        if hasattr(args, 'batch_delay') and args.batch_delay is not None:
            self.runtime.batch_delay = args.batch_delay
            
        if hasattr(args, 'model_delay') and args.model_delay is not None:
            self.runtime.model_switch_delay = args.model_delay
            
        if hasattr(args, 'api_timeout') and args.api_timeout is not None:
            self.runtime.api_timeout = args.api_timeout
            # Also override the API config
            self.api.timeout = int(args.api_timeout)

        
        # Handle non-precedence CLI overrides (keep existing logic for complex settings)
        if hasattr(args, 'strength') and args.strength is not None:
            self.precedence.set_cli_argument_value('strength', args.strength, '--strength')

        if hasattr(args, 'upscale') and args.upscale != "off":
            self.runtime.creative_upscale = args.upscale

        if hasattr(args, 'zero_neg') and args.zero_neg:
            self.runtime.zero_negative_prompt = True
        
        # Runtime overrides
        if hasattr(args, 'eg_override') and args.eg_override:
            self.runtime.eg_override = True
            
        if hasattr(args, 'sweep_models'):
            self.runtime.sweep_models = args.sweep_models
            
        if hasattr(args, 'nsfw_mode') and args.nsfw_mode:
            self.runtime.nsfw_mode = args.nsfw_mode
        
        # Apply resolved precedence values back to generation config
        self.precedence.apply_to_generation_config(self.generation)
        
        # Log precedence summary
        self.precedence.log_precedence_summary()
        
        logger.debug("Applied CLI overrides to configuration")

    def apply_model_overrides(self, model_name: str, model_config) -> None:
        """Apply model-specific overrides to precedence system."""
        if hasattr(model_config, 'preferred_aspect') and model_config.preferred_aspect:
            self.precedence.set_model_preference_value(
                'aspect', model_config.preferred_aspect, model_name
            )
        
        if hasattr(model_config, 'preferred_size') and model_config.preferred_size:
            self.precedence.set_model_preference_value(
                'size', model_config.preferred_size, model_name
            )

    def apply_prompt_overrides(self, prompt_key: str, processed_prompt) -> None:
        """Apply per-prompt overrides to precedence system."""
        if processed_prompt.aspect:
            self.precedence.set_prompt_template_value('aspect', processed_prompt.aspect, prompt_key)
        
        if processed_prompt.size:
            self.precedence.set_prompt_template_value('size', processed_prompt.size, prompt_key)
        
        if hasattr(processed_prompt, 'negative_override') and processed_prompt.negative_override:
            self.precedence.set_prompt_template_value('negative_prompt', processed_prompt.negative_override, prompt_key)

    def get_final_generation_config(self) -> GenerationConfig:
        """Get final generation config with all precedence overrides applied."""
        # Create a copy of the base generation config
        final_config = GenerationConfig(
    steps=self.generation.steps,
    num_runs=self.generation.num_runs,
    guidance_scale=self.generation.guidance_scale,
    shift=self.generation.shift,
    strength=self.generation.strength,
    batch_size=self.generation.batch_size,
    sampler=self.generation.sampler,
    clip_skip=self.generation.clip_skip,
    width=self.generation.width,
    height=self.generation.height,
    aspect=self.generation.aspect,
    size=self.generation.size,
    # ✅ ADD THESE THREE LINES:
    hires_fix=self.generation.hires_fix,
    first_stage_size=self.generation.first_stage_size,
    second_stage_strength=self.generation.second_stage_strength,
    negative_prompt=self.generation.negative_prompt,
    seed=self.generation.seed,
    face_restoration=self.generation.face_restoration

)
        
        # Apply all precedence overrides
        self.precedence.apply_to_generation_config(final_config)
        
        return final_config

    def get_canvas_dimensions(self) -> Tuple[int, int]:
        """Get canvas dimensions with model-aware constraints applied."""
        # Get final values from precedence system
        aspect = self.precedence.get_final_value('aspect') or self.generation.aspect
        size = self.precedence.get_final_value('size') or self.generation.size
        
        aspect_ratios = {
            "square": (1, 1),
            "portrait": (3, 4),
            "wide_portrait": (2, 3),
            "landscape": (16, 9),
            "wide_landscape": (21, 9),
            "book_cover": (2, 3),
            "kindle": (1, 1.6)
        }
        
        size_presets = {
            "sm": 512,
            "md": 768,
            "lg": 1024,
            "xl": 1280
        }
        
        w_ratio, h_ratio = aspect_ratios.get(aspect, (1, 1))
        base_size = size_presets.get(size, 768)
        
        if w_ratio >= h_ratio:
            width = base_size
            height = int(base_size * (h_ratio / w_ratio))
        else:
            height = base_size
            width = int(base_size * (w_ratio / h_ratio))
            
        # Ensure dimensions are divisible by 64 (common requirement)
        width = ((width + 63) // 64) * 64
        height = ((height + 63) // 64) * 64
        
        return width, height

    def get_api_endpoint(self, endpoint_type: str = "txt2img") -> str:
        """Get API endpoint URL for specified type."""
        endpoints = {
            "txt2img": self.api.txt2img_endpoint,
            "img2img": self.api.img2img_endpoint,
            "options": self.api.options_endpoint,
            "samplers": self.api.samplers_endpoint,
            "base": self.api.base_url
        }
        return endpoints.get(endpoint_type, self.api.txt2img_endpoint)
    
    def ensure_output_dirs(self) -> None:
        """Ensure all output directories exist."""
        for dir_path in [self.paths.output_dir, self.paths.error_dir, self.paths.rejects_dir]:
            Path(dir_path).mkdir(parents=True, exist_ok=True)
    
    def validate(self) -> OperationResult[None]:
        """Validate configuration with unified error handling."""
        result = OperationResult.success_with_data(None)
        
        # Get final values from precedence system for validation
        final_batch_size = self.precedence.get_final_value('batch_size') or self.generation.batch_size
        
        # Validate generation config with detailed error info
        batch_validation = validate_numeric_range(final_batch_size, "batch_size", 1, 4)
        if not batch_validation.success:
            result.errors.extend(batch_validation.errors)
            result.success = False
        
        steps_validation = validate_numeric_range(self.generation.steps, "steps", 1, 150)
        if not steps_validation.success:
            result.errors.extend(steps_validation.errors)
            result.success = False
        
        guidance_validation = validate_numeric_range(self.generation.guidance_scale, "guidance_scale", 0.1, 30)
        if not guidance_validation.success:
            result.errors.extend(guidance_validation.errors)
            result.success = False
        
        # Validate paths
        try:
            Path(self.paths.output_dir).mkdir(parents=True, exist_ok=True)
        except Exception as e:
            result.add_error(ErrorDetail(
                message=f"Cannot create output directory: {e}",
                category=ErrorCategory.FILE_IO,
                severity=ErrorSeverity.ERROR,
                field="output_dir",
                context=str(self.paths.output_dir),
                suggested_fix="Check directory permissions or change output_dir path"
            ))
        
        # Validate API endpoints
        if not self.api.base_url.startswith(('http://', 'https://')):
            result.add_error(ErrorDetail(
                message=f"Invalid API base URL format",
                category=ErrorCategory.CONFIGURATION,
                severity=ErrorSeverity.ERROR,
                field="base_url",
                context=self.api.base_url,
                suggested_fix="Use format: http://hostname:port/path or https://hostname/path"
            ))
        
        return result

    def to_dict(self) -> Dict[str, Any]:
        """Convert all configuration to dictionary format."""
        return {
            "generation": asdict(self.generation),
            "api": {
                "base_url": self.api.base_url,
                "timeout": self.api.timeout,
                "retry_attempts": self.api.retry_attempts
            },
            "paths": asdict(self.paths),
            "runtime": asdict(self.runtime),
            "precedence_overrides": {
                setting: str(override)
                for setting, override in self.precedence.get_all_overrides().items()
            }
        }

    # Backward compatibility methods (these can be removed once everything is migrated)
    def has_cli_aspect_override(self) -> bool:
        """Check if CLI provided an aspect override (backward compatibility)."""
        return self.precedence.has_cli_override('aspect')

    def has_cli_size_override(self) -> bool:
        """Check if CLI provided a size override (backward compatibility)."""
        return self.precedence.has_cli_override('size')
    
    def get_cli_neg_prompt(self) -> str:
        """Get CLI negative prompt override (backward compatibility)."""
        return self.precedence.get_negative_prompt_with_precedence(
            base_negative=self.generation.negative_prompt,
            zero_negative_flag=self.runtime.zero_negative_prompt
        )
