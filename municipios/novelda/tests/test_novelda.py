import json

from alc_novelda import sede


def test_servicios_limpia_nombres_y_cachea(run_cli, server):
    code, out, _ = run_cli("citas", "servicios")
    assert code == 0
    names = [s["nombre"] for s in out["centros"][0]["servicios"]]
    assert "REGISTRO" in names and "CERTIFICADOS DIGITALES" in names
    assert out["desde_cache"] is False
    n = len(server.calls)
    code, out, _ = run_cli("citas", "servicios")
    assert out["desde_cache"] is True and len(server.calls) == n


def test_dias_solo_libres(run_cli):
    code, out, _ = run_cli("citas", "dias", "registro")
    assert code == 0
    assert out["servicio"] == {"id": 9, "nombre": "REGISTRO"}
    assert out["dias_libres"] == ["2026-12-09", "2026-12-11"]
    assert out["calendario"] is None


def test_servicio_ambiguo_da_error_de_uso(run_cli):
    code, _, err = run_cli("citas", "dias", "padron")
    assert code == 2
    assert err["error"]["tipo"] == "uso"
    assert {s["id"] for s in err["error"]["servicios"]} == {14, 11}


def test_nombre_exacto_gana_a_coincidencia_parcial(run_cli):
    # En la web real "registro" casa con "REGISTRO" y con "REGISTRO CON PAGO DE TASA".
    code, out, _ = run_cli("citas", "dias", "registro")
    assert code == 0 and out["servicio"]["id"] == 9
    code, out, _ = run_cli("citas", "dias", "registro tasa")
    assert code == 0 and out["servicio"]["id"] == 21


def test_horas_usa_formato_mmddyyyy_y_quita_duplicados(run_cli, server):
    code, out, _ = run_cli("citas", "horas", "9", "--fecha", "2026-12-09")
    assert code == 0
    assert [h["hora"] for h in out["horas"]] == ["08:30", "09:00"]
    assert server.calls[-1][1].endswith("/servicio/9/fecha/12092026")


def test_proxima(run_cli):
    code, out, _ = run_cli("citas", "proxima", "registro")
    assert code == 0 and out["fecha"] == "2026-12-09" and out["count"] == 2
    assert out["otros_dias_libres"] == ["2026-12-11"]


def test_reservar_sin_confirmar_no_envia(run_cli, server):
    code, out, _ = run_cli("citas", "reservar", "9", "-f", "2026-12-09", "--hora", "09:00", "--nif", "00000000T",
                           "--nombre", "Prueba", "--apellidos", "Ficticia")
    assert code == 0 and out["enviado"] is False
    assert not any(c[1].endswith("alta/citaPrevia") for c in server.calls)


def test_reservar_confirmado_envia_cuerpo_de_la_web(run_cli, server):
    code, out, _ = run_cli("citas", "reservar", "9", "-f", "2026-12-09", "--hora", "09:00", "--nif", "00000000t",
                           "--nombre", "Prueba", "--apellidos", "Ficticia", "--email", "prueba@example.com", "--confirmar")
    assert code == 0 and out["enviado"] is True and out["pin"] == "0000"
    method, url, data = server.calls[-1]
    body = json.loads(data)
    assert method == "POST" and url.endswith("alta/citaPrevia")
    assert body["hora_cita"] == "09:00:00" and body["fecha_ddmmaaaa"] == "09/12/26"
    assert body["id_periodo"] == 301 and body["nif"] == "00000000T" and body["recaptcha"] is None


def test_reservar_hora_ocupada(run_cli):
    code, _, err = run_cli("citas", "reservar", "9", "-f", "2026-12-09", "--hora", "13:00", "--nif", "00000000T",
                           "--nombre", "A", "--apellidos", "B")
    assert code == 2 and err["error"]["horas_libres"] == ["08:30", "09:00"]


def test_tramites_busqueda_y_filtros(run_cli):
    code, out, _ = run_cli("tramites", "padron")
    assert code == 0 and out["total"] == 2
    code, out, _ = run_cli("tramites", "--area", "urbanismo")
    assert [t["codigo"] for t in out["tramites"]] == ["URB.01"]
    assert out["tramites"][0]["areas"][0].startswith("URBANISMO")
    code, out, _ = run_cli("tramites", "--online")
    assert {t["codigo"] for t in out["tramites"]} == {"09.01.01.02.S1", "PAD.02"}


def test_tramite_ficha_y_handoff(run_cli):
    code, out, _ = run_cli("tramite", "09.01.01.02.S1")
    assert code == 0
    c = out["campos"]
    assert c["plazos"] == "No está sujeto a plazo." and c["tasas"] == "No está sujeto a tasa."
    assert c["nivel_identificacion"].startswith("Alto")
    assert out["documentos_descargables"][0]["url"].startswith("https://sede.novelda.es/sta/docs/GetDocumentServlet")
    assert out["autenticacion"]["nivel"] == "alto" and out["autenticacion"]["modo"] == "handoff"
    assert "DETALLE=6269003807968397306127" in out["autenticacion"]["url"]


def test_catalogo_sin_dataset_es_api_cambiada():
    import pytest
    from alc_connect.core.errors import ApiShapeError
    with pytest.raises(ApiShapeError):
        sede.parse_catalog("<html></html>")


def test_sede_acceder_privada_y_publica(run_cli):
    code, out, _ = run_cli("sede", "acceder", "notificaciones")
    assert code == 0
    assert out["autenticacion"]["url"].endswith("Clave2Request?APP_CODE=STA&PAGE_CODE=BUZONDOC")
    code, out, _ = run_cli("sede", "acceder", "tablon")
    assert out["autenticacion"] is None and "PTS_TABLON" in out["url"]


def test_noticias_y_agenda(run_cli):
    code, out, _ = run_cli("noticias", "-n", "1")
    assert code == 0 and out["noticias"][0]["titulo"] == "Novelda conmemora el Día"
    code, out, _ = run_cli("agenda", "--desde", "2026-12-01")
    assert code == 0 and out["eventos"][0]["titulo"] == "Navidad 2026" and out["eventos"][0]["lugar"] is None


def test_reintenta_un_503_y_lo_registra(run_cli, server):
    from conftest import _json
    server.overrides["wp/v2/posts"] = [_json({}, status=503)]
    code, out, _ = run_cli("noticias")
    assert code == 0
    assert out["reintentos"] == [{"peticion": "noticias", "intentos": 2, "errores": ["error del servidor (503)"], "recuperada": True}]


def test_bloqueo_403_no_se_reintenta(run_cli, server):
    from conftest import _html
    server.overrides["wp/v2/posts"] = [_html("<html>denied</html>", status=403)]
    n = len(server.calls)
    code, _, err = run_cli("noticias")
    assert code == 5 and err["error"]["tipo"] == "bloqueado"
    assert len(server.calls) == n + 1


def test_html_donde_se_espera_json_es_bloqueo(run_cli, server):
    from conftest import _html
    server.overrides["wp/v2/posts"] = [_html("<html>Request Rejected</html>")]
    code, _, err = run_cli("noticias")
    assert code == 5


def test_error_de_uso_es_json(run_cli):
    code, _, err = run_cli("citas", "horas", "9")
    assert code == 2 and err["error"]["tipo"] == "uso"


def test_reservar_devuelve_pin_y_manda_data_mail(run_cli, server):
    code, out, _ = run_cli("citas", "reservar", "9", "-f", "2026-12-09", "--hora", "09:00", "--nif", "00000000T",
                           "--nombre", "Prueba", "--apellidos", "Ficticia", "--email", "prueba@example.com", "--confirmar")
    assert out["pin"] == "0000" and out["localizador"] == "FAKE123" and out["resultado"] == "ok"
    body = json.loads(server.calls[-1][2])
    assert body["data_mail"]["correo"]["text"] == "prueba@example.com"
    assert body["center"]["id_centro"] == 1 and body["nombre_servicio"] == "REGISTRO - CP"


def test_reservar_dni_con_cita_previa(run_cli, server):
    from conftest import _json
    server.overrides["alta/citaPrevia"] = [_json({"response": "03"})]
    code, _, err = run_cli("citas", "reservar", "9", "-f", "2026-12-09", "--hora", "09:00", "--nif", "00000000T",
                           "--nombre", "A", "--apellidos", "B", "--confirmar")
    assert code == 2 and "ya tiene una cita" in err["error"]["mensaje"]


def test_consultar_y_anular(run_cli, server):
    code, out, _ = run_cli("citas", "consultar", "--nif", "00000000T", "--pin", "0000")
    assert code == 0 and out["citas"][0] == {"fecha": "09/12/26", "hora": "09:00", "servicio": "REGISTRO", "centro": 1,
                                             "localizador": None}
    code, out, _ = run_cli("citas", "anular", "--nif", "00000000T", "--pin", "0000")
    assert code == 0 and out["enviado"] is False
    code, out, _ = run_cli("citas", "anular", "--nif", "00000000T", "--pin", "0000", "--confirmar")
    assert code == 0 and out["anulada"] is True
    body = json.loads([c for c in server.calls if c[1].endswith("baja/citaPrevia")][0][2])
    assert body == {"id_centro": 1, "id_servicio": 9, "id_periodo": 301, "fecha": "2026-12-09", "hora_cita": "09:00:00",
                    "terminal": 1, "email": "prueba@example.com", "telefono_movil": ""}


def test_estado_clave_detecta_error_de_pasarela(run_cli, server):
    code, out, _ = run_cli("sede", "estado-clave")
    assert code == 0 and out["funciona"] is False and out["codigo_error"] == "202002"
    assert "certificado" in out["explicacion"] and out["alternativa"]["metodo"] == "certificado"
    method, url, data = server.calls[-1]
    assert method == "POST" and b"SAMLRequest=UEVQRQ%3D%3D" in data and b"RelayState=_abc" in data


def test_estado_clave_error_sin_codigo(run_cli, server):
    server.clave_body = "<html><body>Se ha producido un error... <p>invalid.sp.domain</p> Por favor</body></html>"
    code, out, _ = run_cli("sede", "estado-clave")
    assert code == 0 and out["funciona"] is False and out["codigo_error"] is None
    assert out["error"] == "invalid.sp.domain" and "dominio" in out["explicacion"]


def test_reservar_cuerpo_igual_que_la_web(run_cli, server):
    """Campos que la web envía de una forma concreta (capturado de la propia web, 8 dic 2026)."""
    run_cli("citas", "reservar", "9", "-f", "2026-12-09", "--hora", "09:00", "--nif", "00000000T",
            "--nombre", "Prueba", "--apellidos", "Ficticia", "--confirmar")
    body = json.loads(server.calls[-1][2])
    assert body["fecha_peticion"] is None
    assert body["data_mail"]["departamento"] == {"label": "Departamento"}


def test_reservar_500_no_se_reintenta(run_cli, server):
    from conftest import _json
    server.overrides["alta/citaPrevia"] = [_json({"error": {"resultado": "00", "literal_error": "boom"}}, status=500)] * 3
    code, _, err = run_cli("citas", "reservar", "9", "-f", "2026-12-09", "--hora", "09:00", "--nif", "00000000T",
                           "--nombre", "A", "--apellidos", "B", "--confirmar")
    assert code == 5 and err["error"]["servidor"] == "boom"
    assert sum(1 for c in server.calls if c[1].endswith("alta/citaPrevia")) == 1


def test_anular_por_localizador_sin_dni(run_cli, server):
    code, out, _ = run_cli("citas", "reservar", "9", "-f", "2026-12-09", "--hora", "09:00", "--nif", "00000000T",
                           "--nombre", "Prueba", "--apellidos", "Ficticia", "--email", "prueba@example.com", "--confirmar")
    loc = out["localizador"]
    code, out, _ = run_cli("citas", "anular", "--localizador", loc)
    assert code == 0 and out["enviado"] is False
    code, out, _ = run_cli("citas", "anular", "--localizador", loc, "--confirmar")
    assert code == 0 and out["enviado"] is True and out["anulada"] is True
    body = json.loads([c for c in server.calls if c[1].endswith("baja/citaPrevia")][-1][2])
    assert body == {"id_centro": 1, "id_servicio": 9, "id_periodo": 301, "fecha": "09/12/26", "hora_cita": "09:00:00",
                    "terminal": 1, "email": "prueba@example.com", "telefono_movil": ""}
    assert not any(b"00000000T" in (c[2] or b"") for c in server.calls if c[1].endswith("baja/citaPrevia"))
    code, _, err = run_cli("citas", "anular", "--localizador", loc, "--confirmar")
    assert code == 2  # ya no está guardada
