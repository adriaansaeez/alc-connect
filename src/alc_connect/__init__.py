"""ALC Connect: router de CLIs municipales de la provincia de Alicante."""

from importlib.metadata import PackageNotFoundError, version

try:
    package_version = version("alc-connect")
except PackageNotFoundError:  # pragma: no cover - ejecutando desde el código fuente sin instalar
    package_version = "0.0.0"
