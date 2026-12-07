"""Extracción de HTML con la librería estándar: texto plano y las filas etiqueta/valor de la sede (TAO)."""

import html
import re
from html.parser import HTMLParser

_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"[ \t\r\f\v]+")
_NL = re.compile(r"\n\s*\n+")


def text(fragment: str) -> str:
    """Texto legible de un fragmento HTML: saltos de línea en <br>, <p> y <li>, sin etiquetas ni espacios repetidos."""
    if not fragment:
        return ""
    s = re.sub(r"(?i)<\s*(br|/p|/li|/div|/h\d)\s*/?>", "\n", fragment)
    s = html.unescape(_TAG.sub("", s))
    s = "\n".join(_WS.sub(" ", line).strip() for line in s.splitlines())
    return _NL.sub("\n", s).strip()


class _DetailParser(HTMLParser):
    """Recoge pares (etiqueta, valor, enlaces) de las celdas td.etiquetaAtributo / td.valorAtributo."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows: list[tuple[str, str, list[dict]]] = []
        self._mode: str | None = None  # "label" | "value"
        self._depth = 0
        self._buf: list[str] = []
        self._label = ""
        self._links: list[dict] = []
        self._href: str | None = None
        self._atext: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class") or ""
        if tag == "td" and self._mode is None:
            if "etiquetaAtributo" in cls:
                self._mode, self._depth, self._buf = "label", 1, []
                return
            if "valorAtributo" in cls and self._label:
                self._mode, self._depth, self._buf, self._links = "value", 1, [], []
                return
        if self._mode:
            if tag == "td":
                self._depth += 1
            if tag in ("br", "p", "li", "div", "tr"):
                self._buf.append("\n")
            if tag == "a" and self._mode == "value":
                self._href, self._atext = a.get("href"), []

    def handle_endtag(self, tag):
        if not self._mode:
            return
        if tag == "a" and self._href is not None:
            self._links.append({"texto": " ".join("".join(self._atext).split()), "href": self._href})
            self._href = None
        if tag == "td":
            self._depth -= 1
            if self._depth == 0:
                content = "\n".join(" ".join(l.split()) for l in "".join(self._buf).splitlines())
                content = _NL.sub("\n", content).strip()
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
