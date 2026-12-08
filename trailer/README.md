# Tráiler de ALC Connect

Vídeo de lanzamiento de 70 s (1920×1080, 30 fps) hecho con [HyperFrames](https://github.com/heygen-com/hyperframes):
cada escena es HTML animado con GSAP y se renderiza fotograma a fotograma a MP4.

```sh
cd trailer
npm run dev       # vista previa en el navegador
npm run check     # comprobaciones de HyperFrames
npm run render    # MP4 en renders/
```

Necesita Node 22.19 o posterior y FFmpeg.

## Escenas

| Archivo | Tiempo | Qué pasa |
|---|---|---|
| `compositions/s01.html` | 0–4 s | Una persona pide el certificado de empadronamiento por chat |
| `compositions/s02.html` | 4–16 s | Réplica genérica de una sede electrónica liosa, con contador de clics |
| `compositions/s03.html` | 16–22 s | Las ventanas se pliegan en un mensaje y se dibuja el banner |
| `compositions/s04.html` | 22–26 s | `alc instalar alicante`: solo se instala un municipio |
| `compositions/s05.html` | 26–34 s | Conversación con el agente y salida real de `alc alicante tramitar plan empadronamiento` |
| `compositions/s06.html` | 34–42 s | El formulario se rellena solo y se para en «Firmar» (recreación) |
| `compositions/s07.html` | 42–48 s | Cuatro peticiones habituales en cortes de 1,5 s |
| `compositions/s08.html` | 48–54 s | El repo se pasa a Instinct, Muse, Claude y Grok |
| `compositions/s09.html` | 54–64 s | Mapa de los 141 municipios: disponibles, en camino y por conectar |
| `compositions/s10.html` | 64–70 s | Cierre con el llamamiento a colaborar |

`index.html` monta las escenas y el sonido; lo genera `scripts/gen_index.py` (tiempos de escenas y efectos).

## Recursos

- `assets/data.js`: el pixel art del banner (de `src/alc_connect/banner_art.py`), el rótulo y los 141 términos municipales
  de la provincia, proyectados a SVG desde [es-atlas](https://github.com/martgnz/es-atlas) (IGN). Se regenera con
  `scripts/gen_data.mjs`.
- `assets/audio/`: música y efectos **provisionales**, sintetizados con `scripts/synth.py`. Hay que cambiar la música
  por una instrumental real con licencia antes de publicar.
- `assets/img/`: logos de Claude, Muse y Grok de [lobehub/icons](https://github.com/lobehub/lobe-icons), GitHub de
  [Simple Icons](https://simpleicons.org) y el icono de Instinct de su web. Son marcas de sus dueños y se usan solo para
  decir con qué funciona.
