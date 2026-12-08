"""Atención presencial y cita previa en Aspe. El ayuntamiento no tiene cita previa por internet (dic 2026): la
web y la sede no enlazan ningún sistema de citas y sus avisos piden la cita en el punto de información o por
teléfono. Datos sacados de sede.aspe.es (OVC_OFICINAS) y de aspe.es, revisados el 8 dic 2026."""

from .sede import SEDE

TELEFONO = "96 691 99 00"

OFICINAS = [
    {
        "id": "registro",
        "nombre": "Oficina de Asistencia en materia de Registro (Ayuntamiento)",
        "direccion": "Plaza Mayor, 1, 03680 Aspe (Alicante)",
        "horario": {"octubre-mayo": "lunes a viernes, 08:30-14:30", "junio-septiembre": "lunes a viernes, 08:30-14:00"},
        "telefono": TELEFONO,
        "que_hace": "Presentar solicitudes y escritos en papel para cualquier administración (se digitalizan).",
        "url": SEDE.public_url("OVC_OFICINAS"),
    },
    {
        "id": "deportes",
        "nombre": "Recepción de instalaciones deportivas",
        "direccion": "Av. Orihuela, 100, 03680 Aspe (Alicante)",
        "horario": {"lunes-viernes": "07:00-23:00", "sabados": "09:00-21:00", "domingos": "09:00-14:00"},
        "telefono": "965 49 40 92",
        "que_hace": "Reservas de pistas e inscripciones (también por internet: `alc-aspe deportes`).",
        "url": "https://aspe.deporsite.net/",
    },
    {
        "id": "omic",
        "nombre": "Oficina Municipal de Información al Consumidor (OMIC)",
        "correo": "omic@aspe.es",
        "que_hace": "Reclamaciones de consumo (también online: `alc-aspe tramite OMICRECLCONS`).",
        "url": "https://aspe.es/area-y-departamento/oficina-municipal-de-informacion-al-consumidor-omic/",
    },
]


def oficinas() -> dict:
    return {"count": len(OFICINAS), "oficinas": OFICINAS}


def citas() -> dict:
    return {
        "cita_previa_online": False,
        "explicacion": ("El Ayuntamiento de Aspe no tiene cita previa por internet. Casi todo se puede presentar "
                        "online en la sede (`alc-aspe tramites`). Para ir en persona, pide cita en el punto de "
                        "información del ayuntamiento (Plaza Mayor, 1) o llamando al " + TELEFONO + "."),
        "como_pedirla": [
            {"canal": "telefono", "valor": TELEFONO},
            {"canal": "presencial", "valor": "Punto de información del Ayuntamiento, Plaza Mayor, 1"},
            {"canal": "correo", "valor": "ciudadania@aspe.es", "para": "cita con Alcaldía (lunes a viernes, 09:00-14:00; "
                                                                   "también por teléfono, extensión 241)"},
        ],
        "notas": ["Cuando hay campaña para hacer o renovar el DNI en Aspe se anuncia en las noticias "
                  "(`alc-aspe noticias --buscar DNI`) y la cita se pide en persona el día que indique el aviso."],
        "alternativa_online": {"comando": "alc-aspe tramites", "url": SEDE.public_url("PTS_CATSERV")},
    }
