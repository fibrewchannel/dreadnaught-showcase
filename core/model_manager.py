"""
Model configuration and management
Handles model loading, validation, and parameter resolution
"""
import requests
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass

from core.config_manager import ConfigManager, GenerationConfig
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ModelConfig:
    """Configuration for a specific model with hires fix support."""
    name: str
    steps: int = 28
    guidance_scale: float = 5.0
    shift: float = 1.0
    strength: float = 1.0  # ADD THIS LINE
    sampler: str = "DPM++ 2M Karras"
    clip_skip: int = 1
    
    # Hires fix settings
    hires_fix: bool = False
    first_stage_size: Optional[str] = None
    second_stage_strength: float = 0.7
    
    # Optional model-specific settings
    preferred_aspect: Optional[str] = None
    preferred_size: Optional[str] = None
    zero_negative_prompt: bool = False
    natural_language: bool = False  # For prose-style prompts (Qwen, HiDream)

    # Model capabilities
    supports_controlnet: bool = False
    max_resolution: int = 1024
    
    def to_generation_config(self, base_config: GenerationConfig) -> GenerationConfig:
        """Convert to GenerationConfig, overriding base settings."""
        # Start with base config
        config_dict = base_config.__dict__.copy()
        
        # Apply model-specific overrides
        config_dict.update({
            'steps': self.steps,
            'guidance_scale': self.guidance_scale,
            'shift': self.shift,
            'strength': self.strength,  # ADD THIS LINE
            'sampler': self.sampler,
            'clip_skip': self.clip_skip,
            'hires_fix': self.hires_fix,
            'first_stage_size': self.first_stage_size,
            'second_stage_strength': self.second_stage_strength,
        })
        
        # Apply preferred aspect/size if not overridden
        if self.preferred_aspect and not config_dict.get('aspect'):
            config_dict['aspect'] = self.preferred_aspect
        if self.preferred_size and not config_dict.get('size'):
            config_dict['size'] = self.preferred_size
            
        return GenerationConfig(**config_dict)


class SamplerMapping:
    """Maps sampler names to indices for Draw Things API."""
    
    # Sampler name to index mapping
    SAMPLER_INDICES = {
        "DPM++ 2M Karras": 0,
        "Euler a": 1,
        "Euler Ancestral": 1,
        "DDIM": 2,
        "PLMS": 3,
        "DPM++ SDE Karras": 4,
        "UniPC": 5,
        "LCM": 6,
        "Euler A Substep": 7,
        "DPM++ SDE Substep": 8,
        "TCD": 9,
        "Euler A Trailing": 10,
        "DPM++ SDE Trailing": 11,
        "DPM++ 2M AYS": 12,
        "Euler A AYS": 13,
        "DPM++ SDE AYS": 14,
        "DPM++ 2M Trailing": 15,
        "DDIM Trailing": 16,
        "UniPC Trailing": 17,
        "UniPC AYS": 18,
        
        # Common aliases/typos
        "unipc": 5,
        "Eular A Trailing": 10,
        "Eular A AYS": 13,
    }
    
    DEFAULT_SAMPLER = "DPM++ 2M Karras"
    
    @classmethod
    def get_sampler_index(cls, sampler: str) -> int:
        """Convert sampler name to index, with fallback."""
        if isinstance(sampler, int):
            return sampler
        return cls.SAMPLER_INDICES.get(sampler, cls.SAMPLER_INDICES[cls.DEFAULT_SAMPLER])
    
    @classmethod
    def get_sampler_name(cls, index: int) -> str:
        """Convert sampler index back to name."""
        for name, idx in cls.SAMPLER_INDICES.items():
            if idx == index:
                return name
        return cls.DEFAULT_SAMPLER
    
    @classmethod
    def validate_sampler(cls, sampler: str) -> bool:
        """Check if sampler name is valid."""
        return sampler in cls.SAMPLER_INDICES


class ModelManager:
    """Manages model configurations and API interactions."""
    
    def __init__(self, config_manager: ConfigManager):
        self.config = config_manager
        self._model_configs = {}  # Keep your existing variable
        self._api_cache = {}      # Keep your existing variable
        self._load_model_configs()

    def _load_model_configs(self):
        """Load model configurations from preferred_model_configs_v2."""
        try:
            from rsrc.preferred_model_configs_v2 import preferred_model_configs_v2
            
            self._model_configs = {}  # Match your existing pattern
                
            # Filter and convert model configs
            for model_name, config_dict in preferred_model_configs_v2.items():
                # Check if model is active (default to True for backward compatibility)
                is_active = config_dict.get('active', True)
                
                if is_active:
                    # Model is active - load normally
                    self._model_configs[model_name] = self._dict_to_model_config(model_name, config_dict)
                    
                    logger.debug(f"Loaded active model: {model_name}")
                else:
                    # Model is inactive - log and skip
                    logger.info(f"Skipping inactive model: {model_name} (active: False)")
                    
        except ImportError as e:
            logger.error(f"Failed to load model configs: {e}")
            self._model_configs = {}

    def _dict_to_model_config(self, model_name: str, config_dict: dict) -> ModelConfig:
        """Convert dictionary config to ModelConfig object with hires fix support."""
        return ModelConfig(
            name=model_name,
            steps=config_dict.get('steps', 28),
            guidance_scale=config_dict.get('guidanceScale', 5.0),
            shift=config_dict.get('shift', 1.0),
            strength=config_dict.get('strength', 1.0),
            sampler=config_dict.get('sampler', 'DPM++ 2M Karras'),
            clip_skip=config_dict.get('clipSkip', 1),
            # Hires fix parameters
            hires_fix=config_dict.get('hires_fix', False),
            first_stage_size=config_dict.get('first_stage_size'),
            second_stage_strength=config_dict.get('second_stage_strength', 0.7),
            # Other parameters
            preferred_aspect=config_dict.get('preferred_aspect'),
            preferred_size=config_dict.get('preferred_size'),
            # Prompt style
            natural_language=config_dict.get('natural_language', False),  # For Qwen, HiDream
        )

    def get_inactive_models(self) -> List[str]:
        """Get list of models that are configured but inactive."""
        try:
            from rsrc.preferred_model_configs_v2 import preferred_model_configs_v2
            inactive_models = []
            
            for model_name, config_dict in preferred_model_configs_v2.items():
                if not config_dict.get('active', True):
                    inactive_models.append(model_name)
                    
            return inactive_models
        except ImportError:
            return []

    def is_model_active(self, model_name: str) -> bool:
        """Check if a model is active and available."""
        return model_name in self._model_configs

    def get_model_config(self, model_name: str, include_inactive: bool = False) -> Optional[ModelConfig]:
        """Get configuration for a specific model.

        Args:
            model_name: The model name to get config for
            include_inactive: If True, also load config for inactive models (for CFG test mode)
        """
        # Check active models first
        if model_name in self._model_configs:
            return self._model_configs[model_name]

        # If include_inactive, try to load config from raw configs
        if include_inactive:
            try:
                from rsrc.preferred_model_configs_v2 import preferred_model_configs_v2
                if model_name in preferred_model_configs_v2:
                    config_dict = preferred_model_configs_v2[model_name]
                    logger.info(f"Loading inactive model config: {model_name}")
                    return self._dict_to_model_config(model_name, config_dict)
            except ImportError:
                pass

        logger.warning(f"Model '{model_name}' is not available (inactive or not found)")
        return None

    def get_available_models(self) -> List[str]:
        """Get list of available (active) model names."""
        return list(self._model_configs.keys())
        
    def get_models_for_run(self,
                          sweep: bool = True,
                          specific_models: Optional[List[str]] = None,
                          model_override: Optional[str] = None) -> List[Tuple[str, ModelConfig]]:
        """Get models to use for a generation run."""
        
        # Check model override first (highest priority)
        if model_override:
            if self.validate_model_override(model_override):
                config = self.get_model_config(model_override)
                if config:
                    logger.info(f"🎯 Using model override: {model_override}")
                    return [(model_override, config)]
            logger.warning(f"Model override '{model_override}' invalid, falling back to default behavior")
        
        if specific_models:
            # Use only specified models
            result = []
            for model_name in specific_models:
                config = self.get_model_config(model_name)
                if config:
                    result.append((model_name, config))
                else:
                    logger.warning(f"Model '{model_name}' not found, skipping")
            return result
        
        elif sweep:
            # Use all available models
            return [(name, config) for name, config in self._model_configs.items()]
        
        else:
            # Use just the first/default model
            if self._model_configs:
                first_model = next(iter(self._model_configs.items()))
                return [first_model]
            return []
    
    def prepare_generation_config(self,
                             model_name: str,
                             base_config: Optional[GenerationConfig] = None,
                             include_inactive: bool = False) -> GenerationConfig:
        """Prepare final generation config for a model with constraint application.

        Args:
            include_inactive: If True, also load config for inactive models (for CFG test mode)
        """
        if base_config is None:
            base_config = self.config.generation

        model_config = self.get_model_config(model_name, include_inactive=include_inactive)
        if not model_config:
            logger.warning(f"No config found for model '{model_name}', using base config")
            final_config = base_config
        else:
            # Convert model config to generation config
            final_config = model_config.to_generation_config(base_config)
        
        # Apply canvas dimensions BEFORE model constraints
        width, height = self.config.get_canvas_dimensions()
        final_config.width = width
        final_config.height = height
        
        # Apply model-specific constraints AFTER setting dimensions
        # This ensures PixArt Sigma constraints override precedence-calculated dimensions
        final_config = self._apply_model_constraints(model_name, final_config)
        
        return final_config
    
    def _apply_model_constraints(self, model_name: str, config: GenerationConfig) -> GenerationConfig:
        """Apply model-specific constraints and fixes with enhanced handling."""
        model_lower = model_name.lower()
        
        # SD 2.1 specific fixes - FORCE 384x384 maximum
        if 'sd_v2.1' in model_lower or model_name == 'sd_v2.1_f16.ckpt':
            logger.info(f"Applying SD 2.1 constraints for model: {model_name}")
            
            # FORCE maximum 384x384 - always square
            original_width, original_height = config.width, config.height
            max_dimension = 384
            
            # Always force to 384x384 square
            config.width = max_dimension
            config.height = max_dimension
            
            if original_width != max_dimension or original_height != max_dimension:
                logger.warning(f"SD 2.1: Forced resolution from {original_width}x{original_height} to {config.width}x{config.height}")
            
            # Disable hires fix - not suitable for such low resolution
            if config.hires_fix:
                config.hires_fix = False
                logger.warning(f"SD 2.1: Disabled hires_fix (not suitable for 384x384)")
            
            # Apply proven working settings from your example
            config.shift = 1.22
            config.clip_skip = 2
            config.guidance_scale = 5.8
            config.steps = max(config.steps, 38)  # Minimum 38 steps for quality
            
            # Force compatible sampler
            if config.sampler != "Euler A Trailing":
                old_sampler = config.sampler
                config.sampler = "Euler A Trailing"
                logger.info(f"SD 2.1: Changed sampler from '{old_sampler}' to '{config.sampler}' for proven results")
        
        # PixArt/Sigma specific fixes - ENHANCED for strict 512x512 limit
        elif any(keyword in model_lower for keyword in ['pixart', 'sigma']):
            logger.info(f"Applying PixArt/Sigma constraints for model: {model_name}")
            
            # Force 512x512 square for PixArt models
            original_width, original_height = config.width, config.height
            target_resolution = 512
            
            config.width = target_resolution
            config.height = target_resolution
            
            if original_width != target_resolution or original_height != target_resolution:
                logger.warning(f"PixArt/Sigma: Forced resolution from {original_width}x{original_height} to {config.width}x{config.height}")
            
            # Disable hires fix for PixArt
            if config.hires_fix:
                config.hires_fix = False
                logger.warning(f"PixArt/Sigma: Disabled hires_fix (not compatible)")
            
            # Apply PixArt-specific settings
            config.steps = max(config.steps, 20)
            config.guidance_scale = min(config.guidance_scale, 4.5)
        
        # FLUX model optimizations (existing)
        elif 'flux' in model_lower:
            logger.info(f"Applying FLUX constraints for model: {model_name}")
            
            # FLUX prefers higher guidance and more steps
            config.guidance_scale = max(config.guidance_scale, 3.5)
            config.steps = max(config.steps, 20)
            
            # FLUX can handle larger resolutions
            if config.width * config.height > 1024 * 1024:
                logger.info(f"FLUX: Using high resolution {config.width}x{config.height}")
        
        return config

    def validate_model_override(self, model_name: str, include_inactive: bool = False) -> bool:
        """Check if a model override is valid (model exists in configs).

        Args:
            model_name: The model name to validate
            include_inactive: If True, also accept inactive models (for CFG grid mode)
        """
        if not model_name:
            return False

        # Check active models first
        if model_name in self._model_configs:
            logger.info(f"✅ Model override '{model_name}' is valid (active)")
            return True

        # If include_inactive, also check all models
        if include_inactive:
            try:
                from rsrc.preferred_model_configs_v2 import preferred_model_configs_v2
                if model_name in preferred_model_configs_v2:
                    logger.info(f"✅ Model override '{model_name}' is valid (inactive but allowed)")
                    return True
            except ImportError:
                pass

        logger.warning(f"❌ Model override '{model_name}' not found in configs")
        available = list(self._model_configs.keys())[:5]  # Show first 5
        logger.warning(f"   Available models: {available}{'...' if len(self._model_configs) > 5 else ''}")
        return False

    def _calculate_first_stage_size(self, width: int, height: int) -> str:
        """Calculate appropriate first stage size for hires fix."""
        # Common hires fix strategy: start with smaller resolution
        # Maintain aspect ratio but reduce by roughly 25-35%
        
        aspect_ratio = width / height
        
        # Target first stage to be around 512-640 pixels on the larger dimension
        if width >= height:
            # Landscape or square
            first_width = min(640, int(width * 0.75))
            first_height = int(first_width / aspect_ratio)
        else:
            # Portrait
            first_height = min(640, int(height * 0.75))
            first_width = int(first_height * aspect_ratio)
        
        # Round to multiples of 64 for best compatibility
        first_width = ((first_width + 63) // 64) * 64
        first_height = ((first_height + 63) // 64) * 64
        
        return f"{first_width}x{first_height}"
    
    def build_api_payload(self,
                         prompt: str,
                         negative_prompt: str,
                         model_name: str,
                         config: GenerationConfig) -> Dict[str, Any]:
        """Build API payload for generation request with hires fix support."""
        
        payload = {
            "prompt": prompt,
            "negative_prompt": negative_prompt,
            "model": model_name,
            "width": config.width,
            "height": config.height,
            "steps": config.steps,
            "guidance_scale": config.guidance_scale,
            "shift": config.shift,
            "strength": config.strength,
            "batch_size": config.batch_size,
            "sampler": config.sampler,
            "clip_skip": config.clip_skip,
        }
        
        # Add hires fix parameters if enabled
        if config.hires_fix:
            payload["hires_fix"] = True
            payload["second_stage_strength"] = config.second_stage_strength
            
            # Add first stage size if specified
            if config.first_stage_size:
                payload["first_stage_size"] = config.first_stage_size
            else:
                # Auto-calculate first stage size based on current dimensions
                payload["first_stage_size"] = self._calculate_first_stage_size(config.width, config.height)
        else:
            payload["hires_fix"] = False
        
        # Add seed if specified
        if config.seed is not None:
            payload["seed"] = config.seed
        
        # Remove any None values
        payload = {k: v for k, v in payload.items() if v is not None}
        
        return payload
        
    def _validate_size_format(self, size_str: str) -> bool:
        """Validate size string format (e.g., '512x512')."""
        try:
            parts = size_str.split('x')
            if len(parts) != 2:
                return False
            
            width, height = map(int, parts)
            return width > 0 and height > 0 and width <= 2048 and height <= 2048
        except (ValueError, AttributeError):
            return False
            
    def validate_payload(self, payload: Dict[str, Any]) -> List[str]:
        """Validate API payload and return list of issues with hires fix validation."""
        issues = []
        
        # Required fields
        required = ["prompt", "model", "width", "height", "steps"]
        for field in required:
            if field not in payload or not payload[field]:
                issues.append(f"Missing required field: {field}")
        
        # Type validation
        if not isinstance(payload.get("prompt", ""), str):
            issues.append("prompt must be a string")
        
        if not isinstance(payload.get("negative_prompt", ""), str):
            issues.append("negative_prompt must be a string")
        
        # Range validation
        steps = payload.get("steps", 0)
        if not (1 <= steps <= 150):
            issues.append(f"steps must be 1-150, got {steps}")
        
        guidance = payload.get("guidance_scale", 0)
        if not (0.1 <= guidance <= 30):
            issues.append(f"guidance_scale must be 0.1-30, got {guidance}")
        
        batch_size = payload.get("batch_size", 0)
        if not (1 <= batch_size <= 4):
            issues.append(f"batch_size must be 1-4, got {batch_size}")
        
        # Hires fix validation
        if payload.get("hires_fix", False):
            second_stage_strength = payload.get("second_stage_strength", 0)
            if not (0.1 <= second_stage_strength <= 1.0):
                issues.append(f"second_stage_strength must be 0.1-1.0, got {second_stage_strength}")
            
            first_stage_size = payload.get("first_stage_size")
            if first_stage_size:
                if not self._validate_size_format(first_stage_size):
                    issues.append(f"Invalid first_stage_size format: {first_stage_size} (expected 'WIDTHxHEIGHT')")
                else:
                    # Validate that first stage is smaller than final size
                    try:
                        first_w, first_h = map(int, first_stage_size.split('x'))
                        final_w, final_h = payload.get("width", 0), payload.get("height", 0)
                        
                        if first_w >= final_w and first_h >= final_h:
                            issues.append(f"first_stage_size ({first_stage_size}) should be smaller than final size ({final_w}x{final_h})")
                    except ValueError:
                        issues.append(f"Invalid first_stage_size format: {first_stage_size}")
        
        return issues

    def get_model_stats(self) -> Dict[str, Any]:
        """Get statistics about active and inactive models."""
        active_models = list(self._model_configs.keys())
        inactive_models = self.get_inactive_models()
        
        return {
            'active_count': len(active_models),
            'inactive_count': len(inactive_models),
            'active_models': active_models,
            'inactive_models': inactive_models,
            'total_configured': len(active_models) + len(inactive_models)
        }

    def check_api_connectivity(self) -> bool:
        """Check if Draw Things API is accessible."""
        try:
            # Test the base URL first - Draw Things root should respond
            base_url = self.config.api.base_url.rstrip('/sdapi/v1')  # Remove the path part
            response = requests.get(base_url, timeout=5)
            
            # Draw Things should respond with something, even if it's not 200
            if 200 <= response.status_code < 500:
                return True
                
            # If base doesn't work, try a simple GET to the base API URL
            response = requests.get(self.config.api.base_url, timeout=5)
            return 200 <= response.status_code < 500
            
        except Exception as e:
            logger.error(f"API connectivity check failed: {e}")
            return False
