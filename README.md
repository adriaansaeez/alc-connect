# ALC Connect (Alicante Connect)

[![CI](https://github.com/adriaansaeez/alc-connect/actions/workflows/ci.yml/badge.svg)](https://github.com/adriaansaeez/alc-connect/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Trámites de los ayuntamientos de la provincia de Alicante desde la terminal. `alc` es un **router**: tú instalas
solo el CLI del municipio que necesitas (`alc instalar novelda`) y `alc novelda ...` lo ejecuta. Todo comando
imprime JSON, así que un agente (por ejemplo, un asistente de WhatsApp) lo usa igual de fácil que una persona, y
mucho más rápido y fiable que rascando la web.

> **No oficial.** No está afiliado a ningún ayuntamiento. Habla con las mismas APIs públicas que usan sus webs,
> igual que lo haría tu navegador antes de identificarte. Esas APIs no están documentadas y pueden cambiar.

Inspirado en la estructura y las reglas de [renfe-cli](https://github.com/luisgonzaleznf/renfe-cli): salida JSON
estable, errores con código de salida, reintentos solo de fallos puntuales, caché local y cortesía con el servidor.

## Municipios

| Municipio | Estado | Qué puede hacer |
|---|---|---|
| Novelda | **disponible** (0.1) | Cita previa (servicios, días y horas libres; reservar en experimental), catálogo de 100+ trámites de la sede con su ficha, enlaces de identificación a la carpeta ciudadana, noticias y agenda |
| Monforte del Cid | **disponible** (0.1) | Cita previa sin identificarse (servicios, agendas, días y horas libres; reservar en experimental), catálogo de ~100 trámites de la sede Gestiona con documentos y normativa, tablón, enlaces Cl@ve a la carpeta ciudadana, estado de Cl@ve, noticias y agenda |
| Aspe | **disponible** (0.1) | Catálogo de 78 trámites de la sede con su ficha, enlaces Cl@ve/certificado a la carpeta ciudadana (padrón, recibos, notificaciones...), pistas de pádel y tenis libres por día, oficinas y cómo pedir cita (no hay cita previa online), noticias |

Además de los municipios hay un CLI **general** (`alc-base`, en `general/base/`) para trámites del Estado que son
iguales en cualquier pueblo: DNI y pasaporte (requisitos, tasas, cuándo renovar, enlace a la cita previa con los
datos comprobados), consulta pública del Catastro y un catálogo de trámites de DGT, AEAT, Seguridad Social, SEPE,
Justicia y extranjería con su enlace oficial. Se instala igual: `alc instalar base`, y se usa como `alc base ...`
(ver [general/base/README.md](general/base/README.md)).

`alc municipios` da la lista al día, con lo que tienes instalado.

## Instalación

Necesitas Python 3.11 o posterior y [uv](https://docs.astral.sh/uv/) (o pipx).

```sh
uv tool install git+https://github.com/adriaansaeez/alc-connect   # el router: `alc`
alc instalar novelda                                               # solo el CLI de Novelda: `alc-novelda`
alc novelda info
```

Cada municipio es un paquete independiente (`municipios/<id>/`), con su propia versión y su propio ejecutable
(`alc-novelda`). El router no lo importa: lo ejecuta, como `git` con sus subcomandos. Así no cargas código de
ayuntamientos que no usas, cada municipio se actualiza por separado y el router arranca en ~70 ms.
También puedes instalar un municipio sin el router:
`uv tool install "alc-novelda @ git+https://github.com/adriaansaeez/alc-connect#subdirectory=municipios/novelda"`.

En una terminal, `alc` sin argumentos muestra el rótulo y, debajo, un dibujo de pixel art sin fondo con el azul y
blanco de la bandera de Alicante: la Senyera, el castillo de Santa Bárbara, la playa con palmeras, la uva del
Vinalopó y el turrón de Xixona. Está en `scripts/make_banner.py` (que también convierte cualquier imagen a la misma
paleta: `uv run --with pillow scripts/make_banner.py --imagen logo.png`). Solo aparece para personas: en una tubería
o para un agente la salida sigue siendo JSON puro. `NO_COLOR=1` lo deja sin color y `ALC_NO_BANNER=1` lo quita.

## Inicio rápido (Novelda)

```sh
alc novelda citas servicios                         # qué se puede pedir con cita previa en la OMAC
alc novelda citas proxima registro                  # primer día con hueco y sus horas
alc novelda citas horas 10 --fecha 2026-12-09       # horas libres para certificados digitales ese día
alc novelda tramites empadronamiento --online       # buscar en el catálogo de la sede
alc novelda tramite 09.01.01.02.S1                  # ficha: requisitos, plazos, tasas, nivel de identificación
alc novelda sede acceder padron                     # enlace Cl@ve / certificado para el certificado de empadronamiento
alc novelda sede estado-clave                       # ¿funciona ahora mismo el acceso con Cl@ve?
alc novelda noticias -n 5
alc novelda agenda --desde hoy
```

Ejemplo real (salida de `alc novelda citas proxima registro`, 8 dic 2026, recortado):

```json
{
  "municipio": "novelda",
  "centro": {"id": 1, "nombre": "Ayuntamiento de Novelda"},
  "servicio": {"id": 9, "nombre": "REGISTRO"},
  "fecha": "2026-12-09",
  "count": 9,
  "horas": [
    {"hora": "08:30", "id_periodo": 301, "terminal": 1, "fecha_servidor": "09/12/26"},
    {"hora": "09:00", "id_periodo": 301, "terminal": 1, "fecha_servidor": "09/12/26"}
  ],
  "notice": null,
  "otros_dias_libres": ["2026-12-10", "2026-12-11", "2026-12-14"],
  "reintentos": []
}
```

## Autenticación (lo importante para agentes)

Muchos trámites exigen identificarse con **Cl@ve** o **certificado digital**. Un agente de WhatsApp no tiene (ni
debe tener) las credenciales de la persona, así que ALC Connect usa **autenticación delegada (handoff)**: el CLI
nunca se identifica; cuando hace falta, devuelve un objeto `autenticacion` con la URL exacta donde la persona se
identifica y sigue el trámite en su navegador:

```json
"autenticacion": {
  "requerida": true, "nivel": "alto", "metodos": ["clave", "certificado"], "modo": "handoff",
  "url": "https://sede.novelda.es/sta/CarpetaPrivate/Clave2Request?APP_CODE=STA&PAGE_CODE=DATOS_HABITANTE",
  "alternativas": [{"metodo": "certificado", "url": "https://sede.novelda.es/sta/CarpetaPrivate/Certificate?..."}],
  "caduca_sesion_segundos": 1200,
  "instrucciones": "Abre este enlace para entrar en «Datos del padrón...» con Cl@ve...",
  "despues": "La sesión de la sede caduca a los 20 minutos sin actividad."
}
```

El agente reenvía `url` e `instrucciones` tal cual. Antes puede llamar a `sede estado-clave`: el 7 dic 2026 la
pasarela Cl@ve rechazaba las peticiones de la sede de Novelda (error 202002, su sello electrónico renovado no está
dado de alta en Cl@ve), así que el único acceso que funcionaba era el certificado digital. Cl@ve Móvil y el certificado instalado en el móvil funcionan
desde el navegador del teléfono, así que el flujo cabe en una conversación de WhatsApp. Los modos siguientes
(certificado local, apoderamiento) están analizados en [docs/autenticacion.md](docs/autenticacion.md).

### Tramitar con navegador (opcional)

**El agente que tiene navegador tramita; el que no, da el enlace.** Con `tramitar` el agente declara qué
navegador tiene (`--navegador ninguno|agente|cli`) y el CLI le da el plan adecuado. Con `cli`, el propio CLI
mueve un navegador (local, remoto por CDP o Browserbase) con Playwright y devuelve una URL de **vista en
directo** para mandarla por WhatsApp: la persona se identifica con Cl@ve y firma ella misma ahí, y el agente
rellena el formulario con los datos que ella le dio.

```sh
alc instalar alicante --navegador                          # extra opcional: Playwright
alc alicante tramitar plan empadronamiento --navegador agente
alc alicante tramitar iniciar empadronamiento               # sesión + vista en directo
```

El CLI nunca escribe credenciales, nunca pulsa «Firmar» y no envía nada sin `--confirmar`. Hay riesgos de
privacidad (un navegador en la nube ve la sesión de la persona) y legales que conviene leer antes de usarlo con
gente real: **[docs/tramitar.md](docs/tramitar.md)**. Piloto: certificado de empadronamiento de Alicante.

## Salida y errores

stdout es siempre un documento JSON. Los errores van a stderr como `{"error": {...}}`, con estos códigos:

| Código | Significado |
|---|---|
| `0` | ok; mira `notice` |
| `1` | error interno (solo se muestra el tipo) |
| `2` | uso: argumentos, fecha, servicio o municipio desconocido, petición rechazada |
| `3` | hace falta identificarse: el error trae `autenticacion` (ver arriba) |
| `4` | el CLI del municipio no está instalado: el error trae `instalar` |
| `5` | bloqueado (403/429, página anti-bots) o servicio caído (5xx, timeout) tras los reintentos |
| `6` | `tramitar`: no hay navegador (falta Playwright, el proveedor o la sesión); vuelve al enlace |
| `7` | la web del ayuntamiento cambió (respuesta con forma inesperada) |

Las salidas que hacen peticiones incluyen `reintentos`: una entrada por petición que falló una vez y se repitió.

## Rendimiento y cortesía

- Sin dependencias: router y librería común usan solo la librería estándar de Python. `alc municipios` tarda
  ~70 ms y un comando local de Novelda ~140 ms (medido el 7 dic 2026).
- Se identifica con su propio User-Agent (`alc-connect/<versión>`), no se hace pasar por un navegador.
- Reintenta solo fallos puntuales (500, 502, 503, 504, conexión caída), 3 intentos con 1 s y 2 s de pausa. Nunca
  reintenta un bloqueo, una página anti-bots ni un timeout.
- Caché de un día para lo que casi no cambia (servicios de cita previa, catálogo de trámites; ~140 KB que llegan
  en una sola petición). `--refrescar` la ignora y `ALC_NO_CACHE=1` la desactiva.
- Nunca reserva nada sin `--confirmar`.

## Estructura

```
src/alc_connect/          router `alc` y registro de municipios (data/municipios.json)
src/alc_connect/core/     librería común: http, errores, salida, caché, auth (handoff), cli_base
src/alc_connect/tramitar/  modo «tramitar»: planes y salvaguardas (stdlib), sesiones (local/CDP/Browserbase), navegador.py (Playwright, opcional)
src/alc_connect/plataformas/  código por plataforma, reutilizable: gestiona.py (sedes *.sedelectronica.es), sta.py (sedes TAO/T-Systems), deporsite.py (reservas deportivas), wordpress.py
municipios/novelda/       paquete alc-novelda: citas.py (QSIGE), sede.py (configuración sobre plataformas.sta), web.py (WordPress)
municipios/monforte/      paquete alc-monforte: solo configuración sobre plataformas.gestiona
municipios/aspe/          paquete alc-aspe: sede.py (config. STA), deportes.py (config. Deporsite), oficinas.py, web.py
docs/                     arquitectura, autenticación, tramitar con navegador, cómo añadir un municipio
```

## Desarrollo

```sh
git clone https://github.com/adriaansaeez/alc-connect && cd alc-connect
uv sync
uv run alc municipios
uv run alc-novelda citas servicios
uv run pytest            # sin red: HTTP simulado
```

Las pruebas nunca llaman a las webs reales. Añade campos JSON en lugar de renombrarlos o quitarlos: los agentes
los leen. Nunca subas datos personales reales (DNI, PIN, correos), capturas HAR ni certificados.
Para añadir un municipio, ver [docs/nuevo-municipio.md](docs/nuevo-municipio.md).

## Licencia

[MIT](LICENSE).
