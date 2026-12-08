"""Modo «tramitar»: un agente con navegador hace el trámite con la persona, sin tocar sus credenciales.

Hasta ahora, cuando un trámite pedía identificación, el CLI solo devolvía el enlace (modo handoff, ver
core/auth.py) y la persona lo hacía todo sola. Si el agente tiene navegador, ahora puede ir más lejos:

1. El agente (o el CLI, con Playwright) abre el trámite en un navegador. Si es remoto (Browserbase o cualquier
   navegador con CDP), el CLI devuelve una URL de vista en directo para mandarla por WhatsApp.
2. La persona se identifica **ella misma** con Cl@ve o su certificado en ese navegador.
3. El agente lee el formulario y lo rellena con los datos que la persona le haya dado por chat.
4. La persona revisa y **firma ella misma** (AutoFirma o Cl@ve Firma); el agente nunca pulsa «Firmar».
5. El agente recoge el justificante.

Si el agente no tiene navegador, todo sigue como antes: el plan es el enlace y unas instrucciones.

Este módulo solo usa la librería estándar (planes, capacidades, reglas y la clasificación de páginas). Lo que
mueve un navegador de verdad está en `navegador.py` y necesita el extra opcional `navegador` (Playwright).
"""

import importlib.util
import os
import re
import unicodedata
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from ..core.auth import AuthHandoff
from ..core.errors import UsageError

MODOS = ("auto", "ninguno", "agente", "cli")
PROVEEDORES = ("browserbase", "cdp", "local")

# Dónde se identifica la persona. En estas páginas el agente no lee ni escribe nada.
HOSTS_IDENTIFICACION = ("clave.gob.es", "eidas.gob.es", "pasarela.clave.gob.es", "se-pasarela.clave.gob.es",
                        "fnmt.es", "dnielectronico.es")
# Palabras que delatan un paso de firma o un campo de credenciales: el agente no los toca nunca.
_FIRMA = re.compile(r"\b(firmar|firma electronica|autofirma|clave firma|cl@ve firma|firma con|sign)\b")
_CREDENCIAL = re.compile(r"(password|contrasena|clave ?pin|\bpin\b|\bpuk\b|\botp\b|codigo de (verificacion|"
                         r"seguridad|activacion)|usuario y contrasena|cvv|iban|tarjeta)")
# Botones que presentan algo con efectos: solo con --confirmar (la persona lo ha aprobado en el chat).
_PRESENTAR = re.compile(r"\b(enviar|presentar|registrar|confirmar|finalizar|tramitar|solicitar|pagar|aceptar)\b")
_JUSTIFICANTE = re.compile(r"(justificante|numero de registro|n\. de registro|registro de entrada|"
                           r"se ha (registrado|presentado)|solicitud (registrada|presentada)|csv)")

REGLAS = [
    "La persona se identifica ella misma (Cl@ve, certificado). Nunca pidas por chat contraseñas, PIN de Cl@ve, "
    "códigos SMS ni el certificado, y no escribas nada en las páginas de identificación.",
    "La persona firma ella misma (AutoFirma o Cl@ve Firma). El agente no pulsa «Firmar» ni acepta diálogos de firma.",
    "Rellena solo con datos que la persona te haya dado en esta conversación para este trámite. No inventes ni "
    "reutilices datos de otras personas o de otros trámites.",
    "Antes de enviar o presentar nada, enseña a la persona un resumen (o la captura) y espera su «sí» expreso.",
    "No guardes capturas ni datos del trámite más allá de la sesión. Cierra la sesión al terminar (`tramitar cerrar`).",
    "Si algo no cuadra (otra web, un pago inesperado, un aviso de seguridad), para y pregunta a la persona.",
]


def fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", (s or "").lower())
    return "".join(c for c in s if not unicodedata.combining(c))


@dataclass
class Tramite:
    """Un trámite que se puede hacer en modo «tramitar». `datos`: lo que el agente debería tener preparado antes
    de empezar ({"id", "pregunta", "opciones"?, "obligatorio"}). `firma`: True si la sede pide firma electrónica,
    None si no se sabe todavía."""

    id: str
    nombre: str
    municipio: str
    comando: str
    inicio: str
    descripcion: str
    hosts_sede: tuple[str, ...]
    identificacion: list[str] = field(default_factory=lambda: ["clave", "certificado"])
    firma: bool | None = None
    datos: list[dict] = field(default_factory=list)
    despues: str = ""
    ficha: str | None = None
    verificado: str = ""

    def resumen(self) -> dict:
        return {"id": self.id, "nombre": self.nombre, "municipio": self.municipio, "descripcion": self.descripcion,
                "inicio": self.inicio, "identificacion": self.identificacion, "firma": self.firma,
                "ficha": self.ficha, "verificado": self.verificado}

    def handoff(self) -> AuthHandoff:
        return AuthHandoff(url=self.inicio, nivel="alto", metodos=self.identificacion,
                           despues=self.despues or "Cuando termine, la sede da un justificante; pídeselo a la persona.")


def buscar(catalogo: dict[str, Tramite], ref: str) -> Tramite:
    key = fold(ref).replace(" ", "-")
    if key in catalogo:
        return catalogo[key]
    hits = [t for k, t in catalogo.items() if key in k or key in fold(t.nombre)]
    if len(hits) == 1:
        return hits[0]
    raise UsageError(f"trámite desconocido o ambiguo: {ref!r}", hint="`tramitar lista` muestra los disponibles",
                     extra={"tramites": list(catalogo)})


# --------------------------------------------------------------------------- capacidades del agente

def playwright_instalado() -> bool:
    return importlib.util.find_spec("playwright") is not None


def capacidades(modo: str | None = None, proveedor: str | None = None) -> dict:
    """Qué puede hacer quien llama. El agente lo declara con `--navegador` (o ALC_NAVEGADOR):

    - `ninguno`: no hay navegador; se devuelve el enlace (handoff).
    - `agente`: el agente tiene su propio navegador (Claude con navegador, Playwright propio...) y sigue el plan
      paso a paso por su cuenta; el CLI solo da el plan, los datos que pedir y las reglas.
    - `cli`: el CLI mueve el navegador con Playwright (`tramitar iniciar/estado/rellenar/...`), en local, en
      un navegador remoto por CDP (ALC_NAVEGADOR_CDP) o en Browserbase (BROWSERBASE_API_KEY).
    - `auto` (por defecto): `cli` si hay Playwright y un navegador remoto configurado; si no, `ninguno`. `agente`
      nunca se adivina: lo tiene que declarar el agente.
    """
    modo = (modo or os.environ.get("ALC_NAVEGADOR") or "auto").strip().lower()
    if modo not in MODOS:
        raise UsageError(f"modo de navegador desconocido: {modo!r}", extra={"modos": list(MODOS)})
    prov = proveedor or os.environ.get("ALC_NAVEGADOR_PROVEEDOR")
    if prov is None:
        prov = ("browserbase" if os.environ.get("BROWSERBASE_API_KEY")
                else "cdp" if os.environ.get("ALC_NAVEGADOR_CDP") else "local")
    if prov not in PROVEEDORES:
        raise UsageError(f"proveedor de navegador desconocido: {prov!r}", extra={"proveedores": list(PROVEEDORES)})
    pw = playwright_instalado()
    motivo = None
    if modo == "auto":
        if pw and prov in ("browserbase", "cdp"):
            modo = "cli"
        else:
            modo = "ninguno"
            motivo = ("no hay navegador remoto configurado (BROWSERBASE_API_KEY o ALC_NAVEGADOR_CDP)" if pw else
                      "falta el extra opcional `navegador` (Playwright)")
    if modo == "cli" and not pw:
        motivo = "falta el extra opcional `navegador` (Playwright); `tramitar iniciar` lo dirá"
    remoto = modo == "cli" and prov in ("browserbase", "cdp")
    return {"modo": modo, "proveedor": prov if modo == "cli" else None, "playwright": pw,
            "remoto": remoto,
            "vista_en_directo": remoto and (prov == "browserbase" or bool(os.environ.get("ALC_NAVEGADOR_VISTA"))),
            "motivo": motivo}


# --------------------------------------------------------------------------- plan

def plan(t: Tramite, caps: dict) -> dict:
    """Los pasos del trámite según lo que pueda hacer quien llama. Siempre incluye `autenticacion` (el enlace de
    siempre) por si el navegador falla y hay que volver al modo handoff."""
    out = {"tramite": t.resumen(), "navegador": caps, "autenticacion": t.handoff().to_dict()}
    datos = [d | {"obligatorio": d.get("obligatorio", True)} for d in t.datos]
    if caps["modo"] == "ninguno":
        out |= {"modo": "handoff", "pasos": [
            {"n": 1, "quien": "agente", "accion": "preparar",
             "detalle": "Dile a la persona qué datos y documentos va a necesitar (lista `datos`)."},
            {"n": 2, "quien": "persona", "accion": "tramitar", "url": t.inicio,
             "detalle": "Abre el enlace, se identifica y hace el trámite entera en la web oficial."},
            {"n": 3, "quien": "agente", "accion": "seguimiento",
             "detalle": t.despues or "Pide a la persona el número de registro o el justificante si quiere seguimiento."},
        ], "datos": datos, "reglas": REGLAS}
        return out
    firma = {True: "La sede pide firma electrónica: la persona firma ella misma con AutoFirma o Cl@ve Firma.",
             None: "Si la sede pide firmar, la persona firma ella misma (AutoFirma o Cl@ve Firma).",
             False: None}[t.firma]
    pasos = [
        {"n": 1, "quien": "agente", "accion": "preparar",
         "detalle": "Pide a la persona los datos de la lista `datos` y su permiso para hacer el trámite con ella."},
        {"n": 2, "quien": "agente", "accion": "abrir", "url": t.inicio,
         "detalle": "Abre el trámite. Si el navegador es remoto, manda a la persona la URL de vista en directo."},
        {"n": 3, "quien": "persona", "accion": "identificarse", "metodos": t.identificacion,
         "detalle": "La persona elige Cl@ve Móvil, Cl@ve permanente o certificado y se identifica ella misma. "
                    "Espera a que el navegador vuelva a la sede (fase `formulario`)."},
        {"n": 4, "quien": "agente", "accion": "rellenar",
         "detalle": "Lee los campos del formulario y rellénalos con los datos de la persona. No pulses enviar."},
        {"n": 5, "quien": "persona", "accion": "revisar",
         "detalle": "Enséñale un resumen o una captura y espera su conformidad expresa antes de enviar."},
    ]
    if firma:
        pasos.append({"n": 6, "quien": "persona", "accion": "firmar", "detalle": firma})
    pasos.append({"n": len(pasos) + 1, "quien": "agente", "accion": "justificante",
                  "detalle": t.despues or "Lee el número de registro o el justificante y dáselo a la persona. "
                                          "Luego cierra la sesión."})
    out |= {"modo": caps["modo"], "pasos": pasos, "datos": datos, "reglas": REGLAS,
            "hosts_identificacion": list(HOSTS_IDENTIFICACION), "hosts_sede": list(t.hosts_sede)}
    if caps["modo"] == "cli":
        c = f"{t.comando} tramitar"
        out["comandos"] = {
            "iniciar": f"{c} iniciar {t.id}",
            "estado": f"{c} estado SESION",
            "rellenar": f"{c} rellenar SESION --datos '{{\"campo\": \"valor\"}}'",
            "pulsar": f"{c} pulsar SESION 'Siguiente'  (enviar/presentar: añade --confirmar tras el sí de la persona)",
            "captura": f"{c} captura SESION",
            "cerrar": f"{c} cerrar SESION",
        }
    return out


# --------------------------------------------------------------------------- clasificar una página

def host_de(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def en_hosts(url: str, hosts) -> bool:
    h = host_de(url)
    return any(h == x or h.endswith("." + x) for x in hosts)


def es_identificacion(url: str) -> bool:
    return en_hosts(url, HOSTS_IDENTIFICACION)


def es_credencial(campo: dict) -> bool:
    if (campo.get("tipo") or "") in ("password",):
        return True
    txt = fold(" ".join(str(campo.get(k) or "") for k in ("etiqueta", "nombre", "ref", "autocomplete")))
    return bool(_CREDENCIAL.search(txt)) or "one-time-code" in txt or "cc-" in txt


def es_firma(texto: str) -> bool:
    return bool(_FIRMA.search(fold(texto)))


def es_presentar(texto: str) -> bool:
    return bool(_PRESENTAR.search(fold(texto)))


def clasificar(url: str, texto: str, campos: list[dict], hosts_sede) -> str:
    """Fase de la página: identificacion, formulario, firma, justificante, fuera (otra web) o pagina."""
    if es_identificacion(url):
        return "identificacion"
    if not en_hosts(url, hosts_sede):
        return "fuera"
    t = fold(texto)
    if _JUSTIFICANTE.search(t) and not [c for c in campos if c.get("tipo") not in ("hidden", "button", "submit")]:
        return "justificante"
    if "autofirma" in t or "cl@ve firma" in t or "clave firma" in t:
        return "firma"
    if [c for c in campos if c.get("tipo") not in ("hidden",)]:
        return "formulario"
    return "pagina"


SIGUIENTE = {
    "identificacion": "Espera: la persona se está identificando. Vuelve a mirar el estado en 20-30 s.",
    "formulario": "Rellena los campos con los datos de la persona (`tramitar rellenar`) y enséñale el resultado.",
    "firma": "La persona tiene que firmar ella misma. No pulses nada; espera y vuelve a mirar el estado.",
    "justificante": "Lee el número de registro y dáselo a la persona; después cierra la sesión.",
    "fuera": "El navegador está fuera de la sede y de Cl@ve. Para y pregunta a la persona antes de seguir.",
    "pagina": "Página de la sede sin formulario: lee el texto y pulsa el botón que toque para avanzar.",
}
