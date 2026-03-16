"""
Configuration Precedence System
Centralizes override logic for simple, single-value settings
"""
from typing import Any, Optional, Dict, List
from dataclasses import dataclass
from enum import Enum

from utils.logger import get_logger

logger = get_logger(__name__)


class PrecedenceSource(Enum):
    """Sources of configuration values, ordered by precedence (lowest to highest)."""
    BASE_CONFIG = 1
    MODEL_PREFERENCE = 2
    PROMPT_TEMPLATE = 3
    CLI_ARGUMENT = 4


@dataclass
class OverrideValue:
    """A configuration value with its source for tracking."""
    value: Any
    source: PrecedenceSource
    source_detail: str = ""  # e.g., "model: flux-dev" or "CLI: --aspect"
    
    def __str__(self):
        return f"{self.value} (from {self.source.name}: {self.source_detail})"


class ConfigurationPrecedence:
    """
    Handles precedence resolution for simple configuration overrides.
    
    Manages the hierarchy: Base Config < Model Preference < Prompt Template < CLI Argument
    
    Only handles simple, single-value settings like aspect, size, seed, batch_size, num_runs.
    Complex settings (model-specific params, behavioral flags) remain in their original locations.
    """
    
    def __init__(self):
        self._overrides: Dict[str, OverrideValue] = {}
        self._tracked_settings = {
            'aspect', 'size', 'seed', 'batch_size', 'num_runs', 'negative_prompt', 'strength'  # ADD strength
        }
        
    def set_base_config_value(self, setting: str, value: Any) -> None:
        """Set a value from base configuration (lowest precedence)."""
        if setting not in self._tracked_settings:
            return
            
        if setting not in self._overrides:
            self._overrides[setting] = OverrideValue(
                value=value,
                source=PrecedenceSource.BASE_CONFIG,
                source_detail="config.json"
            )
            logger.debug(f"Base config set {setting} = {value}")
    
    def set_model_preference_value(self, setting: str, value: Any, model_name: str) -> None:
        """Set a value from model preferences (overrides base config)."""
        if setting not in self._tracked_settings:
            return
            
        current = self._overrides.get(setting)
        if not current or current.source.value <= PrecedenceSource.MODEL_PREFERENCE.value:
            self._overrides[setting] = OverrideValue(
                value=value,
                source=PrecedenceSource.MODEL_PREFERENCE,
                source_detail=f"model: {model_name}"
            )
            logger.debug(f"Model preference set {setting} = {value} (from {model_name})")
    
    def set_prompt_template_value(self, setting: str, value: Any, prompt_key: str) -> None:
        """Set a value from prompt template (overrides base config and model preferences)."""
        if setting not in self._tracked_settings:
            return
            
        current = self._overrides.get(setting)
        if not current or current.source.value <= PrecedenceSource.PROMPT_TEMPLATE.value:
            self._overrides[setting] = OverrideValue(
                value=value,
                source=PrecedenceSource.PROMPT_TEMPLATE,
                source_detail=f"prompt: {prompt_key}"
            )
            logger.debug(f"Prompt template set {setting} = {value} (from {prompt_key})")
    
    def set_cli_argument_value(self, setting: str, value: Any, arg_name: str) -> None:
        """Set a value from CLI arguments (highest precedence - always wins)."""
        if setting not in self._tracked_settings:
            return
            
        self._overrides[setting] = OverrideValue(
            value=value,
            source=PrecedenceSource.CLI_ARGUMENT,
            source_detail=f"CLI: {arg_name}"
        )
        logger.info(f"CLI override set {setting} = {value} (from {arg_name})")
    
    def get_final_value(self, setting: str) -> Any:
        """Get the final value for a setting after all precedence resolution."""
        override = self._overrides.get(setting)
        if override:
            return override.value
        return None
    
    def get_override_info(self, setting: str) -> Optional[OverrideValue]:
        """Get full override information for debugging/logging."""
        return self._overrides.get(setting)
    
    def has_cli_override(self, setting: str) -> bool:
        """Check if a setting has a CLI override (for blocking lower precedence)."""
        override = self._overrides.get(setting)
        return override and override.source == PrecedenceSource.CLI_ARGUMENT
    
    def clear_setting(self, setting: str) -> None:
        """Clear all overrides for a setting (used for testing)."""
        if setting in self._overrides:
            del self._overrides[setting]
    
    def get_all_overrides(self) -> Dict[str, OverrideValue]:
        """Get all current overrides for debugging."""
        return self._overrides.copy()
    
    def log_precedence_summary(self) -> None:
        """Log a summary of all active overrides."""
        if not self._overrides:
            logger.info("No configuration overrides active")
            return
        
        logger.info("Active configuration overrides:")
        for setting, override in sorted(self._overrides.items()):
            logger.info(f"  • {setting}: {override}")
    
    def apply_to_generation_config(self, generation_config) -> None:
        """Apply resolved values to a GenerationConfig object."""
        for setting in ['aspect', 'size', 'seed', 'batch_size', 'num_runs', 'strength']:  # ADD strength
            value = self.get_final_value(setting)
            if value is not None and hasattr(generation_config, setting):
                setattr(generation_config, setting, value)
                override_info = self.get_override_info(setting)
                logger.debug(f"Applied {setting} = {value} to generation config ({override_info.source_detail})")
    
    def get_negative_prompt_with_precedence(self, 
                                          base_negative: str = "",
                                          zero_negative_flag: bool = False) -> str:
        """
        Handle negative prompt with full precedence logic.
        
        Special handling for negative prompts:
        1. CLI --neg-prompt (highest)
        2. CLI --zero-neg flag 
        3. Prompt template negPromptOverride
        4. Style-based default
        """
        # Check for CLI negative prompt override first
        cli_override = self.get_override_info('negative_prompt')
        if cli_override and cli_override.source == PrecedenceSource.CLI_ARGUMENT:
            return cli_override.value
        
        # Check for zero negative flag (also CLI level)
        if zero_negative_flag:
            return ""
        
        # Check for prompt template override
        if cli_override and cli_override.source == PrecedenceSource.PROMPT_TEMPLATE:
            return cli_override.value
        
        # Fall back to base/style default
        return base_negative


# Integration helper functions for backwards compatibility

def create_precedence_manager_from_args(args) -> ConfigurationPrecedence:
    """Create and populate precedence manager from CLI arguments."""
    precedence = ConfigurationPrecedence()
    
    # Apply CLI arguments with proper precedence
    if hasattr(args, 'aspect') and args.aspect:
        precedence.set_cli_argument_value('aspect', args.aspect, '--aspect')
    
    if hasattr(args, 'size') and args.size:
        precedence.set_cli_argument_value('size', args.size, '--size')
    
    if hasattr(args, 'seed') and args.seed is not None:
        precedence.set_cli_argument_value('seed', args.seed, '--seed')
    
    if hasattr(args, 'batch_size') and args.batch_size:
        precedence.set_cli_argument_value('batch_size', args.batch_size, '--batch-size')
    
    if hasattr(args, 'num_runs') and args.num_runs:
        precedence.set_cli_argument_value('num_runs', args.num_runs, '--num-runs')
    
    if hasattr(args, 'neg_prompt') and args.neg_prompt:
        precedence.set_cli_argument_value('negative_prompt', args.neg_prompt, '--neg-prompt')
    
    return precedence


def apply_base_config_to_precedence(precedence: ConfigurationPrecedence, generation_config) -> None:
    """Apply base configuration values to precedence manager."""
    precedence.set_base_config_value('aspect', generation_config.aspect)
    precedence.set_base_config_value('size', generation_config.size)
    precedence.set_base_config_value('seed', generation_config.seed)
    precedence.set_base_config_value('batch_size', generation_config.batch_size)
    precedence.set_base_config_value('num_runs', generation_config.num_runs)
    precedence.set_base_config_value('negative_prompt', generation_config.negative_prompt)
