"""Genera el dibujo del banner de ALC Connect (src/alc_connect/banner_art.py).

Estilo: pixel art sin fondo (se ve el fondo de la terminal), en el azul y blanco de la bandera de Alicante, con la
Senyera de la Comunitat Valenciana en sus colores. Elementos: la Senyera, el castillo de Santa Bárbara sobre el
Benacantil, la playa con palmeras, la uva de mesa embolsada del Vinalopó (Novelda, Monforte...) y el turrón de
Xixona. Cada píxel es medio carácter (▀/▄), así que 16 píxeles de alto son 8 líneas de terminal.

Uso:
    python scripts/make_banner.py                     # regenera el dibujo de Alicante (sin dependencias)
    uv run --with pillow scripts/make_banner.py --imagen logo.png --ancho 60
                                                      # convierte cualquier imagen (lo transparente o casi blanco
                                                      # queda sin fondo) a la misma paleta y formato
"""

import argparse
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "src" / "alc_connect" / "banner_art.py"

# Paleta: azul y blanco de la bandera de Alicante + rojo y amarillo de la Senyera.
PALETTE = {
    "B": (0, 87, 184),     # azul Alicante
    "b": (64, 140, 230),   # azul claro (brillos, mar)
    "d": (20, 50, 120),    # azul oscuro (sombras)
    "W": (245, 245, 245),  # blanco
    "w": (170, 185, 205),  # blanco sombreado
    "Y": (252, 221, 9),    # amarillo Senyera
    "R": (218, 18, 26),    # rojo Senyera
}

H = 16

SENYERA = """
w...............
wBBBBBYYYYYYYYYY
wBBYBBRRRRRRRRRR
wBYYYBYYYYYYYYYY
wBBBBBRRRRRRRRRR
wBBBBBYYYYYYYYYY
wBBBBBRRRRRRRRRR
wBBBBBYYYYYYYYYY
wBBBBBRRRRRRRRRR
wBBBBBYYYYYYYYYY
w...............
w...............
w...............
w...............
w...............
................
"""

CASTILLO = """
.........W.W..........
.........WWW..........
.....W.W.WbW.W.W......
.....WWWWWWWWWWW......
.....WbWWWWWWbWW......
....wWWWWWWWWWWWw.....
...dBBBBBBBBBBBBBd....
..dBBBbBBBBBBBBBBBd...
.dBBBBBBBBBBbBBBBBBd..
.BBBBBBBbBBBBBBBBBBBd.
dBBBbBBBBBBBBBBBBbBBBd
BBBBBBBBBBBBBBBBBBBBBB
......................
......................
......................
......................
"""

PALMERA = """
....bbb..bbb....
..bb...bb...bb..
.b....bBBb....b.
b....bB..Bb....b
....b..ww..b....
...b...w....b...
.......w........
........w.......
........w.......
........w.......
.......w........
.......w........
.......w........
......www.......
................
................
"""

UVA = """
.....w......
....w.bbb...
...w.bBBBb..
..WwWwW.b...
.WwWwWwW....
.wWwWwWwW...
..WwWwWwW...
...WwWwW....
....WwW.....
.....w......
............
............
............
............
............
............
"""

TURRON = """
................
................
................
................
................
................
................
................
................
..WWWWWWWWWWWW..
.WwbWWWWbWWWbWW.
.WWWWbWWWWbWWWW.
.WbWWWWbWWWWWbW.
.WwwwwwwwwwwwwW.
................
................
"""


def sprite(text: str) -> list[str]:
    rows = [r for r in text.strip("\n").split("\n")]
    width = max(len(r) for r in rows)
    rows = [r.ljust(width, ".") for r in rows]
    assert len(rows) == H, (len(rows), text[:30])
    return rows


def compose(width: int = 80) -> list[str]:
    canvas = [["."] * width for _ in range(H)]

    def put(rows, x):
        for y, row in enumerate(rows):
            for i, c in enumerate(row):
                if c != "." and 0 <= x + i < width:
                    canvas[y][x + i] = c

    # el mar y la orilla a lo largo de la escena (filas 12-14), detrás de todo
    for x in range(width):
        canvas[12][x] = "b" if x % 6 in (0, 1, 2) else "."
        canvas[13][x] = "B" if x % 6 in (3, 4, 5) else "b"
        canvas[14][x] = "w" if x % 9 in (0, 1, 2, 3, 4) else "W"
    put(sprite(SENYERA), 1)
    put(sprite(CASTILLO), 18)
    put(sprite(PALMERA), 39)
    put(sprite(PALMERA), 50)
    put(sprite(TURRON), 64)
    put(sprite(UVA), 66)
    return ["".join(r) for r in canvas]


def from_image(path: str, width: int) -> list[str]:
    from PIL import Image  # solo para convertir imágenes

    img = Image.open(path).convert("RGBA")
    h = max(2, round(img.height / img.width * width / 2) * 2)
    img = img.resize((width, h), Image.LANCZOS)
    keys = list(PALETTE)
    rows = []
    for y in range(h):
        row = []
        for x in range(width):
            r, g, b, a = img.getpixel((x, y))
            if a < 128 or (r > 235 and g > 235 and b > 235):
                row.append(".")
                continue
            row.append(min(keys, key=lambda k: sum((p - q) ** 2 for p, q in zip(PALETTE[k], (r, g, b)))))
        rows.append("".join(row))
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--imagen")
    ap.add_argument("--ancho", type=int, default=80)
    a = ap.parse_args()
    pixels = from_image(a.imagen, a.ancho) if a.imagen else compose(a.ancho)
    if len(pixels) % 2:
        pixels.append("." * len(pixels[0]))
    body = ",\n".join(f'    "{r}"' for r in pixels)
    pal = ",\n".join(f'    "{k}": {v}' for k, v in PALETTE.items())
    OUT.write_text(
        '"""Dibujo del banner, generado por scripts/make_banner.py. Un carácter por píxel; "." es transparente.\n'
        'Dos filas de píxeles forman una línea de terminal (medios bloques ▀ ▄). No editar a mano."""\n\n'
        f"PALETTE = {{\n{pal},\n}}\n\nPIXELS = [\n{body},\n]\n", encoding="utf-8")
    print(f"{OUT}: {len(pixels[0])}x{len(pixels)} píxeles")


if __name__ == "__main__":
    main()
