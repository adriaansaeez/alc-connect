from datetime import date

import pytest

from alc_connect.core import cache
from alc_connect.core.auth import AuthHandoff, require
from alc_connect.core.cli_base import parse_date
from alc_connect.core.errors import UsageError


def test_parse_date():
    assert parse_date("2026-12-09") == date(2026, 12, 9)
    assert parse_date("09/12/2026") == date(2026, 12, 9)
    with pytest.raises(UsageError):
        parse_date("9 dic")


def test_handoff_por_defecto_explica_metodos():
    d = AuthHandoff(url="https://sede.example/login").to_dict()
    assert d["modo"] == "handoff" and "Cl@ve" in d["instrucciones"]
    err = require(AuthHandoff(url="https://x"))
    assert err.exit_code == 3 and err.to_dict()["autenticacion"]["url"] == "https://x"


def test_cache_ida_y_vuelta(tmp_path, monkeypatch):
    monkeypatch.setenv("ALC_CACHE_DIR", str(tmp_path))
    cache.save("t", "k", {"a": 1})
    assert cache.load("t", "k", 60) == {"a": 1}
    assert cache.load("t", "k", -1) is None
