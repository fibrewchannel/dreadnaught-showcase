"""
Seed File Generator - Creates placeholder images with Draw Things EXIF metadata
Allows offline preparation of generation parameters for later rendering in Draw Things
"""

import json
import subprocess
import tempfile
import random
from pathlib import Path
from typing import Dict, Any, Optional
from dataclasses import dataclass

from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class SeedFileResult:
    """Result of seed file generation."""
    success: bool
    output_path: Optional[str] = None
    error_message: str = ""


class SeedFileGenerator:
    """Generates placeholder PNG files with Draw Things-compatible EXIF metadata."""

    # Default output directory
    DEFAULT_OUTPUT_DIR = Path.home() / "Vaults" / "flatline-codex" / "_images" / "seeds"

    # Sampler name to Draw Things index mapping
    SAMPLER_NAME_TO_INDEX = {
        "DPM++ 2M Karras": 0,
        "Euler a": 1,
        "Euler A": 1,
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
    }

    def __init__(self, output_dir: Optional[Path] = None):
        self.output_dir = Path(output_dir) if output_dir else self.DEFAULT_OUTPUT_DIR
        self.output_dir.mkdir(parents=True, exist_ok=True)
        logger.info(f"SeedFileGenerator initialized, output: {self.output_dir}")

    def generate_seed_file(
        self,
        prompt: str,
        negative_prompt: str,
        model_name: str,
        prompt_key: str,
        payload: Dict[str, Any]
    ) -> SeedFileResult:
        """
        Generate a placeholder PNG with Draw Things EXIF metadata.

        Args:
            prompt: The positive prompt text
            negative_prompt: The negative prompt text
            model_name: Model filename (e.g., "flux_1_dev_q5p.ckpt")
            prompt_key: Unique key for this prompt template
            payload: Full generation payload with all parameters

        Returns:
            SeedFileResult with success status and output path
        """
        try:
            # Generate seed if not provided
            seed = payload.get('seed') or random.randint(1, 2147483647)

            # Build the Draw Things JSON structure
            dt_json = self._build_draw_things_json(
                prompt=prompt,
                negative_prompt=negative_prompt,
                model_name=model_name,
                seed=seed,
                payload=payload
            )

            # Build the human-readable description
            description = self._build_description(
                prompt=prompt,
                model_name=model_name,
                seed=seed,
                payload=payload
            )

            # Generate output filename
            safe_key = self._sanitize_filename(prompt_key)
            model_short = model_name.replace('.ckpt', '')

            # For CFG test/grid mode, include CFG value in filename for easier sorting
            cfg_scale = payload.get('cfg_scale') or payload.get('guidance_scale')
            is_cfg_test = payload.get('cfg_test') or 'cfg_test' in prompt_key.lower() or 'cfg_grid' in prompt_key.lower()
            if cfg_scale is not None and is_cfg_test:
                # Format: prompt_model_cfg{value}_seed.png
                output_filename = f"{safe_key}_{model_short}_cfg{cfg_scale}_{seed}.png"
            else:
                output_filename = f"{safe_key}_{model_short}_{seed}.png"
            output_path = self.output_dir / output_filename

            # Create placeholder image and write EXIF
            self._create_placeholder_image(output_path)
            self._write_exif_metadata(output_path, description, dt_json)

            logger.info(f"Generated seed file: {output_path}")
            return SeedFileResult(success=True, output_path=str(output_path))

        except Exception as e:
            error_msg = f"Failed to generate seed file: {e}"
            logger.error(error_msg)
            return SeedFileResult(success=False, error_message=error_msg)

    def _build_draw_things_json(
        self,
        prompt: str,
        negative_prompt: str,
        model_name: str,
        seed: int,
        payload: Dict[str, Any]
    ) -> str:
        """Build the Draw Things UserComment JSON structure."""

        width = payload.get('width', 768)
        height = payload.get('height', 768)
        steps = payload.get('steps', 28)
        # Check both cfg_scale (from CFG test) and guidance_scale (from normal flow)
        guidance_scale = payload.get('cfg_scale') or payload.get('guidance_scale', 5.0)
        sampler = payload.get('sampler', 'DPM++ 2M Karras')
        clip_skip = payload.get('clip_skip', 1)
        shift = payload.get('shift', 1.0)
        strength = payload.get('strength', 1.0)

        # Convert sampler name to index
        sampler_index = self.SAMPLER_NAME_TO_INDEX.get(sampler, 0)

        dt_data = {
            "c": prompt,
            "uc": negative_prompt,
            "clip_skip": clip_skip,
            "mask_blur": 2.5,
            "model": model_name,
            "sampler": sampler,
            "scale": guidance_scale,
            "seed": seed,
            "seed_mode": "Scale Alike",
            "size": f"{width}x{height}",
            "steps": steps,
            "strength": strength,
            "shift": shift,
            "v2": {
                "aestheticScore": 6,
                "batchCount": 1,
                "batchSize": 1,
                "clipSkip": clip_skip,
                "guidanceScale": guidance_scale,
                "height": height,
                "width": width,
                "model": model_name,
                "sampler": sampler_index,
                "seed": seed,
                "seedMode": 2,  # Scale Alike
                "steps": steps,
                "strength": strength,
                "shift": shift,
                "resolutionDependentShift": True,
                "zeroNegativePrompt": False,
                "t5TextEncoder": True,
                "tiledDecoding": False,
                "tiledDiffusion": False,
            }
        }

        # Add hires fix if present
        if payload.get('hires_fix'):
            dt_data['v2']['hiresFix'] = True
            if payload.get('first_stage_size'):
                # Parse "WxH" format
                fs = payload['first_stage_size']
                if isinstance(fs, str) and 'x' in fs:
                    fw, fh = fs.split('x')
                    dt_data['v2']['hiresFixWidth'] = int(fw)
                    dt_data['v2']['hiresFixHeight'] = int(fh)
            if payload.get('second_stage_strength'):
                dt_data['v2']['hiresFixStrength'] = payload['second_stage_strength']

        # Add face restoration if present
        if payload.get('faceRestoration'):
            dt_data['v2']['faceRestoration'] = payload['faceRestoration']

        return json.dumps(dt_data, ensure_ascii=False)

    def _build_description(
        self,
        prompt: str,
        model_name: str,
        seed: int,
        payload: Dict[str, Any]
    ) -> str:
        """Build the human-readable Description field."""

        steps = payload.get('steps', 28)
        # Check both cfg_scale (from CFG test) and guidance_scale (from normal flow)
        guidance_scale = payload.get('cfg_scale') or payload.get('guidance_scale', 5.0)
        sampler = payload.get('sampler', 'DPM++ 2M Karras')
        width = payload.get('width', 768)
        height = payload.get('height', 768)
        strength = payload.get('strength', 1.0)
        clip_skip = payload.get('clip_skip', 1)
        shift = payload.get('shift', 1.0)

        # Truncate prompt for description (Draw Things does this too)
        prompt_preview = prompt[:500] + "..." if len(prompt) > 500 else prompt

        parts = [
            prompt_preview,
            f"Steps: {steps}",
            f"Sampler: {sampler}",
            f"Guidance Scale: {guidance_scale}",
            f"Seed: {seed}",
            f"Size: {width}x{height}",
            f"Model: {model_name}",
            f"Strength: {strength}",
            f"Seed Mode: Scale Alike",
            f"Shift: {shift}",
            f"CLIP Skip: {clip_skip}",
        ]

        return ", ".join(parts)

    def _create_placeholder_image(self, output_path: Path) -> None:
        """Create a minimal placeholder PNG using sips (macOS)."""

        # Use sips to create a small gray placeholder
        # First check if we can use an existing solid color
        solid_colors_dir = Path("/System/Library/Desktop Pictures/Solid Colors")
        if solid_colors_dir.exists():
            source = solid_colors_dir / "Black.png"
            if source.exists():
                subprocess.run([
                    "sips", "-z", "64", "64",
                    "-s", "format", "png",
                    str(source),
                    "--out", str(output_path)
                ], check=True, capture_output=True)
                return

        # Fallback: use ImageMagick if available
        try:
            subprocess.run([
                "convert", "-size", "64x64", "xc:gray30",
                str(output_path)
            ], check=True, capture_output=True)
        except FileNotFoundError:
            # Last resort: copy any existing PNG and resize
            raise RuntimeError("Cannot create placeholder image - no sips or ImageMagick available")

    def _write_exif_metadata(self, image_path: Path, description: str, user_comment_json: str) -> None:
        """Write Draw Things EXIF metadata to image using exiftool."""

        result = subprocess.run([
            "exiftool",
            "-overwrite_original",
            f"-Description={description}",
            f"-UserComment={user_comment_json}",
            "-CreatorTool=Draw Things",
            str(image_path)
        ], capture_output=True, text=True)

        if result.returncode != 0:
            raise RuntimeError(f"exiftool failed: {result.stderr}")

    def _sanitize_filename(self, name: str) -> str:
        """Sanitize a string for use in filenames."""
        # Replace problematic characters
        for char in ['/', '\\', ':', '*', '?', '"', '<', '>', '|', ' ']:
            name = name.replace(char, '_')
        # Truncate if too long
        if len(name) > 50:
            name = name[:50]
        return name
