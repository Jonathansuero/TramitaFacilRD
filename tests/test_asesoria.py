"""Modalidad «solo asesoría»: mismo honorario + ITBIS, sin tasa oficial."""
import io
import json
import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["TF_TASAS_EN_VIVO"] = "0"

import calculos  # noqa: E402

CAT = calculos.cargar_catalogo()
CFG = CAT["config"]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    import app as app_module
    monkeypatch.setattr(app_module, "DB_PATH", tmp_path / "test.db")
    app_module._hits.clear()
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


def test_asesoria_mismo_honorario_mas_itbis_sin_tasa():
    pasaporte = CAT["servicios"]["pasaporte_electronico"]
    onapi = CAT["servicios"]["registro_empresa_onapi"]
    assert calculos.precio(pasaporte, CFG)["final"] == 11328
    assert calculos.precio(pasaporte, CFG, modalidad="asesoria") == {
        "tax": 0, "fee": 2900, "itbis": 522, "final": 3422,
        "express": 0, "envio": 0, "total": 3422, "modalidad": "asesoria"}
    assert calculos.precio(onapi, CFG)["final"] == 8700
    assert calculos.precio(onapi, CFG, True, True, "asesoria")["total"] == 3089
    r = calculos.cotizar(CAT, "pasaporte_electronico", express=True, envio=True, modalidad="asesoria")
    assert r["modalidad"] == "asesoria" and r["tasas_oficiales"] == 0 and r["total"] == 3422 and r["extras"] == 0


def test_composicion_asesoria_no_cuenta_tasa_oficial():
    comp = calculos.composicion(
        [{"servicio_id": "pasaporte_electronico", "titulo": "Pasaporte — Solo asesoría", "precio": 3422}],
        CAT["servicios"], CFG)
    assert comp["tasas"] == 0 and comp["honorarios"] == 2900 and comp["itbis"] == 522


def test_api_cotizar_asesoria(client):
    r = client.post("/api/cotizar", json={"servicio": "registro_empresa_onapi", "modalidad": "asesoria",
                                         "express": True, "envio": True})
    assert r.status_code == 200 and r.json["total"] == 3089 and r.json["modalidad"] == "asesoria"


def test_solicitud_asesoria_guarda_modalidad_y_precio(client):
    r = client.post("/api/solicitud", json={
        "nombre": "Ana Rodríguez", "whatsapp": "+1 809 555 1234", "email": "ana@correo.com",
        "pais": "rd", "servicio": "pasaporte_electronico", "modalidad": "asesoria",
        "express": True, "envio": True, "acepta": True})
    assert r.status_code == 201 and "Solo asesoría" in r.json["servicio"]
    rastreo = client.get(f"/api/rastreo/{r.json['codigo']}").json
    assert "Solo asesoría" in rastreo["service"]


def test_pdf_asesoria(client):
    r = client.get("/cotizacion.pdf?servicios=pasaporte_electronico&modalidades=asesoria&express=1&envio=1")
    assert r.status_code == 200
    PdfReader = pytest.importorskip("pypdf").PdfReader
    texto = re.sub(r"\s+", " ", " ".join(p.extract_text() for p in PdfReader(io.BytesIO(r.data)).pages))
    assert "Solo asesoría" in texto and "RD$ 3,422" in texto
    assert "no incluye tasa oficial, depósito ni seguimiento" in texto
    assert "Servicio Express" not in texto and "RD$ 11,328" not in texto


def test_ficha_muestra_ambas_modalidades_y_schema(client):
    slug = CAT["servicios"]["pasaporte_electronico"]["slug"]
    html = client.get(f"/servicios/{slug}").get_data(as_text=True)
    assert "Trámite completo" in html and "Solo asesoría" in html
    assert "RD$ 11,328" in html and "RD$ 3,422" in html
    bloques = [json.loads(x) for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]
    servicio = next(t for b in bloques for t in b.get("@graph", []) if t["@type"] == "Service")
    assert [o["name"] for o in servicio["offers"]] == ["Trámite completo", "Solo asesoría"]
    assert [o["price"] for o in servicio["offers"]] == ["11328", "3422"]


def test_ficha_por_whatsapp_muestra_modalidades_sin_precio(client):
    slug = CAT["servicios"]["divorcio_incompatibilidad"]["slug"]
    html = client.get(f"/servicios/{slug}").get_data(as_text=True)
    assert "Trámite completo" in html and "Solo asesoría" in html
    assert "abogado aliado" in html and "A determinar por WhatsApp" in html
    bloques = [json.loads(x) for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]
    servicio = next(t for b in bloques for t in b.get("@graph", []) if t["@type"] == "Service")
    assert "offers" not in servicio
