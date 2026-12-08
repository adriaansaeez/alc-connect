import json
from pathlib import Path

import pytest

from alc_connect.core import http
from alc_connect.core.http import HttpClient, Response
from alc_novelda import cli

FIX = Path(__file__).parent / "fixtures"

CENTROS = [{"centros": [{"id_centro": 1, "nombre": "Ayuntamiento de Novelda", "direccion": "Plaza España, 1", "provincia": "Alicante"}]}]
SERVICIOS = [{"id_servicio": 10, "nombre": "CERTIFICADOS DIGITALES - CP"},
             {"id_servicio": 14, "nombre": "PADRÓN: Altas y cambios de domicilio - CP"},
             {"id_servicio": 11, "nombre": "PADRON.Certificado colectivo, renovación, confirmación"},
             {"id_servicio": 9, "nombre": "REGISTRO - CP"},
             {"id_servicio": 21, "nombre": "REGISTRO CON PAGO DE TASA - CP"}]
CALENDARIO = {"dias_calendario": [{"dia": "2026-12-08", "estado": 2}, {"dia": "2026-12-09", "estado": 0},
                                  {"dia": "2026-12-10", "estado": 1}, {"dia": "2026-12-11", "estado": 0}],
              "dias": [], "periodos": [{"id_periodo": 301}]}
HORAS = [{"hora_cita": "08:30:00", "id_servicio": 9, "idperiodo": 301, "id_centro": 1, "terminal": 1, "fecha_ddmmaaaa": "09/12/26"},
         {"hora_cita": "08:30:00", "id_servicio": 9, "idperiodo": 301, "id_centro": 1, "terminal": 2, "fecha_ddmmaaaa": "09/12/26"},
         {"hora_cita": "09:00:00", "id_servicio": 9, "idperiodo": 301, "id_centro": 1, "terminal": 1, "fecha_ddmmaaaa": "09/12/26"}]


CITAS: list = []


def _json(obj, status=200):
    return Response(status, {"Content-Type": "application/json"}, json.dumps(obj).encode(), "")


def _html(text, status=200):
    return Response(status, {"Content-Type": "text/html; charset=UTF-8"}, text.encode(), "")


class FakeServer:
    """Responde según la URL, como las webs reales de Novelda (formas capturadas en dic 2026)."""

    def __init__(self):
        self.calls: list[tuple[str, str, bytes | None]] = []
        self.overrides: dict[str, list[Response]] = {}

    def __call__(self, req, timeout):
        url = req.full_url
        self.calls.append((req.get_method(), url, req.data))
        for key, queue in self.overrides.items():
            if key in url and queue:
                return queue.pop(0)
        if url.endswith("centrosNoProvincia"):
            return _json(CENTROS)
        if "/servicios/centro/1" in url:
            return _json(SERVICIOS)
        if "/calendario/tipoDia" in url:
            return _json(CALENDARIO)
        if "/disponible/horas/" in url:
            return _json(HORAS if url.endswith("12092026") else [])
        if url.endswith("alta/citaPrevia"):
            return _json({"response": "00", "localizador": "FAKE123", "pin": "0000"})
        if url.endswith("citaPrevia/usuario"):
            return _json(CITAS)
        if url.endswith("baja/citaPrevia"):
            CITAS.clear()
            return _json({"respuesta": "00"})
        if "Clave2Request" in url:
            return _html('<html><body onload="x"><form name="redirectForm" method="post" '
                         'action="https://pasarela.clave.gob.es/Proxy2/ServiceProvider">'
                         '<input type="HIDDEN" name="SAMLRequest" value="UEVQRQ=="/>'
                         '<input type="HIDDEN" name="RelayState" value="_abc"/></form></body></html>')
        if "pasarela.clave.gob.es" in url:
            return _html(getattr(self, "clave_body", None) or "<html><body>Se ha producido un error... 202002 - "
                         "invalid.connector.samlrequest - Error</body></html>", status=500)
        if "PTS_CATSERV&DETALLE" in url:
            return _html((FIX / "detalle.html").read_text())
        if "PTS_CATSERV" in url:
            return _html((FIX / "catalogo.html").read_text())
        if "wp/v2/posts" in url:
            return _json([{"id": 1, "date": "2026-12-06T13:36:19", "link": "https://www.novelda.es/x/",
                           "title": {"rendered": "Novelda conmemora el D&iacute;a"}, "excerpt": {"rendered": "<p>Hola</p>"}}])
        if "tribe/events/v1/events" in url:
            return _json({"events": [{"id": 5, "title": "Navidad 2026", "start_date": "2026-12-05 00:00:00",
                                      "end_date": "2027-01-06 23:59:59", "all_day": True, "venue": [],
                                      "description": "<p>Programa</p>", "url": "https://www.novelda.es/event/navidad-2026/"}],
                          "total": 1})
        return Response(404, {}, b"", url)


@pytest.fixture
def server(monkeypatch, tmp_path):
    fake = FakeServer()
    CITAS[:] = [{"nif": "00000000T", "pin": "0000", "fecha": "2026-12-09", "fecha_ddmmaaaa": "09/12/26",
                 "hora_cita": "09:00:00", "id_centro": 1, "id_servicio": 9, "idperiodo": 301, "terminal": 1,
                 "email": "prueba@example.com", "telefono_movil": "", "nombre_servicio": "REGISTRO - CP"}]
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
