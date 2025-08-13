#!/usr/bin/env python3
"""
Cleanup script to organize and archive debug scripts
"""
import os
import shutil
import sys
from pathlib import Path

def cleanup_debug_scripts():
    """Clean up backup debug scripts and organize them properly"""
    
    project_root = Path(__file__).parent.parent
    backup_dir = project_root / "backup_debug_scripts"
    archive_dir = project_root / "archive" / "debug_scripts"
    
    if not backup_dir.exists():
        print("✅ backup_debug_scripts directory does not exist, nothing to clean up")
        return True
    
    print("🧹 Cleaning up debug scripts...")
    
    # Create archive directory
    archive_dir.mkdir(parents=True, exist_ok=True)
    
    # List files to be archived
    scripts = list(backup_dir.glob("*.py"))
    print(f"📁 Found {len(scripts)} debug scripts to archive:")
    
    for script in scripts:
        print(f"   - {script.name}")
    
    # Move scripts to archive
    try:
        for script in scripts:
            destination = archive_dir / script.name
            shutil.move(str(script), str(destination))
            print(f"📦 Archived: {script.name}")
        
        # Remove empty backup directory
        if backup_dir.exists() and not any(backup_dir.iterdir()):
            backup_dir.rmdir()
            print(f"🗑️  Removed empty directory: {backup_dir}")
        
        # Create README in archive
        readme_content = """# Archived Debug Scripts

These scripts were used during development and debugging.
They have been archived to keep the main project directory clean.

## Scripts:
- `test_salesforce_connection.py`: Basic Salesforce connection testing
- `debug_collector.py`: Debug utilities for the collector
- `download_event_logs_correctly.py`: Event log download testing
- `download_log_content.py`: Log content download utilities
- `extract_event_log_details.py`: Event log parsing utilities
- `get_api_details.py`: API details extraction

These scripts are kept for reference but are not part of the production system.
For current testing, use the organized test suite in the `tests/` directory.
"""
        
        with open(archive_dir / "README.md", "w") as f:
            f.write(readme_content)
        
        print("✅ Debug scripts cleanup completed successfully")
        print(f"📍 Scripts archived to: {archive_dir}")
        return True
        
    except Exception as e:
        print(f"❌ Error during cleanup: {e}")
        return False

if __name__ == "__main__":
    success = cleanup_debug_scripts()
    sys.exit(0 if success else 1)