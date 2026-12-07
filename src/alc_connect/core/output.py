"""Salida: JSON estricto en stdout, errores como {"error": {...}} en stderr."""

import json
import sys
from collections.abc import Callable
from typing import Any, NoReturn

from .errors import AlcError


def render(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)


def render_error(err: AlcError) -> str:
    return json.dumps({"error": err.to_dict()}, ensure_ascii=False, allow_nan=False)


def fail(err: AlcError) -> NoReturn:
    print(render_error(err), file=sys.stderr)
    raise SystemExit(err.exit_code)


def emit(produce: Callable[[], Any]) -> int:
    """Imprime `produce()` como JSON. Cualquier fallo sale como error JSON en stderr con su código de salida; una
    excepción inesperada solo muestra su tipo (los mensajes pueden llevar URLs o datos)."""
    try:
        text = render(produce())
    except AlcError as err:
        fail(err)
    except KeyboardInterrupt:
        raise SystemExit(130)
    except Exception as exc:  # noqa: BLE001
        fail(AlcError(f"error interno inesperado: {type(exc).__name__}"))
    print(text)
    return 0
