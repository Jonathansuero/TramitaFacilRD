"""Direcciones viejas que daban 404 (Search Console, 2026-12-27): 301 a la página actual equivalente.

Sin crear páginas nuevas, sin tapar rutas vivas y sin resucitar el subdominio de abogados,
que debe seguir respondiendo 404 en todo mientras abogados_activo sea false.
"""
import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
os.environ["TF_TASAS_EN_VIVO"] = "0"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    import app as app_module
    monkeypatch.setattr(app_module, "DB_PATH", tmp_path / "test.db")
    app_module._hits.clear()
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


REDIRECCIONES = {
    # confirmadas 404 en Search Console
    "/directorio/abogados": "/abogados",
    "/abogados/santo-domingo/abogado-inmobiliario-santo-domingo": "/abogados",
    "/apostillar-documentos-dominicanos-desde-usa": "/apostilla-documentos-dominicanos-desde-estados-unidos",
    "/acta-nacimiento-dominicana-desde-usa": "/acta-de-nacimiento-dominicana-desde-estados-unidos",
    # similares legacy de directorio y abogados por ciudad
    "/directorio/notarios": "/poder-notarial-dominicano-desde-el-exterior",
    "/directorio/firmas": "/abogados",
    "/directorio/abogados/santo-domingo": "/abogados",
    "/abogados/la-romana/abogado-inmobiliario-la-romana": "/abogados",
    "/abogados/azua/abogado-inmobiliario-azua": "/abogados",
    # variantes de las landings por país, con y sin .html
    "/apostilla-documentos-dominicanos-desde-eeuu": "/apostilla-documentos-dominicanos-desde-estados-unidos",
    "/acta-de-nacimiento-dominicana-desde-usa.html": "/acta-de-nacimiento-dominicana-desde-estados-unidos",
}


def test_las_direcciones_viejas_redirigen_301_a_la_pagina_actual(client):
    for vieja, nueva in REDIRECCIONES.items():
        r = client.get(vieja)
        assert r.status_code == 301 and r.headers["Location"] == nueva, vieja


def test_los_destinos_existen_y_no_crean_bucle(client):
    for nueva in set(REDIRECCIONES.values()):
        r = client.get(nueva)
        assert r.status_code == 200, nueva
        assert nueva not in REDIRECCIONES


def test_las_rutas_vivas_no_quedan_tapadas(client):
    assert client.get("/abogados").status_code == 200
    assert client.get("/directorio").status_code == 200
    # una ficha real del directorio sigue respondiendo ella misma, sin redirección
    r = client.get("/directorio/solicitud-de-contrato-de-agua-potable-y-alcantarillado")
    assert r.status_code == 200
    # lo que de verdad no existe sigue siendo 404, no un desvío a cualquier parte
    assert client.get("/directorio/no-existe-esto").status_code == 404
    assert client.get("/nada.html").status_code == 404


def test_privacidad_y_terminos_siguen_noindex(client):
    for ruta in ("/privacidad", "/terminos"):
        r = client.get(ruta)
        assert r.status_code == 200
        assert 'content="noindex, follow"' in r.get_data(as_text=True), ruta
    sitemap = (RAIZ / "sitemap.xml").read_text(encoding="utf-8")
    assert "/privacidad</loc>" not in sitemap and "/terminos</loc>" not in sitemap


def test_el_subdominio_de_abogados_sigue_en_404(client):
    # ni siquiera las direcciones viejas redirigen desde el subdominio apagado
    for ruta in ("/", "/abogados", "/directorio/abogados",
                 "/abogados/santo-domingo/abogado-inmobiliario-santo-domingo",
                 "/apostillar-documentos-dominicanos-desde-usa"):
        r = client.get(ruta, headers={"Host": "abogados.tramitafacilrd.com"})
        assert r.status_code == 404, ruta
