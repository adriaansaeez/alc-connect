"""`alc-novelda` (o `alc novelda`): Ayuntamiento de Novelda desde la terminal. Salida JSON.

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

from . import citas, sede, web
from .version import VERSION

MUNICIPIO = {"id": "novelda", "nombre": "Novelda", "web": "https://www.novelda.es", "sede": sede.ROOT,
             "telefono": "965 60 26 90", "direccion": "Plaza de España, 1, 03660 Novelda"}


def make_client() -> HttpClient:
    """El cliente que usan todos los comandos (los tests lo sustituyen)."""
    return HttpClient()


def _wrap(payload: dict, client: HttpClient | None = None) -> dict:
    out = {"municipio": "novelda", **payload}
    if client is not None:
        out["reintentos"] = client.retries
    return out


def c_info(a):
    return {"municipio": MUNICIPIO, "version": VERSION,
            "alc_connect": core_version, "capacidades": {
                "citas": "Cita previa en la OMAC: servicios, días y horas libres (lectura); reservar y consultar (experimental).",
                "tramites": "Catálogo de trámites de la sede electrónica: buscar, filtrar y ver la ficha completa.",
                "sede": "Enlaces a la carpeta ciudadana (padrón, expedientes, notificaciones) con identificación delegada.",
                "noticias": "Últimas noticias del ayuntamiento.", "agenda": "Eventos de la agenda municipal."}}


def c_citas_servicios(a):
    cl = make_client()
    return _wrap(citas.servicios(cl, refresh=a.refrescar), cl)


def c_citas_dias(a):
    cl = make_client()
    return _wrap(citas.dias(cl, a.servicio, centro=a.centro, todos=a.todos), cl)


def c_citas_horas(a):
    cl = make_client()
    return _wrap(citas.horas(cl, a.servicio, parse_date(a.fecha), centro=a.centro), cl)


def c_citas_proxima(a):
    cl = make_client()
    return _wrap(citas.proxima(cl, a.servicio, centro=a.centro), cl)


def c_citas_reservar(a):
    cl = make_client()
    persona = {"nif": a.nif, "nombre": a.nombre, "apellidos": a.apellidos, "email": a.email, "telefono": a.telefono,
               "observaciones": a.observaciones}
    return _wrap(citas.reservar(cl, a.servicio, parse_date(a.fecha), a.hora, persona, confirmar=a.confirmar,
                                centro=a.centro), cl)


def c_citas_consultar(a):
    cl = make_client()
    return _wrap(citas.consultar(cl, a.nif, a.pin, raw=a.crudo), cl)


def c_citas_anular(a):
    cl = make_client()
    return _wrap(citas.anular(cl, localizador=a.localizador, nif=a.nif, pin=a.pin,
                              fecha=parse_date(a.fecha) if a.fecha else None, hora=a.hora, confirmar=a.confirmar), cl)


def c_tramites(a):
    cl = make_client()
    return _wrap(sede.tramites(cl, " ".join(a.buscar) or None, area=a.area, online=a.online, limit=a.limit,
                               refresh=a.refrescar), cl)


def c_tramite(a):
    cl = make_client()
    return _wrap(sede.tramite(cl, a.id), cl)


def c_areas(a):
    cl = make_client()
    return _wrap(sede.areas(cl), cl)


def c_sede_secciones(a):
    return _wrap(sede.secciones())


def c_sede_acceder(a):
    return _wrap(sede.acceder(a.seccion))


def c_sede_estado_clave(a):
    cl = make_client()
    return _wrap(sede.estado_clave(cl), cl)


def c_noticias(a):
    cl = make_client()
    return _wrap(web.noticias(cl, limit=a.limit, buscar=a.buscar), cl)


def c_agenda(a):
    cl = make_client()
    desde = parse_date(a.desde) if a.desde else None
    hasta = parse_date(a.hasta) if a.hasta else None
    return _wrap(web.agenda(cl, desde=desde, hasta=hasta, limit=a.limit, buscar=a.buscar), cl)


def build_parser() -> argparse.ArgumentParser:
    p = JsonArgumentParser(prog="alc-novelda", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-V", "--version", action="version", version=f"alc-novelda {VERSION}")
    sub = p.add_subparsers(title="comandos", metavar="COMANDO", parser_class=JsonArgumentParser)

    s = sub.add_parser("info", help="qué puede hacer este CLI y datos de contacto del ayuntamiento")
    s.set_defaults(func=c_info)

    ci = sub.add_parser("citas", help="cita previa en la OMAC")
    csub = ci.add_subparsers(title="subcomandos", metavar="SUBCOMANDO", parser_class=JsonArgumentParser)

    def with_service(sp):
        sp.add_argument("servicio", help="id o parte del nombre del servicio (p. ej. 14, padron, 'certificados digitales')")
        sp.add_argument("--centro", type=int, default=None, help="id del centro (Novelda solo tiene el 1)")
        return sp

    x = csub.add_parser("servicios", help="centros y servicios con cita previa")
    x.add_argument("--refrescar", action="store_true", help="ignora la caché de un día")
    x.set_defaults(func=c_citas_servicios)
    x = with_service(csub.add_parser("dias", help="días con cita libre para un servicio"))
    x.add_argument("--todos", action="store_true", help="incluye el calendario completo (completos y festivos)")
    x.set_defaults(func=c_citas_dias)
    x = with_service(csub.add_parser("horas", help="horas libres de un servicio en un día"))
    x.add_argument("-f", "--fecha", required=True, help="AAAA-MM-DD, DD/MM/AAAA, hoy o mañana")
    x.set_defaults(func=c_citas_horas)
    x = with_service(csub.add_parser("proxima", help="el primer día con hueco y sus horas"))
    x.set_defaults(func=c_citas_proxima)
    x = with_service(csub.add_parser("reservar", help="pedir una cita (devuelve PIN y localizador); sin --confirmar solo simula"))
    x.add_argument("-f", "--fecha", required=True)
    x.add_argument("--hora", required=True, help="HH:MM, una de las que da `citas horas`")
    x.add_argument("--nif", required=True, help="DNI/NIE")
    x.add_argument("--nombre", required=True)
    x.add_argument("--apellidos", required=True)
    x.add_argument("--email", default=None, help="para recibir la confirmación y el PIN")
    x.add_argument("--telefono", default=None)
    x.add_argument("--observaciones", default=None)
    x.add_argument("--confirmar", action="store_true", help="envía la reserva de verdad")
    x.set_defaults(func=c_citas_reservar)
    x = csub.add_parser("consultar", help="[experimental] tus citas, con NIF y PIN")
    x.add_argument("--nif", required=True)
    x.add_argument("--pin", required=True)
    x.add_argument("--crudo", action="store_true", help="incluye la respuesta completa del servidor")
    x.set_defaults(func=c_citas_consultar)
    x = csub.add_parser("anular", help="anular una cita (por localizador, o con NIF y PIN); sin --confirmar solo simula")
    x.add_argument("--localizador", default=None, help="el que devolvió `citas reservar` en este equipo; no hace falta DNI")
    x.add_argument("--nif", default=None)
    x.add_argument("--pin", default=None)
    x.add_argument("-f", "--fecha", default=None, help="si tienes varias citas")
    x.add_argument("--hora", default=None)
    x.add_argument("--confirmar", action="store_true", help="anula la cita de verdad")
    x.set_defaults(func=c_citas_anular)

    t = sub.add_parser("tramites", help="buscar en el catálogo de trámites de la sede")
    t.add_argument("buscar", nargs="*", help="palabras a buscar (sin acentos ni mayúsculas)")
    t.add_argument("--area", help="filtra por área (id o parte del nombre; ver `areas`)")
    t.add_argument("--online", action="store_true", help="solo los que se pueden hacer por internet")
    t.add_argument("-n", "--limit", type=int, default=20)
    t.add_argument("--refrescar", action="store_true")
    t.set_defaults(func=c_tramites)
    t = sub.add_parser("tramite", help="ficha completa de un trámite (requisitos, plazos, tasas, cómo hacerlo)")
    t.add_argument("id", help="id o código del trámite (de `tramites`)")
    t.set_defaults(func=c_tramite)
    t = sub.add_parser("areas", help="áreas del catálogo de trámites")
    t.set_defaults(func=c_areas)

    se = sub.add_parser("sede", help="carpeta ciudadana y páginas de la sede")
    ssub = se.add_subparsers(title="subcomandos", metavar="SUBCOMANDO", parser_class=JsonArgumentParser)
    x = ssub.add_parser("secciones", help="secciones públicas y privadas")
    x.set_defaults(func=c_sede_secciones)
    x = ssub.add_parser("acceder", help="enlace para entrar en una sección (con Cl@ve o certificado si es privada)")
    x.add_argument("seccion", help="padron, expedientes, notificaciones, registros, datos-personales, tablon...")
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
            print(banner.render("Ayuntamiento de Novelda · cita previa, trámites, sede, agenda"))
            parser.print_help()
            return 0
        (getattr(args, "_help", None) or parser).print_help(sys.stderr)
        return 2
    return emit(lambda: args.func(args))


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
