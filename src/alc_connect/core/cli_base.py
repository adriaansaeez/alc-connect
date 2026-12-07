"""Piezas comunes para los CLIs municipales (argparse, solo librería estándar)."""

import argparse
import sys
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from .errors import UsageError
from .output import emit, fail

MADRID = ZoneInfo("Europe/Madrid")


class JsonArgumentParser(argparse.ArgumentParser):
    """Un ArgumentParser cuyos errores de uso salen como JSON en stderr (código 2), como el resto de errores."""

    def error(self, message: str):  # type: ignore[override]
        fail(UsageError(message, hint=f"ejecuta `{self.prog} --help`"))


def today() -> date:
    return datetime.now(MADRID).date()


def parse_date(value: str) -> date:
    v = value.strip().lower()
    if v in ("hoy", "today"):
        return today()
    if v in ("mañana", "manana", "tomorrow"):
        return today() + timedelta(days=1)
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            pass
    raise UsageError(f"fecha no válida: {value!r}", hint="usa AAAA-MM-DD, DD/MM/AAAA, hoy o mañana")


def run(parser: argparse.ArgumentParser, argv: list[str] | None = None) -> int:
    """Analiza argv y ejecuta la función `func` del subcomando, imprimiendo su resultado como JSON."""
    args = parser.parse_args(argv)
    func = getattr(args, "func", None)
    if func is None:
        parser.print_help(sys.stderr)
        return 2
    return emit(lambda: func(args))
