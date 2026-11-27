#!/usr/bin/env python3
"""Backward-compatible alias — writes preview.png."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_preview import main  # noqa: E402

if __name__ == "__main__":
    main()