"""Only the UI language is persisted. Consent and conversion settings are per run."""
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from typing import Optional


def preference_path() -> Path:
    if sys.platform == "darwin":
        folder = Path.home() / "Library/Application Support/Photo Date Restore"
    else:
        folder = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "photo-date-restore"
    return folder / "preferences.json"


def load_language(path: Optional[Path] = None) -> str:
    try:
        data = json.loads((path or preference_path()).read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("language") == "ja":
            return "ja"
    except (OSError, ValueError, RuntimeError):
        pass
    return "en"


def save_language(language: str, path: Optional[Path] = None) -> bool:
    temporary = None
    try:
        path = path or preference_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump({"language": "ja" if language == "ja" else "en"}, stream)
        os.replace(temporary, path)
        return True
    except (OSError, ValueError, RuntimeError):
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
        return False
