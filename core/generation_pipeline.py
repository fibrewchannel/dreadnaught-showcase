"""
Generation Pipeline - Fixed to use existing working patterns
Core pipeline for executing AI image generation batches
"""

import json
import time
import random
from pathlib import Path
from typing import List, Tuple, Dict, Any, Optional
from dataclasses import dataclass, field

# Import existing modules
from core.api_client import APIClient
from core.prompt_manager import PromptTemplate

# Import unified error handling system
from core.error_handling import (
    DreadnaughtException, ErrorDetail, ErrorCategory, ErrorSeverity,
    OperationResult, APIError
)

from utils.logger import get_logger
logger = get_logger(__name__)


@dataclass
class GenerationResult:
    """Result of a single generation attempt."""
    success: bool
    prompt_key: str
    model_name: str
    output_files: List[str] = field(default_factory=list)
    error_message: str = ""
    response_time: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)


class GenerationExecutor:
    """Core generation execution engine - using existing working pattern."""

    PROMPT_FILE_DELIMITER = "===== DREADNAUGHT PROMPT ENTRY ====="

    def __init__(self, config_manager, model_manager, prompt_manager, api_client,
                 image_processor=None, dry_run=False,
                 export_prompts=False, export_file: Optional[str] = None,
                 export_format: str = "jsonl", overwrite_export_file: bool = False,
                 seed_mode=True, seed_output_dir: Optional[str] = None,
                 ignore_test_modes: bool = False,
                 api_mode=False):
        self.config = config_manager
        self.model_manager = model_manager
        self.prompt_manager = prompt_manager
        self.api_client = api_client
        self.image_processor = image_processor
        self.dry_run = dry_run
        self.export_prompts = export_prompts
        self.export_file = export_file
        self.export_format = export_format
        self.overwrite_export_file = overwrite_export_file
        self.seed_mode = seed_mode
        self.seed_output_dir = seed_output_dir
        self.ignore_test_modes = ignore_test_modes
        self.api_mode = api_mode  # True only when --generate flag is passed

        # Ensure export directory
        if self.export_prompts:
            if export_file:
                out_path = Path(export_file)
            elif self.export_format == "prompt-file":
                out_path = Path(self.config.paths.prompt_export_file)
            else:
                out_path = Path(__file__).resolve().parent.parent / "output" / "prompt_exports.jsonl"
            out_path.parent.mkdir(parents=True, exist_ok=True)
            if self.overwrite_export_file and out_path.exists():
                out_path.unlink()
            self.export_file_path = out_path
        else:
            self.export_file_path = None

        # Initialize seed file generator if in seed mode
        if self.seed_mode:
            from utils.seed_file_generator import SeedFileGenerator
            self.seed_generator = SeedFileGenerator(output_dir=seed_output_dir)
        else:
            self.seed_generator = None

    def execute_single_generation(self, prompt_template, model_name: str, run_id: str) -> GenerationResult:
        """Execute a single generation with model-aware prompt assembly."""
        start_time = time.time()
        
        try:  # ✅ SINGLE try block, properly indented
            # 🔧 FIX: Pass model_name to assembler for compression
            processed_prompt = self.prompt_manager.assembler.assemble_prompt(prompt_template, model_name)

            # 🆕 NEW: Apply prompt-level overrides to precedence system BEFORE getting config
            
            if hasattr(processed_prompt, 'aspect') or hasattr(processed_prompt, 'size'):
                logger.info(f"🎯 Applying prompt overrides: aspect={getattr(processed_prompt, 'aspect', None)}, size={getattr(processed_prompt, 'size', None)}")
                self.config.apply_prompt_overrides(prompt_template.key, processed_prompt)

            # Get generation config with precedence system
            if hasattr(self.config, 'get_final_generation_config'):
                base_config = self.config.get_final_generation_config()
                
                # 🔍 DEBUG LOG
                logger.info(f"🔍 Base config aspect: {base_config.aspect}, size: {base_config.size}")
                
                # Apply model-specific config
                if hasattr(self.model_manager, 'prepare_generation_config'):
                    generation_config = self.model_manager.prepare_generation_config(
                        model_name=model_name,
                        base_config=base_config
                    )
                    
                    # 🔍 DEBUG LOG
                    logger.info(f"🔍 After model prep: aspect={generation_config.aspect}, width={generation_config.width}, height={generation_config.height}")
                else:
                    generation_config = base_config
            else:
                generation_config = self.config.generation

            # Get negative prompt through assembler
            negative_prompt = processed_prompt.negative_prompt

            # Prepare API payload (even if exporting, for reference)
            width, height = self.config.get_canvas_dimensions()
            payload = {
                'prompt': processed_prompt.final_text,
                'negative_prompt': negative_prompt,
                'model': model_name,
                'steps': generation_config.steps,
                'guidance_scale': generation_config.guidance_scale,
                'shift': generation_config.shift,
                'strength': generation_config.strength,
                'batch_size': generation_config.batch_size,
                'sampler': generation_config.sampler,
                'clip_skip': generation_config.clip_skip,
                'width': generation_config.width,
                'height': generation_config.height,
                'seed': generation_config.seed,
            }
            
            if hasattr(generation_config, 'face_restoration') and generation_config.face_restoration:
                payload['faceRestoration'] = generation_config.face_restoration

            if generation_config.hires_fix:
                payload['hires_fix'] = True
                payload['second_stage_strength'] = generation_config.second_stage_strength
                if generation_config.first_stage_size:
                    payload['first_stage_size'] = generation_config.first_stage_size

            # Export-only mode: write prompt/negative to file, skip API
            if self.export_prompts:
                export_path = self._export_prompt(prompt_template.key, processed_prompt, negative_prompt, model_name)
                return GenerationResult(
                    success=True,
                    prompt_key=prompt_template.key,
                    model_name=model_name,
                    output_files=[export_path] if export_path else [],
                    response_time=time.time() - start_time,
                    metadata={
                        "exported_prompt": processed_prompt.final_text,
                        "negative_prompt": negative_prompt,
                        "export_file": str(export_path) if export_path else None,
                        "export_mode": True,
                    }
                )

            # Execute generation (dry run vs real)
            if self.dry_run:
                return self._simulate_generation(prompt_template, model_name, payload, start_time)

            # Default behavior: generate seed file (always, unless in export/dry-run mode)
            seed_result = None
            if self.seed_mode:
                seed_result = self._generate_seed_file(
                    prompt_template=prompt_template,
                    processed_prompt=processed_prompt,
                    negative_prompt=negative_prompt,
                    model_name=model_name,
                    payload=payload,
                    start_time=start_time
                )
                # If NOT in api_mode, return after generating seed file
                if not self.api_mode:
                    return seed_result

            # API mode: call Draw Things API (only when --generate flag is passed)
            if not self.api_mode:
                # No seed mode and no API mode - shouldn't happen, but handle gracefully
                logger.warning("Neither seed_mode nor api_mode enabled - nothing to do")
                return GenerationResult(
                    success=False,
                    prompt_key=prompt_template.key,
                    model_name=model_name,
                    output_files=[],
                    response_time=time.time() - start_time,
                    metadata={"error": "No execution mode enabled"}
                )

            # Use the actual generate_image method
            success, response, error_msg = self.api_client.generate_image(payload)

            if not success:
                error_msg = f"API generation failed: {getattr(response, 'text', 'Unknown error')}"
                logger.error(error_msg)
                return self._create_error_result(prompt_template.key, model_name, error_msg, start_time)
            
            # Process response
            output_files = []
            if self.image_processor:
                try:
                    output_files = self.image_processor.process_response(
                        response=response,
                        run_id=run_id,
                        model_name=model_name,
                        processed_prompt=processed_prompt,
                        payload=payload
                    )
                except Exception as e:
                    logger.error(f"Image processing failed: {e}")
                    # Don't fail the whole generation for processing errors
            
            # Determine success
            has_script_output = len(output_files) > 0
            api_succeeded = success and response.status_code == 200
            generation_success = has_script_output or (not self.image_processor and api_succeeded) or api_succeeded

            # Include seed file in output if both seed and API modes are active
            if seed_result and seed_result.output_files:
                output_files = seed_result.output_files + output_files

            response_time = time.time() - start_time
            return GenerationResult(
                success=generation_success,
                prompt_key=prompt_template.key,
                model_name=model_name,
                output_files=output_files,
                response_time=response_time,
                metadata={
                    "run_id": run_id,
                    "api_success": api_succeeded,
                    "seed_file_generated": seed_result is not None,
                    "script_processing": self.image_processor is not None,
                    "files_processed_by_script": len(output_files)
                }
            )
            
        except DreadnaughtException:
            # Re-raise our custom exceptions
            raise
        except Exception as e:
            error_msg = f"Generation execution failed: {str(e)}"
            logger.exception(f"Unexpected error in generation: {e}")
            return self._create_error_result(prompt_template.key, model_name, error_msg, start_time)

    def _simulate_generation(self, prompt_template, model_name: str, payload: Dict[str, Any], start_time: float) -> GenerationResult:
        """Simulate generation for dry run mode."""
        time.sleep(0.1)  # Brief pause to simulate work
        
        # Create mock output files
        run_id = f"dry_run_{int(time.time())}"
        mock_files = [f"dry_run_{prompt_template.key}_{model_name}_{run_id}.png"]
        
        return GenerationResult(
            success=True,
            prompt_key=prompt_template.key,
            model_name=model_name,
            output_files=mock_files,
            response_time=time.time() - start_time,
            metadata={
                "run_id": run_id,
                "dry_run": True,
                "payload_keys": list(payload.keys())
            }
        )

    def _export_prompt(self, prompt_key: str, processed_prompt, negative_prompt: str, model_name: str) -> Optional[str]:
        """Append prompt data to the selected export format."""
        if not self.export_file_path:
            return None

        try:
            with self.export_file_path.open("a", encoding="utf-8") as f:
                if self.export_format == "prompt-file":
                    negative_meta = " ".join((negative_prompt or "").split())
                    f.write(
                        f"{self.PROMPT_FILE_DELIMITER}\n"
                        f"prompt_key: {prompt_key}\n"
                        f"model: {model_name}\n"
                        f"timestamp: {int(time.time())}\n"
                        f"negative_prompt: {negative_meta}\n"
                        f"prompt:\n{processed_prompt.final_text.rstrip()}\n"
                    )
                    logger.info(f"[PROMPT-FILE] Wrote: {prompt_key} -> {self.export_file_path}")
                else:
                    record = {
                        "prompt_key": prompt_key,
                        "model": model_name,
                        "prompt": processed_prompt.final_text,
                        "negative_prompt": negative_prompt,
                        "timestamp": int(time.time()),
                    }
                    f.write(json.dumps(record, ensure_ascii=False) + "\n")
                    logger.info(f"[EXPORT] Wrote JSONL: {prompt_key} -> {self.export_file_path}")
            return str(self.export_file_path)
        except Exception as e:
            logger.error(f"Failed to export prompt to {self.export_file_path}: {e}")
            return None

    def _generate_seed_file(self, prompt_template, processed_prompt, negative_prompt: str,
                            model_name: str, payload: Dict[str, Any], start_time: float) -> GenerationResult:
        """Generate a placeholder PNG with Draw Things EXIF metadata."""
        if not self.seed_generator:
            return self._create_error_result(
                prompt_template.key, model_name,
                "Seed generator not initialized", start_time
            )

        result = self.seed_generator.generate_seed_file(
            prompt=processed_prompt.final_text,
            negative_prompt=negative_prompt,
            model_name=model_name,
            prompt_key=prompt_template.key,
            payload=payload
        )

        if result.success:
            logger.info(f"[SEED] Generated: {result.output_path}")
            return GenerationResult(
                success=True,
                prompt_key=prompt_template.key,
                model_name=model_name,
                output_files=[result.output_path] if result.output_path else [],
                response_time=time.time() - start_time,
                metadata={
                    "seed_mode": True,
                    "output_path": result.output_path,
                    "prompt_preview": processed_prompt.final_text[:100] + "..."
                }
            )
        else:
            return self._create_error_result(
                prompt_template.key, model_name,
                result.error_message, start_time
            )

    def _create_error_result(self, prompt_key: str, model_name: str, error_msg: str, start_time: float) -> GenerationResult:
        """Create standardized error result."""
        return GenerationResult(
            success=False,
            prompt_key=prompt_key,
            model_name=model_name,
            error_message=error_msg,
            response_time=time.time() - start_time,
            metadata={"error": True}
        )


class GenerationBatch:
    """Handles batch execution of generations."""
    
    def __init__(self, executor: GenerationExecutor):
        self.executor = executor
        
    def _run_cfg_test_batch(self, prompt_template: PromptTemplate, model_tuple: Tuple[str, Any]) -> List[GenerationResult]:
        """Run CFG test batch for a single prompt with multiple CFG values.

        Grid Mode: If test_cfg_seeds > 1, generates a seeds x cfg_values matrix.
        """

        model_name, model_config = model_tuple
        cfg_values = self.executor.prompt_manager.generate_cfg_test_values(prompt_template)

        # CRITICAL: Process prompt ONCE upfront so all CFG values use the same resolved text
        processed_prompt = self.executor.prompt_manager.assembler.assemble_prompt(prompt_template, model_name)
        logger.info(f"🔒 [CFG-TEST] Locked prompt: {processed_prompt.final_text[:80]}...")

        # Grid mode: multiple seeds x CFG values
        num_seeds_raw = getattr(prompt_template, 'test_cfg_seeds', 1) or 1
        num_seeds = int(num_seeds_raw) if num_seeds_raw else 1

        # Generate seeds upfront (or use locked seed if specified)
        if hasattr(prompt_template, 'test_cfg_seed') and prompt_template.test_cfg_seed is not None:
            # Locked seed mode - single seed for all CFG values
            seeds = [int(prompt_template.test_cfg_seed)]
            num_seeds = 1
            logger.info(f"🔒 [CFG-TEST] Using locked seed: {seeds[0]}")
        else:
            # Generate random seeds for grid mode
            import random
            seeds = [random.randint(1, 2147483647) for _ in range(num_seeds)]

        total_generations = len(seeds) * len(cfg_values)

        if num_seeds > 1:
            logger.info(f"🔲 [CFG-GRID] Starting grid: {num_seeds} seeds x {len(cfg_values)} CFG = {total_generations} total for '{prompt_template.key}' with '{model_name}'")
        else:
            logger.info(f"🧪 [CFG-TEST] Starting CFG test: {len(cfg_values)} CFG values for '{prompt_template.key}' with '{model_name}'")

        results = []
        generation_counter = 0

        for seed_idx, seed in enumerate(seeds):
            for cfg_idx, cfg_value in enumerate(cfg_values):
                generation_counter += 1

                # Generate special run ID for CFG test
                if num_seeds > 1:
                    run_id = f"cfg_grid_{prompt_template.key}_{model_name}_s{seed_idx+1}_cfg{cfg_value}_{int(time.time())}"
                    logger.info(f"🔲 [CFG-GRID] [{generation_counter}/{total_generations}] Seed {seed_idx+1}/{num_seeds}, CFG={cfg_value}")
                else:
                    run_id = f"cfg_test_{prompt_template.key}_{model_name}_CFG_{cfg_value}_{int(time.time())}"
                    logger.info(f"🧪 [CFG-TEST] [{generation_counter}/{total_generations}] Testing CFG={cfg_value}")

                # Execute generation with modified CFG and forced seed
                result = self._execute_cfg_test_generation(prompt_template, model_name, cfg_value, run_id, forced_seed=seed, processed_prompt=processed_prompt)
                results.append(result)

                # Log result
                if result.success:
                    logger.info(f"✅ CFG={cfg_value} seed={seed} - {len(result.output_files)} files in {result.response_time:.2f}s")
                else:
                    logger.warning(f"❌ CFG={cfg_value} seed={seed} - {result.error_message}")

                    # Error cooldown
                    error_delay = self.executor.config.runtime.cooldown_on_error
                    if error_delay > 0:
                        logger.debug(f"Error cooldown: {error_delay}s")
                        time.sleep(error_delay)

                # Generation delay (except for last generation)
                if generation_counter < total_generations:
                    gen_delay = self.executor.config.runtime.generation_delay
                    if gen_delay > 0:
                        logger.debug(f"Generation delay: {gen_delay}s")
                        time.sleep(gen_delay)

        # Summary
        successful = sum(1 for r in results if r.success)
        success_rate = (successful / len(results) * 100) if results else 0
        if num_seeds > 1:
            logger.info(f"🔲 [CFG-GRID] Complete: {successful}/{len(results)} successful ({success_rate:.1f}%) - {num_seeds} seeds x {len(cfg_values)} CFG")
        else:
            logger.info(f"🧪 [CFG-TEST] Complete: {successful}/{len(results)} successful ({success_rate:.1f}%)")

        return results

    def _execute_cfg_test_generation(self, prompt_template: PromptTemplate, model_name: str, cfg_value: float, run_id: str, forced_seed: int = None, processed_prompt=None) -> GenerationResult:
        """Execute a single CFG test generation with modified CFG scale.

        Args:
            forced_seed: If provided, use this seed instead of random/locked seed.
                         Used by grid mode to iterate over multiple seeds.
            processed_prompt: Pre-processed prompt to ensure consistent text across CFG grid.
        """
        start_time = time.time()

        try:
            # Use pre-processed prompt if provided (CFG grid mode), otherwise process now
            if processed_prompt is None:
                processed_prompt = self.executor.prompt_manager.assembler.assemble_prompt(prompt_template)

            # Get generation config
            if hasattr(self.executor.config, 'get_final_generation_config'):
                base_config = self.executor.config.get_final_generation_config()

                # Apply model-specific config (allow inactive models for CFG test)
                if hasattr(self.executor.model_manager, 'prepare_generation_config'):
                    model_generation_config = self.executor.model_manager.prepare_generation_config(
                        model_name=model_name,
                        base_config=base_config,
                        include_inactive=True
                    )
                else:
                    model_generation_config = base_config
            else:
                model_generation_config = self.executor.config.generation

            # OVERRIDE: Force the specific CFG value for this test
            model_generation_config.cfg_scale = cfg_value

            # Set seed: forced_seed (grid mode) > test_cfg_seed (locked) > random
            if forced_seed is not None:
                model_generation_config.seed = forced_seed
            elif hasattr(prompt_template, 'test_cfg_seed') and prompt_template.test_cfg_seed is not None:
                model_generation_config.seed = int(prompt_template.test_cfg_seed)
                logger.debug(f"🔒 CFG test using locked seed: {model_generation_config.seed}")

            # Get negative prompt
            negative_prompt = processed_prompt.negative_prompt

            # Apply prompt-level overrides (aspect, size) before getting dimensions
            if hasattr(prompt_template, 'aspect') or hasattr(prompt_template, 'size'):
                self.executor.config.apply_prompt_overrides(prompt_template.key, prompt_template)

            # Get canvas dimensions (respects aspect ratio from prompt/config)
            width, height = self.executor.config.get_canvas_dimensions()

            # Create payload - using the same pattern as your working code
            payload = {
                'prompt': processed_prompt.final_text,
                'negative_prompt': negative_prompt,
                'model': model_name,
                'cfg_scale': cfg_value,  # This is the key override
                'steps': model_generation_config.steps,
                'seed': model_generation_config.seed,
                'width': width,
                'height': height,
                'sampler': getattr(model_generation_config, 'sampler', 'DPM++ 2M Karras'),
                'clip_skip': getattr(model_generation_config, 'clip_skip', 1),
                'shift': getattr(model_generation_config, 'shift', 1.0),
                'strength': 1.0,  # Force full generation (not img2img)
                'cfg_test': True,  # Flag for seed file naming
            }
            
            if hasattr(model_generation_config, 'face_restoration') and model_generation_config.face_restoration:
                payload['faceRestoration'] = model_generation_config.face_restoration

            # ✅ ADD HIRES FIX SUPPORT:
            if model_generation_config.hires_fix:  # ✅ Use the correct variable
                payload['hires_fix'] = True
                payload['second_stage_strength'] = model_generation_config.second_stage_strength
                if model_generation_config.first_stage_size:
                    payload['first_stage_size'] = model_generation_config.first_stage_size


            # Handle dry run mode
            if self.executor.dry_run:
                time.sleep(0.05)  # Brief simulation
                mock_files = [f"cfg_test_{prompt_template.key}_{model_name}_CFG_{cfg_value}_{run_id}.png"]
                return GenerationResult(
                    success=True,
                    prompt_key=prompt_template.key,
                    model_name=model_name,
                    output_files=mock_files,
                    response_time=time.time() - start_time,
                    metadata={"cfg_test": True, "cfg_value": cfg_value, "run_id": run_id, "dry_run": True}
                )

            # Handle export mode (write prompt entries without seeds or API calls)
            if self.executor.export_prompts:
                export_path = self.executor._export_prompt(
                    prompt_template.key,
                    processed_prompt,
                    negative_prompt,
                    model_name
                )
                return GenerationResult(
                    success=True,
                    prompt_key=prompt_template.key,
                    model_name=model_name,
                    output_files=[export_path] if export_path else [],
                    response_time=time.time() - start_time,
                    metadata={
                        "cfg_test": True,
                        "cfg_value": cfg_value,
                        "export_mode": True,
                        "export_file": str(export_path) if export_path else None,
                    }
                )

            # Handle seed mode (generate seed file without API call)
            if self.executor.seed_mode:
                return self.executor._generate_seed_file(
                    prompt_template=prompt_template,
                    processed_prompt=processed_prompt,
                    negative_prompt=negative_prompt,
                    model_name=model_name,
                    payload=payload,
                    start_time=start_time
                )

            # Execute the API call using YOUR actual method signature
            success, response, error_msg = self.executor.api_client.generate_image(payload)

            if not success:
                logger.error(f"CFG test API generation failed: {error_msg}")
                return GenerationResult(
                    success=False,
                    prompt_key=prompt_template.key,
                    model_name=model_name,
                    error_message=f"CFG test API call failed: {error_msg}",
                    response_time=time.time() - start_time,
                    metadata={"cfg_test": True, "cfg_value": cfg_value, "api_error": True}
                )

            # Process outputs using existing logic
            output_files = []
            if self.executor.image_processor:
                try:
                    output_files = self.executor.image_processor.process_response(
                        response=response,
                        run_id=run_id,
                        model_name=model_name,
                        processed_prompt=processed_prompt,
                        payload=payload
                    )
                except Exception as e:
                    logger.error(f"CFG test image processing failed: {e}")
                    # Don't fail the whole generation for processing errors

            # Determine success using the same logic as working code
            has_script_output = len(output_files) > 0
            api_succeeded = success and hasattr(response, 'status_code') and response.status_code == 200
            generation_success = has_script_output or (not self.executor.image_processor and success) or api_succeeded
            
            return GenerationResult(
                success=generation_success,
                prompt_key=prompt_template.key,
                model_name=model_name,
                output_files=output_files,
                response_time=time.time() - start_time,
                metadata={
                    "cfg_test": True,
                    "cfg_value": cfg_value,
                    "run_id": run_id,
                    "api_success": api_succeeded,
                    "script_processing": self.executor.image_processor is not None,
                    "files_processed_by_script": len(output_files)
                }
            )
                
        except Exception as e:
            error_msg = f"CFG test generation failed: {str(e)}"
            logger.exception(f"CFG test error: {e}")
            return GenerationResult(
                success=False,
                prompt_key=prompt_template.key,
                model_name=model_name,
                error_message=error_msg,
                response_time=time.time() - start_time,
                metadata={"cfg_test": True, "cfg_value": cfg_value, "error": True}
            )
            
    def _run_steps_test_batch(self, prompt_template: PromptTemplate, model_tuple: Tuple[str, Any]) -> List[GenerationResult]:
        """Run STEPS test batch for a single prompt with multiple STEPS values."""
        
        model_name, model_config = model_tuple
        steps_values = self.executor.prompt_manager.generate_steps_test_values(prompt_template)
        
        logger.info(f"🧪 [STEPS-TEST] Starting STEPS test: {len(steps_values)} STEPS values for '{prompt_template.key}' with '{model_name}'")
        
        results = []
        
        for i, steps_value in enumerate(steps_values):
            generation_counter = i + 1
            
            # Generate special run ID for STEPS test
            run_id = f"steps_test_{prompt_template.key}_{model_name}_STEPS_{steps_value}_{int(time.time())}"
            
            logger.info(f"🧪 [STEPS-TEST] [{generation_counter}/{len(steps_values)}] Testing STEPS={steps_value}")
            
            # Execute generation with modified STEPS
            result = self._execute_steps_test_generation(prompt_template, model_name, steps_value, run_id)
            results.append(result)
            
            # Log result
            if result.success:
                logger.info(f"✅ [STEPS-TEST] STEPS={steps_value} - {len(result.output_files)} files in {result.response_time:.2f}s")
            else:
                logger.warning(f"❌ [STEPS-TEST] STEPS={steps_value} - {result.error_message}")
                
                # Error cooldown
                error_delay = self.executor.config.runtime.cooldown_on_error
                if error_delay > 0:
                    logger.debug(f"Error cooldown: {error_delay}s")
                    time.sleep(error_delay)
            
            # Generation delay (except for last generation)
            if generation_counter < len(steps_values):
                gen_delay = self.executor.config.runtime.generation_delay
                if gen_delay > 0:
                    logger.debug(f"Generation delay: {gen_delay}s")
                    time.sleep(gen_delay)
        
        # Summary
        successful = sum(1 for r in results if r.success)
        success_rate = (successful / len(results) * 100) if results else 0
        logger.info(f"🧪 [STEPS-TEST] Complete: {successful}/{len(results)} successful ({success_rate:.1f}%)")
        
        return results

    def _execute_steps_test_generation(self, prompt_template: PromptTemplate, model_name: str, steps_value: int, run_id: str) -> GenerationResult:
        """Execute a single STEPS test generation with modified steps."""
        # Use the existing generation logic but override the STEPS value
        start_time = time.time()
        
        try:
            # Process the prompt normally
            processed_prompt = self.executor.prompt_manager.assembler.assemble_prompt(prompt_template)
            
            # Get generation config
            if hasattr(self.executor.config, 'get_final_generation_config'):
                base_config = self.executor.config.get_final_generation_config()

                # Apply model-specific config (allow inactive models for STEPS test)
                if hasattr(self.executor.model_manager, 'prepare_generation_config'):
                    model_generation_config = self.executor.model_manager.prepare_generation_config(
                        model_name=model_name,
                        base_config=base_config,
                        include_inactive=True
                    )
                else:
                    model_generation_config = base_config
            else:
                model_generation_config = self.executor.config.generation
            
            # OVERRIDE: Force the specific STEPS value for this test
            model_generation_config.steps = steps_value
            
            # Use test seed if provided
            if hasattr(prompt_template, 'test_steps_seed') and prompt_template.test_steps_seed is not None:
                model_generation_config.seed = int(prompt_template.test_steps_seed)
                logger.debug(f"🔒 STEPS test using locked seed: {model_generation_config.seed}")

            # Get negative prompt
            negative_prompt = processed_prompt.negative_prompt


            # Create payload for API call
            # 🔧 FIX: Create payload manually
            payload = {
                'prompt': processed_prompt.final_text,
                'negative_prompt': negative_prompt,
                'model': model_name,
                'steps': steps_value,  # This is the key override for STEPS test
                'guidance_scale': model_generation_config.guidance_scale,
                'shift': model_generation_config.shift,
                'strength': model_generation_config.strength,
                'batch_size': model_generation_config.batch_size,
                'sampler': model_generation_config.sampler,
                'clip_skip': model_generation_config.clip_skip,
                'seed': model_generation_config.seed,
                'width': getattr(model_generation_config, 'width', 512),
                'height': getattr(model_generation_config, 'height', 512),
            }
            
            if hasattr(model_generation_config, 'face_restoration') and model_generation_config.face_restoration:
                payload['faceRestoration'] = model_generation_config.face_restoration

            
            # ✅ ADD HIRES FIX SUPPORT:
            if model_generation_config.hires_fix:  # ✅ Use the correct variable
                payload['hires_fix'] = True
                payload['second_stage_strength'] = model_generation_config.second_stage_strength
                if model_generation_config.first_stage_size:
                    payload['first_stage_size'] = model_generation_config.first_stage_size


            # Handle dry run mode
            if self.executor.dry_run:
                time.sleep(0.05)  # Brief simulation
                mock_files = [f"steps_test_{prompt_template.key}_{model_name}_STEPS_{steps_value}_{run_id}.png"]
                return GenerationResult(
                    success=True,
                    prompt_key=prompt_template.key,
                    model_name=model_name,
                    output_files=mock_files,
                    response_time=time.time() - start_time,
                    metadata={"steps_test": True, "steps_value": steps_value, "run_id": run_id, "dry_run": True}
                )
            
            # Handle export mode (write prompt entries without seeds or API calls)
            if self.executor.export_prompts:
                export_path = self.executor._export_prompt(
                    prompt_template.key,
                    processed_prompt,
                    negative_prompt,
                    model_name
                )
                return GenerationResult(
                    success=True,
                    prompt_key=prompt_template.key,
                    model_name=model_name,
                    output_files=[export_path] if export_path else [],
                    response_time=time.time() - start_time,
                    metadata={
                        "steps_test": True,
                        "steps_value": steps_value,
                        "export_mode": True,
                        "export_file": str(export_path) if export_path else None,
                    }
                )

            # Execute real generation using the CORRECT API signature
            # 🔧 FIX: Use the actual generate_image method
            success, response, error_msg = self.executor.api_client.generate_image(payload)

            if not success:
                logger.error(f"STEPS test API generation failed: {getattr(response, 'text', 'Unknown error')}")
                return GenerationResult(
                    success=False,
                    prompt_key=prompt_template.key,
                    model_name=model_name,
                    error_message=f"STEPS test API call failed: {getattr(response, 'text', 'Unknown error')}",
                    response_time=time.time() - start_time,
                    metadata={"steps_test": True, "steps_value": steps_value, "api_error": True}
                )
            
            # Process response using the same pattern as working code
            output_files = []
            if self.executor.image_processor:
                try:
                    output_files = self.executor.image_processor.process_response(
                        response=response,
                        run_id=run_id,
                        model_name=model_name,
                        processed_prompt=processed_prompt,
                        payload=payload
                    )
                except Exception as e:
                    logger.error(f"STEPS test image processing failed: {e}")
                    # Don't fail the whole generation for processing errors
            
            # Determine success using the same logic as working code
            has_script_output = len(output_files) > 0
            api_succeeded = success and response.status_code == 200
            generation_success = has_script_output or (not self.executor.image_processor and api_succeeded) or api_succeeded
            
            return GenerationResult(
                success=generation_success,
                prompt_key=prompt_template.key,
                model_name=model_name,
                output_files=output_files,
                response_time=time.time() - start_time,
                metadata={
                    "steps_test": True,
                    "steps_value": steps_value,
                    "run_id": run_id,
                    "api_success": api_succeeded,
                    "script_processing": self.executor.image_processor is not None,
                    "files_processed_by_script": len(output_files)
                }
            )
                
        except Exception as e:
            error_msg = f"STEPS test generation failed: {str(e)}"
            logger.exception(f"STEPS test error: {e}")
            return GenerationResult(
                success=False,
                prompt_key=prompt_template.key,
                model_name=model_name,
                error_message=error_msg,
                response_time=time.time() - start_time,
                metadata={"steps_test": True, "steps_value": steps_value, "error": True}
            )

    def run_batch(self, prompts: List, models: List[Tuple[str, Any]], num_passes: int = 1) -> List[GenerationResult]:
        """Run batch of generations with CFG and STEPS test mode support."""

        if getattr(self.executor, 'ignore_test_modes', False):
            cfg_test_prompts = []
        else:
            cfg_test_prompts = [p for p in prompts if hasattr(p, 'test_cfg_min') and p.test_cfg_min is not None]

        # Check if ANY prompts have CFG test settings (multi-prompt CFG test mode)
        if cfg_test_prompts:
            logger.info(f"🧪 CFG Test Mode: Processing {len(cfg_test_prompts)} prompts")
            all_results = []
            for prompt in cfg_test_prompts:
                # Each prompt uses its own model_override
                model_name = prompt.model_override
                logger.info(f"  → {prompt.key} with {model_name}")
                results = self._run_cfg_test_batch(prompt, (model_name, {}))
                all_results.extend(results)
            return all_results

        # Check if this is a STEPS test run (still single-prompt for now)
        if (not getattr(self.executor, 'ignore_test_modes', False)
                and len(prompts) == 1
                and hasattr(prompts[0], 'test_steps_min')
                and prompts[0].test_steps_min is not None):
            return self._run_steps_test_batch(prompts[0], models[0])
        
        # Original batch logic for normal mode
        total_generations = len(prompts) * len(models) * num_passes
        logger.info(f"[START] Starting batch: {len(prompts)} prompts × {len(models)} models × {num_passes} passes = {total_generations} total")

        results = []
        generation_counter = 0
        
        for pass_num in range(1, num_passes + 1):
            logger.info(f"[BATCH] Pass {pass_num}/{num_passes}")
            
            for prompt_template in prompts:
                for model_name, model_config in models:
                    generation_counter += 1
                    
                    # Generate run ID
                    run_id = f"{prompt_template.key}_{model_name}_p{pass_num}_{generation_counter}_{int(time.time())}"
                    
                    logger.info(f"[GEN] [{generation_counter}/{total_generations}] '{prompt_template.key}' with '{model_name}'")
                    
                    # Execute generation
                    result = self.executor.execute_single_generation(prompt_template, model_name, run_id)
                    results.append(result)
                    
                    # Log result
                    if result.success:
                        logger.info(f"[SUCCESS] {len(result.output_files)} files in {result.response_time:.2f}s")
                    else:
                        logger.warning(f"[FAILED] {result.error_message}")
                        
                        # Error cooldown
                        error_delay = self.executor.config.runtime.cooldown_on_error
                        if error_delay > 0:
                            logger.debug(f"Error cooldown: {error_delay}s")
                            time.sleep(error_delay)
                    
                    # Generation delay
                    if generation_counter < total_generations:
                        gen_delay = self.executor.config.runtime.generation_delay
                        if gen_delay > 0:
                            logger.debug(f"Generation delay: {gen_delay}s")
                            time.sleep(gen_delay)
        
        # Summary
        successful = sum(1 for r in results if r.success)
        success_rate = (successful / len(results) * 100) if results else 0
        logger.info(f"[COMPLETE] Batch complete: {successful}/{len(results)} successful ({success_rate:.1f}%)")
        
        return results


class GenerationPipeline:
    """Main pipeline coordinator using existing working patterns."""

    def __init__(self, config_manager, model_manager, prompt_manager, dry_run=False,
                 export_prompts: bool = False, export_file: Optional[Path] = None,
                 export_format: str = "jsonl", overwrite_export_file: bool = False,
                 seed_mode: bool = True, seed_output_dir: Optional[str] = None,
                 ignore_test_modes: bool = False,
                 api_mode: bool = False):
        self.config = config_manager
        self.model_manager = model_manager
        self.prompt_manager = prompt_manager
        self.dry_run = dry_run
        self.export_prompts = export_prompts
        self.export_file = export_file
        self.export_format = export_format
        self.overwrite_export_file = overwrite_export_file
        self.seed_mode = seed_mode
        self.seed_output_dir = seed_output_dir
        self.ignore_test_modes = ignore_test_modes
        self.api_mode = api_mode  # True only when --generate flag is passed

        # Component references
        self.api_client = None
        self.image_processor = None
        self.executor = None
        self.batch_runner = None

        # Initialize pipeline
        self._initialize_pipeline()
        
    def _initialize_pipeline(self):
        """Initialize the generation pipeline components."""
        try:
            logger.info("[INIT] Initializing generation pipeline...")

            # Initialize API components only when --generate flag is passed
            if self.api_mode and not self.dry_run and not self.export_prompts:
                self._initialize_real_components()
                logger.info("[API] API mode enabled - will generate seed files AND call Draw Things API")
            else:
                if self.dry_run:
                    logger.info("[DRY-RUN] Preview mode - no files generated, no API calls")
                elif self.export_prompts:
                    logger.info(f"[EXPORT] Export mode - writing prompts as {self.export_format}")
                elif self.seed_mode:
                    logger.info("[SEED] Default mode - generating seed files only (use --generate for API calls)")

            # Create executor
            self.executor = GenerationExecutor(
                config_manager=self.config,
                model_manager=self.model_manager,
                prompt_manager=self.prompt_manager,
                api_client=self.api_client,
                image_processor=self.image_processor,
                dry_run=self.dry_run,
                export_prompts=self.export_prompts,
                export_file=str(self.export_file) if self.export_file else None,
                export_format=self.export_format,
                overwrite_export_file=self.overwrite_export_file,
                seed_mode=self.seed_mode,
                seed_output_dir=self.seed_output_dir,
                ignore_test_modes=self.ignore_test_modes,
                api_mode=self.api_mode
            )
            
            # Create batch runner
            self.batch_runner = GenerationBatch(self.executor)
            
            logger.info("[SUCCESS] Pipeline initialization complete")
            
        except Exception as e:
            logger.error(f"[ERROR] Pipeline initialization failed: {e}")
            logger.exception("Full error details:")
            raise DreadnaughtException(
                message=f"Failed to initialize generation pipeline: {e}",
                category=ErrorCategory.SYSTEM,
                severity=ErrorSeverity.FATAL,
                suggested_fix="Check configuration and dependencies"
            )

    def _initialize_real_components(self):
        """Initialize components for actual generation."""
        try:
            # Initialize API client
            self.api_client = APIClient(self.config)
            logger.debug("API client initialized")

            # Initialize image processor (if available)
            try:
                from core.image_processor import ImageProcessor
                self.image_processor = ImageProcessor(self.config)
                logger.debug("Image processor initialized")
            except ImportError:
                logger.info("Image processor not available - using basic output handling")
                
        except Exception as e:
            raise DreadnaughtException(
                message=f"Failed to initialize real components: {e}",
                category=ErrorCategory.SYSTEM,
                severity=ErrorSeverity.FATAL,
                suggested_fix="Check API connectivity and component dependencies"
            )

    def run_generation_batch(self, prompts: List, models: List[Tuple[str, Any]], num_passes: int = 1) -> List[GenerationResult]:
        """Run a complete generation batch."""
        if not self.batch_runner:
            raise DreadnaughtException(
                message="Pipeline not properly initialized",
                category=ErrorCategory.SYSTEM,
                severity=ErrorSeverity.FATAL,
                suggested_fix="Ensure pipeline initialization completed successfully"
            )
        
        return self.batch_runner.run_batch(prompts, models, num_passes)
