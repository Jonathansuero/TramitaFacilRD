"""/abogados: el sitio exclusivo para quien busca un abogado. Solo ofrece lo que existe en el catálogo y no promete lo que no somos."""
import json
import os
import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
os.environ["TF_TASAS_EN_VIVO"] = "0"

import calculos  # noqa: E402

CAT = calculos.cargar_catalogo()
HTML = (RAIZ / "abogados.html").read_text(encoding="utf-8")
UI = json.loads((RAIZ / "data" / "i18n.json").read_text(encoding="utf-8"))["ui"]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    import app as app_module
    monkeypatch.setattr(app_module, "DB_PATH", tmp_path / "test.db")
    app_module._hits.clear()
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


def test_la_pagina_responde_con_su_direccion_y_esta_en_el_mapa(client):
    r = client.get("/abogados")
    assert r.status_code == 200
    h = r.get_data(as_text=True)
    assert 'data-page="abogados"' in h and '<link rel="canonical" href="https://tramitafacilrd.com/abogados">' in h
    assert "Abogados para dominicanos en RD y en el exterior" in h
    assert client.get("/abogados.html").status_code == 301
    assert "<loc>https://tramitafacilrd.com/abogados</loc>" in (RAIZ / "sitemap.xml").read_text(encoding="utf-8")


def test_usa_el_encabezado_y_el_pie_del_sitio_principal():
    """Mismo diseño que el sitio principal: el encabezado y el pie los dibuja core.js, igual que en las demás páginas."""
    assert '<div id="tf-header"' in HTML and '<div id="tf-footer"></div>' in HTML
    assert "ab-hdr" not in HTML and "ab-foot" not in HTML and "ab-top" not in HTML      # sin encabezado ni pie propios
    # misma portada que la del sitio: degradado azul con cuadrícula, contenedor max-w-7xl, mismos títulos y etiquetas de sección
    assert "bg-gradient-to-b from-slate-900 via-domBlue to-slate-900" in HTML and 'class="hero-grid absolute inset-0"' in HTML
    assert HTML.count('class="section-title') >= 4 and HTML.count('class="eyebrow ab-eb') >= 3
    assert HTML.count('class="paso"') == 3                                              # las mismas tarjetas de pasos
    assert '<body data-page="abogados"' in HTML and HTML.count("<body") == 1 and 'id="toast"' not in HTML   # el aviso emergente lo trae el pie común
    # el sitio principal lleva a esta página desde el menú, el menú del celular y el pie (ver también test_los_enlaces_del_sitio_principal_siguen_el_interruptor)
    core = (RAIZ / "assets" / "js" / "core.js").read_text(encoding="utf-8")
    assert core.count("ABOGADOS_URL") >= 4 and all(UI["nav.abogados"])


def test_la_paleta_es_la_del_sitio_con_crema_y_amarillo():
    css = (RAIZ / "assets" / "css" / "abogados.css").read_text(encoding="utf-8")
    assert "--crema: #FFF8E6" in css and "--amarillo: #FFC72C" in css
    assert "#002D62" in css and "#CE1126" in css                                        # azul y rojo de la marca
    assert "#0b2545" not in css.lower() and "#c9a24b" not in css.lower()                # ya no la paleta de la primera versión
    assert 'class="ab-crema' in HTML and "ab-fin" in HTML                               # secciones en crema y cierre en amarillo
    # la tarjeta «¿No sabes cuál es tu caso?» va en azul como antes, con texto claro legible sobre el azul;
    # selector reforzado y color de respaldo para que el fondo azul se pinte siempre
    # y nunca quede texto blanco o gris claro sobre la crema de la sección
    assert ".ab .ab-area.ab-area-cta { background-color: #002D62; background-image: linear-gradient(160deg, #0f172a, #002D62)" in css
    assert ".ab-area-cta h3 { color: #fff; }" in css and ".ab-area-cta > p { color: #cbd5e1; }" in css
    assert ".ab-area-cta .ab-lista a { color: var(--amarillo2); }" in css
    assert "linear-gradient(160deg, #FFF3CB, #FFE9A6)" not in css


def test_cada_area_lista_solo_tramites_que_existen_en_el_catalogo(client):
    h = client.get("/abogados").get_data(as_text=True)
    listas = re.findall(r'data-servs="([^"]*)"', HTML)
    assert len(listas) == 8   # 7 áreas + la tarjeta «¿No sabes cuál es tu caso?», que lleva a la consulta legal
    vistos = []
    for lista in listas:
        for sid in lista.split(","):
            s = CAT["servicios"].get(sid)
            assert s and not s.get("oculto"), f"{sid}: no está en el catálogo o está oculto"
            assert f'<a data-serv="{sid}" href="/servicios/{s["slug"]}">{s["title"]}</a>'.replace("&", "&amp;") in h, sid
            vistos.append(sid)
    assert len(vistos) == len(set(vistos)), "un trámite no debe repetirse en dos áreas"
    # todos los trámites «Legal con abogado» tienen su lugar en la página
    faltan = [sid for sid, s in CAT["servicios"].items() if s.get("category") == "legal_abogado" and sid not in vistos]
    assert not faltan, f"trámites con abogado que no salen en /abogados: {faltan}"


def test_los_textos_estan_en_los_tres_idiomas():
    usadas = set(re.findall(r'data-i18n(?:-aria|-html)?="([^"]+)"', HTML))
    ab = {k for k in usadas if k.startswith("ab.")}
    assert len(ab) > 60
    for k in usadas:
        assert k in UI, k
        assert all(t.strip() for t in UI[k]), k
    # el texto en español del HTML es el mismo de i18n.json (lo que ve Google y quien no tiene JavaScript)
    for k, es in re.findall(r'data-i18n="(ab\.[\w.]+)"[^>]*>([^<]+)<', HTML):
        assert es.strip() == UI[k][0], k
    assert re.search(r"<title>(.*?)</title>", HTML).group(1) == UI["meta.abogados.title"][0]
    assert re.search(r'<meta name="description" content="([^"]*)"', HTML).group(1) == UI["meta.abogados.desc"][0]
    assert all(len(UI["meta.abogados.desc"][i]) <= 160 for i in range(3))


def test_no_promete_lo_que_no_somos_ni_lo_que_no_hacemos():
    """TramitaFácil es una gestoría: no hay abogados propios, ni reservas o pagos en línea, ni resultados garantizados."""
    textos = " ".join(t for k, v in UI.items() if k.startswith("ab.") for t in v).lower()
    prohibido = ["somos abogados", "somos un bufete", "nuestros abogados", "profesionales verificados", "verified", "vérifiés",
                 "reservar", "pagar en línea", "pay online", "book online", "garantizamos", "we guarantee", "nous garantissons",
                 "100 %", "100%", "tu caso está ganado"]
    assert not [p for p in prohibido if p in textos]
    # y deja claro lo que somos
    assert "no un despacho de abogados" in UI["ab.como.nota"][0] and "no un despacho de abogados" in UI["ab.aviso"][0]
    assert "no prometemos resultados ni plazos" in UI["ab.aviso"][0].lower()


def test_los_botones_de_whatsapp_llevan_su_mensaje_segun_donde_vive_la_persona():
    claves = set(re.findall(r'data-wa="([^"]+)"', HTML))
    assert claves == {"ab.wa.general", "ab.wa.consulta"}
    for k in claves:
        assert all("{lugar}" in t for t in UI[k])                                  # desde el exterior, con el país que sabemos
        for variante in ("rd", "fuera"):                                           # y sin país: vive en RD / vive fuera, no sabemos dónde
            assert all(t.strip() and "{lugar}" not in t for t in UI[f"{k}.{variante}"])
        assert all("República Dominicana" in t or "Dominican Republic" in t or "République dominicaine" in t for t in UI[f"{k}.rd"])


def test_mismo_nombre_que_el_sitio_principal():
    """Cambia el contenido, no la marca: «TramitaFácil RD · Gestoría digital dominicana» sale del encabezado y pie comunes."""
    core = (RAIZ / "assets" / "js" / "core.js").read_text(encoding="utf-8")
    assert UI["brand.sub"][0] == "Gestoría digital dominicana" and 'data-i18n="brand.sub"' in core
    assert 'TramitaFácil<span class="text-domRed">RD</span>' in core and ">TF</div>" in core
    assert "ab.brand.sub" not in UI and "brand.sub" not in HTML                        # esta página no repite la marca por su cuenta


def test_sirve_a_quien_vive_en_rd_y_a_quien_vive_lejos():
    # el selector «¿Dónde vives?» con sus dos opciones
    assert 'data-donde="rd"' in HTML and 'data-donde="fuera"' in HTML and 'data-i18n="ab.donde.label"' in HTML
    # lo que cambia según dónde vive: en el HTML va la versión «fuera» (lo que lee Google) y existen las dos en los tres idiomas
    bases = re.findall(r'data-ab="([^"]+)"[^>]*>([^<]+)<', HTML)
    assert {b for b, _ in bases} == {"ab.hero.p", "ab.ben.1.t", "ab.ben.1.d", "ab.q2", "ab.r2"}
    for base, es in bases:
        assert es.strip() == UI[f"{base}.fuera"][0], base
        for variante in ("rd", "fuera"):
            assert all(t.strip() for t in UI[f"{base}.{variante}"]), f"{base}.{variante}"
        assert UI[f"{base}.rd"] != UI[f"{base}.fuera"]
    # el título habla de las dos audiencias
    assert "en RD y en el exterior" in UI["meta.abogados.title"][0] and "en RD y en el exterior" in UI["ab.hero.eyebrow"][0]
    # y el texto no promete cosas distintas a unos y a otros
    textos = " ".join(t for k, v in UI.items() if k.startswith("ab.") and (k.endswith(".rd") or k.endswith(".fuera")) for t in v).lower()
    assert "garantiz" not in textos and "gratis" not in textos


def test_core_no_se_rompe_en_una_pagina_con_encabezado_propio():
    """core.js ya no exige el menú de países ni el menú móvil del encabezado común (esta página no los trae)."""
    core = (RAIZ / "assets" / "js" / "core.js").read_text(encoding="utf-8")
    assert "if (btn && menu) {" in core and "if (m && mb) {" in core and "if (bar && top) {" in core


# ---------------------------------------------------------------- el site aparte: abogados.tramitafacilrd.com
SUB = "abogados.tramitafacilrd.com"
PRINCIPAL = "https://tramitafacilrd.com"


def _en_sub(client, ruta, **kw):
    return client.get(ruta, base_url=f"https://{SUB}", **kw)


def _activar_site_aparte(monkeypatch):
    """El mecanismo del subdominio está dormido (abogados_activo=false); sus tests lo encienden a propósito."""
    import app as app_module
    monkeypatch.setitem(app_module.catalogo()["config"], "abogados_activo", True)


def test_el_site_aparte_muestra_solo_la_pagina_de_abogados(client, monkeypatch):
    _activar_site_aparte(monkeypatch)
    assert CAT["config"]["abogados_host"] == SUB and isinstance(CAT["config"]["abogados_activo"], bool)
    r = _en_sub(client, "/")
    assert r.status_code == 200
    h = r.get_data(as_text=True)
    assert 'data-page="abogados"' in h
    # su propia dirección: canonical, vista previa al compartir y datos para Google
    assert f'<link rel="canonical" href="https://{SUB}/">' in h
    assert f'<meta property="og:image" content="https://{SUB}/assets/img/og-abogados.png">' in h
    assert f'"@id": "https://{SUB}/#sitio"' in h and "BreadcrumbList" not in h
    assert (RAIZ / "assets" / "img" / "og-abogados.png").is_file()
    # los trámites y el resto del sitio viven en el dominio principal: enlaces completos
    assert f'<a data-serv="divorcio_incompatibilidad" href="{PRINCIPAL}/servicios/divorcio-por-incompatibilidad-de-caracteres">' in h
    assert "data-main" not in h and "ab-logo" not in h      # el encabezado y el pie comunes corrigen sus propios enlaces (ver test_core_corrige_los_enlaces_en_el_site_aparte)
    # no es la app instalable
    assert "site.webmanifest" not in h and "data-sin-app" in h


def test_en_el_site_aparte_lo_demas_se_va_al_sitio_principal(client, monkeypatch):
    _activar_site_aparte(monkeypatch)
    for ruta in ("/servicios", "/nosotros", "/preguntas", "/servicios/divorcio-por-incompatibilidad-de-caracteres", "/admin"):
        r = _en_sub(client, ruta)
        assert r.status_code == 301 and r.headers["Location"] == PRINCIPAL + ruta, ruta
    assert _en_sub(client, "/servicios?cat=legal_abogado").headers["Location"] == PRINCIPAL + "/servicios?cat=legal_abogado"
    r = _en_sub(client, "/abogados")
    assert r.status_code == 301 and r.headers["Location"] == "/"
    # lo que la página necesita para funcionar sí se sirve aquí
    assert _en_sub(client, "/assets/css/abogados.css").status_code == 200
    assert _en_sub(client, "/assets/js/abogados.js").status_code == 200
    assert _en_sub(client, "/api/salud").status_code == 200


def test_el_site_aparte_tiene_su_propio_robots_y_mapa(client, monkeypatch):
    _activar_site_aparte(monkeypatch)
    robots = _en_sub(client, "/robots.txt").get_data(as_text=True)
    assert f"Sitemap: https://{SUB}/sitemap.xml" in robots and "tramitafacilrd.com/sitemap.xml" not in robots.replace(SUB, "")
    assert "Disallow: /api/" in robots
    mapa = _en_sub(client, "/sitemap.xml").get_data(as_text=True)
    assert mapa.count("<loc>") == 1 and f"<loc>https://{SUB}/</loc>" in mapa
    # el dominio principal sigue con su robots y su mapa de siempre
    assert "<loc>https://tramitafacilrd.com/servicios</loc>" in client.get("/sitemap.xml").get_data(as_text=True)


def test_el_dominio_principal_no_cambia_y_abogados_se_va_al_site_aparte_solo_cuando_esta_activo(client, monkeypatch):
    import app as app_module
    cfg = app_module.catalogo()["config"]
    monkeypatch.setitem(cfg, "abogados_activo", False)
    assert client.get("/abogados").status_code == 200            # mientras el site aparte no funcione, la página sigue aquí
    assert client.get("/servicios").status_code == 200 and client.get("/").status_code == 200
    h = client.get("/abogados").get_data(as_text=True)
    assert f'<link rel="canonical" href="{PRINCIPAL}/abogados">' in h
    monkeypatch.setitem(cfg, "abogados_activo", True)
    r = client.get("/abogados")
    assert r.status_code == 301 and r.headers["Location"] == f"https://{SUB}/"
    assert client.get("/servicios").status_code == 200           # lo demás no se toca


def test_los_enlaces_del_sitio_principal_siguen_el_interruptor():
    core = (RAIZ / "assets" / "js" / "core.js").read_text(encoding="utf-8")
    assert "C.abogados_activo && C.abogados_host ? `https://${C.abogados_host}/` : '/abogados'" in core
    assert "{ href: ABOGADOS_URL, key: 'nav.abogados'" in core and "mobileLink(ABOGADOS_URL," in core
    assert '<li><a href="${ABOGADOS_URL}" data-i18n="nav.abogados"></a></li>' in core
    assert "SIN_APP" in core and "data-sin-app" in HTML


def test_el_script_del_servidor_es_valido_y_hace_lo_que_dice():
    import subprocess
    script = RAIZ / "tools" / "activar_abogados.sh"
    assert subprocess.run(["bash", "-n", str(script)], capture_output=True).returncode == 0
    t = script.read_text(encoding="utf-8")
    assert 'SUB="abogados.$DOMINIO"' in t and "certbot --nginx" in t and "tramitafacil-abogados" in t
    assert "server_name $SUB;" in t and "proxy_pass http://127.0.0.1:8000;" in t
    assert 'tramitafacil <<' not in t                              # no toca la configuración del dominio principal


def test_en_el_subdominio_pasan_la_clave_de_indexnow_y_la_verificacion_de_bing(client, monkeypatch):
    _activar_site_aparte(monkeypatch)
    # Cada «host» necesita su propia clave en la raíz: si se redirigiera al principal, Bing no podría verificar el aviso
    import app as app_module
    clave = app_module.INDEXNOW_KEY
    r = client.get(f"/{clave}.txt", base_url=f"https://{SUB}")
    assert r.status_code == 200 and r.get_data(as_text=True).strip() == clave
    assert client.get("/BingSiteAuth.xml", base_url=f"https://{SUB}").status_code == 200
    assert client.get("/otra-cosa.txt", base_url=f"https://{SUB}").status_code == 301


def test_el_instalador_docker_sirve_el_subdominio_solo_si_existe_en_el_dns():
    import re, subprocess
    t = (RAIZ / "tools" / "instalar_docker.sh").read_text(encoding="utf-8")
    assert subprocess.run(["bash", "-n", str(RAIZ / "tools" / "instalar_docker.sh")], capture_output=True).returncode == 0
    # los dos nombres que usa nginx-proxy (dominio y certificado) salen de la misma lista
    assert 'VIRTUAL_HOST="$N"' in t and 'LETSENCRYPT_HOST="$N"' in t
    assert '[ -n "$(getent ahostsv4 "abogados.$DOMINIO" 2>/dev/null)" ] && n="$n,abogados.$DOMINIO"' in t
    # el comando «tramita» que se genera es un script válido
    tramita = re.search(r"cat > /usr/local/bin/tramita <<'EOF'\n(.*?)\nEOF\n", t, re.S).group(1)
    assert subprocess.run(["bash", "-n"], input=tramita.encode(), capture_output=True).returncode == 0
    # el aviso a Bing (IndexNow) también cubre el site de abogados, con su propia dirección de clave
    assert 'keyLocation\\":\\"https://$sub/33200d87b13a122cdb2087cad4e581ff.txt' in t
    # …pero solo con el site encendido: apagado responde 404 hasta en la clave de IndexNow, y el aviso daría error (403/422)
    assert t.index('"abogados_activo": *true') < t.index('keyLocation\\":\\"https://$sub/')
    assert 'grep -Eq \'"abogados_activo": *true\' "$APP/data/catalogo.json"' in t


def test_el_script_nginx_avisa_si_el_servidor_usa_docker():
    t = (RAIZ / "tools" / "activar_abogados.sh").read_text(encoding="utf-8")
    assert "/etc/tramitafacil-docker.conf" in t and "tramita actualizar" in t
    assert t.index("/etc/tramitafacil-docker.conf") < t.index(". /etc/tramitafacil.conf")


def test_core_corrige_los_enlaces_en_el_site_aparte():
    core = (RAIZ / "assets" / "js" / "core.js").read_text(encoding="utf-8")
    assert "EN_SITIO_ABOGADOS = !!C.abogados_host && location.hostname === C.abogados_host" in core
    assert "const ABOGADOS_URL = EN_SITIO_ABOGADOS ? '/' :" in core                    # «Abogados» vuelve a la portada de este site
    assert "function enlacesAlPrincipal()" in core and "a.dataset.i18n === 'nav.abogados'" in core
    assert "new MutationObserver(enlacesAlPrincipal)" in core                          # también los enlaces que se dibujan después (país, idioma)


# ---------------------------------------------------------------- mejoras SEO/GEO (sin activar el subdominio)
def test_las_preguntas_van_tambien_para_google_y_la_pagina_en_llms(client):
    h = client.get("/abogados").get_data(as_text=True)
    assert '"@type": "FAQPage"' in h
    # las 10 preguntas visibles (clase serv-faq) son las que salen en los datos estructurados
    assert HTML.count('<details class="serv-faq">') == 10
    for pregunta in ("¿TramitaFácil RD es un despacho de abogados?",
                     "¿Puedo divorciarme en RD si vivo en Estados Unidos o España?",
                     "¿Cómo sé que el abogado está colegiado?"):
        assert pregunta in h
    llms = client.get("/llms.txt").get_data(as_text=True)
    assert "[Abogado en República Dominicana desde el exterior](https://tramitafacilrd.com/abogados)" in llms
    assert "no un despacho" in llms.split("/abogados)")[1].split("\n")[0]


def test_whatsapp_funciona_sin_javascript():
    assert "https://wa.me/" not in HTML   # sin JavaScript el botón ya lleva al número oficial con su mensaje
    assert HTML.count("https://api.whatsapp.com/send?phone=18492431206&text=") >= 3


def test_enlaces_internos_estaticos_hacia_abogados():
    for archivo in ("guia-poder-notarial-desde-el-exterior.html", "guia-error-en-acta-de-nacimiento.html",
                    "guia-ipi-propiedad-desde-el-exterior.html", "poder-notarial-dominicano-desde-el-exterior.html"):
        assert '<a href="/abogados">' in (RAIZ / archivo).read_text(encoding="utf-8"), archivo
    # la sección «Antes de empezar» (que enlazaba a la guía del poder) se quitó
    # por decisión de Jonathan (2026-12-22): no debe volver
    assert 'id="antes"' not in HTML and "ab.antes" not in HTML
    assert not [k for k in UI if k.startswith("ab.antes")]


def test_un_solo_sitio_de_abogados_en_el_dominio_principal(client, monkeypatch):
    """Decisión de Jonathan (2026-12-22): solo tramitafacilrd.com/abogados; el subdominio no sirve nada."""
    import app as app_module
    cfg = app_module.catalogo()["config"]
    assert cfg["abogados_activo"] is False
    monkeypatch.setitem(cfg, "abogados_activo", False)
    for ruta in ("/", "/abogados", "/robots.txt", "/sitemap.xml"):
        assert _en_sub(client, ruta).status_code == 404, ruta
    r = client.get("/abogados")
    assert r.status_code == 200
    h = r.get_data(as_text=True)
    assert f'<link rel="canonical" href="{PRINCIPAL}/abogados">' in h
    assert f"https://{SUB}" not in h
    assert f"({PRINCIPAL}/abogados)" in client.get("/llms.txt").get_data(as_text=True)


def test_el_bundle_servido_trae_todas_las_claves_de_la_pagina():
    """data.js es lo que lee el navegador: si no se regenera tras tocar i18n.json,
    la página muestra las claves crudas (ab.q7…). Pasó en producción
    el 2026-12-22 porque el despliegue no corre `manage.py build`."""
    bundle = (RAIZ / "assets" / "js" / "data.js").read_text(encoding="utf-8")
    datos = json.loads(bundle.split("window.TF_DATA = ", 1)[1].rstrip().rstrip(";"))
    ui = datos["i18n"]["ui"]
    usadas = set(re.findall(r'data-i18n(?:-aria|-html)?="(ab\.[\w.]+)"', HTML))
    assert usadas, "la página debería usar claves ab.*"
    assert not (usadas - set(ui)), f"claves sin regenerar en data.js: {sorted(usadas - set(ui))}"
    # y el bundle va al día con i18n.json en las claves de abogados
    for k in usadas:
        assert ui[k] == UI[k], k


def test_huellas_de_abogados_css_y_core_js_al_dia():
    """Los CSS/JS con ?v= se cachean un año: si la huella no cambia con el archivo,
    el navegador sigue sirviendo la versión vieja (la tarjeta crema tras el PR #64)."""
    import hashlib
    for ruta in ("assets/css/abogados.css", "assets/js/core.js"):
        huella = hashlib.sha256((RAIZ / ruta).read_bytes()).hexdigest()[:8]
        assert f"/{ruta}?v={huella}" in HTML, f"{ruta}: huella {huella} no está en abogados.html"


def test_faq_movil_el_boton_no_tapa_la_pregunta():
    """styles.css pone el «+» de .serv-faq en absoluto; en /abogados debe ir
    en el flujo flex, o en móvil tapa el final de la pregunta."""
    css = (RAIZ / "assets" / "css" / "abogados.css").read_text(encoding="utf-8")
    assert ".ab-faq summary::after { content: '+'; position: static; flex: 0 0 auto;" in css


def test_sin_clave_en_el_bundle_se_deja_el_espanol_del_html():
    core = (RAIZ / "assets" / "js" / "core.js").read_text(encoding="utf-8")
    assert "I18N.ui[key] ? t(key) : actual" in core
