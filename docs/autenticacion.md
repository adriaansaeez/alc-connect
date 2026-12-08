# Autenticación en ALC Connect

La parte difícil de automatizar trámites municipales no es leer la web: es que la mayoría de trámites con efectos
(certificados, registro electrónico, expedientes, notificaciones) exigen que **la persona** se identifique con
Cl@ve o con un certificado reconocido (nivel de seguridad «alto» en la sede de Novelda). Este documento recoge
cómo funciona eso en Novelda, qué hace ALC Connect hoy y qué modos están previstos.

## Cómo se identifica la sede de Novelda (observado el 7 dic 2026)

- Plataforma TAO «sta» (T-Systems). Las páginas privadas viven bajo `/sta/CarpetaPrivate/`.
- Al pedir una página privada (`CarpetaPrivate/Login?APP_CODE=STA&PAGE_CODE=<página>`), la sede ofrece dos
  caminos:
  - **Cl@ve**: `CarpetaPrivate/Clave2Request?...` redirige a la pasarela Cl@ve 2.0 del Estado (Cl@ve PIN,
    Cl@ve Móvil, Cl@ve permanente, DNIe/certificado vía Cl@ve). Al volver, la sede crea su sesión.
  - **Certificado**: `CarpetaPrivate/Certificate?...` pide certificado de cliente TLS (mTLS) al navegador.
- La sesión de la sede caduca a los 1200 s sin actividad (`sta.sessionTimeOut.seconds` en la propia página).
- Para **firmar** una solicitud del registro electrónico, la sede usa AutoFirma (o Cl@ve Firma). Identificarse
  no basta para presentar: la firma es un paso aparte en el dispositivo de la persona.
- La cita previa (QSIGE) **no** usa Cl@ve: pide nombre, DNI/NIE y correo, y da un PIN para consultar o anular.
  Por eso un agente sí puede pedir la cita por la persona (con su permiso explícito).

### Estado real (comprobado el 7 dic 2026)

- **Cl@ve no funciona en Novelda.** La sede genera la petición SAML firmada con su sello «AYUNTAMIENTO DE
  NOVELDA» (ACCV, válido del 30/03/2026 al 29/03/2029) y la pasarela `pasarela.clave.gob.es/Proxy2` responde
  `202002 - invalid.connector.samlrequest ... samlengine.untrusted.certificate`: Cl@ve no confía en ese
  certificado, casi seguro porque el ayuntamiento renovó el sello y no lo dio de alta en Cl@ve. No se puede
  arreglar desde fuera; hay que avisar al ayuntamiento (OMAC, 965 60 26 90).
- **El certificado digital sí llega a la sede**: sin certificado, la sede responde con su página «Error 403_7»
  (no se ha seleccionado un certificado reconocido), que es lo esperado. Con un certificado FNMT o DNIe en el
  navegador de la persona, entra.
- `alc-novelda sede estado-clave` repite esa comprobación (pide la petición SAML y se la entrega a la pasarela, sin
  identificar a nadie) para que un agente sepa qué enlace ofrecer.

## Modo 1 (implementado): handoff

El CLI nunca se identifica. Cuando algo lo necesita devuelve un objeto `autenticacion` (ver
`src/alc_connect/core/auth.py` para el contrato) con la URL concreta y unas instrucciones que el agente reenvía:

```
persona ──WhatsApp──> agente ──CLI──> "necesitas Cl@ve: abre <url>"
persona abre <url> en su móvil, se identifica y termina el trámite en la sede oficial
agente sigue con lo que no necesita identificación (cita, requisitos, plazos, documentos)
```

- Comandos que dan el enlace sin más (`sede acceder padron`) salen con código 0.
- Un comando que no puede continuar sin identificación sale con código 3 y el mismo objeto dentro de `error`.
- Ventajas: ninguna credencial ni sesión pasa por el agente; funciona hoy en cualquier móvil (Cl@ve Móvil, o el
  certificado instalado en el móvil); no hay nada que custodiar.
- Límite: el agente no puede leer el resultado (por ejemplo, descargar el certificado de empadronamiento por la
  persona). Lo mejor que puede hacer es llevarla a la página exacta y decirle qué pulsar.

## Modo 2 (implementado, piloto): tramitar en un navegador con la persona

Implementado de forma distinta a lo que se pensó abajo: el CLI no guarda ni presta cookies. La persona se
identifica y firma en un navegador (el del agente, uno local o uno remoto con vista en directo) y el agente
rellena el formulario en ese mismo navegador. Todo está en [tramitar.md](tramitar.md). Lo que sigue es el
análisis original, que sigue valiendo para los riesgos.

### Idea original: sesión delegada con navegador remoto

Para que el agente continúe *después* de que la persona se identifique:

1. El agente pide a un **broker** (servicio propio de ALC Connect) una sesión: el broker abre un navegador aislado
   en el servidor y devuelve un enlace de un solo uso que muestra ese navegador en directo.
2. La persona abre el enlace en su móvil y hace Cl@ve dentro de ese navegador remoto (Cl@ve Móvil funciona bien,
   porque la aprobación llega a la app de su teléfono).
3. El broker detecta la vuelta a la sede, guarda las cookies de esa sesión (máx. 20 min) y se las presta al CLI
   (`alc-novelda --sesion <id> ...`) para leer el padrón, descargar un justificante, consultar expedientes...
4. Al terminar, o a los 20 minutos, se destruye todo.

Riesgos y condiciones antes de construirlo: es custodiar una sesión con la identidad de alguien. Hace falta
consentimiento explícito y por trámite, cifrado, borrado verificable, registro de qué se hizo, y revisar las
condiciones de uso de Cl@ve y el RGPD (el ayuntamiento es responsable del tratamiento de esos datos). El
certificado con mTLS no se puede delegar así (la clave privada no sale del dispositivo); solo Cl@ve.

## Modo 3 (previsto): certificado local

Cuando el CLI corre en el ordenador de la persona (no en WhatsApp), puede usar su certificado `.p12` para el
camino `CarpetaPrivate/Certificate` (mTLS) y trabajar con la sesión directamente:
`alc-novelda --certificado ~/cert.p12 sede padron certificado`. Necesita gestionar la contraseña del
certificado de forma segura (llavero del sistema) y no guardarlo nunca en la caché.

## Modo 4 (a estudiar): representación

Una gestoría o asociación con su propio certificado, inscrita como apoderada en el Registro Electrónico de
Apoderamientos (REA), puede presentar trámites en nombre de la persona. Encaja con un agente «profesional», pero
es un modelo de negocio y legal distinto.

## Resumen para quien integra un agente

- Lee `autenticacion` en cualquier salida (y en `error` con código 3).
- Si `requerida` es `true`, manda `url` e `instrucciones` a la persona; no intentes rellenar formularios de
  identificación ni pedir contraseñas o PIN de Cl@ve por chat.
- Para la cita previa, pide confirmación expresa antes de `--confirmar`, y recuerda a la persona que guarde el
  PIN que recibirá.
