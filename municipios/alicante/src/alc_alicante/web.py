"""Web municipal https://www.alicante.es (Drupal 7, sin API JSON): noticias y agenda leídas del HTML de sus
listados, que son los mismos que ve una persona.

- /es/noticias: vista "Noticias" (block_1, ~80 últimas): h2 > a, p.field-content (entradilla) y
  span.fecha_publicacion ("Publicada el 4 Dic 2026"). /rss.xml solo trae 3.
- /es/agenda: nodos `node-agenda` (hoy, semana y mes; se repiten entre bloques) con fecha ISO en el atributo
  `content` de date-display-single o date-display-start/end, y hora en field-agenda-hora-inicio/fin.
"""

import re
import unicodedata
from datetime import date

from alc_connect.core.errors import ApiShapeError
from alc_connect.core.http import HttpClient

from .htmlx import attr, blocks, one_line

WEB = "https://www.alicante.es"
MESES = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8, "sep": 9, "oct": 10,
         "nov": 11, "dic": 12}


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def _fecha_corta(s: str) -> str | None:
    m = re.search(r"(\d{1,2})\s+([A-Za-zé]{3})\w*\s+(\d{4})", s)
    if not m or _fold(m.group(2)) not in MESES:
        return None
    return date(int(m.group(3)), MESES[_fold(m.group(2))], int(m.group(1))).isoformat()


def parse_noticias(page: str) -> list[dict]:
    views = blocks(page, "div", "view-display-id-block_1")
    if not views:
        raise ApiShapeError("no encuentro el listado de noticias; la web puede haber cambiado")
    out = []
    for row in blocks(views[0], "div", "views-row"):
        a = re.search(r'<h2>\s*<a href="([^"]+)"[^>]*>(.*?)</a>', row, re.S)
        if not a:
            continue
        resumen = re.search(r'<p class="field-content">(.*?)</p>', row, re.S)
        fecha = re.search(r'fecha_publicacion">(.*?)</span>', row, re.S)
        href = a.group(1)
        out.append({"titulo": one_line(a.group(2)), "fecha": _fecha_corta(one_line(fecha.group(1))) if fecha else None,
                    "resumen": one_line(resumen.group(1)) if resumen else None,
                    "url": href if href.startswith("http") else WEB + href})
    return out


def noticias(client: HttpClient, *, limit: int = 10, buscar: str | None = None) -> dict:
    items = parse_noticias(client.get_text(WEB + "/es/noticias", label="noticias"))
    if buscar:
        words = _fold(buscar).split()
        items = [n for n in items if all(w in _fold(n["titulo"] + " " + (n["resumen"] or "")) for w in words)]
    return {"total": len(items), "count": min(len(items), limit), "buscar": buscar, "noticias": items[:max(0, limit)],
            "web": WEB + "/es/noticias"}


def _iso_date(content: str | None) -> str | None:
    return content[:10] if content and re.match(r"\d{4}-\d{2}-\d{2}", content) else None


def parse_agenda(page: str) -> list[dict]:
    nodes = blocks(page, "div", "node-agenda")
    if not nodes and "view-agenda" not in page:
        raise ApiShapeError("no encuentro la agenda; la web puede haber cambiado")
    seen, out = set(), []
    for n in nodes:
        about = attr(n[:300], "about")
        if not about or about in seen:
            continue
        seen.add(about)
        title = re.search(r"<h3>\s*<a[^>]*>(.*?)</a>", n, re.S)
        single = re.search(r'<span class="date-display-single"[^>]*content="([^"]+)"', n)
        start = re.search(r'<span class="date-display-start"[^>]*content="([^"]+)"', n)
        end = re.search(r'<span class="date-display-end"[^>]*content="([^"]+)"', n)
        desc = blocks(n, "div", "field-name-field-agenda-descripcion")
        hi = blocks(n, "div", "field-name-field-agenda-hora-inicio")
        hf = blocks(n, "div", "field-name-field-agenda-hora-fin")
        hora = lambda b: (re.search(r"(\d{1,2}[:.]\d{2})", one_line(b[0])) or [None, None])[1] if b else None  # noqa: E731
        inicio = _iso_date(single.group(1) if single else (start.group(1) if start else None))
        out.append({"titulo": one_line(title.group(1)) if title else None, "inicio": inicio,
                    "fin": _iso_date(end.group(1)) if end else inicio,
                    "hora_inicio": hora(hi), "hora_fin": hora(hf),
                    "descripcion": one_line(desc[0])[:400] if desc else None, "url": WEB + about})
    return out


def agenda(client: HttpClient, *, desde: date | None = None, hasta: date | None = None, limit: int = 20,
           buscar: str | None = None) -> dict:
    items = parse_agenda(client.get_text(WEB + "/es/agenda", label="agenda"))
    if desde:
        items = [e for e in items if (e["fin"] or e["inicio"] or "9999") >= desde.isoformat()]
    if hasta:
        items = [e for e in items if (e["inicio"] or "0000") <= hasta.isoformat()]
    if buscar:
        words = _fold(buscar).split()
        items = [e for e in items if all(w in _fold((e["titulo"] or "") + " " + (e["descripcion"] or "")) for w in words)]
    items.sort(key=lambda e: (e["inicio"] or "", e["hora_inicio"] or ""))
    return {"total": len(items), "count": min(len(items), limit), "eventos": items[:max(0, limit)],
            "nota": "La web publica la agenda de hoy, esta semana y este mes.", "web": WEB + "/es/agenda"}
