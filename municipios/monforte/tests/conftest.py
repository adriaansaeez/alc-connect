"""Servidor falso de la sede Gestiona de Monforte. Las páginas reproducen el HTML real capturado el 8 dic 2026
(recortado): catálogo, fichas, tablón, identificación y los 4 pasos del asistente de cita previa (Wicket), con
sus ids `radioNN` cambiando en cada página como en la web real."""

import itertools
import json
from pathlib import Path
from urllib.parse import parse_qs

import pytest

from alc_connect.core import http
from alc_connect.core.http import HttpClient, Response
from alc_monforte import cli

FIX = Path(__file__).parent / "fixtures"
SEDE = "https://monfortedelcid.sedelectronica.es"
HEAD = (FIX / "board.html").read_text().split('<div class="content_int clearfix">')[0] + '<div class="content_int clearfix">'
FOOT = '</div></div></div><footer class="c-footer"><a href="/ownership">Titularidad</a></footer></body></html>'

SERVICIOS = [
    ("7e6e7802-174e-410b-9c6d-47b3238439a5", "Servicio de certificados digitales"),
    ("3fcf3847-b76d-4ded-a9b8-6d6efd843f5d", "Padrón Municipal de Habitantes"),
    ("23c7ac6b-694c-4fe4-a0ed-b32ac31db825", "Territorio y Servicios"),
]
AGENDAS = {
    "3fcf3847-b76d-4ded-a9b8-6d6efd843f5d": [
        ("70ce148e-c296-4d2d-9f41-1716329b402a", "CERTIFICADO EMPADRONAMIENTO/RENOVACION/MODIFICACION DE DATOS",
         "Horario: L-V de 9:00 a 14:00 | Primer día disponible: 09/12/2026 | Presencial",
         "ESTO ES UNA CITA DE: CERTIFICADO EMPADRONAMIENTO\\nRECUERDE APORTAR LA DOCUMENTACIÓN NECESARIA"),
        ("24b5f587-5e0b-4830-b693-30f769598f2a", "ALTAS Y CAMBIOS DE DOMICILIO (cita individual)",
         "Horario: M-V de 9:00 a 14:00 | Primer día disponible: 09/12/2026 | Presencial",
         "ESTO ES UNA CITA DE ALTAS Y CAMBIOS DE DOMICILIO DE PADRÓN."),
    ],
    "7e6e7802-174e-410b-9c6d-47b3238439a5": [
        ("aaaaaaaa-0000-4000-8000-000000000001", "CERTIFICADO DIGITAL FNMT",
         "Horario: L-V de 8:00 a 14:00 | Primer día disponible: 14/12/2026 | Presencial", "CERTIFICADO DIGITAL"),
    ],
    "23c7ac6b-694c-4fe4-a0ed-b32ac31db825": [
        ("bbbbbbbb-0000-4000-8000-000000000002", "URBANISMO",
         "Horario: L-V de 9:00 a 13:00 | Primer día disponible: 15/12/2026 | Presencial", "URBANISMO"),
    ],
}
# Días con hueco por agenda y horas de cada día (la agenda de altas no tiene ninguno, como en la web real).
DIAS = {"70ce148e-c296-4d2d-9f41-1716329b402a": {"10/12/2026 - JUEVES": ["09:00", "09:30", "10:30"],
                                                "11/12/2026 - VIERNES": ["12:00"]},
        "24b5f587-5e0b-4830-b693-30f769598f2a": {},
        "aaaaaaaa-0000-4000-8000-000000000001": {"14/12/2026 - LUNES": ["08:00", "08:10"]},
        "bbbbbbbb-0000-4000-8000-000000000002": {"15/12/2026 - MARTES": []}}


def _html(body, status=200, url="", headers=None):
    return Response(status, {"Content-Type": "text/html; charset=UTF-8", **(headers or {})}, body.encode(), url)


def _json(obj):
    return Response(200, {"Content-Type": "application/json"}, json.dumps(obj).encode(), "")


def _attr(kind, uid, name, obs=None):
    o = f"i18nObservations={{&quot;es_ES&quot;:&quot;{obs}&quot;}};" if obs else ""
    return (f"com.espublico.expedientes.persistence.model.{kind};deleted=false;i18nName={{&quot;es_ES&quot;:&quot;"
            f"{name}&quot;}};{o}id={uid};inactive=false;line=7;version=15;")


class FakeGestiona:
    """Una sesión Wicket mínima: el estado del asistente vive en el servidor y avanza con POST Ajax."""

    def __init__(self):
        self.calls: list[tuple[str, str, dict]] = []
        self.headers: list[dict] = []
        self.counter = itertools.count(20)
        self.state: dict = {}
        self.radios: dict[str, str] = {}
        self.links: dict[str, tuple] = {}
        self.page_no = 40
        self.reservas: list[dict] = []
        self.clave_body = ("<html><head><script>if (x) { div.style.display = 'none'; }</script></head><body>"
                           "<h1>Seleccione el método de identificación</h1></body></html>")

    # --- utilidades de render ---
    def _id(self):
        return f"id{next(self.counter):x}"

    def _link(self, *target):
        key = f"L{next(self.counter)}"
        self.links[key] = target
        return f"?x={key}"

    def _form(self, inner, buttons=("next",)):
        fid = self._id()
        bt = "".join(f'<button onclick="var wcall=wicketSubmitFormById(\'{fid}\', \'{self._link("btn", b)}\', \'{b}\' ,'
                     f'null,null, function() {{return Wicket.$$(this)&amp;&amp;Wicket.$$(\'{fid}\')}}.bind(this));;; '
                     f'return false;" name="{b}" type="submit" class="c-button c-button-b">{b}</button>' for b in buttons)
        return (f'<form action="?x=FORM{fid}" id="{fid}" method="post"><div class="hide"><input type="hidden" '
                f'name="{fid}_hf_0" id="{fid}_hf_0" /></div>{inner}{bt}</form>')

    def _radio(self, name, kind, uid, label, info=None, obs=None):
        value = f"radio{next(self.counter)}"
        self.radios[value] = uid
        span = f' <span class="text-neutral-base">{info}</span>' if info else ""
        return (f'<div class="c-radio__item" style="margin-top: 20px"> <input name="{name}" id="{self._id()}" type="radio" '
                f'class="c-radio__input" value="{value}"> <label for="x" class="c-radio__label class_radio_{name}_class '
                f'{_attr(kind, uid, label, obs)}">{label}</label>{span} </div>')

    def page(self):
        st = self.state.get("step", 1)
        if st == 1:
            inner = "".join(self._radio("appointmentAttention", "AppointmentAttention", u, n) for u, n in SERVICIOS)
            return "<span>Paso 1 de 4</span>" + self._form(inner)
        if st == 2:
            ags = AGENDAS[self.state["servicio"]]
            inner = "".join(self._radio("appointmentDiary", "AppointmentDiary", u, n, info, obs) for u, n, info, obs in ags)
            return "<span>Paso 2 de 4</span>" + self._form(inner, ("next", "previous"))
        if st == 3:
            dias = DIAS[self.state["agenda"]]
            lis = "".join(f'<li><a id="{self._id()}" href="#" class="btn-line expanded available" onclick="var wcall='
                          f'wicketAjaxGet(\'{self._link("dia", d)}\',null,null, function() {{return true;}}.bind(this));'
                          f'return !wcall;">{d}</a></li>' for d in dias)
            return ("<span>Paso 3 de 4</span>" + self._form(f'<ul class="btn-list appointmentDates">{lis}</ul>'
                                                            '<div id="idhoras" style="display:none"></div>', ("next", "previous")))
        if st == 4:
            ag = next(a for a in AGENDAS[self.state["servicio"]] if a[0] == self.state["agenda"])
            dia = self.state["dia"].split(" ")[0]
            inner = (f'<input name="attention" type="text" value="{dict(SERVICIOS)[self.state["servicio"]]}" disabled="disabled"/>'
                     f'<input name="diary" type="text" value="{ag[1]}" disabled="disabled"/>'
                     f'<input name="date" type="text" value="{dia} {self.state["hora"]}" disabled="disabled"/>'
                     '<select name="media"><option selected="selected" value="FACE_TO_FACE">Presencial</option></select>'
                     f'<input name="observations" type="text" value="{ag[3][:20]}"/>'
                     '<select name="solicitorData.personType"><option selected="selected" value="0">Física</option><option value="1">Jurídica</option></select>'
                     '<select name="nifType:nifCountry"><option value="ESP" selected="selected">ES - España</option><option value="AFG">AF</option></select>'
                     '<select name="nifType:nifType"><option selected="selected" value="0">NIF</option><option value="1">Otro</option></select>'
                     '<input name="solicitorData.nif" type="text" value=""/>'
                     '<input name="physicalContainer:solicitorData.name" type="text" value=""/>'
                     '<input name="physicalContainer:solicitorData.firstSurname" type="text" value=""/>'
                     '<input name="physicalContainer:solicitorData.secondSurname" type="text" value=""/>'
                     '<input name="solicitorData.email" type="text" value=""/>'
                     '<input name="solicitorData.mobile" type="text" value=""/>'
                     '<textarea name="subject" class="c-field__input"></textarea>')
            return "<span>Paso 4 de 4</span>" + self._form(inner, ("buttonContainer:send", "buttonContainer:previous"))
        if st == 5:
            return "<h1 class=\"c-h1\">Cita reservada</h1><p>Su cita ha sido registrada. Número de cita: 2026-000123</p>"
        raise AssertionError(st)

    def render(self, url):
        self.page_no += 1
        return _html(HEAD + self.page() + FOOT, url=url)

    # --- transporte ---
    def __call__(self, req, timeout):
        url = req.full_url
        body = {k: v[0] for k, v in parse_qs((req.data or b"").decode(), keep_blank_values=True).items()}
        self.calls.append((req.get_method(), url, body))
        self.headers.append(dict(req.header_items()))
        path = url[len(SEDE):] if url.startswith(SEDE) else url
        if path == "/dossier":
            return _html((FIX / "dossier.html").read_text(), url=SEDE + "/dossier.4")
        if path.startswith("/catalog/t/5161fa8d"):
            return _html((FIX / "tramite_instancia.html").read_text(), url=url)
        if path.startswith("/catalog/t/204ec12b"):
            return _html((FIX / "tramite_eventuales.html").read_text(), url=url)
        if path == "/board":
            return _html((FIX / "board.html").read_text(), url=url)
        if path in ("/census", "/expedientes"):
            return _html((FIX / "login.html").read_text(), url=SEDE + "/?x=LOGIN")
        if "pasarela.clave.gob.es" in url:
            return _html(self.clave_body, status=500 if "error" in self.clave_body.lower() else 200, url=url)
        if path == "/citaprevia":
            self.state = {"step": 1}
            return self.render(SEDE + "/citaprevia.42")
        if path.startswith("/citaprevia.42?x=") or path.startswith("/citaprevia.42"):
            key = path.split("?x=")[-1].split("&")[0] if "?x=" in path else None
            if key is None:
                return self.render(url)
            target = self.links.get(key)
            assert target is not None, f"enlace Wicket desconocido o caducado: {key}"
            assert req.headers.get("Wicket-ajax") == "true", "las acciones del asistente van por Ajax"
            if target[0] == "btn":
                return self._button(target[1], body)
            if target[0] == "dia":
                self.state["dia"] = target[1]
                horas = DIAS[self.state["agenda"]][target[1]]
                lis = "".join(f'<li><a id="{self._id()}" href="#" class="btn-line available" onclick="var wcall='
                              f'wicketAjaxGet(\'{self._link("hora", h)}\',null,null, function() {{return true;}}.bind(this));'
                              f'return !wcall;">{h}</a></li>' for h in horas)
                xml = ('<?xml version="1.0" encoding="UTF-8"?><ajax-response><component id="idhoras" ><![CDATA['
                       f'<div class="col col2" id="idhoras"><ul class="btn-list-inline appointments">{lis}</ul></div>'
                       ']]></component></ajax-response>')
                return Response(200, {"Content-Type": "text/xml;charset=utf-8"}, xml.encode(), url)
            if target[0] == "hora":
                self.state["hora"] = target[1]
                return Response(200, {"Content-Type": "text/xml;charset=utf-8"},
                                b'<?xml version="1.0" encoding="UTF-8"?><ajax-response></ajax-response>', url)
        if path.startswith("/micitaprevia"):
            if "?x=" not in path:
                return _html(HEAD + '<h1 class="c-h1">Acceso a mi cita previa</h1>' + self._form(
                    '<input name="nif" type="text" value=""/><input name="number" type="text" value=""/>', ("access",)) + FOOT,
                    url=SEDE + "/micitaprevia.49")
            if body.get("access"):
                self.state = {"step": 5}
                return Response(200, {"Ajax-Location": "citaprevia.42"}, b" ", url)
        if "wp-json/wp/v2/posts" in url:
            return _json([{"id": 43844, "date": "2026-12-03T11:58:01", "link": "https://www.monfortedelcid.es/x/",
                           "title": {"rendered": "Monforte del Cid presenta el programa de Moros y Cristianos"},
                           "excerpt": {"rendered": "<p>Programa</p>"}}])
        if "tribe/events/v1/events" in url:
            return _json({"events": [], "total": 0, "total_pages": 0})
        return Response(404, {}, b"", url)

    def _button(self, name, body):
        st = self.state["step"]
        if name == "next" and st == 1:
            uid = self.radios.get(body.get("appointmentAttention", ""))
            if not uid:
                return Response(200, {"Content-Type": "text/xml"}, b'<ajax-response><component id="f"><![CDATA[<ul>'
                                b'<li class="feedbackPanelERROR"><span>Debe seleccionar un servicio</span></li></ul>]]>'
                                b'</component></ajax-response>', "")
            self.state.update(step=2, servicio=uid)
        elif name == "next" and st == 2:
            self.state.update(step=3, agenda=self.radios[body["appointmentDiary"]])
        elif name == "next" and st == 3:
            assert self.state.get("hora"), "hay que elegir hora antes de continuar"
            self.state["step"] = 4
        elif name == "buttonContainer:send" and st == 4:
            self.reservas.append(dict(body))
            self.state["step"] = 5
        else:
            raise AssertionError((name, st))
        return Response(200, {"Ajax-Location": "citaprevia.42", "Content-Length": "1"}, b" ", "")


@pytest.fixture
def server(monkeypatch, tmp_path):
    fake = FakeGestiona()
    monkeypatch.setenv("ALC_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(http, "_sleep", lambda s: None)
    monkeypatch.setattr(cli, "make_client", lambda: HttpClient(transport=fake))
    return fake


@pytest.fixture
def run_cli(server, capsys):
    def _run(*argv):
        try:
            code = cli.main(list(argv))
        except SystemExit as e:
            code = e.code
        out, err = capsys.readouterr()
        return code, (json.loads(out) if out.strip() else None), (json.loads(err) if err.strip().startswith("{") else err)
    return _run
