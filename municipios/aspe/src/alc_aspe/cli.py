"""`alc-aspe` (o `alc aspe`): Ayuntamiento de Aspe desde la terminal. Salida JSON.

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
from alc_connect.plataformas.deporsite import cookie_transport

from . import oficinas, web
from .deportes import DEPORSITE
from .sede import ROOT, SEDE
from .version import VERSION

MUNICIPIO = {"id": "aspe", "nombre": "Aspe", "web": "https://aspe.es", "sede": ROOT,
             "deportes": DEPORSITE.base, "telefono": oficinas.TELEFONO,
             "direccion": "Plaza Mayor, 1, 03680 Aspe (Alicante)"}


def make_client() -> HttpClient:
    """El cliente que usan todos los comandos (los tests lo sustituyen). Con cookies: la web de deportes las pide."""
    return HttpClient(transport=cookie_transport())


def _wrap(payload: dict, client: HttpClient | None = None) -> dict:
    out = {"municipio": "aspe", **payload}
    if client is not None:
        out["reintentos"] = client.retries
    return out


def c_info(a):
    return {"municipio": MUNICIPIO, "version": VERSION, "alc_connect": core_version, "capacidades": {
        "tramites": "Catálogo de trámites de la sede electrónica (78, casi todos online): buscar, filtrar y ver la ficha.",
        "sede": "Enlaces a la carpeta ciudadana (padrón, expedientes, recibos, notificaciones) con identificación delegada.",
        "deportes": "Pistas de pádel y tenis libres por día; enlace para reservar con tu usuario de deportes.",
        "oficinas": "Dónde y cuándo atienden en persona; cómo pedir cita (no hay cita previa por internet).",
        "noticias": "Últimas noticias del ayuntamiento."}}


def c_tramites(a):
    cl = make_client()
    return _wrap(SEDE.tramites(cl, " ".join(a.buscar) or None, area=a.area, familia=a.familia, online=a.online,
                               limit=a.limit, refresh=a.refrescar), cl)


def c_tramite(a):
    cl = make_client()
    return _wrap(SEDE.tramite(cl, a.id), cl)


def c_areas(a):
    cl = make_client()
    return _wrap(SEDE.areas(cl), cl)


def c_sede_secciones(a):
    return _wrap(SEDE.listado_secciones())


def c_sede_acceder(a):
    return _wrap(SEDE.acceder(a.seccion))


def c_sede_estado_clave(a):
    cl = make_client()
    return _wrap(SEDE.estado_clave(cl), cl)


def c_deportes_lista(a):
    return _wrap(DEPORSITE.listado())


def c_deportes_disponibilidad(a):
    cl = make_client()
    return _wrap(DEPORSITE.disponibilidad(cl, a.deporte, parse_date(a.fecha), todas=a.todas), cl)


def c_deportes_proxima(a):
    cl = make_client()
    return _wrap(DEPORSITE.proxima(cl, a.deporte, dias=a.dias), cl)


def c_deportes_reservar(a):
    return _wrap(DEPORSITE.reservar(a.deporte, parse_date(a.fecha) if a.fecha else None, a.hora))


def c_oficinas(a):
    return _wrap(oficinas.oficinas())


def c_citas(a):
    return _wrap(oficinas.citas())


def c_noticias(a):
    cl = make_client()
    return _wrap(web.noticias(cl, limit=a.limit, buscar=a.buscar), cl)


def build_parser() -> argparse.ArgumentParser:
    p = JsonArgumentParser(prog="alc-aspe", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-V", "--version", action="version", version=f"alc-aspe {VERSION}")
    sub = p.add_subparsers(title="comandos", metavar="COMANDO", parser_class=JsonArgumentParser)

    s = sub.add_parser("info", help="qué puede hacer este CLI y datos de contacto del ayuntamiento")
    s.set_defaults(func=c_info)

    t = sub.add_parser("tramites", help="buscar en el catálogo de trámites de la sede")
    t.add_argument("buscar", nargs="*", help="palabras a buscar (sin acentos ni mayúsculas); también vale el código")
    t.add_argument("--area", help="filtra por área (id o parte del nombre; ver `areas`)")
    t.add_argument("--familia", help="filtra por familia (p. ej. urbanismo, servicios sociales; ver `areas`)")
    t.add_argument("--online", action="store_true", help="solo los que se pueden hacer por internet")
    t.add_argument("-n", "--limit", type=int, default=20)
    t.add_argument("--refrescar", action="store_true", help="ignora la caché de un día")
    t.set_defaults(func=c_tramites)
    t = sub.add_parser("tramite", help="ficha completa de un trámite (finalidad, documentos, identificación)")
    t.add_argument("id", help="id o código del trámite (de `tramites`, p. ej. URB-DR-6)")
    t.set_defaults(func=c_tramite)
    t = sub.add_parser("areas", help="áreas y familias del catálogo de trámites")
    t.set_defaults(func=c_areas)

    se = sub.add_parser("sede", help="carpeta ciudadana y páginas de la sede")
    ssub = se.add_subparsers(title="subcomandos", metavar="SUBCOMANDO", parser_class=JsonArgumentParser)
    x = ssub.add_parser("secciones", help="secciones públicas y privadas")
    x.set_defaults(func=c_sede_secciones)
    x = ssub.add_parser("acceder", help="enlace para entrar en una sección (con Cl@ve o certificado si es privada)")
    x.add_argument("seccion", help="padron, expedientes, recibos, notificaciones, registros, pagar, tablon...")
    x.set_defaults(func=c_sede_acceder)
    x = ssub.add_parser("estado-clave", help="comprueba si el acceso con Cl@ve de la sede funciona ahora mismo")
    x.set_defaults(func=c_sede_estado_clave)

    de = sub.add_parser("deportes", help="pistas deportivas municipales (pádel, tenis)")
    dsub = de.add_subparsers(title="subcomandos", metavar="SUBCOMANDO", parser_class=JsonArgumentParser)
    x = dsub.add_parser("lista", help="deportes con reserva por internet")
    x.set_defaults(func=c_deportes_lista)
    x = dsub.add_parser("disponibilidad", help="franjas libres de un deporte un día")
    x.add_argument("deporte", help="padel o tenis")
    x.add_argument("-f", "--fecha", default="hoy", help="AAAA-MM-DD, DD/MM/AAAA, hoy (por defecto) o mañana")
    x.add_argument("--todas", action="store_true", help="incluye las franjas ocupadas y fuera de plazo")
    x.set_defaults(func=c_deportes_disponibilidad)
    x = dsub.add_parser("proxima", help="el primer día con alguna pista libre (desde hoy)")
    x.add_argument("deporte")
    x.add_argument("--dias", type=int, default=3, help="cuántos días mirar (la web reserva con poca antelación)")
    x.set_defaults(func=c_deportes_proxima)
    x = dsub.add_parser("reservar", help="enlace para reservar con tu usuario de deportes (el CLI no reserva)")
    x.add_argument("deporte")
    x.add_argument("-f", "--fecha", default=None)
    x.add_argument("--hora", default=None, help="HH:MM, una de las de `deportes disponibilidad`")
    x.set_defaults(func=c_deportes_reservar)

    o = sub.add_parser("oficinas", help="oficinas de atención presencial, dirección y horario")
    o.set_defaults(func=c_oficinas)
    o = sub.add_parser("citas", help="cómo pedir cita (Aspe no tiene cita previa por internet)")
    o.set_defaults(func=c_citas)

    n = sub.add_parser("noticias", help="últimas noticias del ayuntamiento")
    n.add_argument("-n", "--limit", type=int, default=10)
    n.add_argument("--buscar")
    n.set_defaults(func=c_noticias)

    for parent in (se, de):
        parent.set_defaults(func=None, _help=parent)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    if getattr(args, "func", None) is None:
        if not getattr(args, "_help", None) and banner.wants_banner():
            print(banner.render("Ayuntamiento de Aspe · trámites, sede, pistas deportivas, oficinas"))
            parser.print_help()
            return 0
        (getattr(args, "_help", None) or parser).print_help(sys.stderr)
        return 2
    return emit(lambda: args.func(args))

if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
