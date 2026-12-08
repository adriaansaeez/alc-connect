"""Sede electrónica de Novelda: https://sede.novelda.es/sta/ (plataforma TAO "sta" de T-Systems).

La lógica es común a todas las sedes STA y vive en `alc_connect.plataformas.sta`; aquí solo está la configuración
de Novelda (URL y códigos de página de su portada).
"""

from alc_connect.core.http import HttpClient
from alc_connect.plataformas import sta

from . import NAMESPACE

ROOT = "https://sede.novelda.es"
STA = ROOT + "/sta/"
SESSION_SECONDS = sta.SESSION_SECONDS
CLAVE_ERRORS = sta.CLAVE_ERRORS

# Secciones privadas de la carpeta ciudadana, tal y como las enlaza la portada de la sede.
SECCIONES = {
    "padron": ("DATOS_HABITANTE", "Datos del padrón y certificados de empadronamiento y convivencia"),
    "datos-personales": ("DATOS_PERSONALES", "Tus datos personales en el ayuntamiento"),
    "registros": ("ANOTACIONES", "Documentos que has presentado en el registro electrónico"),
    "expedientes": ("EXPEDIENTES_FULL", "Estado de tus expedientes"),
    "notificaciones": ("BUZONDOC", "Notificaciones electrónicas y buzón de documentos"),
}

# Páginas públicas útiles (sin identificación).
PUBLICAS = {
    "inicio": ("PTS_HOME", "Portada de la sede electrónica"),
    "catalogo": ("PTS_CATSERV", "Catálogo de trámites"),
    "tablon": ("PTS_TABLON", "Tablón de anuncios"),
    "empleo": ("PTS_EMPLEO", "Ofertas de empleo público"),
    "perfil-contratante": ("PTS_PERFIL_CONTRATANTE", "Perfil del contratante"),
    "validar-documento": ("PTS_VALDOCUMENTS", "Validación de documentos con CSV"),
    "calendario-habiles": ("PTS_CALENHABTXT", "Calendario de días hábiles"),
    "tributos": ("PTS_TRIBUTOS", "Tributos (gestionados por SUMA)"),
}

SEDE = sta.Sede(root=ROOT, namespace=NAMESPACE, comando="alc-novelda", nombre="Novelda", secciones=SECCIONES,
                publicas=PUBLICAS, clave_test_page="DATOS_HABITANTE",
                presencial_info="Con cita previa en la OMAC: `alc-novelda citas servicios`.")

public_url = SEDE.public_url
private_urls = SEDE.private_urls
parse_catalog = SEDE.parse_catalog
parse_detail = SEDE.parse_detail
catalog = SEDE.catalog
acceder = SEDE.acceder
secciones = SEDE.listado_secciones


def tramites(client: HttpClient, query: str | None = None, *, area: str | None = None, online: bool = False,
             limit: int = 20, refresh: bool = False) -> dict:
    return SEDE.tramites(client, query, area=area, online=online, limit=limit, refresh=refresh)


def tramite(client: HttpClient, tramite_id: str) -> dict:
    return SEDE.tramite(client, tramite_id)


def areas(client: HttpClient) -> dict:
    return SEDE.areas(client)


def estado_clave(client: HttpClient) -> dict:
    return SEDE.estado_clave(client)
