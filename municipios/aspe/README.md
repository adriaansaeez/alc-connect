# alc-aspe

CLI de [ALC Connect](https://github.com/adriaansaeez/alc-connect) para el Ayuntamiento de Aspe. Salida JSON.

```sh
alc instalar aspe          # o: uv tool install "alc-aspe @ git+https://github.com/adriaansaeez/alc-connect#subdirectory=municipios/aspe"
alc-aspe --help
```

| Comando | Qué hace | Identificación |
|---|---|---|
| `info` | Capacidades y contacto del ayuntamiento | no |
| `tramites [PALABRAS] [--area] [--familia] [--online]` | Busca en el catálogo de la sede (por nombre, descripción o código) | no |
| `tramite ID` | Ficha completa (finalidad, documentos, nivel de identificación) y enlace para tramitar | handoff si es online |
| `areas` | Áreas y familias del catálogo | no |
| `sede secciones` / `sede acceder SECCION` | Carpeta ciudadana: padrón, expedientes, recibos, autoliquidaciones, notificaciones... | handoff (Cl@ve o certificado) |
| `sede estado-clave` | Comprueba si el acceso con Cl@ve de la sede funciona ahora mismo | no |
| `deportes lista` | Deportes con reserva por internet (pádel, tenis) | no |
| `deportes disponibilidad DEPORTE [-f FECHA] [--todas]` | Franjas libres de cada pista ese día | no |
| `deportes proxima DEPORTE [--dias 3]` | Primer día con alguna pista libre | no |
| `deportes reservar DEPORTE [-f] [--hora]` | Enlace para reservar con tu usuario de deportes | handoff (usuario de aspe.deporsite.net) |
| `oficinas` | Atención presencial: dirección y horario | no |
| `citas` | Cómo pedir cita: **Aspe no tiene cita previa por internet** | no |
| `noticias [-n] [--buscar]` | Noticias de aspe.es | no |

## Qué hay detrás (investigado el 8 dic 2026)

- **Sede electrónica** `sede.aspe.es/sta`: la misma plataforma TAO/T-Systems que Novelda, con la maquetación nueva
  ("sta2") y códigos de página `OVC_*`. El catálogo (78 trámites, 77 online) viene como JSON dentro de la página
  `PTS_CATSERV`. La lógica es común: `alc_connect.plataformas.sta`. El acceso con Cl@ve (`Clave2Request` →
  `pasarela.clave.gob.es/Proxy2`) funcionaba ese día; también hay acceso con certificado (`Certificate`).
- **Reservas deportivas** `aspe.deporsite.net` (Deporsite / T-Innova, `alc_connect.plataformas.deporsite`): la
  disponibilidad sale de una llamada AJAX pública que solo pide el token CSRF de la sesión. Ids de deporte:
  1 pádel (pistas 1-2), 5 pádel (pista 3), 2 tenis. La web solo deja reservar con uno o dos días de antelación
  (lo demás sale como `fuera_de_plazo` con `--todas`). Reservar requiere el usuario de deportes de la persona:
  el CLI devuelve el enlace.
- **Cita previa**: no hay sistema por internet. La web pide cita en el punto de información (Plaza Mayor, 1) o
  por teléfono (96 691 99 00); `aspe.mysecway.eu` es el canal de denuncias, no de citas.
- **Web** `aspe.es`: WordPress con la API REST pública (noticias). No usa The Events Calendar: la agenda cultural
  se publica en PDF y en notikumi.com.

Pruebas en vivo: `ALC_LIVE=1 uv run pytest municipios/aspe -m live`.
