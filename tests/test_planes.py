"""Planes por situación (/planes), «para tu familia» (/para-tu-familia) y aliados (/aliados)."""
import json
import re

import pytest
from bs4 import BeautifulSoup

import app
import calculos

PAGINAS = ("planes", "para-tu-familia", "aliados")


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "DB_PATH", tmp_path / "test.db")
    app._hits.clear()
    app.app.config["TESTING"] = True
    return app.app.test_client()


def _sopa(client, ruta):
    r = client.get(ruta)
    assert r.status_code == 200, ruta
    return BeautifulSoup(r.get_data(as_text=True), "html.parser"), r.get_data(as_text=True)


@pytest.mark.parametrize("pagina", PAGINAS)
def test_las_tres_paginas_salen_completas_y_sin_marcadores_sueltos(client, pagina):
    sopa, html = _sopa(client, f"/{pagina}")
    assert "%%" not in html, "quedó un marcador sin reemplazar"
    assert sopa.find("link", rel="canonical")["href"].endswith(f"/{pagina}")
    titulo = sopa.title.get_text().strip()
    assert 20 <= len(titulo) <= 62, titulo
    assert 120 <= len(sopa.find("meta", attrs={"name": "description"})["content"]) <= 165
    assert sopa.find("h1")


def test_estan_en_el_mapa_del_sitio_y_en_el_pie():
    mapa = (app.BASE_DIR / "sitemap.xml").read_text(encoding="utf-8")
    for p in PAGINAS:
        assert f"/{p}</loc>" in mapa
    enlaces = [u for u, _t in app._PIE_ES]
    assert all(f"/{p}" in enlaces for p in PAGINAS)
    assert len(app._PIE_ES) == len(app._PIE_EN)


def test_cada_plan_usa_trámites_que_existen_y_el_total_cuadra(client):
    cat = app.catalogo_publico()
    sv, cfg = cat["servicios"], cat["config"]
    sopa, _ = _sopa(client, "/planes")
    tarjetas = {t["id"]: t for t in sopa.select("article.pl-card")}
    assert len(tarjetas) == len(app.PLANES)
    for plan in app.PLANES:
        assert plan["titulo"].strip() and plan["gancho"].strip() and plan["nota"].strip()
        ids = [k for k in plan["items"] if k in sv]
        assert ids == plan["items"], f"{plan['id']}: trámite que no existe en el catálogo"
        cesta = [k for k in ids if not sv[k].get("por_whatsapp")]
        t = tarjetas[f"plan-{plan['id']}"]
        if cesta:
            esperado = sum(calculos.precio(sv[k], cfg)["final"] for k in cesta)
            assert float(t.select_one(".pl-total strong")["data-dop"]) == pytest.approx(esperado)
            enlace = t.select_one("a.pl-btn")["href"]
            assert enlace.startswith("/cotizar/")
            if len(cesta) > 1:
                assert re.search(r"cesta=" + ",".join(cesta) + r"$", enlace)
        else:
            assert t.select_one("a.pl-btn") is None   # sin trámites de precio cerrado, solo WhatsApp
            assert "Sin compromiso" in t.get_text()


def test_los_trámites_por_whatsapp_nunca_llevan_precio(client):
    cat = app.catalogo_publico()
    sopa, _ = _sopa(client, "/planes")
    for plan in app.PLANES:
        for k in plan["items"]:
            if cat["servicios"][k].get("por_whatsapp"):
                fila = next(li for li in sopa.select(f"#plan-{plan['id']} .pl-lista li") if cat["servicios"][k]["title"].split(" (")[0] in li.get_text())
                assert "Por WhatsApp" in fila.get_text() and not fila.select("[data-dop]"), k


def test_el_enlace_de_cada_plan_abre_una_cotizacion_valida(client):
    sopa, _ = _sopa(client, "/planes")
    for a in sopa.select("article.pl-card a.pl-btn"):
        r = client.get(a["href"])
        assert r.status_code == 200, a["href"]


def test_sin_promesas_ni_urgencia_inventada(client):
    for p in PAGINAS:
        texto = _sopa(client, f"/{p}")[0].get_text(" ").lower()
        for prohibido in ("garantizamos", "100% seguro", "solo hoy", "últimas horas", "en 24 horas", "te aseguramos"):
            assert prohibido not in texto, (p, prohibido)


def test_planes_dice_que_es_gestoria_y_no_abogados(client):
    texto = _sopa(client, "/planes")[0].get_text(" ")
    assert "gestoría" in texto and "abogado aliado" in texto


def test_planes_trae_preguntas_para_google(client):
    _, html = _sopa(client, "/planes")
    datos = [json.loads(x) for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]
    tipos = {n["@type"] for d in datos for n in d.get("@graph", [d])}
    assert "FAQPage" in tipos and "BreadcrumbList" in tipos


def test_selector_de_moneda_y_precios_en_pesos_escritos_en_el_html(client):
    for p in ("planes", "para-tu-familia"):
        sopa, _ = _sopa(client, f"/{p}")
        assert len(sopa.select(".serv-mon")) == 3
        assert sopa.select("[data-dop][data-sel]")


def test_para_tu_familia_muestra_los_tramites_con_precio_cerrado(client):
    cat = app.catalogo_publico()
    sopa, _ = _sopa(client, "/para-tu-familia")
    tarjetas = sopa.select("article.pl-card")
    assert len(tarjetas) == len(app.FAMILIA)
    for (k, _i, _s), t in zip(app.FAMILIA, tarjetas):
        assert not cat["servicios"][k].get("por_whatsapp"), f"{k} se cotiza por WhatsApp: no va en esta página con precio"
        esperado = calculos.precio(cat["servicios"][k], cat["config"])["final"]
        assert float(t.select_one(".pl-total strong")["data-dop"]) == pytest.approx(esperado)
    texto = sopa.get_text(" ")
    assert "en persona" in texto   # el pasaporte pide foto y huellas en la oficina


def test_un_tramite_oculto_sale_del_plan_sin_romper_la_pagina(client, monkeypatch):
    original = app.catalogo_publico()
    sin = {**original, "servicios": {k: v for k, v in original["servicios"].items() if k != "carfax_vehicular"}}
    monkeypatch.setattr(app, "catalogo_publico", lambda: sin)
    sopa, _ = _sopa(client, "/planes")
    lista = sopa.select_one("#plan-vehiculo .pl-lista").get_text(" ")   # el texto editorial puede nombrarlo; la lista de trámites no
    assert "Carfax" not in lista and "Traspaso" in lista


def test_aliados_tiene_formulario_que_no_guarda_nada_y_aviso_de_gestoria(client):
    sopa, html = _sopa(client, "/aliados")
    assert sopa.select_one("form#aliForm")
    assert sopa.select_one("form#aliForm").get("action") is None   # nada se envía a nuestro servidor
    assert "No guardamos el formulario" in sopa.get_text(" ")
    assert "no una firma de abogados" in sopa.get_text(" ")
    assert "/assets/js/planes.js" in html


def test_los_enlaces_internos_de_aliados_existen(client):
    sopa, _ = _sopa(client, "/aliados")
    for a in sopa.select(".pl-lista-tr a"):
        assert client.get(a["href"]).status_code == 200, a["href"]


def test_el_boton_de_whatsapp_dice_lo_que_corresponde(client):
    cat = app.catalogo_publico()
    sopa, _ = _sopa(client, "/planes")
    for plan in app.PLANES:
        hay_wa = any(cat["servicios"][k].get("por_whatsapp") for k in plan["items"])
        hay_cesta = any(not cat["servicios"][k].get("por_whatsapp") for k in plan["items"])
        boton = sopa.select_one(f"#plan-{plan['id']} a.pl-btn-wa").get_text(strip=True)
        esperado = ("Consultar lo de WhatsApp" if hay_wa else "Preguntar por WhatsApp") if hay_cesta else "Armar mi plan por WhatsApp"
        assert boton == esperado, plan["id"]
