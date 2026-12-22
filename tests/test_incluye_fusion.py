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
    assert f["todos"] == ["Un asesor dedicado a tu caso, de principio a fin",
                          "Asesoría para tus futuros trámites, como cliente de la casa",
                          "Te avisamos por WhatsApp en cada paso, sin que tengas que estar preguntando"]
    assert [g["ids"] for g in f["grupos"]] == [["acta_nacimiento"], ["apostilla_documentos"]]
    todas = [x for g in f["grupos"] for x in g["lineas"]] + f["todos"]
    assert len(todas) == len(set(todas)) and not any(x.startswith("Pago de") for x in todas)
    assert "Acta escaneada en PDF" in f["grupos"][0]["lineas"] and "Original por courier a donde estés" in f["grupos"][1]["lineas"]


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
