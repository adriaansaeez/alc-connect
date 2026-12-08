"""Banda sonora del tráiler: «Para Elisa» (Beethoven, dominio público), arreglada y renderizada aquí con muestras de piano
y cuerdas FluidR3_GM (CC BY 3.0, github.com/gleitz/midi-js-soundfonts) y batería sintetizada.

Compás 3/8 a semicorchea = 0,125 s (un compás = 0,75 s). La anacrusa suena en 0 s y el compás 1 empieza en 0,25 s, así que
los cortes del vídeo caen en 0,25 + 0,75·k.

Uso: python scripts/fur_elise.py <carpeta_de_muestras_wav> <salida.wav>
"""
import sys, wave, glob, os
import numpy as np

SR = 48000; U = 0.125; BARU = 6; T0 = 0.25; DUR = 51.0
N = int(SR * DUR); out = np.zeros((N, 2)); rng = np.random.default_rng(3)
NAMES = {"C": 0, "Db": 1, "D": 2, "Eb": 3, "E": 4, "F": 5, "Gb": 6, "G": 7, "Ab": 8, "A": 9, "Bb": 10, "B": 11}

def load(folder):
    d = {}
    for f in glob.glob(os.path.join(folder, "*.wav")):
        nm = os.path.basename(f)[:-4]; n, o = nm[:-1], int(nm[-1]); m = 12 * (o + 1) + NAMES[n]
        w = wave.open(f); x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float) / 32768; d[m] = x
    return d

PIANO = load(os.path.join(sys.argv[1], "acoustic_grand_piano"))
STR = load(os.path.join(sys.argv[1], "string_ensemble_1"))

def add(sig, t, g=1.0, pan=0.0):
    i = int(t * SR); j = min(N, i + len(sig))
    if i >= N or j <= i: return
    s = sig[: j - i] * g; out[i:j, 0] += s * (1 - max(0, pan)); out[i:j, 1] += s * (1 + min(0, pan))

def play(bank, m, t, dur, g, pan=0.0, rel=0.25):
    x = bank.get(m)
    if x is None: return
    n = min(len(x), int((dur + rel) * SR)); y = x[:n].copy()
    k = int(dur * SR)
    if k < n: y[k:] *= np.linspace(1, 0, n - k)
    add(y, t, g, pan)

def M(s):  # "E5" "D#5" -> midi
    n, o = s[:-1], int(s[-1]); base = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}[n[0]]
    return 12 * (o + 1) + base + (1 if "#" in n else 0)

# compases: lista de (pos_semicorchea, nota, duración) para mano derecha y mano izquierda
def bar(rh, lh):
    R = []; p = 0
    for tok in rh.split():
        if tok == "-": p += 1; continue
        nm, _, d = tok.partition(":"); d = int(d or 1); R.append((p, M(nm), d)); p += d
    L = [(i, M(nm), 6 - i) for i, nm in enumerate(lh.split())]
    return R, L

A = {
    1: bar("E5 D#5 E5 B4 D5 C5", ""),
    2: bar("A4:2 - C4 E4 A4", "A2 E3 A3"),
    3: bar("B4:2 - E4 G#4 B4", "E2 E3 G#3"),
    4: bar("C5:2 - E4 E5 D#5", "A2 E3 A3"),
    5: bar("E5 D#5 E5 B4 D5 C5", ""),
    6: bar("A4:2 - C4 E4 A4", "A2 E3 A3"),
    7: bar("B4:2 - E4 C5 B4", "E2 E3 G#3"),
    8: bar("A4:2 - B4 C5 D5", "A2 E3 A3"),
    9: bar("E5:3 G4 F5 E5", "C3 G3 C4"),
    10: bar("D5:3 F4 E5 D5", "G2 G3 B3"),
    11: bar("C5:3 E4 D5 C5", "A2 E3 A3"),
    12: bar("B4:2 - E4 E5 D#5", "E2 E3 E4"),
    13: bar("E5 D#5 E5 D#5 E5 D#5", ""),
    99: bar("A4:6", "A2 E3 A3"),
}
CHORD = {1: None, 2: "A", 3: "E", 4: "A", 5: None, 6: "A", 7: "E", 8: "A", 9: "C", 10: "G", 11: "A", 12: "E", 13: "E", 99: "A"}
CH = {"A": [57, 60, 64], "E": [56, 59, 64], "C": [55, 60, 64], "G": [55, 59, 62]}
ROOT = {"A": 45, "E": 40, "C": 48, "G": 43}

# arreglo: (compás del tema, energía 0-4) para cada compás del vídeo
plan = []
plan += [(b, 0) for b in (1, 2, 3, 4)]                                   # s01 piano solo
plan += [(b, 1) for b in (5, 6, 7, 8)] + [(b, 2) for b in (9, 10, 11, 12)] + [(b, 2) for b in (13, 1, 2, 3)]  # s02 sede liosa
plan += [(b, 3) for b in (4, 5, 6, 7, 8, 1, 2, 3, 4, 5, 6, 7, 8)] + [(b, 3) for b in (9, 10, 11, 12)] + [(b, 3) for b in (13, 1, 2)]  # chat
plan += [(b, 3) for b in (3, 4, 5, 6, 7, 8, 1, 2)]                       # mensajes
plan += [(b, 4) for b in (3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 1, 2, 3, 4)]  # mapa
plan += [(5, 4), (99, 5)]                                                 # cierre
# la anacrusa
play(PIANO, M("E5"), 0.0, U, .7); play(PIANO, M("D#5"), U, U, .7)

def kick():
    n = int(.4 * SR); t = np.arange(n) / SR
    return np.sin(2 * np.pi * np.cumsum(44 + 120 * np.exp(-t * 32)) / SR) * np.exp(-t * 8)
def hat(o=False):
    n = int((.18 if o else .05) * SR); x = np.diff(np.concatenate([[0], rng.standard_normal(n)]))
    t = np.arange(n) / SR; return x * np.exp(-t / (.06 if o else .012)) * .25
def clap():
    n = int(.25 * SR); t = np.arange(n) / SR; e = np.exp(-t / .08)
    return np.convolve(rng.standard_normal(n), [1, -.7], "same") * e * .38
def sub(m, dur):
    n = int(dur * SR); t = np.arange(n) / SR; f = 440 * 2 ** ((m - 69) / 12)
    return np.sin(2 * np.pi * f * t) * np.minimum(1, t / .01) * np.exp(-t / .6)
def boom():
    n = int(2.0 * SR); t = np.arange(n) / SR
    return (np.sin(2 * np.pi * np.cumsum(30 + 60 * np.exp(-t * 6)) / SR) * np.exp(-t * 1.8) + np.convolve(rng.standard_normal(n), np.ones(30) / 30, "same") * np.exp(-t * 3) * .5)

for k, (b, en) in enumerate(plan):
    t0 = T0 + k * BARU * U
    if t0 >= DUR: break
    R, L = A[b]
    pg = [.55, .62, .66, .72, .78, .8][en]
    for p, m, d in R:
        play(PIANO, m, t0 + p * U, d * U * (1.6 if en < 2 else 1.2), pg, pan=.1)
        if en >= 4: play(PIANO, m + 12, t0 + p * U, d * U, pg * .35, pan=-.2)
    for p, m, d in L:
        play(PIANO, m, t0 + p * U, d * U, pg * .7, pan=-.15)
    c = CHORD[b]
    if c and en >= 2:
        for m in CH[c]: play(STR, m, t0, BARU * U, (.12 if en < 4 else .2), rel=.4)
        if en >= 3: add(sub(ROOT[c] - 12, BARU * U * .95), t0, .45)
    if b == 99:
        for m in CH["A"] + [69, 72, 76]: play(STR, m, t0, 4.0, .25, rel=1.5)
        add(boom(), t0, .7); add(sub(33, 3.5), t0, .6)
        continue
    # batería
    if en >= 1:
        add(kick(), t0, .55 if en == 1 else .85)
        if en >= 3: add(kick(), t0 + 3 * U, .6)
        if en >= 2: add(clap(), t0 + 3 * U, .7)
        for s in range(6):
            if en >= 3 or s % 2 == 0: add(hat(en >= 4 and s == 4), t0 + s * U, .9 if s % 2 == 0 else .55, pan=.3)
# redobles antes de cada entrada fuerte
for s in (11.5, 32.5, 44.5):
    n = 12
    for j in range(n): add(clap(), s + j * U / 2, .2 + .6 * j / n)
for s in (12.25, 33.25):
    add(boom(), s, .5)
tl = np.arange(N) / SR
out *= np.clip((DUR - tl) / 1.5, 0, 1)[:, None]
out /= np.max(np.abs(out)) * 1.1
w = wave.open(sys.argv[2], "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
w.writeframes((np.clip(out, -1, 1) * 32767).astype("<i2").tobytes()); w.close()
print("ok", len(plan), "compases")
