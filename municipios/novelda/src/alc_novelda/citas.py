"""Cita previa de la OMAC de Novelda (plataforma QSIGE). La web pública https://citaprevia.novelda.es/citaprevia/
es una app AngularJS que llama a una API JSON anónima bajo /qsige.localizador/. Este módulo hace esas mismas
llamadas y nada más.

Lectura (probado en vivo, dic 2026): centros, servicios, días con hueco y horas libres.
Escritura (EXPERIMENTAL, no probado en vivo): reservar, consultar y anular. Reproduce lo que envía la web; por
defecto `reservar` y `anular` solo muestran lo que se enviaría y hace falta --confirmar para enviarlo.
"""

import unicodedata
from datetime import date, datetime

from alc_connect.core import cache
from alc_connect.core.errors import ApiShapeError, UsageError
from alc_connect.core.http import HttpClient

from . import NAMESPACE

BASE = "https://citaprevia.novelda.es/qsige.localizador/"
WEB = "https://citaprevia.novelda.es/citaprevia/index.html#!/es/newAppointment"
CONSULTA_WEB = "https://citaprevia.novelda.es/citaprevia/index.html#!/es/home"
DAY_STATES = {0: "libre", 1: "completo", 2: "festivo"}
SERVICES_TTL = 24 * 3600


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def _clean_service_name(name: str) -> str:
    n = " ".join(name.split())
    return n[:-5].rstrip() if n.endswith(" - CP") else n


def centros(client: HttpClient) -> list[dict]:
    data = client.get_json(BASE + "citaPrevia/centrosNoProvincia", label="centros")
    try:
        items = [c for group in data for c in group["centros"]]
    except (TypeError, KeyError) as exc:
        raise ApiShapeError("formato inesperado en la lista de centros") from exc
    return [{"id": c["id_centro"], "nombre": c.get("nombre"), "direccion": c.get("direccion")} for c in items]


def servicios(client: HttpClient, *, refresh: bool = False) -> dict:
    """Centros y sus servicios. Se guarda un día en caché (cambia muy poco)."""
    if not refresh:
        hit = cache.load(NAMESPACE, "citas-servicios", SERVICES_TTL)
        if hit is not None:
            return hit | {"desde_cache": True}
    out = []
    for c in centros(client):
        raw = client.get_json(BASE + f"citaPrevia/servicios/centro/{c['id']}", label="servicios")
        if not isinstance(raw, list):
            raise ApiShapeError("formato inesperado en la lista de servicios")
        c["servicios"] = [{"id": s["id_servicio"], "nombre": _clean_service_name(s["nombre"]), "nombre_original": s["nombre"]}
                          for s in raw]
        out.append(c)
    result = {"centros": out, "web": WEB}
    cache.save(NAMESPACE, "citas-servicios", result)
    return result | {"desde_cache": False}


def resolve_service(client: HttpClient, query: str, centro: int | None = None) -> tuple[dict, dict]:
    """(centro, servicio) por id o por nombre (sin acentos; todas las palabras deben aparecer; un nombre exacto gana)."""
    data = servicios(client)
    pairs = [(c, s) for c in data["centros"] if centro is None or c["id"] == centro for s in c["servicios"]]
    q = query.strip()
    if q.isdigit():
        hits = [p for p in pairs if p[1]["id"] == int(q)]
    else:
        words = _fold(q).split()
        hits = [p for p in pairs if all(w in _fold(p[1]["nombre"]) for w in words)]
        # Un nombre exacto gana a las coincidencias parciales ("registro" frente a "registro con pago de tasa").
        exact = [p for p in hits if _fold(p[1]["nombre"]).split() == words]
        if len(exact) == 1:
            hits = exact
    if len(hits) == 1:
        return hits[0]
    names = [{"id": s["id"], "nombre": s["nombre"]} for _, s in (hits or pairs)]
    if not hits:
        raise UsageError(f"ningún servicio de cita previa coincide con {query!r}", extra={"servicios": names},
                         hint="usa el id o parte del nombre; `alc-novelda citas servicios` los lista")
    raise UsageError(f"{query!r} coincide con varios servicios; elige uno por id", extra={"servicios": names})


def dias(client: HttpClient, servicio: str, *, centro: int | None = None, todos: bool = False) -> dict:
    c, s = resolve_service(client, servicio, centro)
    raw = client.get_json(BASE + f"citaPrevia/disponible/centro/{c['id']}/servicio/{s['id']}/calendario/tipoDia",
                          label="calendario")
    try:
        cal = raw["dias_calendario"]
    except (TypeError, KeyError) as exc:
        raise ApiShapeError("formato inesperado en el calendario") from exc
    days = [{"fecha": d["dia"], "estado": DAY_STATES.get(d.get("estado"), f"desconocido_{d.get('estado')}")} for d in cal]
    libres = [d["fecha"] for d in days if d["estado"] == "libre"]
    return {
        "centro": {"id": c["id"], "nombre": c["nombre"]},
        "servicio": {"id": s["id"], "nombre": s["nombre"]},
        "dias_libres": libres,
        "count": len(libres),
        "calendario": days if todos else None,
        "notice": None if libres else "No hay días con cita libre ahora mismo para este servicio.",
        "web": WEB,
    }


def horas(client: HttpClient, servicio: str, fecha: date, *, centro: int | None = None) -> dict:
    c, s = resolve_service(client, servicio, centro)
    raw = client.get_json(BASE + f"citaPrevia/disponible/horas/centro/{c['id']}/servicio/{s['id']}/fecha/"
                          f"{fecha:%m%d%Y}", label="horas")
    if isinstance(raw, dict) and "error" in raw:
        raise UsageError("el servidor de citas no acepta esa fecha", hint="consulta antes `citas dias`")
    if not isinstance(raw, list):
        raise ApiShapeError("formato inesperado en las horas libres")
    seen, slots = set(), []
    for h in raw:
        hora = str(h.get("hora_cita", ""))[:5]
        if not hora or hora in seen:
            continue
        seen.add(hora)
        slots.append({"hora": hora, "id_periodo": h.get("idperiodo"), "terminal": h.get("terminal"),
                      "fecha_servidor": h.get("fecha_ddmmaaaa")})
    return {
        "centro": {"id": c["id"], "nombre": c["nombre"]},
        "servicio": {"id": s["id"], "nombre": s["nombre"]},
        "fecha": fecha.isoformat(),
        "count": len(slots),
        "horas": slots,
        "notice": None if slots else "No quedan horas libres ese día.",
        "web": WEB,
    }


def proxima(client: HttpClient, servicio: str, *, centro: int | None = None) -> dict:
    """El primer día con hueco y sus horas: la pregunta más habitual de un agente, en 2 peticiones."""
    d = dias(client, servicio, centro=centro)
    if not d["dias_libres"]:
        return d | {"fecha": None, "horas": []}
    first = date.fromisoformat(d["dias_libres"][0])
    h = horas(client, str(d["servicio"]["id"]), first, centro=d["centro"]["id"])
    return h | {"otros_dias_libres": d["dias_libres"][1:6]}


def build_booking(slot: dict, centro: dict, servicio: dict, fecha: date, persona: dict) -> dict:
    """El cuerpo que envía la web al pedir una cita (AppointmentService.addAppointment)."""
    fecha_srv = slot.get("fecha_servidor") or fecha.strftime("%d/%m/%y")
    hora = slot["hora"] + ":00"
    return {
        "apellido1": persona["apellidos"], "apellido2": "", "apellidos": persona["apellidos"],
        "nombre_servicio": servicio["nombre"], "consulta": persona.get("observaciones") or "",
        "email": persona.get("email") or "", "enviado_gestor": 0, "enviado_sms": 0, "enviar_sms": 0,
        "fecha": fecha_srv, "fecha_ddmmaaaa": fecha_srv, "fecha_peticion": datetime.now().strftime("%d%m%Y"),
        "hora_cita": hora, "hora_fin": "", "hora_inicio": hora,
        "id_centro": centro["id"], "id_periodo": slot.get("id_periodo"), "id_puesto": 1, "id_servicio": servicio["id"],
        "ip": "", "localizador": "", "nif": persona["nif"].upper(), "nombre": persona["nombre"], "ocupado": 0,
        "telefono": "", "telefono_movil": persona.get("telefono") or "", "terminal": slot.get("terminal"),
        "ticket": "", "txt_web": "", "idtipodocumento": 1, "id_idioma": 1, "recaptcha": None,
    }


def reservar(client: HttpClient, servicio: str, fecha: date, hora: str, persona: dict, *, confirmar: bool,
             centro: int | None = None) -> dict:
    h = horas(client, servicio, fecha, centro=centro)
    slot = next((x for x in h["horas"] if x["hora"] == hora[:5]), None)
    if slot is None:
        raise UsageError(f"la hora {hora} no está libre ese día", extra={"horas_libres": [x["hora"] for x in h["horas"]]})
    body = build_booking(slot, h["centro"], h["servicio"], fecha, persona)
    preview = {"servicio": h["servicio"], "centro": h["centro"], "fecha": h["fecha"], "hora": slot["hora"],
               "a_nombre_de": f"{persona['nombre']} {persona['apellidos']}"}
    if not confirmar:
        return {"enviado": False, "experimental": True, "cita": preview,
                "notice": "Simulación: no se ha pedido la cita. Repite con --confirmar cuando la persona lo apruebe.",
                "web": WEB}
    raw = client.post_json(BASE + "alta/citaPrevia", body, label="reservar")
    if isinstance(raw, dict) and "error" in raw:
        raise UsageError("el servidor de citas rechazó la reserva", extra={"servidor": raw["error"].get("literal_error")})
    return {"enviado": True, "experimental": True, "cita": preview, "respuesta": raw,
            "notice": "Guarda el PIN o el localizador que recibas por correo: hace falta para consultar o anular."}


def consultar(client: HttpClient, nif: str, pin: str) -> dict:
    raw = client.post_json(BASE + "citaPrevia/usuario", {"nif": nif.upper(), "pin": pin, "recaptcha": ""}, label="consultar")
    if isinstance(raw, dict) and "error" in raw:
        raise UsageError("no se encontraron citas con ese NIF y PIN")
    return {"experimental": True, "citas": raw, "web": CONSULTA_WEB}
