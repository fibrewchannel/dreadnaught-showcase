"""
API Client for Draw Things communication
Fixed to handle errors properly and avoid crashes
"""
import requests
import json
import time
from typing import Dict, Any, Tuple, List, Optional

from core.error_handling import OperationResult, ErrorDetail, ErrorCategory, ErrorSeverity, handle_api_response

from utils.logger import get_logger

logger = get_logger(__name__)


class SamplerResolver:
    """Handles sampler name/index resolution with server compatibility."""
    
    # Default sampler mapping (fallback if server doesn't provide list)
    DEFAULT_SAMPLERS = {
        "DPM++ 2M Karras": 0,
        "Euler a": 1,
        "Euler Ancestral": 1,  # alias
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
    
    def __init__(self, server_samplers: Optional[List[str]] = None):
        self.server_samplers = server_samplers or []
        self.name_to_index = self.DEFAULT_SAMPLERS.copy()
        
    def resolve_sampler(self, sampler_input: Any) -> str:
        """Convert any sampler input to a valid string name."""
        # If it's already a string and valid, return it
        if isinstance(sampler_input, str) and sampler_input.strip():
            name = sampler_input.strip()
            
            # If server provided a list, prefer server names
            if self.server_samplers:
                if name in self.server_samplers:
                    return name
                # Try to find a compatible name
                for server_name in self.server_samplers:
                    if server_name.lower() == name.lower():
                        return server_name
                # Fall back to first server sampler
                return self.server_samplers[0]
            
            # No server list, use our mapping
            return name if name in self.name_to_index else "DPM++ 2M Karras"
        
        # Handle numeric input (convert to string)
        if isinstance(sampler_input, (int, float)):
            try:
                index = int(sampler_input)
                # Find name by index in our mapping
                for name, idx in self.name_to_index.items():
                    if idx == index:
                        # Check if server supports this name
                        if self.server_samplers and name not in self.server_samplers:
                            return self.server_samplers[0] if self.server_samplers else "DPM++ 2M Karras"
                        return name
            except (ValueError, TypeError):
                pass
        
        # Fallback
        return self.server_samplers[0] if self.server_samplers else "DPM++ 2M Karras"


class APIClient:
    """Handles communication with Draw Things API."""
    
    def __init__(self, config_manager):
        self.config = config_manager
        self.session = requests.Session()
        self.sampler_resolver = SamplerResolver()
        
        # Try to get server samplers
        self._fetch_server_samplers()
    
    def _fetch_server_samplers(self) -> None:
        """Fetch available samplers from server."""
        try:
            url = self.config.get_api_endpoint("samplers")
            response = self.session.get(url, timeout=5)
            
            if response.status_code == 200:
                data = response.json()
                if isinstance(data, list):
                    sampler_names = []
                    for item in data:
                        if isinstance(item, dict) and "name" in item:
                            sampler_names.append(item["name"])
                        elif isinstance(item, str):
                            sampler_names.append(item)
                    
                    if sampler_names:
                        self.sampler_resolver = SamplerResolver(sampler_names)
                        logger.info(f"Loaded {len(sampler_names)} server samplers")
                        return
            
            logger.info("Could not fetch server samplers, using defaults")
            
        except Exception as e:
            logger.info(f"Could not query samplers endpoint: {e}")
    
    def generate_image(self, payload: Dict[str, Any]) -> Tuple[bool, Any, str]:
        """Generate image via API (reverted to tuple format)."""
        
        # Validate and fix payload before sending
        try:
            payload = self._prepare_payload(payload)
        except Exception as e:
            error_msg = f"Payload preparation failed: {e}"
            logger.error(error_msg)
            return False, None, error_msg
        
        # Determine endpoint
        strength = payload.get("strength", 1.0)
        endpoint_type = "txt2img" if strength >= 1.0 else "img2img"
        endpoint = self.config.get_api_endpoint(endpoint_type)
        
        start_time = time.time()
        
        try:
            # Log the request (sanitized)
            self._log_request(endpoint, payload)
            
            # Make the request
            response = self.session.post(
                endpoint,
                json=payload,
                timeout=self.config.api.timeout
            )
            
            elapsed = time.time() - start_time
            logger.info(f"API response: {response.status_code} in {elapsed:.2f}s")
            
            # Handle different response codes
            if response.status_code == 200:
                return True, response, ""
            elif response.status_code == 422:
                error_msg = self._handle_validation_error(response)
                logger.error(error_msg)
                return False, response, error_msg
            else:
                error_msg = f"API returned {response.status_code}: {response.text[:200]}"
                logger.error(error_msg)
                return False, response, error_msg
                
        except requests.exceptions.Timeout:
            error_msg = f"Request timed out after {self.config.api.timeout}s"
            logger.error(error_msg)
            return False, None, error_msg
            
        except requests.exceptions.ConnectionError as e:
            error_msg = f"Connection failed: {e}"
            logger.error(error_msg)
            return False, None, error_msg
            
        except Exception as e:
            error_msg = f"Request failed: {e}"
            logger.error(error_msg)
            return False, None, error_msg

    def _prepare_payload(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Prepare and validate payload before sending (original working version)."""
        prepared = payload.copy()
        
        # Ensure sampler is a string
        if "sampler" in prepared:
            prepared["sampler"] = self.sampler_resolver.resolve_sampler(prepared["sampler"])
        
        # Validate required fields
        required_fields = ["prompt", "model", "width", "height", "steps"]
        for field in required_fields:
            if field not in prepared:
                raise ValueError(f"Missing required field: {field}")
            if not prepared[field]:
                raise ValueError(f"Empty value for required field: {field}")
        
        # Ensure numeric fields are correct types
        numeric_fields = {
            "width": int,
            "height": int,
            "steps": int,
            "batch_size": int,
            "clip_skip": int,
            "guidance_scale": float,
            "strength": float,
            "shift": float
        }
        
        for field, expected_type in numeric_fields.items():
            if field in prepared:
                try:
                    prepared[field] = expected_type(prepared[field])
                except (ValueError, TypeError):
                    logger.warning(f"Could not convert {field} to {expected_type.__name__}")
        
        # Clean up None values
        prepared = {k: v for k, v in prepared.items() if v is not None}
        
        return prepared
        
    def _handle_validation_error(self, response) -> str:
        """Handle 422 validation errors from API."""
        try:
            detail = response.json()
            if isinstance(detail, dict) and "detail" in detail:
                error_parts = []
                for entry in detail["detail"]:
                    if isinstance(entry, dict):
                        loc = entry.get("loc", [])
                        msg = entry.get("msg", "")
                        field = ".".join(str(x) for x in loc) if loc else "unknown"
                        error_parts.append(f"{field}: {msg}")
                
                if error_parts:
                    return f"Validation failed: {'; '.join(error_parts)}"
            
            return f"Validation error: {detail}"
            
        except Exception:
            return f"Validation error (status 422): {response.text[:200]}"
    
    def _log_request(self, endpoint: str, payload: Dict[str, Any]) -> None:
        """Log the API request (with sensitive data hidden)."""
        safe_payload = payload.copy()
        
        # Truncate long prompts
        if "prompt" in safe_payload and len(safe_payload["prompt"]) > 100:
            safe_payload["prompt"] = safe_payload["prompt"][:100] + "..."
        
        # Hide any base64 data
        for key in ["init_images", "mask"]:
            if key in safe_payload:
                safe_payload[key] = "<base64_data_hidden>"
        
        logger.debug(f"POST {endpoint}")
        logger.debug(f"Payload: {json.dumps(safe_payload, indent=2)}")
    
    def _create_mock_response(self, error_msg: str):
        """Create a mock response object for error cases."""
        class MockResponse:
            def __init__(self, error_text):
                self.status_code = 0
                self.content = b""
                self.text = error_text
                self.headers = {}
                
            def json(self):
                return {"error": self.text}
        
        return MockResponse(error_msg)
    
    def test_connection(self) -> bool:
        """Test if the API is reachable."""
        try:
            base_url = self.config.api.base_url
            response = self.session.get(base_url, timeout=5)
            return 200 <= response.status_code < 500
        except Exception as e:
            logger.debug(f"Connection test failed: {e}")
            return False
