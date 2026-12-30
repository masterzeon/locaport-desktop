"""Shared paths and version for source and packaged builds of LocaPort."""

import os
import re
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
ROOT = APP_DIR if getattr(sys, "frozen", False) else APP_DIR.parent
APP_VERSION_NUMBER = (ROOT / "CURRENT_VERSION").read_text().strip()


def geocoder_host():
    """Allow a trusted Nominatim service without accepting arbitrary URLs."""
    host = (
        os.environ.get(
            "LOCAPORT_NOMINATIM_HOST", "nominatim.openstreetmap.org"
        )
        .strip()
        .lower()
    )
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    if len(host) <= 253 and re.fullmatch(rf"({label}\.)+[a-z]{{2,63}}", host):
        return host
    # Never send a query to the public server on a configuration error.
    return ""


GEOCODER_HOST = geocoder_host()
