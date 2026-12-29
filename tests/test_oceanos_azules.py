"""Paquetes océano azul: precios en propuesta a confirmar por WhatsApp, sin precio firme ni promesas."""
import re

import pytest

import app

PAQUETES = {
    "auditoria_inmobiliaria_antes_de_enviar_dinero": "auditoria-inmobiliaria-antes-de-enviar-dinero",
    "vehiculo_seguro_rd": "vehiculo-seguro-rd",
    "sucesiones_transfronterizas_diagnostico": "sucesiones-transfronterizas-diagnostico",
    "empresa_diaspora_cumplimiento_mensual": "empresa-diaspora-cumplimiento-mensual",
}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "DB_PATH", tmp_path / "test.db")
    app._hits.clear()
    app.app.config["TESTING"] = True
    return app.app.test_client()


def test_paquetes_por_whatsapp_sin_precio_firme():
    cat = app.catalogo()
    for sid, slug in PAQUETES.items():
        s = cat["servicios"][sid]
        assert s["slug"] == slug and s["por_whatsapp"] is True
        assert s["tax"] == 0 and s["fee"] == 0
        texto = " ".join([s["desc"], s["intro"]] + [f["a"] for f in s["faq"]]).lower()
        assert "propuesta" in texto and "a confirmar por whatsapp" in texto, sid
        assert not re.search(r"(?<!no )garantizamos", texto), sid


def test_carfax_publicado_es_2100():
    cat = app.catalogo()
    assert "RD$2,100" in cat["servicios"]["vehiculo_seguro_rd"]["intro"]


def test_servicio_y_guia_con_og_propia_y_foto(client):
    for slug in PAQUETES.values():
        h = client.get(f"/servicios/{slug}").get_data(as_text=True)
        assert f'og:image" content="https://tramitafacilrd.com/og/servicio-{slug}.jpg"' in h, slug
        g = client.get(f"/guias/{slug}").get_data(as_text=True)
        assert f'og:image" content="https://tramitafacilrd.com/og/guia-{slug}.jpg"' in g, slug
        assert 0 < g.find("/assets/img/guias/foto-") < g.find("En resumen"), slug
        assert 'class="oferta-guia"' in g, slug
        for ruta in (f"/og/servicio-{slug}.jpg", f"/og/guia-{slug}.jpg"):
            r = client.get(ruta)
            assert r.status_code == 200 and r.get_data()[:2] == b"\xff\xd8", ruta


def test_llms_y_sitemap_incluyen_los_paquetes(client):
    llms = client.get("/llms.txt").get_data(as_text=True)
    mapa = client.get("/sitemap.xml").get_data(as_text=True)
    for slug in PAQUETES.values():
        assert f"/servicios/{slug}" in llms and f"/guias/{slug}" in llms, slug
        assert f"https://tramitafacilrd.com/servicios/{slug}</loc>" in mapa, slug
        assert f"https://tramitafacilrd.com/guias/{slug}</loc>" in mapa, slug
    assert not re.search(r"RD\$\s?\d", llms)
