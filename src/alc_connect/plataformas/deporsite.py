"""Reservas deportivas Deporsite (T-Innova), p. ej. https://aspe.deporsite.net. La usan muchos ayuntamientos para
alquilar pistas de pádel, tenis, frontón... Es una web Laravel: la disponibilidad sale de una llamada AJAX pública
(sin usuario) protegida solo con el token CSRF de la sesión.

Cómo lo hace la propia web (TI_v2_Reservas.js, dic 2026):

1. GET de la página de reservas (p. ej. /reserva-padel): da las cookies de sesión y `<meta name="csrf-token">`.
2. POST {base}/ajax/TInnova_v2/ReservaRecursos_Selector_v2_2/llamadaAjax/solicitaDisponibilidad con
   FechaInicio=FechaFin=DD/MM/AAAA, IdCentro=-1 (cualquiera), IdDeporte, y la cabecera X-CSRF-TOKEN.
3. Respuesta: HoraInicio y Intervalo (minutos por bloque) y, por pista, `Disponibilidad`: un carácter por bloque.
   0 libre, 1 ocupado, 2 festivo, 3 fuera del plazo de reserva, 4 no disponible, 5 ocupado y fuera de plazo.
   Una franja reservable ocupa `LapsosIntervalo` bloques y solo está libre si todos son 0.

Reservar exige entrar con el usuario de deportes de la persona: el CLI devuelve el enlace (handoff), no reserva.
"""

import gzip
import http.cookiejar
import re
import urllib.error
import urllib.request
import zlib
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from ..core.auth import AuthHandoff
from ..core.cli_base import MADRID
from ..core.errors import ApiShapeError, BlockedError, UsageError
from ..core.http import HttpClient, Response
from .sta import fold

AJAX = "/ajax/TInnova_v2/ReservaRecursos_Selector_v2_2/llamadaAjax/"
ESTADOS = {"0": "libre", "1": "ocupado", "2": "festivo", "3": "fuera_de_plazo", "4": "no_disponible", "5": "fuera_de_plazo"}
_PRIORIDAD = "24351"  # el mismo orden que calculaEstiloCelda en la web


def cookie_transport():
    """Transporte urllib con cookies (la sesión Laravel liga el token CSRF a su cookie). Una jarra por cliente."""
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def transport(req: urllib.request.Request, timeout: float) -> Response:
        try:
            with opener.open(req, timeout=timeout) as r:
                raw, status, headers, url = r.read(), r.status, dict(r.headers.items()), r.geturl()
        except urllib.error.HTTPError as e:
            raw, status, headers, url = e.read() or b"", e.code, dict(e.headers.items()) if e.headers else {}, req.full_url
        enc = {k.lower(): v for k, v in headers.items()}.get("content-encoding", "").lower()
        if enc == "gzip":
            raw = gzip.decompress(raw)
        elif enc == "deflate":
            raw = zlib.decompress(raw)
        return Response(status, headers, raw, url)

    return transport


@dataclass
class Deporte:
    id: str
    nombre: str
    paginas: list[tuple[int, str]]  # (IdDeporte, ruta de la página de reserva) — una por grupo de pistas
    alias: tuple[str, ...] = ()


@dataclass
class Deporsite:
    base: str  # https://<municipio>.deporsite.net
    deportes: list[Deporte]
    aviso: str | None = None  # p. ej. condiciones para menores

    def find(self, name: str) -> Deporte:
        key = fold(name.strip())
        for d in self.deportes:
            if key in {fold(d.id), fold(d.nombre), *map(fold, d.alias)}:
                return d
        raise UsageError(f"deporte desconocido: {name!r}", extra={"deportes": [d.id for d in self.deportes]})

    def listado(self) -> dict:
        return {"deportes": [{"id": d.id, "nombre": d.nombre, "reservar": self.base + d.paginas[0][1]}
                             for d in self.deportes], "aviso": self.aviso}

    def _token(self, client: HttpClient, path: str) -> str:
        page = client.get_text(self.base + path, label="deportes-pagina")
        m = re.search(r'<meta\s+name="csrf-token"\s+content="([^"]+)"', page)
        if not m:
            raise ApiShapeError("la página de reservas no trae el token CSRF; la web puede haber cambiado")
        return m.group(1)

    def _consulta(self, client: HttpClient, token: str, referer: str, id_deporte: int, dia: date) -> dict:
        f = dia.strftime("%d/%m/%Y")
        resp = client.request("POST", self.base + AJAX + "solicitaDisponibilidad",
                              form={"FechaInicio": f, "FechaFin": f, "IdCentro": "-1", "IdDeporte": str(id_deporte)},
                              headers={"X-CSRF-TOKEN": token, "X-Requested-With": "XMLHttpRequest",
                                       "Accept": "application/json", "Referer": referer},
                              label="deportes-disponibilidad", check=False)
        if resp.status == 419:
            raise BlockedError("la web de reservas rechazó el token de sesión (CSRF)", status=419)
        err = HttpClient._check(resp)
        if err is not None:
            raise err
        data = resp.json()
        if not isinstance(data, dict):
            raise ApiShapeError("formato inesperado en la disponibilidad de pistas")
        return data

    @staticmethod
    def franjas(data: dict, dia: date, ahora: datetime | None = None) -> list[dict]:
        """Convierte la respuesta de solicitaDisponibilidad en pistas con sus franjas reservables."""
        try:
            h, m, *_ = (int(x) for x in str(data.get("HoraInicio") or "00:00").split(":"))
            inicio = h * 60 + m
            bloque = int(data.get("Intervalo") or 0)
        except ValueError as exc:
            raise ApiShapeError("hora de inicio o intervalo con formato inesperado") from exc
        pistas = []
        for p in data.get("Pistas") or []:
            disp = str(p.get("Disponibilidad") or "")
            lapsos = max(1, int(p.get("LapsosIntervalo") or 1))
            slots = []
            for i in range(0, len(disp), lapsos):
                trozo = disp[i:i + lapsos]
                ini, fin = inicio + i * bloque, inicio + (i + lapsos) * bloque
                estado = next((ESTADOS[c] for c in _PRIORIDAD if c in trozo), None)
                if estado is None:
                    estado = "libre" if set(trozo) == {"0"} else "ocupado"
                hora = f"{ini // 60:02d}:{ini % 60:02d}"
                if estado == "libre" and ahora is not None and dia == ahora.date() and ini <= ahora.hour * 60 + ahora.minute:
                    estado = "pasado"
                slots.append({"hora": hora, "fin": f"{fin // 60:02d}:{fin % 60:02d}", "estado": estado})
            pistas.append({
                "id": p.get("IdPista"), "nombre": " ".join(str(p.get("Nombre") or "").split()),
                "deportes": [d.get("Descripcion") for d in p.get("DeportesDisponibles") or []],
                "modalidades": [m.get("Descripcion") for m in p.get("ModalidadesDisponibles") or [] if m.get("Id")],
                "duracion_minutos": [bloque * lapsos * k for k in range(int(p.get("MinimoLapsoReserva") or 1),
                                                                         int(p.get("MaximoLapsoReserva") or 1) + 1)],
                "franjas": slots,
            })
        return pistas

    def disponibilidad(self, client: HttpClient, deporte: str, dia: date, *, todas: bool = False,
                       ahora: datetime | None = None) -> dict:
        d = self.find(deporte)
        ahora = ahora or datetime.now(MADRID).replace(tzinfo=None)
        token = None
        pistas: list[dict] = []
        for id_deporte, path in d.paginas:
            if token is None:
                token = self._token(client, path)
            data = self._consulta(client, token, self.base + path, id_deporte, dia)
            for p in self.franjas(data, dia, ahora):
                p["reservar"] = self.base + path
                pistas.append(p)
        libres = sum(1 for p in pistas for s in p["franjas"] if s["estado"] == "libre")
        if not todas:
            for p in pistas:
                p["franjas"] = [s for s in p["franjas"] if s["estado"] == "libre"]
        estados = {s["estado"] for p in pistas for s in p["franjas"]} if todas else set()
        out = {"deporte": d.id, "fecha": dia.isoformat(), "franjas_libres": libres, "pistas": pistas}
        if todas:
            out["estados"] = sorted(estados)
        if libres == 0:
            out["nota"] = ("No hay franjas libres ese día. La web solo deja reservar con poca antelación (normalmente "
                           "hoy y los próximos días): prueba otra fecha o `deportes proxima`.")
        if self.aviso:
            out["aviso"] = self.aviso
        return out

    def proxima(self, client: HttpClient, deporte: str, *, desde: date | None = None, dias: int = 3,
                ahora: datetime | None = None) -> dict:
        ahora = ahora or datetime.now(MADRID).replace(tzinfo=None)
        dia = desde or ahora.date()
        for _ in range(max(1, dias)):
            r = self.disponibilidad(client, deporte, dia, ahora=ahora)
            if r["franjas_libres"]:
                return r
            dia += timedelta(days=1)
        return {"deporte": self.find(deporte).id, "fecha": None, "franjas_libres": 0, "pistas": [],
                "nota": f"Sin franjas libres en los próximos {dias} días (la web no deja reservar más allá)."}

    def reservar(self, deporte: str, dia: date | None = None, hora: str | None = None) -> dict:
        d = self.find(deporte)
        url = self.base + d.paginas[0][1]
        que = " ".join(x for x in (d.nombre.lower(), dia.strftime("%d/%m/%Y") if dia else None,
                                   f"a las {hora}" if hora else None) if x)
        handoff = AuthHandoff(
            url=url, nivel="bajo", metodos=["usuario_deportes"],
            alternativas=[{"metodo": "entrar", "url": self.base + "/loginmenu"}],
            instrucciones=(f"Abre este enlace, entra con tu usuario de deportes (botón «Acceso usuarios»; si no tienes, "
                           f"puedes registrarte ahí) y elige la franja: {que}. Si tiene coste, la web te dirá cómo pagar."),
            despues="Guarda el justificante que muestra la web al terminar la reserva.")
        return {"deporte": d.id, "fecha": dia.isoformat() if dia else None, "hora": hora,
                "autenticacion": handoff.to_dict(), "aviso": self.aviso}
