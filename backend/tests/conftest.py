"""Test bootstrap: import paths and shared auth header."""

import os
import sys
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "foodguard_apis"
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

os.environ.setdefault("FOODGUARD_API_KEY", "foodguard-demo")

API_HEADERS = {"X-API-Key": os.environ["FOODGUARD_API_KEY"]}
