import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from alc_connect.core import http
from alc_connect.core.http import HttpClient, Response
from alc_base import cli

FIX = Path(__file__).parent / "fixtures"


def _fix(name, status=200):
    return Response(status, {"Content-Type": "application/json; charset=utf-8"}, (FIX / name).read_bytes(), "")


class FakeCatastro:
    """Responde como los servicios JSON del Catastro (formas capturadas en vivo el 8 dic 2026)."""

    def __init__(self):
        self.calls: list[str] = []

    def __call__(self, req, timeout):
        url = req.full_url
        self.calls.append(url)
        parts = urlsplit(url)
        q = {k: v[0] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
        op = parts.path.rsplit("/", 1)[-1]
        if op == "Consulta_DNPRC":
            rc = q["RefCat"]
            if rc == "5111025XH9551S":
                return _fix("dnprc_parcela.json")
            if rc == "5111025XH9551S0002JG":
                return _fix("dnprc_inmueble.json")
            return _fix("dnprc_error.json")
        if op == "Consulta_DNPLOC":
            return _fix("dnploc.json" if q.get("Numero") == "4" and q.get("Calle") == "MAYOR" else "dnploc_error.json")
        if op == "ObtenerNumerero":
            return _fix("numerero.json")
        if op == "ObtenerCallejero":
            return _fix("callejero.json")
        if op == "ObtenerMunicipios":
            return _fix("municipios.json")
        if op == "Consulta_RCCOOR":
            return _fix("rccoor.json")
        return Response(404, {}, b"", url)


@pytest.fixture
def server(monkeypatch, tmp_path):
    fake = FakeCatastro()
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
