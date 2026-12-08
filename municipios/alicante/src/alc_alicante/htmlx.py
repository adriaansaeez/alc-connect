"""Extracción de HTML con la librería estándar: texto plano, atributos y bloques por clase CSS."""

import html
import re

_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"[ \t\r\f\v\xa0]+")
_NL = re.compile(r"\n\s*\n+")


def text(fragment: str | None) -> str:
    """Texto legible de un fragmento HTML: saltos de línea en <br>, <p>, <li> y títulos, sin etiquetas."""
    if not fragment:
        return ""
    s = re.sub(r"(?is)<(script|style)\b.*?</\1>", "", fragment)
    s = re.sub(r"(?i)<\s*(br|/p|/li|/div|/h\d|/tr|/legend)\s*/?>", "\n", s)
    s = re.sub(r"(?i)<li\b[^>]*>", "\n- ", s)
    s = html.unescape(_TAG.sub("", s))
    s = "\n".join(_WS.sub(" ", line).strip() for line in s.splitlines())
    return _NL.sub("\n", s).strip()


def one_line(fragment: str | None) -> str:
    return " ".join(text(fragment).split())


def attr(tag_html: str, name: str) -> str | None:
    m = re.search(rf'\b{re.escape(name)}\s*=\s*"([^"]*)"', tag_html)
    return html.unescape(m.group(1)) if m else None


def blocks(page: str, tag: str, cls: str) -> list[str]:
    """El HTML interior de cada <tag class="... cls ..."> (con etiquetas anidadas del mismo tipo bien contadas)."""
    out = []
    open_re = re.compile(rf'<{tag}\b[^>]*class="(?:[^"]*\s)?{re.escape(cls)}(?:\s[^"]*)?"[^>]*>', re.I)
    tok_re = re.compile(rf"<(/?){tag}\b[^>]*>", re.I)
    pos = 0
    while True:
        m = open_re.search(page, pos)
        if not m:
            break
        depth, i = 1, m.end()
        for t in tok_re.finditer(page, m.end()):
            depth += -1 if t.group(1) else 1
            if depth == 0:
                out.append(page[m.start():t.start()])
                i = t.end()
                break
        else:
            out.append(page[m.start():])
            i = len(page)
        pos = i
    return out


def links(fragment: str) -> list[dict]:
    return [{"texto": one_line(t), "href": html.unescape(h)}
            for h, t in re.findall(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', fragment, re.S | re.I)]
