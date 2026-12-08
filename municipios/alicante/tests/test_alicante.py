import json
import os

import pytest

from alc_alicante import citas


# --------------------------------------------------------------------------- citas

def test_servicios_compacto_y_cacheado(run_cli, server):
    code, out, _ = run_cli("citas", "servicios")
    assert code == 0 and out["desde_cache"] is False
    s = {x["id"]: x for x in out["servicios"]}
    assert s["S"]["direccion"] is None and s["S"]["codigo_postal"] is None  # "." de la API -> null
    g = {x["codigo"]: x for x in s["S"]["gestiones"]}
    assert g["S-A"]["solo_telefono"] is True and g["S-H"]["dias_vista"] == 15
    assert "descripcion" not in g["S-H"] and out["count"] == 3 and out["gestiones"] == 5
    n = len(server.calls)
    code, out, _ = run_cli("citas", "servicios", "--area", "tesoreria")
    assert out["desde_cache"] is True and len(server.calls) == n
    assert [x["id"] for x in out["servicios"]] == ["T"]


@pytest.mark.parametrize("q,codigo", [("T-D", "T-D"), ("t/d", "T-D"), ("td", "T-D"), ("tesoreria no debitos", "T-D"),
                                      ("portugal mañana", "S-H"), ("alta de terceros", "T-B")])
def test_resolver_gestion(run_cli, q, codigo):
    code, out, _ = run_cli("citas", "gestion", *q.split())
    assert code == 0 and out["gestion"]["codigo"] == codigo


def test_gestion_ambigua_lista_opciones(run_cli):
    code, _, err = run_cli("citas", "dias", "portugal")
    assert code == 2 and {g["codigo"] for g in err["error"]["gestiones"]} == {"S-H", "S-J"}


def test_ficha_gestion_con_texto_y_enlaces(run_cli):
    code, out, _ = run_cli("citas", "gestion", "S-H")
    assert "Registro de documentos" in out["gestion"]["descripcion"]
    assert out["gestion"]["enlaces"][0]["href"].startswith("https://www.alicante.es/")


def test_dias_pregunta_solo_laborables_en_la_ventana(run_cli, server):
    code, out, _ = run_cli("citas", "dias", "T-D")
    assert code == 0 and out["dias_libres"] == ["2026-12-10", "2026-12-11"]
    asked = [c[1] for c in server.calls if "citas-disponibles" in c[1]]
    assert "fecha=2026-12-09" in asked[0] and "fecha=2026-12-23" in asked[-1]
    assert not any("fecha=2026-12-12" in u or "fecha=2026-12-13" in u for u in asked)  # sábado y domingo
    assert out["detalle"][0] == {"fecha": "2026-12-10", "horas": 3, "primera": "09:00", "ultima": "10:00"}


def test_solo_telefono_no_consulta(run_cli, server):
    code, out, _ = run_cli("citas", "dias", "S-A")
    assert code == 0 and out["solo_telefono"] is True and "010" in out["notice"]
    assert not any("citas-disponibles" in c[1] for c in server.calls)


def test_horas_y_proxima(run_cli, server):
    code, out, _ = run_cli("citas", "horas", "T-D", "-f", "2026-12-10")
    assert out["horas"] == ["09:00", "09:30", "10:00"]
    code, out, _ = run_cli("citas", "proxima", "T-D")
    assert out["fecha"] == "2026-12-10" and out["count"] == 3


PERSONA = ["--documento", "00000000T", "--nombre", "Prueba", "--apellido1", "Ficticia", "--telefono", "600000000",
           "--email", "prueba@example.com"]


def test_reservar_simula_sin_confirmar(run_cli, server):
    code, out, _ = run_cli("citas", "reservar", "T-D", "-f", "2026-12-10", "--hora", "09:30", *PERSONA)
    assert code == 0 and out["enviado"] is False and out["cita"]["a_nombre_de"] == "PRUEBA FICTICIA"
    assert not any("crear-cita-previa" in c[1] for c in server.calls)


def test_reservar_confirmado_envia_cuerpo_de_la_web(run_cli, server):
    code, out, _ = run_cli("citas", "reservar", "T-D", "-f", "2026-12-10", "--hora", "09:30", *PERSONA, "--confirmar")
    assert code == 0 and out["enviado"] is True and out["codigo_cita"] == "NEW999"
    method, url, data = server.calls[-1]
    body = json.loads(data)
    assert method == "POST" and url.endswith("/api/crear-cita-previa")
    assert body == {"idServicio": "T", "idCola": "D", "fecha": "2026-12-10", "hora": "09:30:00", "documento": "00000000T",
                    "tipoDocu": "1", "nombre": "PRUEBA", "apellido1": "FICTICIA", "apellido2": "",
                    "telefono": "600000000", "correo": "prueba@example.com", "motivo": "", "impuestos": False}


@pytest.mark.parametrize("extra,msg", [
    (["--hora", "13:00"], "no está libre"),
    (["--hora", "09:30", "--documento", "00000000A"], "letra de control"),
    (["--hora", "09:30", "--telefono", "12345"], "teléfono"),
])
def test_reservar_valida(run_cli, server, extra, msg):
    args = ["citas", "reservar", "T-D", "-f", "2026-12-10", *PERSONA, *extra]
    code, _, err = run_cli(*args)
    assert code == 2 and msg in err["error"]["mensaje"]


def test_reservar_exige_motivo_y_rechaza_solo_telefono(run_cli):
    code, _, err = run_cli("citas", "reservar", "T-B", "-f", "2026-12-10", "--hora", "09:00", *PERSONA)
    assert code == 2 and "motivo" in err["error"]["mensaje"]
    code, _, err = run_cli("citas", "reservar", "S-A", "-f", "2026-12-10", "--hora", "09:00", *PERSONA, "--motivo", "x")
    assert code == 2 and "010" in err["error"]["mensaje"]


def test_consultar_y_anular(run_cli, server):
    code, out, _ = run_cli("citas", "consultar", "--codigo", "ABC123", "--documento", "00000000t")
    assert code == 0 and out["cita"] == {"codigo_cita": "ABC123", "fecha": "2026-12-10", "hora": "09:30",
                                         "area": "Tesorería", "gestion": "CERTIFICADOS DE NO DÉBITOS", "codigo": "T-D",
                                         "oficina": "Calle Jorge Juan 5 2ª", "a_nombre_de": "PRUEBA FICTICIA"}
    assert "tipoDocumento=1" in server.calls[-1][1]
    code, out, _ = run_cli("citas", "anular", "--codigo", "ABC123", "--documento", "00000000T")
    assert out["enviado"] is False and "ABC123" in server.citas
    code, out, _ = run_cli("citas", "anular", "--codigo", "ABC123", "--documento", "00000000T", "--confirmar")
    assert out["enviado"] is True and out["anulada"] is True
    code, _, err = run_cli("citas", "consultar", "--codigo", "ABC123", "--documento", "00000000T")
    assert code == 2 and err["error"]["http_status"] == 404


@pytest.mark.parametrize("doc,tipo,ok", [("00000000T", "1", True), ("X1234567L", "2", True), ("X1234567A", "2", False),
                                         ("B12345678", "4", True), ("PAB123456", "3", True)])
def test_documentos(doc, tipo, ok):
    assert citas.valid_doc(doc, tipo) is ok


# --------------------------------------------------------------------------- sede

def test_tramites_y_areas(run_cli):
    code, out, _ = run_cli("tramites", "empadronamiento")
    assert code == 0 and out["total"] == 1
    assert out["tramites"][0] == {"id": "1747", "nombre": "Certificado de empadronamiento",
                                  "url": "https://www.alicante.es/es/node/1747", "area": "Padrón Municipal de Habitantes"}
    code, out, _ = run_cli("tramites", "--area", "padron")
    assert out["total"] == 2
    code, out, _ = run_cli("areas")
    assert out["count"] == 4 and out["areas"][0] == {"id": "alcaldia", "nombre": "Alcaldía", "tramites": 1}


def test_ficha_tramite_con_handoff(run_cli):
    code, out, _ = run_cli("tramite", "1747")
    t = out["tramite"]
    assert code == 0 and t["id"] == "1747" and t["nombre"] == "Certificado de empadronamiento"
    assert t["requiere_certificado_o_clave"] is True
    assert t["online"] == "https://bpm.alicante.es/OAC/TramitadorExt.jsp?idioma=es&texpcod=ES02&useClave=true"
    assert t["autenticacion"]["url"] == t["online"] and t["autenticacion"]["metodos"] == ["clave", "certificado"]
    assert t["lugares_presentacion"][:2] == ["Oficina de Atención Ciudadana (OAC) 'Gastón Castelló'",
                                             "Oficina de Atención Ciudadana (OAC) 'Séneca'"]
    assert t["documentos"][0]["href"].endswith(".pdf")
    assert "Documento de identificación" in t["documentacion"]
    code, out, _ = run_cli("tramite", "certificado-empadronamiento")
    assert out["tramite"]["id"] == "1747"


def test_tramite_inexistente_y_url_ajena(run_cli):
    code, _, err = run_cli("tramite", "999999")
    assert code == 2 and err["error"]["http_status"] == 404
    code, _, err = run_cli("tramite", "https://example.com/x")
    assert code == 2


def test_edictos_rss_latin1(run_cli):
    code, out, _ = run_cli("edictos")
    assert code == 0 and out["total"] == 3
    e = out["edictos"][0]
    assert e["organismo"] == "NOTARIA DÑA. MARIA CRISTINA CLEMENTE BUENDIA" and e["municipal"] is False
    assert e["exposicion_desde"] == "2026-12-07" and e["exposicion_hasta"] == "2027-03-05"
    code, out, _ = run_cli("edictos", "--municipales", "--buscar", "nacimiento")
    assert out["total"] == 1 and out["edictos"][0]["organismo"] == "Ayuntamiento de Alicante"


def test_inhabiles(run_cli):
    code, out, _ = run_cli("inhabiles")
    days = out["anios"][0]["dias"]
    assert out["anios"][0]["anio"] == 2026 and {"fecha": "2026-12-08", "motivo": "INMACULADA CONCEPCIÓN"} in days
    code, out, _ = run_cli("inhabiles", "-f", "2026-12-08")
    assert out["habil"] is False and out["siguiente_habil"] == "2026-12-09"
    code, out, _ = run_cli("inhabiles", "-f", "2026-12-26")  # sábado
    assert out["habil"] is False and out["motivo"] == "fin de semana" and out["siguiente_habil"] == "2026-12-28"
    code, out, _ = run_cli("inhabiles", "-f", "2027-01-04")
    assert out["habil"] is None and "2027" in out["notice"]


def test_sede_acceder_y_secciones(run_cli):
    code, out, _ = run_cli("sede", "acceder", "padron")
    assert code == 0 and out["autenticacion"]["url"].endswith("/carpeta-ciudadana/identifica-clave.php")
    code, out, _ = run_cli("sede", "acceder", "edictos")
    assert "autenticacion" not in out
    code, out, _ = run_cli("sede", "secciones")
    assert any(s["id"] == "carpeta" and s["privada"] for s in out["secciones"])


def test_estado_clave_ok_y_error(run_cli, server):
    code, out, _ = run_cli("sede", "estado-clave")
    assert code == 0 and out["funciona"] is True and out["pantalla_metodos"] is True
    method, url, data = server.calls[-1]
    assert method == "POST" and b"SAMLRequest=UEVQRQ%3D%3D" in data
    assert server.headers[-1]["Referer"] == "https://sedeelectronica.alicante.es/carpeta-ciudadana/identifica-clave.php"
    server.clave_body = ("<html>Se ha producido un error... 202002 - invalid.connector.samlrequest - Error</html>", 500)
    code, out, _ = run_cli("sede", "estado-clave")
    assert out["funciona"] is False and out["codigo_error"] == "202002"


# --------------------------------------------------------------------------- web

def test_noticias(run_cli):
    code, out, _ = run_cli("noticias", "-n", "2")
    assert code == 0 and out["total"] == 3 and out["count"] == 2
    n = out["noticias"][1]
    assert n["titulo"].startswith("'Cigarreras.Grandes Exposiciones’") and n["fecha"] == "2026-12-03"
    assert n["url"] == "https://www.alicante.es/es/noticias/cigarrerasgrandes-exposiciones-abre-sus-puertas-mano-coleccion-casa-alba"
    code, out, _ = run_cli("noticias", "--buscar", "ibi")
    assert out["total"] == 1 and out["noticias"][0]["fecha"] == "2026-11-26"


def test_agenda_sin_duplicados_y_filtros(run_cli):
    code, out, _ = run_cli("agenda", "--desde", "2026-12-08")
    assert code == 0 and out["total"] == 3
    by = {e["titulo"]: e for e in out["eventos"]}
    assert by["Sempere y la Alhambra"]["fin"] == "2027-12-31"
    assert by["¿Hablamos de arte?"] == {"titulo": "¿Hablamos de arte?", "inicio": "2026-12-10", "fin": "2026-12-10",
                                        "hora_inicio": "18:00", "hora_fin": None,
                                        "descripcion": by["¿Hablamos de arte?"]["descripcion"],
                                        "url": "https://www.alicante.es/es/agenda/hablamos-arte-14"}
    assert by["Concierto de Navidad"]["hora_fin"] == "21:00"
    code, out, _ = run_cli("agenda", "--desde", "2026-12-15", "--hasta", "2026-12-31")
    assert {e["titulo"] for e in out["eventos"]} == {"Sempere y la Alhambra", "Concierto de Navidad"}


def test_info_y_uso(run_cli):
    code, out, _ = run_cli("info")
    assert code == 0 and out["municipio"]["id"] == "alicante"
    code, _, err = run_cli("citas", "horas", "T-D")
    assert code == 2 and err["error"]["tipo"] == "uso"


# --------------------------------------------------------------------------- en vivo (ALC_LIVE=1)

live = pytest.mark.skipif(not os.environ.get("ALC_LIVE"), reason="solo con ALC_LIVE=1")


@pytest.mark.live
@live
def test_live_lectura(monkeypatch, tmp_path):
    from alc_connect.core.http import HttpClient
    from alc_alicante import sede, web
    monkeypatch.setenv("ALC_CACHE_DIR", str(tmp_path))
    cl = HttpClient()
    svc = citas.listado(cl)
    assert any(g["codigo"] == "T-D" for s in svc["servicios"] for g in s["gestiones"])
    assert citas.dias(cl, "T-D")["gestion"]["codigo"] == "T-D"
    assert sede.tramites(cl, "empadronamiento")["total"] >= 1
    assert sede.tramite(cl, "1747")["tramite"]["online"]
    assert sede.edictos(cl)["total"] > 0
    assert sede.inhabiles(cl)["anios"]
    assert web.noticias(cl)["total"] > 0
    assert web.agenda(cl)["total"] >= 0
    assert sede.estado_clave(cl)["pasarela"].startswith("https://pasarela.clave.gob.es")


# --------------------------------------------------------------------------- tramitar (modo navegador)

def test_tramitar_plan_sin_navegador_da_enlace(run_cli, monkeypatch):
    monkeypatch.delenv("ALC_NAVEGADOR", raising=False)
    code, out, _ = run_cli("tramitar", "plan", "empadronamiento", "--navegador", "ninguno")
    assert code == 0 and out["modo"] == "handoff"
    assert "texpcod=ES02" in out["autenticacion"]["url"] and out["tramite"]["firma"] is True


def test_tramitar_plan_agente(run_cli):
    code, out, _ = run_cli("tramitar", "plan", "padron", "--navegador", "agente")
    assert code == 0 and out["tramite"]["id"] == "empadronamiento"
    assert "bpm.alicante.es" in out["hosts_sede"] and {d["id"] for d in out["datos"]} >= {"tipo", "finalidad"}
