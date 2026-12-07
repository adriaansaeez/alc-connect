"""Caché pequeña en disco (JSON con caducidad). Escritura atómica, legible solo por el usuario. Si no se puede
escribir, solo cuesta repetir la petición la próxima vez."""

import contextlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any


def cache_dir(namespace: str) -> Path:
    base = os.environ.get("ALC_CACHE_DIR")
    if base:
        root = Path(base)
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Caches" / "alc-connect"
    elif os.name == "nt":
        root = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "alc-connect" / "Cache"
    else:
        root = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "alc-connect"
    return root / namespace


def write_atomic(path: Path, text: str) -> None:
    tmp = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.stem}-", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
        tmp = None
    except (OSError, UnicodeError):
        pass
    finally:
        if tmp is not None:
            with contextlib.suppress(OSError):
                os.unlink(tmp)


def load(namespace: str, key: str, ttl_seconds: float) -> Any | None:
    """El valor guardado si tiene menos de `ttl_seconds`; si no, None."""
    if os.environ.get("ALC_NO_CACHE"):
        return None
    path = cache_dir(namespace) / f"{key}.json"
    try:
        if time.time() - path.stat().st_mtime > ttl_seconds:
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def save(namespace: str, key: str, value: Any) -> None:
    if os.environ.get("ALC_NO_CACHE"):
        return
    write_atomic(cache_dir(namespace) / f"{key}.json", json.dumps(value, ensure_ascii=False))
