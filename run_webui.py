#!/usr/bin/env python3
"""
Dreadnaught Web UI Launcher
Run with: python run_webui.py
"""

import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from webui.app import app

if __name__ == "__main__":
    print("Starting Dreadnaught Web UI...")
    print("Open http://127.0.0.1:5001 in your browser")
    app.run(debug=True, host='0.0.0.0', port=5001)
