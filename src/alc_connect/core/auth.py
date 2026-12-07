"""Autenticación delegada ("handoff") para agentes.

Un agente (p. ej. en WhatsApp) no tiene el certificado ni el Cl@ve de la persona, y no debe tenerlo. Cuando un
trámite necesita identificación, el CLI no intenta autenticarse: devuelve un objeto `autenticacion` con la URL
exacta donde la persona se identifica y termina el trámite, más instrucciones cortas que el agente puede reenviar
tal cual. Ver docs/autenticacion.md para los otros modos previstos (sesión delegada, certificado local).

Forma del objeto (estable; los agentes lo leen):

    {
      "requerida": true,
      "nivel": "alto" | "medio" | "bajo" | "ninguno",
      "metodos": ["clave", "certificado"],
      "modo": "handoff",
      "url": "https://...",            # abrir en el móvil o el ordenador de la persona
      "alternativas": [{"metodo": "certificado", "url": "https://..."}],
      "caduca_sesion_segundos": 1200,  # lo que dura la sesión de la sede una vez dentro, si se conoce
      "instrucciones": "Abre este enlace ...",
      "despues": "Qué hacer cuando vuelva"
    }
"""

from dataclasses import asdict, dataclass, field

from .errors import AuthRequired

METHOD_NAMES = {
    "clave": "Cl@ve (Cl@ve PIN, Cl@ve Móvil o Cl@ve permanente)",
    "certificado": "certificado digital (FNMT, DNIe o similar)",
}


@dataclass
class AuthHandoff:
    url: str
    nivel: str = "alto"
    metodos: list[str] = field(default_factory=lambda: ["clave", "certificado"])
    alternativas: list[dict] = field(default_factory=list)
    caduca_sesion_segundos: int | None = None
    instrucciones: str = ""
    despues: str = ""
    requerida: bool = True
    modo: str = "handoff"

    def to_dict(self) -> dict:
        d = asdict(self)
        if not d["instrucciones"]:
            metodos = " o ".join(METHOD_NAMES.get(m, m) for m in self.metodos)
            d["instrucciones"] = (f"Abre este enlace en tu móvil o tu ordenador e identifícate con {metodos}. "
                                  "El trámite se completa en la web oficial del ayuntamiento; el asistente no ve tus credenciales.")
        return {k: d[k] for k in ("requerida", "nivel", "metodos", "modo", "url", "alternativas",
                                  "caduca_sesion_segundos", "instrucciones", "despues")}


def require(handoff: AuthHandoff, message: str = "este trámite requiere identificación") -> AuthRequired:
    """El error (código 3) que un comando lanza cuando necesita identificación: lleva `autenticacion` en el JSON."""
    return AuthRequired(message, extra={"autenticacion": handoff.to_dict()},
                        hint="Pasa `autenticacion.url` a la persona; el trámite continúa en su navegador.")
