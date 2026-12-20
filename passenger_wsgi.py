"""Passenger entry point for shared hosting; FastAPI is exposed as WSGI."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from a2wsgi import ASGIMiddleware

from main import app

application = ASGIMiddleware(app)
