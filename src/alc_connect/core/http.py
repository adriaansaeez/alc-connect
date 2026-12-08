"""Cliente HTTP mínimo sobre urllib (sin dependencias), con las reglas de cortesía de renfe-cli:

- Se identifica con su propio User-Agent (`alc-connect/<versión>`), no se hace pasar por un navegador.
- Reintenta solo fallos puntuales: un 500, 502, 503 o 504, o una conexión rechazada o caída. Hasta 3 intentos,
  con 1 s y 2 s de pausa. Cada petición reintentada queda en `client.retries` para la salida.
- No reintenta nunca un bloqueo (403, 429), una página HTML donde se esperaba JSON (protección anti-bots) ni un
  timeout (ya ha costado el timeout entero).
"""

import gzip
import http.cookiejar
import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from collections.abc import Callable
from typing import Any

from .. import package_version
from .errors import AlcError, ApiShapeError, BlockedError, UpstreamError, UsageError

USER_AGENT = f"alc-connect/{package_version} (+https://github.com/adriaansaeez/alc-connect)"
PAUSES = (1.0, 2.0)
RETRY_STATUSES = (500, 502, 503, 504)
DEFAULT_TIMEOUT = 20.0

_sleep = time.sleep  # los tests lo sustituyen


class Response:
    def __init__(self, status: int, headers: dict[str, str], body: bytes, url: str):
        self.status = status
        self.headers = {k.lower(): v for k, v in headers.items()}
        self.body = body
        self.url = url

    @property
    def text(self) -> str:
        charset = "utf-8"
        ctype = self.headers.get("content-type", "")
        if "charset=" in ctype:
            charset = ctype.split("charset=")[-1].split(";")[0].strip() or "utf-8"
        try:
            return self.body.decode(charset, errors="replace")
        except LookupError:
            return self.body.decode("utf-8", errors="replace")

    def looks_html(self) -> bool:
        head = self.body[:200].lstrip().lower()
        return "html" in self.headers.get("content-type", "") or head.startswith((b"<!doctype", b"<html"))

    def json(self) -> Any:
        if self.looks_html():
            raise BlockedError("el servidor devolvió una página HTML donde se esperaba JSON (posible protección anti-bots)",
                               status=self.status)
        try:
            return json.loads(self.body.decode("utf-8"))
        except ValueError as exc:
            raise ApiShapeError("la respuesta no es JSON válido; la web puede haber cambiado", status=self.status) from exc


Transport = Callable[[urllib.request.Request, float], Response]


def _urllib_transport(req: urllib.request.Request, timeout: float, opener=None) -> Response:
    try:
        with (opener.open if opener else urllib.request.urlopen)(req, timeout=timeout) as r:  # noqa: S310
            raw, status, headers, url = r.read(), r.status, dict(r.headers.items()), r.geturl()
    except urllib.error.HTTPError as e:
        raw, status, headers, url = e.read() or b"", e.code, dict(e.headers.items()) if e.headers else {}, req.full_url
    enc = {k.lower(): v for k, v in headers.items()}.get("content-encoding", "").lower()
    if enc == "gzip":
        raw = gzip.decompress(raw)
    elif enc == "deflate":
        raw = zlib.decompress(raw)
    return Response(status, headers, raw, url)


def cookie_transport(jar: http.cookiejar.CookieJar | None = None) -> Transport:
    """Un transporte que guarda las cookies en memoria (también las de las redirecciones). Para webs con sesión de
    servidor, como las sedes Wicket de Gestiona. Las cookies no se escriben nunca en disco."""
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar or http.cookiejar.CookieJar()))
    return lambda req, timeout: _urllib_transport(req, timeout, opener)


class HttpClient:
    """Un cliente por ejecución del CLI. `transport` se puede sustituir en los tests. Con `cookies=True` mantiene
    una sesión (cookies en memoria) durante la ejecución."""

    def __init__(self, *, timeout: float = DEFAULT_TIMEOUT, transport: Transport | None = None, cookies: bool = False):
        self.timeout = timeout
        self.transport = transport or (cookie_transport() if cookies else _urllib_transport)
        self.retries: list[dict] = []

    def request(self, method: str, url: str, *, params: dict | None = None, json_body: Any = None,
                form: dict | None = None, headers: dict | None = None, label: str | None = None,
                check: bool = True, retry: bool = True) -> Response:
        """`check=False` devuelve la respuesta tal cual, sea cual sea su estado (sin reintentos por estado)."""
        if params:
            url = f"{url}{'&' if '?' in url else '?'}{urllib.parse.urlencode(params)}"
        data = None
        hdrs = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip", "Accept-Language": "es-ES,es;q=0.9"}
        if json_body is not None:
            data = json.dumps(json_body).encode("utf-8")
            hdrs["Content-Type"] = "application/json;charset=UTF-8"
        elif form is not None:
            data = urllib.parse.urlencode(form).encode("utf-8")
            hdrs["Content-Type"] = "application/x-www-form-urlencoded"
        hdrs.update(headers or {})
        label = label or f"{method} {urllib.parse.urlsplit(url).path}"
        entry: dict | None = None
        for attempt in range(len(PAUSES) + 1):
            last = attempt == len(PAUSES)
            req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
            try:
                resp = self.transport(req, self.timeout)
                err = self._check(resp) if check else None
            except (TimeoutError, socket.timeout):
                err = UpstreamError(f"tiempo de espera agotado ({self.timeout:.0f} s)")
            except urllib.error.URLError as exc:
                reason = exc.reason
                if isinstance(reason, (TimeoutError, socket.timeout)):
                    err = UpstreamError(f"tiempo de espera agotado ({self.timeout:.0f} s)")
                else:
                    err = UpstreamError("sin conexión con el servidor", transient=f"sin conexión ({type(reason).__name__})")
            except (ConnectionError, OSError) as exc:
                err = UpstreamError("conexión cortada", transient=f"conexión cortada ({type(exc).__name__})")
            if err is None:
                if entry is not None:
                    entry["intentos"], entry["recuperada"] = attempt + 1, True
                return resp
            if err.transient is None or last or not retry:
                if entry is not None:
                    entry["intentos"] = attempt + 1
                    entry["errores"].append(err.transient or err.message)
                err.retries = [dict(e) for e in self.retries]
                raise err
            if entry is None:
                entry = {"peticion": label, "intentos": 0, "errores": [], "recuperada": False}
                self.retries.append(entry)
            entry["intentos"] = attempt + 1
            entry["errores"].append(err.transient)
            _sleep(PAUSES[attempt])
        raise AssertionError("inalcanzable")  # pragma: no cover

    @staticmethod
    def _check(resp: Response) -> AlcError | None:
        s = resp.status
        if 200 <= s < 300:
            return None
        if s in (403, 429):
            return BlockedError("el servidor ha bloqueado o limitado la petición; espera antes de reintentar", status=s)
        if s in RETRY_STATUSES:
            if resp.looks_html() and s != 500:
                return BlockedError("el servidor devolvió una página de error o de espera", status=s)
            return UpstreamError("error del servidor", status=s, transient=f"error del servidor ({s})")
        if 400 <= s < 500:
            return UsageError("el servidor rechazó la petición", status=s)
        return ApiShapeError("respuesta inesperada del servidor", status=s)

    def get_json(self, url: str, **kw) -> Any:
        return self.request("GET", url, headers={"Accept": "application/json"}, **kw).json()

    def get_text(self, url: str, **kw) -> str:
        return self.request("GET", url, **kw).text

    def post_json(self, url: str, body: Any, **kw) -> Any:
        """POST con cuerpo JSON. Si la operación no es idempotente (reservar, anular), pasa retry=False."""
        return self.request("POST", url, json_body=body, headers={"Accept": "application/json"}, **kw).json()
