"""Texto legible a partir de HTML, con la librería estándar."""

import html
import re

_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"[ \t\r\f\v]+")
_NL = re.compile(r"\n\s*\n+")


def text(fragment: str | None) -> str:
    """Texto de un fragmento HTML: saltos de línea en <br>, <p>, <li>, <div> y títulos; sin etiquetas ni espacios
    repetidos."""
    if not fragment:
        return ""
    s = re.sub(r"(?is)<(script|style)\b.*?</\1>", "", fragment)
    s = re.sub(r"(?i)<\s*(br|/p|/li|/div|/h\d|/tr)\s*/?>", "\n", s)
    s = html.unescape(_TAG.sub("", s))
    s = "\n".join(_WS.sub(" ", line).strip() for line in s.splitlines())
    return _NL.sub("\n", s).strip()
