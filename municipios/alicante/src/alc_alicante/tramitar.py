"""Trámites de Alicante que se pueden hacer en modo «tramitar» (con navegador; ver alc_connect.tramitar).

Piloto: certificado de empadronamiento en el tramitador BPM (texpcod=ES02). Comprobado el 8 dic 2026: el enlace
lleva directo a la pantalla de métodos de Cl@ve (Cl@ve Móvil, DNIe/certificado, Cl@ve permanente, eIDAS), que
funciona. Lo que hay detrás de Cl@ve (el formulario) no se ha podido ver sin identificarse: el CLI lo lee en
vivo (`tramitar estado`) en lugar de llevar los campos escritos a mano.
"""

from alc_connect.tramitar import Tramite

from .sede import WEB

TRAMITES = {
    "empadronamiento": Tramite(
        id="empadronamiento",
        nombre="Certificado de empadronamiento",
        municipio="alicante",
        comando="alc-alicante",
        inicio="https://bpm.alicante.es/OAC/TramitadorExt.jsp?idioma=es&texpcod=ES02&useClave=true",
        descripcion="Certificado de empadronamiento individual, histórico (desde 1996) o colectivo (todas las "
                    "personas inscritas en el domicilio), por la sede con firma electrónica.",
        hosts_sede=("bpm.alicante.es", "sedeelectronica.alicante.es"),
        identificacion=["clave", "certificado"],
        firma=True,
        datos=[
            {"id": "tipo", "pregunta": "¿Qué certificado necesitas?", "opciones": ["individual", "histórico", "colectivo"]},
            {"id": "finalidad", "pregunta": "¿Para qué lo necesitas? (p. ej. ayudas, matrícula escolar, trámites de extranjería)"},
            {"id": "menores", "pregunta": "¿Es de un menor a tu cargo? Si sí, ten a mano el libro de familia o el "
                                          "certificado de nacimiento.", "obligatorio": False},
        ],
        despues="La sede genera el certificado o un justificante de registro. Dile a la persona dónde descargarlo "
                "(Carpeta Ciudadana) y el número de registro.",
        ficha=f"{WEB}/es/node/1747",
        verificado="Inicio y Cl@ve comprobados el 8 dic 2026; el formulario se lee en vivo tras la identificación.",
    ),
}
