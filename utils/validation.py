# utils/validation.py
"""
Environment and dependency validation
"""
import sys
from pathlib import Path
from typing import List

def validate_environment() -> None:
    """Validate environment and dependencies."""
    issues = []
    
    # Check Python version
    if sys.version_info < (3, 8):
        issues.append(f"Python 3.8+ required, got {sys.version}")
    
    # Check required modules
    required_modules = [
        'requests',
        'PIL',  # Pillow
        'numpy'  # Optional but recommended
    ]
    
    for module in required_modules:
        try:
            __import__(module)
        except ImportError:
            if module == 'numpy':
                print(f"⚠️  {module} not available - some features disabled")
            else:
                issues.append(f"Required module missing: {module}")
    
    # Check for rsrc directory
    rsrc_path = Path("rsrc")
    if not rsrc_path.exists():
        issues.append("rsrc/ directory not found - ensure prompts and configs are available")
    
    if issues:
        print("❌ Environment validation failed:")
        for issue in issues:
            print(f"   • {issue}")
        raise RuntimeError("Environment validation failed")
    
    print("✅ Environment validation passed")


