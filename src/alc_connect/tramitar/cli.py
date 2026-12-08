"""Subcomando `tramitar` que comparten los CLIs municipales:

    tramitar lista                         trámites que se pueden hacer con navegador
    tramitar plan ID [--navegador MODO]    pasos, datos que pedir y reglas (sin navegador: el enlace de siempre)
    tramitar iniciar ID                    abre el trámite en un navegador (local, CDP o Browserbase)
    tramitar estado SESION                 fase (identificacion, formulario, firma, justificante) y campos
    tramitar rellenar SESION --datos JSON  rellena campos por `ref` o etiqueta (nunca credenciales)
    tramitar pulsar SESION TEXTO           pulsa un botón (enviar/presentar solo con --confirmar; firmar nunca)
    tramitar captura SESION                captura PNG para enseñársela a la persona
    tramitar cerrar SESION                 cierra el navegador y borra todo

`plan` y `lista` son librería estándar; el resto necesita el extra `navegador` (Playwright).
"""

import json
import sys

from ..core.cli_base import JsonArgumentParser
from ..core.errors import UsageError
from . import MODOS, PROVEEDORES, Tramite, buscar, capacidades, plan, sesion


def _datos(raw: str) -> dict:
    if raw == "-":
        raw = sys.stdin.read()
    elif raw.startswith("@"):
        with open(raw[1:], encoding="utf-8") as f:
            raw = f.read()
    try:
        return json.loads(raw)
    except ValueError:
        raise UsageError("`--datos` no es JSON válido", hint='p. ej. --datos \'{"finalidad": "Ayudas"}\'') from None


def add_parser(sub, catalogo: dict[str, Tramite], wrap=lambda d: d) -> None:
    """Añade `tramitar` a los subcomandos de un CLI municipal. `wrap` envuelve la salida (p. ej. el municipio)."""

    def nav():
        from . import navegador
        return navegador

    tr = sub.add_parser("tramitar", help="hacer un trámite con la persona en un navegador (Cl@ve y firma las hace ella)",
                        description=__doc__)
    ts = tr.add_subparsers(title="subcomandos", metavar="SUBCOMANDO", parser_class=JsonArgumentParser)

    ts.add_parser("lista", help="trámites disponibles en modo tramitar").set_defaults(
        func=lambda a: wrap({"tramites": [t.resumen() for t in catalogo.values()],
                             "navegador": capacidades(a.navegador, a.proveedor)}))

    x = ts.add_parser("plan", help="pasos del trámite según el navegador del agente (sin navegador: el enlace)")
    x.add_argument("id")
    x.set_defaults(func=lambda a: wrap(plan(buscar(catalogo, a.id), capacidades(a.navegador, a.proveedor))))

    def _iniciar(a):
        caps = capacidades(a.navegador or "cli", a.proveedor)
        return wrap(nav().iniciar(buscar(catalogo, a.id), caps["proveedor"]))

    x = ts.add_parser("iniciar", help="abre el trámite en un navegador y devuelve la sesión (y la vista en directo)")
    x.add_argument("id")
    x.set_defaults(func=_iniciar)

    def _con_sesion(fn):
        def run(a):
            s = sesion.cargar(a.sesion)
            return wrap(fn(s, buscar(catalogo, s["tramite"]), a))
        return run

    x = ts.add_parser("estado", help="en qué fase está el trámite y qué campos hay")
    x.add_argument("sesion")
    x.set_defaults(func=_con_sesion(lambda s, t, a: nav().estado(s, t)))

    x = ts.add_parser("rellenar", help="rellena campos del formulario con los datos de la persona")
    x.add_argument("sesion")
    x.add_argument("--datos", required=True, help='JSON {"ref o etiqueta": "valor"}, @fichero.json o - (stdin)')
    x.set_defaults(func=_con_sesion(lambda s, t, a: nav().rellenar(s, t, _datos(a.datos))))

    x = ts.add_parser("pulsar", help="pulsa un botón por su texto (enviar/presentar: --confirmar; firmar: nunca)")
    x.add_argument("sesion")
    x.add_argument("texto", nargs="+")
    x.add_argument("--confirmar", action="store_true", help="la persona ha dado su conformidad expresa para enviar")
    x.set_defaults(func=_con_sesion(lambda s, t, a: nav().pulsar(s, t, " ".join(a.texto), confirmar=a.confirmar)))

    x = ts.add_parser("captura", help="captura PNG de la página (nunca de Cl@ve)")
    x.add_argument("sesion")
    x.set_defaults(func=_con_sesion(lambda s, t, a: nav().captura(s)))

    def _cerrar(a):
        try:
            s = sesion.cargar(a.sesion)
        except sesion.NavegadorNoDisponible:
            return wrap({"sesion": a.sesion, "cerrada": True, "hecho": ["ya había caducado y se cerró"]})
        return wrap(sesion.cerrar(s))

    x = ts.add_parser("cerrar", help="cierra el navegador y borra la sesión")
    x.add_argument("sesion")
    x.set_defaults(func=_cerrar)

    for p in ts.choices.values():
        p.add_argument("--navegador", choices=MODOS, default=None,
                       help="qué navegador tiene el agente (o ALC_NAVEGADOR): ninguno, agente, cli; por defecto auto")
        p.add_argument("--proveedor", choices=PROVEEDORES, default=None,
                       help="con --navegador cli: browserbase, cdp o local (se adivina por las variables de entorno)")
    tr.set_defaults(func=None, _help=tr)
