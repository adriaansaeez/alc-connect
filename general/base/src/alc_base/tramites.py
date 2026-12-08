"""Catálogo de trámites generales (Estado) con el enlace oficial y cómo hay que identificarse.

Cada entrada dice dónde se hace, qué identificación pide y, si ALC Connect ya tiene un comando que ayuda (validar
datos, consultar sin identificarse), cuál es. Los enlaces se comprobaron a mano el 8 dic 2026: abren la página
oficial del trámite, no una copia.
"""

import unicodedata

from alc_connect.core.auth import AuthHandoff
from alc_connect.core.errors import UsageError

CL_CERT = ["clave", "certificado"]

CATALOGO: list[dict] = [
    # Identidad
    {"id": "dni-cita", "nombre": "Cita previa para el DNI (renovar, primera vez, pérdida)", "organismo": "Policía Nacional",
     "categoria": "identidad", "url": "https://www.citapreviadnie.es/citaPreviaDni/Inicio.action",
     "identificacion": {"nivel": "bajo", "metodos": ["datos_documento", "dnie"]}, "cita": True,
     "comando": "alc base dni cita", "palabras": "dni renovar renovacion carnet identidad caducado"},
    {"id": "pasaporte-cita", "nombre": "Cita previa para el pasaporte", "organismo": "Policía Nacional",
     "categoria": "identidad", "url": "https://www.citapreviadnie.es/citaPreviaDni/Inicio.action",
     "identificacion": {"nivel": "bajo", "metodos": ["datos_documento", "dnie"]}, "cita": True,
     "comando": "alc base pasaporte cita", "palabras": "pasaporte viajar renovar"},
    {"id": "extranjeria-cita", "nombre": "Cita previa de extranjería (NIE, TIE, huellas, certificados UE)",
     "organismo": "Policía Nacional / Delegaciones del Gobierno", "categoria": "identidad",
     "url": "https://icp.administracionelectronica.gob.es/icpplus/index.html",
     "identificacion": {"nivel": "bajo", "metodos": ["datos_personales"]}, "cita": True,
     "palabras": "nie tie extranjero huellas residencia"},
    {"id": "certificado-digital", "nombre": "Certificado digital de persona física (FNMT)", "organismo": "FNMT-RCM",
     "categoria": "identidad", "url": "https://www.sede.fnmt.gob.es/certificados/persona-fisica",
     "identificacion": {"nivel": "ninguno", "metodos": []}, "cita": False,
     "notas": "Se solicita online y se acredita la identidad en una oficina de registro (muchos ayuntamientos) o con vídeo.",
     "palabras": "certificado digital fnmt firma electronica"},
    {"id": "clave-registro", "nombre": "Darse de alta en Cl@ve", "organismo": "Gobierno de España",
     "categoria": "identidad", "url": "https://clave.gob.es/registro",
     "identificacion": {"nivel": "ninguno", "metodos": []}, "cita": False,
     "notas": "Con DNI y carta de invitación, videollamada, certificado o en una oficina de registro.",
     "palabras": "clave pin movil registro alta"},
    {"id": "carpeta-ciudadana", "nombre": "Carpeta Ciudadana: tus datos, notificaciones y expedientes del Estado",
     "organismo": "Gobierno de España", "categoria": "identidad", "url": "https://carpetaciudadana.gob.es/",
     "identificacion": {"nivel": "medio", "metodos": CL_CERT}, "cita": False,
     "palabras": "notificaciones expedientes datos personales"},
    # Justicia
    {"id": "antecedentes-penales", "nombre": "Certificado de antecedentes penales", "organismo": "Ministerio de Justicia",
     "categoria": "justicia", "url": "https://sede.mjusticia.gob.es/es/tramites/certificado-antecedentes",
     "identificacion": {"nivel": "medio", "metodos": CL_CERT}, "cita": False,
     "notas": "Online con Cl@ve o certificado y al momento; también presencial o por correo.",
     "palabras": "antecedentes penales certificado trabajo"},
    {"id": "certificado-nacimiento", "nombre": "Certificado de nacimiento", "organismo": "Ministerio de Justicia",
     "categoria": "justicia", "url": "https://sede.mjusticia.gob.es/es/tramites/certificado-nacimiento",
     "identificacion": {"nivel": "bajo", "metodos": ["clave", "certificado", "datos_personales"]}, "cita": False,
     "palabras": "nacimiento registro civil partida literal"},
    # Tráfico
    {"id": "dgt-cita", "nombre": "Cita previa en Tráfico (DGT)", "organismo": "DGT", "categoria": "trafico",
     "url": "https://sede.dgt.gob.es/es/otros-tramites/cita-previa/",
     "identificacion": {"nivel": "bajo", "metodos": ["datos_personales"]}, "cita": True,
     "palabras": "trafico dgt jefatura cita carnet conducir"},
    {"id": "dgt-puntos", "nombre": "Consultar los puntos del carnet de conducir", "organismo": "DGT", "categoria": "trafico",
     "url": "https://sede.dgt.gob.es/es/permisos-de-conducir/permiso-por-puntos/consulta-de-puntos/",
     "identificacion": {"nivel": "medio", "metodos": CL_CERT}, "cita": False,
     "palabras": "puntos carnet permiso conducir saldo"},
    {"id": "dgt-informe-conductor", "nombre": "Informe de conductor", "organismo": "DGT", "categoria": "trafico",
     "url": "https://sede.dgt.gob.es/es/permisos-de-conducir/informe-de-conductor/",
     "identificacion": {"nivel": "medio", "metodos": CL_CERT}, "cita": False, "palabras": "informe conductor permisos"},
    {"id": "dgt-renovar-carnet", "nombre": "Renovar el permiso de conducir próximo a caducar", "organismo": "DGT",
     "categoria": "trafico",
     "url": "https://sede.dgt.gob.es/es/permisos-de-conducir/obtencion-y-gestion-de-permisos/renovacion-de-permiso-proximo-a-caducar/",
     "identificacion": {"nivel": "medio", "metodos": CL_CERT}, "cita": False,
     "notas": "Normalmente se hace en un centro de reconocimiento de conductores, que lo tramita con la DGT.",
     "palabras": "renovar carnet conducir permiso caducado"},
    {"id": "dgt-multas", "nombre": "Pagar una multa de tráfico", "organismo": "DGT", "categoria": "trafico",
     "url": "https://sede.dgt.gob.es/es/multas/pago-de-multas/",
     "identificacion": {"nivel": "ninguno", "metodos": []}, "cita": False,
     "notas": "Se paga con el número de expediente y tarjeta; la persona paga, ALC Connect no.",
     "palabras": "multa sancion pagar"},
    {"id": "dgt-transferencia", "nombre": "Transferencia (cambio de titular) de un vehículo", "organismo": "DGT",
     "categoria": "trafico", "url": "https://sede.dgt.gob.es/es/vehiculos/transferencias-de-vehiculos/",
     "identificacion": {"nivel": "medio", "metodos": CL_CERT}, "cita": False,
     "palabras": "transferencia coche moto vender comprar cambio titular"},
    # Hacienda
    {"id": "aeat-cita", "nombre": "Cita previa en la Agencia Tributaria", "organismo": "AEAT", "categoria": "hacienda",
     "url": "https://sede.agenciatributaria.gob.es/Sede/procedimientoini/GC29.shtml",
     "identificacion": {"nivel": "bajo", "metodos": ["datos_personales", "clave", "certificado"]}, "cita": True,
     "palabras": "hacienda cita renta asistencia"},
    {"id": "aeat-renta", "nombre": "Declaración de la renta", "organismo": "AEAT", "categoria": "hacienda",
     "url": "https://sede.agenciatributaria.gob.es/Sede/Renta.html",
     "identificacion": {"nivel": "medio", "metodos": ["clave", "certificado", "referencia_renta"]}, "cita": False,
     "palabras": "renta irpf borrador declaracion"},
    {"id": "aeat-certificados", "nombre": "Certificados tributarios (estar al corriente, IRPF, censal)",
     "organismo": "AEAT", "categoria": "hacienda", "url": "https://sede.agenciatributaria.gob.es/Sede/certificaciones.html",
     "identificacion": {"nivel": "medio", "metodos": CL_CERT}, "cita": False,
     "palabras": "certificado corriente hacienda irpf censal"},
    # Empleo y Seguridad Social
    {"id": "ss-vida-laboral", "nombre": "Informe de vida laboral y otros informes de la Seguridad Social",
     "organismo": "Seguridad Social (TGSS)", "categoria": "empleo",
     "url": "https://portal.seg-social.gob.es/wps/portal/importass/importass/Categorias/Vida+laboral+e+informes",
     "identificacion": {"nivel": "medio", "metodos": ["clave", "certificado", "sms"]}, "cita": False,
     "palabras": "vida laboral informe cotizacion seguridad social"},
    {"id": "sepe", "nombre": "SEPE: prestaciones por desempleo, cita y certificados", "organismo": "SEPE",
     "categoria": "empleo", "url": "https://sede.sepe.gob.es/portalSede/es/",
     "identificacion": {"nivel": "medio", "metodos": CL_CERT}, "cita": True,
     "notas": "La demanda de empleo en la Comunitat Valenciana es de LABORA; las prestaciones, del SEPE.",
     "palabras": "paro desempleo prestacion subsidio sepe inem"},
    # Catastro
    {"id": "catastro-consulta", "nombre": "Consultar un inmueble en el Catastro (datos no protegidos)",
     "organismo": "Dirección General del Catastro", "categoria": "vivienda",
     "url": "https://www1.sedecatastro.gob.es/", "identificacion": {"nivel": "ninguno", "metodos": []}, "cita": False,
     "comando": "alc base catastro rc|direccion|coordenadas", "palabras": "catastro referencia catastral inmueble vivienda"},
    {"id": "catastro-certificado", "nombre": "Certificado catastral (titular, valor catastral)",
     "organismo": "Dirección General del Catastro", "categoria": "vivienda", "url": "https://www1.sedecatastro.gob.es/",
     "identificacion": {"nivel": "medio", "metodos": CL_CERT}, "cita": False,
     "palabras": "certificado catastral valor titular ibi"},
]
CATEGORIAS = sorted({t["categoria"] for t in CATALOGO})


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", (text or "").lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def _public(t: dict) -> dict:
    return {k: t.get(k) for k in ("id", "nombre", "organismo", "categoria", "url", "identificacion", "cita", "comando", "notas")}


def buscar(texto: str | None = None, categoria: str | None = None) -> dict:
    items = CATALOGO
    if categoria:
        cat = _fold(categoria)
        if cat not in CATEGORIAS:
            raise UsageError(f"categoría desconocida: {categoria!r}", extra={"categorias": CATEGORIAS})
        items = [t for t in items if t["categoria"] == cat]
    if texto:
        words = _fold(texto).split()
        items = [t for t in items if all(w in _fold(" ".join((t["id"], t["nombre"], t["organismo"], t["palabras"])))
                                         for w in words)]
    return {"count": len(items), "categorias": CATEGORIAS, "tramites": [_public(t) for t in items]}


def ficha(tid: str) -> dict:
    key = _fold(tid).strip()
    for t in CATALOGO:
        if t["id"] == key:
            out = _public(t)
            ident = t["identificacion"]
            if ident["nivel"] != "ninguno":
                metodos = ident["metodos"]
                out["autenticacion"] = AuthHandoff(
                    url=t["url"], nivel=ident["nivel"], metodos=metodos,
                    instrucciones=(f"Abre este enlace para «{t['nombre']}» en la web oficial ({t['organismo']}). "
                                   + ("Te pedirá identificarte con Cl@ve o certificado digital; el asistente no ve tus "
                                      "credenciales." if set(metodos) & {"clave", "certificado"} else
                                      "Te pedirá algunos datos personales y un código de seguridad."))).to_dict()
            else:
                out["autenticacion"] = None
            return out
    near = [t["id"] for t in CATALOGO if key and key.split("-")[0] in t["id"]]
    raise UsageError(f"trámite desconocido: {tid!r}", hint="ejecuta `alc base tramites` para ver la lista",
                     extra={"parecidos": near})
