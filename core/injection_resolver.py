"""
Refactored InjectionResolver - Unified Prompt Set Resolution System
Consolidates all prompt set resolution logic into a clean, maintainable system
"""
import re
import random
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
from enum import Enum

from core.config_manager import ConfigManager
from utils.logger import get_logger

logger = get_logger(__name__)


class PromptSetType(Enum):
    """Types of prompt set resolution strategies."""
    GENERIC_PROMPT_SET = "generic"      # New unified prompt sets (starwars_action, king_subject, etc.)
    SIMPLE_VARIABLE = "simple"         # Basic tag_to_array variables
    SPECIAL_HANDLER = "special"        # Special cases like {this_band}


@dataclass
class PromptSetConfig:
    """Configuration for a prompt set's coherence behavior."""
    coherent: bool = True
    specific_key: Optional[str] = None
    
    @classmethod
    def from_runtime_config(cls, runtime_config, set_prefix: str) -> 'PromptSetConfig':
        """Create config from runtime settings."""
        coherent_attr = f"{set_prefix}_coherent"
        key_attr = f"{set_prefix}_key"
        
        return cls(
            coherent=getattr(runtime_config, coherent_attr, True),
            specific_key=getattr(runtime_config, key_attr, None)
        )


@dataclass
class ResolutionResult:
    """Result of placeholder resolution with metadata."""
    value: str
    source_type: PromptSetType
    source_detail: str = ""
    
    def is_missing(self) -> bool:
        """Check if resolution failed."""
        return self.value.startswith("[MISSING:") or self.value.startswith("[UNKNOWN_SET:")


class UnifiedPromptSetResolver:
    """Unified resolver for all prompt set types with clean dispatch logic."""
    
    def __init__(self, config_manager: ConfigManager):
        self.config = config_manager
        self._variable_cache = {}
        self._prompt_sets_cache = {}
        self._coherent_selections = {}  # Cache for coherent selections
        
        self._load_data_sources()
    
    def _load_data_sources(self):
        """Load all data sources with proper error handling."""
        # Load basic variables
        try:
            from rsrc.dt_vars import tag_to_array
            self._variable_cache = tag_to_array.copy()
            logger.debug(f"Loaded {len(self._variable_cache)} basic variables")
        except ImportError as e:
            logger.warning(f"Failed to load basic variables: {e}")
            self._variable_cache = {}
        
        # Load modern prompt sets
        try:
            from rsrc.dt_vars import prompt_sets
            self._prompt_sets_cache = prompt_sets.copy()
            logger.debug(f"Loaded {len(self._prompt_sets_cache)} prompt sets")
        except ImportError as e:
            logger.warning(f"Failed to load prompt sets: {e}")
            self._prompt_sets_cache = {}
    
    def resolve_placeholder(self, key: str, context: Dict[str, Any] = None) -> ResolutionResult:
        """Main entry point for placeholder resolution with unified dispatch."""
        if context is None:
            context = {}
        
        # Check context override first
        if key in context:
            value = context[key]
            if isinstance(value, (list, tuple)):
                return ResolutionResult(
                    value=random.choice(value),
                    source_type=PromptSetType.SIMPLE_VARIABLE,
                    source_detail="context override"
                )
            return ResolutionResult(
                value=str(value),
                source_type=PromptSetType.SIMPLE_VARIABLE,
                source_detail="context override"
            )
        
        # Determine resolution strategy and dispatch
        strategy = self._determine_resolution_strategy(key)
        
        if strategy == PromptSetType.SPECIAL_HANDLER:
            return self._resolve_special_handler(key)
        elif strategy == PromptSetType.GENERIC_PROMPT_SET:
            return self._resolve_generic_prompt_set(key)
        elif strategy == PromptSetType.SIMPLE_VARIABLE:
            return self._resolve_simple_variable(key)
        else:
            return ResolutionResult(
                value=f"[MISSING:{key}]",
                source_type=PromptSetType.SIMPLE_VARIABLE,
                source_detail="no resolution strategy found"
            )
    
    def _determine_resolution_strategy(self, key: str) -> PromptSetType:
        """Determine which resolution strategy to use for a key."""
        # Special handlers first
        if key in ["this_band"]:
            return PromptSetType.SPECIAL_HANDLER
        
        # Check for prompt set pattern (contains underscore)
        if "_" in key:
            set_prefix, field = key.rsplit("_", 1)
            
            # Check modern prompt sets
            if set_prefix in self._prompt_sets_cache:
                return PromptSetType.GENERIC_PROMPT_SET
            
        # Default to simple variable lookup
        return PromptSetType.SIMPLE_VARIABLE
    
    def _resolve_special_handler(self, key: str) -> ResolutionResult:
        """Handle special cases like {this_band}."""
        if key == "this_band":
            try:
                from rsrc.preferred_model_configs_v2 import players, build_band_description
                
                if self.config.runtime.shuffle_band:
                    shuffled = list(players)
                    random.shuffle(shuffled)
                    band_desc = build_band_description(shuffled)
                else:
                    band_desc = build_band_description(players)
                
                return ResolutionResult(
                    value=band_desc,
                    source_type=PromptSetType.SPECIAL_HANDLER,
                    source_detail=f"band_builder({'shuffled' if self.config.runtime.shuffle_band else 'ordered'})"
                )
            except Exception as e:
                logger.warning(f"Failed to build band description: {e}")
                return ResolutionResult(
                    value="rock band performing on stage",
                    source_type=PromptSetType.SPECIAL_HANDLER,
                    source_detail="fallback band description"
                )
        
        return ResolutionResult(
            value=f"[MISSING:{key}]",
            source_type=PromptSetType.SPECIAL_HANDLER,
            source_detail="unknown special handler"
        )
    
    def _resolve_generic_prompt_set(self, key: str) -> ResolutionResult:
        """Resolve modern unified prompt sets (starwars_action, king_subject, etc.)."""
        set_prefix, field = key.rsplit("_", 1)
        
        if set_prefix not in self._prompt_sets_cache:
            return ResolutionResult(
                value=f"[UNKNOWN_SET:{set_prefix}]",
                source_type=PromptSetType.GENERIC_PROMPT_SET,
                source_detail=f"set '{set_prefix}' not found"
            )
        
        prompt_set = self._prompt_sets_cache[set_prefix]
        config = PromptSetConfig.from_runtime_config(self.config.runtime, set_prefix)
        
        if config.coherent:
            # Coherent mode - use same entry for all fields from this set
            return self._resolve_coherent_prompt_set(set_prefix, field, prompt_set, config)
        else:
            # Madlibs mode - mix different entries
            return self._resolve_madlibs_prompt_set(set_prefix, field, prompt_set)
    
    def _resolve_coherent_prompt_set(self, set_prefix: str, field: str,
                                   prompt_set: Dict, config: PromptSetConfig) -> ResolutionResult:
        """Resolve prompt set in coherent mode (same entry for all fields)."""
        # Check if we already selected an entry for this set
        if set_prefix not in self._coherent_selections:
            if config.specific_key and config.specific_key in prompt_set:
                # Use specific key if configured
                selected_entry = prompt_set[config.specific_key]
                source_detail = f"coherent mode using specific key '{config.specific_key}'"
            else:
                # Random selection
                selected_entry = random.choice(list(prompt_set.values()))
                source_detail = "coherent mode random selection"
            
            self._coherent_selections[set_prefix] = {
                'entry': selected_entry,
                'source_detail': source_detail
            }
        
        selection_info = self._coherent_selections[set_prefix]
        selected_entry = selection_info['entry']
        
        if field in selected_entry:
            return ResolutionResult(
                value=selected_entry[field],
                source_type=PromptSetType.GENERIC_PROMPT_SET,
                source_detail=f"{set_prefix}: {selection_info['source_detail']}"
            )
        else:
            return ResolutionResult(
                value=f"[MISSING_FIELD:{field}]",
                source_type=PromptSetType.GENERIC_PROMPT_SET,
                source_detail=f"{set_prefix}: field '{field}' not in selected entry"
            )
    
    def _resolve_madlibs_prompt_set(self, set_prefix: str, field: str,
                                  prompt_set: Dict) -> ResolutionResult:
        """Resolve prompt set in madlibs mode (mix different entries)."""
        entries_with_field = [entry for entry in prompt_set.values() if field in entry]
        
        if entries_with_field:
            selected_entry = random.choice(entries_with_field)
            return ResolutionResult(
                value=selected_entry[field],
                source_type=PromptSetType.GENERIC_PROMPT_SET,
                source_detail=f"{set_prefix}: madlibs mode random mix"
            )
        else:
            return ResolutionResult(
                value=f"[MISSING_FIELD:{field}]",
                source_type=PromptSetType.GENERIC_PROMPT_SET,
                source_detail=f"{set_prefix}: no entries contain field '{field}'"
            )
    
    def _resolve_simple_variable(self, key: str) -> ResolutionResult:
        """Resolve simple variables from tag_to_array."""
        if key in self._variable_cache:
            values = self._variable_cache[key]
            if isinstance(values, (list, tuple)) and values:
                return ResolutionResult(
                    value=random.choice(values),
                    source_type=PromptSetType.SIMPLE_VARIABLE,
                    source_detail=f"tag_to_array: {len(values)} options"
                )
            elif isinstance(values, str):
                return ResolutionResult(
                    value=values,
                    source_type=PromptSetType.SIMPLE_VARIABLE,
                    source_detail="tag_to_array: single value"
                )
        
        return ResolutionResult(
            value=f"[MISSING:{key}]",
            source_type=PromptSetType.SIMPLE_VARIABLE,
            source_detail="not found in tag_to_array"
        )
    
    def resolve_all_placeholders(self, template) -> Dict[str, ResolutionResult]:
        """Resolve all placeholders in a template to concrete values with metadata."""
        placeholders = template.extract_placeholders()
        resolved = {}
        
        for placeholder in placeholders:
            resolved[placeholder] = self.resolve_placeholder(placeholder)
        
        return resolved
    
    def clear_coherent_selections(self):
        """Clear coherent selections (useful for testing or new generation runs)."""
        self._coherent_selections.clear()
    
    def get_resolution_stats(self) -> Dict[str, Any]:
        """Get statistics about resolution capabilities."""
        return {
            "basic_variables": len(self._variable_cache),
            "prompt_sets": len(self._prompt_sets_cache),
            "coherent_selections_active": len(self._coherent_selections),
            "available_prompt_sets": list(self._prompt_sets_cache.keys()),
            "coherent_sets_selected": list(self._coherent_selections.keys())
        }


# Updated InjectionResolver that uses the unified system
class InjectionResolver:
    """Legacy interface that delegates to the unified resolver."""
    
    def __init__(self, config_manager: ConfigManager):
        self.config = config_manager
        self.unified_resolver = UnifiedPromptSetResolver(config_manager)
    
    def resolve_placeholder(self, key: str, context: Dict[str, Any] = None) -> str:
        """Resolve a single placeholder (legacy interface)."""
        result = self.unified_resolver.resolve_placeholder(key, context)
        
        if result.is_missing():
            logger.warning(f"Unresolvable placeholder '{key}' - {result.source_detail}")
        else:
            logger.debug(f"Resolved '{key}' = '{result.value[:50]}...' ({result.source_detail})")
        
        return result.value
    
    def resolve_all_placeholders(self, template) -> Dict[str, str]:
        """Resolve all placeholders in a template (legacy interface)."""
        results = self.unified_resolver.resolve_all_placeholders(template)
        
        # Convert to legacy format (strings only)
        legacy_results = {}
        failed_resolutions = []
        
        for placeholder, result in results.items():
            legacy_results[placeholder] = result.value
            if result.is_missing():
                failed_resolutions.append((placeholder, result.source_detail))
        
        # Log resolution summary
        if failed_resolutions:
            logger.warning(f"Failed to resolve {len(failed_resolutions)} placeholders:")
            for placeholder, reason in failed_resolutions:
                logger.warning(f"  • {placeholder}: {reason}")
        
        successful = len(results) - len(failed_resolutions)
        logger.debug(f"Placeholder resolution: {successful}/{len(results)} successful")
        
        return legacy_results
    
    def get_resolver_debug_info(self) -> Dict[str, Any]:
        """Get debug information about the resolver state."""
        stats = self.unified_resolver.get_resolution_stats()
        
        return {
            "unified_resolver_stats": stats,
            "legacy_interface": True,
            "total_resolution_sources": (
                stats["basic_variables"] +
                stats["prompt_sets"] +
                1  # special handlers
            )
        }
