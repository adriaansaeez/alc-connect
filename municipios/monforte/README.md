# alc-monforte

CLI de [ALC Connect](https://github.com/adriaansaeez/alc-connect) para el Ayuntamiento de Monforte del Cid. Salida JSON.

```sh
alc instalar monforte          # o: uv tool install "alc-monforte @ git+https://github.com/adriaansaeez/alc-connect#subdirectory=municipios/monforte"
alc-monforte --help
```

La sede es **esPublico Gestiona** (`monfortedelcid.sedelectronica.es`). Todo el código de la sede está en
`alc_connect.plataformas.gestiona` y sirve tal cual para cualquier otro ayuntamiento con Gestiona: un CLI nuevo
solo necesita la URL de su sede (ver `src/alc_monforte/cli.py`).

| Comando | Qué hace | Identificación |
|---|---|---|
| `info` | Capacidades y contacto del ayuntamiento | no |
| `citas servicios` | Servicios y agendas de cita previa, con horario y primer día disponible | no |
| `citas dias AGENDA` | Días con hueco | no |
| `citas horas AGENDA -f FECHA` | Horas libres | no |
| `citas proxima AGENDA` | Primer día con hueco y sus horas | no |
| `citas reservar AGENDA -f FECHA --hora HH:MM --nif --nombre --apellido1 [...] [--confirmar]` | **Experimental.** Sin `--confirmar` recorre el asistente hasta el último paso y no envía nada | no (pide DNI y nombre). La simulación elige día y hora en la sede, que puede apartar ese hueco unos minutos |
| `citas consultar --nif --numero` | **Experimental.** Ver una cita con el número de cita | número de cita |
| `tramites [PALABRAS] [--online]` | Busca en el catálogo de la sede (100+ trámites) | no |
| `tramite ID\|NOMBRE` | Ficha: descripción, requisitos, documentos (obligatorios/opcionales, validez), plazos, normativa | handoff Cl@ve si es online |
| `tablon [--buscar]` | Anuncios del tablón | no |
| `sede secciones` / `sede acceder SECCION` | Enlaces a la carpeta ciudadana (padrón, expedientes, notificaciones, registros, borradores...) | handoff Cl@ve |
| `sede estado-clave` | Comprueba si el acceso con Cl@ve de la sede funciona ahora mismo | no |
| `noticias` / `agenda` | Noticias y eventos de monfortedelcid.es (WordPress) | no |

`AGENDA` es el id o parte del nombre de la agenda (`'certificado empadronamiento'`, `altas`, `'certificados digitales'`).
Agendas el 8 dic 2026: *Servicio de certificados digitales*, *Padrón Municipal de Habitantes* (certificado de
empadronamiento/renovación/modificación; altas y cambios de domicilio, cita individual) y *Territorio y Servicios*.

## Cómo funciona por dentro

- La sede es Apache Wicket: los enlaces `?x=...` son opacos y caducan con la sesión, pero hay rutas estables:
  `/dossier` (catálogo), `/catalog/t/<uuid>` (ficha), `/catalog/tw/<uuid>` (tramitar, pide Cl@ve), `/citaprevia`,
  `/micitaprevia`, `/board`, `/census`, `/expedientes`, `/enotifications`...
- La cita previa no pide identificación. El asistente de 4 pasos (servicio → agenda → día y hora → datos) se
  recorre con las mismas peticiones Ajax que el navegador (POST con `Wicket-Ajax: true`, que responde con
  `Ajax-Location`), con cookies de sesión en memoria. Los `radioNN` cambian en cada página, así que servicios y
  agendas se reconocen por el uuid que la web pone en la etiqueta.
- El acceso a la carpeta ciudadana solo ofrece **Cl@ve** (dentro de Cl@ve se puede usar certificado o DNIe). El
  CLI nunca se identifica: devuelve la ruta estable y, al volver de Cl@ve, la sede deja a la persona en esa sección.
