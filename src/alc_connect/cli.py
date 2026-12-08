"""`alc`: el router de ALC Connect.

    alc municipios                 lista de municipios, su estado y si están instalados
    alc instalar NOVELDA           instala solo el CLI de ese municipio (uv tool, o pipx)
    alc instalar ALICANTE --navegador   con el modo «tramitar» en navegador (Playwright)
    alc desinstalar NOVELDA
    alc doctor                     comprueba el entorno (uv/pipx, PATH, municipios instalados)
    alc NOVELDA ...                ejecuta `alc-novelda ...` (el CLI del municipio) con los mismos argumentos
    alc base ...                   trámites generales del Estado (DNI, pasaporte, Catastro...): `alc instalar base`

El router solo usa la librería estándar y no importa ningún CLI municipal: delega en el ejecutable del municipio
(como hace git con sus subcomandos), así cada municipio se instala, actualiza y versiona por separado.
Salida JSON en stdout, errores como {"error": {...}} en stderr. Códigos: 0 ok, 2 uso, 3 autenticación requerida,
4 municipio no instalado, 5 bloqueado o servicio caído, 7 la web cambió.
"""

import os
import shutil
import subprocess
import sys

from . import banner, package_version, registry
from .core.errors import AlcError, NotInstalled, UsageError
from .core.output import emit, fail

USAGE = __doc__.split("\n\n")[1]
COMMANDS = ("municipios", "instalar", "desinstalar", "doctor", "version", "--version", "-V", "help", "--help", "-h")


def _installer() -> list[str] | None:
    if shutil.which("uv"):
        return ["uv", "tool"]
    if shutil.which("pipx"):
        return ["pipx"]
    return None


def cmd_municipios(_: list[str]) -> dict:
    items = [registry.public_view(m) for m in registry.municipios()]
    return {"count": len(items), "municipios": items}


def _install_command(m: dict, upgrade: bool = False, navegador: bool = False) -> list[str]:
    tool = _installer()
    spec = registry.install_spec(m, ("navegador",) if navegador else ())
    if tool is None:
        raise UsageError("no encuentro uv ni pipx para instalar el municipio",
                         hint="instala uv (https://docs.astral.sh/uv/) y repite", extra={"comando_manual": f"uv tool install '{spec}'"})
    if tool[0] == "uv":
        return ["uv", "tool", "install", *(["--force"] if upgrade else []), spec]
    return ["pipx", "install", *(["--force"] if upgrade else []), spec]


def cmd_instalar(args: list[str]) -> dict:
    flags = {a for a in args if a.startswith("-")}
    names = [a for a in args if not a.startswith("-")]
    if not names:
        raise UsageError("indica el municipio", hint="p. ej. `alc instalar novelda`")
    results = []
    for name in names:
        m = registry.find(name)
        if m["estado"] != "disponible":
            raise UsageError(f"{m['nombre']} todavía no tiene CLI (estado: {m['estado']})")
        if "--navegador" in flags and "tramitar" not in m.get("capacidades", []):
            raise UsageError(f"{m['nombre']} todavía no tiene modo «tramitar» con navegador",
                             hint="instálalo sin --navegador; `alc municipios` dice cuáles lo tienen")
        cmd = _install_command(m, upgrade="--actualizar" in flags or "--force" in flags,
                               navegador="--navegador" in flags)
        if "--imprimir" in flags or "--dry-run" in flags:
            results.append({"municipio": m["id"], "comando": cmd, "ejecutado": False})
            continue
        proc = subprocess.run(cmd, stdout=sys.stderr, stderr=sys.stderr)  # el progreso no ensucia el JSON de stdout
        if proc.returncode != 0:
            raise AlcError(f"la instalación de {m['id']} falló (código {proc.returncode})", extra={"comando": cmd})
        results.append({"municipio": m["id"], "comando": cmd, "ejecutado": True,
                        "instalado": registry.executable(m) is not None})
    return {"instalados": results}


def cmd_desinstalar(args: list[str]) -> dict:
    if not args:
        raise UsageError("indica el municipio", hint="p. ej. `alc desinstalar novelda`")
    m = registry.find(args[0])
    tool = _installer()
    if tool is None:
        raise UsageError("no encuentro uv ni pipx")
    cmd = ["uv", "tool", "uninstall", m["paquete"]] if tool[0] == "uv" else ["pipx", "uninstall", m["paquete"]]
    proc = subprocess.run(cmd, stdout=sys.stderr, stderr=sys.stderr)
    return {"municipio": m["id"], "comando": cmd, "ok": proc.returncode == 0}


def cmd_doctor(_: list[str]) -> dict:
    return {
        "version": package_version,
        "python": sys.version.split()[0],
        "uv": shutil.which("uv"),
        "pipx": shutil.which("pipx"),
        "municipios_instalados": [m["id"] for m in registry.municipios() if registry.executable(m)],
        "repositorio": registry.load()["repositorio"],
    }


def dispatch(name: str, rest: list[str]) -> int:
    m = registry.find(name)
    path = registry.executable(m)
    if path is None:
        if m["estado"] != "disponible":
            fail(UsageError(f"{m['nombre']} todavía no tiene CLI (estado: {m['estado']})"))
        fail(NotInstalled(f"el CLI de {m['nombre']} no está instalado",
                          hint=f"ejecuta `alc instalar {m['id']}`",
                          extra={"municipio": m["id"], "instalar": ["alc", "instalar", m["id"]]}))
    sys.stdout.flush()
    if os.name == "nt":  # pragma: no cover - Windows no tiene exec real
        return subprocess.call([path, *rest])
    os.execv(path, [path, *rest])
    return 0  # pragma: no cover


def pretty_help() -> str:
    """La ayuda para personas en una terminal: banner, comandos y municipios. Los agentes no la ven nunca."""
    a, d = banner.accent, banner.dim
    cmds = [("alc municipios", "municipios disponibles y si los tienes instalados"),
            ("alc instalar <municipio>", "instala solo el CLI de ese ayuntamiento"),
            ("alc <municipio> --help", "qué puedes hacer en ese ayuntamiento"),
            ("alc doctor", "comprueba tu instalación")]
    lines = [banner.render(), f"  {d('versión')} {package_version}", ""]
    lines += [f"  {a(c.ljust(26))} {t}" for c, t in cmds]
    lines += ["", "  " + d("Municipios")]
    for m in registry.municipios():
        state = "instalado" if registry.executable(m) else m["estado"]
        mark = "●" if registry.executable(m) else ("○" if m["estado"] == "disponible" else "·")
        lines.append(f"  {a(mark)} {m['nombre'].ljust(22)} {d(state)}")
    lines += ["", "  " + d("Ejemplo:") + " alc novelda citas proxima registro",
              "  " + d("Salida JSON para agentes; códigos: 0 ok, 2 uso, 3 identificación, 4 no instalado, 5 bloqueado."),
              "  " + d("https://github.com/adriaansaeez/alc-connect"), ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("help", "--help", "-h"):
        print(pretty_help() if banner.wants_banner() else
              f"alc {package_version}: ALC Connect, trámites de ayuntamientos de Alicante desde la terminal.\n\n"
              f"{USAGE}\n\nMás: https://github.com/adriaansaeez/alc-connect")
        return 0
    head, rest = argv[0], argv[1:]
    if head in ("version", "--version", "-V"):
        return emit(lambda: {"alc_connect": package_version})
    handlers = {"municipios": cmd_municipios, "instalar": cmd_instalar, "desinstalar": cmd_desinstalar, "doctor": cmd_doctor}
    if head in handlers:
        return emit(lambda: handlers[head](rest))
    try:
        return dispatch(head, rest)
    except AlcError as err:
        fail(err)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
