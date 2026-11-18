"""Read and write Chopper's settings.

Settings live in ~/.chopper/settings.json, outside the project folder,
because they belong to you and not to the code. Delete that file and
Chopper goes back to defaults. Nothing here is secret, so it is plain
readable JSON on purpose.
"""

import json
from pathlib import Path

SETTINGS_DIR = Path.home() / ".chopper"
SETTINGS_FILE = SETTINGS_DIR / "settings.json"

DEFAULTS = {
    "width": 200,
    "height": 230,
    "appearance_override": "auto",
    "position": None,
    "peek_mode": False,
}


def load():
    """Return saved settings, falling back to defaults for anything missing."""
    settings = dict(DEFAULTS)
    try:
        text = SETTINGS_FILE.read_text()
    except FileNotFoundError:
        return settings
    try:
        settings.update(json.loads(text))
    except json.JSONDecodeError:
        print(f"[chopper] {SETTINGS_FILE} is not valid JSON. Using defaults.")
    return settings


def save(settings):
    """Write settings to disk, creating ~/.chopper if it is not there."""
    SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(settings, indent=2))
