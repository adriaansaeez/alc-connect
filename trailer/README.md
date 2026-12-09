# Tráiler de ALC Connect

Vídeo de lanzamiento de 51 s (1920×1080, 30 fps) hecho con [HyperFrames](https://github.com/heygen-com/hyperframes):
cada escena es HTML animado con GSAP y se renderiza fotograma a fotograma a MP4.

```sh
cd trailer
npm run dev       # vista previa en el navegador
npm run check     # comprobaciones de HyperFrames
npm run render    # MP4 en renders/
```

Necesita Node 22.19 o posterior y FFmpeg.

## Escenas

Los cortes caen en los compases de la música (3/8, un compás = 0,75 s, el primero empieza en 0,25 s).

| Archivo | Tiempo | Qué pasa |
|---|---|---|
| `compositions/s01.html` | 0–3,25 s | Una persona pide el certificado de empadronamiento por chat |
| `compositions/s02.html` | 3,25–12,25 s | Réplica genérica de una sede electrónica liosa, con contador de clics (cada segundo interno es un compás) |
| `compositions/s03.html` | 12,25–27,25 s | En el chat: se instala ALC Connect, se elige municipio y se pide el certificado sin ver un formulario |
| `compositions/s07.html` | 27,25–33,25 s | Cuatro peticiones habituales, una cada dos compases |
| `compositions/s09.html` | 33,25–45,25 s | «Dáselo a tu agente» con los logos juntos y el mapa de los 141 municipios |
| `compositions/s10.html` | 45,25–51 s | Cierre con el banner y el llamamiento a colaborar |

`index.html` monta las escenas y el sonido; lo genera `scripts/gen_index.py` (tiempos de escenas y efectos).

## Recursos

- `assets/data.js`: el pixel art del banner (de `src/alc_connect/banner_art.py`), el rótulo y los 141 términos municipales
  de la provincia, proyectados a SVG desde [es-atlas](https://github.com/martgnz/es-atlas) (IGN). Se regenera con
  `scripts/gen_data.mjs`.
- `assets/audio/music.m4a`: «Para Elisa» de Beethoven (dominio público), arreglada en `scripts/fur_elise.py` con muestras
  de piano y cuerdas FluidR3_GM de [midi-js-soundfonts](https://github.com/gleitz/midi-js-soundfonts) (CC BY 3.0) y
  batería sintetizada. Los efectos salen de `scripts/synth.py`.
- `assets/img/`: logos de Muse, Claude, Grok, OpenAI, Gemini, OpenClaw, Copilot, Perplexity, Mistral, DeepSeek y Manus de [lobehub/icons](https://github.com/lobehub/lobe-icons), GitHub de
  [Simple Icons](https://simpleicons.org) Instinct va como una «I» con su tipografía. Son marcas de sus dueños y se usan solo para
  decir con qué funciona.

Emojis: subconjunto de Noto Color Emoji (SIL Open Font License 1.1), en `assets/fonts/emoji.woff2`.
