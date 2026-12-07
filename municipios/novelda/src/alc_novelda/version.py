from importlib.metadata import PackageNotFoundError, version

try:
    VERSION = version("alc-novelda")
except PackageNotFoundError:  # pragma: no cover
    VERSION = "0.0.0"
