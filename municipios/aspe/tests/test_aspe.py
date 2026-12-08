import os
from datetime import date, datetime

import pytest

from alc_aspe import cli
from alc_aspe.deportes import DEPORSITE
from alc_aspe.sede import SEDE
from alc_connect.core.errors import ApiShapeError
from alc_connect.core.http import HttpClient


def test_info(run_cli):
    code, out, _ = run_cli("info")
    assert code == 0 and out["municipio"]["id"] == "aspe" and "deportes" in out["capacidades"]


def test_tramites_lista_y_cachea(run_cli, server):
    code, out, _ = run_cli("tramites")
    assert code == 0 and out["total"] == 5 and out["desde_cache"] is False
    code, out, _ = run_cli("tramites")
    assert out["desde_cache"] is True
    assert sum("PTS_CATSERV" in c[1] for c in server.calls) == 1


def test_tramites_busqueda_por_palabra_codigo_y_filtros(run_cli):
    _, out, _ = run_cli("tramites", "vado")
    assert [t["codigo"] for t in out["tramites"]] == ["GUAVADOS"]
    _, out, _ = run_cli("tramites", "urb-dr-6")
    assert out["tramites"][0]["codigo"] == "URB-DR-6"
    _, out, _ = run_cli("tramites", "--area", "urbanismo")
    assert [t["codigo"] for t in out["tramites"]] == ["URB-DR-6"] and out["tramites"][0]["areas"] == ["Urbanismo"]
    _, out, _ = run_cli("tramites", "--familia", "rentas")
    assert [t["codigo"] for t in out["tramites"]] == ["IIVTNU"]
    _, out, _ = run_cli("tramites", "--online")
    assert "GENERICA" not in [t["codigo"] for t in out["tramites"]] and out["total"] == 4


def test_area_desconocida(run_cli):
    code, _, err = run_cli("tramites", "--area", "astronautica")
    assert code == 2 and err["error"]["tipo"] == "uso" and err["error"]["areas"]


def test_areas_y_familias(run_cli):
    _, out, _ = run_cli("areas")
    assert {"id": "URB", "nombre": "Urbanismo"} in out["areas"]
    assert {"nombre": "Urbanismo", "tramites": 1} in out["familias"]


def test_ficha_formato_sta2_y_handoff(run_cli):
    code, out, _ = run_cli("tramite", "URB-DR-6")
    assert code == 0
    c = out["campos"]
    assert c["finalidad"].startswith("Declaración responsable de obra menor")
    assert c["nivel_identificacion"] == "Substancial:\nAcceso mediante sistema Cl@ve"
    assert "Justificante de ingreso de la tasa fiscal" in c["documentos"]
    assert c["documentos"].count("\n") >= 3  # un documento por línea
    assert out["documentos_descargables"] == [{"texto": "AQUI", "url": "https://aspe.es/wp-content/uploads/2025/06/URB6.pdf"}]
    auth = out["autenticacion"]
    assert auth["nivel"] == "medio" and auth["url"].startswith("https://sede.aspe.es/sta/CarpetaPublic/doEvent?")
    assert "DETALLE=6269000906649897907609" in auth["url"]
    assert "alc-aspe oficinas" in out["presencial_info"]


def test_ficha_por_codigo_sin_mayusculas(run_cli):
    code, out, _ = run_cli("tramite", "urb-dr-6")
    assert code == 0 and out["codigo"] == "URB-DR-6"


def test_tramite_inexistente(run_cli):
    code, _, err = run_cli("tramite", "NOEXISTE")
    assert code == 2 and "alc-aspe tramites" in err["error"]["sugerencia"]


def test_catalogo_sin_dataset_es_api_cambiada():
    with pytest.raises(ApiShapeError):
        SEDE.parse_catalog("<html></html>")


def test_sede_acceder_privada_y_publica(run_cli):
    code, out, _ = run_cli("sede", "acceder", "recibos")
    assert code == 0
    a = out["autenticacion"]
    assert a["url"] == "https://sede.aspe.es/sta/CarpetaPrivate/Clave2Request?APP_CODE=STA&PAGE_CODE=OVC_RECIBOS"
    assert a["alternativas"][0]["url"].endswith("Certificate?APP_CODE=STA&PAGE_CODE=OVC_RECIBOS")
    _, out, _ = run_cli("sede", "acceder", "pagar")
    assert out["autenticacion"] is None and out["url"].endswith("PAGE_CODE=OVC_SPT")
    code, _, err = run_cli("sede", "acceder", "nada")
    assert code == 2 and err["error"]["privadas"]


def test_sede_secciones(run_cli):
    _, out, _ = run_cli("sede", "secciones")
    assert {s["id"] for s in out["privadas"]} >= {"padron", "notificaciones", "recibos", "expedientes"}


def test_estado_clave_funciona(run_cli, server):
    code, out, _ = run_cli("sede", "estado-clave")
    assert code == 0 and out["funciona"] is True and out["error"] is None
    post = [c for c in server.calls if "pasarela" in c[1]][0]
    assert post[0] == "POST" and b"SAMLRequest=UEVQRQ%3D%3D" in post[2]
    headers = {k.lower(): v for k, v in post[3].items()}
    assert headers["origin"] == "https://sede.aspe.es" and "Clave2Request" in headers["referer"]


def test_estado_clave_error(run_cli, server):
    server.clave_body = "<html><body>Se ha producido un error 202002 - untrusted.certificate.saml - Error</body></html>"
    _, out, _ = run_cli("sede", "estado-clave")
    assert out["funciona"] is False and out["codigo_error"] == "202002" and out["alternativa"]["metodo"] == "certificado"


def test_deportes_disponibilidad_tenis_solo_libres(run_cli, server):
    code, out, _ = run_cli("deportes", "disponibilidad", "tenis", "-f", "2026-12-09")
    assert code == 0 and out["fecha"] == "2026-12-09"
    p1, p2 = out["pistas"]
    assert p1["nombre"] == "PISTA TENIS 1" and p1["duracion_minutos"] == [60, 120]
    assert [s["hora"] for s in p1["franjas"]] == ["08:00", "09:00", "10:00", "11:00", "12:00", "13:00", "14:00",
                                                  "15:00", "16:00", "21:00", "22:00"]
    assert "10:00" not in [s["hora"] for s in p2["franjas"]]
    assert out["franjas_libres"] == 11 + 7 and p1["reservar"] == "https://aspe.deporsite.net/reserva-tenis"
    # Primero la página (token CSRF y cookies), luego la llamada AJAX con el token.
    get, post = [c for c in server.calls if "deporsite" in c[1]]
    assert get[0] == "GET" and post[0] == "POST"
    assert b"FechaInicio=09%2F12%2F2026" in post[2] and b"IdDeporte=2" in post[2] and b"IdCentro=-1" in post[2]
    headers = {k.lower(): v for k, v in post[3].items()}
    assert headers["x-csrf-token"] == "TOKEN123" and headers["x-requested-with"] == "XMLHttpRequest"


def test_deportes_padel_junta_los_dos_grupos_de_pistas(run_cli, server):
    _, out, _ = run_cli("deportes", "disponibilidad", "pádel", "-f", "2026-12-09", "--todas")
    assert [p["nombre"] for p in out["pistas"]] == ["PISTA PADEL 1", "PISTA PADEL 2", "PISTA PADEL 3"]
    pad3 = out["pistas"][2]
    assert pad3["franjas"][0] == {"hora": "08:30", "fin": "10:00", "estado": "festivo"}
    assert pad3["franjas"][8]["estado"] == "ocupado" and pad3["modalidades"] == ["Dobles"]
    assert pad3["reservar"].endswith("/reserva-padel3")
    assert out["estados"] == ["festivo", "libre", "ocupado"]
    assert sum(1 for c in server.calls if c[0] == "GET" and "deporsite" in c[1]) == 1  # un token para las dos consultas


def test_franjas_estados_y_pasado():
    data = {"HoraInicio": "08:00:00", "Intervalo": 30,
            "Pistas": [{"IdPista": 1, "Nombre": "X", "Disponibilidad": "000001330455", "LapsosIntervalo": 2,
                        "MinimoLapsoReserva": 1, "MaximoLapsoReserva": 2}]}
    fr = DEPORSITE.franjas(data, date(2026, 12, 9), datetime(2026, 12, 9, 8, 30))
    assert [(f["hora"], f["fin"], f["estado"]) for f in fr[0]["franjas"]] == [
        ("08:00", "09:00", "pasado"), ("09:00", "10:00", "libre"), ("10:00", "11:00", "ocupado"),
        ("11:00", "12:00", "fuera_de_plazo"), ("12:00", "13:00", "no_disponible"), ("13:00", "14:00", "fuera_de_plazo")]
    assert fr[0]["duracion_minutos"] == [60, 120]


def test_deporte_desconocido(run_cli):
    code, _, err = run_cli("deportes", "disponibilidad", "curling")
    assert code == 2 and err["error"]["deportes"] == ["padel", "tenis"]


def test_token_csrf_rechazado_es_bloqueo(run_cli, server):
    from alc_connect.core.http import Response
    server.overrides["solicitaDisponibilidad"] = [Response(419, {"Content-Type": "application/json"},
                                                           b'{"message": "CSRF token mismatch."}', "")]
    code, _, err = run_cli("deportes", "disponibilidad", "tenis", "-f", "2026-12-09")
    assert code == 5 and err["error"]["http_status"] == 419


def test_pagina_sin_token_es_web_cambiada(run_cli, server):
    from alc_connect.core.http import Response
    server.overrides["reserva-tenis"] = [Response(200, {"Content-Type": "text/html"}, b"<html></html>", "")]
    code, _, err = run_cli("deportes", "disponibilidad", "tenis")
    assert code == 7


def test_deportes_proxima_salta_dias_sin_hueco(run_cli, server, monkeypatch):
    from alc_connect.core.http import Response
    vacio = Response(200, {"Content-Type": "application/json"},
                     b'{"HoraInicio":"08:00:00","Intervalo":60,"Pistas":[{"IdPista":14,"Nombre":"T","Disponibilidad":"111","LapsosIntervalo":1}]}', "")
    server.overrides["solicitaDisponibilidad"] = [vacio]
    code, out, _ = run_cli("deportes", "proxima", "tenis")
    assert code == 0 and out["franjas_libres"] > 0
    assert sum(1 for c in server.calls if "solicitaDisponibilidad" in c[1]) == 2


def test_deportes_reservar_es_handoff(run_cli, server):
    code, out, _ = run_cli("deportes", "reservar", "padel", "-f", "2026-12-09", "--hora", "11:00")
    assert code == 0 and not server.calls
    a = out["autenticacion"]
    assert a["url"] == "https://aspe.deporsite.net/reserva-padel" and a["metodos"] == ["usuario_deportes"]
    assert "09/12/2026 a las 11:00" in a["instrucciones"] and "16 años" in out["aviso"]


def test_oficinas_y_citas(run_cli):
    _, out, _ = run_cli("oficinas")
    assert out["oficinas"][0]["direccion"].startswith("Plaza Mayor, 1")
    _, out, _ = run_cli("citas")
    assert out["cita_previa_online"] is False and out["como_pedirla"][0]["valor"] == "96 691 99 00"


def test_noticias(run_cli, server):
    _, out, _ = run_cli("noticias", "-n", "1", "--buscar", "empleo")
    assert out["noticias"][0]["titulo"] == "VÍAS Integración Aspe"
    assert "search=empleo" in [c for c in server.calls if "wp-json" in c[1]][0][1]


def test_error_de_uso_es_json(run_cli):
    code, _, err = run_cli("deportes", "disponibilidad")
    assert code == 2 and err["error"]["tipo"] == "uso"


def test_cliente_real_tiene_cookies():
    assert isinstance(cli.make_client(), HttpClient)


@pytest.mark.live
@pytest.mark.skipif(os.environ.get("ALC_LIVE") != "1", reason="solo con ALC_LIVE=1 (llama a las webs reales)")
def test_live_catalogo_deportes_y_clave():
    cl = HttpClient(transport=__import__("alc_connect.plataformas.deporsite", fromlist=["x"]).cookie_transport())
    cat = SEDE.tramites(cl, refresh=True, limit=500)
    assert cat["total"] > 50
    ficha = SEDE.tramite(cl, "URB-DR-6")
    assert ficha["campos"].get("nivel_identificacion")
    dep = DEPORSITE.disponibilidad(cl, "tenis", date.today(), todas=True)
    assert dep["pistas"] and all(p["franjas"] for p in dep["pistas"])
    clave = SEDE.estado_clave(cl)
    assert isinstance(clave["funciona"], bool) and (clave["funciona"] or clave["explicacion"])
