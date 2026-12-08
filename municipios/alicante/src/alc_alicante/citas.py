"""Cita previa del Ayuntamiento de Alicante (https://citaprevia.alicante.es/citaprevia/).

La web es una app Angular que llama a una API JSON propia y anónima bajo /citaprevia/api (servicio de citas del
propio ayuntamiento, no QSIGE ni Gestiona). Este módulo hace esas mismas llamadas, leídas del código de la web
(chunk del CitaService) y probadas en vivo el 8 dic 2026:

    GET  /servicio                                     áreas municipales (id de una letra: S = SAIC, T = Tesorería...)
    GET  /cola?idServicio=S                            "gestiones" de un área (id de una letra) con maxCitas
                                                       (días que se pueden pedir por delante), motivo (obligatorio)
                                                       y colaRestringida (solo se pide por teléfono, 010)
    GET  /tipos-documento                              1 NIF, 2 NIE, 3 PASAPORTE, 4 CIF
    GET  /citas-disponibles?idServicio&idCola&fecha    horas libres de un día (["09:00:00", ...]); [] si no hay
    POST /crear-cita-previa                            pide la cita (devuelve codigoCita)
    GET  /consultar-cita-previa?codigoCita&tipoDocumento&documentoIdentidad   404 si no existe
    POST /cancelar-cita-previa {codigoCita, tipoDocumento, documentoIdentidad}

No hay un endpoint de "días con hueco": la web pregunta día a día al pintar el calendario, y aquí se hace lo mismo.
Una gestión se nombra con el código ÁREA-GESTIÓN (p. ej. `T-D`, Tesorería > Certificados de no débitos) o con
palabras de su nombre. `reservar` y `anular` solo simulan si no se pasa --confirmar.
"""

import re
import unicodedata
from datetime import date, timedelta

from alc_connect.core import cache
from alc_connect.core.cli_base import today
from alc_connect.core.errors import ApiShapeError, UpstreamError, UsageError
from alc_connect.core.http import HttpClient

from . import NAMESPACE
from .htmlx import links, text

API = "https://citaprevia.alicante.es/citaprevia/api"
WEB = "https://citaprevia.alicante.es/citaprevia/pedir-cita"
CONSULTA_WEB = "https://citaprevia.alicante.es/citaprevia/consultar-cita"
ANULAR_WEB = "https://citaprevia.alicante.es/citaprevia/anular-cita"
TELEFONO = "010 o 900 153 862 (lunes a jueves 9:00-17:00, viernes 9:00-16:00)"
TTL = 24 * 3600
CACHE_KEY = "citas-servicios-v1"
MAX_DIAS = 31
DOC_TYPES = {"nif": "1", "dni": "1", "nie": "2", "pasaporte": "3", "cif": "4"}
DOC_NAMES = {"1": "NIF", "2": "NIE", "3": "PASAPORTE", "4": "CIF"}
_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKET"


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def _blank(v):
    """La API rellena con "." los campos vacíos."""
    if v is None:
        return None
    v = str(v).strip()
    return None if v in ("", ".") else v


# --------------------------------------------------------------------------- catálogo de áreas y gestiones

def _gestion(svc_id: str, c: dict) -> dict:
    desc_html = c.get("descripcion") or ""
    return {
        "codigo": f"{svc_id}-{c['id']}",
        "id": c["id"],
        "nombre": " ".join(str(c.get("nombre", "")).split()),
        "dias_vista": c.get("maxCitas"),
        "motivo_obligatorio": bool(c.get("motivo")),
        "solo_telefono": bool(c.get("colaRestringida")),
        "descripcion": text(desc_html) or None,
        "enlaces": [l for l in links(desc_html) if l["href"].startswith("http")],
    }


def servicios(client: HttpClient, *, refresh: bool = False) -> dict:
    """Áreas con cita previa y sus gestiones. Un día en caché (19 peticiones la primera vez)."""
    if not refresh:
        hit = cache.load(NAMESPACE, CACHE_KEY, TTL)
        if hit is not None:
            return hit | {"desde_cache": True}
    raw = client.get_json(API + "/servicio", label="servicios")
    if not isinstance(raw, list):
        raise ApiShapeError("formato inesperado en la lista de áreas de cita previa")
    out = []
    for s in raw:
        try:
            sid = s["id"]
            colas = client.get_json(API + "/cola", params={"idServicio": sid}, label="gestiones")
            gestiones = [_gestion(sid, c) for c in colas]
        except (TypeError, KeyError) as exc:
            raise ApiShapeError("formato inesperado en las gestiones de cita previa") from exc
        out.append({"id": sid, "nombre": " ".join(str(s.get("nombre", "")).split()),
                    "direccion": _blank(s.get("direccion")), "codigo_postal": _blank(s.get("codigoPostal")),
                    "telefono": _blank(s.get("telefono")), "email": _blank(s.get("email")), "gestiones": gestiones})
    result = {"servicios": out, "web": WEB}
    cache.save(NAMESPACE, CACHE_KEY, result)
    return result | {"desde_cache": False}


def listado(client: HttpClient, *, refresh: bool = False, area: str | None = None) -> dict:
    """La lista compacta para un agente: sin descripciones largas."""
    data = servicios(client, refresh=refresh)
    svcs = data["servicios"]
    if area:
        svcs = [_resolve_area(svcs, area)]
    compact = [{k: v for k, v in s.items() if k != "gestiones"} |
               {"gestiones": [{k: g[k] for k in ("codigo", "nombre", "dias_vista", "motivo_obligatorio", "solo_telefono")}
                              for g in s["gestiones"]]} for s in svcs]
    return {"count": len(compact), "gestiones": sum(len(s["gestiones"]) for s in compact), "servicios": compact, "web": WEB,
            "desde_cache": data["desde_cache"],
            "notice": "Las gestiones con solo_telefono=true no se piden por internet: llama al " + TELEFONO + "."}


def _resolve_area(svcs: list[dict], q: str) -> dict:
    q = q.strip()
    hits = [s for s in svcs if s["id"].lower() == q.lower()]
    if not hits:
        words = _fold(q).split()
        hits = [s for s in svcs if all(w in _fold(s["nombre"]) for w in words)]
    if len(hits) == 1:
        return hits[0]
    raise UsageError(f"ningún área de cita previa coincide con {q!r}" if not hits else f"{q!r} coincide con varias áreas",
                     extra={"areas": [{"id": s["id"], "nombre": s["nombre"]} for s in (hits or svcs)]})


def resolve(client: HttpClient, query: str) -> tuple[dict, dict]:
    """(área, gestión) por código (`T-D`, `t/d`, `TD`) o por palabras del área y la gestión, sin acentos.
    Si varias casan y una lo hace con el nombre exacto, gana esa."""
    svcs = servicios(client)["servicios"]
    pairs = [(s, g) for s in svcs for g in s["gestiones"]]
    q = query.strip()
    m = re.fullmatch(r"([A-Za-z])\s*[-:/ ]?\s*([A-Za-z])", q)
    hits = []
    if m:
        hits = [p for p in pairs if p[0]["id"].upper() == m.group(1).upper() and p[1]["id"].upper() == m.group(2).upper()]
    if not hits:
        words = _fold(q).split()
        hits = [p for p in pairs if all(w in _fold(p[0]["nombre"] + " " + p[1]["nombre"]) for w in words)]
        exact = [p for p in hits if _fold(p[1]["nombre"]).split() == words]
        if len(exact) == 1:
            hits = exact
    if len(hits) == 1:
        return hits[0]
    opts = [{"codigo": g["codigo"], "area": s["nombre"], "gestion": g["nombre"], "solo_telefono": g["solo_telefono"]}
            for s, g in (hits or pairs)]
    if not hits:
        raise UsageError(f"ninguna gestión de cita previa coincide con {query!r}", extra={"gestiones": opts},
                         hint="usa el código ÁREA-GESTIÓN (p. ej. T-D) o palabras del nombre; `citas servicios` las lista")
    raise UsageError(f"{query!r} coincide con varias gestiones; elige una por código", extra={"gestiones": opts})


def _ref(s: dict, g: dict) -> dict:
    return {"codigo": g["codigo"], "area": s["nombre"], "gestion": g["nombre"], "oficina": s.get("direccion")}


def gestion(client: HttpClient, query: str) -> dict:
    s, g = resolve(client, query)
    return {"gestion": _ref(s, g) | {k: g[k] for k in ("dias_vista", "motivo_obligatorio", "solo_telefono",
                                                        "descripcion", "enlaces")},
            "area": {k: s[k] for k in ("id", "nombre", "direccion", "codigo_postal", "telefono", "email")},
            "web": WEB, "telefono": TELEFONO if g["solo_telefono"] else None}


# --------------------------------------------------------------------------- disponibilidad

def _horas_raw(client: HttpClient, s: dict, g: dict, fecha: date) -> list[str]:
    raw = client.get_json(API + "/citas-disponibles", params={"idServicio": s["id"], "idCola": g["id"],
                                                               "fecha": fecha.isoformat()}, label="horas")
    if not isinstance(raw, list):
        raise ApiShapeError("formato inesperado en las horas libres")
    return sorted({str(h)[:5] for h in raw if h})


def _window(g: dict, desde: date | None) -> list[date]:
    """Los días que la web deja elegir: desde mañana hasta hoy + maxCitas (0 = sin límite; aquí, 31)."""
    t = today()
    first = max(desde or t, t + timedelta(days=1))
    n = g.get("dias_vista") or MAX_DIAS
    last = t + timedelta(days=min(n, MAX_DIAS))
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]


def _phone_only(s: dict, g: dict) -> dict:
    return {"gestion": _ref(s, g), "solo_telefono": True, "dias_libres": [], "count": 0,
            "notice": f"Esta gestión no admite cita por internet: hay que pedirla en el {TELEFONO}.",
            "telefono": TELEFONO, "web": WEB}


def horas(client: HttpClient, query: str, fecha: date) -> dict:
    s, g = resolve(client, query)
    if g["solo_telefono"]:
        return _phone_only(s, g) | {"fecha": fecha.isoformat(), "horas": []}
    hs = _horas_raw(client, s, g, fecha)
    return {"gestion": _ref(s, g), "fecha": fecha.isoformat(), "count": len(hs), "horas": hs,
            "motivo_obligatorio": g["motivo_obligatorio"],
            "notice": None if hs else "No quedan horas libres ese día.", "web": WEB}


def dias(client: HttpClient, query: str, *, desde: date | None = None, fines_de_semana: bool = False) -> dict:
    """Días con alguna hora libre, preguntando día a día como el calendario de la web (sábados y domingos no,
    salvo --fines-de-semana: el ayuntamiento no abre)."""
    s, g = resolve(client, query)
    if g["solo_telefono"]:
        return _phone_only(s, g)
    days = [d for d in _window(g, desde) if fines_de_semana or d.weekday() < 5]
    libres = []
    for d in days:
        hs = _horas_raw(client, s, g, d)
        if hs:
            libres.append({"fecha": d.isoformat(), "horas": len(hs), "primera": hs[0], "ultima": hs[-1]})
    return {"gestion": _ref(s, g), "dias_libres": [d["fecha"] for d in libres], "detalle": libres, "count": len(libres),
            "consultados": [days[0].isoformat(), days[-1].isoformat()] if days else None,
            "notice": None if libres else "No hay citas libres en los días que se pueden pedir ahora. "
                                          "La web abre cada día huecos para el siguiente día hábil.",
            "web": WEB}


def proxima(client: HttpClient, query: str) -> dict:
    """El primer día con hueco y sus horas (para en cuanto lo encuentra)."""
    s, g = resolve(client, query)
    if g["solo_telefono"]:
        return _phone_only(s, g) | {"fecha": None, "horas": []}
    for d in _window(g, None):
        if d.weekday() >= 5:
            continue
        hs = _horas_raw(client, s, g, d)
        if hs:
            return {"gestion": _ref(s, g), "fecha": d.isoformat(), "count": len(hs), "horas": hs,
                    "motivo_obligatorio": g["motivo_obligatorio"], "web": WEB}
    return {"gestion": _ref(s, g), "fecha": None, "count": 0, "horas": [],
            "notice": "No hay citas libres en los días que se pueden pedir ahora.", "web": WEB}


# --------------------------------------------------------------------------- documento de identidad

def _clean_doc(doc: str) -> str:
    return re.sub(r"[\s.\-]", "", doc or "").upper()


def valid_doc(doc: str, tipo: str) -> bool:
    """Las mismas comprobaciones que la web (letra de control de NIF y NIE, forma del CIF)."""
    d = _clean_doc(doc)
    if tipo == "1":
        return bool(re.fullmatch(r"\d{8}[A-Z]", d)) and _LETTERS[int(d[:8]) % 23] == d[8]
    if tipo == "2":
        if not re.fullmatch(r"[XYZ]\d{7}[A-Z]", d):
            return False
        n = int(str("XYZ".index(d[0])) + d[1:8])
        return _LETTERS[n % 23] == d[8]
    if tipo == "4":
        return bool(re.fullmatch(r"[ABCDEFGHJKLMNPQRSUVW]\d{7}[0-9A-J]", d))
    return len(d) >= 5


def doc_type(doc: str, tipo: str | None) -> str:
    """El id de tipo de documento de la API (1-4) a partir de --tipo-documento o adivinado del propio documento."""
    if tipo:
        t = DOC_TYPES.get(_fold(tipo)) or (tipo if tipo in DOC_NAMES else None)
        if not t:
            raise UsageError(f"tipo de documento desconocido: {tipo!r}", hint="usa nif, nie, pasaporte o cif")
        return t
    d = _clean_doc(doc)
    if re.fullmatch(r"\d{8}[A-Z]", d):
        return "1"
    if re.fullmatch(r"[XYZ]\d{7}[A-Z]", d):
        return "2"
    if re.fullmatch(r"[ABCDEFGHJKLMNPQRSUVW]\d{7}[0-9A-J]", d):
        return "4"
    raise UsageError("no reconozco el tipo de documento", hint="indica --tipo-documento (nif, nie, pasaporte o cif)")


# --------------------------------------------------------------------------- reservar, consultar, anular

def build_booking(s: dict, g: dict, fecha: date, hora: str, persona: dict, tipo: str) -> dict:
    """El cuerpo que envía la web (CitaService.insertarCitaPrevia). Los campos de texto van en mayúsculas, como
    los escribe el formulario."""
    up = lambda v: (v or "").strip().upper()  # noqa: E731
    return {"idServicio": s["id"], "idCola": g["id"], "fecha": fecha.isoformat(), "hora": f"{hora[:5]}:00",
            "documento": _clean_doc(persona["documento"]), "tipoDocu": tipo, "nombre": up(persona["nombre"]),
            "apellido1": up(persona["apellido1"]), "apellido2": up(persona.get("apellido2")),
            "telefono": (persona.get("telefono") or "").replace(" ", ""), "correo": (persona.get("email") or "").strip(),
            "motivo": persona.get("motivo") or "", "impuestos": bool(persona.get("impuestos"))}


def _check_person(persona: dict, tipo: str, g: dict) -> None:
    if not valid_doc(persona["documento"], tipo):
        raise UsageError(f"el documento no es un {DOC_NAMES[tipo]} válido (la letra de control no cuadra)")
    tel = (persona.get("telefono") or "").replace(" ", "")
    if not re.fullmatch(r"[6789]\d{8}", tel):
        raise UsageError("la web exige un teléfono español de 9 cifras (empieza por 6, 7, 8 o 9)")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", (persona.get("email") or "").strip()):
        raise UsageError("la web exige un correo electrónico válido")
    motivo = persona.get("motivo") or ""
    if g["motivo_obligatorio"] and not motivo.strip():
        raise UsageError("esta gestión exige --motivo (máximo 110 caracteres)")
    if len(motivo) > 110:
        raise UsageError("el motivo no puede pasar de 110 caracteres")


def reservar(client: HttpClient, query: str, fecha: date, hora: str, persona: dict, *, tipo_documento: str | None,
             confirmar: bool) -> dict:
    s, g = resolve(client, query)
    if g["solo_telefono"]:
        raise UsageError(f"esta gestión no admite cita por internet; pídela en el {TELEFONO}",
                         extra={"gestion": _ref(s, g)})
    tipo = doc_type(persona["documento"], tipo_documento)
    _check_person(persona, tipo, g)
    libres = _horas_raw(client, s, g, fecha)
    if hora[:5] not in libres:
        raise UsageError(f"la hora {hora} no está libre ese día", extra={"horas_libres": libres})
    body = build_booking(s, g, fecha, hora, persona, tipo)
    preview = _ref(s, g) | {"fecha": fecha.isoformat(), "hora": hora[:5],
                            "a_nombre_de": f"{body['nombre']} {body['apellido1']} {body['apellido2']}".strip(),
                            "documento": DOC_NAMES[tipo], "email": body["correo"]}
    if not confirmar:
        return {"enviado": False, "cita": preview,
                "notice": "Simulación: no se ha pedido la cita. Repite con --confirmar cuando la persona lo apruebe.",
                "web": WEB}
    # Sin reintentos: un 500 puede llegar con la cita ya creada y repetir la petición la duplicaría.
    resp = client.request("POST", API + "/crear-cita-previa", json_body=body, headers={"Accept": "application/json"},
                          label="reservar", check=False, retry=False)
    if resp.status >= 400:
        detail = None
        try:
            detail = resp.json().get("message")
        except Exception:  # noqa: BLE001
            pass
        err = UsageError if resp.status < 500 else UpstreamError
        raise err("el servidor de citas rechazó la reserva" if resp.status < 500 else "el servidor de citas falló al reservar",
                  status=resp.status, extra={"servidor": detail},
                  hint=None if resp.status < 500 else "no se reintenta para no duplicar la cita; comprueba con `citas consultar`")
    raw = resp.json()
    if not isinstance(raw, dict) or not (raw.get("id") or raw.get("codigo") or raw.get("codigoCita")):
        raise ApiShapeError("respuesta inesperada al reservar")
    codigo = raw.get("codigoCita") or raw.get("codigo")
    return {"enviado": True, "cita": preview, "codigo_cita": codigo, "id": raw.get("id"),
            "notice": "Guarda el código de cita: con él y el documento se consulta, se imprime el justificante o se "
                      "anula la cita.", "consultar": CONSULTA_WEB}


def _norm(c: dict) -> dict:
    """Como el mapeo de la propia web (fechaCita -> fecha y hora; servicio y cola anidados)."""
    svc = c.get("servicio") or {}
    cola = c.get("cola") or {}
    fc = str(c.get("fechaCita") or "")
    m = re.match(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})", fc)
    return {"codigo_cita": c.get("codigoCita"), "fecha": m.group(1) if m else fc or None, "hora": m.group(2) if m else None,
            "area": svc.get("nombre"), "gestion": cola.get("nombre"),
            "codigo": f"{svc.get('id')}-{cola.get('id')}" if svc.get("id") and cola.get("id") else None,
            "oficina": _blank(svc.get("direccion")),
            "a_nombre_de": " ".join(x for x in (c.get("nombre"), c.get("apellido1"), c.get("apellido2")) if x) or None}


def _consult(client: HttpClient, codigo: str, documento: str, tipo: str) -> dict | None:
    resp = client.request("GET", API + "/consultar-cita-previa", headers={"Accept": "application/json"},
                          params={"codigoCita": codigo.strip(), "tipoDocumento": tipo,
                                  "documentoIdentidad": _clean_doc(documento)}, label="consultar", check=False)
    if resp.status == 404:
        return None
    if resp.status >= 400:
        client._check(resp)  # noqa: SLF001 - mismo criterio de errores que el resto
        raise UpstreamError("error del servidor de citas al consultar", status=resp.status)
    raw = resp.json()
    if not isinstance(raw, dict):
        raise ApiShapeError("respuesta inesperada al consultar la cita")
    return raw


def consultar(client: HttpClient, codigo: str, documento: str, *, tipo_documento: str | None = None,
              raw: bool = False) -> dict:
    tipo = doc_type(documento, tipo_documento)
    c = _consult(client, codigo, documento, tipo)
    if c is None:
        raise UsageError("no se ha encontrado ninguna cita con ese código y documento", status=404)
    out = {"cita": _norm(c), "web": CONSULTA_WEB}
    if raw:
        out["respuesta"] = c
    return out


def anular(client: HttpClient, codigo: str, documento: str, *, tipo_documento: str | None = None,
           confirmar: bool) -> dict:
    """Como la web: primero consulta la cita (si no existe, 404) y luego POST cancelar-cita-previa."""
    tipo = doc_type(documento, tipo_documento)
    c = _consult(client, codigo, documento, tipo)
    if c is None:
        raise UsageError("no se ha encontrado ninguna cita con ese código y documento", status=404)
    cita = _norm(c)
    if not confirmar:
        return {"enviado": False, "cita": cita,
                "notice": "Simulación: no se ha anulado. Repite con --confirmar cuando la persona lo apruebe.",
                "web": ANULAR_WEB}
    body = {"codigoCita": c.get("codigoCita") or codigo.strip(), "tipoDocumento": tipo,
            "documentoIdentidad": _clean_doc(documento)}
    resp = client.request("POST", API + "/cancelar-cita-previa", json_body=body, headers={"Accept": "application/json"},
                          label="anular", check=False, retry=False)
    if resp.status >= 400:
        raise (UsageError if resp.status < 500 else UpstreamError)("el servidor de citas no pudo anular la cita",
                                                                  status=resp.status)
    after = _consult(client, codigo, documento, tipo)
    return {"enviado": True, "cita": cita, "anulada": after is None,
            "notice": None if after is None else "El servidor aceptó la anulación pero la cita sigue apareciendo al "
                                                 "consultarla; compruébalo en la web."}
