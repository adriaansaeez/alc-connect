import os

import pytest

from alc_connect.core.http import HttpClient
from alc_connect.plataformas import gestiona


def test_info(run_cli):
    code, out, _ = run_cli("info")
    assert code == 0 and out["municipio"]["sede"] == "https://monfortedelcid.sedelectronica.es"


def test_tramites_busca_sin_acentos_y_marca_online(run_cli, server):
    code, out, _ = run_cli("tramites", "instancia", "general")
    assert code == 0
    assert [t["nombre"] for t in out["tramites"]] == ["Instancia General", "Instancia General Recursos Humanos"]
    assert out["tramites"][0]["online"] is True
    assert out["tramites"][0]["url"] == "https://monfortedelcid.sedelectronica.es/catalog/t/5161fa8d-970e-4b48-a506-b2ac34ceafe5"
    code, out, _ = run_cli("tramites", "consignacion")
    assert out["tramites"][0]["online"] is False and out["tramites"][0]["estado"] is None
    code, out, _ = run_cli("tramites", "ilumina")
    assert out["tramites"][0]["plazo_cerrado"] is True and out["tramites"][0]["nombre"].endswith("“ILUMINA MONFORTE”")
    n = len(server.calls)
    code, out, _ = run_cli("tramites", "--online")
    assert out["desde_cache"] is True and len(server.calls) == n
    assert out["total"] == 5


def test_tramite_por_nombre_exacto_y_handoff(run_cli):
    code, out, _ = run_cli("tramite", "Instancia", "General")
    assert code == 0
    assert out["codigo_sia"] == "1148338"
    assert out["campos"]["plazo_de_presentacion"] == "Continuo"
    assert out["campos"]["descripcion"].startswith("Este trámite permite")
    assert out["documentos"] == []
    assert out["normativa"][0] == {"norma": "Ley 39/2015, de 1 de octubre, del Procedimiento Administrativo Comun de "
                                           "las Administraciones Publicas.", "articulos": "Art. 13.d, Art. 14",
                                   "url": "https://www.boe.es/eli/es/l/2015/10/01/39/con"}
    auth = out["autenticacion"]
    assert auth["url"] == "https://monfortedelcid.sedelectronica.es/catalog/tw/5161fa8d-970e-4b48-a506-b2ac34ceafe5"
    assert auth["metodos"] == ["clave"] and auth["modo"] == "handoff"


def test_tramite_documentos_y_observaciones(run_cli):
    code, out, _ = run_cli("tramite", "204ec12b-a488-4d59-8431-ede5e73cc562")
    assert code == 0
    docs = {d["nombre"]: d for d in out["documentos"]}
    modelo = docs["Modelo de declaración responsable"]
    assert modelo["obligatorio"] and modelo["tipo"] == "obligatoria" and modelo["tiene_modelo"]
    assert modelo["validez"] == "Original o copia auténtica"
    memoria = docs["Memoria del espectáculo o actividad"]
    assert memoria["segun_el_caso"] and not memoria["tiene_modelo"]
    tasa = docs["Justificante del pago de las tasas correspondientes"]
    assert tasa["tipo"] == "opcional" and not tasa["obligatorio"]
    assert "mínimo de un mes" in out["campos"]["observaciones"]
    assert "las carpas" in out["campos"]["descripcion"]


def test_tramite_ambiguo(run_cli):
    code, _, err = run_cli("tramite", "instancia")
    assert code == 2 and len(err["error"]["tramites"]) == 2


def test_citas_servicios_con_agendas(run_cli, server):
    code, out, _ = run_cli("citas", "servicios")
    assert code == 0
    padron = next(s for s in out["servicios"] if s["nombre"] == "Padrón Municipal de Habitantes")
    cert = padron["agendas"][0]
    assert cert["id"] == "70ce148e-c296-4d2d-9f41-1716329b402a"
    assert cert["horario"] == "L-V de 9:00 a 14:00" and cert["primer_dia_publicado"] == "2026-12-09"
    assert cert["medios"] == ["Presencial"] and cert["observaciones"].startswith("ESTO ES UNA CITA DE: CERTIFICADO EMPADRONAMIENTO\n")
    n = len(server.calls)
    code, out, _ = run_cli("citas", "servicios")
    assert out["desde_cache"] is True and len(server.calls) == n


def test_citas_dias_y_horas(run_cli, server):
    code, out, _ = run_cli("citas", "dias", "certificado empadronamiento")
    assert code == 0
    assert out["dias_libres"] == ["2026-12-10", "2026-12-11"]
    assert out["dias"][0]["dia_semana"] == "jueves"
    code, out, _ = run_cli("citas", "horas", "certificado empadronamiento", "-f", "10/12/2026")
    assert code == 0 and out["horas"] == ["09:00", "09:30", "10:30"]
    # las acciones del asistente van por Ajax de Wicket
    assert all(c[0] == "GET" or c[2].get("next") == "1" for c in server.calls if "citaprevia" in c[1])


def test_citas_agenda_sin_huecos(run_cli):
    code, out, _ = run_cli("citas", "proxima", "altas")
    assert code == 0 and out["fecha"] is None and "primer_dia_disponible" not in out
    code, out, _ = run_cli("citas", "horas", "altas", "-f", "2026-12-10")
    assert out["count"] == 0 and out["dias_libres"] == []


def test_citas_proxima_salta_dias_llenos(run_cli):
    code, out, _ = run_cli("citas", "proxima", "urbanismo")
    assert out["fecha"] is None
    code, out, _ = run_cli("citas", "proxima", "certificados digitales")  # nombre del servicio con una sola agenda
    assert out["fecha"] == "2026-12-14" and out["horas"] == ["08:00", "08:10"]


def test_citas_agenda_ambigua_o_desconocida(run_cli):
    code, _, err = run_cli("citas", "dias", "certificado")
    assert code == 2
    code, _, err = run_cli("citas", "dias", "pasaporte")
    assert code == 2 and "servicios" in err["error"]


def test_reservar_sin_confirmar_llega_al_paso_4_y_no_envia(run_cli, server):
    code, out, _ = run_cli("citas", "reservar", "certificado empadronamiento", "-f", "2026-12-10", "--hora", "9:30",
                           "--nif", "00000000t", "--nombre", "Prueba", "--apellido1", "Ficticia")
    assert code == 0 and out["enviado"] is False
    assert out["aceptado_por_la_sede"]["fecha_hora"] == "10/12/2026 09:30"
    assert out["datos"]["nif"] == "00000000T"
    assert server.reservas == []


def test_reservar_confirmado_envia_el_formulario(run_cli, server):
    code, out, _ = run_cli("citas", "reservar", "certificado empadronamiento", "-f", "2026-12-10", "--hora", "10:30",
                           "--nif", "00000000T", "--nombre", "Prueba", "--apellido1", "Ficticia", "--apellido2", "Test",
                           "--email", "prueba@example.com", "--confirmar")
    assert code == 0 and out["enviado"] is True and out["numero_cita"] == "2026-000123"
    sent = server.reservas[0]
    assert sent["solicitorData.nif"] == "00000000T"
    assert sent["physicalContainer:solicitorData.name"] == "Prueba"
    assert sent["physicalContainer:solicitorData.secondSurname"] == "Test"
    assert sent["nifType:nifCountry"] == "ESP" and sent["media"] == "FACE_TO_FACE"
    assert "attention" not in sent  # los campos deshabilitados no se envían, como en el navegador
    assert sent["subject"].startswith("CERTIFICADO EMPADRONAMIENTO")


def test_reservar_hora_ocupada(run_cli, server):
    code, _, err = run_cli("citas", "reservar", "certificado empadronamiento", "-f", "2026-12-10", "--hora", "13:00",
                           "--nif", "00000000T", "--nombre", "P", "--apellido1", "F", "--confirmar")
    assert code == 2 and err["error"]["horas"] == ["09:00", "09:30", "10:30"]
    assert server.reservas == []


def test_consultar(run_cli):
    code, out, _ = run_cli("citas", "consultar", "--nif", "00000000T", "--numero", "2026-000123")
    assert code == 0 and "Número de cita: 2026-000123" in out["respuesta"]


def test_tablon(run_cli):
    code, out, _ = run_cli("tablon", "--buscar", "ibi")
    assert code == 0 and out["count"] == 1
    a = out["anuncios"][0]
    assert a["expediente"] == "2667/2026" and a["fecha_publicacion"] == "2026-12-02"
    assert a["url"] == "https://monfortedelcid.sedelectronica.es/preview-document/8fcf79a1-c1f9-4147-98a7-4c9d14de7e20"
    assert a["categoria"] == "Ordenanzas y reglamentos"


def test_sede_acceder(run_cli):
    code, out, _ = run_cli("sede", "acceder", "empadronamiento")
    assert out["seccion"] == "padron"
    assert out["autenticacion"]["url"] == "https://monfortedelcid.sedelectronica.es/census"
    code, out, _ = run_cli("sede", "acceder", "tablon")
    assert out["autenticacion"] is None and out["url"].endswith("/board")
    code, _, err = run_cli("sede", "acceder", "nada")
    assert code == 2 and "privadas" in err["error"]


def test_estado_clave(run_cli, server):
    code, out, _ = run_cli("sede", "estado-clave")
    assert code == 0 and out["funciona"] is True
    post = server.calls[-1]
    assert post[0] == "POST" and post[2] == {"SAMLRequest": "UEVQRQ==", "RelayState": "_Sgt-HKr"}
    # sin Origin/Referer de la sede la pasarela real responde 500 invalid.sp.domain
    assert server.headers[-1]["Origin"] == "https://monfortedelcid.sedelectronica.es"
    assert server.headers[-1]["Referer"] == "https://monfortedelcid.sedelectronica.es/census"
    server.clave_body = "<html>Se ha producido un error 202002 - invalid.connector.samlrequest - Error</html>"
    code, out, _ = run_cli("sede", "estado-clave")
    assert out["funciona"] is False and out["codigo_error"] == "202002"


def test_noticias_y_agenda(run_cli):
    code, out, _ = run_cli("noticias", "-n", "1")
    assert code == 0 and out["noticias"][0]["id"] == 43844
    code, out, _ = run_cli("agenda")
    assert code == 0 and out["eventos"] == []


def test_parse_radios_sin_uuid_no_rompe():
    html = ('<input name="appointmentAttention" id="id1" type="radio" class="c-radio__input" value="radio1"> '
            '<label for="id1" class="c-radio__label">Algo</label>')
    assert gestiona.parse_radios(html, "appointmentAttention") == [{"radio": "radio1", "id": None, "nombre": "Algo"}]


@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("ALC_LIVE"), reason="solo con ALC_LIVE=1 (llama a la sede real)")
def test_live_catalogo_y_citas(tmp_path, monkeypatch):
    monkeypatch.setenv("ALC_CACHE_DIR", str(tmp_path))
    g = gestiona.Gestiona(HttpClient(cookies=True), "https://monfortedelcid.sedelectronica.es", "monforte-live")
    assert g.tramites()["total"] > 50
    ficha = g.tramite("Instancia General")
    assert ficha["codigo_sia"] and ficha["autenticacion"]["url"].startswith("https://monfortedelcid.sedelectronica.es/catalog/tw/")
    servicios = g.servicios()["servicios"]
    assert servicios and all(s["agendas"] for s in servicios)
    agenda = servicios[0]["agendas"][0]
    g.dias(agenda["id"])
    assert g.tablon()["anuncios"]
    assert g.estado_clave()["funciona"] is True
