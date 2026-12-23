#!/usr/bin/env python3
"""The weekend posts have no slide maker of their own any more. Since December 23, 2026 every post, weekday or
weekend, is made by tools/make_slides.py at the top of the repo. This file only keeps the old command working:

    python3 weekend/tools/make_slides.py slides.json out_dir [--no-record]

is the same as

    python3 tools/make_slides.py slides.json out_dir --weekend [--no-record]
"""
import subprocess
import sys
from pathlib import Path

MAKER = Path(__file__).resolve().parents[2] / "tools" / "make_slides.py"

if __name__ == "__main__":
    sys.exit(subprocess.run([sys.executable, str(MAKER), *sys.argv[1:], "--weekend"]).returncode)
