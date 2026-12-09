"""Música y efectos PROVISIONALES del tráiler, sintetizados con numpy. Sustituir por una pista real con licencia.

Uso: python scripts/synth.py assets/audio
"""
import sys, wave
import numpy as np

SR = 48000; BPM = 120; BEAT = 60 / BPM; BAR = 4 * BEAT; DUR = 50.0
N = int(SR * DUR); out = np.zeros((N, 2)); rng = np.random.default_rng(7)

def add(sig, start, gain=1.0, pan=0.0):
    i = int(start * SR); j = min(N, i + len(sig))
    if i >= N or j <= i: return
    s = sig[: j - i] * gain
    out[i:j, 0] += s * (1 - max(0, pan)); out[i:j, 1] += s * (1 + min(0, pan))

def lp(x, a):
    y = np.empty_like(x); s = 0.0; aa = np.broadcast_to(np.asarray(a, float), x.shape)
    for i in range(len(x)): s += aa[i] * (x[i] - s); y[i] = s
    return y

def env(n, a, d):
    t = np.arange(n) / SR; return np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / d)

def osc(f, dur, kind="saw", det=0.0):
    t = np.arange(int(dur * SR)) / SR; y = 0
    for dt in ([0] if not det else [-det, 0, det]):
        ph = f * (1 + dt) * t
        y = y + (2 * (ph % 1) - 1 if kind == "saw" else (np.sign(np.sin(2 * np.pi * ph)) if kind == "sq" else np.sin(2 * np.pi * ph)))
    return y / (1 if not det else 3)

def note(m): return 440 * 2 ** ((m - 69) / 12)

def kick():
    n = int(.4 * SR); t = np.arange(n) / SR
    return np.sin(2 * np.pi * np.cumsum(46 + 120 * np.exp(-t * 30)) / SR) * np.exp(-t * 8)

def hat(o=False):
    n = int((.2 if o else .05) * SR); x = np.diff(np.concatenate([[0], rng.standard_normal(n)]))
    return x * env(n, .001, .07 if o else .012) * .3

def clap():
    n = int(.25 * SR); e = env(n, .001, .08)
    for k in (.008, .018): e[int(k * SR):] += env(n - int(k * SR), .001, .01) * .6
    return np.convolve(rng.standard_normal(n), [1, -.7], "same") * e * .42

def pluck(m, dur=.22, bright=.25):
    x = osc(note(m), dur, "sq") * .5 + osc(note(m), dur, "saw") * .5
    return lp(x, bright) * env(len(x), .002, .12)

# secciones: (inicio, fin, progresión, energía)
A = [(57, [57, 60, 64]), (53, [53, 57, 60]), (48, [48, 52, 55]), (55, [55, 59, 62])]   # Am F C G
B = [(53, [53, 57, 60]), (55, [55, 59, 62]), (52, [52, 55, 59]), (57, [57, 60, 64])]   # F G Em Am
C = [(48, [48, 52, 55]), (55, [55, 59, 62]), (57, [57, 60, 64]), (53, [53, 57, 60])]   # C G Am F
sections = [(0, 3, A, 0), (3, 12, A, 1), (12, 27, A, 2), (27, 32.5, B, 3), (32.5, 44.5, C, 4), (44.5, 50, C, 5)]

def chord_at(t):
    for s, e, prog, en in sections:
        if s <= t < e: return prog[int((t - s) // BAR) % 4], en
    return C[0], 5

# pad
t = 0.0
while t < DUR:
    (root, ch), en = chord_at(t)
    pad = sum(osc(note(m), BAR, "saw", .005) for m in ch) / 3 * env(int(BAR * SR), .3, 5)
    add(lp(pad, .03 if en < 2 else .06), t, .09 if en in (0, 1) else .12)
    t += BAR
# arpegios: patrón distinto por sección
pats = {0: [0, 2, 1, 2], 1: [0, 1, 2, 1, 0, 2, 1, 2], 2: [0, 2, 3, 2, 1, 2, 3, 4], 3: [2, 1, 0, 1], 4: [0, 1, 2, 3, 4, 3, 2, 1], 5: [0, 2, 4]}
step = BEAT / 2
k = 0; t = 0.0
while t < 46:
    (root, ch), en = chord_at(t)
    p = pats[en]; tones = ch + [ch[0] + 12, ch[1] + 12]
    m = tones[p[k % len(p)]] + 12
    if not (11.75 <= t < 12):
        add(pluck(m, .2, .18 + .05 * en), t, .16 if en else .12, pan=.25 if k % 2 else -.25)
    k += 1; t += step if en != 1 else BEAT / 4
# melodía en el mapa (sección 4)
mel = [76, 74, 72, 71, 72, 74, 76, 79, 77, 76, 74, 72, 74, 76, 74, 72]
for i, m in enumerate(mel):
    tt = 32.5 + i * BEAT * 0.75
    if tt < 44: add(lp(osc(note(m), .45, "saw", .004), .12) * env(int(.45 * SR), .01, .3), tt, .14)
# bajo
t = 3.0
while t < 46:
    (root, ch), en = chord_at(t)
    if not (11.5 <= t < 12):
        off = 12 if (en == 1 and int(t / step) % 2) else 0
        add(lp(osc(note(root - 24 + off), step * .9, "saw"), .1) * env(int(step * .9 * SR), .004, .2), t, .3)
    t += step
# batería
nb = int(DUR / (BEAT / 2))
for i in range(nb):
    t = i * BEAT / 2; on = i % 2 == 0; (_, _), en = chord_at(t)
    if t >= 45.5 or 11.75 <= t < 12: continue
    if on and t >= 0.5: add(kick(), t, .55 if en == 0 else .9)
    if en >= 1:
        add(hat(not on and en >= 4), t + (0 if on else 0), .6 if on else .9, pan=.3)
        if en in (1, 4): add(hat(), t + BEAT / 4, .45, pan=-.3)
    if en >= 2 and on and int(t / BEAT) % 2 == 1: add(clap(), t, .85)
# redobles y subidas
for s, e in ((11.0, 11.75), (43.5, 44.5)):
    n = int((e - s) / (BEAT / 8))
    for j in range(n): add(clap(), s + j * BEAT / 8, .25 + .5 * j / n)
for s in (10.5, 43.0):
    n = int(1.5 * SR); tt = np.arange(n) / SR; x = rng.standard_normal(n)
    add(lp(x, .02 + .3 * (tt / 1.5) ** 2) * (tt / 1.5) ** 2, s, .35)
# golpes de sección
for s in (12.0, 32.5, 44.5):
    add(kick(), s, 1.0); add(clap(), s, .8)
    add(lp(rng.standard_normal(int(1.2 * SR)), .2) * env(int(1.2 * SR), .001, .35), s, .25)
tl = np.arange(N) / SR
out *= np.clip((DUR - tl) / 2.5, 0, 1)[:, None] * np.clip(tl / .3, 0, 1)[:, None]
out /= np.max(np.abs(out)) * 1.12

def save(path, x):
    if x.ndim == 1: x = np.stack([x, x], 1)
    w = wave.open(path, "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()); w.close()

d = sys.argv[1]
# la música definitiva sale de scripts/fur_elise.py; esta versión sintética ya no se usa
n = int(.06 * SR); t = np.arange(n) / SR
save(d + "/click.wav", (rng.standard_normal(n) * np.exp(-t * 220) * .5 + np.sin(2 * np.pi * 2200 * t) * np.exp(-t * 300) * .5) * .8)
n = int(.34 * SR); t = np.arange(n) / SR
save(d + "/blip.wav", (.55 * np.sin(2 * np.pi * 880 * t) * np.exp(-24 * t) + .45 * (t > .052) * np.sin(2 * np.pi * 1318.5 * (t - .052)) * np.exp(-24 * np.clip(t - .052, 0, None))) * .6)
n = int(.7 * SR); t = np.arange(n) / SR; wh = lp(rng.standard_normal(n), .03) * np.sin(np.pi * t / .7) ** 2
save(d + "/whoosh.wav", wh / np.max(np.abs(wh)) * .5)
n = int(.12 * SR); t = np.arange(n) / SR
save(d + "/pop.wav", np.sin(2 * np.pi * (300 + 900 * np.exp(-t * 40)) * t) * np.exp(-t * 30) * .6)
print("ok")
