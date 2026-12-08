"""La parte del modo «tramitar» que mueve un navegador de verdad. Necesita Playwright (extra opcional
`navegador`): se importa solo cuando un comando lo usa, así el resto del CLI sigue siendo librería estándar.

Cada comando se conecta por CDP al navegador de la sesión, hace una cosa y se desconecta sin cerrarlo.
Salvaguardas que no dependen del agente:

- En las páginas de identificación (Cl@ve, eIDAS, FNMT) no se lee el formulario ni se escribe nada.
- Nunca se rellenan campos de contraseña, PIN, códigos, tarjetas o IBAN.
- Nunca se pulsa un botón de firma. Los botones que presentan algo (enviar, registrar, pagar...) piden
  `confirmar=True`, que el agente solo debe pasar tras el «sí» expreso de la persona.
"""

import contextlib
import time
from pathlib import Path

from ..core.errors import UsageError
from . import (SIGUIENTE, Tramite, clasificar, es_credencial, es_firma, es_identificacion, es_presentar,
               sesion)
from .sesion import NavegadorNoDisponible

TEXTO_MAX = 4000

# Lee los campos visibles de la página. Cada campo lleva `ref`: lo que el agente pasa en `rellenar`.
_JS_CAMPOS = r"""
() => {
  const vis = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return e.type === 'hidden' || (r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'); };
  const lab = e => {
    if (e.labels && e.labels.length) return [...e.labels].map(l => l.innerText).join(' ');
    if (e.getAttribute('aria-label')) return e.getAttribute('aria-label');
    const by = e.getAttribute('aria-labelledby');
    if (by) return by.split(' ').map(i => (document.getElementById(i)||{}).innerText||'').join(' ');
    const l = e.closest('label'); if (l) return l.innerText;
    const td = e.closest('td'); if (td && td.previousElementSibling) return td.previousElementSibling.innerText;
    return e.placeholder || e.title || '';
  };
  const out = []; const radios = {};
  document.querySelectorAll('input, select, textarea').forEach((e, i) => {
    const tipo = e.tagName === 'INPUT' ? (e.type || 'text') : e.tagName.toLowerCase();
    if (['submit','button','image','reset'].includes(tipo)) return;
    if (!vis(e) || e.disabled) return;
    const ref = e.name || e.id || ('campo_' + i);
    if (!e.dataset.alcRef) e.dataset.alcRef = ref;
    if (tipo === 'radio') {
      const g = radios[ref] || (radios[ref] = {ref, tipo, etiqueta: '', obligatorio: e.required, opciones: [], valor: null});
      g.opciones.push({valor: e.value, texto: lab(e).trim()});
      if (e.checked) g.valor = e.value;
      return;
    }
    if (tipo === 'hidden') return;
    const c = {ref, nombre: e.name || null, id: e.id || null, tipo, etiqueta: lab(e).trim().slice(0, 200),
               obligatorio: e.required || e.getAttribute('aria-required') === 'true',
               autocomplete: e.getAttribute('autocomplete') || null};
    if (tipo === 'select') c.opciones = [...e.options].map(o => ({valor: o.value, texto: o.text.trim()}));
    if (tipo === 'checkbox') c.valor = e.checked; else if (tipo !== 'password') c.valor = e.value;
    out.push(c);
  });
  Object.values(radios).forEach(g => {
    const f = document.querySelector(`[data-alc-ref="${CSS.escape(g.ref)}"]`);
    const fs = f && f.closest('fieldset'); g.etiqueta = fs && fs.querySelector('legend') ? fs.querySelector('legend').innerText.trim() : g.ref;
    out.push(g);
  });
  const botones = [...document.querySelectorAll('button, input[type=submit], input[type=button], a.btn, a.boton, [role=button]')]
    .filter(vis).map(b => (b.innerText || b.value || b.getAttribute('aria-label') || '').trim()).filter(Boolean).slice(0, 40);
  return {campos: out, botones};
}
"""


def _importar():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise NavegadorNoDisponible(
            "este comando necesita Playwright (extra opcional `navegador`)",
            hint="instala el municipio con el extra: `alc instalar <municipio> --navegador`; para un navegador local, "
                 "además `playwright install chromium`. Mientras, usa el enlace de `tramitar plan` (modo handoff).") from exc
    return sync_playwright


@contextlib.contextmanager
def conectar(s: dict):
    """La página activa de la sesión, conectada por CDP (sin cerrar el navegador al salir)."""
    sync_playwright = _importar()
    p = sync_playwright().start()
    try:
        try:
            browser = p.chromium.connect_over_cdp(s["cdp"], timeout=30000)
        except Exception as exc:  # noqa: BLE001
            raise NavegadorNoDisponible("no se pudo conectar con el navegador de la sesión",
                                        hint="puede haber caducado en el proveedor; ciérrala y empieza otra",
                                        extra={"sesion": s["id"]}) from exc
        ctx = browser.contexts[0] if browser.contexts else browser.new_context()
        pages = [pg for pg in ctx.pages if not pg.url.startswith("devtools://")]
        page = pages[-1] if pages else ctx.new_page()
        page.set_default_timeout(20000)
        yield page
    finally:
        with contextlib.suppress(Exception):
            p.stop()


def leer(page, t: Tramite, *, con_texto: bool = True) -> dict:
    url = page.url
    with contextlib.suppress(Exception):
        page.wait_for_load_state("domcontentloaded", timeout=10000)
    titulo = ""
    with contextlib.suppress(Exception):
        titulo = page.title()
    if es_identificacion(url):
        # En Cl@ve no leemos nada: solo decimos dónde está.
        fase = "identificacion"
        return {"fase": fase, "url": url.split("?")[0], "titulo": titulo, "siguiente": SIGUIENTE[fase]}
    texto = ""
    with contextlib.suppress(Exception):
        texto = page.inner_text("body", timeout=5000)
    info = {"campos": [], "botones": []}
    with contextlib.suppress(Exception):
        info = page.evaluate(_JS_CAMPOS)
    campos = [c | {"credencial": True, "valor": None} if es_credencial(c) else c for c in info["campos"]]
    fase = clasificar(url, texto, campos, t.hosts_sede)
    out = {"fase": fase, "url": url, "titulo": titulo, "siguiente": SIGUIENTE[fase]}
    if fase == "fuera":
        out["url"] = url.split("?")[0]
        return out
    out["campos"] = campos
    out["botones"] = [{"texto": b, "firma": es_firma(b), "presenta": es_presentar(b)} for b in info["botones"]]
    if con_texto:
        out["texto"] = " ".join(texto.split())[:TEXTO_MAX]
    return out


def iniciar(t: Tramite, proveedor: str) -> dict:
    _importar()
    s = sesion.crear(t.id, proveedor)
    try:
        with conectar(s) as page:
            with contextlib.suppress(Exception):
                page.goto(t.inicio, wait_until="domcontentloaded", timeout=45000)
            estado = leer(page, t, con_texto=False)
    except Exception:
        sesion.cerrar(s)
        raise
    out = {"sesion": sesion.publica(s), "estado": estado}
    if s.get("vista"):
        out["mensaje_para_la_persona"] = (
            f"Abre este enlace para hacer «{t.nombre}» conmigo: {s['vista']} . Verás la web oficial del "
            "ayuntamiento. Identifícate tú con Cl@ve o tu certificado (yo no veo tus claves) y avísame cuando estés "
            f"dentro. El enlace caduca en {sesion.minutos()} minutos.")
    elif s["proveedor"] == "local":
        out["mensaje_para_la_persona"] = (f"Se ha abierto una ventana del navegador con «{t.nombre}». Identifícate "
                                          "tú con Cl@ve o tu certificado y avísame cuando estés dentro.")
    else:
        out["aviso"] = "El navegador remoto no tiene vista en directo configurada (ALC_NAVEGADOR_VISTA): la persona no podrá identificarse en él."
    return out


def estado(s: dict, t: Tramite) -> dict:
    with conectar(s) as page:
        return {"sesion": sesion.publica(s), "estado": leer(page, t)}


def _locator(page, ref: str):
    loc = page.locator(f'[data-alc-ref="{ref}"]')
    if loc.count() == 0:
        loc = page.locator(f'[name="{ref}"], [id="{ref}"]')
    return loc


def rellenar(s: dict, t: Tramite, datos: dict) -> dict:
    if not isinstance(datos, dict) or not datos:
        raise UsageError("`--datos` tiene que ser un objeto JSON {\"ref\": \"valor\"} con los campos de `tramitar estado`")
    with conectar(s) as page:
        antes = leer(page, t, con_texto=False)
        if antes["fase"] in ("identificacion", "fuera", "firma"):
            raise UsageError(f"no se rellena nada en la fase «{antes['fase']}»", hint=antes["siguiente"],
                             extra={"fase": antes["fase"]})
        campos = {c["ref"]: c for c in antes["campos"]}
        por_etiqueta = {c["etiqueta"].lower(): c for c in antes["campos"] if c.get("etiqueta")}
        hechos, errores = [], []
        for clave, valor in datos.items():
            c = campos.get(clave) or por_etiqueta.get(str(clave).lower())
            if c is None:
                errores.append({"campo": clave, "error": "no existe en esta página"})
                continue
            if c.get("credencial") or es_credencial(c):
                errores.append({"campo": clave, "error": "campo de credenciales: lo rellena la persona"})
                continue
            loc = _locator(page, c["ref"])
            if c["tipo"] == "file":
                errores.append({"campo": clave, "error": "adjuntar archivos lo hace la persona en la vista en directo"})
                continue
            try:
                if c["tipo"] == "select":
                    try:
                        loc.first.select_option(value=str(valor))
                    except Exception:  # noqa: BLE001
                        loc.first.select_option(label=str(valor))
                elif c["tipo"] == "checkbox":
                    loc.first.set_checked(bool(valor) and str(valor).lower() not in ("no", "false", "0"))
                elif c["tipo"] == "radio":
                    opt = next((o for o in c["opciones"] if str(valor) in (o["valor"], o["texto"])), None)
                    if opt is None:
                        raise ValueError("opción desconocida")
                    page.locator(f'[data-alc-ref="{c["ref"]}"][value="{opt["valor"]}"], '
                                 f'[name="{c["ref"]}"][value="{opt["valor"]}"]').first.check()
                else:
                    loc.first.fill(str(valor))
                hechos.append(c["ref"])
            except Exception as exc:  # noqa: BLE001
                errores.append({"campo": clave, "error": f"no se pudo rellenar ({type(exc).__name__})"})
        despues = leer(page, t, con_texto=False)
    return {"sesion": s["id"], "rellenados": hechos, "errores": errores, "estado": despues,
            "siguiente": "Enséñale a la persona lo que has rellenado (`tramitar captura`) antes de enviar nada."}


def pulsar(s: dict, t: Tramite, texto: str, *, confirmar: bool = False) -> dict:
    if es_firma(texto):
        raise UsageError("el agente no firma: la persona pulsa «Firmar» ella misma en la vista en directo",
                         extra={"boton": texto})
    if es_presentar(texto) and not confirmar:
        raise UsageError(f"«{texto}» presenta o envía el trámite: hace falta --confirmar",
                         hint="enséñale antes a la persona un resumen o la captura y espera su «sí» expreso",
                         extra={"boton": texto, "requiere_confirmacion": True})
    with conectar(s) as page:
        fase = leer(page, t, con_texto=False)["fase"]
        if fase in ("identificacion", "fuera", "firma"):
            raise UsageError(f"no se pulsa nada en la fase «{fase}»", hint=SIGUIENTE[fase], extra={"fase": fase})
        loc = page.get_by_role("button", name=texto)
        if loc.count() == 0:
            loc = page.locator(f'input[type=submit][value="{texto}"], input[type=button][value="{texto}"]')
        if loc.count() == 0:
            loc = page.get_by_role("link", name=texto)
        if loc.count() == 0:
            raise UsageError(f"no encuentro el botón «{texto}»", hint="usa uno de `estado.botones`")
        loc.first.click()
        with contextlib.suppress(Exception):
            page.wait_for_load_state("domcontentloaded", timeout=20000)
        time.sleep(0.5)
        return {"sesion": s["id"], "pulsado": texto, "estado": leer(page, t)}


def captura(s: dict) -> dict:
    ruta = sesion.carpeta() / s["id"] / f"captura-{int(time.time())}.png"
    with conectar(s) as page:
        if es_identificacion(page.url):
            raise UsageError("no se hacen capturas de la página de identificación")
        page.screenshot(path=str(ruta), full_page=True)
    return {"sesion": s["id"], "captura": str(Path(ruta)),
            "nota": "Se borra con `tramitar cerrar`. Envíala solo a la persona que hace el trámite."}
