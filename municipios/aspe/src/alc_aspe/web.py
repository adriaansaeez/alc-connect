"""Web municipal https://aspe.es (WordPress): noticias por la API REST pública de WordPress. La agenda cultural no
está en la API (se publica en PDF y en notikumi.com)."""

from alc_connect.core.errors import ApiShapeError
from alc_connect.core.http import HttpClient
from alc_connect.plataformas.htmlx import text

WP = "https://aspe.es/wp-json/"


def noticias(client: HttpClient, *, limit: int = 10, buscar: str | None = None) -> dict:
    params = {"per_page": max(1, min(limit, 50)), "_fields": "id,date,link,title,excerpt"}
    if buscar:
        params["search"] = buscar
    raw = client.get_json(WP + "wp/v2/posts", params=params, label="noticias")
    if not isinstance(raw, list):
        raise ApiShapeError("formato inesperado en las noticias")
    items = [{"id": p["id"], "fecha": p.get("date"), "titulo": text(p.get("title", {}).get("rendered", "")),
              "resumen": text(p.get("excerpt", {}).get("rendered", ""))[:400] or None, "url": p.get("link")} for p in raw]
    return {"count": len(items), "buscar": buscar, "noticias": items}
