"""Catastro: los servicios web públicos de la Dirección General del Catastro (sin identificarse, en JSON).

Base: https://ovc.catastro.meh.es/OVCServWeb/OVCWcfCallejero/  (COVCCallejero.svc/json y COVCCoordenadas.svc/json).
Devuelven datos no protegidos: dirección, uso, superficie, año de construcción y referencia catastral. Titular y
valor catastral son datos protegidos y solo salen en la sede del Catastro identificándose (handoff).

Formas comprobadas en vivo el 8 dic 2026 con inmuebles de Novelda.
"""

import re
import unicodedata

from alc_connect.core.auth import AuthHandoff
from alc_connect.core.errors import ApiShapeError, UsageError
from alc_connect.core.http import HttpClient

ROOT = "https://ovc.catastro.meh.es/OVCServWeb/OVCWcfCallejero/"
CALLEJERO = ROOT + "COVCCallejero.svc/json/"
COORDENADAS = ROOT + "COVCCoordenadas.svc/json/"
SEDE = "https://www1.sedecatastro.gob.es"

SIGLAS = {"CALLE": "CL", "C": "CL", "C/": "CL", "AVENIDA": "AV", "AVDA": "AV", "AVINGUDA": "AV", "PLAZA": "PZ",
          "PLAÇA": "PZ", "PL": "PZ", "PASEO": "PS", "PASSEIG": "PS", "CAMINO": "CM", "CAMI": "CM", "CARRETERA": "CR",
          "CTRA": "CR", "PARTIDA": "PD", "PDA": "PD", "TRAVESIA": "TR", "RONDA": "RD", "GLORIETA": "GL", "PASAJE": "PJ",
          "URBANIZACION": "UR", "URB": "UR", "CALLEJON": "CJ", "BARRIO": "BO"}
SIGLAS_VALIDAS = set(SIGLAS.values()) | {"CL", "AV", "PZ", "PS", "CM", "CR", "PD", "TR", "RD", "GL", "PJ", "UR", "CJ", "BO"}


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", (text or "").strip().upper())
    return "".join(c for c in text if not unicodedata.combining(c))


def _api_name(text: str) -> str:
    """El Catastro espera nombres en mayúsculas sin acentos (ALICANTE, NOVELDA, EMILIO CASTELAR)."""
    return re.sub(r"\s+", " ", _fold(text))


def _result(data: dict, key: str) -> dict:
    if not isinstance(data, dict) or key not in data or not isinstance(data[key], dict):
        raise ApiShapeError("respuesta del Catastro con forma inesperada")
    return data[key]


def _errores(res: dict) -> list[dict]:
    lerr = res.get("lerr")
    if isinstance(lerr, dict):
        lerr = lerr.get("err")
    return [{"codigo": e.get("cod"), "descripcion": e.get("des")} for e in (lerr or []) if isinstance(e, dict)]


def _as_list(x) -> list:
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


def separar_sigla(calle: str, sigla: str | None) -> tuple[str | None, str]:
    """'Calle Mayor' -> ('CL', 'MAYOR'); 'AV de la Constitución' -> ('AV', 'DE LA CONSTITUCION'); 'Mayor' -> (None, 'MAYOR')."""
    nombre = _api_name(calle)
    if sigla:
        s = _fold(sigla).rstrip(".")
        return SIGLAS.get(s, s), nombre
    head, _, rest = nombre.partition(" ")
    head = head.rstrip(".")
    if rest and (head in SIGLAS or head in SIGLAS_VALIDAS):
        return SIGLAS.get(head, head), rest
    return None, nombre


# --- referencia catastral ------------------------------------------------------------------------------------------

def normalizar_rc(rc: str) -> str:
    r = re.sub(r"[\s\-]", "", rc or "").upper()
    if len(r) not in (14, 18, 20) or not r.isalnum():
        raise UsageError(f"referencia catastral no válida: {rc!r}",
                         hint="son 20 caracteres (inmueble) o los 14 primeros (parcela), p. ej. 5111025XH9551S0002JG")
    return r


def url_ficha(rc: str) -> str:
    return f"{SEDE}/CYCBienInmueble/OVCListaBienes.aspx?rc1={rc[:7]}&rc2={rc[7:14]}"


def _rc(rc: dict) -> str:
    return "".join(rc.get(k, "") for k in ("pc1", "pc2", "car", "cc1", "cc2"))


def _num(text) -> float | int | None:
    if text in (None, ""):
        return None
    try:
        v = float(str(text).replace(",", "."))
    except ValueError:
        return None
    return int(v) if v.is_integer() else v


def _direccion(dt: dict) -> dict:
    locs = dt.get("locs", {})
    urb = locs.get("lous", {}).get("lourb") if isinstance(locs.get("lous"), dict) else None
    out = {"provincia": dt.get("np"), "municipio": dt.get("nm"),
           "ine": (dt.get("loine", {}).get("cp", "") + dt.get("loine", {}).get("cm", "").zfill(3)) or None}
    if urb:
        d, li = urb.get("dir", {}), urb.get("loint", {})
        out.update(tipo="urbano", sigla=d.get("tv"), via=d.get("nv"), numero=d.get("pnp"),
                   escalera=li.get("es"), planta=li.get("pt"), puerta=li.get("pu"), codigo_postal=urb.get("dp"))
        txt = " ".join(x for x in (d.get("tv"), d.get("nv"), d.get("pnp")) if x)
        extra = " ".join(f"{k}:{v}" for k, v in (("Es", li.get("es")), ("Pl", li.get("pt")), ("Pt", li.get("pu"))) if v)
        out["texto"] = f"{txt} {extra}".strip() + f", {urb.get('dp') or ''} {dt.get('nm') or ''}".rstrip()
    else:
        rus = locs.get("lors", {}).get("lorus", {}) if isinstance(locs.get("lors"), dict) else {}
        out.update(tipo="rustico", poligono=rus.get("cpp", {}).get("cpo"), parcela=rus.get("cpp", {}).get("cpa"),
                   paraje=rus.get("npa"))
        out["texto"] = (f"Polígono {out['poligono']} parcela {out['parcela']}" + (f", {out['paraje']}" if out["paraje"] else "")
                        + f", {dt.get('nm') or ''}").strip(", ")
    return out


def _inmueble(rc: dict, dt: dict, debi: dict | None) -> dict:
    ref = _rc(rc)
    debi = debi or {}
    return {"referencia_catastral": ref, "direccion": _direccion(dt), "uso": debi.get("luso"),
            "superficie_construida_m2": _num(debi.get("sfc")), "participacion_pct": _num(debi.get("cpt")),
            "ano_construccion": _num(debi.get("ant")), "ficha": url_ficha(ref)}


def inmueble(client: HttpClient, rc: str) -> dict:
    """Datos no protegidos de un inmueble (20 caracteres) o de todos los de una parcela (14)."""
    ref = normalizar_rc(rc)
    res = _result(client.get_json(CALLEJERO + "Consulta_DNPRC", params={"RefCat": ref}, label="GET Consulta_DNPRC"),
                  "consulta_dnprcResult")
    errs = _errores(res)
    items, extra = [], {}
    if "bico" in res:
        bi = res["bico"].get("bi", {})
        items.append(_inmueble(bi.get("idbi", {}).get("rc", {}), bi.get("dt", {}), bi.get("debi")))
        finca = res["bico"].get("finca", {})
        extra = {"parcela": {"descripcion": finca.get("ltp"), "superficie_m2": _num(finca.get("dff", {}).get("ss")),
                             "cartografia": finca.get("infgraf", {}).get("igraf")},
                 "construcciones": [{"uso": c.get("lcd"), "tipo": c.get("dvcons", {}).get("dtip"),
                                     "superficie_m2": _num(c.get("dfcons", {}).get("stl"))}
                                    for c in _as_list(res["bico"].get("lcons"))]}
    else:
        for r in _as_list(res.get("lrcdnp", {}).get("rcdnp")):
            items.append(_inmueble(r.get("rc", {}), r.get("dt", {}), r.get("debi")))
    if not items:
        raise UsageError(errs[0]["descripcion"].capitalize() if errs else "el Catastro no devolvió ningún inmueble",
                         extra={"errores_catastro": errs})
    return {"referencia": ref, "count": len(items), "inmuebles": items, **extra,
            "datos_protegidos": _handoff_protegidos(ref)}


def _handoff_protegidos(ref: str) -> dict:
    return AuthHandoff(
        url=f"{SEDE}/", nivel="medio",
        instrucciones=("Titular, valor catastral y certificados son datos protegidos: entra en la Sede Electrónica del "
                       f"Catastro con Cl@ve o certificado y busca la referencia {ref}."),
        despues="Desde la sede puedes descargar el certificado catastral si eres titular.").to_dict()


# --- callejero ------------------------------------------------------------------------------------------------------

def municipios(client: HttpClient, provincia: str, buscar: str | None = None) -> dict:
    params = {"Provincia": _api_name(provincia), "Municipio": _api_name(buscar) if buscar else ""}
    res = _result(client.get_json(CALLEJERO + "ObtenerMunicipios", params=params, label="GET ObtenerMunicipios"),
                  "consulta_municipieroResult")
    errs = _errores(res)
    items = [{"nombre": m.get("nm"), "codigo_catastro": m.get("locat", {}).get("cmc"),
              "ine": (m.get("loine", {}).get("cp", "").zfill(2) + m.get("loine", {}).get("cm", "").zfill(3))}
             for m in _as_list(res.get("municipiero", {}).get("muni"))]
    if not items and errs:
        raise UsageError(errs[0]["descripcion"].capitalize(), extra={"errores_catastro": errs})
    return {"provincia": params["Provincia"], "count": len(items), "municipios": items}


def calles(client: HttpClient, provincia: str, municipio: str, buscar: str | None = None) -> dict:
    sigla, nombre = separar_sigla(buscar, None) if buscar else (None, "")
    params = {"Provincia": _api_name(provincia), "Municipio": _api_name(municipio), "TipoVia": sigla or "",
              "NomVia": nombre}
    res = _result(client.get_json(CALLEJERO + "ObtenerCallejero", params=params, label="GET ObtenerCallejero"),
                  "consulta_callejeroResult")
    errs = _errores(res)
    items = [{"sigla": c.get("dir", {}).get("tv"), "nombre": c.get("dir", {}).get("nv"),
              "codigo_via": _num(c.get("dir", {}).get("cv")), "tipo": c.get("dirine", {}).get("sine")}
             for c in _as_list(res.get("callejero", {}).get("calle"))]
    if not items and errs:
        raise UsageError(errs[0]["descripcion"].capitalize(), extra={"errores_catastro": errs})
    return {"provincia": params["Provincia"], "municipio": params["Municipio"], "count": len(items), "calles": items}


def direccion(client: HttpClient, provincia: str, municipio: str, calle: str, numero: str,
              sigla: str | None = None) -> dict:
    """Inmuebles de un portal. Si el número no existe, devuelve los números cercanos que sí existen."""
    tv, nv = separar_sigla(calle, sigla)
    tv = tv or "CL"
    base = {"Provincia": _api_name(provincia), "Municipio": _api_name(municipio)}
    res = _result(client.get_json(CALLEJERO + "Consulta_DNPLOC",
                                  params={**base, "Sigla": tv, "Calle": nv, "Numero": numero, "Bloque": "",
                                          "Escalera": "", "Planta": "", "Puerta": ""}, label="GET Consulta_DNPLOC"),
                  "consulta_dnplocResult")
    errs = _errores(res)
    items = []
    if "bico" in res:
        bi = res["bico"].get("bi", {})
        items.append(_inmueble(bi.get("idbi", {}).get("rc", {}), bi.get("dt", {}), bi.get("debi")))
    for r in _as_list(res.get("lrcdnp", {}).get("rcdnp")):
        items.append(_inmueble(r.get("rc", {}), r.get("dt", {}), r.get("debi")))
    out = {"consulta": {**base, "sigla": tv, "calle": nv, "numero": numero}, "count": len(items), "inmuebles": items}
    if items:
        return out
    # El número no existe: el Catastro ofrece los de la misma calle.
    near = [{"numero": n.get("num", {}).get("pnp"), "letra": (n.get("num", {}).get("plp") or "").strip() or None,
             "parcela": n.get("pc", {}).get("pc1", "") + n.get("pc", {}).get("pc2", "")}
            for n in _as_list(res.get("numerero", {}).get("nump"))]
    if not near:
        nres = _result(client.get_json(CALLEJERO + "ObtenerNumerero",
                                       params={**base, "TipoVia": tv, "NomVia": nv, "Numero": numero},
                                       label="GET ObtenerNumerero"), "consulta_numereroResult")
        near = [{"numero": n.get("num", {}).get("pnp"), "letra": (n.get("num", {}).get("plp") or "").strip() or None,
                 "parcela": n.get("pc", {}).get("pc1", "") + n.get("pc", {}).get("pc2", "")}
                for n in _as_list(nres.get("nump"))]
        errs = errs or _errores(nres)
    raise UsageError(errs[0]["descripcion"].capitalize() if errs else "no hay inmuebles en esa dirección",
                     hint="prueba con uno de los números cercanos o busca la calle con `catastro calles`",
                     extra={"errores_catastro": errs, "numeros_cercanos": near})


def coordenadas(client: HttpClient, lat: float, lon: float) -> dict:
    """La parcela en un punto (WGS84), p. ej. la ubicación que comparte alguien por WhatsApp."""
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise UsageError("coordenadas fuera de rango", hint="latitud y longitud en grados decimales, p. ej. 38.3847 -0.7679")
    res = _result(client.get_json(COORDENADAS + "Consulta_RCCOOR",
                                  params={"CoorX": f"{lon:.6f}", "CoorY": f"{lat:.6f}", "SRS": "EPSG:4326"},
                                  label="GET Consulta_RCCOOR"), "Consulta_RCCOORResult")
    errs = _errores(res)
    items = []
    for c in _as_list(res.get("coordenadas", {}).get("coord")):
        pc = c.get("pc", {}).get("pc1", "") + c.get("pc", {}).get("pc2", "")
        items.append({"parcela": pc, "direccion": c.get("ldt"), "ficha": url_ficha(pc) if len(pc) == 14 else None})
    if not items:
        raise UsageError(errs[0]["descripcion"].capitalize() if errs else "no hay ninguna parcela en ese punto",
                         extra={"errores_catastro": errs})
    return {"lat": lat, "lon": lon, "count": len(items), "parcelas": items}
