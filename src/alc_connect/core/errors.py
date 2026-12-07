"""Errores tipados. Cada uno lleva el código de salida del CLI y su `tipo` en el JSON de error.

Los mensajes nunca incluyen cookies, cabeceras, cuerpos de petición ni datos personales: como mucho el estado
HTTP y una URL pública sin parámetros personales.
"""

EXIT_OK = 0
EXIT_INTERNAL = 1
EXIT_USAGE = 2
EXIT_AUTH = 3
EXIT_NOT_INSTALLED = 4
EXIT_BLOCKED = 5
EXIT_SHAPE = 7


class AlcError(Exception):
    exit_code = EXIT_INTERNAL
    kind = "interno"

    def __init__(self, message: str, *, status: int | None = None, hint: str | None = None,
                 extra: dict | None = None, transient: str | None = None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.hint = hint
        self.extra = extra or {}
        self.transient = transient  # qué falló, cuando otro intento puede funcionar (no sale en el JSON)
        self.retries: list[dict] = []

    def to_dict(self) -> dict:
        out: dict = {"tipo": self.kind, "mensaje": self.message, "codigo_salida": self.exit_code}
        if self.status is not None:
            out["http_status"] = self.status
        if self.hint:
            out["sugerencia"] = self.hint
        if self.retries:
            out["reintentos"] = self.retries
        out.update(self.extra)
        return out


class UsageError(AlcError):
    """Entrada incorrecta: argumentos, fechas, un servicio que no existe o una petición rechazada por el servidor."""

    exit_code = EXIT_USAGE
    kind = "uso"


class AuthRequired(AlcError):
    """La operación necesita que la persona se identifique (Cl@ve, certificado). Lleva el objeto `autenticacion`
    con la URL que el agente debe pasarle."""

    exit_code = EXIT_AUTH
    kind = "autenticacion_requerida"


class NotInstalled(AlcError):
    """El CLI del municipio no está instalado (solo lo usa el router)."""

    exit_code = EXIT_NOT_INSTALLED
    kind = "no_instalado"


class BlockedError(AlcError):
    """403, 429 o una página HTML de protección donde se esperaba JSON: parar, no se reintenta."""

    exit_code = EXIT_BLOCKED
    kind = "bloqueado"


class UpstreamError(BlockedError):
    """5xx, timeout o conexión caída tras los reintentos."""

    kind = "servicio_no_disponible"


class ApiShapeError(AlcError):
    """Respuesta con forma inesperada: la web del ayuntamiento probablemente ha cambiado."""

    exit_code = EXIT_SHAPE
    kind = "api_cambiada"
