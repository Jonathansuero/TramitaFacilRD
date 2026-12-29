"""Cada guía cierra con una oferta: el servicio más básico para empezar y el 10 % por pagar el total el mismo día (detalles por WhatsApp)."""
import re

import pytest

import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "DB_PATH", tmp_path / "test.db")
    app._hits.clear()
    app.app.config["TESTING"] = True
    return app.app.test_client()


def test_toda_guia_tiene_su_oferta_y_su_servicio_existe(client):
    cat = app.catalogo()
    assert set(app.OFERTAS_GUIA) == set(app.GUIAS), "cada guía necesita su oferta (y ninguna oferta sin guía)"
    for slug, (sid, titulo, gancho) in app.OFERTAS_GUIA.items():
        assert sid in cat["servicios"], f"{slug}: el trámite {sid} no existe"
        assert titulo.strip() and gancho.strip()


def test_la_oferta_sale_en_cada_guia_con_el_diez_por_ciento_y_whatsapp(client):
    for slug in app.GUIAS:
        h = client.get(f"/guias/{slug}").get_data(as_text=True)
        assert 'class="oferta-guia"' in h, slug
        assert "10% de descuento" in h and "el mismo día en que lo pides" in h, slug
        m = re.search(r'<a class="og-btn" id="guiaOfertaWa" href="([^"]+)"', h)
        assert m and "api.whatsapp.com/send?phone=" in m.group(1), slug
        assert "10%25" in m.group(1) or "10%" in m.group(1), slug      # el mensaje ya pide el descuento
        assert f'data-oferta-guia="{slug}"' in h, slug
        assert "@@" not in h


def test_la_oferta_no_inventa_urgencia_ni_garantiza_resultados(client):
    prohibidas = ["solo por hoy", "últimas horas", "quedan", "cupos", "expira", "garantizamos", "100% seguro"]
    for slug in app.GUIAS:
        h = client.get(f"/guias/{slug}").get_data(as_text=True)
        i = h.find('<aside class="oferta-guia"')
        bloque = re.sub(r"<style>.*?</style>", "", h[i:h.find("</aside>", i)], flags=re.S).lower()
        for p in prohibidas:
            assert p not in bloque, f"{slug}: «{p}»"


def test_los_tramites_por_whatsapp_no_publican_precio_en_la_oferta(client):
    cat = app.catalogo()
    for slug, (sid, _t, _g) in app.OFERTAS_GUIA.items():
        h = client.get(f"/guias/{slug}").get_data(as_text=True)
        i = h.find('<aside class="oferta-guia"')
        bloque = h[i:h.find("</aside>", i)]
        if cat["servicios"][sid].get("por_whatsapp"):
            assert "RD$" not in re.sub(r"<style>.*?</style>", "", bloque, flags=re.S), slug
        else:
            assert re.search(r'Desde <strong data-dop="[\d.]+" data-sel="1">RD\$', bloque), slug


def test_cada_oferta_vende_la_solucion_con_su_propio_texto(client):
    """El texto de cada guía es distinto y dice qué hacemos nosotros por el cliente (no es un recordatorio genérico)."""
    titulos = [t for _s, t, _g in app.OFERTAS_GUIA.values()]
    ganchos = [g for _s, _t, g in app.OFERTAS_GUIA.values()]
    assert len(set(titulos)) == len(titulos) and len(set(ganchos)) == len(ganchos)
    verbos = ("pedimos", "pagamos", "revisamos", "te ayudamos", "armamos", "redactamos", "conseguimos", "solicitamos",
              "verificamos", "preparamos", "lo gestionamos", "dejamos", "depositamos", "hacemos", "te enviamos",
              "damos seguimiento", "te orientamos", "te acompañamos", "coordinamos", "somos una gestoría", "resolvemos",
              "hacemos la verificación", "lo pedimos", "la pedimos", "la solicitamos", "la retiramos", "te explicamos")
    for slug, (_sid, _t, g) in app.OFERTAS_GUIA.items():
        assert any(v in g.lower() for v in verbos), f"{slug}: el texto no dice qué hacemos por el cliente"


def test_el_precio_de_la_oferta_se_puede_ver_en_otra_moneda(client):
    """Como la ficha del trámite: precio en pesos escrito en el HTML, botones de moneda y las otras divisas al lado."""
    cat = app.catalogo()
    for slug, (sid, _t, _g) in app.OFERTAS_GUIA.items():
        h = client.get(f"/guias/{slug}").get_data(as_text=True)
        if cat["servicios"][sid].get("por_whatsapp"):
            assert 'class="serv-mon"' not in h, slug
            continue
        for d in ("DOP", "USD", "EUR"):
            assert f'data-cur="{d}"' in h, (slug, d)
        assert "data-dop-otras=" in h, slug
