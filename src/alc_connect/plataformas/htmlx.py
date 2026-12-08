"""Extracción de HTML con la librería estándar: texto plano, opciones de un <select> y las filas etiqueta/valor
de las fichas de trámite (las dos maquetaciones de la sede TAO/T-Systems: tabla td.etiquetaAtributo/valorAtributo
y lista dt.entry-label/dd.entry-value)."""

import html
import re
from html.parser import HTMLParser

_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"[ \t\r\f\v]+")
_NL = re.compile(r"\n\s*\n+")
_BLOCK = ("br", "p", "li", "div", "tr", "dt", "dd")


def text(fragment: str) -> str:
    """Texto legible de un fragmento HTML: saltos de línea en <br>, <p> y <li>, sin etiquetas ni espacios repetidos."""
    if not fragment:
        return ""
    s = re.sub(r"(?i)<\s*(br|/p|/li|/div|/h\d)\s*/?>", "\n", fragment)
    s = html.unescape(_TAG.sub("", s))
    s = "\n".join(_WS.sub(" ", line).strip() for line in s.splitlines())
    return _NL.sub("\n", s).strip()


def _clean(raw: str) -> str:
    content = "\n".join(" ".join(line.split()) for line in raw.splitlines())
    return _NL.sub("\n", content).strip()


class _DetailParser(HTMLParser):
    """Recoge pares (etiqueta, valor, enlaces) de td.etiquetaAtributo + td.valorAtributo o de
    dt.entry-label + dd.entry-value (las listas anidadas dentro del valor se aplanan a líneas)."""

    LABEL = {"td": "etiquetaAtributo", "dt": "entry-label"}
    VALUE = {"td": "valorAtributo", "dd": "entry-value"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows: list[tuple[str, str, list[dict]]] = []
        self._mode: str | None = None  # "label" | "value"
        self._tag = ""
        self._depth = 0
        self._buf: list[str] = []
        self._label = ""
        self._links: list[dict] = []
        self._href: str | None = None
        self._atext: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class") or ""
        if self._mode is None:
            if tag in self.LABEL and self.LABEL[tag] in cls:
                self._mode, self._tag, self._depth, self._buf = "label", tag, 1, []
                return
            if tag in self.VALUE and self.VALUE[tag] in cls and self._label:
                self._mode, self._tag, self._depth, self._buf, self._links = "value", tag, 1, [], []
                return
            return
        if tag == self._tag:
            self._depth += 1
        if tag in _BLOCK:
            self._buf.append("\n")
        if tag == "a" and self._mode == "value":
            self._href, self._atext = a.get("href"), []

    def handle_startendtag(self, tag, attrs):
        if self._mode and tag == "br":
            self._buf.append("\n")

    def handle_endtag(self, tag):
        if not self._mode:
            return
        if tag == "a" and self._href is not None:
            self._links.append({"texto": " ".join("".join(self._atext).split()), "href": self._href})
            self._href = None
        if tag in _BLOCK:
            self._buf.append("\n")
        if tag == self._tag:
            self._depth -= 1
            if self._depth == 0:
                content = _clean("".join(self._buf))
                if self._mode == "label":
                    self._label = content.rstrip(":").strip()
                else:
                    self.rows.append((self._label, content, self._links))
                    self._label = ""
                self._mode = None

    def handle_data(self, data):
        if self._mode:
            self._buf.append(data)
            if self._href is not None:
                self._atext.append(data)


def label_value_rows(page: str) -> list[tuple[str, str, list[dict]]]:
    p = _DetailParser()
    p.feed(page)
    return p.rows


def select_options(page: str, name: str) -> list[tuple[str, str]]:
    """(value, texto) de las opciones de un <select name=...>."""
    m = re.search(rf'<select[^>]*name="{re.escape(name)}"[^>]*>(.*?)</select>', page, re.S | re.I)
    if not m:
        return []
    return [(v, text(t)) for v, t in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>(.*?)</option>', m.group(1), re.S)]
