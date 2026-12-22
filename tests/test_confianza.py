"""Sección de confianza de la portada: acordeón limpio (Concepto C).

Fija que las 4 filas sean botones accesibles cerrados por defecto, que todas
las garantías sigan dentro del acordeón y que las claves i18n de la sección
existan en data/i18n.json Y en el bundle servido assets/js/data.js (para que
no se repita el error de mostrar claves crudas por no regenerar el bundle).
"""
import hashlib
import json
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
INDEX = (RAIZ / "index.html").read_text(encoding="utf-8")
SECCION = INDEX[INDEX.index('id="por-que-confiar"'):INDEX.index('id="servicios"')]


def test_acordeon_botones_accesibles_cerrados():
    botones = re.findall(r'<button type="button" class="cnf-ac-btn" id="(cnf-btn-\w+)" '
                         r'aria-expanded="false" aria-controls="(cnf-panel-\w+)">', SECCION)
    assert [b[0] for b in botones] == ["cnf-btn-docs", "cnf-btn-paso", "cnf-btn-si", "cnf-btn-pago"]
    for btn, panel in botones:
        assert f'id="{panel}" role="region" aria-labelledby="{btn}" hidden' in SECCION
    # sin JS el contenido se ve igual (noscript) y quedan los enlaces legales
    assert "<noscript>" in SECCION and ".cnf-ac-panel[hidden]{display:block}" in SECCION
    assert 'href="/privacidad"' in SECCION and 'href="/terminos"' in SECCION
    assert "+1 (849) 243-1206" in SECCION


def test_garantias_completas_dentro_del_acordeon():
    for texto in ["Marca registrada en ONAPI", "Código de seguimiento",
                  "repetimos sin cobrar honorarios", "se eliminan a los 7 días",
                  "No guardamos números de tarjeta", "Conexión cifrada (HTTPS)",
                  "No garantizamos aprobaciones", "vías irregulares",
                  "Pagas en dos partes", "te devolvemos lo pagado",
                  "Te avisamos por WhatsApp en cada paso"]:
        assert texto in SECCION, texto


def test_claves_i18n_en_fuente_y_en_bundle():
    ui = json.loads((RAIZ / "data/i18n.json").read_text(encoding="utf-8"))["ui"]
    datos = (RAIZ / "assets/js/data.js").read_text(encoding="utf-8")
    bundle = json.loads(datos.split("window.TF_DATA = ", 1)[1].rstrip().rstrip(";"))["i18n"]["ui"]
    claves = set(re.findall(r'data-i18n="(cnf\.[\w.]+)"', SECCION))
    assert claves, "la sección debe usar claves cnf.*"
    for clave in claves:
        assert clave in ui and len(ui[clave]) == 3 and all(ui[clave]), clave
        assert bundle.get(clave) == ui[clave], f"{clave} falta o difiere en data.js: corre python manage.py build"


def test_huellas_data_y_core_al_dia_en_la_portada():
    # Una ?v= vieja deja al navegador con data.js/core.js cacheados (immutable):
    # sin las claves cnf.* nuevas y sin la defensa de core.js se ven claves crudas.
    for asset in ("assets/js/data.js", "assets/js/core.js"):
        huella = hashlib.sha256((RAIZ / asset).read_bytes()).hexdigest()[:8]
        assert f"/{asset}?v={huella}" in INDEX, f"huella vieja de {asset}: corre python manage.py build"
    # y en ninguna página raíz puede quedar la huella histórica de data.js
    for pagina in RAIZ.glob("*.html"):
        assert "data.js?v=20261220a" not in pagina.read_text(encoding="utf-8"), pagina.name
