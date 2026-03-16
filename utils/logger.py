# utils/logger.py
"""
Logging configuration and utilities
"""
import logging
import sys
from typing import Optional

def setup_logger(verbosity: int = 0) -> logging.Logger:
    """Set up root logger with appropriate level."""
    
    # Determine log level based on verbosity
    if verbosity == 0:
        level = logging.INFO
    elif verbosity == 1:
        level = logging.DEBUG
    else:
        level = logging.DEBUG
    
    # Configure root logger
    logging.basicConfig(
        level=level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[logging.StreamHandler(sys.stdout)]
    )
    
    # Quiet down noisy libraries
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    logging.getLogger('requests').setLevel(logging.WARNING)
    
    return logging.getLogger('dreadnaught')

def get_logger(name: str) -> logging.Logger:
    """Get a logger for a specific module."""
    return logging.getLogger(f'dreadnaught.{name}')

