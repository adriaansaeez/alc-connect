"""Genera el banner de ALC Connect: dibuja una escena de Alicante (el castillo de Santa Bárbara sobre el
Benacantil, las palmeras y las ondas del paseo de la Explanada, el Mediterráneo al atardecer) en una imagen y
la convierte a «arte de terminal» con medios bloques (▀): cada carácter son dos píxeles, el de arriba como color de
texto y el de abajo como fondo.

También vale como conversor general:  uv run --with pillow scripts/make_banner.py --imagen foto.png --ancho 72

Escribe src/alc_connect/banner_art.py (datos, sin dependencias). Solo hace falta Pillow para regenerarlo.
"""

import argparse
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parent.parent / "src" / "alc_connect" / "banner_art.py"
S = 10  # se dibuja a 10x y se reduce: bordes suaves


def lerp(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def palm(d: ImageDraw.ImageDraw, x, base, h, lean, col_trunk, col_leaf):
    top = (x + lean, base - h)
    steps = 24
    for i in range(steps):
        t0, t1 = i / steps, (i + 1) / steps
        p0 = (x + lean * t0 ** 1.6, base - h * t0)
        p1 = (x + lean * t1 ** 1.6, base - h * t1)
        d.line([p0, p1], fill=col_trunk, width=int(S * 1.6 * (1.15 - 0.4 * t0)))
    for ang, ln in ((-160, 1.0), (-130, 1.1), (-95, 0.8), (-60, 1.1), (-25, 1.0), (10, 0.85), (-190, 0.85)):
        a = math.radians(ang)
        pts = []
        for k in range(14):
            t = k / 13
            r = ln * 6.5 * S * t
            pts.append((top[0] + r * math.cos(a), top[1] + r * math.sin(a) + (t ** 2) * 3.2 * S))
        d.line(pts, fill=col_leaf, width=int(S * 1.3))
    d.ellipse([top[0] - S * 0.9, top[1] - S * 0.6, top[0] + S * 0.9, top[1] + S * 1.0], fill=(70, 50, 30))


def scene(w: int, h: int) -> Image.Image:
    W, H = w * S, h * S
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    sea_y = int(H * 0.70)
    sky = [(18, 32, 84), (92, 52, 128), (232, 98, 82), (255, 176, 84)]
    for y in range(sea_y):
        t = y / sea_y * (len(sky) - 1)
        i = min(int(t), len(sky) - 2)
        d.line([(0, y), (W, y)], fill=lerp(sky[i], sky[i + 1], t - i))
    # estrellas en lo alto
    for sx, sy in ((0.06, 0.08), (0.17, 0.15), (0.33, 0.06), (0.62, 0.1), (0.8, 0.05), (0.93, 0.14)):
        d.ellipse([W * sx - S * .45, H * sy - S * .45, W * sx + S * .45, H * sy + S * .45], fill=(255, 240, 200))
    # sol poniéndose sobre el mar
    sun_x, sun_r = W * 0.60, H * 0.17
    d.ellipse([sun_x - sun_r, sea_y - sun_r * 0.95, sun_x + sun_r, sea_y + sun_r * 1.05], fill=(255, 214, 120))
    # el Benacantil
    hill = [(W * 0.02, sea_y)]
    for i in range(41):
        t = i / 40
        x = W * (0.02 + 0.50 * t)
        y = sea_y - H * 0.34 * math.exp(-((t - 0.45) / 0.27) ** 2) - H * 0.03 * math.sin(t * 9)
        hill.append((x, y))
    hill.append((W * 0.52, sea_y))
    d.polygon(hill, fill=(96, 70, 58))
    # roca más clara en la cara que mira al sol
    d.polygon([(W * .20, sea_y), (W * .25, sea_y - H * .28), (W * .32, sea_y - H * .31), (W * .44, sea_y - H * .17),
               (W * .5, sea_y)], fill=(150, 104, 76))
    # castillo de Santa Bárbara: murallas, torre del homenaje y almenas
    cx, cy = W * 0.255, sea_y - H * 0.335
    wall = (214, 180, 132)
    d.rectangle([cx - W * .09, cy - H * .05, cx + W * .09, cy + H * .03], fill=wall)
    d.rectangle([cx - W * .025, cy - H * .16, cx + W * .025, cy], fill=(232, 198, 150))
    for k in range(-4, 5):
        x0 = cx + k * W * 0.02
        d.rectangle([x0 - W * .006, cy - H * .08, x0 + W * .006, cy - H * .05], fill=wall)
    for k in (-1, 0, 1):
        x0 = cx + k * W * 0.017
        d.rectangle([x0 - W * .005, cy - H * .19, x0 + W * .005, cy - H * .16], fill=(232, 198, 150))
    d.polygon([(cx + W * .1, cy + H * .03), (cx + W * .14, cy + H * .1), (cx + W * .03, cy + H * .06)], fill=wall)
    # bandera
    d.line([(cx, cy - H * .19), (cx, cy - H * .28)], fill=(60, 40, 30), width=S)
    d.rectangle([cx, cy - H * .28, cx + W * .035, cy - H * .235], fill=(220, 40, 50))
    # mar con reflejo del sol
    for y in range(sea_y, H):
        t = (y - sea_y) / (H - sea_y)
        d.line([(0, y), (W, y)], fill=lerp((40, 92, 150), (16, 46, 98), t))
    for k in range(7):
        yy = sea_y + (k + 0.6) * (H - sea_y) / 8
        half = sun_r * (1.0 - k * 0.1)
        d.line([(sun_x - half, yy), (sun_x + half, yy)], fill=(255, 196, 110), width=S)
    # palmeras de la Explanada
    trunk, leaf = (66, 46, 32), (32, 96, 56)
    for x, hh, lean in ((0.71, 0.50, -2.5), (0.80, 0.58, 1.5), (0.89, 0.47, 3.0), (0.97, 0.55, -1.0)):
        palm(d, W * x, sea_y + H * 0.03, H * hh, lean * S, trunk, leaf)
    img = img.filter(ImageFilter.GaussianBlur(S * 0.25))
    return img.resize((w, h), Image.LANCZOS)


def explanada(w: int, rows: int = 4) -> Image.Image:
    """Las ondas del mosaico de la Explanada (granate, crema y negro)."""
    W, H = w * S, rows * S
    img = Image.new("RGB", (W, H), (236, 224, 200))
    d = ImageDraw.Draw(img)
    cols = [(150, 26, 40), (236, 224, 200), (30, 26, 28), (236, 224, 200)]
    band = H / 4
    for x in range(W):
        off = math.sin(x / W * math.pi * 2 * 4.5) * band * 1.1
        for k, c in enumerate(cols * 2):
            y0 = k * band + off - band
            d.line([(x, y0), (x, y0 + band)], fill=c)
    return img.resize((w, rows), Image.LANCZOS)


def to_cells(img: Image.Image) -> list[str]:
    if img.height % 2:
        img = img.crop((0, 0, img.width, img.height - 1))
    px = img.convert("RGB").load()
    rows = []
    for y in range(0, img.height, 2):
        rows.append("".join("%02x%02x%02x%02x%02x%02x" % (*px[x, y], *px[x, y + 1]) for x in range(img.width)))
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--imagen", help="convierte esta imagen en lugar de dibujar la escena de Alicante")
    ap.add_argument("--ancho", type=int, default=64, help="columnas del banner")
    ap.add_argument("--alto", type=int, default=26, help="filas de píxeles de la escena (2 por línea)")
    a = ap.parse_args()
    if a.imagen:
        src = Image.open(a.imagen).convert("RGB")
        h = round(src.height / src.width * a.ancho / 2) * 2
        img = src.resize((a.ancho, h), Image.LANCZOS)
    else:
        top = scene(a.ancho, a.alto)
        bottom = explanada(a.ancho, 4)
        img = Image.new("RGB", (a.ancho, a.alto + 4))
        img.paste(top, (0, 0))
        img.paste(bottom, (0, a.alto))
    cells = to_cells(img)
    body = ",\n".join(f'    "{r}"' for r in cells)
    OUT.write_text(
        '"""Banner generado por scripts/make_banner.py: cada fila son celdas de 12 hex (color de arriba y de abajo\n'
        'de un medio bloque ▀). No editar a mano."""\n\n'
        f"WIDTH = {img.width}\nROWS = [\n{body},\n]\n", encoding="utf-8")
    print(f"{OUT}: {img.width}x{len(cells)} celdas")


if __name__ == "__main__":
    main()
