import json
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from alc_connect.core import http
from alc_connect.core.http import HttpClient, Response
from alc_alicante import citas, cli

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 8)  # martes, festivo

# Formas reales de citaprevia.alicante.es/citaprevia/api (capturadas el 8 dic 2026, descripciones recortadas).
SERVICIOS = [
    {"id": "D", "nombre": "Deportes", "direccion": "Calle Foguerer Romeu Zarandieta 2", "codigoPostal": "03005",
     "email": "concejalia.deportes@alicante.es", "telefono": "965242162"},
    {"id": "S", "nombre": "SAIC - Servicio Atención Integral Ciudadana", "direccion": ".", "codigoPostal": ".    ",
     "email": "https://saic.alicante.es", "telefono": "010"},
    {"id": "T", "nombre": "Tesorería", "direccion": "Calle Jorge Juan 5 2ª", "codigoPostal": "03002",
     "email": "tesoreria.direccion@alicante-ayto.es", "telefono": "966900886"},
]
COLAS = {
    "D": [],
    "S": [
        {"id": "A", "idServicio": "S", "nombre": "(C/LABRADORES 14) MAÑANA - ALTAS Y MODIFICACIONES DE PADRÓN",
         "descripcion": "<strong>Pida Cita para esta Gestión llamando al 010 o al 900 153 862</p></strong>",
         "maxCitas": 21, "motivo": True, "bono": False, "colaRestringida": True},
        {"id": "H", "idServicio": "S", "nombre": "(C/PORTUGAL 17) MAÑANA - TRÁMITES MUNICIPALES",
         "descripcion": "<H2>CITA PREVIA - TRÁMITES MUNICIPALES</H2><UL><LI>Registro de documentos (solo para personas "
                        "físicas).</LI><LI>Certificado digital.</LI></UL><p>MÁS INFORMACIÓN AQUÍ: <a href=\"https://www."
                        "alicante.es/es/noticias/tramites-saic-sede-electronica\">enlace</a></p>",
         "maxCitas": 15, "motivo": True, "bono": False, "colaRestringida": False},
        {"id": "J", "idServicio": "S", "nombre": "(C/PORTUGAL 17) TARDE - TRÁMITES MUNICIPALES", "descripcion": "x",
         "maxCitas": 15, "motivo": True, "bono": False, "colaRestringida": False},
    ],
    "T": [
        {"id": "B", "idServicio": "T", "nombre": "ALTA DE TERCEROS", "descripcion": "ALTA DE TERCEROS", "maxCitas": 15,
         "motivo": True, "bono": False, "colaRestringida": False},
        {"id": "D", "idServicio": "T", "nombre": "CERTIFICADOS DE NO DÉBITOS", "descripcion": "CERTIFICADOS DE NO DÉBITOS",
         "maxCitas": 15, "motivo": False, "bono": False, "colaRestringida": False},
    ],
}
HORAS = ["09:00:00", "09:30:00", "10:00:00"]
FREE_DAYS = {"2026-12-10", "2026-12-11"}
CITA = {"id": 991, "codigoCita": "ABC123", "fechaCita": "2026-12-10T09:30:00", "nombre": "PRUEBA", "apellido1": "FICTICIA",
        "apellido2": None, "documento": "00000000T", "telefono": "600000000", "correoElectronico": "prueba@example.com",
        "servicio": {"id": "T", "nombre": "Tesorería", "direccion": "Calle Jorge Juan 5 2ª"},
        "cola": {"id": "D", "nombre": "CERTIFICADOS DE NO DÉBITOS"}}


def _json(obj, status=200):
    return Response(status, {"Content-Type": "application/json"}, json.dumps(obj).encode(), "")


def _html(text, status=200):
    return Response(status, {"Content-Type": "text/html; charset=UTF-8"}, text.encode(), "")


class FakeServer:
    def __init__(self):
        self.calls: list[tuple[str, str, bytes | None]] = []
        self.headers: list[dict] = []
        self.citas = {"ABC123": dict(CITA)}
        self.clave_body = ("<html><body><h1>Seleccione el método de identificación de Cl@ve</h1></body></html>", 200)

    def __call__(self, req, timeout):
        url = req.full_url
        self.calls.append((req.get_method(), url, req.data))
        self.headers.append({k.title(): v for k, v in req.header_items()})
        parts = urlsplit(url)
        q = {k: v[0] for k, v in parse_qs(parts.query).items()}
        path = parts.path
        if parts.hostname == "citaprevia.alicante.es":
            if path.endswith("/api/servicio"):
                return _json(SERVICIOS)
            if path.endswith("/api/cola"):
                return _json(COLAS.get(q.get("idServicio"), []))
            if path.endswith("/api/citas-disponibles"):
                return _json(HORAS if q.get("fecha") in FREE_DAYS else [])
            if path.endswith("/api/crear-cita-previa"):
                return _json({"id": 992, "codigoCita": "NEW999", "documento": "00000000T", "tipoDocu": "1"})
            if path.endswith("/api/consultar-cita-previa"):
                c = self.citas.get(q.get("codigoCita"))
                if c and c["documento"] == q.get("documentoIdentidad"):
                    return _json(c)
                return _json({"status": 404, "error": "Not Found", "message": "No se ha encontrado la cita."}, 404)
            if path.endswith("/api/cancelar-cita-previa"):
                body = json.loads(req.data)
                self.citas.pop(body["codigoCita"], None)
                return _json({})
        if parts.hostname == "sedeelectronica.alicante.es":
            if path == "/servicios.php":
                return _html((FIX / "catalogo.html").read_text())
            if path == "/inhabiles.php":
                return _html((FIX / "inhabiles.html").read_text())
            if path.endswith("edictos.rss"):
                return Response(200, {"Content-Type": "application/rss+xml; charset=iso-8859-1"},
                                (FIX / "edictos.rss").read_bytes(), url)
            if path.endswith("identifica-clave.php"):
                return _html((FIX / "clave.html").read_text())
        if parts.hostname == "pasarela.clave.gob.es":
            body, status = self.clave_body
            return _html(body, status)
        if parts.hostname == "www.alicante.es":
            if path in ("/es/node/1747", "/es/tramites/certificado-empadronamiento"):
                return _html((FIX / "tramite.html").read_text())
            if path == "/es/noticias":
                return _html((FIX / "noticias.html").read_text())
            if path == "/es/agenda":
                return _html((FIX / "agenda.html").read_text())
        return Response(404, {"Content-Type": "text/html"}, b"<html>404</html>", url)


@pytest.fixture
def server(monkeypatch, tmp_path):
    fake = FakeServer()
    monkeypatch.setenv("ALC_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(http, "_sleep", lambda s: None)
    monkeypatch.setattr(citas, "today", lambda: TODAY)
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
