"""Shared paths and version for source and packaged builds of LocaPort."""

import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
ROOT = APP_DIR if getattr(sys, "frozen", False) else APP_DIR.parent
APP_VERSION_NUMBER = (ROOT / "CURRENT_VERSION").read_text().strip()
