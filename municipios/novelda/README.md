# alc-novelda

CLI de [ALC Connect](https://github.com/adriaansaeez/alc-connect) para el Ayuntamiento de Novelda. Salida JSON.

```sh
alc instalar novelda          # o: uv tool install "alc-novelda @ git+https://github.com/adriaansaeez/alc-connect#subdirectory=municipios/novelda"
alc-novelda --help
```

| Comando | Qué hace | Identificación |
|---|---|---|
| `info` | Capacidades y contacto del ayuntamiento | no |
| `citas servicios` | Centros y servicios con cita previa en la OMAC | no |
| `citas dias SERVICIO [--todos]` | Días con hueco | no |
| `citas horas SERVICIO -f FECHA` | Horas libres | no |
| `citas proxima SERVICIO` | Primer día con hueco y sus horas | no |
| `citas reservar ... [--confirmar]` | **Experimental.** Pide la cita; sin `--confirmar` solo simula | no (pide DNI, nombre, correo) |
| `citas consultar --nif --pin` | **Experimental.** Tus citas | PIN de la cita |
| `tramites [PALABRAS] [--area] [--online]` | Busca en el catálogo de la sede | no |
| `tramite ID` | Ficha completa y enlace para tramitar online | handoff si es online |
| `areas` | Áreas del catálogo | no |
| `sede secciones` / `sede acceder SECCION` | Enlaces a la carpeta ciudadana (padrón, expedientes, notificaciones...) | handoff (Cl@ve o certificado) |
| `noticias [-n] [--buscar]` | Noticias de novelda.es | no |
| `agenda [--desde] [--hasta]` | Eventos de la agenda municipal | no |

Servicios de cita previa (7 dic 2026): 10 Certificados digitales, 14 Padrón: altas y cambios de domicilio,
11 Padrón: certificado colectivo/renovación/confirmación, 9 Registro, 21 Registro con pago de tasa.
