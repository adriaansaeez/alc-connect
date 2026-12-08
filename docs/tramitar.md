# Modo «tramitar»: el agente hace el trámite con la persona, en un navegador

Regla de oro: **el agente que tiene navegador tramita; el que no, da el enlace.** En los dos casos la persona se
identifica y firma ella misma.

| Quien llama | `--navegador` | Qué hace el CLI |
|---|---|---|
| Agente sin navegador (p. ej. un bot de WhatsApp sencillo) | `ninguno` (o `auto` sin nada configurado) | `tramitar plan` devuelve el enlace (`autenticacion.url`), los datos que conviene tener preparados y las reglas. Lo de siempre. |
| Agente con su propio navegador (Claude con navegador, un agente con Playwright propio...) | `agente` | `tramitar plan` devuelve los pasos (quién hace cada uno), la URL de inicio, los dominios de identificación y de la sede, los datos que pedir y las reglas. El agente mueve su navegador. |
| Agente sin navegador propio, pero con un navegador para el CLI | `cli` (o `auto` con un proveedor remoto configurado) | El CLI mueve el navegador con Playwright: `iniciar`, `estado`, `rellenar`, `pulsar`, `captura`, `cerrar`. Si es remoto, devuelve la URL de **vista en directo** para mandarla por WhatsApp. |

`ALC_NAVEGADOR` hace lo mismo que `--navegador`. En modo `auto`, el CLI solo elige `cli` si Playwright está
instalado **y** hay un navegador remoto configurado; `agente` nunca se adivina, lo declara el agente.

## Instalación

El núcleo sigue sin dependencias. El modo `cli` necesita el extra opcional `navegador` (Playwright):

```sh
alc instalar alicante --navegador     # = uv tool install "alc-alicante[navegador] @ git+...#subdirectory=municipios/alicante"
playwright install chromium           # solo para el proveedor `local`
```

Proveedores de navegador para el modo `cli` (`--proveedor`, o se adivina por el entorno):

| Proveedor | Configuración | Vista en directo |
|---|---|---|
| `browserbase` | `BROWSERBASE_API_KEY` (y opcional `BROWSERBASE_PROJECT_ID`, `BROWSERBASE_REGION`, por defecto `eu-central-1`) | Sí: `debuggerFullscreenUrl` de Browserbase. La persona ve y usa ese navegador desde el móvil. `ALC_NAVEGADOR_MOVIL=1` lo pone a 360×800. |
| `cdp` | `ALC_NAVEGADOR_CDP=ws://...` (cualquier navegador remoto con Chrome DevTools Protocol) | Solo si la das en `ALC_NAVEGADOR_VISTA` |
| `local` | nada (Chromium de Playwright o `ALC_CHROMIUM`) | No hace falta: la ventana se abre en el ordenador de la persona. No sirve para WhatsApp. |

La sesión dura 20 minutos (`ALC_TRAMITAR_MINUTOS`, de 5 a 60), lo mismo que la sesión de una sede STA.

## Recorrido (modo `cli`, piloto de Alicante)

```sh
alc alicante tramitar plan empadronamiento --navegador cli
alc alicante tramitar iniciar empadronamiento
#  -> sesion.id = s-1a2b3c..., sesion.vista_en_directo = https://...,
#     estado.fase = identificacion, mensaje_para_la_persona = "Abre este enlace ... identifícate tú ..."
alc alicante tramitar estado s-1a2b3c...        # repetir cada 20-30 s hasta fase = formulario
#  -> campos: [{ref, etiqueta, tipo, obligatorio, opciones, valor}], botones: [{texto, firma, presenta}]
alc alicante tramitar rellenar s-1a2b3c... --datos '{"finalidad": "Ayudas"}'
alc alicante tramitar captura s-1a2b3c...       # PNG para enseñárselo a la persona
alc alicante tramitar pulsar s-1a2b3c... Siguiente
alc alicante tramitar pulsar s-1a2b3c... Enviar solicitud --confirmar   # solo tras el «sí» de la persona
#  -> fase = firma: la persona firma ella misma en la vista en directo; luego fase = justificante
alc alicante tramitar cerrar s-1a2b3c...
```

Fases que devuelve `estado`: `identificacion` (Cl@ve, eIDAS, FNMT: el CLI no lee ni escribe nada ahí),
`formulario`, `firma`, `justificante`, `pagina` (sede sin formulario) y `fuera` (otra web: parar y preguntar).
Cada estado trae `siguiente`, una frase con lo que toca hacer.

Los campos del formulario **no están escritos a mano**: se leen en vivo (etiqueta, tipo, opciones, obligatorio),
porque detrás de Cl@ve no se puede mirar sin identificarse y las sedes cambian. El agente los rellena por `ref`
o por etiqueta.

## Salvaguardas que pone el CLI (no dependen del agente)

- En las páginas de identificación no se lee el formulario, no se escribe y no se hacen capturas.
- Nunca rellena campos de contraseña, PIN, códigos de verificación, tarjeta o IBAN (aunque el agente lo pida).
- Nunca pulsa botones de firma («Firmar», «AutoFirma», «Cl@ve Firma»).
- Los botones que presentan algo (enviar, presentar, registrar, solicitar, pagar, aceptar...) exigen
  `--confirmar`, que el agente solo debe pasar tras el «sí» expreso de la persona.
- Adjuntar archivos lo hace la persona en la vista en directo.
- La URL de conexión del navegador (en Browserbase lleva una clave) no sale nunca en la salida; se guarda en un
  fichero 0600 que `cerrar` borra junto con el perfil y las capturas. Una sesión caducada se cierra sola al usarla.
- Código de salida 6 (`navegador_no_disponible`) si no hay Playwright, proveedor o sesión: el agente vuelve al
  enlace de `autenticacion.url`.

## Riesgos legales y de privacidad (léelo antes de ofrecerlo a nadie)

Esto **no** es asesoramiento jurídico; antes de ponerlo en producción con personas reales, revísalo con alguien
que sepa de protección de datos y de administración electrónica.

- **La identidad es de la persona.** Cl@ve y el certificado identifican a quien los usa; la Ley 39/2015 y las
  condiciones de Cl@ve exigen que se identifique el interesado (o su representante acreditado). Por eso el agente
  nunca introduce credenciales ni firma: si lo hiciera, estaría actuando en nombre de otro sin apoderamiento.
  Para actuar en nombre de alguien de forma legal está el apoderamiento (REA), ver `docs/autenticacion.md`.
- **Navegador remoto = tercero en medio.** Con Browserbase (o cualquier navegador en la nube) la sesión de la
  sede, las páginas con datos personales (padrón, domicilio, quizá menores) y lo que la persona teclee pasan por
  los servidores de ese proveedor. Bajo el RGPD quien ofrezca el agente es responsable (o encargado) de ese
  tratamiento: necesita base jurídica, información clara a la persona, un contrato de encargado con el proveedor,
  y que los datos se queden en la UE (por eso la región por defecto es `eu-central-1`) o con garantías de
  transferencia. Desactiva la grabación de sesiones del proveedor si la tiene.
- **Lo que la persona teclea en la vista en directo** (DNI, fecha de validez en Cl@ve Móvil) lo ve el navegador
  remoto. El CLI no lo lee, pero el proveedor podría registrarlo. Explícaselo a la persona o usa el proveedor
  `local` cuando esté delante de su ordenador.
- **Consentimiento por trámite.** Pide permiso expreso antes de empezar y antes de enviar; enseña siempre lo que
  se va a presentar. Un envío equivocado a una administración tiene efectos (plazos, recursos).
- **Minimización.** Pide solo los datos de la lista `datos`, no los guardes después, borra capturas y cierra la
  sesión. No reutilices datos de una persona en otra conversación.
- **Teclado en el móvil.** Browserbase avisa de que el teclado del móvil en la vista en directo no está
  soportado oficialmente; Cl@ve Móvil pide teclear el DNI. Pruébalo con tu móvil antes de prometerlo: si falla,
  vuelve al enlace (modo handoff), que siempre funciona.
- **Términos de uso de las sedes.** Ninguna sede prohíbe expresamente usar un navegador automatizado con la
  persona delante, pero algunas tienen protección anti-bots. El CLI va despacio (una acción por comando) y se
  detiene si sale de la sede.

## Añadir un trámite

En el paquete del municipio, un `Tramite` en `tramitar.py` (id, URL de inicio, dominios de la sede, si pide
firma, datos a preparar) y `tramitar_cli.add_parser(sub, TRAMITES)` en su `cli.py`. Añade `"tramitar"` a sus
`capacidades` en `src/alc_connect/data/municipios.json` y el extra `navegador` a su `pyproject.toml`.
