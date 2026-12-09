import json
from pathlib import Path

import pytest

from alc_connect.core import http
from alc_connect.core.http import HttpClient, Response
from alc_aspe import cli

FIX = Path(__file__).parent / "fixtures"
DEPORTES_PAGE = ('<html><head><meta name="csrf-token" content="TOKEN123"></head><body>Reserva de pistas</body></html>')


def _json(obj, status=200):
    return Response(status, {"Content-Type": "application/json"}, json.dumps(obj).encode(), "")


def _html(text, status=200):
    return Response(status, {"Content-Type": "text/html; charset=UTF-8"}, text.encode(), "")


class FakeServer:
    """Responde según la URL, como las webs reales de Aspe (formas capturadas el 8 dic 2026)."""

    def __init__(self):
        self.calls: list[tuple[str, str, bytes | None, dict]] = []
        self.overrides: dict[str, list[Response]] = {}
        self.clave_body: str | None = None

    def __call__(self, req, timeout):
        url = req.full_url
        self.calls.append((req.get_method(), url, req.data, dict(req.header_items())))
        for key, queue in self.overrides.items():
            if key in url and queue:
                return queue.pop(0)
        if "Clave2Request" in url:
            return _html('<html><body onload="x"><form name="redirectForm" method="post" '
                         'action="https://pasarela.clave.gob.es/Proxy2/ServiceProvider">'
                         '<input type="HIDDEN" name="SAMLRequest" value="UEVQRQ=="/>'
                         '<input type="HIDDEN" name="RelayState" value="_abc"/></form></body></html>')
        if "pasarela.clave.gob.es" in url:
            if self.clave_body:
                return _html(self.clave_body, status=500)
            return _html("<html><body><main>Seleccione el método de identificación de Cl@ve. Cl@ve Móvil, "
                         "DNIe / Certificado electrónico, Cl@ve permanente. Más información en clave.gob.es</main>"
                         "</body></html>")
        if "PTS_CATSERV&DETALLE" in url:
            return _html((FIX / "detalle.html").read_text())
        if "PTS_CATSERV" in url:
            return _html((FIX / "catalogo.html").read_text())
        if "deporsite.net/reserva-" in url:
            return _html(DEPORTES_PAGE)
        if url.endswith("llamadaAjax/solicitaDisponibilidad"):
            body = (req.data or b"").decode()
            if "IdDeporte=2" in body:
                return _json(json.loads((FIX / "deporsite_tenis.json").read_text()))
            if "IdDeporte=1" in body:
                return _json(json.loads((FIX / "deporsite_padel.json").read_text()))
            if "IdDeporte=5" in body:
                return _json(json.loads((FIX / "deporsite_padel3.json").read_text()))
            return _json({"HoraInicio": "08:00:00", "Intervalo": 60, "Pistas": []})
        if "wp/v2/posts" in url:
            return _json([{"id": 162682, "date": "2026-12-07T10:25:12", "link": "https://aspe.es/vias/",
                           "title": {"rendered": "V&Iacute;AS Integraci&oacute;n Aspe"},
                           "excerpt": {"rendered": "<p>Taller</p>"}}])
        return Response(404, {}, b"", url)


@pytest.fixture
def server(monkeypatch, tmp_path):
    fake = FakeServer()
    monkeypatch.setenv("ALC_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(http, "_sleep", lambda s: None)
    monkeypatch.setattr(cli, "make_client", lambda: HttpClient(transport=fake))
    return fake


@pytest.fixture
def run_cli(server, capsys):
    def _run(*argv):
        try:
            code = cli.main(list(argv))
        except SystemExit as e:
            code = e.code
        out, err = capsys.readouterr()
        return code, (json.loads(out) if out.strip() else None), (json.loads(err) if err.strip().startswith("{") else err)
    return _run


@pytest.fixture(autouse=True)
def ahora_fijo(monkeypatch):
    """Fija «ahora» en el 8 dic 2026 a mediodía: los datos de prueba son del 9 dic y no deben depender del reloj."""
    from datetime import datetime as _dt

    from alc_connect.plataformas import deporsite

    class _Fijo(_dt):
        @classmethod
        def now(cls, tz=None):
            return _dt(2026, 12, 8, 12, 0, tzinfo=tz)

    monkeypatch.setattr(deporsite, "datetime", _Fijo)
