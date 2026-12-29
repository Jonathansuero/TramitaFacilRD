"""El catálogo /guias tiene la misma estructura que el de servicios: búsqueda, temas, vistas, páginas y precio del trámite."""
import json

import pytest
from bs4 import BeautifulSoup

import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "DB_PATH", tmp_path / "test.db")
    app._hits.clear()
    app.app.config["TESTING"] = True
    return app.app.test_client()


def test_cada_guia_tiene_su_tarjeta_y_ninguna_sobra():
    datos = json.loads(app.GUIAS_TARJETAS_PATH.read_text(encoding="utf-8"))
    assert set(datos) == set(app.GUIAS)
    for slug, d in datos.items():
        assert d["tema"] in app._TEMAS_GUIA, slug
        assert d["titulo"].strip() and d["resumen"].strip() and int(d["minutos"]) >= 1, slug


def test_el_catalogo_trae_todas_las_guias_dentro_de_su_lista(client):
    """Antes una etiqueta mal cerrada dejaba 26 guías fuera de la lista: el buscador y los temas solo funcionaban con 9."""
    sopa = BeautifulSoup(client.get("/guias").get_data(as_text=True), "html.parser")
    tarjetas = sopa.select("#catGrid .gd-item")
    assert len(tarjetas) == len(app.GUIAS)
    assert len(sopa.select(".gd-item")) == len(app.GUIAS)
    enlaces = {a["href"] for t in tarjetas for a in t.select("h3 a")}
    assert enlaces == {f"/guias/{g}" for g in app.GUIAS}


def test_el_catalogo_tiene_buscador_temas_vistas_y_paginas(client):
    h = client.get("/guias").get_data(as_text=True)
    sopa = BeautifulSoup(h, "html.parser")
    for ident in ("catSearch", "catChips", "catCount", "catVistas", "catViewport", "catGrid", "catPager", "catMonedaLabel"):
        assert sopa.find(id=ident), ident
    temas = {b["data-cat"] for b in sopa.select("#catChips [data-cat]")}
    assert "todos" in temas
    assert {t["data-tema"] for t in sopa.select(".gd-item")} == temas - {"todos"}
    assert "/assets/js/guias.js?v=" in h


def test_cada_tarjeta_lleva_el_precio_del_tramite_que_ofrece_la_guia(client):
    cat = app.catalogo()
    sopa = BeautifulSoup(client.get("/guias").get_data(as_text=True), "html.parser")
    for t in sopa.select(".gd-item"):
        slug = t.select_one("h3 a")["href"].split("/")[-1]
        sid = app.OFERTAS_GUIA[slug][0]
        if cat["servicios"][sid].get("por_whatsapp"):
            assert "A determinar por WhatsApp" in t.get_text(), slug
            assert not t.select("[data-dop]"), slug
        else:
            precio = t.select_one("[data-dop][data-sel]")
            assert precio and precio.get_text().startswith("RD$"), slug   # en pesos; el navegador lo pasa a la moneda del cliente
        assert t.select_one(f'a[href="{app.ruta_servicio(sid, cat["servicios"][sid])}"]'), slug
        assert "min de lectura" in t.get_text() and "Revisada" in t.get_text(), slug
