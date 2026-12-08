"""Sede electrónica de Novelda (plataforma TAO "sta", de T-Systems): https://sede.novelda.es/sta/

- Catálogo de trámites: la página PTS_CATSERV lleva el catálogo entero como JSON embebido
  (`var dataset_CATSERV = [...]`), así que una sola petición basta; se guarda un día en caché.
- Ficha de un trámite: PTS_CATSERV&DETALLE=<id>, una tabla etiqueta/valor.
- Carpeta ciudadana (padrón, expedientes, notificaciones...): exige Cl@ve o certificado. El CLI no se
  autentica: devuelve el enlace de identificación para que la persona siga en su navegador (ver core/auth.py).
"""

import json
import re
import unicodedata
from urllib.parse import urlencode, urljoin

from alc_connect.core import cache
from alc_connect.core.auth import AuthHandoff
from alc_connect.core.errors import ApiShapeError, UsageError
from alc_connect.core.http import HttpClient
from alc_connect.plataformas.gestiona import clave_text

from . import NAMESPACE
from .htmlx import label_value_rows, select_options, text

ROOT = "https://sede.novelda.es"
STA = ROOT + "/sta/"
CATALOG_TTL = 24 * 3600
SESSION_SECONDS = 1200  # sta.sessionTimeOut.seconds en la propia página de la sede


def public_url(page: str, **extra) -> str:
    return STA + "CarpetaPublic/doEvent?" + urlencode({"APP_CODE": "STA", "PAGE_CODE": page, **extra})


def private_urls(page: str) -> dict:
    q = urlencode({"APP_CODE": "STA", "PAGE_CODE": page})
    return {"login": f"{STA}CarpetaPrivate/Login?{q}", "clave": f"{STA}CarpetaPrivate/Clave2Request?{q}",
            "certificado": f"{STA}CarpetaPrivate/Certificate?{q}"}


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

_DATASET = re.compile(r"var\s+dataset_CATSERV\s*=\s*(\[.*?\]);\s*(?:\n|var\s|</script>)", re.S)


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def parse_catalog(page: str) -> tuple[list[dict], list[dict]]:
    m = _DATASET.search(page)
    if not m:
        raise ApiShapeError("no encuentro el catálogo de trámites en la página de la sede")
    try:
        raw = json.loads(m.group(1))
    except ValueError as exc:
        raise ApiShapeError("el catálogo de trámites no es JSON válido") from exc
    areas = [{"id": v, "nombre": t} for v, t in select_options(page, "CATSERV_ambito") if v and v != "all"]
    items = []
    for x in raw:
        items.append({
            "id": x["dboid"],
            "codigo": x.get("code"),
            "nombre": " ".join(str(x.get("name", "")).split()),
            "descripcion": text(x.get("descriptionExt", "")) or None,
            "familia": x.get("nameFamily"),
            "areas": [k.get("code") for k in x.get("keywordList", []) if k.get("code")],
            "online": bool(x.get("telematic")),
            "presencial": bool(x.get("presential")),
            "telefonico": bool(x.get("telefonic")),
            "plazo_desde": x.get("from"),
            "plazo_hasta": x.get("to"),
            "url": public_url("PTS_CATSERV", DETALLE=x["dboid"]),
        })
    return items, areas


def catalog(client: HttpClient, *, refresh: bool = False) -> dict:
    if not refresh:
        hit = cache.load(NAMESPACE, "sede-catalogo", CATALOG_TTL)
        if hit is not None:
            return hit | {"desde_cache": True}
    page = client.get_text(public_url("PTS_CATSERV"), label="catalogo")
    items, areas = parse_catalog(page)
    result = {"tramites": items, "areas": areas}
    cache.save(NAMESPACE, "sede-catalogo", result)
    return result | {"desde_cache": False}


def tramites(client: HttpClient, query: str | None = None, *, area: str | None = None, online: bool = False,
             limit: int = 20, refresh: bool = False) -> dict:
    data = catalog(client, refresh=refresh)
    items = data["tramites"]
    area_id = None
    if area:
        fa = _fold(area)
        match = [a for a in data["areas"] if fa == _fold(a["id"]) or fa in _fold(a["nombre"])]
        if not match:
            raise UsageError(f"área desconocida: {area!r}", extra={"areas": data["areas"]})
        area_id = match[0]["id"]
        items = [t for t in items if area_id in t["areas"]]
    if online:
        items = [t for t in items if t["online"]]
    if query:
        words = _fold(query).split()

        def score(t: dict) -> int:
            name, desc = _fold(t["nombre"]), _fold(t["descripcion"] or "")
            if not all(w in name or w in desc for w in words):
                return -1
            return sum(2 if w in name else 1 for w in words)

        scored = sorted(((score(t), t) for t in items), key=lambda p: -p[0])
        items = [t for s, t in scored if s >= 0]
    total = len(items)
    names = {a["id"]: a["nombre"] for a in data["areas"]}
    out = [t | {"areas": [names.get(a, a) for a in t["areas"]]} for t in items[:limit]]
    return {"query": query, "area": area_id, "count": len(out), "total": total, "tramites": out,
            "desde_cache": data["desde_cache"]}


def areas(client: HttpClient) -> dict:
    data = catalog(client)
    return {"count": len(data["areas"]), "areas": data["areas"]}


_KEYS = {
    "Descripción": "descripcion", "Finalidad": "finalidad", "Quien lo puede Presentar": "quien_puede_presentar",
    "Plazos de Presentación": "plazos", "Presentación": "presentacion", "Organo Gestor": "organo_gestor",
    "Plazo de resolución": "plazo_resolucion", "Efecto del silencio Administrativo": "silencio_administrativo",
    "Recursos": "recursos", "Normativa básica": "normativa", "Pago de tasas": "tasas",
    "Información adicional": "informacion_adicional", "Documentación relacionada": "documentacion_relacionada",
    "Nivel de identificación del solicitante": "nivel_identificacion", "Documentos a Presentar": "documentos",
}


def _slug(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", _fold(label)).strip("_")


def parse_detail(page: str) -> dict:
    rows = label_value_rows(page)
    if not rows:
        raise ApiShapeError("la ficha del trámite no tiene el formato esperado")
    fields: dict = {}
    links: list[dict] = []
    for label, value, ls in rows:
        key = _KEYS.get(label, _slug(label))
        fields[key] = value or None
        for link in ls:
            href = link["href"] or ""
            if href and not href.startswith("javascript:"):
                links.append({"texto": link["texto"], "url": urljoin(STA, href)})
    return {"campos": fields, "documentos_descargables": links}


def _auth_level(nivel_texto: str | None) -> str:
    t = _fold(nivel_texto or "")
    if t.startswith("alto"):
        return "alto"
    if t.startswith("medio"):
        return "medio"
    if t.startswith("bajo"):
        return "bajo"
    return "desconocido"


def tramite(client: HttpClient, tramite_id: str) -> dict:
    data = catalog(client)
    summary = next((t for t in data["tramites"] if t["id"] == tramite_id or t["codigo"] == tramite_id), None)
    if summary is None:
        raise UsageError(f"no hay ningún trámite con id o código {tramite_id!r}",
                         hint="búscalo con `alc-novelda tramites BUSQUEDA`")
    url = public_url("PTS_CATSERV", DETALLE=summary["id"])
    detail = parse_detail(client.get_text(url, label="tramite"))
    nivel = detail["campos"].get("nivel_identificacion")
    auth = None
    if summary["online"]:
        auth = AuthHandoff(
            url=url, nivel=_auth_level(nivel), caduca_sesion_segundos=SESSION_SECONDS,
            instrucciones=("Abre este enlace, pulsa «Tramitación Online» al final de la página e identifícate con "
                           "Cl@ve o con tu certificado digital. Para firmar puede pedirte AutoFirma o Cl@ve Firma."),
            despues="Cuando termines, la sede te da un justificante de registro; guárdalo.",
        ).to_dict()
    names = {a["id"]: a["nombre"] for a in data["areas"]}
    return summary | {"areas": [names.get(a, a) for a in summary["areas"]], **detail, "autenticacion": auth,
                      "presencial_info": "Con cita previa en la OMAC: `alc-novelda citas servicios`." if summary["presencial"] else None}


def secciones() -> dict:
    priv = [{"id": k, "descripcion": d, "requiere_identificacion": True} for k, (_, d) in SECCIONES.items()]
    pub = [{"id": k, "descripcion": d, "requiere_identificacion": False, "url": public_url(p)} for k, (p, d) in PUBLICAS.items()]
    return {"privadas": priv, "publicas": pub}


def acceder(seccion: str) -> dict:
    key = _fold(seccion).replace(" ", "-")
    if key in PUBLICAS:
        page, desc = PUBLICAS[key]
        return {"seccion": key, "descripcion": desc, "url": public_url(page), "autenticacion": None}
    if key not in SECCIONES:
        raise UsageError(f"sección desconocida: {seccion!r}", extra=secciones())
    page, desc = SECCIONES[key]
    urls = private_urls(page)
    handoff = AuthHandoff(url=urls["clave"], alternativas=[{"metodo": "certificado", "url": urls["certificado"]},
                                                           {"metodo": "elegir", "url": urls["login"]}],
                          caduca_sesion_segundos=SESSION_SECONDS,
                          instrucciones=f"Abre este enlace para entrar en «{desc}» con Cl@ve. Si prefieres tu certificado "
                                        "digital, usa el enlace alternativo.",
                          despues="La sesión de la sede caduca a los 20 minutos sin actividad.")
    return {"seccion": key, "descripcion": desc, "autenticacion": handoff.to_dict()}


CLAVE_ERRORS = {
    "202002": "La pasarela Cl@ve rechaza la petición SAML de la sede (invalid.connector.samlrequest: firma o certificado "
              "del proveedor no válidos para Cl@ve; suele pasar cuando "
              "el ayuntamiento renueva su sello y no lo da de alta en Cl@ve). Es un problema del ayuntamiento: mientras "
              "dure, entra con certificado digital.",
    "invalid.sp.domain": "La pasarela Cl@ve no tiene dado de alta el dominio de la sede de Novelda como proveedor de "
                         "servicio. Es un problema del ayuntamiento: mientras dure, entra con certificado digital.",
}


def estado_clave(client: HttpClient) -> dict:
    """Comprueba si el acceso con Cl@ve funciona: pide a la sede la petición SAML y la entrega a la pasarela Cl@ve,
    como haría el navegador, y mira si la pasarela muestra la pantalla de elegir método o un error. No identifica a
    nadie ni guarda nada."""
    urls = private_urls("DATOS_HABITANTE")
    page = client.get_text(urls["clave"], label="clave-peticion")
    action = re.search(r'<form[^>]*action="([^"]+)"', page)
    saml = re.search(r'name="SAMLRequest"\s+value="([^"]+)"', page)
    relay = re.search(r'name="RelayState"\s+value="([^"]*)"', page)
    if not (action and saml):
        raise ApiShapeError("la sede no devolvió el formulario SAML hacia Cl@ve")
    # Como el navegador: sin Origin/Referer de la sede la pasarela responde 500 invalid.sp.domain.
    resp = client.request("POST", action.group(1), form={"SAMLRequest": saml.group(1), "RelayState": relay.group(1) if relay else ""},
                          headers={"Origin": ROOT, "Referer": urls["clave"]}, label="clave-pasarela", check=False)
    flat = clave_text(resp.text)
    code = re.search(r"\b(\d{6})\s*-\s*([a-z]+(?:\.[a-z]+)+)", flat)
    named = code or re.search(r"\b((?:invalid|error|not)\.[a-z]+(?:\.[a-z]+)*)\b", flat)
    ok = resp.status < 400 and not named and "Se ha producido un error" not in flat
    out = {"metodo": "clave", "funciona": ok, "pasarela": action.group(1), "http_status": resp.status,
           "codigo_error": code.group(1) if code else None,
           "error": (code.group(2) if code else named.group(1)) if named else None}
    if not ok:
        out["explicacion"] = (CLAVE_ERRORS.get(out["codigo_error"] or "") or CLAVE_ERRORS.get(out["error"] or "")
                              or "La pasarela Cl@ve devolvió un error.")
        out["alternativa"] = {"metodo": "certificado", "url": urls["certificado"]}
    return out
