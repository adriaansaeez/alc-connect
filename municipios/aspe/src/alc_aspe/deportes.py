"""Reservas de pistas en https://aspe.deporsite.net (Deporsite / T-Innova; lógica en alc_connect.plataformas.deporsite).

Ids de deporte comprobados el 8 dic 2026: 1 pádel (pistas 1 y 2, franjas de 90 min desde las 8:00), 5 pádel
(pista 3, franjas desde las 8:30), 2 tenis (pistas 1 y 2, 60 o 120 min)."""

from alc_connect.plataformas.deporsite import Deporsite, Deporte

DEPORSITE = Deporsite(
    base="https://aspe.deporsite.net",
    deportes=[
        Deporte("padel", "Pádel", [(1, "/reserva-padel"), (5, "/reserva-padel3")], alias=("paddle", "pistas de padel")),
        Deporte("tenis", "Tenis", [(2, "/reserva-tenis")], alias=("tennis",)),
    ],
    aviso="Los menores de 16 años reservan por teléfono (965 49 40 92) o en la recepción de las instalaciones "
          "(Av. Orihuela, 100).",
)
