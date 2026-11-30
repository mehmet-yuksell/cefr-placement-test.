"""ASGI entrypoint of the API on Vercel (see vercel.json and docs/DEPLOY_VERCEL.md).

The repository uses a src layout. Putting ``src`` first on the import path makes the deployed function import the
code of this checkout whether or not the platform also installed the package, and the data paths (item bank,
audio) then resolve inside this checkout. A serverless function is frozen between requests, so the in-process idle
sweep is off; idle sessions still close when they are next touched.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("PLACEMENT_EXPIRY_SWEEP_SECONDS", "0")

from placement_api.app import create_app  # after the sys.path change above

app = create_app()
