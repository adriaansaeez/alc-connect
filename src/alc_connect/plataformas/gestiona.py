"""Sedes electrónicas de esPublico Gestiona (`https://<municipio>.sedelectronica.es`), comunes a cientos de
ayuntamientos. Es una aplicación Apache Wicket: casi todos los enlaces son `?x=...` opacos y ligados a la sesión,
pero hay rutas estables (montadas) que sirven de entrada:

- `/dossier`: catálogo de trámites completo en una página; cada trámite tiene una ficha estable
  `/catalog/t/<uuid>` y, si se puede presentar por internet, `/catalog/tw/<uuid>` (pide identificarse).
- `/citaprevia`: asistente de cita previa de 4 pasos, sin identificación: servicio → agenda → día y hora → datos.
  Los pasos se avanzan con peticiones Ajax de Wicket (POST con la cabecera `Wicket-Ajax`, que responde con la
  cabecera `Ajax-Location` de la página siguiente) dentro de la misma sesión, así que el cliente necesita cookies
  (`HttpClient(cookies=True)`). Los ids `radioNN` cambian en cada página: los servicios y agendas se reconocen por
  el uuid que la propia web pone en la etiqueta.
- `/micitaprevia`: consultar una cita con el documento de identidad y el número de cita.
- `/board`: tablón de anuncios.
- `/census`, `/expedientes`, `/enotifications`, `/registro`, `/my-data`...: carpeta ciudadana. Sin sesión
  redirigen a la página de identificación, que solo ofrece Cl@ve (SAML a pasarela.clave.gob.es/Proxy2). El CLI
  no se identifica nunca: devuelve la ruta estable para que la persona entre en su navegador.
"""

import html
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from urllib.parse import urljoin

from ..core import cache
from ..core.auth import AuthHandoff
from ..core.errors import ApiShapeError, UsageError
from ..core.htmlx import text
from ..core.http import HttpClient, Response

CATALOG_TTL = 24 * 3600
CITAS_TTL = 6 * 3600
AJAX = {"Wicket-Ajax": "true", "Accept": "text/xml"}

# Carpeta ciudadana (requiere Cl@ve) y páginas públicas, con sus rutas estables.
PRIVADAS = {
    "padron": ("/census", "Padrón de habitantes: tus datos y certificados de empadronamiento y convivencia"),
    "expedientes": ("/expedientes", "Estado de tus expedientes"),
    "notificaciones": ("/enotifications", "Buzón electrónico: notificaciones y comunicaciones"),
    "registros": ("/registro", "Documentos que has presentado en el registro electrónico"),
    "borradores": ("/solicitudes-en-borrador", "Solicitudes que dejaste a medias"),
    "datos-personales": ("/my-data", "Tus datos de contacto y preferencias de aviso"),
    "apoderamientos": ("/attorneypowers", "Tus apoderamientos"),
    "facturas": ("/invoices", "Consulta de facturas presentadas"),
    "portafirmas": ("/signatures", "Documentos pendientes de tu firma"),
}
PUBLICAS = {
    "inicio": ("/info", "Portada de la sede electrónica"),
    "tramites": ("/dossier", "Catálogo de trámites"),
    "cita-previa": ("/citaprevia", "Pedir cita previa"),
    "mi-cita": ("/micitaprevia", "Consultar una cita previa (documento y número de cita)"),
    "tablon": ("/board", "Tablón de anuncios"),
    "transparencia": ("/transparency", "Portal de transparencia"),
    "validar-documento": ("/document-validation", "Validar un documento con su CSV"),
    "empleados": ("/employees", "Empleados y cargos públicos"),
    "organos": ("/collegiate-organs", "Órganos colegiados"),
    "factura-electronica": ("/e-invoice", "Factura electrónica (FACe)"),
    "calendario": ("/calendar", "Calendario de días inhábiles y cómputo de plazos"),
    "denuncias": ("/complaints-channel", "Canal interno de denuncias"),
}

CLAVE_INSTRUCCIONES = ("Abre este enlace en tu móvil o tu ordenador y pulsa «Acceso con sistema Cl@ve». Dentro de "
                       "Cl@ve puedes usar Cl@ve PIN, Cl@ve Móvil, Cl@ve permanente o tu certificado digital / DNIe. "
                       "El asistente no ve tus credenciales.")


def fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", (s or "").lower())
    return " ".join("".join(c for c in s if not unicodedata.combining(c)).split())


def _unamp(s: str) -> str:
    return s.replace("&amp;", "&")


_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_DATE = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")


def _iso(ddmmyyyy: str) -> str | None:
    m = _DATE.match(ddmmyyyy.strip())
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None


def best_match(items: list[dict], query: str, key: str = "nombre") -> list[dict]:
    """Los elementos cuyo nombre contiene todas las palabras de `query` (sin acentos); un nombre idéntico gana."""
    q = fold(query)
    exact = [i for i in items if fold(i[key]) == q or i.get("id") == query]
    if exact:
        return exact
    words = q.split()
    return [i for i in items if all(w in fold(i[key]) for w in words)]


def search(items: list[dict], query: str, key: str = "nombre") -> list[dict]:
    """Todos los elementos que contienen las palabras de `query`; primero el nombre idéntico y luego los más cortos."""
    q = fold(query)
    words = q.split()
    found = [i for i in items if all(w in fold(i[key]) for w in words)]
    return sorted(found, key=lambda i: (fold(i[key]) != q, len(i[key])))


# --- catálogo ------------------------------------------------------------------------------------------------------

_ITEM = re.compile(r'<li class="c-items-list__item">(.*?)</li>', re.S)
_ITEM_LINK = re.compile(r'href="[^"]*/catalog/t/([0-9a-f-]{36})"[^>]*>(.*?)</a>', re.S)
_PILL = re.compile(r'<span[^>]*class="pill ([^"]*)"[^>]*>(.*?)</span>', re.S)


def parse_catalog(page: str) -> list[dict]:
    items = []
    for block in _ITEM.findall(page):
        m = _ITEM_LINK.search(block)
        if not m:
            continue
        pills = [text(t) for _, t in _PILL.findall(block)]
        estado = pills[0] if pills else None
        items.append({"id": m.group(1), "nombre": text(m.group(2)), "estado": estado,
                      "online": bool(estado and "electr" in fold(estado)),
                      "plazo_cerrado": bool(estado and "finalizado" in fold(estado))})
    if not items:
        raise ApiShapeError("no encuentro trámites en el catálogo de la sede (/dossier)")
    return items


_H2 = re.compile(r'<h2 class="c-h3">\s*(.*?)\s*</h2>', re.S)
_CARD = re.compile(r'<div class="c-card c-card-document">(.*?)(?=<div class="c-card c-card-document">|$)', re.S)


def _section_key(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", fold(title)).strip("_")


def _documents(fragment: str) -> list[dict]:
    docs = []
    for card in _CARD.findall(fragment):
        name = re.search(r"<strong>(.*?)</strong>", card, re.S)
        if not name:
            continue
        pills = [text(t) for _, t in _PILL.findall(card)]
        details = re.search(r'<div class="c-card-document__details">(.*?)(?:<span style="margin-right|</div>)', card, re.S)
        paras = [text(p) for p in re.findall(r"<p>(.*?)</p>", details.group(1) if details else "", re.S)]
        validez = next((p.split(":", 1)[1].strip() for p in paras if p.startswith("Requisito de Validez")), None)
        desc = next((p for p in paras if not p.startswith("Requisito de Validez")), None)
        docs.append({"nombre": text(name.group(1)), "obligatorio": "Obligatorio" in pills,
                     "segun_el_caso": any("según el caso" in p for p in pills), "descripcion": desc or None,
                     "validez": validez, "tiene_modelo": "Descargar modelo" in card})
    return docs


def parse_detail(page: str) -> dict:
    h1 = re.search(r'<h1[^>]*class="c-h1"[^>]*>(.*?)</h1>', page, re.S)
    if not h1:
        raise ApiShapeError("la ficha del trámite no tiene el formato esperado")
    sia = re.search(r"Código SIA:\s*<span>([^<]*)</span>", page)
    end = page.find("<footer")
    body = page[h1.end(): end if end > 0 else len(page)]
    parts = _H2.split(body)  # [antes, título1, contenido1, título2, contenido2...]
    campos: dict = {}
    documentos: list[dict] = []
    normativa: list[dict] = []
    for title, content in zip(parts[1::2], parts[2::2]):
        t = text(title)
        key = _section_key(t)
        if key.startswith("documentacion"):
            for d in _documents(content):
                d["tipo"] = "obligatoria" if "obligatoria" in key else "opcional" if "opcional" in key else key
                documentos.append(d)
            continue
        if key == "normativa_aplicable":
            for href, name, rest in re.findall(r'<a[^>]*href="([^"]*)"[^>]*>(.*?)</a>(.*?)</li>', content, re.S):
                normativa.append({"norma": text(name), "articulos": text(rest).strip("() ") or None, "url": href or None})
            continue
        campos[key] = text(content) or None
    return {"nombre": text(h1.group(1)), "codigo_sia": (sia.group(1).strip() or None) if sia else None,
            "tramitacion_electronica": "/catalog/tw/" in page, "campos": campos, "documentos": documentos,
            "normativa": normativa}


# --- cita previa ---------------------------------------------------------------------------------------------------

_RADIO = re.compile(r'<input name="(?P<name>\w+)" id="\w+" type="radio"[^>]*value="(?P<value>[^"]+)"[^>]*>\s*'
                    r'<label[^>]*class="(?P<cls>[^"]*)"[^>]*>(?P<label>.*?)</label>\s*'
                    r'(?:<span class="text-neutral-base">(?P<info>.*?)</span>)?', re.S)


def parse_radios(page: str, name: str) -> list[dict]:
    """Las opciones de un paso del asistente: valor del radio, uuid estable, nombre y, en las agendas, horario,
    primer día disponible, medio de atención y observaciones."""
    out = []
    for m in _RADIO.finditer(page):
        if m.group("name") != name:
            continue
        cls = html.unescape(m.group("cls"))
        uid = re.search(r";id=([0-9a-f-]{36});", cls)
        obs = re.search(r'i18nObservations=\{"es_ES":"(.*?)"\};', cls, re.S)
        item = {"radio": m.group("value"), "id": uid.group(1) if uid else None, "nombre": text(m.group("label"))}
        if obs:
            try:
                item["observaciones"] = json.loads(f'"{obs.group(1)}"')
            except ValueError:
                item["observaciones"] = obs.group(1)
        if m.group("info"):
            for part in (p.strip() for p in text(m.group("info")).split("|")):
                low = fold(part)
                if low.startswith("horario"):
                    item["horario"] = part.split(":", 1)[1].strip()
                elif low.startswith("primer dia disponible"):
                    # Lo que dice la ficha de la agenda, no el calendario: puede ser un día ya lleno.
                    item["primer_dia_publicado"] = _iso(part.split(":", 1)[1])
                elif part:
                    item.setdefault("medios", []).append(part)
        out.append(item)
    return out


def _form(page: str, button: str = "next") -> dict:
    """El formulario Wicket que envía el botón `button` (next, send, access...): acción, campo oculto, URLs de sus
    botones y su HTML."""
    subs = re.findall(r"wicketSubmitFormById\('(\w+)', '([^']+)', '([^']+)'", page)
    fid = next((f for f, _, b in subs if b == button or b.endswith(":" + button)), None)
    if fid is None:
        raise ApiShapeError(f"no encuentro el botón «{button}» en el asistente de la sede")
    m = re.search(rf'<form action="([^"]+)" id="{fid}" method="post"><div class="hide"><input type="hidden" '
                  r'name="(\w+)"', page)
    if not m:
        raise ApiShapeError("no encuentro el formulario del asistente de la sede")
    end = page.find("</form>", m.end())
    buttons = {b: _unamp(u) for f, u, b in subs if f == fid}
    return {"action": _unamp(m.group(1)), "id": fid, "hidden": m.group(2), "buttons": buttons,
            "html": page[m.start(): end if end > 0 else len(page)]}


def form_fields(page: str) -> list[tuple[str, str, dict]]:
    """(nombre, valor por defecto, atributos) de los campos del formulario de datos (inputs, selects, textareas)."""
    fields: list[tuple[str, str, dict]] = []
    for tag in re.findall(r"<input\b[^>]*>", page):
        a = dict(re.findall(r'(\w[\w-]*)="([^"]*)"', tag))
        if "name" in a and a.get("type", "text") in ("text", "hidden", "email", "tel"):
            fields.append((a["name"], html.unescape(a.get("value", "")), a))
    for attrs, body in re.findall(r"<select\b([^>]*)>(.*?)</select>", page, re.S):
        a = dict(re.findall(r'(\w[\w-]*)="([^"]*)"', attrs))
        opts = re.findall(r'<option([^>]*)value="([^"]*)"', body)
        sel = next((v for o, v in opts if "selected" in o), opts[0][1] if opts else "")
        if "name" in a:
            fields.append((a["name"], sel, a | {"options": [v for _, v in opts]}))
    for attrs, body in re.findall(r"<textarea\b([^>]*)>(.*?)</textarea>", page, re.S):
        a = dict(re.findall(r'(\w[\w-]*)="([^"]*)"', attrs))
        if "name" in a:
            fields.append((a["name"], html.unescape(body), a))
    return fields


@dataclass
class Step:
    url: str
    page: str


def _ajax_components(xml: str) -> str:
    return "\n".join(re.findall(r"<component[^>]*><!\[CDATA\[(.*?)\]\]></component>", xml, re.S))


def _feedback(page: str) -> str | None:
    msgs = re.findall(r'<li class="feedbackPanel(?:ERROR|WARNING)"[^>]*>(.*?)</li>', page, re.S)
    msgs += re.findall(r'class="[^"]*(?:c-alert|errorMessage|feedbackPanelERROR)[^"]*"[^>]*>(.*?)</', page, re.S)
    out = [text(m) for m in msgs if text(m)]
    return " ".join(dict.fromkeys(out)) or None


@dataclass
class Gestiona:
    """Una sede Gestiona. `client` debe guardar cookies (HttpClient(cookies=True)) para la cita previa."""

    client: HttpClient
    base: str
    namespace: str
    comando: str = "alc"

    def url(self, path: str) -> str:
        return self.base.rstrip("/") + path

    # --- trámites -----------------------------------------------------------------------------------------------

    def catalogo(self, *, refresh: bool = False) -> dict:
        if not refresh:
            hit = cache.load(self.namespace, "gestiona-catalogo", CATALOG_TTL)
            if hit is not None:
                return hit | {"desde_cache": True}
        items = parse_catalog(self.client.get_text(self.url("/dossier"), label="catalogo"))
        for i in items:
            i["url"] = self.url(f"/catalog/t/{i['id']}")
        data = {"tramites": items}
        cache.save(self.namespace, "gestiona-catalogo", data)
        return data | {"desde_cache": False}

    def tramites(self, query: str | None = None, *, online: bool = False, limit: int = 20,
                 refresh: bool = False) -> dict:
        data = self.catalogo(refresh=refresh)
        items = data["tramites"]
        if online:
            items = [t for t in items if t["online"]]
        if query:
            items = search(items, query)
        return {"query": query, "count": len(items[:limit]), "total": len(items), "tramites": items[:limit],
                "desde_cache": data["desde_cache"]}

    def tramite(self, ref: str) -> dict:
        ref = ref.strip()
        if _UUID.match(ref):
            summary = next((t for t in self.catalogo()["tramites"] if t["id"] == ref), {"id": ref})
        else:
            found = best_match(self.catalogo()["tramites"], ref)
            if not found:
                raise UsageError(f"no hay ningún trámite que coincida con {ref!r}",
                                 hint=f"búscalo con `{self.comando} tramites PALABRAS`")
            if len(found) > 1:
                raise UsageError(f"{len(found)} trámites coinciden con {ref!r}; elige uno por su id",
                                 extra={"tramites": [{"id": t["id"], "nombre": t["nombre"]} for t in found[:15]]})
            summary = found[0]
        url = self.url(f"/catalog/t/{summary['id']}")
        detail = parse_detail(self.client.get_text(url, label="tramite"))
        auth = None
        if detail["tramitacion_electronica"]:
            auth = AuthHandoff(url=self.url(f"/catalog/tw/{summary['id']}"), metodos=["clave"],
                               instrucciones=CLAVE_INSTRUCCIONES,
                               despues="Rellena la solicitud, adjunta los documentos y fírmala. Al registrarla la sede "
                                       "te da un justificante; guárdalo.").to_dict()
        return {"id": summary["id"], "estado": summary.get("estado"), "online": detail["tramitacion_electronica"],
                **detail, "url": url, "autenticacion": auth}

    # --- cita previa --------------------------------------------------------------------------------------------

    def _get(self, url: str, label: str) -> Step:
        resp = self.client.request("GET", url, label=label)
        return Step(resp.url or url, resp.text)

    def _submit(self, step: Step, button: str, values: dict, label: str, *, retry: bool = True) -> Step:
        """Envía el formulario del paso con el botón `button` como lo hace Wicket por Ajax y abre la página a la
        que redirige (cabecera Ajax-Location)."""
        form = _form(step.page, button)
        button = next(b for b in form["buttons"] if b == button or b.endswith(":" + button))
        body = {form["hidden"]: "", **values, button: "1"}
        resp: Response = self.client.request("POST", urljoin(step.url, form["buttons"][button]), form=body,
                                             headers=AJAX, label=label, retry=retry)
        loc = resp.headers.get("ajax-location")
        if not loc:
            msg = _feedback(_ajax_components(resp.text) or resp.text)
            raise UsageError(f"la sede no aceptó el paso: {msg}" if msg else "la sede no aceptó el paso del asistente",
                             status=resp.status)
        return self._get(urljoin(step.url, loc), label)

    def _ajax_get(self, step: Step, href: str, label: str) -> str:
        return _ajax_components(self.client.request("GET", urljoin(step.url, _unamp(href)), headers=AJAX,
                                                    label=label).text)

    def _start(self) -> Step:
        return self._get(self.url("/citaprevia"), "citaprevia")

    def _pick(self, step: Step, name: str, uid: str, label: str) -> Step:
        radios = parse_radios(step.page, name)
        r = next((x for x in radios if x["id"] == uid), None)
        if r is None:
            raise ApiShapeError("la opción elegida ya no aparece en la cita previa; prueba con --refrescar")
        return self._submit(step, "next", {name: r["radio"]}, label)

    def servicios(self, *, refresh: bool = False) -> dict:
        if not refresh:
            hit = cache.load(self.namespace, "gestiona-citas", CITAS_TTL)
            if hit is not None:
                return hit | {"desde_cache": True}
        first = self._start()
        servicios = parse_radios(first.page, "appointmentAttention")
        if not servicios and "appointmentAttention" not in first.page:
            raise ApiShapeError("no encuentro los servicios de la cita previa")
        out = []
        for s in servicios:
            step = self._submit(self._start(), "next", {"appointmentAttention": s["radio"]}, "citaprevia-agendas")
            agendas = [{k: v for k, v in a.items() if k != "radio"} for a in parse_radios(step.page, "appointmentDiary")]
            out.append({"id": s["id"], "nombre": s["nombre"], "agendas": agendas})
        data = {"servicios": out, "nota": "primer_dia_publicado es lo que anuncia la agenda, no el calendario real: "
                                          "los días con hueco de verdad salen de `citas dias` o `citas proxima`.",
                "consultado": datetime.now().astimezone().isoformat(timespec="seconds")}
        cache.save(self.namespace, "gestiona-citas", data)
        return data | {"desde_cache": False}

    def agenda(self, query: str, *, servicio: str | None = None) -> tuple[dict, dict]:
        """(servicio, agenda) por id o parte del nombre de la agenda (o del servicio, si solo tiene una)."""
        data = self.servicios()
        servicios = data["servicios"]
        if servicio:
            servicios = best_match(servicios, servicio) or []
            if not servicios:
                raise UsageError(f"servicio desconocido: {servicio!r}", extra={"servicios": self._resumen(data)})
        pairs = [(s, a) for s in servicios for a in s["agendas"]]
        flat = [{"id": a["id"], "nombre": a["nombre"], "_p": (s, a)} for s, a in pairs]
        found = best_match(flat, query)
        if not found:  # el nombre del servicio vale si tiene una sola agenda
            by_service = [s for s in best_match(servicios, query) if len(s["agendas"]) == 1]
            found = [{"_p": (s, s["agendas"][0]), "id": s["agendas"][0]["id"], "nombre": s["agendas"][0]["nombre"]}
                     for s in by_service]
        if not found:
            raise UsageError(f"no hay ninguna agenda de cita previa que coincida con {query!r}",
                             hint=f"mira las agendas con `{self.comando} citas servicios`",
                             extra={"servicios": self._resumen(data)})
        if len(found) > 1:
            raise UsageError(f"{len(found)} agendas coinciden con {query!r}; afina el nombre o usa su id",
                             extra={"agendas": [{"id": f["id"], "nombre": f["nombre"], "servicio": f["_p"][0]["nombre"]}
                                                for f in found]})
        return found[0]["_p"]

    @staticmethod
    def _resumen(data: dict) -> list[dict]:
        return [{"servicio": s["nombre"], "agendas": [{"id": a["id"], "nombre": a["nombre"]} for a in s["agendas"]]}
                for s in data["servicios"]]

    def _open(self, servicio: dict, agenda: dict) -> Step:
        step = self._pick(self._start(), "appointmentAttention", servicio["id"], "citaprevia-servicio")
        return self._pick(step, "appointmentDiary", agenda["id"], "citaprevia-agenda")

    @staticmethod
    def _dates(step: Step) -> list[dict]:
        out = []
        for href, d, dow in re.findall(r"wicketAjaxGet\('([^']+)'[^>]*>(\d{2}/\d{2}/\d{4})\s*-\s*([^<]*)</a>", step.page):
            out.append({"fecha": _iso(d), "dia_semana": dow.strip().lower(), "_href": href})
        return out

    @staticmethod
    def _hours(fragment: str) -> list[dict]:
        return [{"hora": h, "_href": href}
                for href, h in re.findall(r"wicketAjaxGet\('([^']+)'[^>]*>\s*(\d{1,2}:\d{2})\s*</a>", fragment)]

    @staticmethod
    def _agenda_out(servicio: dict, agenda: dict) -> dict:
        return {"servicio": servicio["nombre"], "agenda": {k: agenda.get(k) for k in ("id", "nombre", "horario", "medios")}}

    def dias(self, query: str, *, servicio: str | None = None) -> dict:
        s, a = self.agenda(query, servicio=servicio)
        dates = self._dates(self._open(s, a))
        return self._agenda_out(s, a) | {"count": len(dates), "dias_libres": [d["fecha"] for d in dates],
                                         "dias": [{k: v for k, v in d.items() if k != "_href"} for d in dates]}

    def horas(self, query: str, fecha: date, *, servicio: str | None = None) -> dict:
        s, a = self.agenda(query, servicio=servicio)
        step = self._open(s, a)
        dates = self._dates(step)
        d = next((x for x in dates if x["fecha"] == fecha.isoformat()), None)
        base = self._agenda_out(s, a) | {"fecha": fecha.isoformat()}
        if d is None:
            return base | {"count": 0, "horas": [], "motivo": "ese día no tiene huecos libres",
                           "dias_libres": [x["fecha"] for x in dates]}
        hours = self._hours(self._ajax_get(step, d["_href"], "citaprevia-horas"))
        return base | {"count": len(hours), "horas": [h["hora"] for h in hours]}

    def proxima(self, query: str, *, servicio: str | None = None) -> dict:
        s, a = self.agenda(query, servicio=servicio)
        step = self._open(s, a)
        dates = self._dates(step)
        base = self._agenda_out(s, a)
        for d in dates[:3]:  # un día listado puede haberse llenado entretanto
            hours = self._hours(self._ajax_get(step, d["_href"], "citaprevia-horas"))
            if hours:
                return base | {"fecha": d["fecha"], "dia_semana": d["dia_semana"], "count": len(hours),
                               "horas": [h["hora"] for h in hours],
                               "otros_dias_libres": [x["fecha"] for x in dates if x["fecha"] != d["fecha"]]}
        return base | {"fecha": None, "count": 0, "horas": [],
                       "motivo": "no hay huecos libres en el calendario de esta agenda ahora mismo"}

    def reservar(self, query: str, fecha: date, hora: str, persona: dict, *, confirmar: bool = False,
                 servicio: str | None = None) -> dict:
        """Llega hasta el paso 4 (datos personales) con el día y la hora elegidos. Sin `confirmar` se para ahí y
        devuelve lo que la sede ha aceptado; con `confirmar` pulsa «Confirmar y reservar cita»."""
        hora = hora.strip().zfill(5)
        s, a = self.agenda(query, servicio=servicio)
        step = self._open(s, a)
        d = next((x for x in self._dates(step) if x["fecha"] == fecha.isoformat()), None)
        if d is None:
            raise UsageError(f"el {fecha.isoformat()} no tiene huecos en esta agenda",
                             hint=f"mira los días con `{self.comando} citas dias`")
        hours = self._hours(self._ajax_get(step, d["_href"], "citaprevia-horas"))
        h = next((x for x in hours if x["hora"].zfill(5) == hora), None)
        if h is None:
            raise UsageError(f"la hora {hora} no está libre ese día", extra={"horas": [x["hora"] for x in hours]})
        self._ajax_get(step, h["_href"], "citaprevia-hora")
        datos = self._submit(step, "next", {}, "citaprevia-datos")
        dform = _form(datos.page, "send")
        fields = form_fields(dform["html"])
        defaults = {n: v for n, v, attrs in fields if "disabled" not in attrs and n != dform["hidden"]}
        values = dict(defaults)
        nombre_campo = {k: next((n for n in defaults if n.endswith(k)), None) for k in
                        ("solicitorData.nif", "solicitorData.name", "solicitorData.firstSurname",
                         "solicitorData.secondSurname", "solicitorData.email", "solicitorData.mobile", "subject",
                         "solicitorData.personType", "nifType:nifType", "nifType:nifCountry")}
        want = {"solicitorData.nif": persona["nif"].upper().replace(" ", "").replace("-", ""),
                "solicitorData.name": persona["nombre"], "solicitorData.firstSurname": persona["apellido1"],
                "solicitorData.secondSurname": persona.get("apellido2") or "",
                "solicitorData.email": persona.get("email") or "", "solicitorData.mobile": persona.get("movil") or "",
                "subject": persona.get("asunto") or a["nombre"], "solicitorData.personType": "0",
                "nifType:nifType": "0", "nifType:nifCountry": "ESP"}
        missing = [k for k in ("solicitorData.nif", "solicitorData.name", "solicitorData.firstSurname") if not nombre_campo[k]]
        if missing:
            raise ApiShapeError("el formulario de datos de la cita previa ha cambiado", extra={"faltan": missing})
        for k, v in want.items():
            if nombre_campo[k]:
                values[nombre_campo[k]] = v
        shown = {n: v for n, v, _ in fields}
        resumen = {"servicio": shown.get("attention") or s["nombre"], "agenda": shown.get("diary") or a["nombre"],
                   "fecha_hora": shown.get("date"), "observaciones": shown.get("observations")}
        if not confirmar:
            return {"enviado": False, "simulacion": True, "aceptado_por_la_sede": resumen,
                    "datos": {"nif": want["solicitorData.nif"], "nombre": persona["nombre"],
                              "apellidos": " ".join(x for x in (persona["apellido1"], persona.get("apellido2")) if x),
                              "email": persona.get("email"), "movil": persona.get("movil"), "asunto": want["subject"]},
                    "siguiente": "Repite el comando con --confirmar para reservar de verdad."}
        done = self._submit(datos, "send", values, "citaprevia-reservar", retry=False)
        content = _content(done.page)
        numero = re.search(r"(?:n[úu]mero|c[óo]digo|localizador)[^:\n]{0,30}:\s*([A-Z0-9-]{3,})", content, re.I)
        return {"enviado": True, "cita": resumen, "numero_cita": numero.group(1) if numero else None,
                "respuesta": content[:1500],
                "aviso": "Guarda el número de cita: con él y tu documento puedes consultarla en "
                         f"`{self.comando} citas consultar` o en {self.url('/micitaprevia')}."}

    def consultar(self, nif: str, numero: str) -> dict:
        step = self._get(self.url("/micitaprevia"), "micitaprevia")
        if 'name="number"' not in step.page:
            raise ApiShapeError("no encuentro el formulario de consulta de citas (/micitaprevia)")
        done = self._submit(step, "access", {"nif": nif.upper().strip(), "number": numero.strip()}, "micitaprevia-acceso")
        return {"respuesta": _content(done.page)[:3000], "url": self.url("/micitaprevia")}

    # --- tablón, secciones y Cl@ve ------------------------------------------------------------------------------

    def tablon(self, *, limit: int = 20, buscar: str | None = None) -> dict:
        page = self.client.get_text(self.url("/board"), label="tablon")
        rows = []
        for tr in re.findall(r"<tr>\s*(<td class=\"class_name\".*?)</tr>", page, re.S):
            cells = {k: v for k, v in re.findall(r'<td class="class_(\w+)"[^>]*>(.*?)</td>', tr, re.S)}
            link = re.search(r'href="([^"]*preview-document/[^"]+)"', cells.get("name", ""))
            fecha = text(cells.get("dateFrom", ""))
            rows.append({"documento": text(cells.get("name", "")), "descripcion": text(cells.get("description", "")) or None,
                         "expediente": text(cells.get("folderCode", "")) or None,
                         "procedimiento": text(cells.get("folderName", "")) or None,
                         "categoria": text(cells.get("boardCategory", "")) or None,
                         "fecha_publicacion": _iso(fecha) or fecha or None,
                         "url": urljoin(self.base + "/", link.group(1)) if link else None})
        if not rows and "AdvertisementBoardListPanel" not in page:
            raise ApiShapeError("no encuentro la tabla del tablón de anuncios")
        if buscar:
            words = fold(buscar).split()
            rows = [r for r in rows if all(w in fold(" ".join(str(v) for v in r.values() if v)) for w in words)]
        return {"count": len(rows[:limit]), "total_en_portada": len(rows), "anuncios": rows[:limit],
                "url": self.url("/board")}

    def secciones(self) -> dict:
        return {"privadas": [{"id": k, "descripcion": d, "requiere_identificacion": True, "url": self.url(p)}
                             for k, (p, d) in PRIVADAS.items()],
                "publicas": [{"id": k, "descripcion": d, "requiere_identificacion": False, "url": self.url(p)}
                             for k, (p, d) in PUBLICAS.items()]}

    def acceder(self, seccion: str) -> dict:
        key = fold(seccion).replace(" ", "-")
        alias = {"empadronamiento": "padron", "certificado-empadronamiento": "padron", "buzon": "notificaciones",
                 "carpeta": "expedientes", "cita": "cita-previa", "citaprevia": "cita-previa", "mis-datos": "datos-personales"}
        key = alias.get(key, key)
        if key in PUBLICAS:
            path, desc = PUBLICAS[key]
            return {"seccion": key, "descripcion": desc, "url": self.url(path), "autenticacion": None}
        if key not in PRIVADAS:
            raise UsageError(f"sección desconocida: {seccion!r}", extra=self.secciones())
        path, desc = PRIVADAS[key]
        handoff = AuthHandoff(url=self.url(path), metodos=["clave"],
                              instrucciones=f"Abre este enlace para entrar en «{desc}». {CLAVE_INSTRUCCIONES}",
                              despues="Al volver de Cl@ve la sede te deja directamente en esa sección.")
        return {"seccion": key, "descripcion": desc, "autenticacion": handoff.to_dict()}

    def estado_clave(self) -> dict:
        """¿Funciona ahora el acceso con Cl@ve? Pide la página de identificación, entrega la petición SAML a la
        pasarela como haría el navegador y mira si responde con la pantalla de elegir método o con un error. No
        identifica a nadie."""
        page = self.client.get_text(self.url("/census"), label="clave-peticion")
        form = re.search(r'<form name="claveForm" action="([^"]+)"', page)
        saml = re.search(r"name='SAMLRequest' value='([^']+)'", page) or re.search(r'name="SAMLRequest" value="([^"]+)"', page)
        relay = re.search(r"name='RelayState' value='([^']*)'", page) or re.search(r'name="RelayState" value="([^"]*)"', page)
        if not (form and saml):
            raise ApiShapeError("la sede no devolvió el formulario de Cl@ve en la página de identificación")
        resp = self.client.request("POST", form.group(1), form={"SAMLRequest": saml.group(1),
                                                                 "RelayState": relay.group(1) if relay else ""},
                                   headers={"Origin": self.base.rstrip("/"), "Referer": self.url("/census")},
                                   label="clave-pasarela", check=False)
        flat = clave_text(resp.text)
        code = re.search(r"\b(\d{6})\s*-\s*([a-z]+(?:\.[a-z]+)+)", flat)
        named = code or re.search(r"\b((?:invalid|error|not)\.[a-z]+(?:\.[a-z]+)*)\b", flat)
        ok = resp.status < 400 and not named and "Se ha producido un error" not in flat
        out = {"metodo": "clave", "funciona": ok, "pasarela": form.group(1), "http_status": resp.status,
               "codigo_error": code.group(1) if code else None,
               "error": (code.group(2) if code else named.group(1)) if named else None}
        if not ok:
            out["explicacion"] = ("La pasarela Cl@ve devolvió un error al recibir la petición de la sede. Suele ser un "
                                  "problema del ayuntamiento o de la pasarela; vuelve a probar más tarde o haz el "
                                  "trámite en persona.")
        return out


def clave_text(page: str) -> str:
    """Texto visible de una página de la pasarela Cl@ve (sin scripts ni estilos, que traen cosas como
    `div.style.display` que parecen códigos de error)."""
    page = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", page)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page))


def _content(page: str) -> str:
    start = page.find('<div class="content_int')
    end = page.find("<footer")
    return text(page[start if start >= 0 else 0: end if end > 0 else len(page)])
