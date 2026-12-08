"""Cita previa de la OMAC de Novelda (plataforma QSIGE). La web pública https://citaprevia.novelda.es/citaprevia/
es una app AngularJS que llama a una API JSON anónima bajo /qsige.localizador/. Este módulo hace esas mismas
llamadas y nada más.

Lectura (probado en vivo, dic 2026): centros, servicios, días con hueco y horas libres.
Escritura: reservar, consultar y anular. Reproduce lo que envía la web; por
defecto `reservar` y `anular` solo muestran lo que se enviaría y hace falta --confirmar para enviarlo.
"""

import unicodedata
from datetime import date, datetime

from alc_connect.core import cache
from alc_connect.core.errors import ApiShapeError, UpstreamError, UsageError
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
    return [{"id": c["id_centro"], "nombre": c.get("nombre"), "direccion": c.get("direccion"),
             "provincia": c.get("provincia")} for c in items]


def servicios(client: HttpClient, *, refresh: bool = False) -> dict:
    """Centros y sus servicios. Se guarda un día en caché (cambia muy poco)."""
    if not refresh:
        hit = cache.load(NAMESPACE, "citas-servicios-v2", SERVICES_TTL)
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
    cache.save(NAMESPACE, "citas-servicios-v2", result)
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


CONFIRM_URL = "https://citaprevia.novelda.es/cpqr/#"  # <urlConfirmacionCita> de config.xml
NOTA = ("La cita ha de confirmarse cuando acuda a la Oficina en el día solicitado, en la pantalla táctil del mostrador. "
        "Así obtendrá el tique con su número de turno. Acuda unos minutos antes de la hora de la cita; pasados unos "
        "minutos sin confirmarla, el sistema la cancela automáticamente.")
# Códigos de `response` al pedir una cita (NewAppointmentFormController, RESULT).
BOOKING_RESULTS = {"00": "ok", "03": "max_citas_dni", "06": "hueco_ocupado", "07": "error_correo"}


def build_booking(slot: dict, centro: dict, servicio: dict, fecha: date, persona: dict) -> dict:
    """El cuerpo que envía la web al pedir una cita (AppointmentService.addAppointment), incluido `data_mail`, con
    el que el servidor compone el correo de confirmación."""
    fecha_srv = slot.get("fecha_servidor") or fecha.strftime("%d/%m/%y")
    hora = slot["hora"] + ":00"
    nombre_completo = f"{persona['nombre']} {persona['apellidos']}"

    def lab(label, value=""):
        return {"label": label, "text": value}

    return {
        "center": {"id_centro": centro["id"], "nombre": centro.get("nombre"), "direccion": centro.get("direccion"),
                   "provincia": centro.get("provincia")},
        "apellido1": persona["apellidos"], "apellido2": "", "apellidos": persona["apellidos"],
        "nombre_servicio": servicio.get("nombre_original", servicio["nombre"]), "consulta": persona.get("observaciones") or "",
        "email": persona.get("email") or "", "enviado_gestor": 0, "enviado_sms": 0, "enviar_sms": 0,
        "fecha": fecha_srv, "fecha_ddmmaaaa": fecha_srv, "fecha_peticion": None,  # la web manda new Date("DDMMYYYY") -> null
        "hora_cita": hora, "hora_fin": "", "hora_inicio": hora,
        "id_centro": centro["id"], "id_periodo": slot.get("id_periodo"), "id_puesto": 1, "id_servicio": servicio["id"],
        "ip": "", "localizador": "", "nif": persona["nif"].upper(), "nombre": persona["nombre"], "ocupado": 0,
        "telefono": "", "telefono_movil": persona.get("telefono") or "", "terminal": slot.get("terminal"),
        "ticket": "", "txt_web": "", "idtipodocumento": 1, "id_idioma": 1, "recaptcha": None,
        "invalid_mail_sent": False,
        "data_mail": {
            "centro": lab("Centro", centro.get("nombre")), "direccion": lab("Dirección", centro.get("direccion")),
            "diacita": lab("Día de la cita", fecha_srv), "horacita": lab("Hora de la cita", hora),
            "servicio": lab("Servicio", servicio.get("nombre_original", servicio["nombre"])),
            "departamento": {"label": "Departamento"}, "pin": {"label": "PIN"},
            "observaciones": lab("Observaciones", persona.get("observaciones") or ""),
            "documento": lab("DNI/NIE", persona["nif"].upper()), "nombre": lab("Nombre", nombre_completo),
            "telefono": lab("Teléfono", persona.get("telefono") or ""), "correo": lab("Correo", persona.get("email") or ""),
            "url": lab("", CONFIRM_URL), "notaimportante": lab("", "NOTA IMPORTANTE"), "notaimportantetexto": lab("", NOTA),
            "notas": [lab("", "NOTA IMPORTANTE"), lab("", NOTA)],
        },
    }


def reservar(client: HttpClient, servicio: str, fecha: date, hora: str, persona: dict, *, confirmar: bool,
             centro: int | None = None) -> dict:
    h = horas(client, servicio, fecha, centro=centro)
    slot = next((x for x in h["horas"] if x["hora"] == hora[:5]), None)
    if slot is None:
        raise UsageError(f"la hora {hora} no está libre ese día", extra={"horas_libres": [x["hora"] for x in h["horas"]]})
    data = servicios(client)
    full_center = next((c for c in data["centros"] if c["id"] == h["centro"]["id"]), h["centro"])
    full_service = next((s for s in full_center.get("servicios", []) if s["id"] == h["servicio"]["id"]), h["servicio"])
    body = build_booking(slot, full_center, full_service, fecha, persona)
    preview = {"servicio": h["servicio"], "centro": h["centro"], "fecha": h["fecha"], "hora": slot["hora"],
               "a_nombre_de": f"{persona['nombre']} {persona['apellidos']}", "email": persona.get("email")}
    if not confirmar:
        return {"enviado": False, "cita": preview,
                "notice": "Simulación: no se ha pedido la cita. Repite con --confirmar cuando la persona lo apruebe.",
                "web": WEB}
    # Sin reintentos: un 500 puede llegar con la cita ya creada, y repetir la petición podría duplicarla.
    resp = client.request("POST", BASE + "alta/citaPrevia", json_body=body, headers={"Accept": "application/json"},
                          label="reservar", check=False, retry=False)
    if resp.status >= 400:
        detail = None
        try:
            detail = (resp.json().get("error") or {}).get("literal_error")
        except Exception:  # noqa: BLE001
            pass
        raise UpstreamError("el servidor de citas falló al reservar", status=resp.status,
                            hint="no se reintenta para no duplicar la cita; comprueba con `citas consultar` si se creó",
                            extra={"servidor": detail})
    raw = resp.json()
    if not isinstance(raw, dict):
        raise ApiShapeError("respuesta inesperada al reservar")
    if "error" in raw:
        raise UsageError("el servidor de citas rechazó la reserva", extra={"servidor": raw["error"].get("literal_error")})
    code = str(raw.get("response", ""))
    result = BOOKING_RESULTS.get(code, f"desconocido_{code}")
    if result == "max_citas_dni":
        raise UsageError("ese DNI/NIE ya tiene una cita pendiente", hint="consúltala o anúlala con `citas consultar`/`citas anular`")
    if result == "hueco_ocupado":
        raise UsageError("esa hora se acaba de ocupar; elige otra", hint="`citas horas` de nuevo")
    if result not in ("ok", "error_correo"):
        raise ApiShapeError(f"código de respuesta desconocido al reservar: {code!r}")
    _remember(raw.get("localizador"), body, h["fecha"], slot["hora"])
    return {"enviado": True, "resultado": result, "cita": preview,
            "localizador": raw.get("localizador"), "pin": raw.get("pin"),
            "notice": ("No se pudo enviar el correo de confirmación; guarda el PIN de esta respuesta. "
                       if result == "error_correo" else "") +
                      "El PIN hace falta para consultar o anular la cita. " + NOTA}


def _norm_cita(c: dict) -> dict:
    return {
        "fecha": c.get("fecha_ddmmaaaa") or c.get("fecha"), "hora": str(c.get("hora_cita", ""))[:5] or None,
        "servicio": _clean_service_name(str(c.get("nombre_servicio") or "")) or c.get("id_servicio"),
        "centro": c.get("nombre_centro") or c.get("id_centro"), "localizador": c.get("localizador"),
    }


def _query(client: HttpClient, nif: str, pin: str) -> list[dict]:
    raw = client.post_json(BASE + "citaPrevia/usuario", {"nif": nif.upper(), "pin": pin, "recaptcha": ""}, label="consultar")
    if isinstance(raw, dict) and "error" in raw:
        raise UsageError("no se encontraron citas con ese NIF y PIN")
    if isinstance(raw, dict):
        raw = raw.get("citas") or raw.get("data") or [raw]
    if not isinstance(raw, list):
        raise ApiShapeError("respuesta inesperada al consultar citas")
    return [c for c in raw if isinstance(c, dict)]


def consultar(client: HttpClient, nif: str, pin: str, *, raw: bool = False) -> dict:
    items = _query(client, nif, pin)
    out = {"count": len(items), "citas": [_norm_cita(c) for c in items], "web": CONSULTA_WEB}
    if raw:
        out["respuesta"] = items
    return out


BOOKINGS_KEY = "citas-reservadas"
BOOKINGS_TTL = 120 * 24 * 3600


def _remember(localizador: str | None, body: dict, fecha_iso: str, hora: str) -> None:
    """Guarda en local lo necesario para anular la cita solo con su localizador (sin DNI ni PIN)."""
    if not localizador:
        return
    store = cache.load(NAMESPACE, BOOKINGS_KEY, BOOKINGS_TTL) or {}
    store[localizador] = {k: body.get(k) for k in ("id_centro", "id_servicio", "id_periodo", "fecha", "hora_cita",
                                                   "terminal", "email", "telefono_movil")} | {"fecha_iso": fecha_iso, "hora": hora}
    cache.save(NAMESPACE, BOOKINGS_KEY, store)


def _slot_free(client: HttpClient, b: dict) -> bool:
    try:
        raw = client.get_json(BASE + f"citaPrevia/disponible/horas/centro/{b['id_centro']}/servicio/{b['id_servicio']}/fecha/"
                              f"{date.fromisoformat(b['fecha_iso']):%m%d%Y}", label="comprobar")
        return any(str(h.get("hora_cita", ""))[:5] == b["hora"] for h in raw if isinstance(h, dict))
    except Exception:  # noqa: BLE001
        return False


def _cancel(client: HttpClient, body: dict) -> dict:
    raw = client.post_json(BASE + "baja/citaPrevia", body, label="anular", retry=False)
    if isinstance(raw, dict) and "error" in raw:
        raise UsageError("el servidor de citas no pudo anular la cita", extra={"servidor": raw["error"].get("literal_error")})
    code = str((raw or {}).get("respuesta", (raw or {}).get("response", ""))) if isinstance(raw, dict) else ""
    if code != "00":
        raise UsageError("el servidor de citas no confirmó la anulación", extra={"respuesta": raw})
    return raw


def anular(client: HttpClient, *, localizador: str | None = None, nif: str | None = None, pin: str | None = None,
           fecha: date | None = None, hora: str | None = None, confirmar: bool) -> dict:
    """Anula una cita como el botón de la web: POST baja/citaPrevia con los datos del hueco (centro, servicio,
    periodo, fecha, hora, terminal) y el correo. El servidor no pide DNI ni PIN para esto; el CLI los usa solo
    para encontrar esos datos (consultando la cita) cuando no tiene la reserva guardada por su localizador.
    Respuesta real (8 dic 2026): {"respuesta": "00"}."""
    if localizador:
        store = cache.load(NAMESPACE, BOOKINGS_KEY, BOOKINGS_TTL) or {}
        b = store.get(localizador)
        if b is None:
            raise UsageError("no tengo guardada ninguna reserva con ese localizador en este equipo",
                             hint="anúlala con --nif y --pin")
        body = {k: b.get(k) for k in ("id_centro", "id_servicio", "id_periodo", "fecha", "hora_cita", "terminal",
                                      "email", "telefono_movil")}
        cita = {"fecha": b["fecha_iso"], "hora": b["hora"], "servicio": b["id_servicio"], "centro": b["id_centro"],
                "localizador": localizador}
        if not confirmar:
            return {"enviado": False, "cita": cita,
                    "notice": "Simulación: no se ha anulado. Repite con --confirmar cuando la persona lo apruebe."}
        raw = _cancel(client, body)
        store.pop(localizador, None)
        cache.save(NAMESPACE, BOOKINGS_KEY, store)
        return {"enviado": True, "cita": cita, "anulada": _slot_free(client, b), "respuesta": raw}
    if not (nif and pin):
        raise UsageError("indica --localizador, o --nif y --pin")
    items = _query(client, nif, pin)
    if fecha:
        items = [c for c in items if (c.get("fecha_ddmmaaaa") or "") in (fecha.strftime("%d/%m/%y"), fecha.strftime("%d/%m/%Y"))
                 or str(c.get("fecha", "")).startswith(fecha.isoformat())]
    if hora:
        items = [c for c in items if str(c.get("hora_cita", ""))[:5] == hora[:5]]
    if not items:
        raise UsageError("no hay ninguna cita que coincida", hint="mira `citas consultar`")
    if len(items) > 1:
        raise UsageError("hay varias citas; indica --fecha y --hora", extra={"citas": [_norm_cita(c) for c in items]})
    c = items[0]
    body = {"id_centro": c.get("id_centro"), "id_servicio": c.get("id_servicio"),
            "id_periodo": c.get("idperiodo", c.get("id_periodo")), "fecha": c.get("fecha"), "hora_cita": c.get("hora_cita"),
            "terminal": c.get("terminal"), "email": c.get("email"), "telefono_movil": c.get("telefono_movil")}
    if not confirmar:
        return {"enviado": False, "cita": _norm_cita(c),
                "notice": "Simulación: no se ha anulado. Repite con --confirmar cuando la persona lo apruebe."}
    raw = _cancel(client, body)
    still = [x for x in _query_or_empty(client, nif, pin)
             if x.get("fecha") == c.get("fecha") and x.get("hora_cita") == c.get("hora_cita")]
    return {"enviado": True, "cita": _norm_cita(c), "anulada": not still, "respuesta": raw}


def _query_or_empty(client: HttpClient, nif: str, pin: str) -> list[dict]:
    try:
        return _query(client, nif, pin)
    except UsageError:
        return []
