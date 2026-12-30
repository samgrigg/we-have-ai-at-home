"""Locations for this workspace app and its preserved bootstrap artifacts."""

import os
from pathlib import Path

from dotenv import dotenv_values

APP_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = APP_ROOT.parent.parent
BOOTSTRAP_DIR = REPO_ROOT / "docs/bootstrap/maple-street"


def environment_values(env_path=None):
    """App-local settings override legacy root settings; process environment wins."""
    if env_path is not None:
        values = dotenv_values(env_path)
    else:
        values = {**dotenv_values(REPO_ROOT / ".env"), **dotenv_values(APP_ROOT / ".env")}
    return {**values, **os.environ}
