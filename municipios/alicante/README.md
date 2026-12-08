# alc-alicante

CLI de [ALC Connect](https://github.com/adriaansaeez/alc-connect) para el Ayuntamiento de Alicante / Alacant.
Salida JSON, pensado para agentes (WhatsApp y similares).

```sh
alc instalar alicante          # o: uv tool install "alc-alicante @ git+https://github.com/adriaansaeez/alc-connect#subdirectory=municipios/alicante"
alc-alicante --help            # o: alc alicante --help
```

| Comando | Qué hace | Identificación |
|---|---|---|
| `info` | Capacidades y contacto | no |
| `citas servicios [--area]` | 18 áreas y sus gestiones con cita previa (código `ÁREA-GESTIÓN`, días a la vista, si es solo por teléfono) | no |
| `citas gestion GESTION` | Qué se atiende en una gestión, oficina, si pide motivo | no |
| `citas dias GESTION [--desde]` | Días con hueco (pregunta día a día, como el calendario de la web; sin fines de semana) | no |
| `citas horas GESTION -f FECHA` | Horas libres de un día | no |
| `citas proxima GESTION` | Primer día con hueco y sus horas | no |
| `citas reservar GESTION -f --hora --documento --nombre --apellido1 [--apellido2] --telefono --email [--motivo] [--confirmar]` | Pide la cita y devuelve el **código de cita**; sin `--confirmar` solo simula | no (pide DNI/NIE, teléfono y correo) |
| `citas consultar --codigo --documento` | Datos de una cita | código + documento |
| `citas anular --codigo --documento [--confirmar]` | Anula; sin `--confirmar` solo simula | código + documento |
| `tramites [PALABRAS] [--area]` | Busca en el catálogo de servicios de la sede | no |
| `tramite ID` | Ficha: descripción, documentación, lugares, documentos y enlace al trámite online | handoff si es online |
| `areas` | Áreas del catálogo | no |
| `sede secciones` / `sede acceder SECCION` | Carpeta ciudadana (padrón, tributos, multas, expedientes), oficina tributaria... | handoff (Cl@ve o certificado) |
| `sede estado-clave` | Comprueba si el acceso con Cl@ve de la sede funciona ahora mismo | no |
| `tramitar lista` / `tramitar plan ID [--navegador ninguno\|agente\|cli]` | Trámites que se pueden hacer con navegador y su plan (sin navegador: el enlace) | la persona, en el navegador |
| `tramitar iniciar\|estado\|rellenar\|pulsar\|captura\|cerrar` | El CLI mueve el navegador (extra `navegador`; local, CDP o Browserbase con vista en directo). Piloto: `empadronamiento` | Cl@ve y firma las hace la persona |
| `edictos [--municipales \| --otros] [--buscar]` | Tablón de anuncios y edictos (RSS oficial) | no |
| `inhabiles [--anio] [-f FECHA]` | Días inhábiles; con `-f`, si ese día es hábil y el siguiente hábil (plazos) | no |
| `noticias [-n] [--buscar]` | Últimas noticias de alicante.es | no |
| `agenda [--desde] [--hasta] [--buscar]` | Agenda municipal (hoy, semana y mes) | no |

Una gestión de cita previa se nombra por su código (`T-D` es Tesorería > Certificados de no débitos, `S-H` es
SAIC > C/ Portugal 17 mañana, trámites municipales) o por palabras de su nombre (`tesoreria no debitos`).

## Cómo funciona por dentro (investigado el 8 dic 2026)

- **Cita previa** (`citaprevia.alicante.es/citaprevia/`): app Angular del propio ayuntamiento con API JSON anónima en
  `/citaprevia/api`: `servicio`, `cola?idServicio=`, `tipos-documento`, `citas-disponibles?idServicio&idCola&fecha`,
  `crear-cita-previa`, `consultar-cita-previa`, `cancelar-cita-previa`. No hay endpoint de días: la web pregunta día
  a día. Las gestiones con `colaRestringida` (altas de padrón en Labradores, Inmigración, parte de Urbanismo) solo se
  piden por teléfono (010 / 900 153 862): el CLI lo dice y no consulta horas.
  La cita se identifica con **código de cita + documento**; no hay PIN ni cuenta.
- **Sede electrónica** (`sedeelectronica.alicante.es`): PHP propia (no Gestiona ni TAO). Catálogo en
  `/servicios.php`, edictos en RSS (`/rss/rss20/edictos.rss`, ISO-8859-1), días inhábiles en `/inhabiles.php`.
- **Fichas de trámite**: `www.alicante.es/es/node/<id>` (Drupal 7, campos `field-tramite-*`). El trámite online es
  casi siempre el tramitador BPM (`bpm.alicante.es/OAC/TramitadorExt.jsp?texpcod=...&useClave=true`).
- **Autenticación**: la Carpeta Ciudadana (`/carpeta-ciudadana/identifica-clave.php`) genera una petición SAML
  (SimpleSAMLphp) hacia `pasarela.clave.gob.es/Proxy2/ServiceProvider`: Cl@ve Móvil/PIN, DNIe/certificado,
  Cl@ve permanente o eIDAS. El 8 dic 2026 la pasarela mostraba la pantalla de elegir método (funciona). El CLI
  nunca se identifica en nombre de nadie: devuelve el enlace en `autenticacion.url` (código de salida 0 con el
  objeto, o 3 cuando el comando no puede seguir sin identificación).
- **Web** (`www.alicante.es`): Drupal 7 sin API; noticias y agenda se leen de sus listados HTML.

Pruebas: `uv run pytest municipios/alicante` (sin red, con respuestas reales capturadas) y
`ALC_LIVE=1 uv run pytest municipios/alicante -m live` contra las webs reales.
