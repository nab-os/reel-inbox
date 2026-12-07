"""Settings from environment variables (see deploy/.env.example)."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


def _env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if value is None or value == "":
        sys.exit(f"missing required environment variable {name}")
    return value


@dataclass(frozen=True)
class Settings:
    token: str                 # shared secret the phone sends
    listen: str                # host:port for the HTTP API
    data: Path                 # queue database, models, cookies, scratch space
    nc_url: str                # Nextcloud base URL as reachable from this container
    nc_host: str               # Host header Nextcloud expects (its trusted domain)
    nc_user: str
    nc_password: str           # an app password, not the account password
    nc_root: str               # top folder in the user's Nextcloud, e.g. "Reels"
    default_folder: str
    whisper_model: Path
    whisper_language: str      # "auto" or a code such as "fr"
    max_tags: int
    ntfy_url: str              # optional: https://ntfy.sh/<topic> for "done/failed" pushes

    @property
    def cookies(self) -> Path:
        return self.data / "cookies.txt"

    @property
    def db(self) -> Path:
        return self.data / "jobs.sqlite3"

    @property
    def work(self) -> Path:
        return self.data / "work"


def load() -> Settings:
    data = Path(os.environ.get("DATA_DIR", "/data"))
    nc_url = _env("NC_URL").rstrip("/")
    return Settings(
        token=_env("TOKEN"),
        listen=os.environ.get("LISTEN", "0.0.0.0:8095"),
        data=data,
        nc_url=nc_url,
        nc_host=os.environ.get("NC_HOST", ""),
        nc_user=_env("NC_USER"),
        nc_password=_env("NC_APP_PASSWORD"),
        nc_root=os.environ.get("NC_ROOT", "Reels").strip("/"),
        default_folder=os.environ.get("DEFAULT_FOLDER", "Inbox"),
        whisper_model=Path(os.environ.get("WHISPER_MODEL", str(data / "models/ggml-small.bin"))),
        whisper_language=os.environ.get("WHISPER_LANGUAGE", "auto"),
        max_tags=int(os.environ.get("MAX_TAGS", "15")),
        ntfy_url=os.environ.get("NTFY_URL", ""),
    )
