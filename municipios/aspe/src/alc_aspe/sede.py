"""Sede electrónica de Aspe: https://sede.aspe.es/sta/ (plataforma TAO "sta" de T-Systems, la misma que Novelda).

Toda la lógica está en `alc_connect.plataformas.sta`; aquí solo la configuración de Aspe. Su portada usa los
códigos de página OVC_* (carpeta ciudadana) en lugar de los de Novelda. Comprobado en vivo el 8 dic 2026: el
catálogo (78 trámites, 77 online) y el acceso con Cl@ve funcionan.
"""

from alc_connect.plataformas import sta

from . import NAMESPACE

ROOT = "https://sede.aspe.es"

SECCIONES = {
    "padron": ("OVC_DATOS_HABITANTE", "Datos del padrón de habitantes"),
    "datos-personales": ("OVC_DATOS_PERSONALES", "Tus datos personales en el ayuntamiento"),
    "registros": ("OVC_ANOTACIONES", "Anotaciones en el registro: lo que has presentado"),
    "expedientes": ("OVC_EXPEDIENTES_FULL", "Estado de tus expedientes"),
    "recibos": ("OVC_RECIBOS", "Liquidaciones y recibos"),
    "autoliquidaciones": ("OVC_GTLIQS", "Consultar o generar autoliquidaciones"),
    "documentos": ("OVC_BUZONDOC", "Buzón de documentos"),
    "notificaciones": ("SINGLE_NOTIF", "Buzón de notificaciones electrónicas"),
}

PUBLICAS = {
    "inicio": ("OVC_HOME", "Portada de la sede electrónica"),
    "catalogo": ("PTS_CATSERV", "Catálogo de trámites"),
    "tablon": ("PTS_TABLON", "Tablón de anuncios y edictos"),
    "empleo": ("PTS_EMPLEO", "Oferta pública de empleo"),
    "validar-documento": ("OVC_VALDOCS", "Validación y cotejo de documentos electrónicos (CSV)"),
    "pagar": ("OVC_SPT", "Pago telemático de tributos"),
    "oficinas": ("OVC_OFICINAS", "Oficina de asistencia en materia de registro: dirección y horario"),
    "calendario-habiles": ("PTS2_CALENHABTXT", "Calendario de días inhábiles"),
    "faqs": ("OVC_FAQS", "Preguntas frecuentes de la sede"),
}

SEDE = sta.Sede(root=ROOT, namespace=NAMESPACE, comando="alc-aspe", nombre="Aspe", secciones=SECCIONES,
                publicas=PUBLICAS, clave_test_page="OVC_DATOS_HABITANTE",
                presencial_info="En la Oficina de Asistencia de Registro (Plaza Mayor, 1): `alc-aspe oficinas`.")
