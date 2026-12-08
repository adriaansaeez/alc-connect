"""Sede electrónica TAO "sta" de T-Systems, la que usan Novelda (sede.novelda.es) y Aspe (sede.aspe.es), entre
otros ayuntamientos. Todo lo que es igual en todas las sedes está aquí; cada municipio crea una `Sede` con su URL
y los códigos de página de su portada.

- Catálogo de trámites: la página PTS_CATSERV lleva el catálogo entero como JSON embebido
  (`var dataset_CATSERV = [...]`), así que una sola petición basta; se guarda un día en caché.
- Ficha de un trámite: PTS_CATSERV&DETALLE=<id>. Hay dos maquetaciones: la clásica (tabla
  td.etiquetaAtributo/valorAtributo) y la nueva "sta2" (dt.entry-label/dd.entry-value). Se leen las dos.
- Carpeta ciudadana (padrón, expedientes, notificaciones...): exige Cl@ve o certificado. El CLI no se
  autentica: devuelve el enlace de identificación para que la persona siga en su navegador (ver core/auth.py).
  CarpetaPrivate/Login muestra los dos métodos, Clave2Request va directo a Cl@ve y Certificate al certificado.
"""

import json
import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import urlencode, urljoin

from ..core import cache
from ..core.auth import AuthHandoff
from ..core.errors import ApiShapeError, UsageError
from ..core.http import HttpClient
from .htmlx import label_value_rows, select_options, text

CATALOG_TTL = 24 * 3600
SESSION_SECONDS = 1200  # sessionTimeOut.time en las páginas de la sede

_DATASET = re.compile(r"var\s+dataset_CATSERV\s*=\s*(\[.*?\]);\s*(?:\n|var\s|</script>)", re.S)

_KEYS = {
    "Descripción": "descripcion", "Finalidad": "finalidad", "Quien lo puede Presentar": "quien_puede_presentar",
    "Plazos de Presentación": "plazos", "Presentación": "presentacion", "Organo Gestor": "organo_gestor",
    "Plazo de resolución": "plazo_resolucion", "Efecto del silencio Administrativo": "silencio_administrativo",
    "Recursos": "recursos", "Normativa básica": "normativa", "Pago de tasas": "tasas",
    "Información adicional": "informacion_adicional", "Documentación relacionada": "documentacion_relacionada",
    "Nivel de identificación del solicitante": "nivel_identificacion", "Documentos a Presentar": "documentos",
}

CLAVE_ERRORS = {
    "202002": "La pasarela Cl@ve rechaza la petición SAML de la sede (invalid.connector.samlrequest: firma o certificado "
              "del proveedor no válidos para Cl@ve; suele pasar cuando "
              "el ayuntamiento renueva su sello y no lo da de alta en Cl@ve). Es un problema del ayuntamiento: mientras "
              "dure, entra con certificado digital.",
    "invalid.sp.domain": "La pasarela Cl@ve no reconoce el dominio desde el que llega la petición. Pasa si la "
                         "petición no lleva el Referer de la sede; si se repite desde el navegador, es un problema del "
                         "alta del ayuntamiento en Cl@ve: mientras dure, entra con certificado digital.",
}


def fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def _slug(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", fold(label)).strip("_")


def auth_level(nivel_texto: str | None) -> str:
    """Nivel de identificación de la ficha: «Alto: certificado...», «Substancial: Cl@ve», «Bajo: ...»."""
    t = fold(nivel_texto or "")
    if t.startswith("alto"):
        return "alto"
    if t.startswith(("medio", "substancial", "sustancial")):
        return "medio"
    if t.startswith("bajo"):
        return "bajo"
    return "desconocido"


@dataclass
class Sede:
    """Una sede STA. `secciones` y `publicas`: id -> (PAGE_CODE, descripción)."""

    root: str
    namespace: str
    comando: str
    secciones: dict[str, tuple[str, str]]
    publicas: dict[str, tuple[str, str]]
    nombre: str = ""
    catalog_page: str = "PTS_CATSERV"
    clave_test_page: str = "DATOS_HABITANTE"
    presencial_info: str | None = None

    @property
    def sta(self) -> str:
        return self.root + "/sta/"

    # --- URLs -------------------------------------------------------------------------------------------------
    def public_url(self, page: str, **extra) -> str:
        return self.sta + "CarpetaPublic/doEvent?" + urlencode({"APP_CODE": "STA", "PAGE_CODE": page, **extra})

    def private_urls(self, page: str) -> dict:
        q = urlencode({"APP_CODE": "STA", "PAGE_CODE": page})
        return {"login": f"{self.sta}CarpetaPrivate/Login?{q}", "clave": f"{self.sta}CarpetaPrivate/Clave2Request?{q}",
                "certificado": f"{self.sta}CarpetaPrivate/Certificate?{q}"}

    # --- Catálogo ---------------------------------------------------------------------------------------------
    def parse_catalog(self, page: str) -> tuple[list[dict], list[dict]]:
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
                "url": self.public_url(self.catalog_page, DETALLE=x["dboid"]),
            })
        return items, areas

    def catalog(self, client: HttpClient, *, refresh: bool = False) -> dict:
        if not refresh:
            hit = cache.load(self.namespace, "sede-catalogo", CATALOG_TTL)
            if hit is not None:
                return hit | {"desde_cache": True}
        page = client.get_text(self.public_url(self.catalog_page), label="catalogo")
        items, areas = self.parse_catalog(page)
        result = {"tramites": items, "areas": areas}
        cache.save(self.namespace, "sede-catalogo", result)
        return result | {"desde_cache": False}

    def tramites(self, client: HttpClient, query: str | None = None, *, area: str | None = None, online: bool = False,
                 familia: str | None = None, limit: int = 20, refresh: bool = False) -> dict:
        data = self.catalog(client, refresh=refresh)
        items = data["tramites"]
        area_id = None
        if area:
            fa = fold(area)
            match = [a for a in data["areas"] if fa == fold(a["id"]) or fa in fold(a["nombre"])]
            if not match:
                raise UsageError(f"área desconocida: {area!r}", extra={"areas": data["areas"]})
            area_id = match[0]["id"]
            items = [t for t in items if area_id in t["areas"]]
        if familia:
            ff = fold(familia)
            items = [t for t in items if ff in fold(t.get("familia") or "")]
        if online:
            items = [t for t in items if t["online"]]
        if query:
            words = fold(query).split()

            def score(t: dict) -> int:
                name = fold(t["nombre"] + " " + (t["codigo"] or ""))
                rest = fold((t["descripcion"] or "") + " " + (t.get("familia") or ""))
                if not all(w in name or w in rest for w in words):
                    return -1
                return sum(2 if w in name else 1 for w in words)

            scored = sorted(((score(t), t) for t in items), key=lambda p: -p[0])
            items = [t for s, t in scored if s >= 0]
        total = len(items)
        names = {a["id"]: a["nombre"] for a in data["areas"]}
        out = [t | {"areas": [names.get(a, a) for a in t["areas"]]} for t in items[:limit]]
        return {"query": query, "area": area_id, "count": len(out), "total": total, "tramites": out,
                "desde_cache": data["desde_cache"]}

    def areas(self, client: HttpClient) -> dict:
        data = self.catalog(client)
        familias: dict[str, int] = {}
        for t in data["tramites"]:
            if t.get("familia"):
                familias[t["familia"]] = familias.get(t["familia"], 0) + 1
        return {"count": len(data["areas"]), "areas": data["areas"],
                "familias": [{"nombre": k, "tramites": v} for k, v in sorted(familias.items())]}

    # --- Ficha ------------------------------------------------------------------------------------------------
    def parse_detail(self, page: str) -> dict:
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
                    links.append({"texto": link["texto"], "url": urljoin(self.sta, href)})
        return {"campos": fields, "documentos_descargables": links}

    def tramite(self, client: HttpClient, tramite_id: str) -> dict:
        data = self.catalog(client)
        key = fold(tramite_id)
        summary = next((t for t in data["tramites"] if t["id"] == tramite_id or fold(t["codigo"] or "") == key), None)
        if summary is None:
            raise UsageError(f"no hay ningún trámite con id o código {tramite_id!r}",
                             hint=f"búscalo con `{self.comando} tramites BUSQUEDA`")
        url = self.public_url(self.catalog_page, DETALLE=summary["id"])
        detail = self.parse_detail(client.get_text(url, label="tramite"))
        nivel = detail["campos"].get("nivel_identificacion")
        auth = None
        if summary["online"]:
            auth = AuthHandoff(
                url=url, nivel=auth_level(nivel), caduca_sesion_segundos=SESSION_SECONDS,
                instrucciones=("Abre este enlace, pulsa «Tramitación Online» al final de la página e identifícate con "
                               "Cl@ve o con tu certificado digital. Para firmar puede pedirte AutoFirma o Cl@ve Firma."),
                despues="Cuando termines, la sede te da un justificante de registro; guárdalo.",
            ).to_dict()
        names = {a["id"]: a["nombre"] for a in data["areas"]}
        return summary | {"areas": [names.get(a, a) for a in summary["areas"]], **detail, "autenticacion": auth,
                          "presencial_info": self.presencial_info if summary["presencial"] else None}

    # --- Carpeta ciudadana ------------------------------------------------------------------------------------
    def listado_secciones(self) -> dict:
        priv = [{"id": k, "descripcion": d, "requiere_identificacion": True} for k, (_, d) in self.secciones.items()]
        pub = [{"id": k, "descripcion": d, "requiere_identificacion": False, "url": self.public_url(p)}
               for k, (p, d) in self.publicas.items()]
        return {"privadas": priv, "publicas": pub}

    def acceder(self, seccion: str) -> dict:
        key = fold(seccion).replace(" ", "-")
        if key in self.publicas:
            page, desc = self.publicas[key]
            return {"seccion": key, "descripcion": desc, "url": self.public_url(page), "autenticacion": None}
        if key not in self.secciones:
            raise UsageError(f"sección desconocida: {seccion!r}", extra=self.listado_secciones())
        page, desc = self.secciones[key]
        urls = self.private_urls(page)
        handoff = AuthHandoff(url=urls["clave"], alternativas=[{"metodo": "certificado", "url": urls["certificado"]},
                                                               {"metodo": "elegir", "url": urls["login"]}],
                              caduca_sesion_segundos=SESSION_SECONDS,
                              instrucciones=f"Abre este enlace para entrar en «{desc}» con Cl@ve. Si prefieres tu "
                                            "certificado digital, usa el enlace alternativo.",
                              despues="La sesión de la sede caduca a los 20 minutos sin actividad.")
        return {"seccion": key, "descripcion": desc, "autenticacion": handoff.to_dict()}

    def estado_clave(self, client: HttpClient) -> dict:
        """Comprueba si el acceso con Cl@ve funciona: pide a la sede la petición SAML y la entrega a la pasarela
        Cl@ve, como haría el navegador, y mira si la pasarela muestra la pantalla de elegir método o un error. No
        identifica a nadie ni guarda nada. Manda Referer y Origin de la sede como el navegador: sin ellos la
        pasarela no puede comprobar el dominio del proveedor y contesta «invalid.sp.domain» aunque Cl@ve funcione."""
        urls = self.private_urls(self.clave_test_page)
        page = client.get_text(urls["clave"], label="clave-peticion")
        action = re.search(r'<form[^>]*action="([^"]+)"', page)
        saml = re.search(r'name="SAMLRequest"\s+value="([^"]+)"', page)
        relay = re.search(r'name="RelayState"\s+value="([^"]*)"', page)
        if not (action and saml):
            raise ApiShapeError("la sede no devolvió el formulario SAML hacia Cl@ve")
        resp = client.request("POST", action.group(1),
                              form={"SAMLRequest": saml.group(1), "RelayState": relay.group(1) if relay else ""},
                              headers={"Referer": urls["clave"], "Origin": self.root},
                              label="clave-pasarela", check=False)
        # Sin scripts ni estilos: traen cosas como `div.style.display` que parecen códigos de error.
        visible = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", resp.text)
        flat = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", visible))
        code = re.search(r"\b(\d{6})\s*-\s*([a-z]+(?:\.[a-z]+)+)", flat)
        # Un error sin código numérico sale como «invalid.sp.domain»; solo se busca si la página habla de error,
        # porque la pantalla buena también tiene dominios (clave.gob.es) en el texto.
        named = code or (re.search(r"\b((?:invalid|error|not|untrusted)(?:\.[a-z]+){1,})\b", flat) if "rror" in flat else None)
        ok = resp.status < 400 and not named and "Se ha producido un error" not in flat
        out = {"metodo": "clave", "funciona": ok, "pasarela": action.group(1), "http_status": resp.status,
               "codigo_error": code.group(1) if code else None,
               "error": (code.group(2) if code else named.group(1)) if named else None}
        if not ok:
            out["explicacion"] = (CLAVE_ERRORS.get(out["codigo_error"] or "") or CLAVE_ERRORS.get(out["error"] or "")
                                  or "La pasarela Cl@ve devolvió un error.")
            out["alternativa"] = {"metodo": "certificado", "url": urls["certificado"]}
        return out
