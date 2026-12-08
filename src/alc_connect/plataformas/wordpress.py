"""Webs municipales en WordPress (muchas de la provincia las hace la Diputación de Alicante): noticias por la API
REST de WordPress (wp/v2/posts) y agenda por la de The Events Calendar (tribe/events/v1). Ambas son públicas."""

from datetime import date

from ..core.errors import ApiShapeError
from ..core.htmlx import text
from ..core.http import HttpClient


def _api(web: str) -> str:
    return web.rstrip("/") + "/wp-json/"


def noticias(client: HttpClient, web: str, *, limit: int = 10, buscar: str | None = None) -> dict:
    params = {"per_page": max(1, min(limit, 50)), "_fields": "id,date,link,title,excerpt"}
    if buscar:
        params["search"] = buscar
    raw = client.get_json(_api(web) + "wp/v2/posts", params=params, label="noticias")
    if not isinstance(raw, list):
        raise ApiShapeError("formato inesperado en las noticias")
    items = [{"id": p["id"], "fecha": p.get("date"), "titulo": text(p.get("title", {}).get("rendered", "")),
              "resumen": text(p.get("excerpt", {}).get("rendered", ""))[:400] or None, "url": p.get("link")} for p in raw]
    return {"count": len(items), "buscar": buscar, "noticias": items}


def agenda(client: HttpClient, web: str, *, desde: date | None = None, hasta: date | None = None, limit: int = 20,
           buscar: str | None = None) -> dict:
    params: dict = {"per_page": max(1, min(limit, 50))}
    if desde:
        params["start_date"] = desde.isoformat()
    if hasta:
        params["end_date"] = hasta.isoformat() + " 23:59:59"
    if buscar:
        params["search"] = buscar
    raw = client.get_json(_api(web) + "tribe/events/v1/events", params=params, label="agenda")
    if not isinstance(raw, dict) or "events" not in raw:
        raise ApiShapeError("formato inesperado en la agenda")
    items = []
    for e in raw["events"]:
        venue = e.get("venue") if isinstance(e.get("venue"), dict) else {}
        items.append({
            "id": e.get("id"), "titulo": text(e.get("title", "")), "inicio": e.get("start_date"), "fin": e.get("end_date"),
            "todo_el_dia": bool(e.get("all_day")), "lugar": text(venue.get("venue", "")) or None,
            "coste": e.get("cost") or None, "descripcion": text(e.get("description", ""))[:400] or None, "url": e.get("url"),
        })
    return {"count": len(items), "total": raw.get("total"), "eventos": items}
