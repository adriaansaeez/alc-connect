"""El registro de municipios que el router conoce (data/municipios.json, viaja con el paquete)."""

import json
import os
import shutil
import unicodedata
from functools import cache
from importlib import resources
from typing import Any

from .core.errors import UsageError


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.strip().lower())
    return "".join(c for c in text if not unicodedata.combining(c)).replace("_", "-")


@cache
def load() -> dict[str, Any]:
    override = os.environ.get("ALC_REGISTRY")
    if override:
        with open(override, encoding="utf-8") as f:
            return json.load(f)
    return json.loads(resources.files("alc_connect").joinpath("data/municipios.json").read_text(encoding="utf-8"))


def municipios() -> list[dict]:
    return load()["municipios"]


def find(name: str) -> dict:
    """El municipio por id, nombre o alias (sin acentos ni mayúsculas). Error de uso con sugerencias si no existe."""
    key = _fold(name)
    for m in municipios():
        names = {_fold(m["id"]), _fold(m["nombre"]), *(_fold(a) for a in m.get("alias", []))}
        if key in names or key.replace(" ", "-") in names:
            return m
    near = [m["id"] for m in municipios() if key[:3] and key[:3] in _fold(m["id"])]
    raise UsageError(f"municipio desconocido: {name!r}",
                     hint=("¿Quizá " + ", ".join(near) + "? " if near else "") + "ejecuta `alc municipios` para ver la lista")


def executable(m: dict) -> str | None:
    """Ruta del CLI del municipio si está instalado y en el PATH."""
    return shutil.which(m["comando"])


def install_spec(m: dict, extras: tuple[str, ...] = ()) -> str:
    repo = os.environ.get("ALC_REPO", load()["repositorio"])
    ref = os.environ.get("ALC_REF")
    at = f"@{ref}" if ref else ""
    name = m["paquete"] + (f"[{','.join(extras)}]" if extras else "")
    return f"{name} @ git+{repo}{at}#subdirectory={m['subdirectorio']}"


def public_view(m: dict) -> dict:
    path = executable(m)
    return {
        "id": m["id"],
        "nombre": m["nombre"],
        "tipo": m.get("tipo", "municipio"),
        "comarca": m.get("comarca"),
        "estado": m["estado"],
        "instalado": path is not None,
        "comando": m["comando"],
        "capacidades": m.get("capacidades", []),
        "web": m.get("web"),
        "sede": m.get("sede"),
    }
