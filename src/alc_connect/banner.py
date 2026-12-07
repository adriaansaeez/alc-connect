"""Banner y ayuda «bonita» para la terminal. Solo se muestra a personas: cuando stdout es una terminal (nunca en
una tubería ni para un agente, que siempre reciben JSON). Respeta NO_COLOR y ALC_NO_BANNER."""

import os
import shutil
import sys

from .banner_art import ROWS, WIDTH

RESET = "\x1b[0m"
BOLD = "\x1b[1m"
DIM = "\x1b[2m"

# Letras de 5 filas para el rótulo (solo las que hacen falta).
FONT = {
    "A": [" ▄▀▀▄ ", " █▄▄█ ", " █  █ "],
    "L": [" █    ", " █    ", " █▄▄▄ "],
    "C": [" ▄▀▀▀ ", " █    ", " ▀▄▄▄ "],
    "O": [" ▄▀▀▄ ", " █  █ ", "  ▀▀  "],
    "N": [" █▄ █ ", " █ ▀█ ", " █  █ "],
    "E": [" █▀▀▀ ", " █▀▀  ", " █▄▄▄ "],
    "T": [" ▀█▀ ", "  █  ", "  █  "],
    " ": ["  ", "  ", "  "],
}
FONT["O"] = [" ▄▀▀▄ ", " █  █ ", " ▀▄▄▀ "]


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


def _cells(row: str):
    for i in range(0, len(row), 12):
        h = row[i:i + 12]
        yield tuple(int(h[j:j + 2], 16) for j in (0, 2, 4)), tuple(int(h[j:j + 2], 16) for j in (6, 8, 10))


RAMP = " .:-=+*#%@"


def art(mode: str | None = None, max_width: int | None = None) -> list[str]:
    mode = mode or color_mode()
    max_width = max_width or shutil.get_terminal_size((80, 24)).columns
    if max_width < WIDTH:
        return []
    lines = []
    for row in ROWS:
        out, prev = [], None
        for top, bottom in _cells(row):
            if mode == "none":
                lum = (0.3 * (top[0] + bottom[0]) + 0.59 * (top[1] + bottom[1]) + 0.11 * (top[2] + bottom[2])) / 510
                out.append(RAMP[min(len(RAMP) - 1, int(lum * len(RAMP)))])
                continue
            code = _fg(top, mode) + _bg(bottom, mode)
            out.append(("" if code == prev else code) + "▀")
            prev = code
        lines.append("".join(out) + (RESET if mode != "none" else ""))
    return lines


def title(text: str = "ALC CONNECT", mode: str | None = None) -> list[str]:
    mode = mode or color_mode()
    rows = ["".join(FONT[ch][i] for ch in text) for i in range(3)]
    if mode == "none":
        return rows
    # degradado del rótulo: del azul del mar al naranja del atardecer
    a, b = (64, 160, 230), (255, 150, 70)
    out = []
    for r in rows:
        n = max(1, len(r) - 1)
        out.append(BOLD + "".join(_fg(tuple(round(a[k] + (b[k] - a[k]) * i / n) for k in range(3)), mode) + ch
                                  for i, ch in enumerate(r)) + RESET)
    return out


def render(subtitle: str = "Trámites de los ayuntamientos de Alicante, desde la terminal") -> str:
    mode = color_mode()
    lines = art(mode)
    width = WIDTH if lines else 0
    t = title(mode=mode)
    pad = " " * max(0, (width - len(title(mode="none")[0])) // 2)
    sub_pad = " " * max(0, (width - len(subtitle)) // 2)
    dim = DIM if mode != "none" else ""
    reset = RESET if mode != "none" else ""
    return "\n".join([*lines, "", *(pad + r for r in t), sub_pad + dim + subtitle + reset, ""])


def accent(text: str) -> str:
    mode = color_mode()
    return text if mode == "none" else _fg((255, 170, 80), mode) + BOLD + text + RESET


def dim(text: str) -> str:
    return text if color_mode() == "none" else DIM + text + RESET
