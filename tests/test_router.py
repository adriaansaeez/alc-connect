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
    assert code == 0 and {m["id"] for m in data["municipios"]} >= {"novelda", "monforte-del-cid"}


@pytest.mark.parametrize("name", ["Novelda", "NOVELDA", "monforte", "Monforte del Cid"])
def test_find_por_alias(name):
    assert registry.find(name)["id"] in ("novelda", "monforte-del-cid")


def test_municipio_desconocido(capsys):
    code, _, err = run(["villarriba", "info"], capsys)
    assert code == 2 and json.loads(err)["error"]["tipo"] == "uso"


def test_planificado_no_se_instala(capsys):
    code, _, err = run(["instalar", "monforte"], capsys)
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
