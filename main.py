#!/usr/bin/env python3
"""Main entry point for scrcpy-menu."""
import os
import sys

_SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from scrcpy_menu.__main__ import main

if __name__ == "__main__":
    main()
