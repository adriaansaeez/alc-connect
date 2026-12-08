"""DNI y pasaporte: validación del documento, validez, cuándo se puede renovar, requisitos, tasas y la cita previa.

La cita previa (www.citapreviadnie.es, Policía Nacional) no tiene API: el acceso pide los datos del documento
(número, equipo de expedición, fecha de validez, número de soporte) más un captcha, o el DNIe en un lector. Por eso
este módulo no pide citas: comprueba los datos antes (para que la persona no falle en la web) y devuelve el enlace
con instrucciones, en el mismo formato `autenticacion` que el resto de ALC Connect.

Fuentes (comprobadas el 8 dic 2026): interior.gob.es (documentación necesaria), dnielectronico.es (tasas, validez
del DNI según el RD 255/2025, requisitos, validez y tasas del pasaporte) y el formulario de citapreviadnie.es.
"""

import re
from datetime import date, timedelta

from alc_connect.core.auth import AuthHandoff
from alc_connect.core.errors import UsageError

LETRAS = "TRWAGMYFPDXBNJZSQVHLCKE"
NIE_PREFIJO = {"X": "0", "Y": "1", "Z": "2"}

CITA_ROOT = "https://www.citapreviadnie.es/citaPreviaDni/"
CITA_URLS = {
    "inicio": CITA_ROOT + "Inicio.action",
    "datos": CITA_ROOT + "InicioDNINIE.action",
    "dnie": "https://www.citapreviadnie.es:38188/citaPreviaDni/AutentificarDNIe.action",
    "perdida": CITA_ROOT + "InicioPerdida.action",
}
FUENTES = {
    "dni_documentacion": "https://www.interior.gob.es/opencms/es/servicios-al-ciudadano/tramites-y-gestiones/dni/documentacion-necesaria-para-su-tramitacion/",
    "dni_tasas": "https://www.dnielectronico.es/PortalDNIe/PRF1_Cons02.action?pag=REF_480&id_menu=7",
    "dni_validez": "https://www.dnielectronico.es/PortalDNIe/PRF1_Cons02.action?pag=REF_1070&id_menu=7",
    "pasaporte_requisitos": "https://www.dnielectronico.es/PortalDNIe/PRF1_Cons02.action?pag=REF_1084&id_menu=56",
    "pasaporte_validez": "https://www.dnielectronico.es/PortalDNIe/PRF1_Cons02.action?pag=REF_1085&id_menu=56",
    "pasaporte_tasas": "https://www.dnielectronico.es/PortalDNIe/PRF1_Cons02.action?pag=REF_1086&id_menu=56",
    "oficinas": "https://www.dnielectronico.es/PortalDNIe/PRF1_Cons02.action?pag=REF_400&id_menu=7",
    "dependencias_policia": "https://sede.policia.gob.es/portalCiudadano/_es/dependencias_localizador.php",
}
TIPOS = ("dni", "pasaporte")

FOTO = ("Fotografía reciente en color, 32 x 26 mm, fondo blanco liso, de frente, cabeza descubierta y sin gafas "
        "oscuras (algunas oficinas la hacen allí mismo)")
EMPADRONAMIENTO = "Certificado o volante de empadronamiento de menos de 3 meses"


# --- documento ---------------------------------------------------------------------------------------------------

def letra_control(numero: str) -> str:
    """La letra de un DNI (8 cifras) o de un NIE (X/Y/Z + 7 cifras)."""
    n = numero.upper()
    if n[:1] in NIE_PREFIJO:
        n = NIE_PREFIJO[n[0]] + n[1:]
    return LETRAS[int(n) % 23]


def validar_documento(texto: str) -> dict:
    """Comprueba el formato y la letra de un DNI o NIE. No consulta a nadie: es el algoritmo público del Ministerio."""
    raw = re.sub(r"[\s.\-]", "", texto or "").upper()
    m = re.fullmatch(r"([XYZ]\d{7}|\d{1,8})([A-Z]?)", raw)
    if not m:
        return {"entrada": texto, "valido": False, "tipo": None,
                "motivo": "formato no reconocido: un DNI son 8 cifras y una letra; un NIE, X/Y/Z, 7 cifras y una letra"}
    numero, letra = m.group(1), m.group(2) or None
    tipo = "nie" if numero[0] in NIE_PREFIJO else "dni"
    if tipo == "dni":
        numero = numero.zfill(8)
    correcta = letra_control(numero)
    out = {"entrada": texto, "tipo": tipo, "numero": numero, "letra": letra, "letra_correcta": correcta,
           "normalizado": numero + correcta}
    if letra is None:
        out.update(valido=False, motivo=f"falta la letra; la que corresponde es {correcta}")
    elif letra != correcta:
        out.update(valido=False, motivo=f"la letra no corresponde a ese número (debería ser {correcta}); revisa las cifras")
    else:
        out.update(valido=True, motivo=None)
    return out


# --- validez y renovación ----------------------------------------------------------------------------------------

def _add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29 de febrero
        return d.replace(year=d.year + years, day=28)


def _add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    y, m = d.year + y, m + 1
    for day in (d.day, 30, 29, 28):
        try:
            return date(y, m, min(d.day, day))
        except ValueError:
            continue
    raise AssertionError("inalcanzable")  # pragma: no cover


def edad(nacimiento: date, en: date) -> int:
    return en.year - nacimiento.year - ((en.month, en.day) < (nacimiento.month, nacimiento.day))


def anos_validez(tipo: str, edad_al_expedir: int) -> int | None:
    """Años de validez según la edad al expedir. None: DNI a partir de 70 años (más de diez años, con fecha que fija
    la oficina; desde el RD 255/2025 ya no es «permanente»)."""
    if edad_al_expedir < 5:
        return 2
    if edad_al_expedir < 30:
        return 5
    if tipo == "dni" and edad_al_expedir >= 70:
        return None
    return 10


def validez(tipo: str, nacimiento: date, expedicion: date) -> dict:
    if expedicion < nacimiento:
        raise UsageError("la fecha de expedición es anterior a la de nacimiento")
    e = edad(nacimiento, expedicion)
    years = anos_validez(tipo, e)
    out = {"tipo": tipo, "nacimiento": nacimiento.isoformat(), "expedicion": expedicion.isoformat(),
           "edad_al_expedir": e, "anos_validez": years,
           "caduca": _add_years(expedicion, years).isoformat() if years else None,
           "nota": None, "fuente": FUENTES[f"{tipo}_validez"]}
    if years is None:
        out["nota"] = ("A partir de los 70 años el DNI tiene una validez de más de diez años, con la fecha que figure en "
                       "el propio documento.")
    return out


def renovacion(tipo: str, caduca: date, hoy: date) -> dict:
    """Desde cuándo se puede renovar: el DNI en sus últimos 180 días; el pasaporte en sus últimos 12 meses."""
    if tipo == "dni":
        desde, regla = caduca - timedelta(days=180), "El DNI se puede renovar dentro de los últimos 180 días de vigencia."
    else:
        desde, regla = _add_months(caduca, -12), "El pasaporte se puede renovar dentro de los últimos 12 meses de vigencia."
    dias = (caduca - hoy).days
    if dias < 0:
        estado = "caducado"
    elif hoy >= desde:
        estado = "renovable"
    else:
        estado = "aun_no"
    out = {"tipo": tipo, "caduca": caduca.isoformat(), "hoy": hoy.isoformat(), "dias_para_caducar": dias,
           "renovable_desde": desde.isoformat(), "estado": estado, "puede_pedir_cita": estado != "aun_no",
           "regla": regla, "cita": CITA_URLS["inicio"]}
    if estado == "aun_no":
        out["dias_hasta_poder_renovar"] = (desde - hoy).days
    return out


# --- requisitos ---------------------------------------------------------------------------------------------------

CASOS = {
    "dni": {
        "renovacion": {
            "descripcion": "Renovación por caducidad",
            "documentos": [FOTO,
                           "Si has cambiado de domicilio: " + EMPADRONAMIENTO.lower() + " (o autorizar en la oficina la "
                           "consulta de residencia)",
                           "Si cambian tus datos de filiación: certificado del Registro Civil de menos de 6 meses"],
            "tasa_eur": 12.0,
        },
        "primera": {
            "descripcion": "Primera inscripción",
            "documentos": ["Certificación literal de nacimiento del Registro Civil (solo a efectos de DNI), de menos de 6 meses",
                           FOTO, EMPADRONAMIENTO,
                           "Si es por nacionalización y tienes TIE o certificado de registro de ciudadano de la UE: aportarlo"],
            "tasa_eur": 12.0,
        },
        "perdida": {
            "descripcion": "Duplicado por extravío, robo o deterioro",
            "documentos": [FOTO,
                           "Denuncia del extravío o robo (o se hace en la misma oficina al expedir el DNI); el chip "
                           "despegado cuenta como deterioro"],
            "tasa_eur": 12.0,
            "nota": ("El duplicado conserva la validez del anterior, salvo que le queden menos de 90 días: entonces se "
                     "expide como una renovación. Para pedir cita sin los datos del DNI perdido, usa el enlace de pérdida."),
        },
        "cambio-datos": {
            "descripcion": "Cambio de domicilio o de datos de filiación (con el DNI en vigor)",
            "documentos": [FOTO, EMPADRONAMIENTO + " (cambio de domicilio)",
                           "Certificado del Registro Civil de menos de 6 meses (cambio de filiación)"],
            "tasa_eur": 0.0,
            "nota": "Gratis si el DNI está en vigor.",
        },
    },
    "pasaporte": {
        "renovacion": {
            "descripcion": "Primera obtención o renovación",
            "documentos": ["DNI en vigor (físico o digital)",
                           FOTO + "; no hace falta si has renovado el DNI ese mismo día",
                           "El pasaporte anterior si sigue en vigor"],
            "tasa_eur": 30.0,
        },
        "perdida": {
            "descripcion": "Duplicado por extravío o robo",
            "documentos": ["DNI en vigor (físico o digital)", FOTO, "Denuncia del extravío o robo (o comunicarlo en la oficina)"],
            "tasa_eur": 30.0,
            "nota": "El primer duplicado conserva la fecha de caducidad del pasaporte perdido.",
        },
    },
}
CASOS["pasaporte"]["primera"] = CASOS["pasaporte"]["renovacion"]
ALIAS_CASO = {"renovar": "renovacion", "renovación": "renovacion", "caducidad": "renovacion", "primera-vez": "primera",
              "nuevo": "primera", "perdido": "perdida", "pérdida": "perdida", "robo": "perdida", "extravio": "perdida",
              "deterioro": "perdida", "duplicado": "perdida", "domicilio": "cambio-datos", "cambio": "cambio-datos"}

GRATIS = {
    "dni": ["Familia numerosa (carné o título en vigor)", "Beneficiarios del ingreso mínimo vital",
            "Renovación por cambio de datos con el DNI en vigor"],
    "pasaporte": ["Familia numerosa (carné o título en vigor)"],
}
COMUNES = [
    "Hay que ir en persona, con cita previa.",
    "Menores o personas con medidas de apoyo: van acompañados de quien tenga la patria potestad, la tutela o la medida de apoyo.",
    "La tasa se paga en la oficina (efectivo o tarjeta) o con tarjeta al pedir la cita por internet.",
]


def requisitos(tipo: str, caso: str | None = None) -> dict:
    casos = CASOS[tipo]
    if caso:
        key = ALIAS_CASO.get(caso.lower(), caso.lower())
        if key not in casos:
            raise UsageError(f"caso desconocido para {tipo}: {caso!r}", extra={"casos": sorted(casos)})
        seleccion = {key: casos[key]}
    else:
        seleccion = {k: v for k, v in casos.items() if not (tipo == "pasaporte" and k == "primera")}
    return {"tipo": tipo, "casos": seleccion, "gratis": GRATIS[tipo], "comunes": COMUNES,
            "fuentes": [FUENTES[k] for k in FUENTES if k.startswith(tipo)],
            "actualizado": "2026-12-08"}


# --- cita previa ------------------------------------------------------------------------------------------------------

DATOS_CITA = [
    {"campo": "numero", "nombre": "Número de documento y letra",
     "donde": "Anverso del DNI. Para un NIE, el de tu tarjeta de extranjero."},
    {"campo": "equipo", "nombre": "Equipo de expedición",
     "donde": "Código de 9 caracteres (letras y números) impreso en el DNI; la web de cita enseña dónde está según el "
              "modelo (DNI 3.0 o 4.0) en «Localización de datos»."},
    {"campo": "validez", "nombre": "Fecha de validez", "donde": "Anverso: dd/mm/aaaa, o PERMANENTE si lo pone."},
    {"campo": "soporte", "nombre": "Número de soporte",
     "donde": "Solo DNI electrónico: 3 letras y 6 cifras (p. ej. AAA000000), impreso en el anverso."},
    {"campo": "captcha", "nombre": "Código de seguridad", "donde": "Lo escribe la persona en la web; ALC Connect no lo resuelve."},
]


def comprobar_datos(numero: str | None, equipo: str | None, fecha_validez: str | None, soporte: str | None,
                    hoy: date) -> list[dict]:
    """Comprueba en local, sin enviar nada, los datos que pide el formulario de acceso. Devuelve los problemas."""
    problemas = []
    if numero:
        v = validar_documento(numero)
        if not v["valido"]:
            problemas.append({"campo": "numero", "problema": v["motivo"]})
    if equipo and not re.fullmatch(r"[A-Za-z0-9]{1,9}", equipo.strip()):
        problemas.append({"campo": "equipo", "problema": "el equipo de expedición son hasta 9 letras y números, sin espacios"})
    if fecha_validez:
        fv = fecha_validez.strip().upper()
        if fv != "PERMANENTE":
            m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", fv)
            try:
                d = date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None
            except ValueError:
                d = None
            if d is None:
                problemas.append({"campo": "validez", "problema": "escríbela como dd/mm/aaaa o PERMANENTE"})
            elif d < hoy - timedelta(days=365 * 5):
                problemas.append({"campo": "validez", "problema": "el documento caducó hace años; si la web no lo acepta, "
                                                                  "usa el acceso por pérdida o sustracción"})
    if soporte and not re.fullmatch(r"[A-Za-z]{3}\d{6}", soporte.strip()):
        problemas.append({"campo": "soporte", "problema": "el número de soporte son 3 letras y 6 cifras (AAA000000)"})
    return problemas


def cita(tipo: str, hoy: date, *, numero: str | None = None, equipo: str | None = None,
         fecha_validez: str | None = None, soporte: str | None = None, perdida: bool = False) -> dict:
    nombre = "el DNI" if tipo == "dni" else "el pasaporte"
    problemas = comprobar_datos(numero, equipo, fecha_validez, soporte, hoy)
    if perdida:
        handoff = AuthHandoff(
            url=CITA_URLS["perdida"], nivel="bajo", metodos=["datos_personales"],
            instrucciones=(f"Para pedir cita para {nombre} sin los datos del documento perdido o robado, abre este enlace "
                           "y rellena tus datos personales y un correo: te enviarán por email los datos para entrar en la "
                           "cita previa."),
            despues="Con los datos del correo, entra en el enlace normal de cita previa y elige oficina, día y hora.")
    else:
        handoff = AuthHandoff(
            url=CITA_URLS["datos"], nivel="bajo", metodos=["datos_documento", "dnie"],
            alternativas=[{"metodo": "dnie", "url": CITA_URLS["dnie"]},
                          {"metodo": "perdida", "url": CITA_URLS["perdida"]}],
            instrucciones=(f"Abre este enlace para pedir, consultar o anular cita para {nombre}. Ten a mano tu DNI: te "
                           "pedirá el número con la letra, el equipo de expedición, la fecha de validez y, si es "
                           "electrónico, el número de soporte, más un código de seguridad."),
            despues=("Elige provincia, oficina, día y hora. Puedes pagar la tasa con tarjeta en ese momento. Guarda el "
                     "justificante de la cita."))
    return {"tipo": tipo, "datos_validos": not problemas, "problemas": problemas,
            "datos_necesarios": [] if perdida else DATOS_CITA,
            "autenticacion": handoff.to_dict(),
            "nota": ("La web de cita previa no tiene API y pide un captcha: ALC Connect no pide la cita por ti, comprueba "
                     "los datos antes y te da el enlace.")}


def oficinas(tipo: str, provincia: str | None) -> dict:
    return {"tipo": tipo, "provincia": provincia,
            "oficinas": None,
            "enlaces": {"mapa_por_provincias": FUENTES["oficinas"], "dependencias_policia": FUENTES["dependencias_policia"],
                        "cita": CITA_URLS["inicio"]},
            "nota": ("La lista de oficinas con hueco aparece en la cita previa al elegir provincia, después de "
                     "identificarse; no hay una lista pública en JSON. Los enlaces llevan al mapa oficial de oficinas.")}
