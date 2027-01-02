"""«Qué incluye» de varios trámites en una sola lista: la versión de la página (JavaScript) y la del PDF (Python) deben dar lo mismo."""
import itertools
import json
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
os.environ["TF_TASAS_EN_VIVO"] = "0"

import calculos  # noqa: E402
import cotizacion_pdf  # noqa: E402

CAT = calculos.cargar_catalogo()
NODO = r"""
const fs = require('fs');
const src = fs.readFileSync(process.argv[1], 'utf8');
const m = src.match(/\/\/ <incluye-fusion>([\s\S]*?)\/\/ <\/incluye-fusion>/);
const f = new Function(m[1] + '; return { fusionarIncluye, lineaTasas };')();
const casos = JSON.parse(fs.readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(casos.map(c => { const r = f.fusionarIncluye(c); return { ...r, linea: f.lineaTasas(r.tasas) }; })));
"""


def _con_python(caso):
    r = cotizacion_pdf.fusionar_incluye(caso)
    return {**r, "linea": cotizacion_pdf.linea_tasas(r["tasas"])}


def _casos():
    serv = {k: s.get("incluye", []) for k, s in CAT["servicios"].items()}
    ids = sorted(serv)
    azar = random.Random(7)
    pares = azar.sample(list(itertools.combinations(ids, 2)), 400)
    ternas = azar.sample(list(itertools.combinations(ids, 3)), 120)
    a_mano = [
        [{"id": "a", "lineas": ["Pago de la tasa de la JCE", "Un asesor dedicado a tu caso, de principio a fin"]},
         {"id": "b", "lineas": ["Pago de la tasa del MIREX", "un asesor dedicado a tu caso de principio a fin"]}],
        [{"id": "a", "lineas": ["Un asesor de TramitaFácil RD te acompaña y te avisa por WhatsApp en cada paso"]},
         {"id": "b", "lineas": ["Un asesor dedicado a tu caso, de principio a fin", "Te avisamos por WhatsApp en cada paso, sin que tengas que estar preguntando"]}],
        [{"id": "a", "lineas": ["Pago de la tasa oficial de la JCE", "x"]}, {"id": "b", "lineas": ["Pago de la tasa de la JCE", "x", "y"]}, {"id": "c", "lineas": []}],
        [{"id": "a", "lineas": ["Pago de los gastos notariales", "Solo uno"]}, {"id": "b", "lineas": ["Pago de la tasa de USCIS"]}],
    ]
    return a_mano + [[{"id": k, "lineas": serv[k]} for k in c] for c in pares + ternas]


@pytest.mark.skipif(shutil.which("node") is None, reason="sin Node no se puede comparar con el JavaScript")
def test_la_fusion_de_la_pagina_y_la_del_pdf_dan_lo_mismo():
    casos = _casos()
    r = subprocess.run(["node", "-e", NODO, str(RAIZ / "assets/js/core.js")], input=json.dumps(casos), capture_output=True, text=True, check=True)
    desde_js = json.loads(r.stdout)
    assert len(desde_js) == len(casos)
    for caso, js in zip(casos, desde_js):
        assert js == json.loads(json.dumps(_con_python(caso))), [c["id"] for c in caso]


def test_fusion_de_apostilla_y_acta_no_repite_nada():
    serv = CAT["servicios"]
    f = _con_python([{"id": k, "lineas": serv[k]["incluye"]} for k in ("acta_nacimiento", "apostilla_documentos")])
    assert f["tasas"] == ["de la JCE", "del MIREX"] and f["linea"] == "Pago de las tasas de la JCE y del MIREX"
    # lo que comparten, una sola vez y aparte; lo propio de cada uno, en su grupo
    assert f["todos"] == ["Te enviamos el documento en PDF o escaneado y, si lo pides, lo entregamos a un familiar en RD (incluido en el precio)",
                          "Un asesor de TramitaFácil RD te acompaña y te avisa por WhatsApp en cada paso"]
    assert [g["ids"] for g in f["grupos"]] == [["acta_nacimiento"], ["apostilla_documentos"]]
    todas = [x for g in f["grupos"] for x in g["lineas"]] + f["todos"]
    assert len(todas) == len(set(todas)) and not any(x.startswith("Pago de") for x in todas)
    assert "Solicitud y retiro del acta en la oficialía" in f["grupos"][0]["lineas"] and "Depósito en Cancillería y retiro de la apostilla" in f["grupos"][1]["lineas"]


def test_ningun_tramite_promete_el_courier_dentro_del_precio():
    """El courier es un extra opcional que se suma aparte: ninguna lista «Este precio incluye» lo menciona ni habla de «original» sin decir cómo llega."""
    import re
    for sid, s in CAT["servicios"].items():
        for linea in s.get("incluye", []):
            assert not re.search(r"courier|mensajer|\boriginal\b", linea, re.I), (sid, linea)


def test_cuando_un_texto_habla_de_apostillar_aclara_que_se_cotiza_aparte():
    """La apostilla es un trámite aparte con su propio precio: ningún texto que diga «la apostillamos / apostillada» puede parecer incluido en el precio."""
    import re
    # estos hablan de documentos que el cliente ya trae apostillados, o son el trámite de apostilla en sí
    ajenos = {"apostilla_documentos", "residencia_rentista_pensionado", "residencia_inversionista", "poderes_especiales"}
    for sid, s in CAT["servicios"].items():
        if sid in ajenos:
            continue
        for campo in ("entrega", "como"):
            valor = s.get(campo, [])
            for linea in ([valor] if isinstance(valor, str) else valor):
                if re.search(r"apostillamos|apostillad", linea, re.I):
                    assert "aparte" in linea.lower(), (sid, campo, linea)
        # …pero «Este precio incluye» solo cuenta lo que SÍ va en el precio: la apostilla no se menciona como «aparte» ahí
        for linea in s.get("incluye", []):
            assert not (re.search(r"apostill", linea, re.I) and "aparte" in linea.lower()), (sid, linea)


def test_donde_se_habla_de_como_recibes_el_courier_siempre_dice_que_se_cotiza_aparte():
    """«Cómo lo recibes» y los pasos «cómo lo hacemos» no pueden prometer el original por courier como si fuera parte del precio;
    tampoco hay líneas que prometan que «no te la rechacen» (nadie controla lo que decide el consulado)."""
    for sid, s in CAT["servicios"].items():
        textos = [("entrega", s.get("entrega", ""))] + [("como", x) for x in s.get("como", [])]
        for campo, texto in textos:
            if "courier" in texto.lower():
                assert "aparte" in texto.lower(), (sid, campo, texto)
    for sid in ("visa_europea", "asesoria_visa_europea"):
        assert not any("rechacen" in x for x in CAT["servicios"][sid]["incluye"]), sid


def test_cada_linea_se_atribuye_solo_a_los_tramites_que_la_tienen():
    """Nunca se le promete a un trámite algo que no incluye."""
    serv = CAT["servicios"]
    ids = [k for k, s in serv.items() if s.get("incluye")][:25]
    for a, b in itertools.combinations(ids, 2):
        f = _con_python([{"id": a, "lineas": serv[a]["incluye"]}, {"id": b, "lineas": serv[b]["incluye"]}])
        propias = {a: {cotizacion_pdf._norm(x) for x in serv[a]["incluye"]}, b: {cotizacion_pdf._norm(x) for x in serv[b]["incluye"]}}
        for g in f["grupos"]:
            for linea in g["lineas"]:
                for i in g["ids"]:
                    assert cotizacion_pdf._norm(linea) in propias[i] or linea.startswith(("Te avisamos", "Un asesor dedicado")), (a, b, linea)
        for linea in f["todos"]:
            for i in (a, b):
                assert cotizacion_pdf._norm(linea) in propias[i] or linea.startswith(("Te avisamos", "Un asesor dedicado")), (a, b, linea)


def test_las_promesas_de_acompanamiento_se_dicen_una_sola_vez():
    """El asesor dedicado y los avisos por WhatsApp son una sola línea en cada trámite; si un trámite (o el panel) todavía trae las
    dos sueltas, al juntar varios trámites se muestran como esa misma línea, una vez."""
    junta = "Un asesor de TramitaFácil RD te acompaña y te avisa por WhatsApp en cada paso"
    f = _con_python([{"id": "a", "lineas": [junta]},
                     {"id": "b", "lineas": ["Un asesor dedicado a tu caso, de principio a fin",
                                            "Te avisamos por WhatsApp en cada paso, sin que tengas que estar preguntando"]}])
    assert f["todos"] == [junta] and f["grupos"] == []
    for sid, s in CAT["servicios"].items():
        lineas = s["incluye"]
        assert lineas.count(junta) == 1, sid
        assert not any(x.startswith(("Un asesor dedicado", "Asesoría para tus futuros", "Te avisamos por WhatsApp en cada paso,")) for x in lineas), sid


def test_cada_tramite_tiene_su_extra_gratis_y_no_promete_resultados():
    """Cada trámite lleva un extra gratis (campo `destacado`) que se recibe solo al hacer el trámite con nosotros: corto, sin promesas de
    aprobación y sin prometer plazos ni dinero."""
    import re
    for sid, s in CAT["servicios"].items():
        extra = s.get("destacado", "")
        assert extra.strip(), f"{sid} no tiene extra"
        assert len(extra) <= 120, (sid, len(extra))   # el panel de administración no admite más
        assert not re.search(r"garantiz|aseguramos|aprobaci|aprobad|sin falta|100 ?%|descuento|reembols|devolvemos|te prometemos", extra, re.I), (sid, extra)
        # el extra no puede repetir una línea de «Este precio incluye»
        assert extra not in s["incluye"], sid


def test_los_tres_pasaportes_regalan_la_asesoria_de_visa():
    """Si haces el pasaporte con nosotros, recibes la asesoría gratuita para tu visa de trabajo o de turismo (y ya no hay otra línea que lo repita)."""
    import re
    for sid in ("pasaporte_vip", "pasaporte_normal", "pasaporte_electronico"):
        s = CAT["servicios"][sid]
        assert s["destacado"] == "Asesoría gratuita para tu visa de trabajo o de turismo", sid
        assert not any(re.search(r"\bvisas?\b", x, re.I) for x in s["incluye"]), (sid, s["incluye"])
