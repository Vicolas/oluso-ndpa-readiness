"""Shared pytest setup."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

# `streamlit run app/Home.py` puts app/ on sys.path, which is how pages import
# `components`. Streamlit's AppTest runs a page file directly, so we add app/
# here to reproduce the real import path.
APP_DIR = PROJECT_ROOT / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))
