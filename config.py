"""Loads .env secrets and profile.yaml. Everything else imports from here."""
import os
from functools import cache
from pathlib import Path

import yaml

ROOT = Path(__file__).parent

PROFILE = (yaml.safe_load((ROOT / "profile.yaml").read_text()) or {}) if (ROOT / "profile.yaml").exists() else {}


@cache
def _load_env():
    """Only the bot needs secrets. Local agent commands never call env()."""
    for line in (ROOT / ".env").read_text().splitlines() if (ROOT / ".env").exists() else []:
        key, sep, value = line.partition("=")
        if sep and not key.strip().startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def env(key, default=None):
    _load_env()
    return os.environ.get(key) or default
