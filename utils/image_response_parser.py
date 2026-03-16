"""
Response parsing helpers for image-generation API calls.

This module keeps the public showcase self-contained by providing a
small, readable parser for the response shapes Dreadnaught expects:
- direct binary image responses
- JSON payloads with base64 image arrays
- nested dict/list structures returned by image APIs
"""

from __future__ import annotations

import base64
import json
from typing import Any, Iterable, List


class ImageResponseParser:
    """Extract image byte blobs from API responses."""

    PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
    JPEG_SIGNATURE = b"\xff\xd8\xff"
    WEBP_SIGNATURE = b"RIFF"

    def __init__(self, debug_mode: bool = False):
        self.debug_mode = debug_mode

    def extract_images_from_response(self, response) -> List[bytes]:
        """Return all image byte payloads found in a response object."""
        content = getattr(response, "content", b"") or b""
        if self._is_binary_image(response, content):
            return [content]

        payload = self._load_json_payload(response, content)
        if payload is None:
            return []

        return list(self._walk_for_images(payload))

    def _is_binary_image(self, response, content: bytes) -> bool:
        if not content or len(content) < 8:
            return False
        headers = getattr(response, "headers", {}) or {}
        content_type = str(headers.get("Content-Type", "")).lower()
        if content_type.startswith("image/"):
            return True
        return self._looks_like_image(content)

    def _load_json_payload(self, response, content: bytes) -> Any | None:
        try:
            if hasattr(response, "json"):
                return response.json()
        except Exception:
            pass

        if not content:
            return None

        try:
            return json.loads(content.decode("utf-8"))
        except Exception:
            if self.debug_mode:
                preview = content[:120]
                print(f"[parser] response is not JSON; preview={preview!r}")
            return None

    def _walk_for_images(self, node: Any) -> Iterable[bytes]:
        if isinstance(node, dict):
            for value in node.values():
                yield from self._walk_for_images(value)
            return

        if isinstance(node, list):
            for item in node:
                yield from self._walk_for_images(item)
            return

        if isinstance(node, str):
            image = self._decode_base64_image(node)
            if image:
                yield image

    def _decode_base64_image(self, value: str) -> bytes | None:
        data = value.strip()
        if not data:
            return None

        if data.startswith("data:"):
            comma = data.find(",")
            if comma != -1:
                data = data[comma + 1 :]

        try:
            decoded = base64.b64decode(data, validate=True)
        except Exception:
            return None

        if self._looks_like_image(decoded):
            return decoded
        return None

    def _looks_like_image(self, data: bytes) -> bool:
        return (
            data.startswith(self.PNG_SIGNATURE)
            or data.startswith(self.JPEG_SIGNATURE)
            or data.startswith(self.WEBP_SIGNATURE)
        )
