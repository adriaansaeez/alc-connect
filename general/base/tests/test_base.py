from datetime import date

import pytest

from alc_base import catastro, identidad, tramites


# --- documento -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("doc,ok,norm", [
    ("12345678Z", True, "12345678Z"), ("12.345.678-z", True, "12345678Z"), ("12345678A", False, "12345678Z"),
    ("X1234567L", True, "X1234567L"), ("Y1234567X", True, "Y1234567X"), ("1234567L", True, "01234567L"),
])
def test_letra_dni_nie(doc, ok, norm):
    v = identidad.validar_documento(doc)
    assert v["valido"] is ok and v["normalizado"] == norm


def test_documento_sin_letra_dice_cual_es(run_cli):
    code, out, _ = run_cli("documento", "validar", "12345678")
    assert code == 0 and out["valido"] is False and out["letra_correcta"] == "Z"


def test_documento_basura():
    assert identidad.validar_documento("hola")["tipo"] is None


# --- validez y renovación ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("tipo,nac,exp,anos", [
    ("dni", date(2023, 1, 1), date(2026, 1, 1), 2), ("dni", date(2000, 6, 1), date(2026, 1, 1), 5),
    ("dni", date(1990, 1, 1), date(2026, 1, 1), 10), ("dni", date(1950, 1, 1), date(2026, 1, 1), None),
    ("pasaporte", date(1950, 1, 1), date(2026, 1, 1), 10), ("pasaporte", date(1996, 1, 2), date(2026, 1, 1), 5),
])
def test_anos_validez(tipo, nac, exp, anos):
    assert identidad.validez(tipo, nac, exp)["anos_validez"] == anos


def test_validez_29_febrero():
    assert identidad.validez("dni", date(1990, 1, 1), date(2024, 2, 29))["caduca"] == "2034-02-28"


def test_renovacion_dni_180_dias():
    r = identidad.renovacion("dni", date(2027, 3, 1), date(2026, 12, 8))
    assert r["renovable_desde"] == "2026-09-02" and r["estado"] == "renovable"
    r = identidad.renovacion("dni", date(2027, 12, 1), date(2026, 12, 8))
    assert r["estado"] == "aun_no" and r["dias_hasta_poder_renovar"] > 0 and not r["puede_pedir_cita"]
    assert identidad.renovacion("dni", date(2026, 1, 1), date(2026, 12, 8))["estado"] == "caducado"


def test_renovacion_pasaporte_12_meses():
    assert identidad.renovacion("pasaporte", date(2027, 11, 30), date(2026, 12, 8))["renovable_desde"] == "2026-11-30"


def test_renovar_cli(run_cli):
    code, out, _ = run_cli("pasaporte", "renovar", "--caduca", "2030-01-01")
    assert code == 0 and out["tipo"] == "pasaporte" and out["estado"] == "aun_no"


# --- requisitos y cita ------------------------------------------------------------------------------------------------

def test_requisitos_caso_y_alias(run_cli):
    code, out, _ = run_cli("dni", "requisitos", "--caso", "robo")
    assert code == 0 and list(out["casos"]) == ["perdida"] and out["casos"]["perdida"]["tasa_eur"] == 12.0
    code, out, _ = run_cli("pasaporte", "requisitos")
    assert set(out["casos"]) == {"renovacion", "perdida"} and out["casos"]["renovacion"]["tasa_eur"] == 30.0


def test_requisitos_caso_desconocido(run_cli):
    code, _, err = run_cli("dni", "requisitos", "--caso", "boda")
    assert code == 2 and "casos" in err["error"]


def test_cita_devuelve_handoff_y_comprueba_datos(run_cli):
    code, out, _ = run_cli("dni", "cita", "--numero", "12345678A", "--soporte", "AB12", "--validez", "31/02/2030",
                           "--equipo", "03093L5D1")
    assert code == 0
    assert out["datos_validos"] is False
    assert {p["campo"] for p in out["problemas"]} == {"numero", "soporte", "validez"}
    auth = out["autenticacion"]
    assert auth["url"].endswith("InicioDNINIE.action") and auth["modo"] == "handoff"
    assert any(a["metodo"] == "dnie" for a in auth["alternativas"])


def test_cita_datos_buenos_y_perdida(run_cli):
    code, out, _ = run_cli("dni", "cita", "--numero", "12345678Z", "--validez", "PERMANENTE", "--soporte", "BAA000589")
    assert out["datos_validos"] is True
    code, out, _ = run_cli("pasaporte", "cita", "--perdida")
    assert out["autenticacion"]["url"].endswith("InicioPerdida.action") and out["datos_necesarios"] == []


# --- catastro ----------------------------------------------------------------------------------------------------------

def test_rc_parcela(run_cli):
    code, out, _ = run_cli("catastro", "rc", "5111025XH9551S")
    assert code == 0 and out["count"] == 2
    i = out["inmuebles"][1]
    assert i["referencia_catastral"] == "5111025XH9551S0002JG"
    assert i["uso"] == "Residencial" and i["superficie_construida_m2"] == 131 and i["ano_construccion"] == 1966
    assert i["participacion_pct"] == 50 and i["direccion"]["codigo_postal"] == "03660"
    assert i["direccion"]["texto"].startswith("CL EMILIO CASTELAR 74 Es:1 Pl:01 Pt:DR")
    assert i["ficha"].endswith("rc1=5111025&rc2=XH9551S")
    assert out["datos_protegidos"]["nivel"] == "medio"


def test_rc_inmueble_con_parcela_y_construcciones(run_cli):
    code, out, _ = run_cli("catastro", "rc", "5111025 XH9551S 0002JG")
    assert code == 0 and out["count"] == 1
    assert out["parcela"]["superficie_m2"] == 168
    assert out["construcciones"] == [{"uso": "VIVIENDA", "tipo": "VIVIENDA COLECTIVA", "superficie_m2": 131}]


def test_rc_no_existe_y_mal_formada(run_cli):
    code, _, err = run_cli("catastro", "rc", "0000000XX0000X")
    assert code == 2 and err["error"]["errores_catastro"][0]["codigo"] == "5"
    code, _, err = run_cli("catastro", "rc", "123")
    assert code == 2 and "20 caracteres" in err["error"]["sugerencia"]


def test_direccion_con_sigla_en_la_calle(run_cli, server):
    code, out, _ = run_cli("catastro", "direccion", "Alicante", "Novelda", "Calle Mayor", "4")
    assert code == 0 and out["count"] == 2 and out["consulta"]["sigla"] == "CL"
    assert "Sigla=CL" in server.calls[0] and "Calle=MAYOR" in server.calls[0] and "Provincia=ALICANTE" in server.calls[0]


def test_direccion_numero_inexistente_sugiere_cercanos(run_cli):
    code, _, err = run_cli("catastro", "direccion", "alicante", "novelda", "mayor", "3")
    assert code == 2
    assert [n["numero"] for n in err["error"]["numeros_cercanos"]] == ["4", "5", "6"]


def test_coordenadas_municipios_calles(run_cli, server):
    code, out, _ = run_cli("catastro", "coordenadas", "38.3847", "-0.7679")
    assert code == 0 and out["parcelas"][0]["parcela"] == "5111025XH9551S"
    assert "CoorX=-0.767900" in server.calls[-1] and "SRS=EPSG%3A4326" in server.calls[-1]
    code, out, _ = run_cli("catastro", "municipios", "alicante", "--buscar", "novelda")
    assert out["municipios"] == [{"nombre": "NOVELDA", "codigo_catastro": "93", "ine": "03093"}]
    code, out, _ = run_cli("catastro", "calles", "alicante", "novelda", "mayor")
    assert out["calles"][0]["nombre"] == "MAYOR" and "TipoVia=&" in server.calls[-1]


def test_separar_sigla():
    assert catastro.separar_sigla("Avda. de la Constitución", None) == ("AV", "DE LA CONSTITUCION")
    assert catastro.separar_sigla("Mayor", None) == (None, "MAYOR")
    assert catastro.separar_sigla("Mayor", "plaza") == ("PZ", "MAYOR")


# --- trámites ------------------------------------------------------------------------------------------------------

def test_tramites_buscar_y_categoria(run_cli):
    code, out, _ = run_cli("tramites", "puntos", "carnet")
    assert code == 0 and [t["id"] for t in out["tramites"]] == ["dgt-puntos"]
    code, out, _ = run_cli("tramites", "--categoria", "hacienda")
    assert {t["categoria"] for t in out["tramites"]} == {"hacienda"}
    code, _, err = run_cli("tramites", "--categoria", "deportes")
    assert code == 2


def test_tramite_ficha_handoff(run_cli):
    code, out, _ = run_cli("tramite", "dgt-puntos")
    assert code == 0 and out["autenticacion"]["metodos"] == ["clave", "certificado"]
    code, out, _ = run_cli("tramite", "dgt-multas")
    assert out["autenticacion"] is None
    code, _, err = run_cli("tramite", "dgt-nada")
    assert code == 2 and "dgt-puntos" in err["error"]["parecidos"]


def test_catalogo_ids_unicos_y_https():
    ids = [t["id"] for t in tramites.CATALOGO]
    assert len(ids) == len(set(ids))
    assert all(t["url"].startswith("https://") for t in tramites.CATALOGO)


def test_info(run_cli):
    code, out, _ = run_cli("info")
    assert code == 0 and "catastro" in out["capacidades"]


def test_direccion_sin_numerero_inline_consulta_numerero(run_cli, server, monkeypatch):
    from alc_connect.core.http import Response
    orig = server.__call__

    def fake(req, timeout):
        if "Consulta_DNPLOC" in req.full_url:
            server.calls.append(req.full_url)
            return Response(200, {"Content-Type": "application/json"},
                            b'{"consulta_dnplocResult":{"control":{"cuerr":1},"lerr":[{"cod":"43","des":"EL NUMERO NO EXISTE"}]}}', "")
        return orig(req, timeout)
    monkeypatch.setattr(type(server), "__call__", lambda self, req, timeout: fake(req, timeout))
    code, _, err = run_cli("catastro", "direccion", "alicante", "novelda", "mayor", "3")
    assert code == 2 and len(err["error"]["numeros_cercanos"]) == 3
    assert any("ObtenerNumerero" in c for c in server.calls)
