"""
Image processing utilities with quality control and portable output paths.

The showcase build defaults to a self-contained `output/` directory so the
repo can run on a new machine without any private mount points or local
storage assumptions.
"""

import io
import base64
import math
import time
import json
from pathlib import Path
from typing import List, Optional, Tuple, Any

from utils.image_response_parser import ImageResponseParser

try:
    from PIL import Image, ImageStat
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

try:
    import numpy as np
    NUMPY_AVAILABLE = True
except ImportError:
    NUMPY_AVAILABLE = False

from core.config_manager import ConfigManager
from utils.logger import get_logger

logger = get_logger(__name__)


class ImageProcessor:
    """Handles image extraction, validation, and quality checking."""
    
    # Image format signatures
    PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
    JPEG_SIGNATURE = b"\xff\xd8\xff"
    WEBP_SIGNATURE = b"RIFF"
    
    def __init__(self, config_manager: ConfigManager):
        self.config = config_manager
        
        # Use config-driven paths instead of hardcoded ones
        base_output = Path(self.config.paths.output_dir)
        self.output_dir = base_output / "upscale"  # Create upscale subdirectory
        self.rejects_dir = Path(self.config.paths.rejects_dir)
        
        # Ensure both directories exist
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.rejects_dir.mkdir(parents=True, exist_ok=True)
        
        self.response_parser = ImageResponseParser(debug_mode=True)

    
    def process_response(self, response, run_id: str, model_name: str, processed_prompt, payload=None) -> List[str]:
        """Process API response and save images with quality analysis."""
        output_files = []
        
        try:
            # Extract images from response
            images = self.extract_images_from_response(response)
            
            if not images:
                logger.warning("No images found in API response")
                return output_files
            
            # Save each image with quality analysis
            for i, image_data in enumerate(images):
                try:
                    output_file = self.save_image_with_quality_check(
                        image_data=image_data,
                        run_id=run_id,
                        model_name=model_name,
                        processed_prompt=processed_prompt,
                        payload=payload,
                        index=i
                    )
                    if output_file:
                        output_files.append(output_file)
                        logger.info(f"Saved image: {output_file}")
                except Exception as e:
                    logger.error(f"Failed to save image {i}: {e}")
            
            return output_files
            
        except Exception as e:
            logger.error(f"Failed to process response: {e}")
            return output_files
    
    def save_image_with_quality_check(self, image_data: bytes, run_id: str, model_name: str,
                                     processed_prompt, payload: dict, index: int = 0) -> Optional[str]:
        """Save image with quality analysis - route to rejects if it's crap."""
        try:
            # Analyze image quality first
            is_crap = self.is_low_quality_image(image_data)
            
            # Choose directory based on quality
            target_dir = self.rejects_dir if is_crap else self.output_dir
            status = "REJECT" if is_crap else "GOOD"
            
            # Detect image format
            ext = self.detect_image_format(image_data)
            
            # Create filename with timestamp and details
            timestamp = int(time.time())
            filename = f"{timestamp}_{processed_prompt.key}_{model_name}_{index:02d}.{ext}"

            # Clean filename
            filename = self.clean_filename(filename)

            # Full paths - separate directories for images and metadata
            image_path = target_dir / filename
            json_dir = target_dir / "json"
            json_dir.mkdir(exist_ok=True)  # Ensure json subdirectory exists
            metadata_path = json_dir / f"{filename}.json"
            
            # Write the image file
            with open(image_path, 'wb') as f:
                f.write(image_data)
            
            # Create comprehensive metadata for analysis
            metadata = {
                "status": status,
                "timestamp": timestamp,
                "run_id": run_id,
                "model_name": model_name,
                "prompt_key": processed_prompt.key,
                "image_index": index,
                "image_size_bytes": len(image_data),
                "image_format": ext,
                
                # Full prompt information
                "prompt_data": {
                    "final_text": processed_prompt.final_text,
                    "negative_prompt": processed_prompt.negative_prompt,
                    "metadata": processed_prompt.metadata
                },
                
                # Full generation payload
                "generation_payload": payload if payload else {},
                
                # Image analysis results
                "quality_analysis": self._get_detailed_quality_analysis(image_data) if is_crap else {}
            }
            
            # Write metadata JSON
            with open(metadata_path, 'w') as f:
                json.dump(metadata, f, indent=2, default=str)
            
            # Log appropriately
            if is_crap:
                logger.warning(f"REJECTED low-quality image: {image_path}")
                logger.info(f"Saved rejection metadata: {metadata_path}")
            else:
                logger.debug(f"ACCEPTED good image: {image_path}")
            
            logger.debug(f"Wrote {len(image_data)} bytes to {image_path}")
            return str(image_path)
            
        except Exception as e:
            logger.error(f"Failed to save image with quality check: {e}")
            return None
            
    def _get_detailed_quality_analysis(self, image_data: bytes) -> dict:
        """Get detailed quality analysis for rejected images."""
        analysis = {
            "rejection_reasons": [],
            "metrics": {}
        }
        
        if not PIL_AVAILABLE:
            analysis["rejection_reasons"].append("PIL not available for analysis")
            return analysis
        
        try:
            with Image.open(io.BytesIO(image_data)) as img:
                # Get image dimensions
                analysis["metrics"]["dimensions"] = img.size
                analysis["metrics"]["mode"] = img.mode
                
                # Convert to grayscale for analysis
                gray = img.convert('L').resize((256, 256), Image.BICUBIC)
                
                # Calculate metrics
                hist = gray.histogram()
                entropy = self._calculate_entropy(hist)
                analysis["metrics"]["entropy"] = entropy
                
                stats = ImageStat.Stat(gray)
                std_dev = stats.stddev[0]
                analysis["metrics"]["std_dev"] = std_dev
                analysis["metrics"]["mean_luminance"] = stats.mean[0]
                
                total_pixels = sum(hist)
                top_bin_share = max(hist) / max(total_pixels, 1)
                analysis["metrics"]["top_bin_dominance"] = top_bin_share
                
                if NUMPY_AVAILABLE:
                    edge_density = self._calculate_edge_density(gray)
                    analysis["metrics"]["edge_density"] = edge_density
                
                # Determine specific rejection reasons
                if entropy < 3.0:
                    analysis["rejection_reasons"].append(f"Low entropy: {entropy:.2f} < 3.0")
                if std_dev < 10.0:
                    analysis["rejection_reasons"].append(f"Low standard deviation: {std_dev:.1f} < 10.0")
                if top_bin_share > 0.25:
                    analysis["rejection_reasons"].append(f"High color dominance: {top_bin_share:.2f} > 0.25")
                if NUMPY_AVAILABLE and edge_density < 0.02:
                    analysis["rejection_reasons"].append(f"Low edge density: {edge_density:.3f} < 0.02")
                
                # Check for common failure patterns
                if std_dev < 5.0 and entropy < 2.0:
                    analysis["rejection_reasons"].append("Likely solid color or near-solid color image")
                if analysis["metrics"]["mean_luminance"] < 10 or analysis["metrics"]["mean_luminance"] > 245:
                    analysis["rejection_reasons"].append(f"Extreme luminance: {analysis['metrics']['mean_luminance']:.1f}")
                
        except Exception as e:
            analysis["rejection_reasons"].append(f"Analysis failed: {e}")
        
        return analysis
    
    def clean_filename(self, filename: str) -> str:
        """Clean filename to remove problematic characters."""
        # Replace problematic characters
        replacements = {
            '/': '_',
            '\\': '_',
            ':': '-',
            '*': '_',
            '?': '_',
            '"': "'",
            '<': '(',
            '>': ')',
            '|': '_',
            ' ': '_'
        }
        
        for old, new in replacements.items():
            filename = filename.replace(old, new)
        
        # Remove multiple underscores
        while '__' in filename:
            filename = filename.replace('__', '_')
        
        return filename
    

    def extract_images_from_response(self, response) -> List[bytes]:
        """
        REPLACE THIS METHOD with the improved version.
        Remove all the existing code in this method and replace with:
        """
        return self.response_parser.extract_images_from_response(response)

    def _is_image_content(self, response, content: bytes) -> bool:
        """Check if response content appears to be an image."""
        if not content or len(content) < 8:
            return False
        
        # Check content type header
        try:
            content_type = response.headers.get('Content-Type', '').lower()
            if content_type.startswith('image/'):
                return True
        except:
            pass
        
        # Check binary signature
        return (
            content.startswith(self.PNG_SIGNATURE) or
            content.startswith(self.JPEG_SIGNATURE) or
            content.startswith(self.WEBP_SIGNATURE)
        )
    
    def _decode_base64_image(self, data: Any) -> Optional[bytes]:
        """Decode base64 image data."""
        if not isinstance(data, str):
            return None
        
        try:
            # Handle data URLs
            if data.startswith('data:'):
                comma_pos = data.find(',')
                if comma_pos != -1:
                    data = data[comma_pos + 1:]
            
            # Decode base64
            decoded = base64.b64decode(data)
            
            # Verify it's actually an image
            if self._looks_like_image(decoded):
                return decoded
                
        except Exception as e:
            logger.debug(f"Failed to decode base64 image: {e}")
        
        return None
    
    def _looks_like_image(self, data: bytes) -> bool:
        """Check if bytes look like image data."""
        if not data or len(data) < 8:
            return False
        
        return (
            data.startswith(self.PNG_SIGNATURE) or
            data.startswith(self.JPEG_SIGNATURE) or
            data.startswith(self.WEBP_SIGNATURE)
        )
    
    def detect_image_format(self, data: bytes) -> str:
        """Detect image format and return appropriate extension."""
        if data.startswith(self.PNG_SIGNATURE):
            return "png"
        elif data.startswith(self.JPEG_SIGNATURE):
            return "jpg"
        elif data.startswith(self.WEBP_SIGNATURE):
            return "webp"
        else:
            return "bin"
    
    def get_image_dimensions(self, data: bytes) -> Optional[Tuple[int, int]]:
        """Get image dimensions if PIL is available."""
        if not PIL_AVAILABLE:
            return None
        
        try:
            with Image.open(io.BytesIO(data)) as img:
                return img.size
        except Exception as e:
            logger.debug(f"Failed to get image dimensions: {e}")
            return None
    
    def is_low_quality_image(self, data: bytes) -> bool:
        """Check if image should be rejected for low quality."""
        if not PIL_AVAILABLE:
            return False
        
        try:
            with Image.open(io.BytesIO(data)) as img:
                return self._analyze_image_quality(img)
        except Exception as e:
            logger.debug(f"Quality analysis failed: {e}")
            return False
    
    def _analyze_image_quality(self, img: Image.Image) -> bool:
        """Analyze image for low-information content."""
        # Get quality gate config
        gate_config = self.config.runtime.low_info_gate_config if hasattr(self.config.runtime, 'low_info_gate_config') else {
            'entropy_min': 3.0,
            'std_min': 10.0,
            'edge_min': 0.02,
            'top_bin_share_max': 0.25,
            'signals_required': 2
        }
        
        # Convert to grayscale and resize for analysis
        gray = img.convert('L').resize((256, 256), Image.BICUBIC)
        
        # Calculate histogram entropy
        hist = gray.histogram()
        entropy = self._calculate_entropy(hist)
        
        # Calculate luminance statistics
        stats = ImageStat.Stat(gray)
        std_dev = stats.stddev[0]
        
        # Calculate top bin dominance
        total_pixels = sum(hist)
        top_bin_share = max(hist) / max(total_pixels, 1)
        
        # Edge density (if numpy available)
        edge_density = 0.0
        if NUMPY_AVAILABLE:
            edge_density = self._calculate_edge_density(gray)
        
        # Count failing signals
        failing_signals = 0
        
        if entropy < gate_config['entropy_min']:
            failing_signals += 1
            logger.debug(f"Low entropy: {entropy:.2f} < {gate_config['entropy_min']}")
        
        if std_dev < gate_config['std_min']:
            failing_signals += 1
            logger.debug(f"Low std dev: {std_dev:.1f} < {gate_config['std_min']}")
        
        if NUMPY_AVAILABLE and edge_density < gate_config['edge_min']:
            failing_signals += 1
            logger.debug(f"Low edge density: {edge_density:.3f} < {gate_config['edge_min']}")
        
        if top_bin_share > gate_config['top_bin_share_max']:
            failing_signals += 1
            logger.debug(f"High bin dominance: {top_bin_share:.2f} > {gate_config['top_bin_share_max']}")
        
        is_low_quality = failing_signals >= gate_config['signals_required']
        
        if is_low_quality:
            logger.info(f"Image failed quality gate: {failing_signals}/{gate_config['signals_required']} signals")
        
        return is_low_quality
    
    def _calculate_entropy(self, histogram: List[int]) -> float:
        """Calculate histogram entropy."""
        total = sum(histogram)
        if total == 0:
            return 0.0
        
        entropy = 0.0
        for count in histogram:
            if count > 0:
                p = count / total
                entropy -= p * math.log2(p)
        
        return entropy
    
    def _calculate_edge_density(self, gray_img: Image.Image) -> float:
        """Calculate edge density using Sobel operator (requires numpy)."""
        if not NUMPY_AVAILABLE:
            return 0.0
        
        try:
            # Convert to numpy array
            img_array = np.array(gray_img).astype(np.float32) / 255.0
            
            # Sobel kernels
            sobel_x = np.array([[-1, 0, 1], [-2, 0, 2], [-1, 0, 1]], dtype=np.float32)
            sobel_y = np.array([[-1, -2, -1], [0, 0, 0], [1, 2, 1]], dtype=np.float32)
            
            # Manual convolution (simplified)
            h, w = img_array.shape
            if h < 3 or w < 3:
                return 0.0
            
            # Apply Sobel operators
            grad_x = np.zeros((h-2, w-2))
            grad_y = np.zeros((h-2, w-2))
            
            for i in range(h-2):
                for j in range(w-2):
                    grad_x[i, j] = np.sum(img_array[i:i+3, j:j+3] * sobel_x)
                    grad_y[i, j] = np.sum(img_array[i:i+3, j:j+3] * sobel_y)
            
            # Calculate magnitude
            magnitude = np.sqrt(grad_x**2 + grad_y**2)
            
            # Return fraction of pixels with significant edges
            return float(np.mean(magnitude > 0.08))
            
        except Exception as e:
            logger.debug(f"Edge density calculation failed: {e}")
            return 0.0
