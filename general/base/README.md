# alc-base

CLI general de [ALC Connect](https://github.com/adriaansaeez/alc-connect): trámites del Estado que no dependen del
ayuntamiento, igual para Novelda que para Monforte. Salida JSON, como el resto de CLIs.

```sh
alc instalar base             # o: uv tool install "alc-base @ git+https://github.com/adriaansaeez/alc-connect#subdirectory=general/base"
alc base --help
```

| Comando | Qué hace | Red | Identificación |
|---|---|---|---|
| `info` | Capacidades | no | no |
| `documento validar DNI/NIE` | Comprueba la letra de un DNI o NIE | no | no |
| `dni requisitos [--caso]` | Documentos, tasa (12 €) y exenciones: renovación, primera, pérdida, cambio de datos | no | no |
| `dni renovar --caduca FECHA` | Si ya se puede renovar (últimos 180 días) y desde cuándo | no | no |
| `dni validez --nacimiento F [--expedicion F]` | Años de validez y fecha de caducidad de uno nuevo | no | no |
| `dni cita [--numero --equipo --validez --soporte] [--perdida]` | Comprueba los datos que pide la cita previa y da el enlace | no | handoff (datos del DNI + captcha, o DNIe) |
| `dni oficinas` | Enlaces al mapa oficial de oficinas de expedición | no | no |
| `pasaporte ...` | Lo mismo para el pasaporte (30 €, renovable en los últimos 12 meses) | no | handoff |
| `catastro rc REFERENCIA` | Inmueble (20 caracteres) o parcela (14): dirección, uso, m², año | sí | no (titular y valor: handoff) |
| `catastro direccion PROV MUNI CALLE NUM` | Inmuebles de un portal; si el número no existe, los cercanos | sí | no |
| `catastro coordenadas LAT LON` | Parcela en un punto (la ubicación que manda alguien por WhatsApp) | sí | no |
| `catastro municipios PROV` / `catastro calles PROV MUNI [TEXTO]` | Callejero del Catastro | sí | no |
| `tramites [PALABRAS] [--categoria]` | Catálogo de trámites del Estado: DGT, AEAT, Seguridad Social, SEPE, Justicia, extranjería | no | — |
| `tramite ID` | Ficha con el enlace oficial y el handoff de identificación | no | handoff si hace falta |

## Por qué la cita del DNI es un enlace y no una reserva

La cita previa de DNI y pasaporte (www.citapreviadnie.es, Policía Nacional) no tiene API. Para entrar pide el
número con letra, el equipo de expedición, la fecha de validez, el número de soporte y un **captcha** (o el DNIe en
un lector). ALC Connect no resuelve captchas ni se identifica por nadie, así que `dni cita` hace lo útil para un
agente: comprueba en local esos datos (la letra, el formato del soporte y de la fecha) para que la persona no falle
en la web, y devuelve el enlace con instrucciones en el objeto `autenticacion` de siempre.

Fuentes de requisitos, tasas y validez (comprobadas el 8 dic 2026): interior.gob.es y dnielectronico.es; los
enlaces van en la salida de cada comando.
