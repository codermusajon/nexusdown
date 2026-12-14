"""Run the project with additional NexusDown mobile routes. No project files are patched."""
import os
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "mobile_settings")
if __name__ == "__main__":
    from django.core.management import execute_from_command_line
    execute_from_command_line(sys.argv)
