"""Sede electrónica del Ayuntamiento de Alicante (https://sedeelectronica.alicante.es), una web PHP propia, y las
fichas de trámite de www.alicante.es (Drupal 7). Investigado el 8 dic 2026:

- Catálogo de servicios: /servicios.php, una lista por epígrafes (div.epigrafe > h3 + li.tramite > a). Cada trámite
  enlaza a su ficha en www.alicante.es/es/node/<id>.
- Ficha de trámite: campos Drupal `field-name-field-tramite-*` (descripción, documentación, requiere certificado,
  enlace al trámite online, lugares de presentación) y documentos relacionados. El trámite online suele ser el
  tramitador BPM (bpm.alicante.es/OAC/TramitadorExt.jsp?texpcod=...&useClave=true), que pide Cl@ve o certificado.
- Tablón de edictos: RSS 2.0 en /rss/rss20/edictos.rss (ISO-8859-1), municipales y de otros organismos.
- Días inhábiles: /inhabiles.php (h3 "Año AAAA" + lista "<strong>1 de enero de 2026</strong>: AÑO NUEVO").
- Carpeta ciudadana: /carpeta-ciudadana/identifica-clave.php devuelve un formulario SAML (SimpleSAMLphp) que el
  navegador envía a pasarela.clave.gob.es/Proxy2/ServiceProvider. Ahí la persona elige Cl@ve Móvil, certificado/DNIe,
  Cl@ve permanente o eIDAS. El CLI nunca se identifica: devuelve el enlace.
"""

import html
import re
import unicodedata
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

from alc_connect.core import cache
from alc_connect.core.auth import AuthHandoff
from alc_connect.core.errors import ApiShapeError, UsageError
from alc_connect.core.http import HttpClient

from . import NAMESPACE
from .htmlx import attr, blocks, links, one_line, text

ROOT = "https://sedeelectronica.alicante.es"
WEB = "https://www.alicante.es"
CATALOGO_URL = ROOT + "/servicios.php"
EDICTOS_RSS = ROOT + "/rss/rss20/edictos.rss"
INHABILES_URL = ROOT + "/inhabiles.php"
CARPETA = ROOT + "/carpeta-ciudadana/"
CARPETA_CLAVE = ROOT + "/carpeta-ciudadana/identifica-clave.php"
TTL = 24 * 3600
MESES = {m: i for i, m in enumerate(["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                                     "septiembre", "octubre", "noviembre", "diciembre"], 1)}


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


# --------------------------------------------------------------------------- catálogo y fichas

def _node_id(url: str) -> str | None:
    m = re.search(r"alicante\.es/(?:es/|va/)?node/(\d+)", url)
    return m.group(1) if m else None


def parse_catalogo(page: str) -> list[dict]:
    areas = []
    for block in blocks(page, "div", "epigrafe"):
        h = re.search(r"<h3[^>]*>(.*?)</h3>", block, re.S)
        slug = re.search(r'data-epigrafe="([^"]+)"', block)
        items = []
        for li in blocks(block, "li", "tramite"):
            for l in links(li):
                items.append({"id": _node_id(l["href"]), "nombre": l["texto"], "url": l["href"]})
        areas.append({"id": slug.group(1) if slug else None, "nombre": one_line(h.group(1)) if h else None, "tramites": items})
    if not areas:
        raise ApiShapeError("no encuentro el catálogo de servicios en la sede; la web puede haber cambiado")
    return areas


def catalogo(client: HttpClient, *, refresh: bool = False) -> dict:
    if not refresh:
        hit = cache.load(NAMESPACE, "catalogo-v1", TTL)
        if hit is not None:
            return hit | {"desde_cache": True}
    areas = parse_catalogo(client.get_text(CATALOGO_URL, label="catalogo"))
    data = {"areas": areas}
    cache.save(NAMESPACE, "catalogo-v1", data)
    return data | {"desde_cache": False}


def areas(client: HttpClient) -> dict:
    data = catalogo(client)
    out = [{"id": a["id"], "nombre": a["nombre"], "tramites": len(a["tramites"])} for a in data["areas"]]
    return {"count": len(out), "areas": out, "web": CATALOGO_URL}


def tramites(client: HttpClient, buscar: str | None = None, *, area: str | None = None, limit: int = 20,
             refresh: bool = False) -> dict:
    data = catalogo(client, refresh=refresh)
    sel = data["areas"]
    if area:
        q = _fold(area)
        sel = [a for a in sel if q == (a["id"] or "") or q in _fold(a["nombre"] or "")]
        if not sel:
            raise UsageError(f"ningún área coincide con {area!r}", hint="`areas` las lista",
                             extra={"areas": [a["nombre"] for a in data["areas"]]})
    words = _fold(buscar).split() if buscar else []
    hits = [t | {"area": a["nombre"]} for a in sel for t in a["tramites"]
            if all(w in _fold(t["nombre"] + " " + (a["nombre"] or "")) for w in words)]
    seen, uniq = set(), []
    for t in hits:
        key = t["url"]
        if key not in seen:
            seen.add(key)
            uniq.append(t)
    return {"total": len(uniq), "count": min(len(uniq), limit), "buscar": buscar, "tramites": uniq[:max(0, limit)],
            "desde_cache": data["desde_cache"], "web": CATALOGO_URL}


def _field(page: str, name: str) -> str | None:
    """El contenido (sin la etiqueta) del campo Drupal `field-name-<name>`."""
    found = blocks(page, "div", f"field-name-{name}")
    if not found:
        return None
    inner = re.sub(r'<div class="field-label"[^>]*>.*?</div>', "", found[0], count=1, flags=re.S)
    return inner


def tramite_url(ref: str) -> str:
    r = ref.strip()
    if r.isdigit():
        return f"{WEB}/es/node/{r}"
    if r.startswith("http"):
        host = urlsplit(r).hostname or ""
        if not (host == "alicante.es" or host.endswith(".alicante.es")):
            raise UsageError("solo se aceptan fichas de alicante.es")
        return r
    if re.fullmatch(r"[a-z0-9-]+", r):
        return f"{WEB}/es/tramites/{r}"
    raise UsageError(f"no entiendo el trámite {ref!r}", hint="usa el id numérico de `tramites`, el slug o la URL")


def parse_tramite(page: str, url: str) -> dict:
    title = re.search(r'<h1[^>]*id="page-title"[^>]*>(.*?)</h1>', page, re.S) or re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
    short = re.search(r'<link rel="shortlink" href="([^"]+)"', page)
    desc = _field(page, "field-tramite-descripcion")
    if title is None and desc is None:
        raise ApiShapeError("la página no parece una ficha de trámite de alicante.es")
    online = _field(page, "field-tramite-enlace")
    online_links = [l for l in links(online or "") if l["href"].startswith("http")]
    cert = _field(page, "field-tramite-con-certificado")
    lugares = _field(page, "field-tramite-lugarpresentacion")
    docs = _field(page, "field-vista-info-complementaria")
    rel = _field(page, "field-enlace")
    requiere_cert = None if cert is None else _fold(one_line(cert)).startswith("si")
    out = {
        "id": _node_id(short.group(1)) if short else _node_id(url),
        "nombre": one_line(title.group(1)) if title else None,
        "url": url,
        "descripcion": text(desc) or None,
        "documentacion": text(_field(page, "field-tramite-documentacion")) or None,
        "requiere_certificado_o_clave": requiere_cert,
        "online": online_links[0]["href"] if online_links else None,
        "lugares_presentacion": [l["texto"] for l in links(lugares or "")],
        "documentos": [l for l in links(docs or "") if l["href"].startswith("http")],
        "enlaces_relacionados": [l for l in links(rel or "") if l["href"].startswith("http")],
        "botones": [{"texto": one_line(t), "href": html.unescape(h)} for h, t in
                    re.findall(r'<a[^>]*class="boton"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', desc or "", re.S)],
    }
    if out["online"]:
        clave = "useClave=true" in out["online"] or "bpm.alicante.es" in out["online"] or requiere_cert
        out["autenticacion"] = AuthHandoff(
            url=out["online"], nivel="alto" if clave else "ninguno",
            metodos=["clave", "certificado"] if clave else [], requerida=bool(clave),
            instrucciones="" if clave else "Abre este enlace para hacer el trámite en la web del ayuntamiento; "
                                             "no hace falta identificarse.",
            despues="Cuando termine, la sede le da un justificante de registro; pídeselo si quieres seguir el expediente.",
        ).to_dict()
    return out


def tramite(client: HttpClient, ref: str) -> dict:
    url = tramite_url(ref)
    resp = client.request("GET", url, label="tramite", check=False)
    if resp.status == 404:
        raise UsageError(f"no existe la ficha {url}", status=404)
    if resp.status >= 400:
        client._check(resp)  # noqa: SLF001
    return {"tramite": parse_tramite(resp.text, resp.url or url)}


# --------------------------------------------------------------------------- tablón de edictos (RSS)

def parse_edictos(raw: bytes) -> list[dict]:
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ApiShapeError("el RSS del tablón no es XML válido") from exc
    out = []
    for it in root.iter("item"):
        get = lambda k: (it.findtext(k) or "").strip()  # noqa: E731
        desc = get("description")
        rng = re.search(r"desde el (\d{2}/\d{2}/\d{4}) hasta el (\d{2}/\d{2}/\d{4})", desc)
        org = re.search(r"publicado por:\s*(.+?)\.\s*En per", desc)
        link = get("link")
        pub = get("pubDate")
        try:
            pub_iso = parsedate_to_datetime(pub).date().isoformat() if pub else None
        except (TypeError, ValueError):
            pub_iso = None
        iso = lambda d: datetime.strptime(d, "%d/%m/%Y").date().isoformat()  # noqa: E731
        municipal = "externo=1" not in link
        out.append({"titulo": " ".join(get("title").split()), "publicado": pub_iso,
                    "exposicion_desde": iso(rng.group(1)) if rng else None,
                    "exposicion_hasta": iso(rng.group(2)) if rng else None,
                    "organismo": "Ayuntamiento de Alicante" if municipal else (org.group(1).strip() if org else None),
                    "municipal": municipal, "url": link})
    return out


def edictos(client: HttpClient, *, buscar: str | None = None, origen: str = "todos", limit: int = 20) -> dict:
    resp = client.request("GET", EDICTOS_RSS, label="edictos")
    items = parse_edictos(resp.body)
    if origen == "municipales":
        items = [e for e in items if e["municipal"]]
    elif origen == "otros":
        items = [e for e in items if not e["municipal"]]
    if buscar:
        words = _fold(buscar).split()
        items = [e for e in items if all(w in _fold(e["titulo"] + " " + (e["organismo"] or "")) for w in words)]
    return {"total": len(items), "count": min(len(items), limit), "edictos": items[:max(0, limit)],
            "web": ROOT + "/edictos.php"}


# --------------------------------------------------------------------------- días inhábiles

def parse_inhabiles(page: str) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = {}
    for year, ul in re.findall(r"<h3[^>]*>\s*A[ñn]o\s+(\d{4})\s*</h3>\s*<ul>(.*?)</ul>", page, re.S | re.I):
        days = []
        for d, rest in re.findall(r"<li>\s*<strong>(.*?)</strong>\s*:?\s*(.*?)</li>", ul, re.S):
            m = re.match(r"(\d{1,2}) de (\w+) de (\d{4})", one_line(d).lower())
            if not m or m.group(2) not in MESES:
                continue
            days.append({"fecha": date(int(m.group(3)), MESES[m.group(2)], int(m.group(1))).isoformat(),
                         "motivo": one_line(rest) or None})
        out[int(year)] = days
    if not out:
        raise ApiShapeError("no encuentro el calendario de días inhábiles; la web puede haber cambiado")
    return out


def inhabiles(client: HttpClient, *, anio: int | None = None, fecha: date | None = None) -> dict:
    hit = cache.load(NAMESPACE, "inhabiles-v1", TTL)
    if hit is None:
        hit = {str(k): v for k, v in parse_inhabiles(client.get_text(INHABILES_URL, label="inhabiles")).items()}
        cache.save(NAMESPACE, "inhabiles-v1", hit)
    years = {int(k): v for k, v in hit.items()}
    out: dict = {"nota": "Además de estos días, son inhábiles todos los sábados y domingos.", "web": INHABILES_URL}
    if fecha is not None:
        festivos = {d["fecha"]: d["motivo"] for ys in years.values() for d in ys}
        known = fecha.year in years

        def habil(d: date) -> bool:
            return d.weekday() < 5 and d.isoformat() not in festivos

        nxt = fecha
        while not habil(nxt):
            nxt += timedelta(days=1)
        out |= {"fecha": fecha.isoformat(), "habil": habil(fecha) if known else None,
                "motivo": festivos.get(fecha.isoformat()) or ("fin de semana" if fecha.weekday() >= 5 else None),
                "siguiente_habil": nxt.isoformat() if known else None}
        if not known:
            out["notice"] = f"La sede aún no publica el calendario de {fecha.year}."
        return out
    if anio is not None:
        if anio not in years:
            raise UsageError(f"la sede no publica el calendario de {anio}", extra={"anios": sorted(years)})
        years = {anio: years[anio]}
    out["anios"] = [{"anio": y, "dias": ds} for y, ds in sorted(years.items())]
    return out


# --------------------------------------------------------------------------- carpeta ciudadana y Cl@ve

SECCIONES = {
    "carpeta": {"nombre": "Carpeta Ciudadana", "privada": True, "url": CARPETA_CLAVE,
                "contenido": "Tributos municipales, datos de empadronamiento, multas de tráfico, expedientes y "
                             "registro de entrada y salida."},
    "padron": {"nombre": "Datos de empadronamiento (Carpeta Ciudadana)", "privada": True, "url": CARPETA_CLAVE},
    "tributos": {"nombre": "Tributos y recibos (Carpeta Ciudadana)", "privada": True, "url": CARPETA_CLAVE},
    "multas": {"nombre": "Multas de tráfico (Carpeta Ciudadana)", "privada": True, "url": CARPETA_CLAVE},
    "expedientes": {"nombre": "Expedientes y registro (Carpeta Ciudadana)", "privada": True, "url": CARPETA_CLAVE},
    "oficina-tributaria": {"nombre": "Oficina Virtual Tributaria (SUMA/Gestión Tributaria)", "privada": True,
                           "url": "https://tributos.alicante.es/"},
    "certificado-empadronamiento": {"nombre": "Certificado de empadronamiento (tramitador BPM)", "privada": True,
                                    "url": "https://bpm.alicante.es/OAC/TramitadorExt.jsp?idioma=es&texpcod=ES02&useClave=true"},
    "instancia-general": {"nombre": "Instancia general", "privada": True,
                          "url": WEB + "/es/tramites/instancia-general-del-ayuntamiento-alicante"},
    "catalogo": {"nombre": "Catálogo de servicios", "privada": False, "url": CATALOGO_URL},
    "edictos": {"nombre": "Tablón de edictos", "privada": False, "url": ROOT + "/edictos.php"},
    "inhabiles": {"nombre": "Calendario de días inhábiles", "privada": False, "url": INHABILES_URL},
    "validador": {"nombre": "Validación de documentos (CSV)", "privada": False, "url": ROOT + "/validador.php"},
    "perfil-contratante": {"nombre": "Perfil de contratante", "privada": False, "url": ROOT + "/perfilcontratante.php"},
    "cita-previa": {"nombre": "Cita previa", "privada": False, "url": "https://citaprevia.alicante.es/"},
    "asistente": {"nombre": "Asistente virtual ALI", "privada": False, "url": "https://ali.alicante.es/"},
}


def secciones() -> dict:
    return {"secciones": [{"id": k, **{x: v[x] for x in ("nombre", "privada", "url")}} for k, v in SECCIONES.items()],
            "sede": ROOT}


def acceder(seccion: str) -> dict:
    key = _fold(seccion).replace(" ", "-")
    s = SECCIONES.get(key) or next((v for k, v in SECCIONES.items() if key in k), None)
    if s is None:
        raise UsageError(f"sección desconocida: {seccion!r}", extra={"secciones": list(SECCIONES)})
    out = {"seccion": {"nombre": s["nombre"], "url": s["url"], "privada": s["privada"], "contenido": s.get("contenido")}}
    if s["privada"]:
        out["autenticacion"] = AuthHandoff(
            url=s["url"], nivel="alto", caduca_sesion_segundos=None,
            despues="Cuando haya entrado verá sus datos en la web del ayuntamiento; el asistente no tiene acceso a ellos.",
        ).to_dict()
    return out


CLAVE_ERRORS = {
    "202002": "La pasarela Cl@ve no reconoce el certificado con el que firma la sede (fallo del ayuntamiento).",
    "invalid.sp.domain": "La pasarela Cl@ve no acepta el dominio de la sede (fallo de configuración del ayuntamiento).",
}


def estado_clave(client: HttpClient) -> dict:
    """Pide a la sede la petición SAML de la Carpeta Ciudadana y la entrega a la pasarela Cl@ve como haría el
    navegador; mira si la pasarela muestra la pantalla de elegir método o un error. No identifica a nadie."""
    page = client.get_text(CARPETA_CLAVE, label="clave-peticion")
    form = re.search(r'<form[^>]*action="([^"]+)"', page)
    saml = re.search(r'name="SAMLRequest"\s+value="([^"]+)"', page)
    relay = re.search(r'name="RelayState"\s+value="([^"]*)"', page)
    if not (form and saml):
        raise ApiShapeError("la sede no devolvió el formulario SAML hacia Cl@ve")
    action = html.unescape(form.group(1))
    resp = client.request("POST", action, form={"SAMLRequest": html.unescape(saml.group(1)),
                                                "RelayState": html.unescape(relay.group(1)) if relay else ""},
                          # La pasarela comprueba que la petición venga de la sede (como desde el navegador, que
                          # envía Origin y Referer); sin ellas responde 500 invalid.sp.domain aunque Cl@ve funcione.
                          headers={"Origin": ROOT, "Referer": CARPETA_CLAVE},
                          label="clave-pasarela", check=False)
    flat = " ".join(re.sub(r"<[^>]+>", " ", resp.text).split())
    code = re.search(r"\b(\d{6})\s*-\s*([a-z]+(?:\.[a-z]+)+)", flat)
    named = code or re.search(r"\b([a-z]+(?:\.[a-z]+){2,})\b", flat)
    selector = "Seleccione el método" in flat or "método de identificación" in flat
    ok = resp.status < 400 and (selector or not named) and "Se ha producido un error" not in flat
    out = {"metodo": "clave", "funciona": ok, "pasarela": action, "http_status": resp.status,
           "pantalla_metodos": selector, "codigo_error": code.group(1) if code else None,
           "error": (code.group(2) if code else named.group(1)) if (named and not ok) else None}
    if not ok:
        out["explicacion"] = (CLAVE_ERRORS.get(out["codigo_error"] or "") or CLAVE_ERRORS.get(out["error"] or "")
                              or "La pasarela Cl@ve devolvió un error.")
    return out
