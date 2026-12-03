"""Root conftest: make backend/foodguard_apis importable for kafka tests."""

import sys
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent / "backend" / "foodguard_apis"
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))
