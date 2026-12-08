from __future__ import annotations

import os
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "settings.toml"


def _load_dotenv(path: Path = ROOT / ".env") -> None:
    """Load simple KEY=VALUE settings without overriding the process environment."""
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()
with CONFIG_PATH.open("rb") as _config_file:
    _FILE_CONFIG = tomllib.load(_config_file)


def setting(section: str, key: str, default=None):
    return _FILE_CONFIG.get(section, {}).get(key, default)


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default)


def database_path() -> Path:
    path = Path(env("DATABASE_PATH", "data/helpdesk.sqlite3"))
    return path if path.is_absolute() else ROOT / path

