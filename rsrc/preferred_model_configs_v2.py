"""Public-safe sample model configs for Dreadnaught Showcase."""

preferred_model_configs_v2 = {
    "flux_dev_showcase.ckpt": {
        "active": True,
        "natural_language": False,
        "native_resolution": 1024,
        "max_resolution": 2048,
        "supported_aspects": ["square", "portrait", "wide_portrait", "landscape"],
        "steps": 28,
        "guidanceScale": 4.5,
        "strength": 1.0,
        "sampler": "Euler A Trailing",
        "shift": 2.0,
        "clipSkip": 2,
        "preferred_aspect": "square",
        "preferred_size": "lg"
    },
    "qwen_showcase.ckpt": {
        "active": True,
        "natural_language": True,
        "native_resolution": 1024,
        "max_resolution": 1536,
        "supported_aspects": ["square", "portrait", "landscape"],
        "steps": 24,
        "guidanceScale": 5.0,
        "strength": 1.0,
        "sampler": "DPM++ 2M Karras",
        "shift": 1.0,
        "clipSkip": 1,
        "preferred_aspect": "landscape",
        "preferred_size": "md"
    },
    "sdxl_showcase.ckpt": {
        "active": True,
        "natural_language": False,
        "native_resolution": 1024,
        "max_resolution": 1024,
        "supported_aspects": ["square", "portrait", "landscape"],
        "steps": 30,
        "guidanceScale": 6.0,
        "strength": 1.0,
        "sampler": "DPM++ 2M Karras",
        "shift": 1.0,
        "clipSkip": 1,
        "preferred_aspect": "portrait",
        "preferred_size": "lg"
    }
}
