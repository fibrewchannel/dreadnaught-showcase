"""
Prompt management and template processing - Now with Unified Resolver System
Handles prompt loading, filtering, and field resolution
Integrated with both ConfigurationPrecedence and UnifiedPromptSetResolver
"""
import re
import random
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass

from core.config_manager import ConfigManager
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ProcessedPrompt:
    """A prompt after all processing and field resolution."""
    key: str
    final_text: str
    negative_prompt: str
    model_override: Optional[str] = None
    aspect: Optional[str] = None
    size: Optional[str] = None
    metadata: Dict[str, Any] = None
    
    # New field for tracking precedence integration
    precedence_applied: bool = False
    
    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


class PromptTemplate:
    
    def __init__(self, key: str, template_data: Dict[str, Any]):
    
        # NEW: CFG Test Mode settings (EXISTING - keep as is)
        self.test_cfg_min = template_data.get("testCFGmin")
        self.test_cfg_max = template_data.get("testCFGmax")
        self.test_cfg_steps = template_data.get("testCFGsteps")
        
        self.face_restoration = template_data.get("faceRestoration")

        # NEW: STEPS Test Mode settings (ADD THESE LINES)
        self.test_steps_min = template_data.get("testSTEPSmin")
        self.test_steps_max = template_data.get("testSTEPSmax")
        self.test_steps_steps = template_data.get("testSTEPSsteps")
        self.test_steps_seed = template_data.get("testSTEPSseed")

        self.negative_style = template_data.get("negativeStyle", "photoreal")  # default fallback
        
        self.test_cfg_seed = template_data.get("testCFGseed")
        self.test_cfg_seeds = template_data.get("testCFGseeds", 1)  # Grid mode: number of seeds to test

        self.key = key
        self.raw_data = template_data.copy()

        # Category from database
        self.category = template_data.get("category")

        self.eg_override = template_data.get("egOverride", False)

        # Extract core components
        self.subject = template_data.get("subject", "")
        self.action = template_data.get("action", "")
        self.environment = template_data.get("environment", "")
        self.medium = template_data.get("medium", "")
        self.lighting = template_data.get("lighting", "")
        self.camera = template_data.get("camera", "")
        self.mood = template_data.get("mood", "")
        self.color = template_data.get("color", "")
        self.quality = template_data.get("quality", "")
        
        # Metadata
        self.active = template_data.get("active", False)
        self.nsfw = template_data.get("nsfw", False)
        self.model_override = template_data.get("modelOverride")

        self.aspect = template_data.get("aspect")
        self.size = template_data.get("size")
        self.neg_prompt = template_data.get("negPrompt")  # Direct negative prompt
        self.negative_override = template_data.get("negPromptOverride")  # Override (higher priority)
        
        # Controls and advanced settings
        self.use_controls = template_data.get("useControls", False)

        # CFG Test Mode settings
        self.test_cfg_min = template_data.get("testCFGmin")
        self.test_cfg_max = template_data.get("testCFGmax")
        self.test_cfg_steps = template_data.get("testCFGsteps")
        
        self.strength = template_data.get("strength")  # ADD THIS

    
    def get_field_order(self) -> List[str]:
        """Get the order of fields for assembly."""
        return [
            "subject", "action", "environment", "medium",
            "lighting", "camera", "mood", "color", "quality"
        ]
    
    def extract_placeholders(self) -> set:
        """Extract all {placeholder} tokens from all template fields."""
        placeholders = set()
        pattern = re.compile(r'\{([^}]+)\}')
        
        for field_name in self.get_field_order():
            field_value = getattr(self, field_name, "")
            if isinstance(field_value, str):
                placeholders.update(pattern.findall(field_value))
                
        return placeholders


# Import the unified resolver system
from core.injection_resolver import UnifiedPromptSetResolver, InjectionResolver


class PromptAssembler:
    """Assembles final prompts from templates and resolved placeholders."""

    def __init__(self, config_manager: ConfigManager, model_manager=None):
        self.config = config_manager
        self.model_manager = model_manager  # For natural_language flag lookup
        # Use the new unified resolver instead of the old one
        self.resolver = InjectionResolver(config_manager)

    def assemble_prompt(self, template: PromptTemplate, model_name: Optional[str] = None) -> ProcessedPrompt:
        """Assemble a complete prompt from template with model-aware field selection."""
        # Clear coherent selections for each new prompt to ensure fresh randomization
        if hasattr(self.resolver, 'unified_resolver'):
            pass
        
        # Resolve all placeholders using the unified system
        injections = self.resolver.resolve_all_placeholders(template)
        
        # Apply substitutions to each field - use model-aware field order
        field_order = self._get_model_aware_field_order(template, model_name)
        processed_fields = {}
        
        for field_name in field_order:
            field_value = getattr(template, field_name, "")
            if isinstance(field_value, str):
                processed_fields[field_name] = self._substitute_placeholders(field_value, injections)
            else:
                processed_fields[field_name] = str(field_value) if field_value else ""
        
        # Assemble final text with model-aware field selection
        final_text = self._assemble_field_text(processed_fields, template, model_name)
        
        # Clean up the text
        final_text = self._clean_prompt_text(final_text)
        
        # Resolve negative prompt using precedence system
        negative_prompt = self._resolve_negative_prompt_with_precedence(template)
        
        # Get resolver debug info for metadata
        resolver_debug = self.resolver.get_resolver_debug_info() if hasattr(self.resolver, 'get_resolver_debug_info') else {}
        
        return ProcessedPrompt(
            key=template.key,
            final_text=final_text,
            negative_prompt=negative_prompt,
            model_override=template.model_override,
            aspect=template.aspect,
            size=template.size,
            precedence_applied=True,
            metadata={
                "nsfw": template.nsfw,
                "use_controls": template.use_controls,
                "injections": injections,
                "negative_style": template.negative_style,
                "resolver_stats": resolver_debug.get("unified_resolver_stats", {}),
                "model_name": model_name,  # Track which model was used
                "field_order": field_order  # Track which fields were used
            }
        )

    def _substitute_placeholders(self, text: str, injections: Dict[str, str]) -> str:
        """Replace {placeholders} in text with resolved values."""
        def replace_func(match):
            key = match.group(1)
            return injections.get(key, f"[MISSING:{key}]")
        
        return re.sub(r'\{([^}]+)\}', replace_func, text)
    
    def _is_natural_language_model(self, model_name: Optional[str]) -> bool:
        """Check if model uses natural language (prose) style prompts."""
        if not model_name or not self.model_manager:
            logger.debug(f"[NL] No model_name={model_name} or model_manager={self.model_manager is not None}")
            return False

        model_config = self.model_manager.get_model_config(model_name)
        if model_config:
            is_nl = getattr(model_config, 'natural_language', False)
            logger.debug(f"[NL] Model {model_name}: natural_language={is_nl}")
            return is_nl
        logger.debug(f"[NL] No config found for model {model_name}")
        return False

    def _assemble_field_text(self, fields: Dict[str, str], template: PromptTemplate, model_name: Optional[str] = None) -> str:
        """Assemble fields into final prompt text with model-aware field selection."""
        # Check if model uses natural language (Qwen, HiDream, etc.)
        is_natural = self._is_natural_language_model(model_name)
        if is_natural:
            logger.info(f"🌿 Using natural language assembly for model {model_name}")
            return self._assemble_natural_language_text(fields, template)

        # Tag-based assembly (default for most models)
        logger.debug(f"Using tag-based assembly for model {model_name}")
        return self._assemble_tag_based_text(fields, template, model_name)

    def _assemble_tag_based_text(self, fields: Dict[str, str], template: PromptTemplate, model_name: Optional[str] = None) -> str:
        """Assemble fields as comma-separated tags (default for most models)."""
        parts = []

        # Get model-specific field order
        field_order = self._get_model_aware_field_order(template, model_name)

        for field_name in field_order:
            value = fields.get(field_name, "").strip()
            if value and not value.startswith("[MISSING:"):
                parts.append(value)

        # Join with commas and clean up
        text = ", ".join(parts)
        return text.strip()

    def _assemble_natural_language_text(self, fields: Dict[str, str], template: PromptTemplate) -> str:
        """Assemble fields as flowing prose for natural language models (Qwen, HiDream).

        Natural language models work better with full sentences rather than comma-separated tags.
        """
        parts = []

        # Subject + action as a sentence
        subject = fields.get("subject", "").strip()
        action = fields.get("action", "").strip()
        if subject and action:
            parts.append(f"{subject} {action}")
        elif subject:
            parts.append(subject)
        elif action:
            parts.append(action)

        # Environment as context
        environment = fields.get("environment", "").strip()
        if environment and not environment.startswith("[MISSING:"):
            # Add contextual connector
            if not environment.lower().startswith(("in ", "at ", "on ", "within ", "inside ")):
                parts.append(f"in {environment}")
            else:
                parts.append(environment)

        # Lighting and atmosphere
        lighting = fields.get("lighting", "").strip()
        if lighting and not lighting.startswith("[MISSING:"):
            parts.append(f"with {lighting}")

        # Camera/perspective
        camera = fields.get("camera", "").strip()
        if camera and not camera.startswith("[MISSING:"):
            parts.append(f"viewed from {camera}")

        # Mood
        mood = fields.get("mood", "").strip()
        if mood and not mood.startswith("[MISSING:"):
            parts.append(f"evoking a {mood} feeling")

        # Color palette
        color = fields.get("color", "").strip()
        if color and not color.startswith("[MISSING:"):
            parts.append(f"featuring {color}")

        # Medium/style - append as-is
        medium = fields.get("medium", "").strip()
        if medium and not medium.startswith("[MISSING:"):
            parts.append(medium)

        # Quality - append as-is
        quality = fields.get("quality", "").strip()
        if quality and not quality.startswith("[MISSING:"):
            parts.append(quality)

        # Join with natural connectors
        text = ". ".join(parts) if parts else ""
        # Clean up multiple periods
        text = text.replace("..", ".").replace(". .", ".")
        return text.strip()

    def _get_model_aware_field_order(self, template: PromptTemplate, model_name: Optional[str] = None) -> List[str]:
        """Get field order based on model style for prompt compression."""
        # If no model specified, use template's default order
        if not model_name:
            return template.get_field_order()
        
        # Try to get model style and corresponding field order
        try:
            # Import the model style mapping and field order function
            from rsrc.dt_vars import model_prompt_style_map, get_prompt_fields_for_style
            
            # Get model style
            model_style = model_prompt_style_map.get(model_name)
            if model_style:
                # Get model-specific field order
                model_field_order = get_prompt_fields_for_style(model_style)
                logger.debug(f"Using {model_style} field order for model {model_name}: {model_field_order}")
                return model_field_order
            else:
                logger.debug(f"No style mapping found for model {model_name}, using default order")
        
        except ImportError as e:
            logger.warning(f"Could not load model style mapping: {e}")
        except Exception as e:
            logger.warning(f"Error getting model-aware field order: {e}")
        
        # Fallback to template's default order
        return template.get_field_order()


    def _clean_prompt_text(self, text: str) -> str:
        """Clean up prompt text - remove artifacts, normalize punctuation."""
        if not text:
            return "abstract composition, high detail"
        
        # Remove sentinel values
        text = re.sub(r'\[(?:BAD|MISSING|EMPTY):[^\]]+\]', '', text)
        
        # Clean up punctuation
        text = re.sub(r'\s+,', ',', text)  # " ," -> ","
        text = re.sub(r',\s*,+', ', ', text)  # ", ," -> ", "
        text = re.sub(r'\.\s*\.+', '.', text)  # ".." -> "."
        text = re.sub(r',\s*\.', '.', text)  # ", ." -> "."
        text = re.sub(r'\s{2,}', ' ', text)  # collapse spaces
        
        # Ensure proper ending
        text = text.strip(' ,.')
        if text and not text.endswith('.'):
            text += '.'
        
        return text
    
    def _resolve_negative_prompt_with_precedence(self, template: PromptTemplate) -> str:
        """
        Resolve negative prompt using the precedence system.
        This method integrates with the ConfigurationPrecedence class.

        Priority (highest to lowest):
        1. negPromptOverride (complete override)
        2. negPrompt (direct negative from template)
        3. Style-based negative (from negative_style)
        4. Base config negative
        """
        # If template has an explicit negative override, use it directly (highest priority)
        if template.negative_override:
            self.config.precedence.set_prompt_template_value(
                'negative_prompt',
                template.negative_override,
                template.key
            )
        # If template has a direct negPrompt, register it with precedence
        elif template.neg_prompt:
            self.config.precedence.set_prompt_template_value(
                'negative_prompt',
                template.neg_prompt,
                template.key
            )

        # Get style-based default negative prompt
        style_based_negative = self._get_style_based_negative_prompt(template.negative_style)

        # Use precedence system to resolve final negative prompt
        final_negative = self.config.precedence.get_negative_prompt_with_precedence(
            base_negative=style_based_negative,
            zero_negative_flag=self.config.runtime.zero_negative_prompt
        )

        return final_negative
    
    def _get_style_based_negative_prompt(self, style: str) -> str:
        """Get style-based negative prompt from dt_vars."""
        try:
            from rsrc.dt_vars import negative_prompts
            return negative_prompts.get(style, "")
        except ImportError:
            logger.warning(f"Could not load negative prompts for style: {style}")
            return ""


class PromptManager:
    """Main prompt management interface with precedence and unified resolver integration."""
    
    def _is_valid_steps_test_prompt(self, prompt: PromptTemplate) -> bool:
        """Check if a prompt has valid STEPS test settings."""
        # All three fields must be set
        if prompt.test_steps_min is None or prompt.test_steps_max is None or prompt.test_steps_steps is None:
            return False
        
        try:
            steps_min = int(prompt.test_steps_min)
            steps_max = int(prompt.test_steps_max)
            steps_count = int(prompt.test_steps_steps)
            
            # Validate ranges (hard-coded for now, can move to constants later)
            if not (1 <= steps_min <= 150):
                logger.warning(f"⌒ STEPS test: testSTEPSmin={steps_min} outside valid range (1-150)")
                return False
                
            if not (1 <= steps_max <= 150):
                logger.warning(f"⌒ STEPS test: testSTEPSmax={steps_max} outside valid range (1-150)")
                return False
                
            if steps_min >= steps_max:
                logger.warning(f"⌒ STEPS test: testSTEPSmin={steps_min} must be < testSTEPSmax={steps_max}")
                return False
                
            if not (2 <= steps_count <= 20):
                logger.warning(f"⌒ STEPS test: testSTEPSsteps={steps_count} outside valid range (2-20)")
                return False
            
            # Check that modelOverride is set and valid
            if not prompt.model_override:
                logger.warning(f"⌒ STEPS test: prompt '{prompt.key}' missing modelOverride")
                return False
            
            logger.info(f"✅ STEPS test valid: {prompt.key} - STEPS {steps_min}-{steps_max} in {steps_count} steps with {prompt.model_override}")
            return True
            
        except (ValueError, TypeError) as e:
            logger.warning(f"⌒ STEPS test: Invalid numeric values in prompt '{prompt.key}': {e}")
            return False

    def generate_steps_test_values(self, prompt: PromptTemplate) -> List[int]:
        """Generate the STEPS values to test for a given prompt."""
        steps_min = int(prompt.test_steps_min)
        steps_max = int(prompt.test_steps_max)
        steps_count = int(prompt.test_steps_steps)
        
        if steps_count == 1:
            return [steps_min]
        
        # Generate evenly spaced INTEGER values from min to max
        step_size = (steps_max - steps_min) / (steps_count - 1)
        steps_values = [int(steps_min + (i * step_size)) for i in range(steps_count)]
        
        # Ensure we don't have duplicates and maintain proper range
        steps_values = list(set(steps_values))  # Remove duplicates
        steps_values.sort()  # Sort to maintain order
        
        # If we lost values due to rounding, pad back up to requested count
        if len(steps_values) < steps_count:
            # Add intermediate values to reach target count
            while len(steps_values) < steps_count and steps_values[-1] < steps_max:
                next_val = steps_values[-1] + 1
                if next_val <= steps_max:
                    steps_values.append(next_val)
                else:
                    break
        
        logger.info(f"🧪 STEPS test values: {steps_values}")
        return steps_values

    def is_test_mode_enabled(self) -> Tuple[Optional[str], List['PromptTemplate']]:
        """
        Check if any active prompts have valid test settings.
        Returns ('cfg', [prompts]) or ('steps', [prompts]) or (None, [])

        Priority: CFG test takes precedence over STEPS test.
        Returns ALL prompts that have valid settings for the detected mode.
        """
        active_prompts = self.get_active_prompts(nsfw_mode="both")

        cfg_prompts = []
        steps_prompts = []

        for prompt in active_prompts:
            if self._is_valid_cfg_test_prompt(prompt):
                cfg_prompts.append(prompt)
            elif self._is_valid_steps_test_prompt(prompt):
                steps_prompts.append(prompt)

        # CFG takes priority if any prompts have valid CFG settings
        if cfg_prompts:
            logger.info(f"🧪 CFG Test Mode: {len(cfg_prompts)} prompts with valid settings")
            for p in cfg_prompts:
                logger.info(f"  - {p.key} (model: {p.model_override})")
            return 'cfg', cfg_prompts
        elif steps_prompts:
            logger.info(f"🧪 STEPS Test Mode: {len(steps_prompts)} prompts with valid settings")
            for p in steps_prompts:
                logger.info(f"  - {p.key} (model: {p.model_override})")
            return 'steps', steps_prompts

        return None, []

    def __init__(self, config_manager: ConfigManager, model_manager=None):
        self.config = config_manager
        self.model_manager = model_manager  # For natural_language flag lookup
        self.assembler = PromptAssembler(config_manager, model_manager)
        self._prompt_cache = {}
        self._load_prompts()
    
    def _load_prompts(self):
        """Load prompt templates from kernel.db with UI state overrides."""
        import sqlite3
        import json

        db_path = Path(__file__).parent.parent / "kernel.db"

        try:
            conn = sqlite3.connect(str(db_path))
            conn.row_factory = sqlite3.Row  # Access columns by name
            cursor = conn.cursor()

            cursor.execute("SELECT * FROM prompts")
            rows = cursor.fetchall()
            conn.close()

            # Convert DB rows to prompt dict format
            prompts_dict = {}
            for row in rows:
                key = row['key']
                prompts_dict[key] = {
                    'category': row['category'],
                    'active': bool(row['active']),
                    'template': row['template'],
                    'subject': row['subject'],
                    'action': row['action'],
                    'environment': row['environment'],
                    'camera': row['camera'],
                    'medium': row['medium'],
                    'lighting': row['lighting'],
                    'mood': row['mood'],
                    'color': row['color'],
                    'quality': row['quality'],
                    'aspect': row['aspect'],
                    'size': row['size'],
                    'negPrompt': row['neg_prompt'],
                    'negPromptOverride': row['neg_prompt_override'],
                    'modelOverride': row['model_override'],
                    'testCFGmin': row['test_cfg_min'],
                    'testCFGmax': row['test_cfg_max'],
                    'testCFGsteps': row['test_cfg_steps'],
                    'testCFGseed': row['test_cfg_seed'],
                    'testCFGseeds': row['test_cfg_seeds'],
                }

            logger.info(f"Loaded {len(prompts_dict)} prompts from kernel.db")

            # Apply UI state overrides if state.json exists
            state_file = Path(__file__).parent.parent / "webui" / "state.json"
            if state_file.exists():
                state = json.loads(state_file.read_text())
                for key, overrides in state.get("prompts", {}).items():
                    if key in prompts_dict:
                        prompts_dict[key].update(overrides)
                logger.info(f"Applied {len(state.get('prompts', {}))} UI state overrides")

            self._prompt_cache = {
                key: PromptTemplate(key, data)
                for key, data in prompts_dict.items()
            }
            logger.info(f"Loaded {len(self._prompt_cache)} prompt templates")

        except sqlite3.Error as e:
            logger.error(f"Database error loading prompts: {e}")
            # Fallback to go_prompts.py if DB fails
            self._load_prompts_fallback()
        except Exception as e:
            logger.error(f"Failed to load prompts from DB: {e}")
            self._load_prompts_fallback()

    def _load_prompts_fallback(self):
        """Fallback: Load prompts from go_prompts.py if DB unavailable."""
        try:
            from rsrc.go_prompts import go_prompts
            import json

            state_file = Path(__file__).parent.parent / "webui" / "state.json"
            if state_file.exists():
                state = json.loads(state_file.read_text())
                for key, overrides in state.get("prompts", {}).items():
                    if key in go_prompts:
                        go_prompts[key].update(overrides)

            self._prompt_cache = {
                key: PromptTemplate(key, data)
                for key, data in go_prompts.items()
            }
            logger.warning(f"Fallback: Loaded {len(self._prompt_cache)} prompts from go_prompts.py")
        except ImportError as e:
            logger.error(f"Failed to load go_prompts fallback: {e}")
            self._prompt_cache = {}
    
    def get_active_prompts(self,
                          nsfw_mode: str = "both",
                          specific_keys: Optional[List[str]] = None,
                          respect_eg_override: bool = True) -> List[PromptTemplate]:
        """Get list of active prompt templates."""
        if specific_keys:
            # Return specific prompts if requested
            return [self._prompt_cache[key] for key in specific_keys if key in self._prompt_cache]
        
        # Handle egOverride logic (from your original system)
        if respect_eg_override and self.config.runtime.eg_override:
            # Find prompts with egOverride=True
            override_prompts = [t for t in self._prompt_cache.values() if t.eg_override]
            if override_prompts:
                # Apply NSFW filter to override prompts
                filtered_overrides = []
                for template in override_prompts:
                    if nsfw_mode == "sfw_only" and template.nsfw:
                        continue
                    elif nsfw_mode == "nsfw_only" and not template.nsfw:
                        continue
                    filtered_overrides.append(template)
                
                if filtered_overrides:
                    # Return only the first override prompt (your original behavior)
                    return [filtered_overrides[0]]
        
        # Normal active selection with NSFW filtering
        active_prompts = []
        for template in self._prompt_cache.values():
            if not template.active:
                continue
                
            # Apply NSFW filtering
            if nsfw_mode == "sfw_only" and template.nsfw:
                continue
            elif nsfw_mode == "nsfw_only" and not template.nsfw:
                continue
                
            active_prompts.append(template)
        
        return active_prompts
    
    def get_prompt_by_key(self, key: str) -> Optional[PromptTemplate]:
        """Get a specific prompt template by key."""
        return self._prompt_cache.get(key)

    def get_all_prompts(self, nsfw_mode: str = "both") -> List[PromptTemplate]:
        """Get all prompts, regardless of active flag, with optional NSFW filtering."""
        prompts = []
        for template in self._prompt_cache.values():
            if nsfw_mode == "sfw_only" and template.nsfw:
                continue
            elif nsfw_mode == "nsfw_only" and not template.nsfw:
                continue
            prompts.append(template)
        return prompts
    
    def process_prompt(self, template: PromptTemplate) -> ProcessedPrompt:
        """Process a template into a final prompt with precedence integration."""
        return self.assembler.assemble_prompt(template)
    
    def process_prompts(self, templates: List[PromptTemplate]) -> List[ProcessedPrompt]:
        """Process multiple templates into final prompts."""
        return [self.process_prompt(template) for template in templates]
    
    def get_prompt_count(self, nsfw_mode: str = "both") -> Dict[str, int]:
        """Get counts of available prompts."""
        total = len(self._prompt_cache)
        active = len(self.get_active_prompts(nsfw_mode="both"))
        nsfw_filtered = len(self.get_active_prompts(nsfw_mode=nsfw_mode))
        
        return {
            "total": total,
            "active": active,
            "after_nsfw_filter": nsfw_filtered
        }
        
    def is_cfg_test_mode_enabled(self) -> Tuple[bool, Optional[PromptTemplate]]:
        """
        Check if any active prompt has valid CFG test settings.
        Returns (True, prompt_template) if CFG test mode should be used.
        
        UPDATED: Now uses the unified test mode detection with priority logic.
        """
        test_mode, prompt = self.is_test_mode_enabled()
        return test_mode == 'cfg', prompt if test_mode == 'cfg' else None
        
    def get_model_override_from_prompts(self, prompts: List[PromptTemplate]) -> Optional[str]:
        """Check if any prompt has a modelOverride and return the first valid one."""
        for prompt in prompts:
            if prompt.model_override:
                # 🆕 NEW: Also log the count if present
                if hasattr(prompt, 'model_override_count') and prompt.model_override_count:
                    logger.info(f"Found modelOverride '{prompt.model_override}' with count {prompt.model_override_count} in prompt '{prompt.key}'")
                else:
                    logger.info(f"Found modelOverride '{prompt.model_override}' in prompt '{prompt.key}'")
                return prompt.model_override
        return None

    def _is_valid_cfg_test_prompt(self, prompt: PromptTemplate) -> bool:
        """Check if a prompt has valid CFG test settings."""
        # All three fields must be set
        if prompt.test_cfg_min is None or prompt.test_cfg_max is None or prompt.test_cfg_steps is None:
            return False
        
        try:
            cfg_min = float(prompt.test_cfg_min)
            cfg_max = float(prompt.test_cfg_max)
            cfg_steps = int(prompt.test_cfg_steps)
            
            # Validate ranges
            if not (1.0 <= cfg_min <= 15.0):
                logger.warning(f"❌ CFG test: testCFGmin={cfg_min} outside valid range (1.0-15.0)")
                return False
                
            if not (1.0 <= cfg_max <= 15.0):
                logger.warning(f"❌ CFG test: testCFGmax={cfg_max} outside valid range (1.0-15.0)")
                return False
                
            if cfg_min >= cfg_max:
                logger.warning(f"❌ CFG test: testCFGmin={cfg_min} must be < testCFGmax={cfg_max}")
                return False
                
            if not (2 <= cfg_steps <= 20):
                logger.warning(f"❌ CFG test: testCFGsteps={cfg_steps} outside valid range (2-20)")
                return False
            
            # Check that modelOverride is set and valid
            if not prompt.model_override:
                logger.warning(f"❌ CFG test: prompt '{prompt.key}' missing modelOverride")
                return False
            
            logger.info(f"✅ CFG test valid: {prompt.key} - CFG {cfg_min}-{cfg_max} in {cfg_steps} steps with {prompt.model_override}")
            return True
            
        except (ValueError, TypeError) as e:
            logger.warning(f"❌ CFG test: Invalid numeric values in prompt '{prompt.key}': {e}")
            return False

    def generate_cfg_test_values(self, prompt: PromptTemplate) -> List[float]:
        """Generate the CFG values to test for a given prompt."""
        cfg_min = float(prompt.test_cfg_min)
        cfg_max = float(prompt.test_cfg_max)
        cfg_steps = int(prompt.test_cfg_steps)
        
        if cfg_steps == 1:
            return [cfg_min]
        
        # Generate evenly spaced values from min to max
        step_size = (cfg_max - cfg_min) / (cfg_steps - 1)
        cfg_values = [cfg_min + (i * step_size) for i in range(cfg_steps)]
        
        # Round to 2 decimal places for cleaner values
        cfg_values = [round(val, 2) for val in cfg_values]
        
        logger.info(f"🧪 CFG test values: {cfg_values}")
        return cfg_values

    
    def validate_prompts(self) -> List[str]:
        """Validate all loaded prompts and return list of issues."""
        issues = []
        
        if not self._prompt_cache:
            issues.append("No prompts loaded")
            return issues
        
        # Check for required fields
        for key, template in self._prompt_cache.items():
            if not template.subject and not template.action:
                issues.append(f"Prompt '{key}' has no subject or action")
            
            # Check for unresolvable placeholders using the unified resolver
            try:
                placeholders = template.extract_placeholders()
                unified_resolver = self.assembler.resolver.unified_resolver
                
                failed_placeholders = []
                for placeholder in placeholders:
                    result = unified_resolver.resolve_placeholder(placeholder)
                    if result.is_missing():
                        failed_placeholders.append((placeholder, result.source_detail))
                
                if failed_placeholders:
                    for placeholder, reason in failed_placeholders:
                        issues.append(f"Prompt '{key}' has unresolvable placeholder '{placeholder}': {reason}")
                        
            except Exception as e:
                issues.append(f"Prompt '{key}' validation failed: {e}")
        
        return issues
    
    def get_precedence_debug_info(self) -> Dict[str, Any]:
        """Get debug information about precedence state."""
        base_info = {
            "active_overrides": self.config.precedence.get_all_overrides(),
            "precedence_settings_tracked": self.config.precedence._tracked_settings,
            "cli_overrides": {
                setting: self.config.precedence.has_cli_override(setting)
                for setting in self.config.precedence._tracked_settings
            }
        }
        
        # Add unified resolver debug info
        if hasattr(self.assembler.resolver, 'get_resolver_debug_info'):
            base_info["unified_resolver"] = self.assembler.resolver.get_resolver_debug_info()
        
        return base_info
    
    def clear_resolver_cache(self):
        """Clear the unified resolver's coherent selections cache."""
        if hasattr(self.assembler.resolver, 'unified_resolver'):
            self.assembler.resolver.unified_resolver.clear_coherent_selections()
            logger.debug("Cleared unified resolver coherent selections cache")
    
    def get_resolver_stats(self) -> Dict[str, Any]:
        """Get statistics about the resolver's capabilities."""
        if hasattr(self.assembler.resolver, 'unified_resolver'):
            return self.assembler.resolver.unified_resolver.get_resolution_stats()
        return {}

    def get_prompts_by_category(self, category: str, active_only: bool = True) -> List[PromptTemplate]:
        """Get all prompts belonging to a specific category."""
        prompts = []
        for template in self._prompt_cache.values():
            if template.category == category:
                if active_only and not template.active:
                    continue
                prompts.append(template)
        return prompts

    def get_categories(self) -> Dict[str, int]:
        """Get all categories with their prompt counts."""
        categories = {}
        for template in self._prompt_cache.values():
            cat = template.category or "uncategorized"
            categories[cat] = categories.get(cat, 0) + 1
        return dict(sorted(categories.items(), key=lambda x: -x[1]))

    def search_prompts(self, query: str, fields: List[str] = None) -> List[PromptTemplate]:
        """Search prompts by text across specified fields."""
        if fields is None:
            fields = ['subject', 'action', 'environment', 'key', 'category']

        query_lower = query.lower()
        results = []

        for template in self._prompt_cache.values():
            for field in fields:
                value = getattr(template, field, "")
                if value and query_lower in str(value).lower():
                    results.append(template)
                    break  # Don't add same template twice

        return results

    def get_fallback_prompt_skeleton(self,
                                     prompt_key: str = "fallback_prompt_template",
                                     model_name: Optional[str] = None,
                                     style_name: Optional[str] = None) -> str:
        """Return a model/style-aware fallback prompt skeleton template."""
        try:
            from utils.prompt_template_generator import generate_fallback_prompt_template
            return generate_fallback_prompt_template(
                prompt_key=prompt_key,
                model_name=model_name,
                style_name=style_name,
            )
        except Exception as e:
            logger.warning(f"Could not generate fallback prompt skeleton: {e}")
            return ""
