"""Modo «tramitar»: plan, capacidades y salvaguardas (sin red), y un recorrido de verdad con Chromium contra una
sede falsa en 127.0.0.1 (se salta si no está el extra `navegador`)."""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from alc_connect.core.cli_base import JsonArgumentParser
from alc_connect.core.output import emit
from alc_connect.tramitar import (Tramite, capacidades, clasificar, cli as tcli, es_credencial, es_firma,
                                  es_identificacion, es_presentar, plan, sesion)

T = Tramite(id="prueba", nombre="Trámite de prueba", municipio="test", comando="alc-test",
            inicio="https://sede.example.es/inicio", descripcion="x", hosts_sede=("sede.example.es",), firma=True,
            datos=[{"id": "finalidad", "pregunta": "¿Para qué?"}])


@pytest.fixture(autouse=True)
def entorno(monkeypatch, tmp_path):
    for k in ("ALC_NAVEGADOR", "ALC_NAVEGADOR_PROVEEDOR", "ALC_NAVEGADOR_CDP", "ALC_NAVEGADOR_VISTA",
              "BROWSERBASE_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("ALC_CACHE_DIR", str(tmp_path / "cache"))


def test_sin_navegador_es_handoff():
    p = plan(T, capacidades("ninguno"))
    assert p["modo"] == "handoff" and p["autenticacion"]["url"] == T.inicio
    assert [s["quien"] for s in p["pasos"]] == ["agente", "persona", "agente"]


def test_auto_sin_remoto_no_tramita(monkeypatch):
    monkeypatch.setattr("alc_connect.tramitar.playwright_instalado", lambda: True)
    assert capacidades()["modo"] == "ninguno"
    monkeypatch.setenv("BROWSERBASE_API_KEY", "x")
    c = capacidades()
    assert c["modo"] == "cli" and c["proveedor"] == "browserbase" and c["vista_en_directo"]


def test_agente_con_navegador_propio():
    p = plan(T, capacidades("agente"))
    acciones = [(s["quien"], s["accion"]) for s in p["pasos"]]
    assert ("persona", "identificarse") in acciones and ("persona", "firmar") in acciones
    assert ("agente", "firmar") not in acciones and "comandos" not in p
    assert any("firma" in r for r in p["reglas"]) and p["autenticacion"]["url"] == T.inicio


def test_plan_cli_da_comandos(monkeypatch):
    monkeypatch.setenv("ALC_NAVEGADOR_CDP", "ws://127.0.0.1:1/x")
    p = plan(T, capacidades("cli"))
    assert p["navegador"]["proveedor"] == "cdp" and p["comandos"]["iniciar"] == "alc-test tramitar iniciar prueba"


@pytest.mark.parametrize("campo,esperado", [
    ({"tipo": "password", "etiqueta": "x"}, True), ({"tipo": "text", "etiqueta": "Contraseña"}, True),
    ({"tipo": "text", "etiqueta": "Código de verificación SMS"}, True), ({"tipo": "text", "etiqueta": "IBAN"}, True),
    ({"tipo": "text", "etiqueta": "Finalidad"}, False), ({"tipo": "text", "etiqueta": "Nombre"}, False)])
def test_credenciales(campo, esperado):
    assert es_credencial(campo) is esperado


def test_firma_y_presentar():
    assert es_firma("Firmar") and es_firma("Firmar con AutoFirma") and not es_firma("Siguiente")
    assert es_presentar("Enviar solicitud") and es_presentar("Presentar") and not es_presentar("Siguiente")


def test_clasificar():
    assert es_identificacion("https://pasarela.clave.gob.es/Proxy2/ServiceProvider")
    assert clasificar("https://pasarela.clave.gob.es/x", "", [], T.hosts_sede) == "identificacion"
    assert clasificar("https://evil.example.com/", "", [], T.hosts_sede) == "fuera"
    campos = [{"tipo": "text", "ref": "a"}]
    assert clasificar("https://sede.example.es/f", "Solicitud", campos, T.hosts_sede) == "formulario"
    assert clasificar("https://sede.example.es/f", "Firme con AutoFirma", [], T.hosts_sede) == "firma"
    assert clasificar("https://sede.example.es/f", "Número de registro: 2026/1", [], T.hosts_sede) == "justificante"


def _run(argv, capsys, catalogo=None):
    p = JsonArgumentParser(prog="alc-test")
    sub = p.add_subparsers(parser_class=JsonArgumentParser)
    tcli.add_parser(sub, catalogo or {"prueba": T})
    a = p.parse_args(argv)
    try:
        code = emit(lambda: a.func(a))
    except SystemExit as e:
        code = e.code
    out, err = capsys.readouterr()
    return code, (json.loads(out) if out.strip() else None), (json.loads(err) if err.strip() else None)


def test_cli_plan_y_sesion_inexistente(capsys):
    code, out, _ = _run(["tramitar", "plan", "prueba", "--navegador", "agente"], capsys)
    assert code == 0 and out["modo"] == "agente"
    code, _, err = _run(["tramitar", "estado", "s-000000000000"], capsys)
    assert code == 2 and "no existe" in err["error"]["mensaje"]
    code, _, err = _run(["tramitar", "estado", "../../etc"], capsys)
    assert code == 2


def test_sesion_caducada_se_cierra(capsys):
    s = {"id": "s-abcdef123456", "tramite": "prueba", "proveedor": "cdp", "cdp": "ws://secreto", "creada": 0, "caduca": 1}
    sesion.guardar(s)
    assert oct((sesion.carpeta() / s["id"] / "sesion.json").stat().st_mode & 0o777) == "0o600"
    code, _, err = _run(["tramitar", "estado", s["id"]], capsys)
    assert code == 6 and not (sesion.carpeta() / s["id"]).exists() and "secreto" not in json.dumps(err)


def test_browserbase_crea_y_libera(monkeypatch):
    from alc_connect.core.http import HttpClient, Response
    calls = []

    def fake(req, timeout):
        calls.append((req.get_method(), req.full_url, req.data))
        if req.full_url.endswith("/sessions"):
            return Response(201, {"Content-Type": "application/json"},
                            json.dumps({"id": "bb1", "connectUrl": "wss://connect.example/?signingKey=SECRETO"}).encode(), "")
        if req.full_url.endswith("/debug"):
            return Response(200, {"Content-Type": "application/json"},
                            json.dumps({"debuggerFullscreenUrl": "https://vista.example/bb1?x=1"}).encode(), "")
        return Response(200, {"Content-Type": "application/json"}, b"{}", "")

    monkeypatch.setenv("BROWSERBASE_API_KEY", "k")
    cl = HttpClient(transport=fake)
    s = sesion.crear("prueba", "browserbase", cl)
    body = json.loads(calls[0][2])
    assert body["keepAlive"] is True and body["region"] == "eu-central-1" and body["timeout"] == 1200
    assert s["vista"] == "https://vista.example/bb1?x=1&navbar=false"
    pub = sesion.publica(s)
    assert "SECRETO" not in json.dumps(pub) and pub["vista_en_directo"].startswith("https://vista.example")
    sesion.cerrar(s, cl)
    assert json.loads(calls[-1][2]) == {"status": "REQUEST_RELEASE"} and calls[-1][1].endswith("/sessions/bb1")


# --------------------------------------------------------------------------- recorrido real con Chromium

FORM = """<html><head><title>Solicitud</title></head><body><h1>Solicitud de certificado</h1>
<form action="/enviado" method="get">
<label for="nom">Nombre</label><input id="nom" name="nombre" required>
<label for="fin">Finalidad</label><select id="fin" name="finalidad"><option value="">--</option>
<option value="ayudas">Ayudas</option><option value="escolar">Matrícula escolar</option></select>
<fieldset><legend>Tipo</legend><label><input type="radio" name="tipo" value="individual">Individual</label>
<label><input type="radio" name="tipo" value="colectivo">Colectivo</label></fieldset>
<label for="pw">Contraseña</label><input id="pw" name="pw" type="password">
<button type="button">Firmar</button><button type="submit">Enviar solicitud</button>
</form></body></html>"""
OK = "<html><body><h1>Solicitud registrada</h1><p>Número de registro: 2026/E/123</p></body></html>"


class _Sede(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        body = (OK if self.path.startswith("/enviado") else FORM).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def _chromium():
    if os.environ.get("ALC_CHROMIUM"):
        return os.environ["ALC_CHROMIUM"]
    for p in ("/opt/pw-browsers/chromium-1243/chrome-linux64/chrome",):
        if Path(p).exists():
            return p
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            path = pw.chromium.executable_path
        return path if Path(path).exists() else None
    except Exception:  # noqa: BLE001
        return None


@pytest.mark.skipif(not __import__("importlib").util.find_spec("playwright"), reason="sin el extra `navegador`")
def test_recorrido_con_chromium(monkeypatch, capsys):
    chrome = _chromium()
    if not chrome:
        pytest.skip("no hay Chromium")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Sede)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    t = Tramite(id="prueba", nombre="Prueba", municipio="test", comando="alc-test", inicio=base + "/form",
                descripcion="x", hosts_sede=("127.0.0.1",), firma=True)
    monkeypatch.setenv("ALC_CHROMIUM", chrome)
    monkeypatch.setenv("ALC_NAVEGADOR_HEADLESS", "1")
    monkeypatch.setenv("ALC_NAVEGADOR_NO_SANDBOX", "1")
    cat = {"prueba": t}
    sid = None
    try:
        code, out, err = _run(["tramitar", "iniciar", "prueba", "--navegador", "cli", "--proveedor", "local"], capsys, cat)
        assert code == 0, err
        sid = out["sesion"]["id"]
        assert out["estado"]["fase"] == "formulario"
        code, out, _ = _run(["tramitar", "estado", sid], capsys, cat)
        campos = {c["ref"]: c for c in out["estado"]["campos"]}
        assert campos["pw"]["credencial"] and campos["pw"]["valor"] is None
        assert {o["valor"] for o in campos["tipo"]["opciones"]} == {"individual", "colectivo"}
        botones = {b["texto"]: b for b in out["estado"]["botones"]}
        assert botones["Firmar"]["firma"] and botones["Enviar solicitud"]["presenta"]

        code, out, _ = _run(["tramitar", "rellenar", sid, "--datos",
                             json.dumps({"nombre": "Persona Prueba", "Finalidad": "Ayudas", "tipo": "colectivo",
                                         "pw": "no", "inventado": 1})], capsys, cat)
        assert code == 0 and set(out["rellenados"]) == {"nombre", "finalidad", "tipo"}
        assert {e["campo"] for e in out["errores"]} == {"pw", "inventado"}
        campos = {c["ref"]: c for c in out["estado"]["campos"]}
        assert campos["nombre"]["valor"] == "Persona Prueba" and campos["finalidad"]["valor"] == "ayudas"
        assert campos["tipo"]["valor"] == "colectivo"

        code, _, err = _run(["tramitar", "pulsar", sid, "Firmar", "--confirmar"], capsys, cat)
        assert code == 2 and "no firma" in err["error"]["mensaje"]
        code, _, err = _run(["tramitar", "pulsar", sid, "Enviar", "solicitud"], capsys, cat)
        assert code == 2 and err["error"]["requiere_confirmacion"]
        code, out, _ = _run(["tramitar", "captura", sid], capsys, cat)
        assert code == 0 and Path(out["captura"]).stat().st_size > 1000
        code, out, err = _run(["tramitar", "pulsar", sid, "Enviar", "solicitud", "--confirmar"], capsys, cat)
        assert code == 0, err
        assert out["estado"]["fase"] == "justificante" and "2026/E/123" in out["estado"]["texto"]
    finally:
        if sid:
            code, out, _ = _run(["tramitar", "cerrar", sid], capsys, cat)
            assert out["cerrada"] and not (sesion.carpeta() / sid).exists()
        srv.shutdown()
