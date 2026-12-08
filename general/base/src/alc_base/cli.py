"""`alc-base` (o `alc base`): trámites generales del Estado, comunes a cualquier municipio. Salida JSON.

    alc base documento validar 12345678Z
    alc base dni requisitos [--caso renovacion|primera|perdida|cambio-datos]
    alc base dni renovar --caduca 2027-03-01
    alc base dni validez --nacimiento 1990-05-04 --expedicion 2022-01-10
    alc base dni cita [--numero ... --equipo ... --validez dd/mm/aaaa --soporte AAA000000] [--perdida]
    alc base pasaporte requisitos | renovar | validez | cita        (igual que dni)
    alc base catastro rc 5111025XH9551S0002JG
    alc base catastro direccion alicante novelda "calle mayor" 4
    alc base catastro coordenadas 38.3847 -0.7679
    alc base tramites [PALABRAS] [--categoria trafico]  /  alc base tramite dgt-puntos

Códigos de salida: 0 ok, 2 uso, 3 hace falta identificarse, 5 bloqueado o servicio caído, 7 la web cambió.
"""

import argparse
import sys

from alc_connect import package_version as core_version
from alc_connect.core.cli_base import JsonArgumentParser, parse_date, today
from alc_connect.core.http import HttpClient
from alc_connect.core.output import emit

from . import catastro, identidad, tramites
from .version import VERSION


def make_client() -> HttpClient:
    """El cliente que usan los comandos con red (los tests lo sustituyen)."""
    return HttpClient()


def _wrap(payload: dict, client: HttpClient | None = None) -> dict:
    out = {"ambito": "general", **payload}
    if client is not None:
        out["reintentos"] = client.retries
    return out


def c_info(a):
    return {"ambito": "general", "version": VERSION, "alc_connect": core_version, "capacidades": {
        "documento": "Validar la letra de un DNI o NIE (sin red).",
        "dni": "Requisitos, tasas, validez, cuándo se puede renovar y enlace a la cita previa con los datos comprobados.",
        "pasaporte": "Lo mismo para el pasaporte.",
        "catastro": "Consulta pública del Catastro: inmueble por referencia, por dirección o por coordenadas.",
        "tramites": "Catálogo de trámites del Estado (DGT, AEAT, Seguridad Social, SEPE, Justicia...) con su enlace "
                    "oficial y el tipo de identificación."}}


def c_doc_validar(a):
    return _wrap(identidad.validar_documento(a.documento))


def c_requisitos(a):
    return _wrap(identidad.requisitos(a.tipo, a.caso))


def c_renovar(a):
    return _wrap(identidad.renovacion(a.tipo, parse_date(a.caduca), today()))


def c_validez(a):
    exp = parse_date(a.expedicion) if a.expedicion else today()
    return _wrap(identidad.validez(a.tipo, parse_date(a.nacimiento), exp))


def c_cita(a):
    return _wrap(identidad.cita(a.tipo, today(), numero=a.numero, equipo=a.equipo, fecha_validez=a.validez,
                                soporte=a.soporte, perdida=a.perdida))


def c_oficinas(a):
    return _wrap(identidad.oficinas(a.tipo, a.provincia))


def c_cat_rc(a):
    cl = make_client()
    return _wrap(catastro.inmueble(cl, a.referencia), cl)


def c_cat_dir(a):
    cl = make_client()
    return _wrap(catastro.direccion(cl, a.provincia, a.municipio, a.calle, a.numero, sigla=a.sigla), cl)


def c_cat_coord(a):
    cl = make_client()
    return _wrap(catastro.coordenadas(cl, a.lat, a.lon), cl)


def c_cat_municipios(a):
    cl = make_client()
    return _wrap(catastro.municipios(cl, a.provincia, a.buscar), cl)


def c_cat_calles(a):
    cl = make_client()
    return _wrap(catastro.calles(cl, a.provincia, a.municipio, " ".join(a.buscar) or None), cl)


def c_tramites(a):
    return _wrap(tramites.buscar(" ".join(a.buscar) or None, a.categoria))


def c_tramite(a):
    return _wrap(tramites.ficha(a.id))


def _documento_parser(sub, tipo: str):
    nombre = "DNI" if tipo == "dni" else "pasaporte"
    p = sub.add_parser(tipo, help=f"{nombre}: requisitos, renovación, validez y cita previa")
    s = p.add_subparsers(title="subcomandos", metavar="SUBCOMANDO", parser_class=JsonArgumentParser)
    casos = sorted(identidad.CASOS[tipo])
    x = s.add_parser("requisitos", help="documentos, tasa y exenciones")
    x.add_argument("--caso", help=f"uno de: {', '.join(casos)} (por defecto, todos)")
    x.set_defaults(func=c_requisitos, tipo=tipo)
    x = s.add_parser("renovar", help="desde cuándo puedes renovar")
    x.add_argument("--caduca", required=True, help="fecha de caducidad del documento actual")
    x.set_defaults(func=c_renovar, tipo=tipo)
    x = s.add_parser("validez", help="cuántos años vale y cuándo caduca uno nuevo")
    x.add_argument("--nacimiento", required=True)
    x.add_argument("--expedicion", help="fecha de expedición (por defecto, hoy)")
    x.set_defaults(func=c_validez, tipo=tipo)
    x = s.add_parser("cita", help="enlace a la cita previa; comprueba antes los datos que pide")
    x.add_argument("--numero", help="DNI o NIE con letra")
    x.add_argument("--equipo", help="equipo de expedición")
    x.add_argument("--validez", help="fecha de validez del DNI: dd/mm/aaaa o PERMANENTE")
    x.add_argument("--soporte", help="número de soporte (DNI electrónico)")
    x.add_argument("--perdida", action="store_true", help="el documento se ha perdido o lo han robado")
    x.set_defaults(func=c_cita, tipo=tipo)
    x = s.add_parser("oficinas", help="dónde se expide")
    x.add_argument("--provincia")
    x.set_defaults(func=c_oficinas, tipo=tipo)
    p.set_defaults(func=None, _help=p)


def build_parser() -> argparse.ArgumentParser:
    p = JsonArgumentParser(prog="alc-base", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-V", "--version", action="version", version=f"alc-base {VERSION}")
    sub = p.add_subparsers(title="comandos", metavar="COMANDO", parser_class=JsonArgumentParser)

    sub.add_parser("info", help="qué puede hacer este CLI").set_defaults(func=c_info)

    d = sub.add_parser("documento", help="validar un DNI o NIE")
    ds = d.add_subparsers(title="subcomandos", metavar="SUBCOMANDO", parser_class=JsonArgumentParser)
    x = ds.add_parser("validar", help="comprueba la letra de un DNI o NIE")
    x.add_argument("documento")
    x.set_defaults(func=c_doc_validar)
    d.set_defaults(func=None, _help=d)

    for tipo in identidad.TIPOS:
        _documento_parser(sub, tipo)

    c = sub.add_parser("catastro", help="consulta pública del Catastro")
    cs = c.add_subparsers(title="subcomandos", metavar="SUBCOMANDO", parser_class=JsonArgumentParser)
    x = cs.add_parser("rc", help="inmueble (20 caracteres) o parcela (14) por referencia catastral")
    x.add_argument("referencia")
    x.set_defaults(func=c_cat_rc)
    x = cs.add_parser("direccion", help="inmuebles de una dirección")
    x.add_argument("provincia")
    x.add_argument("municipio")
    x.add_argument("calle", help="con o sin tipo de vía: 'calle mayor', 'av constitucion', 'mayor'")
    x.add_argument("numero")
    x.add_argument("--sigla", help="tipo de vía del Catastro (CL, AV, PZ...) si no va en la calle")
    x.set_defaults(func=c_cat_dir)
    x = cs.add_parser("coordenadas", help="parcela en un punto (lat lon, WGS84)")
    x.add_argument("lat", type=float)
    x.add_argument("lon", type=float)
    x.set_defaults(func=c_cat_coord)
    x = cs.add_parser("municipios", help="municipios de una provincia")
    x.add_argument("provincia")
    x.add_argument("--buscar")
    x.set_defaults(func=c_cat_municipios)
    x = cs.add_parser("calles", help="calles de un municipio")
    x.add_argument("provincia")
    x.add_argument("municipio")
    x.add_argument("buscar", nargs="*")
    x.set_defaults(func=c_cat_calles)
    c.set_defaults(func=None, _help=c)

    t = sub.add_parser("tramites", help="catálogo de trámites del Estado")
    t.add_argument("buscar", nargs="*")
    t.add_argument("--categoria", help=", ".join(tramites.CATEGORIAS))
    t.set_defaults(func=c_tramites)
    t = sub.add_parser("tramite", help="ficha de un trámite con su enlace e identificación")
    t.add_argument("id")
    t.set_defaults(func=c_tramite)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    if getattr(args, "func", None) is None:
        (getattr(args, "_help", None) or parser).print_help(sys.stderr)
        return 2
    return emit(lambda: args.func(args))


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
