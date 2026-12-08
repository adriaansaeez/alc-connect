"""Banner para la terminal: rótulo, subtítulo y, debajo, el dibujo de Alicante sin fondo (se ve el de la terminal),
en el azul y blanco de la bandera de Alicante con la Senyera. Solo se muestra a personas: cuando stdout es una
terminal (nunca en una tubería ni para un agente, que siempre reciben JSON). Respeta NO_COLOR y ALC_NO_BANNER."""

import os
import shutil
import sys

from .banner_art import PALETTE, PIXELS

RESET = "\x1b[0m"
BOLD = "\x1b[1m"
DIM = "\x1b[2m"
BLUE = PALETTE["b"]
WHITE = PALETTE["W"]

# Letras de pixel art de 3 líneas (6 píxeles de alto) para el rótulo.
FONT = {
    "A": ["▄▀▀▀▄", "█▀▀▀█", "▀   ▀"],
    "L": ["█    ", "█    ", "▀▀▀▀▀"],
    "C": ["▄▀▀▀▀", "█    ", "▀▄▄▄▄"],
    "O": ["▄▀▀▀▄", "█   █", "▀▄▄▄▀"],
    "N": ["█▄  █", "█ ▀▄█", "▀   ▀"],
    "E": ["█▀▀▀▀", "█▀▀▀ ", "▀▀▀▀▀"],
    "T": ["▀▀█▀▀", "  █  ", "  ▀  "],
    " ": ["  ", "  ", "  "],
}


def wants_banner(stream=None) -> bool:
    stream = stream or sys.stdout
    return stream.isatty() and not os.environ.get("ALC_NO_BANNER") and os.environ.get("TERM") != "dumb"


def color_mode() -> str:
    if os.environ.get("NO_COLOR"):
        return "none"
    ct = os.environ.get("COLORTERM", "").lower()
    if ct in ("truecolor", "24bit") or os.environ.get("TERM_PROGRAM") in ("iTerm.app", "WezTerm", "vscode", "ghostty"):
        return "truecolor"
    return "256"


def _rgb256(r: int, g: int, b: int) -> int:
    if abs(r - g) < 10 and abs(g - b) < 10:
        return 232 + min(23, max(0, round((r - 8) / 247 * 23)))
    return 16 + 36 * round(r / 255 * 5) + 6 * round(g / 255 * 5) + round(b / 255 * 5)


def _fg(c, mode):
    return f"\x1b[38;2;{c[0]};{c[1]};{c[2]}m" if mode == "truecolor" else f"\x1b[38;5;{_rgb256(*c)}m"


def _bg(c, mode):
    return f"\x1b[48;2;{c[0]};{c[1]};{c[2]}m" if mode == "truecolor" else f"\x1b[48;5;{_rgb256(*c)}m"


def art(mode: str | None = None, max_width: int | None = None) -> list[str]:
    """El dibujo en medios bloques: arriba y abajo de cada celda son dos píxeles; "." es transparente."""
    mode = mode or color_mode()
    max_width = max_width or shutil.get_terminal_size((80, 24)).columns
    width = len(PIXELS[0])
    if max_width < width:
        return []
    lines = []
    for y in range(0, len(PIXELS), 2):
        top, bottom = PIXELS[y], PIXELS[y + 1]
        out, prev = [], None
        for t, b in zip(top, bottom):
            if mode == "none":
                out.append(" " if t == "." and b == "." else ("█" if t != "." and b != "." else ("▀" if t != "." else "▄")))
                continue
            if t == "." and b == ".":
                code, ch = RESET, " "
            elif b == ".":
                code, ch = RESET + _fg(PALETTE[t], mode), "▀"
            elif t == ".":
                code, ch = RESET + _fg(PALETTE[b], mode), "▄"
            else:
                code, ch = _fg(PALETTE[t], mode) + _bg(PALETTE[b], mode), "▀"
            out.append(("" if code == prev else code) + ch)
            prev = code
        lines.append("".join(out).rstrip() + (RESET if mode != "none" else ""))
    return lines


def title(text: str = "ALC CONNECT", mode: str | None = None) -> list[str]:
    """El rótulo: «ALC» en azul de Alicante y «CONNECT» en blanco."""
    mode = mode or color_mode()
    rows = []
    for i in range(3):
        parts = []
        for w_i, word in enumerate(text.split(" ")):
            glyphs = " ".join(FONT[ch][i] for ch in word)
            if mode != "none":
                glyphs = BOLD + _fg(BLUE if w_i == 0 else WHITE, mode) + glyphs + RESET
            parts.append(glyphs)
        rows.append("   ".join(parts))
    return rows


def _visible_len(s: str) -> int:
    import re
    return len(re.sub(r"\x1b\[[0-9;]*m", "", s))


def render(subtitle: str = "Trámites de los ayuntamientos de Alicante, desde la terminal") -> str:
    mode = color_mode()
    width = min(len(PIXELS[0]), shutil.get_terminal_size((80, 24)).columns)
    reset = RESET if mode != "none" else ""
    dim = DIM if mode != "none" else ""
    t = title(mode=mode)
    pad = " " * max(0, (width - _visible_len(t[0])) // 2)
    sub_pad = " " * max(0, (width - len(subtitle)) // 2)
    rule = ("" if mode == "none" else _fg(PALETTE["B"], mode)) + "─" * width + reset
    return "\n".join(["", *(pad + r for r in t), "", sub_pad + dim + subtitle + reset, "", *art(mode), rule, ""])


def accent(text: str) -> str:
    mode = color_mode()
    return text if mode == "none" else _fg(BLUE, mode) + BOLD + text + RESET


def dim(text: str) -> str:
    return text if color_mode() == "none" else DIM + text + RESET
