#!/usr/bin/env python3
"""
Dreadnaught Refactored - Main Entry Point with Integrated Precedence System
Clean, modular image generation system for Draw Things API
Now with centralized configuration precedence management
"""
import argparse
import sys
from pathlib import Path
from typing import List, Optional, Tuple, Any

from core.config_manager import ConfigManager
from core.model_manager import ModelManager
from core.prompt_manager import PromptManager, PromptTemplate

from utils.prompt_template_generator import add_prex_argument, handle_prex_command
from utils.logger import setup_logger, get_logger
from utils.validation import validate_environment

# Error handling system is properly integrated
from core.error_handling import (
    OperationResult, ErrorDetail, ErrorCategory, ErrorSeverity,
    DreadnaughtException, ValidationError, ConfigurationError, APIError,
    log_operation_result
)

import traceback

def show_full_traceback(exc_type, exc_value, exc_tb):
    print("\n" + "="*80)
    print("FULL EXCEPTION TRACEBACK:")
    print("="*80)
    traceback.print_exception(exc_type, exc_value, exc_tb)
    print("="*80)
    
    # Show the exact line
    if exc_tb:
        tb = exc_tb
        while tb.tb_next:
            tb = tb.tb_next
        frame = tb.tb_frame
        print(f"\nCrashed in file: {frame.f_code.co_filename}")
        print(f"Line number: {frame.f_lineno}")
        print(f"Function: {frame.f_code.co_name}")
        print(f"Local vars: {list(frame.f_locals.keys())}")
    print("="*80 + "\n")

sys.excepthook = show_full_traceback


class GenerationPlanner:
    """Plans and validates generation runs before execution."""
    
    def __init__(self, config_manager: ConfigManager, model_manager: ModelManager, prompt_manager: PromptManager):
        self.config = config_manager
        self.model_manager = model_manager
        self.prompt_manager = prompt_manager
    
    def _create_cfg_test_plan(self, cfg_test_prompts: List[Any], args: argparse.Namespace) -> Tuple[List[Any], List[Tuple[str, Any]], str]:
        """Create a CFG test run plan for multiple prompts."""
        logger = get_logger(__name__)

        # Validate all model overrides exist (allow inactive models for CFG testing)
        for prompt in cfg_test_prompts:
            model_name = prompt.model_override
            if not self.model_manager.validate_model_override(model_name, include_inactive=True):
                raise RuntimeError(f"CFG test mode: Model '{model_name}' for prompt '{prompt.key}' not found in model configs")

        # All prompts with their individual models
        prompts = cfg_test_prompts

        # Collect unique models (for strategy display)
        unique_models = list(set(p.model_override for p in cfg_test_prompts))

        # Get CFG values from first prompt (they should all be the same when applied via UI)
        cfg_values = self.prompt_manager.generate_cfg_test_values(cfg_test_prompts[0])

        if len(unique_models) == 1:
            strategy = f"CFG test mode: {len(prompts)} prompts × {len(cfg_values)} CFG values ({cfg_values[0]}-{cfg_values[-1]}) with model '{unique_models[0]}'"
        else:
            strategy = f"CFG test mode: {len(prompts)} prompts × {len(cfg_values)} CFG values ({cfg_values[0]}-{cfg_values[-1]}) with {len(unique_models)} models"

        logger.info(f"🧪 {strategy}")

        # Return prompts - models will be determined per-prompt from model_override
        return prompts, [(unique_models[0], {})], strategy
    
    def _create_steps_test_plan(self, steps_test_prompt, args: argparse.Namespace) -> Tuple[List[Any], List[Tuple[str, Any]], str]:
        """Create a STEPS test run plan."""
        logger = get_logger(__name__)
        
        # Validate that the model override exists
        model_name = steps_test_prompt.model_override
        if not self.model_manager.validate_model_override(model_name):
            raise RuntimeError(f"STEPS test mode: Model '{model_name}' not found in model configs")
        
        # Single prompt, single model
        prompts = [steps_test_prompt]
        models = [(model_name, {})]
        
        # Generate STEPS values for testing
        steps_values = self.prompt_manager.generate_steps_test_values(steps_test_prompt)
        
        strategy = f"STEPS test mode: {len(steps_values)} STEPS values from {steps_values[0]} to {steps_values[-1]} with model '{model_name}'"
        
        logger.info(f"🧪 {strategy}")
        
        return prompts, models, strategy
    
    def create_run_plan(self, args: argparse.Namespace) -> Tuple[List[Any], List[Tuple[str, Any]], str]:
        """Create a complete run plan with prompts, models, and strategy."""
        logger = get_logger(__name__)
        
        # NEW: Check for test mode (CFG or STEPS) with priority logic
        test_mode, test_prompts = (None, []) if getattr(args, 'ignore_test_modes', False) else self.prompt_manager.is_test_mode_enabled()

        if test_mode == 'cfg':
            logger.info(f"🧪 CFG Test Mode: {len(test_prompts)} prompts")
            return self._create_cfg_test_plan(test_prompts, args)
        elif test_mode == 'steps':
            # Steps test still uses single prompt for now
            logger.info(f"🧪 STEPS Test Mode: {len(test_prompts)} prompts")
            return self._create_steps_test_plan(test_prompts[0], args)
        
        # Original logic for normal mode
        prompt_pool = self.prompt_manager.get_all_prompts(
            nsfw_mode=args.nsfw_mode
        ) if getattr(args, 'all_prompts', False) else self.prompt_manager.get_active_prompts(
            nsfw_mode=args.nsfw_mode,
            respect_eg_override=getattr(args, 'eg_override', False)
        )

        if not prompt_pool:
            raise RuntimeError("No prompts found for the selected run mode")
        
        # Determine model selection strategy
        strategy, selected_models = self._determine_model_strategy(prompt_pool, args)

        if not selected_models:
            raise RuntimeError("No valid models found")

        if getattr(args, 'all_prompts', False):
            strategy = f"all prompts + {strategy}"

        return prompt_pool, selected_models, strategy

    def _determine_model_strategy(self, active_prompts: List[Any], args: argparse.Namespace) -> Tuple[str, List[Tuple[str, Any]]]:
        """Determine which models to use and why, with modelOverrideCount support."""
        logger = get_logger(__name__)
        
        # 🔧 FIX: Check for model override from prompts FIRST
        model_override = None if getattr(args, 'all_prompts', False) else self.prompt_manager.get_model_override_from_prompts(active_prompts)
        
        if model_override:
            # Validate the override model exists
            if not self.model_manager.validate_model_override(model_override):
                logger.warning(f"⚠️  Model override '{model_override}' not in active models - ignoring override, using normal model selection")
                # Fall through to normal selection below
            else:
                # 🆕 NEW: Check for modelOverrideCount
                override_count = self._get_model_override_count(active_prompts, model_override)

                # Create multiple entries for the same model if count > 1
                selected = [(model_override, {}) for _ in range(override_count)]

                if override_count > 1:
                    strategy = f"prompt model override: {model_override} × {override_count} runs"
                    logger.info(f"🎯 Using model override from prompt: {model_override} ({override_count} runs)")
                else:
                    strategy = f"prompt model override: {model_override}"
                    logger.info(f"🎯 Using model override from prompt: {model_override}")

                return strategy, selected
        
        # CLI model override (second priority)
        if args.model_name:
            available_models = self.model_manager.get_available_models()
            if args.model_name not in available_models:
                raise RuntimeError(f"Requested model '{args.model_name}' not available")
            selected = [(args.model_name, {})]
            strategy = f"CLI model override: {args.model_name}"
            logger.info(f"🎯 Using CLI model override: {args.model_name}")
            return strategy, selected
        
        # 🔧 FIX: Check sweep_models setting for fallback behavior
        available_models = self.model_manager.get_available_models()
        
        if not available_models:
            raise RuntimeError("No available models found")
        
        # Check sweep_models setting from args (respects config.json default)
        if args.sweep_models:
            # Model sweep mode - use all models
            selected = [(model, {}) for model in available_models]
            strategy = f"model sweep: {len(selected)} models"
            logger.info(f"🔄 Using model sweep: {len(selected)} models")
        else:
            # Single model mode - use only first model
            selected = [(available_models[0], {})]
            strategy = f"single model: {available_models[0]}"
            logger.info(f"📌 Using single model (no sweep): {available_models[0]}")
        
        return strategy, selected

    def _get_model_override_count(self, active_prompts: List[Any], model_override: str) -> int:
        """Get the modelOverrideCount for the prompt that has the model override."""
        logger = get_logger(__name__)
        
        # Find the prompt that has this model override
        for prompt in active_prompts:
            if hasattr(prompt, 'model_override') and prompt.model_override == model_override:
                # Check if it has a count specified
                if hasattr(prompt, 'model_override_count') and prompt.model_override_count is not None:
                    try:
                        count = int(prompt.model_override_count)
                        if count < 1:
                            logger.warning(f"Invalid modelOverrideCount {count} in prompt '{prompt.key}', using 1")
                            return 1
                        if count > 50:  # Reasonable safety limit
                            logger.warning(f"modelOverrideCount {count} is very high in prompt '{prompt.key}', limiting to 50")
                            return 50
                        return count
                    except (ValueError, TypeError):
                        logger.warning(f"Invalid modelOverrideCount '{prompt.model_override_count}' in prompt '{prompt.key}', using 1")
                        return 1
        
        # Default to 1 if no count specified
        return 1


class GenerationSummary:
    """Handles logging of generation runs and results."""
    
    @staticmethod
    def log_run_plan(prompts: List[Any], models: List[Tuple[str, Any]],
                     num_passes: int, strategy: str, dry_run: bool, config_manager: ConfigManager) -> None:
        """Log the complete run plan with precedence information."""
        logger = get_logger(__name__)
        
        total_generations = len(prompts) * len(models) * num_passes
        
        logger.info("[START] Generation Run Plan:")
        logger.info(f"   • Strategy: {strategy}")
        logger.info(f"   • {len(prompts)} active prompts")
        logger.info(f"   • {len(models)} models: {[m[0] for m in models[:3]]}{'...' if len(models) > 3 else ''}")
        logger.info(f"   • {num_passes} passes per prompt/model combination")
        logger.info(f"   • {total_generations} total generations")
        
        # Show precedence configuration status
        precedence_overrides = config_manager.precedence.get_all_overrides()
        if precedence_overrides:
            logger.info("[CONFIG] Active configuration precedence:")
            for setting, override in precedence_overrides.items():
                logger.info(f"   • {setting}: {override}")
        else:
            logger.info("[CONFIG] Using base configuration (no overrides)")
        
        if dry_run:
            logger.info("[DRY-RUN] No API calls will be made")
    
    @staticmethod
    def log_results(results: List[Any]) -> int:
        """Log final results and return exit code."""
        logger = get_logger(__name__)
        
        successful = sum(1 for r in results if r.success)
        total = len(results)
        
        logger.info(f"[SUCCESS] Generation complete: {successful}/{total} successful")
        
        if successful < total:
            failed_results = [r for r in results if not r.success]
            failed_models = set(r.model_name for r in failed_results)
            failed_prompts = set(r.prompt_key for r in failed_results)
            
            logger.warning(f"[WARNING] Failed generations:")
            logger.warning(f"   • Models with failures: {', '.join(list(failed_models)[:5])}")
            logger.warning(f"   • Prompts with failures: {', '.join(list(failed_prompts)[:5])}")
        
        return 0 if successful > 0 else 1


def parse_arguments() -> argparse.Namespace:
    """Parse command line arguments with sensible defaults and hires fix support."""
    parser = argparse.ArgumentParser(
        description="Dreadnaught AI Image Generation System",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python refactored_main.py                              # Generate seed files (default)
  python refactored_main.py --generate                   # Generate seeds AND call API
  python refactored_main.py --dry-run                    # Preview plan without any files
  python refactored_main.py --model-name flux_schnell    # Use specific model
  python refactored_main.py --num-runs 3 --verbose      # 3 passes with verbose output
  python refactored_main.py --hires-fix --first-stage 512x512  # Enable hires fix
  python refactored_main.py --no-sweep                   # Use only first model (no sweep)
        """
    )
    
    # Model selection
    parser.add_argument("--model-name", type=str,
                       help="Use specific model (overrides sweep_models)")
    parser.add_argument("--no-sweep", action="store_false", dest="sweep_models",
                       default=True,  # Default to True (sweep enabled) unless --no-sweep is used
                       help="Disable model sweep mode (use only first model)")
    
    # Generation control
    parser.add_argument("--num-runs", type=int, default=1,
                       help="Number of passes to run")
    parser.add_argument("--nsfw-mode", choices=["both", "sfw_only", "nsfw_only"],
                       default="both", help="NSFW filtering mode")
    
    # Hires fix options
    parser.add_argument("--hires-fix", action="store_true",
                       help="Enable hires fix for higher quality upscaling")
    parser.add_argument("--first-stage", type=str, metavar="WIDTHxHEIGHT",
                       help="First stage size for hires fix (e.g., 512x512)")
    parser.add_argument("--hires-strength", type=float, metavar="0.1-1.0",
                       help="Hires fix strength (0.1-1.0, default 0.7)")
    
    parser.add_argument("--face-restoration", type=str, metavar="MODEL_FILE",
                       help="Enable face restoration using specified model (e.g., restoreformer_v1.0_f16.ckpt)")

    # Timing controls
    parser.add_argument("--generation-delay", type=float,
                       help="Delay in seconds between individual generations")
    parser.add_argument("--batch-delay", type=float,
                       help="Delay in seconds between passes/batches")
    parser.add_argument("--model-delay", type=float,
                       help="Extra delay when switching models")
    parser.add_argument("--api-timeout", type=float,
                       help="Override API timeout (seconds)")
    
    # Execution mode options
    parser.add_argument("--generate", action="store_true",
                       help="Call Draw Things API to generate images (default: seed-only mode)")
    parser.add_argument("--dry-run", action="store_true",
                       help="Preview what would be generated without creating any files")
    parser.add_argument("--export-prompts", action="store_true",
                       help="Write prompts/negatives to JSONL file (no seed files)")
    parser.add_argument("--export-format", choices=["jsonl", "prompt-file"],
                       default="jsonl",
                       help="Export format for --export-prompts (default: jsonl)")
    parser.add_argument("--export-file", type=Path,
                       help="Optional export file path for prompt export")
    parser.add_argument("--overwrite-export-file", action="store_true",
                       help="Overwrite export file at the start of the run instead of appending")
    parser.add_argument("--ignore-test-modes", action="store_true",
                       help="Ignore CFG/STEPS test-mode branching and use the normal active prompt pool")
    parser.add_argument("--all-prompts", action="store_true",
                       help="Run against all prompts instead of only active prompts")
    parser.add_argument("--seed-output-dir", type=Path,
                       help="Output directory for seed files (default: ~/Vaults/flatline-codex/_images/seeds)")
    parser.add_argument("--verbose", "-v", action="count", default=0,
                       help="Increase verbosity (use -vv for debug)")
    parser.add_argument("--config", type=Path, help="Custom config file path")
    parser.add_argument("--show-precedence", action="store_true",
                       help="Show detailed precedence information and exit")
    
    add_prex_argument(parser)

    return parser.parse_args()


def check_api_connectivity(config_manager: ConfigManager, model_manager: ModelManager, api_mode: bool = False) -> None:
    """Check API connectivity only when API calls will be made (--generate flag)."""
    if not api_mode:
        return  # Skip API check unless we're making API calls
    
    logger = get_logger(__name__)
    
    try:
        if hasattr(model_manager, 'check_api_connectivity'):
            api_ok = model_manager.check_api_connectivity()
        else:
            # Fallback method
            import requests
            response = requests.get(config_manager.api.base_url, timeout=5)
            api_ok = 200 <= response.status_code < 500
            
        if not api_ok:
            logger.error("[ERROR] Draw Things API not reachable. Is the server running?")
            logger.error(f"   Attempted to connect to: {config_manager.api.base_url}")
            raise APIError(
                message="API connectivity check failed",
                suggested_fix="Check that Draw Things is running and API server is enabled"
            )
            
    except Exception as e:
        logger.error(f"[ERROR] API connectivity check failed: {e}")
        logger.error(f"   Attempted to connect to: {config_manager.api.base_url}")
        raise APIError(
            message=f"API connectivity check failed: {e}",
            suggested_fix="Check that Draw Things is running and API server is enabled"
        )


def initialize_pipeline(config_manager: ConfigManager, model_manager: ModelManager,
                       prompt_manager: PromptManager, dry_run: bool,
                       export_prompts: bool, export_file: Optional[Path],
                       export_format: str = "jsonl", overwrite_export_file: bool = False,
                       seed_mode: bool = True, seed_output_dir: Optional[Path] = None,
                       ignore_test_modes: bool = False,
                       api_mode: bool = False):
    """Initialize the generation pipeline with proper error handling.

    Args:
        seed_mode: Generate seed files (True by default)
        api_mode: Make API calls to Draw Things (False by default, requires --generate flag)
    """
    logger = get_logger(__name__)

    try:
        # Use the integrated pipeline with precedence system
        from core.generation_pipeline import GenerationPipeline

        pipeline = GenerationPipeline(
            config_manager=config_manager,
            model_manager=model_manager,
            prompt_manager=prompt_manager,
            dry_run=dry_run,
            export_prompts=export_prompts,
            export_file=export_file,
            export_format=export_format,
            overwrite_export_file=overwrite_export_file,
            seed_mode=seed_mode,
            seed_output_dir=str(seed_output_dir) if seed_output_dir else None,
            ignore_test_modes=ignore_test_modes,
            api_mode=api_mode
        )

        logger.debug("Using integrated GenerationPipeline with precedence system")
        return pipeline

    except ImportError as e:
        logger.error(f"Failed to import GenerationPipeline: {e}")
        raise ConfigurationError(
            message=f"Failed to import GenerationPipeline: {e}",
            suggested_fix="Ensure core.generation_pipeline module is available"
        )


def show_precedence_debug_info(config_manager: ConfigManager, prompt_manager: PromptManager) -> None:
    """Show detailed precedence information and exit."""
    logger = get_logger(__name__)
    
    logger.info("[DEBUG] Configuration Precedence Debug Information")
    logger.info("=" * 60)
    
    # Show precedence hierarchy
    logger.info("[INFO] Precedence Hierarchy (lowest to highest):")
    logger.info("   1. Base Config (config.json)")
    logger.info("   2. Model Preferences (preferred_model_configs_v2.py)")
    logger.info("   3. Per-Prompt Overrides (go_prompts.py)")
    logger.info("   4. CLI Arguments (command line flags)")
    logger.info("")
    
    # Show tracked settings
    tracked_settings = config_manager.precedence._tracked_settings
    logger.info(f"[CONFIG] Settings managed by precedence system: {', '.join(tracked_settings)}")
    logger.info("")
    
    # Show current overrides
    current_overrides = config_manager.precedence.get_all_overrides()
    if current_overrides:
        logger.info("[ACTIVE] Current active overrides:")
        for setting, override in current_overrides.items():
            logger.info(f"   • {setting}: {override}")
    else:
        logger.info("[DEFAULT] No active overrides - using base configuration")
    logger.info("")
    
    # Show prompt manager precedence info
    try:
        prompt_debug = prompt_manager.get_precedence_debug_info()
        logger.info("[PROMPT] Prompt Manager Precedence Status:")
        logger.info(f"   • CLI overrides detected: {list(prompt_debug['cli_overrides'].keys())}")
        
        # Show unified resolver statistics if available
        if 'unified_resolver' in prompt_debug:
            resolver_info = prompt_debug['unified_resolver']
            unified_stats = resolver_info.get('unified_resolver_stats', {})
            
            logger.info("")
            logger.info("[RESOLVER] Unified Resolver Capabilities:")
            logger.info(f"   • Basic variables available: {unified_stats.get('basic_variables', 0)}")
            logger.info(f"   • Prompt sets available: {unified_stats.get('prompt_sets', 0)}")
            logger.info(f"   • Active coherent selections: {unified_stats.get('coherent_selections_active', 0)}")
            
            available_sets = unified_stats.get('available_prompt_sets', [])
            if available_sets:
                logger.info(f"   • Available prompt sets: {', '.join(available_sets[:5])}{'...' if len(available_sets) > 5 else ''}")
            
            selected_sets = unified_stats.get('coherent_sets_selected', [])
            if selected_sets:
                logger.info(f"   • Coherent sets selected: {', '.join(selected_sets)}")
            
            logger.info(f"   • Total resolution sources: {resolver_info.get('total_resolution_sources', 'unknown')}")
        else:
            logger.info("")
            logger.warning("[WARNING] Unified resolver debug info not available")
    except AttributeError:
        logger.warning("[WARNING] Prompt manager precedence debug not available")
    
    logger.info("")
    logger.info("[SUCCESS] Precedence system integration complete")


def main() -> int:
    """Main entry point with integrated precedence system."""
    args = parse_arguments()

    # Determine execution mode:
    # - Default: seed_mode=True (generate seed files only)
    # - --generate: seed_mode=True + API calls
    # - --dry-run: no files, no API
    # - --export-prompts: JSONL only, no seeds, no API
    seed_mode = not args.export_prompts and not args.dry_run  # Seeds by default
    api_mode = getattr(args, 'generate', False)  # API only if --generate

    # Set up logging based on verbosity
    logger = setup_logger(args.verbose)

    if handle_prex_command(args):
        return 0  # Exit successfully after showing template

    try:
        # Validate environment and dependencies
        validate_environment()
        
        # Initialize core components
        config_manager = ConfigManager(config_path=args.config)
        model_manager = ModelManager(config_manager)
        prompt_manager = PromptManager(config_manager, model_manager)  # Pass model_manager for natural_language flag
        
        # Apply CLI overrides using integrated precedence system
        config_manager.apply_cli_overrides(args)
        
        # Validate configuration using unified error system
        validation_result = config_manager.validate()
        if not validation_result.success:
            logger.error("Configuration validation failed:")
            for error in validation_result.errors:
                if error.severity == ErrorSeverity.FATAL:
                    logger.critical(f"FATAL: {error}")
                    return 1
                else:
                    logger.error(f"ERROR: {error}")
                    if error.suggested_fix:
                        logger.info(f"  Suggestion: {error.suggested_fix}")
            
            # Continue if no fatal errors
            if validation_result.has_fatal_errors():
                return 1
        
        # Show warnings if any
        if validation_result.has_warnings():
            logger.warning("Configuration warnings:")
            for warning in validation_result.warnings:
                logger.warning(f"WARNING: {warning}")
                if warning.suggested_fix:
                    logger.info(f"  Suggestion: {warning.suggested_fix}")

        # Show precedence debug info if requested
        if args.show_precedence:
            show_precedence_debug_info(config_manager, prompt_manager)
            return 0
        
        # Show model availability stats
        model_stats = model_manager.get_model_stats()
        logger.info(f"Model availability: {model_stats['active_count']} active, {model_stats['inactive_count']} inactive")
        
        if model_stats['inactive_models']:
            logger.info(f"Inactive models: {', '.join(model_stats['inactive_models'])}")
        
        # Check API connectivity (only when --generate is passed)
        check_api_connectivity(config_manager, model_manager, api_mode)

        # Create generation plan
        planner = GenerationPlanner(config_manager, model_manager, prompt_manager)
        active_prompts, selected_models, strategy = planner.create_run_plan(args)

        # Log the plan with precedence information
        GenerationSummary.log_run_plan(
            prompts=active_prompts,
            models=selected_models,
            num_passes=args.num_runs,
            strategy=strategy,
            dry_run=args.dry_run,
            config_manager=config_manager
        )

        # Initialize generation pipeline
        # seed_mode=True by default (unless dry_run or export_prompts)
        # api_mode=True only when --generate is passed
        pipeline = initialize_pipeline(
            config_manager, model_manager, prompt_manager,
            args.dry_run, args.export_prompts, args.export_file,
            export_format=args.export_format,
            overwrite_export_file=args.overwrite_export_file,
            seed_mode=seed_mode,
            seed_output_dir=args.seed_output_dir,
            ignore_test_modes=args.ignore_test_modes,
            api_mode=api_mode
        )
        
        # Execute generation runs
        results = pipeline.run_generation_batch(
            prompts=active_prompts,
            models=selected_models,
            num_passes=args.num_runs
        )
        
        # Report results and return appropriate exit code
        return GenerationSummary.log_results(results)
        
    except DreadnaughtException as e:
        logger.error(f"Application error: {e.error_detail}")
        if e.error_detail.suggested_fix:
            logger.info(f"Suggested fix: {e.error_detail.suggested_fix}")
        return 1
        
    except KeyboardInterrupt:
        logger.info("Generation interrupted by user")
        return 130
        
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        if args.verbose >= 2:
            logger.exception("Full traceback:")
        return 1


if __name__ == "__main__":
    sys.exit(main())
