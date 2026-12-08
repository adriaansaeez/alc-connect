from importlib.metadata import PackageNotFoundError, version

try:
    VERSION = version("alc-monforte")
except PackageNotFoundError:  # pragma: no cover
    VERSION = "0.0.0"
