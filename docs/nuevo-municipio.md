# Añadir un municipio

1. **Explora** la web con las herramientas del navegador (pestaña Red). Busca APIs JSON detrás de las apps
   (cita previa, agenda), JSON embebido en el HTML y las plataformas comunes. En Alicante muchas webs las hace la
   Diputación (WordPress) y las sedes suelen ser TAO/T-Systems, Gestiona (espublico) o Sedipualba: lo que se
   escriba para una sirve para otros municipios con la misma plataforma.
2. Copia `municipios/novelda/` a `municipios/<id>/`, cambia el nombre del paquete (`alc-<id>`), el ejecutable y
   `NAMESPACE`.
3. Usa `alc_connect.core` para HTTP, errores, caché y `AuthHandoff`. No te identifiques nunca en nombre de la
   persona: devuelve el enlace (ver `docs/autenticacion.md`).
4. Pruebas sin red con un transporte falso (ver `municipios/novelda/tests/conftest.py`).
5. Añade la entrada en `src/alc_connect/data/municipios.json` con `estado: "disponible"` y su
   `subdirectorio`, y en `[tool.uv.sources]` / `dev` del `pyproject.toml` raíz para desarrollo.

Si una plataforma se repite, va a `alc_connect.plataformas` y cada municipio deja solo su configuración (URL
base, ids, códigos de página). Ya hay:

- `plataformas.sta`: sede TAO/T-Systems (`sede.<municipio>.es/sta`). Novelda y Aspe son solo una `sta.Sede(...)`
  con sus códigos de página (mira los enlaces `PAGE_CODE=` de la portada de la sede: Novelda usa `DATOS_HABITANTE`,
  Aspe `OVC_DATOS_HABITANTE`). Lee las fichas de trámite en las dos maquetaciones (clásica y "sta2").
- `plataformas.deporsite`: reservas deportivas Deporsite/T-Innova (`<municipio>.deporsite.net`). Para un municipio
  nuevo basta con los ids de deporte: abre su página de reserva y mira el valor de `#deporte`.
