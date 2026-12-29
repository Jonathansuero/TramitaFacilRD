"""SEO/GEO de las guías: tarjeta OG propia, enlaces internos, datos estructurados y llms.txt.

Cubre las 14 guías de diciembre de 2026 (10 de trámites + 4 de choques/Carfax) y el
mecanismo general: cada guía enlaza trámites y guías del mismo tema, cada ficha de
trámite enlaza sus guías, y ninguna guía nueva comparte la imagen genérica de marca.
"""
import base64
import json
import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["TF_TASAS_EN_VIVO"] = "0"  # las pruebas no dependen de internet

GUIAS_NUEVAS = [
    "cedula-dominicana-desde-el-exterior", "acta-de-matrimonio-dominicana",
    "divorcio-en-republica-dominicana-desde-el-exterior", "residencia-dominicana-para-extranjeros",
    "visa-americana-b1-b2-desde-republica-dominicana", "legalizacion-de-titulo-universitario-mescyt",
    "traspaso-de-vehiculo-en-republica-dominicana", "constituir-una-empresa-srl-en-republica-dominicana",
    "registrar-nombre-comercial-y-marca-onapi", "certificado-de-no-antecedentes-penales",
    "verificar-choques-antes-de-comprar-vehiculo-importado", "como-leer-reporte-carfax-vehiculo-importado",
    "titulo-salvage-y-rebuilt-que-significa", "verificar-vin-odometro-e-historial-vehiculo-importado",
]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    import app as app_module
    monkeypatch.setattr(app_module, "DB_PATH", tmp_path / "test.db")
    app_module._hits.clear()
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


def _nodos_ld(html):
    nodos = []
    for bloque in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        datos = json.loads(bloque)  # tiene que parsear
        nodos += datos.get("@graph", [datos])
    return nodos


def test_cada_guia_nueva_tiene_su_tarjeta_og_1200x630(client):
    for slug in GUIAS_NUEVAS:
        html = client.get(f"/guias/{slug}").get_data(as_text=True)
        assert f'og:image" content="https://tramitafacilrd.com/og/guia-{slug}.jpg"' in html, slug
        assert 'og:image:type" content="image/jpeg"' in html, slug
        r = client.get(f"/og/guia-{slug}.jpg")
        assert r.status_code == 200 and r.headers["Content-Type"].startswith("image/jpeg"), slug
        assert r.get_data()[:2] == b"\xff\xd8", slug  # JPEG de verdad, no SVG


def test_og_guias_son_jpeg_1200x630_en_el_modulo():
    from og_guias import OG_GUIAS
    assert set(OG_GUIAS) == set(GUIAS_NUEVAS)
    for slug, datos in OG_GUIAS.items():
        crudo = base64.b64decode(datos)
        assert crudo[:2] == b"\xff\xd8", slug
        # dimensiones del SOF0 del JPEG
        i = 2
        while i < len(crudo) - 9:
            assert crudo[i] == 0xFF, slug
            marcador = crudo[i + 1]
            largo = int.from_bytes(crudo[i + 2:i + 4], "big")
            if marcador in (0xC0, 0xC1, 0xC2):
                alto = int.from_bytes(crudo[i + 5:i + 7], "big")
                ancho = int.from_bytes(crudo[i + 7:i + 9], "big")
                assert (ancho, alto) == (1200, 630), slug
                break
            i += 2 + largo
        else:
            raise AssertionError(f"sin SOF: {slug}")


def test_cada_guia_enlaza_tramites_y_guias_relacionadas(client):
    import app as app_module
    for slug in app_module.GUIAS:
        html = client.get(f"/guias/{slug}").get_data(as_text=True)
        assert "Trámites que lo resuelven" in html, slug
        assert "Guías relacionadas" in html, slug
        enlaces = set(re.findall(r'href="(/guias/[^"]+)"', html))
        assert enlaces - {"/guias"}, slug  # al menos una guía hermana, no solo el índice
        assert f"/guias/{slug}" not in enlaces, slug  # sin enlazarse a sí misma
        assert re.search(r'href="/servicios/[^"]+"', html), slug


def test_cada_guia_nueva_recibe_enlaces_de_otras_guias(client):
    import app as app_module
    recibidos = {slug: 0 for slug in GUIAS_NUEVAS}
    for slug in app_module.GUIAS:
        html = client.get(f"/guias/{slug}").get_data(as_text=True)
        for destino in set(re.findall(r'href="/guias/([^"]+)"', html)):
            if destino in recibidos and destino != slug:
                recibidos[destino] += 1
    assert all(n >= 2 for n in recibidos.values()), recibidos


def test_las_fichas_de_tramite_enlazan_sus_guias(client):
    # el servicio Carfax enlaza las guías de choques; el de apostilla, las que la usan
    carfax = client.get("/servicios/reporte-carfax").get_data(as_text=True)
    assert "Guías que lo explican" in carfax
    assert 'href="/guias/verificar-choques-antes-de-comprar-vehiculo-importado"' in carfax
    apostilla = client.get("/servicios/apostilla-de-documentos").get_data(as_text=True)
    assert 'href="/guias/apostilla-de-documentos"' in apostilla


def test_datos_estructurados_de_cada_guia_nueva(client):
    for slug in GUIAS_NUEVAS:
        html = client.get(f"/guias/{slug}").get_data(as_text=True)
        nodos = _nodos_ld(html)
        tipos = [n["@type"] for n in nodos]
        assert tipos.count("Article") == 1 and tipos.count("FAQPage") == 1, slug
        assert tipos.count("BreadcrumbList") == 1, slug
        articulo = next(n for n in nodos if n["@type"] == "Article")
        assert articulo["image"]["url"].endswith(f"/og/guia-{slug}.jpg"), slug
        assert articulo["dateModified"] == "2026-12-29", slug
        faq = next(n for n in nodos if n["@type"] == "FAQPage")
        assert len(faq["mainEntity"]) >= 4, slug
        assert all(q["acceptedAnswer"]["text"] for q in faq["mainEntity"]), slug


def test_sitemap_y_llms_incluyen_las_14_guias_nuevas(client):
    mapa = client.get("/sitemap.xml").get_data(as_text=True)
    llms = client.get("/llms.txt").get_data(as_text=True)
    for slug in GUIAS_NUEVAS:
        assert f"https://tramitafacilrd.com/guias/{slug}</loc>" in mapa, slug
        linea = next(l for l in llms.splitlines() if f"/guias/{slug})" in l)
        # respuesta directa citable después de la fecha, sin precios (cambian)
        assert len(linea.split("actualizada el 2026-12-29. ", 1)[1]) > 60, slug
    assert not re.search(r"RD\$\s?\d", llms)
