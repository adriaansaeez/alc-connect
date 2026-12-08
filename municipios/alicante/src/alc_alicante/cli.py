"""`alc-alicante` (o `alc alicante`): Ayuntamiento de Alicante desde la terminal. Salida JSON.

Códigos de salida: 0 ok, 2 uso, 3 hace falta identificarse (el JSON trae `autenticacion.url`),
5 bloqueado o servicio caído, 7 la web cambió.
"""

import argparse
import sys

from alc_connect import banner
from alc_connect import package_version as core_version
from alc_connect.core.cli_base import JsonArgumentParser, parse_date
from alc_connect.core.http import HttpClient
from alc_connect.core.output import emit
from alc_connect.tramitar import cli as tramitar_cli

from . import citas, sede, tramitar, web
from .version import VERSION

MUNICIPIO = {"id": "alicante", "nombre": "Alicante / Alacant", "web": web.WEB, "sede": sede.ROOT,
             "cita_previa": "https://citaprevia.alicante.es/", "telefono": "010 / 900 153 862",
             "direccion": "Plaza del Ayuntamiento, 1, 03002 Alicante"}


def make_client() -> HttpClient:
    """El cliente que usan todos los comandos (los tests lo sustituyen)."""
    return HttpClient()


def _wrap(payload: dict, client: HttpClient | None = None) -> dict:
    out = {"municipio": "alicante", **payload}
    if client is not None:
        out["reintentos"] = client.retries
    return out


def _with(fn):
    """Crea el cliente, llama a fn(cliente, args) y envuelve el resultado."""
    def run(a):
        cl = make_client()
        return _wrap(fn(cl, a), cl)
    return run


def c_info(a):
    return {"municipio": MUNICIPIO, "version": VERSION, "alc_connect": core_version, "capacidades": {
        "citas": "Cita previa en 18 áreas (SAIC/OAC, Tesorería, Tráfico, Urbanismo, Servicios Sociales...): gestiones, "
                 "días y horas libres, reservar, consultar y anular con el código de cita.",
        "tramites": "Catálogo de servicios de la sede electrónica y ficha completa de cada trámite con su enlace online.",
        "sede": "Carpeta ciudadana (padrón, tributos, multas, expedientes) con identificación delegada en Cl@ve.",
        "tramitar": "Hacer un trámite con la persona en un navegador (local, remoto o el del propio agente): ella se "
                    "identifica y firma; el agente rellena. Sin navegador, devuelve el enlace. Piloto: empadronamiento.",
        "edictos": "Tablón de anuncios y edictos (RSS oficial).",
        "inhabiles": "Calendario de días inhábiles y si una fecha es hábil (cómputo de plazos).",
        "noticias": "Últimas noticias del ayuntamiento.", "agenda": "Agenda municipal de hoy, la semana y el mes."}}


def _g(a) -> str:
    return " ".join(a.gestion)


def _persona(a) -> dict:
    return {"documento": a.documento, "nombre": a.nombre, "apellido1": a.apellido1, "apellido2": a.apellido2,
            "telefono": a.telefono, "email": a.email, "motivo": a.motivo, "impuestos": a.impuestos}


def build_parser() -> argparse.ArgumentParser:
    p = JsonArgumentParser(prog="alc-alicante", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-V", "--version", action="version", version=f"alc-alicante {VERSION}")
    sub = p.add_subparsers(title="comandos", metavar="COMANDO", parser_class=JsonArgumentParser)

    sub.add_parser("info", help="qué puede hacer este CLI y datos de contacto del ayuntamiento").set_defaults(func=c_info)

    ci = sub.add_parser("citas", help="cita previa (citaprevia.alicante.es)")
    cs = ci.add_subparsers(title="subcomandos", metavar="SUBCOMANDO", parser_class=JsonArgumentParser)

    def with_gestion(sp):
        sp.add_argument("gestion", nargs="+", help="código ÁREA-GESTIÓN (p. ej. T-D, S-H) o palabras del nombre "
                                        "('tesoreria no debitos', 'portugal mañana tramites')")
        return sp

    x = cs.add_parser("servicios", help="áreas y gestiones con cita previa (código, días a la vista, si es solo por teléfono)")
    x.add_argument("--area", help="solo un área (letra o parte del nombre)")
    x.add_argument("--refrescar", action="store_true", help="ignora la caché de un día")
    x.set_defaults(func=_with(lambda cl, a: citas.listado(cl, refresh=a.refrescar, area=a.area)))
    x = with_gestion(cs.add_parser("gestion", help="ficha de una gestión: qué se atiende, oficina, si pide motivo"))
    x.set_defaults(func=_with(lambda cl, a: citas.gestion(cl, _g(a))))
    x = with_gestion(cs.add_parser("dias", help="días con cita libre (pregunta día a día, como la web)"))
    x.add_argument("--desde", help="primer día a mirar (por defecto, mañana)")
    x.add_argument("--fines-de-semana", action="store_true", help="mira también sábados y domingos")
    x.set_defaults(func=_with(lambda cl, a: citas.dias(cl, _g(a), desde=parse_date(a.desde) if a.desde else None,
                                                       fines_de_semana=a.fines_de_semana)))
    x = with_gestion(cs.add_parser("horas", help="horas libres de una gestión en un día"))
    x.add_argument("-f", "--fecha", required=True, help="AAAA-MM-DD, DD/MM/AAAA, hoy o mañana")
    x.set_defaults(func=_with(lambda cl, a: citas.horas(cl, _g(a), parse_date(a.fecha))))
    x = with_gestion(cs.add_parser("proxima", help="el primer día con hueco y sus horas"))
    x.set_defaults(func=_with(lambda cl, a: citas.proxima(cl, _g(a))))
    x = with_gestion(cs.add_parser("reservar", help="pedir una cita (devuelve el código de cita); sin --confirmar solo simula"))
    x.add_argument("-f", "--fecha", required=True)
    x.add_argument("--hora", required=True, help="HH:MM, una de las que da `citas horas`")
    x.add_argument("--documento", required=True, help="DNI, NIE, pasaporte o CIF")
    x.add_argument("--tipo-documento", default=None, help="nif, nie, pasaporte o cif (se adivina si no se indica)")
    x.add_argument("--nombre", required=True)
    x.add_argument("--apellido1", required=True)
    x.add_argument("--apellido2", default="")
    x.add_argument("--telefono", required=True, help="9 cifras; la web lo exige")
    x.add_argument("--email", required=True, help="la web lo exige")
    x.add_argument("--motivo", default=None, help="obligatorio en algunas gestiones (máx. 110 caracteres)")
    x.add_argument("--impuestos", action="store_true", help="casilla de cumplimiento de obligaciones tributarias")
    x.add_argument("--confirmar", action="store_true", help="envía la reserva de verdad")
    x.set_defaults(func=_with(lambda cl, a: citas.reservar(cl, _g(a), parse_date(a.fecha), a.hora, _persona(a),
                                                           tipo_documento=a.tipo_documento, confirmar=a.confirmar)))
    x = cs.add_parser("consultar", help="datos de una cita con su código y el documento")
    x.add_argument("--codigo", required=True, help="código de cita")
    x.add_argument("--documento", required=True)
    x.add_argument("--tipo-documento", default=None)
    x.add_argument("--crudo", action="store_true", help="incluye la respuesta completa del servidor")
    x.set_defaults(func=_with(lambda cl, a: citas.consultar(cl, a.codigo, a.documento, tipo_documento=a.tipo_documento,
                                                            raw=a.crudo)))
    x = cs.add_parser("anular", help="anular una cita con su código y el documento; sin --confirmar solo simula")
    x.add_argument("--codigo", required=True)
    x.add_argument("--documento", required=True)
    x.add_argument("--tipo-documento", default=None)
    x.add_argument("--confirmar", action="store_true", help="anula la cita de verdad")
    x.set_defaults(func=_with(lambda cl, a: citas.anular(cl, a.codigo, a.documento, tipo_documento=a.tipo_documento,
                                                         confirmar=a.confirmar)))

    t = sub.add_parser("tramites", help="buscar en el catálogo de servicios de la sede")
    t.add_argument("buscar", nargs="*", help="palabras a buscar (sin acentos ni mayúsculas)")
    t.add_argument("--area", help="filtra por área (ver `areas`)")
    t.add_argument("-n", "--limit", type=int, default=20)
    t.add_argument("--refrescar", action="store_true")
    t.set_defaults(func=_with(lambda cl, a: sede.tramites(cl, " ".join(a.buscar) or None, area=a.area, limit=a.limit,
                                                          refresh=a.refrescar)))
    t = sub.add_parser("tramite", help="ficha completa de un trámite (documentación, dónde, enlace online)")
    t.add_argument("id", help="id numérico de `tramites`, slug de /es/tramites/... o URL de alicante.es")
    t.set_defaults(func=_with(lambda cl, a: sede.tramite(cl, a.id)))
    sub.add_parser("areas", help="áreas del catálogo de servicios").set_defaults(func=_with(lambda cl, a: sede.areas(cl)))

    se = sub.add_parser("sede", help="carpeta ciudadana y páginas de la sede")
    ss = se.add_subparsers(title="subcomandos", metavar="SUBCOMANDO", parser_class=JsonArgumentParser)
    ss.add_parser("secciones", help="secciones públicas y privadas").set_defaults(func=lambda a: _wrap(sede.secciones()))
    x = ss.add_parser("acceder", help="enlace para entrar en una sección (con Cl@ve o certificado si es privada)")
    x.add_argument("seccion", help="carpeta, padron, tributos, multas, expedientes, oficina-tributaria, edictos...")
    x.set_defaults(func=lambda a: _wrap(sede.acceder(a.seccion)))
    ss.add_parser("estado-clave", help="comprueba si el acceso con Cl@ve de la sede funciona ahora mismo").set_defaults(
        func=_with(lambda cl, a: sede.estado_clave(cl)))

    tramitar_cli.add_parser(sub, tramitar.TRAMITES, wrap=lambda d: _wrap(d))

    e = sub.add_parser("edictos", help="tablón de anuncios y edictos")
    e.add_argument("--buscar")
    g = e.add_mutually_exclusive_group()
    g.add_argument("--municipales", dest="origen", action="store_const", const="municipales")
    g.add_argument("--otros", dest="origen", action="store_const", const="otros", help="de otros organismos")
    e.add_argument("-n", "--limit", type=int, default=20)
    e.set_defaults(origen="todos", func=_with(lambda cl, a: sede.edictos(cl, buscar=a.buscar, origen=a.origen, limit=a.limit)))

    i = sub.add_parser("inhabiles", help="días inhábiles de la sede; con --fecha dice si ese día es hábil")
    i.add_argument("--anio", type=int)
    i.add_argument("-f", "--fecha", help="AAAA-MM-DD, hoy, mañana...")
    i.set_defaults(func=_with(lambda cl, a: sede.inhabiles(cl, anio=a.anio, fecha=parse_date(a.fecha) if a.fecha else None)))

    n = sub.add_parser("noticias", help="últimas noticias del ayuntamiento")
    n.add_argument("-n", "--limit", type=int, default=10)
    n.add_argument("--buscar")
    n.set_defaults(func=_with(lambda cl, a: web.noticias(cl, limit=a.limit, buscar=a.buscar)))
    n = sub.add_parser("agenda", help="agenda municipal (hoy, semana y mes)")
    n.add_argument("--desde", help="por defecto, hoy")
    n.add_argument("--hasta")
    n.add_argument("-n", "--limit", type=int, default=20)
    n.add_argument("--buscar")
    n.set_defaults(func=_with(lambda cl, a: web.agenda(cl, desde=parse_date(a.desde or "hoy"),
                                                       hasta=parse_date(a.hasta) if a.hasta else None,
                                                       limit=a.limit, buscar=a.buscar)))

    for parent in (ci, se):
        parent.set_defaults(func=None, _help=parent)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    if getattr(args, "func", None) is None:
        if not getattr(args, "_help", None) and banner.wants_banner():
            print(banner.render("Ayuntamiento de Alicante · cita previa, trámites, sede, edictos, agenda"))
            parser.print_help()
            return 0
        (getattr(args, "_help", None) or parser).print_help(sys.stderr)
        return 2
    return emit(lambda: args.func(args))


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
