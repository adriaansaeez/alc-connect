import json
import sys

import pytest

from alc_connect import cli, registry


def run(argv, capsys):
    try:
        code = cli.main(argv)
    except SystemExit as e:
        code = e.code
    out, err = capsys.readouterr()
    return code, out, err


def test_municipios_lista(capsys):
    code, out, _ = run(["municipios"], capsys)
    data = json.loads(out)
    assert code == 0 and {m["id"] for m in data["municipios"]} >= {"novelda", "monforte"}


@pytest.mark.parametrize("name", ["Novelda", "NOVELDA", "monforte", "Monforte del Cid"])
def test_find_por_alias(name):
    assert registry.find(name)["id"] in ("novelda", "monforte")


def test_municipio_desconocido(capsys):
    code, _, err = run(["villarriba", "info"], capsys)
    assert code == 2 and json.loads(err)["error"]["tipo"] == "uso"


def test_planificado_no_se_instala(capsys, monkeypatch, tmp_path):
    data = registry.load()
    reg = tmp_path / "municipios.json"
    reg.write_text(json.dumps(data | {"municipios": data["municipios"] + [
        {"id": "villena", "nombre": "Villena", "estado": "planificado", "comando": "alc-villena",
         "paquete": "alc-villena", "subdirectorio": "municipios/villena", "alias": []}]}))
    monkeypatch.setenv("ALC_REGISTRY", str(reg))
    registry.load.cache_clear()
    try:
        code, _, err = run(["instalar", "villena"], capsys)
    finally:
        monkeypatch.delenv("ALC_REGISTRY")
        registry.load.cache_clear()
    assert code == 2 and "planificado" in json.loads(err)["error"]["mensaje"]


def test_instalar_imprimir_no_ejecuta(capsys, monkeypatch):
    monkeypatch.setattr(cli.shutil, "which", lambda n: "/usr/bin/uv" if n == "uv" else None)
    code, out, _ = run(["instalar", "novelda", "--imprimir"], capsys)
    cmd = json.loads(out)["instalados"][0]["comando"]
    assert code == 0 and cmd[:3] == ["uv", "tool", "install"]
    assert cmd[-1] == "alc-novelda @ git+https://github.com/adriaansaeez/alc-connect#subdirectory=municipios/novelda"


def test_no_instalado_da_codigo_4(capsys, monkeypatch):
    monkeypatch.setattr(registry.shutil, "which", lambda n: None)
    code, _, err = run(["novelda", "info"], capsys)
    e = json.loads(err)["error"]
    assert code == 4 and e["instalar"] == ["alc", "instalar", "novelda"]


def test_despacha_con_exec(capsys, monkeypatch):
    seen = {}
    monkeypatch.setattr(registry.shutil, "which", lambda n: "/bin/alc-novelda")
    monkeypatch.setattr(cli.os, "execv", lambda p, a: seen.update(path=p, argv=a))
    if sys.platform != "win32":
        run(["novelda", "citas", "dias", "registro"], capsys)
        assert seen == {"path": "/bin/alc-novelda", "argv": ["/bin/alc-novelda", "citas", "dias", "registro"]}


def test_banner_solo_en_terminal(capsys, monkeypatch):
    from alc_connect import banner
    monkeypatch.setattr(banner, "wants_banner", lambda stream=None: False)
    code, out, _ = run([], capsys)
    assert code == 0 and "\x1b[" not in out and "alc municipios" in out
    monkeypatch.setattr(banner, "wants_banner", lambda stream=None: True)
    monkeypatch.setenv("NO_COLOR", "1")
    code, out, _ = run([], capsys)
    assert code == 0 and "\x1b[" not in out and "Novelda" in out


def test_banner_truecolor_y_256(monkeypatch):
    from alc_connect import banner
    from alc_connect.banner_art import PIXELS
    tc = banner.art("truecolor", 200)
    assert len(tc) == len(PIXELS) // 2 and "38;2;" in tc[0]
    assert "38;5;" in banner.art("256", 200)[0]
    assert banner.art("truecolor", 10) == []  # terminal demasiado estrecha: sin dibujo
