
# utils/file_utils.py
"""
File management utilities
"""
import os
import shutil
from pathlib import Path
from typing import List, Optional

from core.config_manager import ConfigManager
from utils.logger import get_logger

logger = get_logger(__name__)


class FileManager:
    """Handles file operations and organization."""
    
    def __init__(self, config_manager: ConfigManager):
        self.config = config_manager
    
    def ensure_directories(self) -> None:
        """Ensure all required directories exist."""
        dirs_to_create = [
            self.config.paths.output_dir,
            self.config.paths.error_dir,
            self.config.paths.rejects_dir,
        ]
        
        for dir_path in dirs_to_create:
            try:
                Path(dir_path).mkdir(parents=True, exist_ok=True)
                logger.debug(f"Ensured directory exists: {dir_path}")
            except Exception as e:
                logger.error(f"Failed to create directory {dir_path}: {e}")
    
    def cleanup_old_files(self, max_age_days: int = 30) -> int:
        """Clean up old files from output directories."""
        if max_age_days <= 0:
            return 0
        
        import time
        cutoff_time = time.time() - (max_age_days * 24 * 60 * 60)
        removed_count = 0
        
        for directory in [self.config.paths.error_dir, self.config.paths.rejects_dir]:
            try:
                for file_path in Path(directory).rglob('*'):
                    if file_path.is_file() and file_path.stat().st_mtime < cutoff_time:
                        file_path.unlink()
                        removed_count += 1
                        logger.debug(f"Removed old file: {file_path}")
            except Exception as e:
                logger.error(f"Error cleaning directory {directory}: {e}")
        
        if removed_count > 0:
            logger.info(f"Cleaned up {removed_count} old files")
        
        return removed_count
    
    def get_disk_usage(self) -> dict:
        """Get disk usage information for output directories."""
        usage_info = {}
        
        for name, path in [
            ('output', self.config.paths.output_dir),
            ('errors', self.config.paths.error_dir),
            ('rejects', self.config.paths.rejects_dir)
        ]:
            try:
                total_size = sum(
                    f.stat().st_size 
                    for f in Path(path).rglob('*') 
                    if f.is_file()
                )
                file_count = len([
                    f for f in Path(path).rglob('*') 
                    if f.is_file()
                ])
                
                usage_info[name] = {
                    'path': path,
                    'size_mb': total_size / (1024 * 1024),
                    'file_count': file_count
                }
            except Exception as e:
                logger.debug(f"Could not get usage for {path}: {e}")
                usage_info[name] = {'path': path, 'size_mb': 0, 'file_count': 0}
        
        return usage_info
