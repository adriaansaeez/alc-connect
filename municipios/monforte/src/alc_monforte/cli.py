"""`alc-monforte` (o `alc monforte`): Ayuntamiento de Monforte del Cid desde la terminal. Salida JSON.

La sede es esPublico Gestiona (https://monfortedelcid.sedelectronica.es); el código común está en
alc_connect.plataformas.gestiona y sirve para cualquier otro ayuntamiento con Gestiona.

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
from alc_connect.plataformas import wordpress
from alc_connect.plataformas.gestiona import Gestiona

from . import NAMESPACE
from .version import VERSION

SEDE = "https://monfortedelcid.sedelectronica.es"
WEB = "https://www.monfortedelcid.es"
MUNICIPIO = {"id": "monforte", "nombre": "Monforte del Cid", "web": WEB, "sede": SEDE, "plataforma_sede": "Gestiona (esPublico)",
             "telefono": "965 62 00 25", "email": "info@monfortedelcid.es",
             "direccion": "Plaza de España, 1, 03670 Monforte del Cid (Alicante)", "dir3": "L01030882"}


def make_client() -> HttpClient:
    """El cliente que usan todos los comandos (los tests lo sustituyen). Con cookies: la sede Gestiona guarda el
    estado del asistente de cita previa en la sesión."""
    return HttpClient(cookies=True)


def _sede(cl: HttpClient) -> Gestiona:
    return Gestiona(cl, SEDE, NAMESPACE, comando="alc-monforte")


def _wrap(payload: dict, client: HttpClient | None = None) -> dict:
    out = {"municipio": "monforte", **payload}
    if client is not None:
        out["reintentos"] = client.retries
    return out


def _call(fn):
    cl = make_client()
    return _wrap(fn(_sede(cl), cl), cl)


def c_info(a):
    return {"municipio": MUNICIPIO, "version": VERSION, "alc_connect": core_version, "capacidades": {
        "citas": "Cita previa de la sede (certificados digitales, padrón, territorio y servicios): agendas, días y "
                 "horas libres; reservar (experimental, sin --confirmar solo simula) y consultar.",
        "tramites": "Catálogo de trámites de la sede (100+): buscar y ver la ficha (requisitos, documentos, normativa).",
        "tablon": "Anuncios del tablón de la sede.",
        "sede": "Enlaces a la carpeta ciudadana (padrón, expedientes, notificaciones...) con identificación Cl@ve delegada.",
        "noticias": "Noticias de monfortedelcid.es.", "agenda": "Eventos de la agenda municipal."}}


def c_citas_servicios(a):
    return _call(lambda g, cl: g.servicios(refresh=a.refrescar))


def c_citas_dias(a):
    return _call(lambda g, cl: g.dias(a.agenda, servicio=a.servicio))


def c_citas_horas(a):
    return _call(lambda g, cl: g.horas(a.agenda, parse_date(a.fecha), servicio=a.servicio))


def c_citas_proxima(a):
    return _call(lambda g, cl: g.proxima(a.agenda, servicio=a.servicio))


def c_citas_reservar(a):
    persona = {"nif": a.nif, "nombre": a.nombre, "apellido1": a.apellido1, "apellido2": a.apellido2,
               "email": a.email, "movil": a.movil, "asunto": a.asunto}
    return _call(lambda g, cl: g.reservar(a.agenda, parse_date(a.fecha), a.hora, persona, confirmar=a.confirmar,
                                          servicio=a.servicio))


def c_citas_consultar(a):
    return _call(lambda g, cl: g.consultar(a.nif, a.numero))


def c_tramites(a):
    return _call(lambda g, cl: g.tramites(" ".join(a.buscar) or None, online=a.online, limit=a.limit,
                                          refresh=a.refrescar))


def c_tramite(a):
    return _call(lambda g, cl: g.tramite(" ".join(a.id)))


def c_tablon(a):
    return _call(lambda g, cl: g.tablon(limit=a.limit, buscar=a.buscar))


def c_sede_secciones(a):
    return _wrap(_sede(make_client()).secciones())


def c_sede_acceder(a):
    return _wrap(_sede(make_client()).acceder(a.seccion))


def c_sede_estado_clave(a):
    return _call(lambda g, cl: g.estado_clave())


def c_noticias(a):
    cl = make_client()
    return _wrap(wordpress.noticias(cl, WEB, limit=a.limit, buscar=a.buscar), cl)


def c_agenda(a):
    cl = make_client()
    return _wrap(wordpress.agenda(cl, WEB, desde=parse_date(a.desde) if a.desde else None,
                                  hasta=parse_date(a.hasta) if a.hasta else None, limit=a.limit, buscar=a.buscar), cl)


def build_parser() -> argparse.ArgumentParser:
    p = JsonArgumentParser(prog="alc-monforte", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-V", "--version", action="version", version=f"alc-monforte {VERSION}")
    sub = p.add_subparsers(title="comandos", metavar="COMANDO", parser_class=JsonArgumentParser)

    s = sub.add_parser("info", help="qué puede hacer este CLI y datos de contacto del ayuntamiento")
    s.set_defaults(func=c_info)

    ci = sub.add_parser("citas", help="cita previa de la sede")
    csub = ci.add_subparsers(title="subcomandos", metavar="SUBCOMANDO", parser_class=JsonArgumentParser)

    def with_agenda(sp):
        sp.add_argument("agenda", help="id o parte del nombre de la agenda (p. ej. 'certificado empadronamiento', "
                                       "'altas', 'certificados digitales')")
        sp.add_argument("--servicio", default=None, help="limita la búsqueda a un servicio (padron, certificados...)")
        return sp

    x = csub.add_parser("servicios", help="servicios y agendas con cita previa (horario y primer día disponible)")
    x.add_argument("--refrescar", action="store_true", help="ignora la caché de 6 horas")
    x.set_defaults(func=c_citas_servicios)
    x = with_agenda(csub.add_parser("dias", help="días con cita libre en una agenda"))
    x.set_defaults(func=c_citas_dias)
    x = with_agenda(csub.add_parser("horas", help="horas libres de una agenda en un día"))
    x.add_argument("-f", "--fecha", required=True, help="AAAA-MM-DD, DD/MM/AAAA, hoy o mañana")
    x.set_defaults(func=c_citas_horas)
    x = with_agenda(csub.add_parser("proxima", help="el primer día con hueco y sus horas"))
    x.set_defaults(func=c_citas_proxima)
    x = with_agenda(csub.add_parser("reservar", help="[experimental] pedir una cita; sin --confirmar llega hasta el "
                                                     "último paso y no envía nada"))
    x.add_argument("-f", "--fecha", required=True)
    x.add_argument("--hora", required=True, help="HH:MM, una de las que da `citas horas`")
    x.add_argument("--nif", required=True, help="DNI/NIE")
    x.add_argument("--nombre", required=True)
    x.add_argument("--apellido1", required=True)
    x.add_argument("--apellido2", default=None)
    x.add_argument("--email", default=None)
    x.add_argument("--movil", default=None)
    x.add_argument("--asunto", default=None, help="motivo de la cita (por defecto, el nombre de la agenda)")
    x.add_argument("--confirmar", action="store_true", help="reserva de verdad")
    x.set_defaults(func=c_citas_reservar)
    x = csub.add_parser("consultar", help="[experimental] ver una cita con tu documento y el número de cita")
    x.add_argument("--nif", required=True)
    x.add_argument("--numero", required=True, help="número de cita que dio la reserva")
    x.set_defaults(func=c_citas_consultar)

    t = sub.add_parser("tramites", help="buscar en el catálogo de trámites de la sede")
    t.add_argument("buscar", nargs="*", help="palabras a buscar (sin acentos ni mayúsculas)")
    t.add_argument("--online", action="store_true", help="solo los que se pueden presentar por internet")
    t.add_argument("-n", "--limit", type=int, default=20)
    t.add_argument("--refrescar", action="store_true", help="ignora la caché de un día")
    t.set_defaults(func=c_tramites)
    t = sub.add_parser("tramite", help="ficha de un trámite: requisitos, documentos, plazos, normativa y enlace")
    t.add_argument("id", nargs="+", help="id (uuid) de `tramites` o su nombre")
    t.set_defaults(func=c_tramite)

    t = sub.add_parser("tablon", help="anuncios del tablón de la sede")
    t.add_argument("-n", "--limit", type=int, default=20)
    t.add_argument("--buscar")
    t.set_defaults(func=c_tablon)

    se = sub.add_parser("sede", help="carpeta ciudadana y páginas de la sede")
    ssub = se.add_subparsers(title="subcomandos", metavar="SUBCOMANDO", parser_class=JsonArgumentParser)
    x = ssub.add_parser("secciones", help="secciones públicas y privadas")
    x.set_defaults(func=c_sede_secciones)
    x = ssub.add_parser("acceder", help="enlace para entrar en una sección (con Cl@ve si es privada)")
    x.add_argument("seccion", help="padron, expedientes, notificaciones, registros, borradores, datos-personales, tablon...")
    x.set_defaults(func=c_sede_acceder)
    x = ssub.add_parser("estado-clave", help="comprueba si el acceso con Cl@ve de la sede funciona ahora mismo")
    x.set_defaults(func=c_sede_estado_clave)

    n = sub.add_parser("noticias", help="últimas noticias del ayuntamiento")
    n.add_argument("-n", "--limit", type=int, default=10)
    n.add_argument("--buscar")
    n.set_defaults(func=c_noticias)
    n = sub.add_parser("agenda", help="eventos de la agenda municipal")
    n.add_argument("--desde", help="por defecto, hoy")
    n.add_argument("--hasta")
    n.add_argument("-n", "--limit", type=int, default=20)
    n.add_argument("--buscar")
    n.set_defaults(func=c_agenda)

    for parent in (ci, se):
        parent.set_defaults(func=None, _help=parent)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    if getattr(args, "func", None) is None:
        if not getattr(args, "_help", None) and banner.wants_banner():
            print(banner.render("Ayuntamiento de Monforte del Cid · cita previa, trámites, tablón, sede"))
            parser.print_help()
            return 0
        (getattr(args, "_help", None) or parser).print_help(sys.stderr)
        return 2
    return emit(lambda: args.func(args))


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
