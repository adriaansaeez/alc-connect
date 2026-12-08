"""Dibujo del banner, generado por scripts/make_banner.py. Un carácter por píxel; "." es transparente.
Dos filas de píxeles forman una línea de terminal (medios bloques ▀ ▄). No editar a mano."""

PALETTE = {
    "B": (0, 87, 184),
    "b": (64, 140, 230),
    "d": (20, 50, 120),
    "W": (245, 245, 245),
    "w": (170, 185, 205),
    "Y": (252, 221, 9),
    "R": (218, 18, 26),
}

PIXELS = [
    ".w.........................W.W.............bbb..bbb...bbb..bbb.........w........",
    ".wBBBBBYYYYYYYYYY..........WWW...........bb...bb...bbb...bb...bb......w.bbb.....",
    ".wBBYBBRRRRRRRRRR......W.W.WbW.W.W......b....bBBb..b.b..bBBb....b....w.bBBBb....",
    ".wBYYYBYYYYYYYYYY......WWWWWWWWWWW.....b....bB..Bbb...bbB..Bb....b..WwWwW.b.....",
    ".wBBBBBRRRRRRRRRR......WbWWWWWWbWW.........b..ww..b...b..ww..b.....WwWwWwW......",
    ".wBBBBBYYYYYYYYYY.....wWWWWWWWWWWWw.......b...w....b.b...w....b....wWwWwWwW.....",
    ".wBBBBBRRRRRRRRRR....dBBBBBBBBBBBBBd..........w..........w..........WwWwWwW.....",
    ".wBBBBBYYYYYYYYYY...dBBBbBBBBBBBBBBBd..........w..........w..........WwWwW......",
    ".wBBBBBRRRRRRRRRR..dBBBBBBBBBBbBBBBBBd.........w..........w...........WwW.......",
    ".wBBBBBYYYYYYYYYY..BBBBBBBbBBBBBBBBBBBd........w..........w.......WWWWWwWWWWWW..",
    ".w................dBBBbBBBBBBBBBBBBbBBBd......w..........w.......WwbWWWWbWWWbWW.",
    ".w................BBBBBBBBBBBBBBBBBBBBBB......w..........w.......WWWWbWWWWbWWWW.",
    "bwb...bbb...bbb...bbb...bbb...bbb...bbb...bbb.w.bbb...bbbw..bbb..WbWWWWbWWWWWbWb",
    "bwbBBBbbbBBBbbbBBBbbbBBBbbbBBBbbbBBBbbbBBBbbbwwwbbbBBBbbwwwBbbbBBWwwwwwwwwwwwwWb",
    "wwwwwWWWWwwwwwWWWWwwwwwWWWWwwwwwWWWWwwwwwWWWWwwwwwWWWWwwwwwWWWWwwwwwWWWWwwwwwWWW",
    "................................................................................",
]
