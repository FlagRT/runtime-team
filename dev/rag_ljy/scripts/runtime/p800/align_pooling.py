"""Compatibility entry for pre-existing tele4 launch commands."""
from pathlib import Path
import runpy

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().parents[1] / "common/align_pooling.py"), run_name="__main__")
