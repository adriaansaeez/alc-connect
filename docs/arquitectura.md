# Arquitectura

## Router + un paquete por municipio

- `alc` (paquete `alc-connect`) solo conoce el **registro** (`src/alc_connect/data/municipios.json`): id, nombre,
  alias, estado, ejecutable y subdirectorio del paquete en este repositorio.
- Cada municipio es un paquete Python propio en `municipios/<id>/` con su ejecutable `alc-<id>`.
- `alc <municipio> ARGS` busca `alc-<municipio>` en el PATH y le cede el proceso (`os.execv`): cero coste de
  importar el municipio en el router, y la salida y el código de salida son los del municipio.
- `alc instalar <municipio>` ejecuta `uv tool install "alc-<id> @ git+<repo>#subdirectory=municipios/<id>"`
  (o pipx). Cada municipio queda en su propio entorno aislado; su dependencia `alc-connect` (la librería común)
  viene del mismo repositorio. `ALC_REF=<tag>` fija una versión; `ALC_REGISTRY=<fichero>` usa otro registro.

¿Por qué ejecutables y no plugins importables (entry points)? Porque con `uv tool` cada herramienta tiene su
entorno; meter plugins en el entorno del router obliga a reinstalarlo entero cada vez. Con ejecutables cada
municipio se instala, actualiza o borra solo, y en el futuro podría estar escrito en otro lenguaje.

## Librería común (`alc_connect.core`)

| Módulo | Qué hace |
|---|---|
| `http.py` | Cliente sobre urllib: User-Agent propio, gzip, timeout, reintentos 1 s/2 s solo para 5xx y conexiones caídas, bloqueos (403/429/HTML) sin reintento, registro de reintentos |
| `errors.py` | Errores tipados con código de salida (2 uso, 3 auth, 4 no instalado, 5 bloqueado, 7 API cambiada) |
| `output.py` | JSON en stdout; `{"error": ...}` en stderr; nunca filtra mensajes de excepciones desconocidas |
| `cache.py` | Caché JSON con caducidad, escritura atómica, carpeta de caché del sistema |
| `auth.py` | Contrato `autenticacion` (handoff) |
| `cli_base.py` | argparse con errores JSON, fechas (`hoy`, `mañana`, `DD/MM/AAAA`) en hora de Madrid |

## Novelda: qué hay detrás de cada comando

| Comando | Origen | Peticiones |
|---|---|---|
| `citas servicios` | QSIGE `citaPrevia/centrosNoProvincia` + `servicios/centro/{id}` | 2 (o 0 con caché) |
| `citas dias` | `citaPrevia/disponible/centro/{c}/servicio/{s}/calendario/tipoDia` | 1 |
| `citas horas` | `citaPrevia/disponible/horas/centro/{c}/servicio/{s}/fecha/{MMDDYYYY}` | 1 |
| `citas reservar --confirmar` | `POST alta/citaPrevia` (experimental) | 2 |
| `tramites` | sede `PTS_CATSERV`, JSON embebido `dataset_CATSERV` | 1 (o 0 con caché) |
| `tramite ID` | sede `PTS_CATSERV&DETALLE=ID` | 1 |
| `sede acceder` | nada: compone las URL de Cl@ve/certificado | 0 |
| `noticias` / `agenda` | WordPress `wp/v2/posts`, `tribe/events/v1/events` | 1 |
