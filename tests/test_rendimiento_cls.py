"""Rendimiento/CLS (2026-12-28): nada se achica ni aparece con delay.

El visitante veía cosas que se achican y luego se muestran: el reveal
ocultaba cada sección (opacity 0 + translateY) hasta que el JS la marcaba,
los iconos Font Awesome cargan async sin ancho reservado, los contenedores
que llena el JS nacían vacíos y el service worker esperaba a la red hasta
3 s por cada CSS/JS aunque tuviera copia guardada.
"""
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
CSS = (RAIZ / "assets" / "css" / "styles.css").read_text(encoding="utf-8")
SW = (RAIZ / "sw.js").read_text(encoding="utf-8")


def test_reveal_no_oculta_ni_desplaza():
    assert ".reveal { opacity: 1; transform: none; }" in CSS
    assert "translateY(28px)" not in CSS


def test_iconos_reservan_ancho():
    # con :where() la regla no pesa: un icono que trae su propio tamaño (.paso-i, w-10…) conserva el suyo
    assert ":where(.fa-solid, .fa-regular, .fa-brands) { display: inline-block; width: 1.25em;" in CSS
    assert ".fa-solid, .fa-regular, .fa-brands { display" not in CSS


def test_contenedores_js_reservan_espacio():
    for sel in ("#heroPitch", "#heroPaises", "#heroQuick", "#catViewport",
                "#casosCarrusel", "#cotizadorApp", "#tf-footer:empty"):
        assert f"{sel} {{" in CSS and "min-height" in CSS.split(sel, 1)[1][:80]


def test_service_worker_no_espera_la_red_por_assets():
    assert "3000" not in SW
    assert "ignoreSearch: nombre === CACHE" not in SW


def test_precache_solo_lo_esencial():
    precache = SW.split("const PRECACHE = [", 1)[1].split("];", 1)[0]
    assert "mapa-data.js" not in precache and "admin" not in precache
    assert precache.count("'./") <= 14
