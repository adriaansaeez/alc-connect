"""Sesiones de navegador del modo «tramitar» (solo librería estándar).

Cada `tramitar iniciar` crea una sesión: un navegador al que el CLI se vuelve a conectar por CDP en cada comando
(`estado`, `rellenar`, `pulsar`...), porque el CLI es un proceso corto y el trámite dura minutos. Proveedores:

- `browserbase`: navegador en la nube de Browserbase (BROWSERBASE_API_KEY, opcional BROWSERBASE_PROJECT_ID). Se
  crea con keepAlive y región eu-central-1 y da una URL de vista en directo con la que la persona ve y usa ese
  navegador desde su móvil.
- `cdp`: cualquier navegador remoto que ya exista (ALC_NAVEGADOR_CDP=ws://... o http://...). Si el proveedor da
  una vista en directo, pásala en ALC_NAVEGADOR_VISTA para que el CLI la devuelva.
- `local`: un Chromium en este ordenador, con ventana, en un perfil temporal. Solo sirve si la persona está
  delante de este ordenador (no para WhatsApp).

Qué se guarda: un JSON por sesión (permisos 0600) con el proveedor, la URL de conexión (en Browserbase lleva una
clave de firma: no sale nunca en la salida del CLI) y la caducidad. Nunca cookies, datos del formulario ni
capturas fuera de la carpeta de la sesión. `cerrar` borra el navegador, el perfil y la carpeta; cualquier comando
sobre una sesión caducada la cierra.
"""

import contextlib
import json
import os
import secrets
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from ..core import cache
from ..core.errors import AlcError, UsageError
from ..core.http import HttpClient

NAMESPACE = "tramitar"
BROWSERBASE_API = "https://api.browserbase.com/v1"


class NavegadorNoDisponible(AlcError):
    """No hay navegador con el que tramitar (falta Playwright, el proveedor o la sesión). Código 6: el agente
    vuelve al modo handoff con `autenticacion.url`."""

    exit_code = 6
    kind = "navegador_no_disponible"


def minutos() -> int:
    try:
        return max(5, min(60, int(os.environ.get("ALC_TRAMITAR_MINUTOS", "20"))))
    except ValueError:
        return 20


def carpeta() -> Path:
    return cache.cache_dir(NAMESPACE) / "sesiones"


def _ruta(sid: str) -> Path:
    if not sid.replace("-", "").isalnum():
        raise UsageError(f"identificador de sesión no válido: {sid!r}")
    return carpeta() / sid


def guardar(s: dict) -> None:
    d = _ruta(s["id"])
    d.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        os.chmod(d, 0o700)
    p = d / "sesion.json"
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False)


def cargar(sid: str) -> dict:
    p = _ruta(sid) / "sesion.json"
    try:
        s = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise UsageError(f"no existe la sesión {sid!r} (o ya se cerró)", hint="empieza otra con `tramitar iniciar`") from None
    if time.time() > s["caduca"]:
        cerrar(s)
        raise NavegadorNoDisponible("la sesión caducó y se ha cerrado", hint="empieza otra con `tramitar iniciar`",
                                    extra={"sesion": sid})
    return s


def publica(s: dict) -> dict:
    """Lo que se puede enseñar de una sesión (nunca la URL de conexión)."""
    return {"id": s["id"], "tramite": s["tramite"], "proveedor": s["proveedor"], "vista_en_directo": s.get("vista"),
            "creada": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(s["creada"])),
            "caduca": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(s["caduca"]))}


# --------------------------------------------------------------------------- proveedores

def _bb_headers() -> dict:
    key = os.environ.get("BROWSERBASE_API_KEY")
    if not key:
        raise NavegadorNoDisponible("falta BROWSERBASE_API_KEY")
    return {"X-BB-API-Key": key}


def _browserbase(client: HttpClient, segundos: int) -> dict:
    body: dict = {"keepAlive": True, "timeout": segundos, "region": os.environ.get("BROWSERBASE_REGION", "eu-central-1")}
    if os.environ.get("BROWSERBASE_PROJECT_ID"):
        body["projectId"] = os.environ["BROWSERBASE_PROJECT_ID"]
    if os.environ.get("ALC_NAVEGADOR_MOVIL"):
        body["browserSettings"] = {"viewport": {"width": 360, "height": 800}}
    r = client.request("POST", f"{BROWSERBASE_API}/sessions", json_body=body, headers=_bb_headers(),
                       label="browserbase-crear", retry=False)
    data = r.json()
    dbg = client.request("GET", f"{BROWSERBASE_API}/sessions/{data['id']}/debug", headers=_bb_headers(),
                         label="browserbase-vista").json()
    vista = dbg.get("debuggerFullscreenUrl")
    if vista:
        vista += ("&" if "?" in vista else "?") + "navbar=false"
    return {"cdp": data["connectUrl"], "proveedor_id": data["id"], "vista": vista}


def _chromium() -> str:
    path = os.environ.get("ALC_CHROMIUM")
    if path:
        return path
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise NavegadorNoDisponible("falta Playwright para abrir un Chromium local") from exc
    with sync_playwright() as p:
        return p.chromium.executable_path


def _local(sid: str) -> dict:
    perfil = Path(tempfile.mkdtemp(prefix=f"alc-{sid}-"))
    args = [_chromium(), f"--user-data-dir={perfil}", "--remote-debugging-port=0", "--no-first-run",
            "--no-default-browser-check", "about:blank"]
    if os.environ.get("ALC_NAVEGADOR_HEADLESS"):
        args.insert(1, "--headless=new")
    if os.environ.get("ALC_NAVEGADOR_NO_SANDBOX"):
        args.insert(1, "--no-sandbox")
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    port_file = perfil / "DevToolsActivePort"
    for _ in range(100):
        if port_file.exists() and len(port_file.read_text().splitlines()) >= 2:
            port, path = port_file.read_text().splitlines()[:2]
            return {"cdp": f"ws://127.0.0.1:{port}{path}", "pid": proc.pid, "perfil": str(perfil), "vista": None}
        if proc.poll() is not None:
            break
        time.sleep(0.1)
    with contextlib.suppress(OSError):
        proc.kill()
    shutil.rmtree(perfil, ignore_errors=True)
    raise NavegadorNoDisponible("no se pudo arrancar Chromium en este ordenador",
                                hint="instálalo con `playwright install chromium` o indica ALC_CHROMIUM")


def crear(tramite_id: str, proveedor: str, client: HttpClient | None = None) -> dict:
    sid = "s-" + secrets.token_hex(6)
    seg = minutos() * 60
    if proveedor == "browserbase":
        info = _browserbase(client or HttpClient(), seg)
    elif proveedor == "cdp":
        cdp = os.environ.get("ALC_NAVEGADOR_CDP")
        if not cdp:
            raise NavegadorNoDisponible("falta ALC_NAVEGADOR_CDP con la URL del navegador remoto")
        info = {"cdp": cdp, "vista": os.environ.get("ALC_NAVEGADOR_VISTA")}
    else:
        info = _local(sid)
    now = time.time()
    s = {"id": sid, "tramite": tramite_id, "proveedor": proveedor, "creada": now, "caduca": now + seg, **info}
    guardar(s)
    return s


def cerrar(s: dict, client: HttpClient | None = None) -> dict:
    hecho = []
    if s["proveedor"] == "browserbase" and s.get("proveedor_id"):
        with contextlib.suppress(AlcError, KeyError, ValueError):
            (client or HttpClient()).request("POST", f"{BROWSERBASE_API}/sessions/{s['proveedor_id']}",
                                             json_body={"status": "REQUEST_RELEASE"}, headers=_bb_headers(),
                                             label="browserbase-cerrar", retry=False)
            hecho.append("navegador remoto liberado")
    if s.get("pid"):
        with contextlib.suppress(OSError):
            os.killpg(s["pid"], signal.SIGTERM) if hasattr(os, "killpg") else os.kill(s["pid"], signal.SIGTERM)
            hecho.append("Chromium local cerrado")
    if s.get("perfil"):
        shutil.rmtree(s["perfil"], ignore_errors=True)
        hecho.append("perfil temporal borrado")
    shutil.rmtree(_ruta(s["id"]), ignore_errors=True)
    hecho.append("datos de la sesión borrados")
    return {"sesion": s["id"], "cerrada": True, "hecho": hecho}
