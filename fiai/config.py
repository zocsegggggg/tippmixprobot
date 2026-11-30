import os
import sys
from pathlib import Path


def data_directory() -> Path:
    if override := os.environ.get("FIAI_DATA_DIR"):
        return Path(override).expanduser().resolve()
    if getattr(sys, "frozen", False):
        installation = Path(sys.executable).resolve().parent
        if (installation / "portable.flag").is_file():
            return installation / "data"
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "FootballIntelligenceAI"


RESOURCES = Path(__file__).resolve().parent / "resources"
