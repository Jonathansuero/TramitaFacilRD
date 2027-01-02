"""Pruebas: python -m pytest -q"""
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["TF_TASAS_EN_VIVO"] = "0"  # las pruebas no dependen de internet

import calculos  # noqa: E402

CAT = calculos.cargar_catalogo()


# ------------------------------------------------ cálculos
def test_cotizacion_dop_con_extras():
    r = calculos.cotizar(CAT, "residencia_dominicana", express=True, envio=True)
    cfg = CAT["config"]
    base = 15000 + 22000
    final = base + round(base * cfg["itbis"])                    # ITBIS 18 % sobre tasa + honorarios
    assert r["itbis"] == 6660 and final == 43660
    assert r["total"] == final + cfg["express_fee"] + cfg["delivery_fee"]   # Express y courier: cargos fijos aparte


def test_cotizacion_en_usd_usa_tasa():
    r = calculos.cotizar(CAT, "e_ticket", moneda="USD", tasas={"USD": 0.02})
    assert r["total"] == 12.98  # (550 + 18 % de ITBIS = 649 DOP) * 0.02


def test_cotizacion_servicio_invalido():
    with pytest.raises(ValueError):
        calculos.cotizar(CAT, "no_existe")

def test_tramite_digital_ignora_express_y_envio():
    """Un trámite 100 % digital no cobra Express ni courier, aunque lo pidan."""
    digitales = [k for k, s in CAT["servicios"].items() if s.get("digital")]
    assert {"pagina_web_basico", "pagina_web_premium"} <= set(digitales)
    for k in digitales:
        r = calculos.cotizar(CAT, k, express=True, envio=True)
        assert r["extras"] == 0
        assert r["total"] == calculos.cotizar(CAT, k)["total"]



def test_ipi_exento_y_gravado():
    assert calculos.calcular_ipi(5_000_000, 9_520_861)["exento"]
    r = calculos.calcular_ipi(10_520_861, 9_520_861)
    assert r["ipi_anual"] == 10_000 and r["cuota_semestral"] == 5_000


def test_traspaso():
    assert calculos.calcular_traspaso(850_000)["total"] == 17_300


def test_codigo_y_nombre_publico():
    c = calculos.generar_codigo()
    assert c.startswith("RD-") and len(c) == 9
    assert calculos.nombre_publico("Juan Pérez Gómez") == "Juan P."


def test_catalogo_consistente():
    for k in CAT["checklists"]:
        assert k in CAT["servicios"]
    for p in CAT["paises"].values():
        assert all(k in CAT["servicios"] for k in p["destacados"])
    for s in CAT["servicios"].values():
        assert s["category"] in CAT["categorias"]
        assert set(s["paises"]) <= set(calculos.PAISES_VALIDOS)


# ------------------------------------------------ API
@pytest.fixture()
def client(tmp_path, monkeypatch):
    import app as app_module
    monkeypatch.setattr(app_module, "DB_PATH", tmp_path / "test.db")
    app_module._hits.clear()
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


def test_sitio_y_api_basica(client):
    assert client.get("/").status_code == 200
    assert client.get("/api/salud").json["ok"]
    assert "servicios" in client.get("/api/catalogo").json
    assert client.get("/app.py").status_code == 404  # el código fuente no se expone


def test_solicitud_y_rastreo(client):
    r = client.post("/api/solicitud", json={"nombre": "Ana Rodríguez", "contacto": "+34 600 000 000 · ana@correo.com",
                                            "pais": "es", "servicio": "certificacion_solteria",
                                            "moneda": "EUR", "acepta": True})
    assert r.status_code == 201
    codigo = r.json["codigo"]
    t = client.get(f"/api/rastreo/{codigo}").json
    assert t["step"] == 1 and t["client"] == "Ana R."


def test_solicitud_validaciones(client):
    r = client.post("/api/solicitud", json={"nombre": "A", "contacto": "x"})
    assert r.status_code == 400


def test_rastreo_demo_y_desconocido(client):
    assert client.get("/api/rastreo/rd-8492").json["step"] == 3
    assert client.get("/api/rastreo/RD-ZZZZ").status_code == 404


def test_cotizar_api(client):
    r = client.post("/api/cotizar", json={"servicio": "apostilla_documentos", "moneda": "DOP"}).json
    assert r["total"] == 2900  # 620 tasas + 1838 honorarios + 18 % de ITBIS


# ------------------------------------------------ v3: idiomas, instituciones, diáspora
import traducciones  # noqa: E402


def test_todo_traducido_es_en_fr():
    assert traducciones.verificar(CAT, traducciones.cargar()) == []


def test_servicios_apuntan_a_instituciones_existentes():
    for s in CAT["servicios"].values():
        assert all(i in CAT["instituciones"] for i in s["inst"])


def test_paises_mundo_validos():
    for code, tz, moneda, perfil in CAT["paises_mundo"]:
        assert len(code) == 2 and perfil in CAT["paises"] and moneda in calculos.MONEDAS and "/" in tz


def test_paginas_nuevas(client):
    for page in ("servicios", "casos", "instituciones", "diaspora", "rastreo", "preguntas", "calculadora",
                 "servicios/e-ticket-republica-dominicana"):
        r = client.get("/" + page)
        assert r.status_code == 200 and b'id="tf-header"' in r.data


def test_solicitud_desde_otro_pais_en_frances(client):
    r = client.post("/api/solicitud", json={"nombre": "Luca Pérez", "contacto": "+39 333 000 0000 · luca@correo.com", "pais": "es",
                                            "pais_detalle": "IT", "idioma": "fr", "servicio": "apostilla_documentos",
                                            "acepta": True})
    assert r.status_code == 201


def test_app_instalable(client):
    """La app instalable: service worker, manifiesto con íconos y página sin conexión."""
    sw = client.get("/sw.js")
    assert sw.status_code == 200 and b"const PRECACHE" in sw.data
    assert sw.headers.get("Cache-Control") == "no-cache"
    man = client.get("/site.webmanifest")
    assert man.status_code == 200 and "manifest+json" in man.headers.get("Content-Type", "")
    datos = man.get_json(force=True)
    assert datos["display"] == "standalone" and {"192x192", "512x512"} <= {i["sizes"] for i in datos["icons"]}
    for icono in datos["icons"]:
        assert client.get("/" + icono["src"]).status_code == 200
    assert client.get("/offline").status_code == 200


# ------------------------------------------------ panel de administración
def test_panel_admin(client):
    from werkzeug.security import generate_password_hash
    os.environ["TF_ADMIN_HASH"] = generate_password_hash("clave-de-prueba")
    try:
        assert client.get("/admin").status_code == 200
        assert client.get("/api/admin/expedientes").status_code == 401          # sin sesión, nada
        assert client.get("/api/admin/exportar").status_code == 401
        assert client.post("/api/admin/login", json={"clave": "mala"}).status_code == 401
        assert client.post("/api/admin/login", json={"clave": "clave-de-prueba"}).json["ok"]
        assert client.get("/api/admin/sesion").json["admin"]

        # una solicitud del formulario aparece en el panel con sus datos completos
        r = client.post("/api/solicitud", json={"nombre": "Ana Rodríguez", "contacto": "+1 809 555 0000 · ana@correo.com",
                                                "pais": "rd", "servicio": "apostilla_documentos", "acepta": True})
        codigo = r.json["codigo"]
        lista = client.get("/api/admin/expedientes").json
        assert lista["expedientes"][0]["nombre"] == "Ana Rodríguez" and lista["conteo"]["1"] == 1

        # mover el paso: el cliente lo ve en el rastreo
        r = client.post("/api/admin/estado", json={"codigo": codigo, "paso": 3, "detalle": "Depositado en el MIREX."})
        assert r.json["expediente"]["paso"] == 3
        t = client.get(f"/api/rastreo/{codigo}").json
        assert t["step"] == 3 and t["detail"] == "Depositado en el MIREX." and t["statusText"] == "En la institución"
        assert client.post("/api/admin/estado", json={"codigo": codigo, "paso": 9, "detalle": "x x x"}).status_code == 400
        assert client.post("/api/admin/estado", json={"codigo": "RD-NOEXIST", "paso": 2, "detalle": "Hola"}).status_code == 404

        # expediente creado a mano para un cliente de WhatsApp
        r = client.post("/api/admin/nuevo", json={"nombre": "Pedro Gómez", "contacto": "8095550000",
                                                  "servicio": "creacion_cv", "pais": "us"})
        assert r.status_code == 201
        nuevo = r.json["expediente"]["codigo"]
        assert client.get(f"/api/rastreo/{nuevo}").json["client"] == "Pedro G."

        csv_txt = client.get("/api/admin/exportar").get_data(as_text=True)
        assert "Ana Rodríguez" in csv_txt and "Pedro Gómez" in csv_txt

        client.post("/api/admin/logout")
        assert client.get("/api/admin/expedientes").status_code == 401
    finally:
        os.environ.pop("TF_ADMIN_HASH", None)


def test_panel_admin_sin_activar(client):
    os.environ.pop("TF_ADMIN_HASH", None)
    assert not client.get("/api/admin/sesion").json["configurado"]
    assert client.post("/api/admin/login", json={"clave": "x"}).status_code == 503


def test_varios_tramites_un_codigo(client):
    from werkzeug.security import generate_password_hash
    os.environ["TF_ADMIN_HASH"] = generate_password_hash("x-clave-123")
    try:
        client.post("/api/admin/login", json={"clave": "x-clave-123"})
        r = client.post("/api/admin/nuevo", json={"nombre": "Rosa Almonte", "contacto": "8295550000", "pais": "us",
                                                  "servicios": [{"servicio": "apostilla_documentos"},
                                                                {"servicio": "otro", "titulo": "Certificado de buena conducta", "precio": 2500}]})
        assert r.status_code == 201
        exp = r.json["expediente"]
        codigo, items = exp["codigo"], exp["tramites"]
        assert len(items) == 2 and items[1]["titulo"] == "Certificado de buena conducta"
        assert exp["total_dop"] == 2900 + 2500

        # cada trámite avanza por su cuenta; el resumen va al ritmo del más atrasado
        client.post("/api/admin/estado", json={"codigo": codigo, "tramite": items[0]["id"], "paso": 4, "detalle": "Apostilla lista."})
        t = client.get(f"/api/rastreo/{codigo}").json
        assert t["step"] == 1 and t["statusText"] == "1 de 2 listos" and t["service"] == "2 trámites"
        assert [i["step"] for i in t["items"]] == [4, 1]

        # sin indicar el trámite no se sabe cuál mover
        assert client.post("/api/admin/estado", json={"codigo": codigo, "paso": 2, "detalle": "Hola"}).status_code == 400

        # agregar un tercero al mismo código y luego quitarlo
        r = client.post("/api/admin/agregar", json={"codigo": codigo, "servicio": "creacion_cv"})
        assert len(r.json["expediente"]["tramites"]) == 3
        tercero = r.json["expediente"]["tramites"][2]["id"]
        assert len(client.post("/api/admin/quitar", json={"codigo": codigo, "tramite": tercero}).json["expediente"]["tramites"]) == 2

        client.post("/api/admin/estado", json={"codigo": codigo, "tramite": items[1]["id"], "paso": 4, "detalle": "Listo."})
        t = client.get(f"/api/rastreo/{codigo}").json
        assert t["step"] == 4 and t["statusText"] == "Completado"
        assert "Certificado de buena conducta" in client.get("/api/admin/exportar").get_data(as_text=True)
    finally:
        os.environ.pop("TF_ADMIN_HASH", None)


def test_direcciones_limpias_y_redireccion(client):
    r = client.get("/servicio.html?id=e_ticket")   # enlace viejo con .html → dirección nueva, de una sola vez
    assert r.status_code == 301 and r.headers["Location"] == "/servicios/e-ticket-republica-dominicana"
    assert client.get("/index.html").headers["Location"].endswith("/")
    assert client.get("/servicios/e-ticket-republica-dominicana").status_code == 200
    assert b"GTM-PTD3KJ4Q" in client.get("/servicios").data
    pagina = client.get("/").data
    assert b"'gtm.start'" in pagina and b"ns.html?id=GTM-PTD3KJ4Q" in pagina   # instalación oficial de Tag Manager
    assert b"GTM-PTD3KJ4Q" not in client.get("/admin").data
    assert client.get("/app.py").status_code == 404
    assert client.get("/nada.html").status_code == 404


def test_pausa(client):
    os.environ["TF_PAUSA"] = "1"
    try:
        r = client.get("/servicios")
        assert r.status_code == 503 and "Volvemos pronto".encode() in r.data
        assert client.get("/").status_code == 503
        assert client.get("/admin").status_code == 200
        assert client.get("/assets/css/styles.css").status_code == 200
        assert client.post("/api/solicitud", json={}).status_code == 503
    finally:
        os.environ.pop("TF_PAUSA")
    assert client.get("/servicios").status_code == 200


def test_seo_canonical_y_vista_previa(client):
    r = client.get("/servicios/e-ticket-republica-dominicana").get_data(as_text=True)
    assert '<link rel="canonical" href="https://tramitafacilrd.com/servicios/e-ticket-republica-dominicana">' in r
    # el título que ve Google va sin la marca; al compartir el enlace sí se ve
    assert "<title>Llenar el E-Ticket de entrada a República Dominicana</title>" in r
    assert 'og:title" content="Llenar el E-Ticket de entrada a República Dominicana | TramitaFácil RD"' in r
    # cada trámite comparte su propia imagen; las demás páginas, la general
    # (hoy los trámites con tarjeta propia, como el E-Ticket, comparten /og/servicio-<slug>.jpg; los demás, su foto fija)
    assert 'og:image" content="https://tramitafacilrd.com/og/servicio-e-ticket-republica-dominicana.jpg"' in r
    assert 'og:image" content="https://tramitafacilrd.com/assets/img/og-tramitafacil.png"' in client.get("/").get_data(as_text=True)
    assert r.count('rel="canonical"') == 1 and r.count('property="og:title"') == 1
    inicio = client.get("/").get_data(as_text=True)
    assert 'href="https://tramitafacilrd.com/"' in inicio
    assert "<title>TramitaFácil RD: Trámites en RD desde el Exterior, sin Viajar</title>" in inicio   # la portada conserva la marca
    rastreo = client.get("/rastreo").get_data(as_text=True)
    assert "<title>Rastrear mi trámite con el código de expediente</title>" in rastreo
    assert 'og:title" content="Rastrear mi trámite con el código de expediente | TramitaFácil RD"' in rastreo
    assert client.get("/servicio?id=nada").headers["Location"] == "/servicios"   # id inventado → al catálogo
    assert "canonical" not in client.get("/admin").get_data(as_text=True)
    w = client.get("/servicios?cat=viajes", headers={"Host": "www.tramitafacilrd.com"})
    assert w.status_code == 301 and w.headers["Location"] == "https://tramitafacilrd.com/servicios?cat=viajes"
    assert client.get("/assets/img/og-tramitafacil.png").status_code == 200


# ------------------------------------------------ panel: cobros, notas, documentos, precios y origen
def test_panel_cobros_precios_origen(client):
    from werkzeug.security import generate_password_hash
    os.environ["TF_ADMIN_HASH"] = generate_password_hash("clave-de-prueba")
    try:
        assert client.get("/api/admin/precios").status_code == 401
        assert client.post("/api/admin/pago", json={}).status_code == 401
        client.post("/api/admin/login", json={"clave": "clave-de-prueba"})

        # la solicitud guarda de dónde llegó, desde qué página y en qué dispositivo
        r = client.post("/api/solicitud", json={"nombre": "Luis Peña", "contacto": "+1 809 555 1111 · luis@correo.com", "pais": "us",
                                                "servicio": "apostilla_documentos", "acepta": True,
                                                "origen": "l.instagram.com", "pagina": "/casos"},
                        headers={"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0) Mobile/15E148"})
        codigo = r.json["codigo"]
        e = client.get("/api/admin/expedientes").json["expedientes"][0]
        assert (e["origen"], e["origen_detalle"], e["pagina"], e["dispositivo"]) == ("instagram", "l.instagram.com", "casos", "movil")
        assert e["total_dop"] == 2900 and e["pagado"] == 0 and e["pendiente"] == 2900

        # cobro 50 / 50
        e = client.post("/api/admin/pago", json={"codigo": codigo, "tipo": "anticipo", "monto": 1450, "metodo": "Zelle",
                                                 "fecha": "2026-10-20"}).json["expediente"]
        assert e["pagado"] == 1450 and e["pendiente"] == 1450 and e["pagos"][0]["metodo"] == "Zelle"
        assert client.post("/api/admin/pago", json={"codigo": codigo, "monto": -5}).status_code == 400
        assert client.post("/api/admin/pago", json={"codigo": "RD-NADA", "monto": 5}).status_code == 404
        e = client.post("/api/admin/pago", json={"codigo": codigo, "tipo": "saldo", "monto": 1450}).json["expediente"]
        assert e["pendiente"] == 0
        e = client.post("/api/admin/pago/quitar", json={"codigo": codigo, "id": e["pagos"][1]["id"]}).json["expediente"]
        assert e["pendiente"] == 1450

        # notas internas (no salen en el rastreo) y documentos recibidos
        e = client.post("/api/admin/nota", json={"codigo": codigo, "texto": "Falta copia de cédula"}).json["expediente"]
        assert e["notas"][0]["texto"] == "Falta copia de cédula"
        assert "Falta copia" not in client.get(f"/api/rastreo/{codigo}").get_data(as_text=True)
        tid = e["tramites"][0]["id"]
        e = client.post("/api/admin/docs", json={"codigo": codigo, "tramite": tid, "docs": ["Pasaporte"]}).json["expediente"]
        assert e["tramites"][0]["docs"] == ["Pasaporte"]
        client.post("/api/admin/nota/quitar", json={"codigo": codigo, "id": e["notas"][0]["id"]})

        # precios desde el panel: la API pública y la cotización usan el nuevo precio
        assert client.post("/api/admin/precio", json={"servicio": "apostilla_documentos", "tax": 700, "fee": 1300}).json["ok"]
        assert client.get("/api/precios").json["precios"]["apostilla_documentos"] == {"tax": 700, "fee": 1300}
        assert client.post("/api/cotizar", json={"servicio": "apostilla_documentos"}).json["total"] == 2360   # 2,000 + 18 %
        p = client.get("/api/admin/precios").json
        s = next(x for x in p["servicios"] if x["id"] == "apostilla_documentos")
        assert s["modificado"] and s["tax_base"] == 620 and p["historial"][0]["tax"] == 700
        assert client.post("/api/admin/precio", json={"servicio": "apostilla_documentos", "tax": -1, "fee": 1}).status_code == 400
        assert client.post("/api/admin/precio", json={"servicio": "apostilla_documentos", "restaurar": True}).json["ok"]
        assert client.get("/api/precios").json["precios"] == {}

        # expediente del panel: origen elegido a mano · respaldo descargable
        e = client.post("/api/admin/nuevo", json={"nombre": "Rosa Díaz", "servicio": "creacion_cv", "origen": "referido"}).json["expediente"]
        assert e["origen"] == "referido" and e["pagina"] == "panel"
        r = client.get("/api/admin/respaldo")
        assert r.status_code == 200 and r.data[:15] == b"SQLite format 3"
    finally:
        os.environ.pop("TF_ADMIN_HASH", None)


def test_descripcion_para_google_por_servicio(client):
    for sid, s in CAT["servicios"].items():
        assert 110 <= len(s["seo"]) <= 160, sid          # largo que Google muestra completo
    html = client.get("/servicios/pasaporte-dominicano").get_data(as_text=True)
    seo = CAT["servicios"]["pasaporte_normal"]["seo"]
    assert f'<meta name="description" content="{seo}"' in html and f'<meta property="og:description" content="{seo}"' in html


def test_icono_y_logo_para_google(client):
    r = client.get("/favicon.ico")
    assert r.status_code == 200 and r.data[:4] == b"\x00\x00\x01\x00"
    html = client.get("/").get_data(as_text=True)
    assert 'sizes="192x192" href="/assets/img/app/icon-192.png"' in html
    assert '"@type": "ProfessionalService"' in html and "/assets/img/app/icon-512.png" in html   # la empresa, con su logo
    assert client.get("/assets/img/app/icon-192.png").status_code == 200


def test_assetlinks_app_android(client):
    r = client.get("/.well-known/assetlinks.json")
    assert r.status_code == 200 and r.mimetype == "application/json"
    assert r.json[0]["target"]["namespace"] == "android_app"


def yo_admin(client):
    return next(x for x in client.get("/api/admin/usuarios").json["usuarios"] if x["usuario"] == "admin")


def test_usuarios_permisos_y_datos_del_cliente(client):
    from werkzeug.security import generate_password_hash
    os.environ["TF_ADMIN_HASH"] = generate_password_hash("clave-del-dueno")
    try:
        # el dueño entra como «admin» con la clave de `tramita clave`
        assert client.post("/api/admin/login", json={"usuario": "admin", "clave": "mala"}).status_code == 401
        assert client.post("/api/admin/login", json={"usuario": "admin", "clave": "clave-del-dueno"}).json["ok"]
        s = client.get("/api/admin/sesion").json
        assert s["usuario"]["usuario"] == "admin" and "usuarios" in s["usuario"]["permisos"]

        # crea una gestora que solo trabaja expedientes
        r = client.post("/api/admin/usuarios/guardar", json={"usuario": "maria", "nombre": "María Gestora",
                                                             "clave": "clave-maria-1", "permisos": ["expedientes"]})
        assert r.json["ok"]
        assert client.post("/api/admin/usuarios/guardar", json={"usuario": "Maria Mal", "nombre": "x y", "clave": "12345678"}).status_code == 400
        sol = client.post("/api/solicitud", json={"nombre": "Ana Pérez", "contacto": "+1 809 555 0000 · ana@correo.com", "pais": "rd",
                                                  "servicio": "apostilla_documentos", "acepta": True}).json["codigo"]
        client.post("/api/admin/logout")

        assert client.post("/api/admin/login", json={"usuario": "maria", "clave": "clave-maria-1"}).json["ok"]
        # la clave que le puso el administrador es temporal: primero debe crear la suya
        assert client.get("/api/admin/sesion").json["usuario"]["cambiar_clave"]
        assert client.get("/api/admin/expedientes").status_code == 403
        assert client.post("/api/admin/cuenta/clave", json={"actual": "clave-maria-1", "nueva": "clave-maria-1"}).status_code == 400
        assert client.post("/api/admin/cuenta/clave", json={"actual": "clave-maria-1", "nueva": "mi-clave-propia"}).json["ok"]
        assert not client.get("/api/admin/sesion").json["usuario"]["cambiar_clave"]
        # puede corregir el contacto del cliente (y queda anotado quién lo hizo)
        e = client.post("/api/admin/cliente", json={"codigo": sol, "nombre": "Ana Pérez", "contacto": "+1 829 555 9999",
                                                    "pais": "us"}).json["expediente"]
        assert e["contacto"] == "+1 829 555 9999" and e["pais"] == "us"
        assert e["actividad"][0]["usuario"] == "maria" and "contacto" in e["actividad"][0]["detalle"]
        # no puede cobrar, cambiar precios, descargar ni administrar usuarios; y no ve los pagos
        assert client.post("/api/admin/pago", json={"codigo": sol, "monto": 100}).status_code == 403
        assert client.get("/api/admin/precios").status_code == 403
        assert client.get("/api/admin/respaldo").status_code == 403
        assert client.get("/api/admin/usuarios").status_code == 403
        assert client.get("/api/admin/expedientes").json["expedientes"][0]["pagado"] is None
        # cambia su contraseña y su nombre cuando quiera
        assert client.post("/api/admin/cuenta/clave", json={"actual": "mi-clave-propia", "nueva": "otra-clave-2"}).json["ok"]
        assert client.post("/api/admin/cuenta/nombre", json={"nombre": "María P."}).json["ok"]
        client.post("/api/admin/logout")

        # el dueño la desactiva: ya no puede entrar
        client.post("/api/admin/login", json={"usuario": "admin", "clave": "clave-del-dueno"})
        u = client.get("/api/admin/usuarios").json
        maria = next(x for x in u["usuarios"] if x["usuario"] == "maria")
        assert any(a["accion"] == "Editó los datos del cliente" for a in u["actividad"])
        assert maria["nombre"] == "María P."
        # el administrador la edita: le cambia el usuario y los permisos
        assert client.post("/api/admin/usuarios/guardar", json={**maria, "usuario": "maria.p", "permisos": ["expedientes", "pagos"]}).json["ok"]
        maria = next(x for x in client.get("/api/admin/usuarios").json["usuarios"] if x["usuario"] == "maria.p")
        assert maria["permisos"] == ["expedientes", "pagos"]
        assert client.post("/api/admin/usuarios/guardar", json={**yo_admin(client), "usuario": "jefe"}).status_code == 400
        assert client.post("/api/admin/usuarios/guardar", json={**maria, "activo": False}).json["ok"]
        # no se puede quitar el último administrador
        yo = next(x for x in u["usuarios"] if x["usuario"] == "admin")
        assert client.post("/api/admin/usuarios/guardar", json={**yo, "permisos": ["expedientes"]}).status_code == 400
        client.post("/api/admin/logout")
        assert client.post("/api/admin/login", json={"usuario": "maria.p", "clave": "otra-clave-2"}).status_code == 403
    finally:
        os.environ.pop("TF_ADMIN_HASH", None)


# ------------------------------------------------ correos, documentos y avisos al equipo
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def test_correos_documentos_y_avisos(client, monkeypatch, tmp_path):
    import io
    import app as app_module
    import avisos
    from werkzeug.security import generate_password_hash
    enviados = []
    monkeypatch.setattr(avisos, "_smtp_enviar", lambda msg: enviados.append(msg))
    for k, v in {"SMTP_HOST": "smtp.prueba", "SMTP_USER": "info@tramitafacilrd.com", "TF_CORREO_SINCRONO": "1",
                 "TF_ARCHIVOS": str(tmp_path / "archivos"), "TF_ADMIN_HASH": generate_password_hash("clave-del-dueno")}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("NOTIFY_TO", raising=False)
    assert client.post("/api/admin/login", json={"usuario": "admin", "clave": "clave-del-dueno"}).json["ok"]
    assert client.get("/api/admin/sesion").json["correo_activo"] is True
    # el equipo: un gestor con correo (recibe avisos) y uno de solo lectura (no)
    assert client.post("/api/admin/usuarios/guardar", json={"usuario": "maria", "nombre": "María", "permisos": ["expedientes"],
                                                           "clave": "temporal-123", "correo": "maria@ejemplo.com"}).json["ok"]
    assert client.post("/api/admin/usuarios/guardar", json={"usuario": "pedro", "nombre": "Pedro", "permisos": [],
                                                           "clave": "temporal-123", "correo": "pedro@ejemplo.com"}).json["ok"]
    assert client.post("/api/admin/usuarios/guardar", json={"usuario": "malo", "nombre": "Malo", "permisos": [],
                                                           "clave": "temporal-123", "correo": "no-es-correo"}).status_code == 400
    # llega una solicitud: aviso en la campana + correo solo a quien gestiona
    r = client.post("/api/solicitud", json={"nombre": "Ana Rodríguez", "contacto": "+1 809 555 1234 · Ana@Correo.com",
                                            "pais": "us", "servicio": "certificacion_solteria", "acepta": True})
    codigo = r.json["codigo"]
    assert len(enviados) == 1 and enviados[0]["To"] == "maria@ejemplo.com"
    assert enviados[0]["Subject"].startswith("Nueva solicitud: ")
    av = client.get("/api/admin/avisos").json
    assert av["sin_leer"] == 1 and av["avisos"][0]["codigo"] == codigo and av["avisos"][0]["titulo"].startswith("Nueva solicitud")
    assert client.post("/api/admin/avisos/visto", json={"hasta": av["ultimo"]}).json["ok"]
    assert client.get("/api/admin/avisos").json["sin_leer"] == 0
    # cambio de estado -> correo al cliente
    exp = next(e for e in client.get("/api/admin/expedientes").json["expedientes"] if e["codigo"] == codigo)
    assert exp["correo_cliente"] == "ana@correo.com"
    tid = exp["tramites"][0]["id"]
    r = client.post("/api/admin/estado", json={"codigo": codigo, "tramite": tid, "paso": 2, "detalle": "Documentos validados",
                                               "avisar": True})
    assert r.json["correo"] == "enviando" and enviados[-1]["To"] == "ana@correo.com"
    assert "Documentos validados" in enviados[-1].get_body(("plain",)).get_content()
    assert client.post("/api/admin/estado", json={"codigo": codigo, "tramite": tid, "paso": 3, "detalle": "En la JCE",
                                                  "avisar": False}).json["correo"] == "desactivado"
    n = len(enviados)  # sin elegir aviso: solo se cambia el estado
    assert client.post("/api/admin/estado", json={"codigo": codigo, "tramite": tid, "paso": 3, "detalle": "Seguimos en la JCE"}).json["correo"] == "desactivado"
    assert len(enviados) == n
    # documentos: solo PDF/fotos de verdad
    falso = client.post("/api/admin/archivo", data={"codigo": codigo, "archivo": (io.BytesIO(b"hola"), "acta.pdf")},
                        content_type="multipart/form-data")
    assert falso.status_code == 400
    exe = client.post("/api/admin/archivo", data={"codigo": codigo, "archivo": (io.BytesIO(PDF), "virus.exe")},
                      content_type="multipart/form-data")
    assert exe.status_code == 400
    r = client.post("/api/admin/archivo", data={"codigo": codigo, "archivo": (io.BytesIO(PDF), "Acta de soltería.pdf")},
                    content_type="multipart/form-data")
    assert r.status_code == 201 and r.json["expediente"]["archivos"][0]["nombre"] == "Acta de soltería.pdf"
    enlace = r.json["expediente"]["archivos"][0]["enlace"]
    # al pasar a Listo el correo lleva el enlace de descarga
    client.post("/api/admin/estado", json={"codigo": codigo, "tramite": tid, "paso": 4, "detalle": "Listo para entregar", "avisar": True})
    cuerpo = enviados[-1].get_body(("plain",)).get_content()
    assert "/descarga/" not in cuerpo and "pago final" in cuerpo       # sin el pago confirmado no se mandan enlaces
    # los archivos siguen bloqueados: ni el cliente ni el correo manual pueden entregarlos
    assert client.post("/api/admin/archivo/enviar", json={"codigo": codigo}).status_code == 400
    assert client.get(f"/api/rastreo/{codigo}").json["archivos_bloqueados"] is True
    assert client.post(f"/api/rastreo/{codigo}/archivos", json={"dato": "1234"}).status_code == 423
    assert client.get("/descarga/" + enlace.split("/descarga/")[1]).status_code == 423
    # administración los desbloquea y el aviso ya lleva el enlace
    r = client.post("/api/admin/archivos/liberar", json={"codigo": codigo})
    assert r.json["expediente"]["archivos_bloqueados"] is False and r.json["expediente"]["archivos_liberados_manual"] is True
    client.post("/api/admin/estado", json={"codigo": codigo, "tramite": tid, "paso": 4, "detalle": "Listo para entregar", "avisar": True})
    assert "/descarga/" in enviados[-1].get_body(("plain",)).get_content()
    # enviar los documentos por correo (adjuntos)
    assert client.post("/api/admin/archivo/enviar", json={"codigo": codigo}).json["para"] == "ana@correo.com"
    assert [a.get_filename() for a in enviados[-1].iter_attachments()] == ["Acta de soltería.pdf"]
    # el cliente: el rastreo dice cuántos hay; para descargarlos debe confirmar su WhatsApp o su correo
    assert client.get(f"/api/rastreo/{codigo}").json["archivos"] == 1
    assert client.post(f"/api/rastreo/{codigo}/archivos", json={"dato": "9999"}).status_code == 403
    assert client.post(f"/api/rastreo/{codigo}/archivos", json={"dato": "1234"}).json["archivos"][0]["nombre"] == "Acta de soltería.pdf"
    assert client.post(f"/api/rastreo/{codigo}/archivos", json={"dato": "ana@correo.com"}).json["ok"]
    d = client.get("/descarga/" + enlace.split("/descarga/")[1])
    assert d.status_code == 200 and d.data == PDF and "attachment" in d.headers["Content-Disposition"]
    assert client.get("/descarga/inventado").status_code == 410
    # historial de correos en el expediente
    exp = next(e for e in client.get("/api/admin/expedientes").json["expedientes"] if e["codigo"] == codigo)
    assert {c["tipo"] for c in exp["correos"]} == {"estado", "documentos"} and all(c["estado"] == "enviado" for c in exp["correos"])
    # quitar documento
    aid = exp["archivos"][0]["id"]
    assert client.post("/api/admin/archivo/quitar", json={"codigo": codigo, "id": aid}).json["expediente"]["archivos"] == []
    # un usuario de solo lectura no recibe avisos
    client.post("/api/admin/logout")
    assert client.post("/api/admin/login", json={"usuario": "pedro", "clave": "temporal-123"}).json["ok"]
    client.post("/api/admin/cuenta/clave", json={"actual": "temporal-123", "nueva": "pedro-clave-1"})
    assert client.get("/api/admin/avisos").json["solo_lectura"] is True


def test_sin_smtp_no_se_envia(client, monkeypatch):
    import avisos
    for k in ("SMTP_HOST", "SMTP_USER", "SMTP_FROM"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(avisos, "_smtp_enviar", lambda msg: (_ for _ in ()).throw(AssertionError("no debía enviar")))
    r = client.post("/api/solicitud", json={"nombre": "Ana Rodríguez", "whatsapp": "+1 809 555 7777", "email": "ana@correo.com",
                                            "pais": "us", "servicio": "certificacion_solteria", "acepta": True})
    assert r.status_code == 201
    assert client.post("/api/solicitud", data="x" * 40000, content_type="application/json").status_code == 413


def test_solicitud_pide_whatsapp_y_correo(client):
    base = {"nombre": "Ana Rodríguez", "pais": "us", "servicio": "certificacion_solteria", "acepta": True}
    solo_tel = client.post("/api/solicitud", json={**base, "contacto": "+1 809 555 1234"})
    assert solo_tel.status_code == 400 and "correo" in solo_tel.json["error"]
    solo_correo = client.post("/api/solicitud", json={**base, "whatsapp": "", "email": "ana@correo.com"})
    assert solo_correo.status_code == 400 and "WhatsApp" in solo_correo.json["error"]
    malo = client.post("/api/solicitud", json={**base, "whatsapp": "+1 809 555 1234", "email": "ana@correo"})
    assert malo.status_code == 400
    ok = client.post("/api/solicitud", json={**base, "whatsapp": "+1 809 555 1234", "email": "Ana@Correo.com"})
    assert ok.status_code == 201  # el comentario es opcional


def test_avisar_al_cliente_con_un_clic(client, monkeypatch, tmp_path):
    import avisos
    from werkzeug.security import generate_password_hash
    enviados = []
    monkeypatch.setattr(avisos, "_smtp_enviar", lambda msg: enviados.append(msg))
    for k, v in {"SMTP_HOST": "smtp.prueba", "SMTP_USER": "info@tramitafacilrd.com", "TF_CORREO_SINCRONO": "1",
                 "TF_ADMIN_HASH": generate_password_hash("clave-del-dueno")}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("NOTIFY_TO", raising=False)
    codigo = client.post("/api/solicitud", json={"nombre": "Ana Rodríguez", "whatsapp": "+1 809 555 1234", "email": "ana@correo.com",
                                                 "pais": "us", "servicio": "certificacion_solteria", "acepta": True}).json["codigo"]
    assert client.post("/api/admin/avisar", json={"codigo": codigo}).status_code == 401
    client.post("/api/admin/login", json={"usuario": "admin", "clave": "clave-del-dueno"})
    r = client.post("/api/admin/avisar", json={"codigo": codigo})
    assert r.json["para"] == "ana@correo.com" and enviados[-1]["To"] == "ana@correo.com"
    assert "Certificación de Soltería" in enviados[-1].get_body(("plain",)).get_content()
    assert r.json["expediente"]["correos"][0]["tipo"] == "aviso"


def test_zafacon_solo_admin_7_dias_y_reactivar(client, monkeypatch, tmp_path):
    import io
    import sqlite3
    import app as app_module
    from werkzeug.security import generate_password_hash
    monkeypatch.setenv("TF_ADMIN_HASH", generate_password_hash("clave-del-dueno"))
    monkeypatch.setenv("TF_ARCHIVOS", str(tmp_path / "archivos"))
    base = {"pais": "us", "servicio": "certificacion_solteria", "acepta": True}
    c1 = client.post("/api/solicitud", json={**base, "nombre": "Ana Rodríguez", "whatsapp": "+1 809 555 1234", "email": "ana@correo.com"}).json["codigo"]
    c2 = client.post("/api/solicitud", json={**base, "nombre": "Luis Peña", "whatsapp": "+1 809 555 9876", "email": "luis@correo.com"}).json["codigo"]
    client.post("/api/admin/login", json={"usuario": "admin", "clave": "clave-del-dueno"})
    client.post("/api/admin/archivo", data={"codigo": c2, "archivo": (io.BytesIO(PDF), "acta.pdf")}, content_type="multipart/form-data")
    # un gestor no puede eliminar
    client.post("/api/admin/usuarios/guardar", json={"usuario": "maria", "nombre": "María", "permisos": ["expedientes", "pagos"], "clave": "temporal-123"})
    client.post("/api/admin/logout")
    client.post("/api/admin/login", json={"usuario": "maria", "clave": "temporal-123"})
    client.post("/api/admin/cuenta/clave", json={"actual": "temporal-123", "nueva": "maria-clave-1"})
    assert client.post("/api/admin/eliminar", json={"codigo": c1}).status_code == 403
    assert client.get("/api/admin/zafacon").status_code == 403
    client.post("/api/admin/logout")
    client.post("/api/admin/login", json={"usuario": "admin", "clave": "clave-del-dueno"})
    # el administrador lo manda al zafacón: desaparece de la lista, del rastreo y del Excel
    assert client.post("/api/admin/eliminar", json={"codigo": c1, "motivo": "No respondió"}).json["dias"] == 7
    assert c1 not in [e["codigo"] for e in client.get("/api/admin/expedientes").json["expedientes"]]
    assert client.get(f"/api/rastreo/{c1}").status_code == 404
    assert c1 not in client.get("/api/admin/exportar").data.decode()
    assert client.post("/api/admin/nota", json={"codigo": c1, "texto": "x"}).status_code == 404
    z = client.get("/api/admin/zafacon").json["zafacon"]
    assert z[0]["codigo"] == c1 and z[0]["dias_restantes"] == 7 and z[0]["motivo"] == "No respondió" and not z[0]["volvio"]
    # el cliente vuelve a escribir (mismo WhatsApp): se marca y se puede reactivar tal cual
    client.post("/api/solicitud", json={**base, "nombre": "Ana R.", "whatsapp": "+1 809 555 1234", "email": "otra@correo.com"})
    assert client.get("/api/admin/zafacon").json["zafacon"][0]["volvio"] is True
    r = client.post("/api/admin/restaurar", json={"codigo": c1})
    assert r.json["expediente"]["nombre"] == "Ana Rodríguez" and client.get(f"/api/rastreo/{c1}").status_code == 200
    assert client.get("/api/admin/zafacon").json["zafacon"] == []
    # a los 7 días se borra por completo, con sus documentos
    client.post("/api/admin/eliminar", json={"codigo": c2})
    db = sqlite3.connect(app_module.DB_PATH)
    db.execute("UPDATE seguimiento SET eliminado='2020-01-01T00:00:00+00:00' WHERE codigo=?", (c2,)); db.commit()
    assert client.get("/api/admin/zafacon").json["zafacon"] == []
    for tabla in ("seguimiento", "solicitudes", "tramites", "archivos"):
        assert db.execute(f"SELECT COUNT(*) FROM {tabla} WHERE codigo=?", (c2,)).fetchone()[0] == 0
    assert not any((tmp_path / "archivos").rglob("*.pdf"))
    assert client.post("/api/admin/restaurar", json={"codigo": c2}).status_code == 404


def test_mensajes_preestablecidos(client, monkeypatch):
    from werkzeug.security import generate_password_hash
    monkeypatch.setenv("TF_ADMIN_HASH", generate_password_hash("clave-del-dueno"))
    client.post("/api/admin/login", json={"usuario": "admin", "clave": "clave-del-dueno"})
    m = client.get("/api/admin/mensajes").json["mensajes"]
    general1 = [x for x in m if x["servicio_id"] == "" and x["paso"] == 1]
    eticket1 = [x for x in m if x["servicio_id"] == "e_ticket" and x["paso"] == 1]
    assert general1 and "pasaporte" in eticket1[0]["texto"]
    # el administrador agrega otro y lo pone por defecto; luego lo edita y lo quita
    m = client.post("/api/admin/mensajes/guardar", json={"servicio": "e_ticket", "paso": 1, "texto": "Envíanos tu pasaporte y la fecha del vuelo.",
                                                           "defecto": True}).json["mensajes"]
    lista = [x for x in m if x["servicio_id"] == "e_ticket" and x["paso"] == 1]
    assert len(lista) == 2 and lista[0]["texto"].startswith("Envíanos")
    m = client.post("/api/admin/mensajes/guardar", json={"id": lista[1]["id"], "servicio": "e_ticket", "paso": 1,
                                                           "texto": lista[1]["texto"], "defecto": True}).json["mensajes"]
    assert [x for x in m if x["servicio_id"] == "e_ticket" and x["paso"] == 1][0]["id"] == lista[1]["id"]
    assert client.post("/api/admin/mensajes/guardar", json={"servicio": "no_existe", "paso": 1, "texto": "Hola hola"}).status_code == 400
    assert client.post("/api/admin/mensajes/guardar", json={"servicio": "", "paso": 9, "texto": "Hola hola"}).status_code == 400
    m = client.post("/api/admin/mensajes/quitar", json={"id": lista[0]["id"]}).json["mensajes"]
    assert lista[0]["id"] not in [x["id"] for x in m]
    # un gestor los ve (para usarlos) pero no los puede cambiar
    client.post("/api/admin/usuarios/guardar", json={"usuario": "maria", "nombre": "María", "permisos": ["expedientes"], "clave": "temporal-123"})
    client.post("/api/admin/logout")
    client.post("/api/admin/login", json={"usuario": "maria", "clave": "temporal-123"})
    client.post("/api/admin/cuenta/clave", json={"actual": "temporal-123", "nueva": "maria-clave-1"})
    assert client.get("/api/admin/mensajes").json["ok"]
    assert client.post("/api/admin/mensajes/guardar", json={"servicio": "", "paso": 1, "texto": "Hola hola"}).status_code == 403


def test_pagos_por_confirmar(client, monkeypatch):
    from werkzeug.security import generate_password_hash
    monkeypatch.setenv("TF_ADMIN_HASH", generate_password_hash("clave-del-dueno"))
    codigo = client.post("/api/solicitud", json={"nombre": "Ana Rodríguez", "whatsapp": "+1 809 555 1234", "email": "ana@correo.com",
                                                 "pais": "us", "servicio": "certificacion_solteria", "acepta": True}).json["codigo"]
    client.post("/api/admin/login", json={"usuario": "admin", "clave": "clave-del-dueno"})
    for u, perms in (("gestor", ["expedientes", "pagos"]), ("conta", ["pagos", "resumen", "validar_pagos"])):
        client.post("/api/admin/usuarios/guardar", json={"usuario": u, "nombre": u.title(), "permisos": perms, "clave": "temporal-123"})
    def entrar(u):
        client.post("/api/admin/logout")
        if client.post("/api/admin/login", json={"usuario": u, "clave": u + "-clave-1"}).status_code != 200:
            client.post("/api/admin/login", json={"usuario": u, "clave": "temporal-123"})
            client.post("/api/admin/cuenta/clave", json={"actual": "temporal-123", "nueva": u + "-clave-1"})
    # el gestor registra un pago: queda por confirmar y no cuenta como cobrado
    entrar("gestor")
    r = client.post("/api/admin/pago", json={"codigo": codigo, "tipo": "anticipo", "monto": 1000, "metodo": "Transferencia"})
    assert r.json["estado"] == "pendiente"
    e = r.json["expediente"]
    assert e["pagado"] == 0 and e["por_confirmar"] == 1000 and e["pagos"][0]["registrado_por"] == "gestor"
    pid = e["pagos"][0]["id"]
    assert client.get(f"/api/rastreo/{codigo}").json["pago"] == "por_confirmar"   # el cliente ve «pendiente por confirmar»
    assert client.post("/api/admin/pago/validar", json={"codigo": codigo, "id": pid, "accion": "confirmar"}).status_code == 403
    # contabilidad recibe el aviso, rechaza sin motivo (no se puede) y luego confirma
    entrar("conta")
    av = client.get("/api/admin/avisos").json
    assert av["avisos"][0]["tipo"] == "pago" and "1,000.00" in av["avisos"][0]["titulo"]
    assert client.post("/api/admin/pago/validar", json={"codigo": codigo, "id": pid, "accion": "rechazar"}).status_code == 400
    r = client.post("/api/admin/pago/validar", json={"codigo": codigo, "id": pid, "accion": "confirmar"})
    assert r.json["expediente"]["pagado"] == 1000 and r.json["expediente"]["pagos"][0]["validado_por"] == "conta"
    assert client.get(f"/api/rastreo/{codigo}").json["pago"] == "confirmado"
    # un pago rechazado no cuenta; el gestor no puede borrar un pago confirmado
    entrar("gestor")
    pid2 = client.post("/api/admin/pago", json={"codigo": codigo, "tipo": "saldo", "monto": 1120, "metodo": "Zelle"}).json["expediente"]["pagos"][-1]["id"]
    assert client.post("/api/admin/pago/quitar", json={"codigo": codigo, "id": pid}).status_code == 403
    entrar("conta")
    r = client.post("/api/admin/pago/validar", json={"codigo": codigo, "id": pid2, "accion": "rechazar", "motivo": "No llegó la transferencia"})
    e = r.json["expediente"]
    assert e["pagado"] == 1000 and e["por_confirmar"] == 0 and e["pagos"][-1]["estado"] == "rechazado"
    # el gestor (sin permiso de confirmar) no ve avisos de pagos; lo que registra el administrador queda confirmado
    entrar("gestor")
    assert all(a["tipo"] != "pago" for a in client.get("/api/admin/avisos").json["avisos"])
    client.post("/api/admin/logout")
    client.post("/api/admin/login", json={"usuario": "admin", "clave": "clave-del-dueno"})
    assert client.post("/api/admin/pago", json={"codigo": codigo, "tipo": "otro", "monto": 50, "metodo": "Efectivo"}).json["estado"] == "confirmado"


def test_push_cifrado_y_firma_estandar():
    """El mensaje cifrado se puede descifrar como lo hace el navegador (RFC 8291) y la firma VAPID es válida (RFC 8292)."""
    import base64, json as _json, struct
    import push
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    # «el teléfono»: sus claves
    tel = ec.generate_private_key(ec.SECP256R1())
    tel_pub = tel.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    auth = b"0123456789abcdef"
    cuerpo = push.cifrar(b'{"titulo":"Hola"}', push.b64u(tel_pub), push.b64u(auth))
    salt, rs, idlen = cuerpo[:16], struct.unpack("!I", cuerpo[16:20])[0], cuerpo[20]
    as_pub, cifrado = cuerpo[21:21 + idlen], cuerpo[21 + idlen:]
    assert rs == 4096 and idlen == 65
    compartido = tel.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_pub))
    h = lambda s, k, i, n: HKDF(algorithm=hashes.SHA256(), length=n, salt=s, info=i).derive(k)
    ikm = h(auth, compartido, b"WebPush: info\x00" + tel_pub + as_pub, 32)
    claro = AESGCM(h(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)).decrypt(h(salt, ikm, b"Content-Encoding: nonce\x00", 12), cifrado, None)
    assert claro == b'{"titulo":"Hola"}\x02'
    # firma VAPID
    privada, publica = push.nuevas_claves()
    cab = push.firma_vapid("https://fcm.googleapis.com/fcm/send/abc", privada, "mailto:a@b.com")
    t_, k_ = cab.removeprefix("vapid t=").split(", k=")
    assert k_ == publica
    h64, d64, f64 = t_.split(".")
    assert _json.loads(push.de_b64u(d64))["aud"] == "https://fcm.googleapis.com"
    firma = push.de_b64u(f64)
    pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), push.de_b64u(publica))
    pub.verify(encode_dss_signature(int.from_bytes(firma[:32], "big"), int.from_bytes(firma[32:], "big")), f"{h64}.{d64}".encode(), ec.ECDSA(hashes.SHA256()))


def test_comprobante_del_cliente_y_notificaciones(client, monkeypatch, tmp_path):
    import io
    import push
    from werkzeug.security import generate_password_hash
    monkeypatch.setenv("TF_ADMIN_HASH", generate_password_hash("clave-del-dueno"))
    monkeypatch.setenv("TF_ARCHIVOS", str(tmp_path / "archivos"))
    monkeypatch.setenv("TF_CORREO_SINCRONO", "1")
    enviados = []
    monkeypatch.setattr(push, "_post", lambda endpoint, cuerpo, aut: enviados.append(endpoint) or (410 if "vencida" in endpoint else 201))
    codigo = client.post("/api/solicitud", json={"nombre": "Ana Rodríguez", "whatsapp": "+1 809 555 1234", "email": "ana@correo.com",
                                                 "pais": "us", "servicio": "certificacion_solteria", "acepta": True}).json["codigo"]
    client.post("/api/admin/login", json={"usuario": "admin", "clave": "clave-del-dueno"})
    # el administrador activa las notificaciones en dos dispositivos (uno ya no existe)
    clave = client.get("/api/admin/push/clave").json
    assert clave["disponible"] and len(push.de_b64u(clave["clave"])) == 65
    tel = __import__("cryptography.hazmat.primitives.asymmetric.ec", fromlist=["ec"])
    from cryptography.hazmat.primitives import serialization
    k = tel.generate_private_key(tel.SECP256R1()).public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    for ep in ("https://fcm.googleapis.com/fcm/send/telefono", "https://fcm.googleapis.com/fcm/send/vencida"):
        assert client.post("/api/admin/push/suscribir", json={"endpoint": ep, "keys": {"p256dh": push.b64u(k), "auth": push.b64u(b"0123456789abcdef")}}).json["ok"]
    assert client.post("/api/admin/push/probar").json["dispositivos"] == 2
    assert client.post("/api/admin/push/probar").json["dispositivos"] == 1   # la vencida se borró sola
    # el cliente sube su comprobante desde Rastrear (con los últimos 4 de su WhatsApp)
    pdf = b"%PDF-1.4\n%%EOF\n"
    malo = client.post(f"/api/rastreo/{codigo}/comprobante", data={"dato": "0000", "monto": "1060", "metodo": "Zelle",
                       "archivo": (io.BytesIO(pdf), "zelle.pdf")}, content_type="multipart/form-data")
    assert malo.status_code == 403
    n = len(enviados)
    r = client.post(f"/api/rastreo/{codigo}/comprobante", data={"dato": "1234", "monto": "1060", "metodo": "Zelle", "nota": "Desde la cuenta de mi hermano",
                    "archivo": (io.BytesIO(pdf), "zelle.pdf")}, content_type="multipart/form-data")
    assert r.status_code == 201 and len(enviados) == n + 1          # notificación al teléfono del administrador
    assert client.get(f"/api/rastreo/{codigo}").json["pago"] == "por_confirmar"
    exp = next(e for e in client.get("/api/admin/expedientes").json["expedientes"] if e["codigo"] == codigo)
    comp = exp["comprobantes"][0]
    assert comp["monto"] == 1060 and comp["estado"] == "nuevo" and comp["nota"].startswith("Desde")
    assert client.get(f"/api/admin/comprobante/{comp['id']}").data == pdf
    assert client.get("/api/admin/avisos").json["avisos"][0]["tipo"] == "comprobante"
    # se registra el pago con ese comprobante (doble evidencia) y queda enlazado
    e = client.post("/api/admin/pago", json={"codigo": codigo, "tipo": "anticipo", "monto": 1060, "metodo": "Zelle", "comprobante_id": comp["id"]}).json["expediente"]
    assert e["pagos"][0]["comprobante_id"] == comp["id"] and e["comprobantes"][0]["estado"] == "usado" and e["pagado"] == 1060
    assert client.get(f"/api/rastreo/{codigo}").json["pago"] == "confirmado"
    # otro comprobante se puede descartar con motivo
    client.post(f"/api/rastreo/{codigo}/comprobante", data={"dato": "ana@correo.com", "monto": "50", "metodo": "Otro",
                "archivo": (io.BytesIO(pdf), "otro.pdf")}, content_type="multipart/form-data")
    exp = next(e for e in client.get("/api/admin/expedientes").json["expedientes"] if e["codigo"] == codigo)
    c2 = exp["comprobantes"][-1]["id"]
    assert client.post("/api/admin/comprobante/descartar", json={"codigo": codigo, "id": c2}).status_code == 400
    e = client.post("/api/admin/comprobante/descartar", json={"codigo": codigo, "id": c2, "motivo": "Es de otro cliente"}).json["expediente"]
    assert e["comprobantes"][-1]["estado"] == "descartado"


def test_documentos_recibidos_avisos_y_registro(client, monkeypatch, tmp_path):
    import io
    import push
    from werkzeug.security import generate_password_hash
    monkeypatch.setenv("TF_ADMIN_HASH", generate_password_hash("clave-del-dueno"))
    monkeypatch.setenv("TF_ARCHIVOS", str(tmp_path / "archivos"))
    monkeypatch.setenv("TF_CORREO_SINCRONO", "1")
    enviados = []
    monkeypatch.setattr(push, "_post", lambda endpoint, cuerpo, aut: enviados.append(endpoint) or 201)
    codigo = client.post("/api/solicitud", json={"nombre": "Ana Rodríguez", "whatsapp": "+1 809 555 1234", "email": "ana@correo.com",
                                                 "pais": "us", "servicio": "certificacion_solteria", "acepta": True}).json["codigo"]
    client.post("/api/admin/login", json={"usuario": "admin", "clave": "clave-del-dueno"})
    for u, perms in (("gestor", ["expedientes"]), ("conta", ["pagos", "validar_pagos", "resumen"])):
        client.post("/api/admin/usuarios/guardar", json={"usuario": u, "nombre": u.title(), "permisos": perms, "clave": "temporal-123",
                                                          "correo": f"{u}@ejemplo.com"})
    def entrar(u, clave="temporal-123"):
        client.post("/api/admin/logout")
        if client.post("/api/admin/login", json={"usuario": u, "clave": u + "-clave-1"}).status_code != 200:
            client.post("/api/admin/login", json={"usuario": u, "clave": clave})
            client.post("/api/admin/cuenta/clave", json={"actual": clave, "nueva": u + "-clave-1"})
    # el administrador activa notificaciones en su teléfono
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    k = push.b64u(ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))
    client.post("/api/admin/push/suscribir", json={"endpoint": "https://fcm.googleapis.com/fcm/send/dueno",
                                                   "keys": {"p256dh": k, "auth": push.b64u(b"0123456789abcdef")}})
    # el gestor sube un documento recibido del cliente: lo ve el equipo, no el cliente
    entrar("gestor")
    n = len(enviados)
    r = client.post("/api/admin/archivo", data={"codigo": codigo, "clase": "recibido", "archivo": (io.BytesIO(PDF), "cedula.pdf")},
                    content_type="multipart/form-data")
    assert r.status_code == 201
    e = r.json["expediente"]
    assert e["recibidos"][0]["nombre"] == "cedula.pdf" and e["recibidos"][0]["estado"] == "nuevo" and e["archivos"] == []
    assert len(enviados) == n + 1                                  # le avisó a quien confirma (el dueño)
    rid = e["recibidos"][0]["id"]
    assert client.get(f"/api/rastreo/{codigo}").json["archivos"] == 0   # el cliente no ve los recibidos
    assert (client.post(f"/api/rastreo/{codigo}/archivos", json={"dato": "1234"}).json or {}).get("archivos", []) == []
    assert client.post("/api/admin/archivo/validar", json={"codigo": codigo, "id": rid, "accion": "validar"}).status_code == 403
    # avisar al equipo desde el expediente
    assert client.post("/api/admin/avisar-equipo", json={"codigo": codigo, "texto": "Falta el acta apostillada", "para": "todos"}).json["ok"]
    assert client.post("/api/admin/avisar-equipo", json={"codigo": codigo, "texto": "x"}).status_code == 400
    # contabilidad también puede subir recibidos y es quien valida
    entrar("conta")
    assert client.post("/api/admin/archivo", data={"codigo": codigo, "clase": "recibido", "archivo": (io.BytesIO(PDF), "transferencia.pdf")},
                       content_type="multipart/form-data").status_code == 201
    assert client.post("/api/admin/archivo", data={"codigo": codigo, "clase": "entrega", "archivo": (io.BytesIO(PDF), "acta.pdf")},
                       content_type="multipart/form-data").status_code == 403   # entregar al cliente es de gestores
    assert client.post("/api/admin/archivo/validar", json={"codigo": codigo, "id": rid, "accion": "rechazar"}).status_code == 400
    e = client.post("/api/admin/archivo/validar", json={"codigo": codigo, "id": rid, "accion": "validar"}).json["expediente"]
    assert e["recibidos"][0]["estado"] == "validado" and e["recibidos"][0]["revisado_por"] == "conta"
    e = client.post("/api/admin/archivo/validar", json={"codigo": codigo, "id": e["recibidos"][1]["id"], "accion": "rechazar",
                                                         "motivo": "Se ve borroso"}).json["expediente"]
    assert e["recibidos"][1]["estado"] == "rechazado" and e["recibidos"][1]["motivo"] == "Se ve borroso"
    # un cambio de estado avisa al administrador principal, con quién lo hizo
    entrar("gestor")
    n = len(enviados)
    tid = client.get("/api/admin/expedientes").json["expedientes"][0]["tramites"][0]["id"]
    client.post("/api/admin/estado", json={"codigo": codigo, "tramite": tid, "paso": 3, "detalle": "Depositado en la JCE"})
    assert len(enviados) == n + 1
    assert client.get("/api/admin/registro").status_code == 403    # el gestor no ve el registro
    # el administrador principal: avisos de estado y registro con búsqueda
    client.post("/api/admin/logout")
    client.post("/api/admin/login", json={"usuario": "admin", "clave": "clave-del-dueno"})
    av = client.get("/api/admin/avisos").json["avisos"]
    assert av[0]["tipo"] == "estado" and av[0]["titulo"].startswith("Gestor movió un trámite")
    assert {"recibido", "equipo"} <= {a["tipo"] for a in av}
    reg = client.get("/api/admin/registro").json
    assert reg["nombres"]["gestor"] == "Gestor" and "gestor" in reg["usuarios"]
    assert [x for x in reg["registro"] if x["accion"].startswith("Movió a paso 3")][0]["usuario"] == "gestor"
    solo = client.get("/api/admin/registro?estados=1&usuario=gestor").json["registro"]
    assert solo and all(x["usuario"] == "gestor" and x["accion"].startswith("Movió a paso") for x in solo)
    assert all("cedula" in (x["detalle"] or "") + x["accion"] for x in client.get("/api/admin/registro?q=cedula").json["registro"])
    n = len(enviados)   # sus propios cambios no se los notifica a sí mismo
    client.post("/api/admin/estado", json={"codigo": codigo, "tramite": tid, "paso": 4, "detalle": "Listo"})
    assert len(enviados) == n


def test_pago_rechazado_y_por_whatsapp(client, monkeypatch, tmp_path):
    import io
    from werkzeug.security import generate_password_hash
    monkeypatch.setenv("TF_ADMIN_HASH", generate_password_hash("clave-del-dueno"))
    monkeypatch.setenv("TF_ARCHIVOS", str(tmp_path / "archivos"))
    codigo = client.post("/api/solicitud", json={"nombre": "Ana Rodríguez", "whatsapp": "+1 809 555 1234", "email": "ana@correo.com",
                                                 "pais": "us", "servicio": "certificacion_solteria", "acepta": True}).json["codigo"]
    # el cliente avisa que paga por WhatsApp
    r = client.post(f"/api/rastreo/{codigo}/pago-whatsapp")
    assert r.json["ok"]
    assert client.post(f"/api/rastreo/{codigo}/pago-whatsapp").json["ok"]       # repetirlo no molesta
    assert client.post("/api/rastreo/RD-NOEXIST/pago-whatsapp").status_code == 404
    client.post("/api/admin/login", json={"usuario": "admin", "clave": "clave-del-dueno"})
    e = next(x for x in client.get("/api/admin/expedientes").json["expedientes"] if x["codigo"] == codigo)
    assert e["pago_wa"] and len([a for a in client.get("/api/admin/avisos").json["avisos"] if "WhatsApp" in a["titulo"]]) == 1
    # el cliente sube un comprobante y se lo descartan: lo ve en rojo, con el motivo
    client.post(f"/api/rastreo/{codigo}/comprobante", data={"dato": "1234", "monto": "1060", "metodo": "Transferencia",
                "archivo": (io.BytesIO(PDF), "borroso.pdf")}, content_type="multipart/form-data")
    assert client.get(f"/api/rastreo/{codigo}").json["pago"] == "por_confirmar"
    cid = next(x for x in client.get("/api/admin/expedientes").json["expedientes"] if x["codigo"] == codigo)["comprobantes"][0]["id"]
    client.post("/api/admin/comprobante/descartar", json={"codigo": codigo, "id": cid, "motivo": "No se lee el monto"})
    v = client.get(f"/api/rastreo/{codigo}").json
    assert v["pago"] == "rechazado" and v["pago_motivo"] == "No se lee el monto"
    # vuelve a enviarlo: otra vez en revisión
    client.post(f"/api/rastreo/{codigo}/comprobante", data={"dato": "1234", "monto": "1060", "metodo": "Transferencia",
                "archivo": (io.BytesIO(PDF), "claro.pdf")}, content_type="multipart/form-data")
    assert client.get(f"/api/rastreo/{codigo}").json["pago"] == "por_confirmar"
    # el equipo registra el pago indicando que llegó por WhatsApp
    e = client.post("/api/admin/pago", json={"codigo": codigo, "tipo": "anticipo", "monto": 1060, "metodo": "Transferencia",
                                              "whatsapp": True}).json["expediente"]
    assert e["pagos"][0]["via_whatsapp"] == 1
    assert client.get(f"/api/rastreo/{codigo}").json["pago"] == "por_confirmar"   # queda el otro comprobante sin revisar
    cid2 = e["comprobantes"][-1]["id"]
    client.post("/api/admin/comprobante/descartar", json={"codigo": codigo, "id": cid2, "motivo": "Duplicado", "avisar": False})
    v = client.get(f"/api/rastreo/{codigo}").json
    assert v["pago"] == "confirmado" and v["pago_motivo"] == ""   # el pago bueno es posterior al rechazo
    # y un pago rechazado también se le avisa al cliente
    pid = e["pagos"][0]["id"]
    client.post("/api/admin/pago/validar", json={"codigo": codigo, "id": pid, "accion": "rechazar", "motivo": "No llegó"})
    v = client.get(f"/api/rastreo/{codigo}").json
    assert v["pago"] == "rechazado" and v["pago_motivo"] == "No llegó"


def test_cliente_pagado_no_ve_que_subir_comprobante(client, monkeypatch):
    from werkzeug.security import generate_password_hash
    monkeypatch.setenv("TF_ADMIN_HASH", generate_password_hash("clave-del-dueno"))
    codigo = client.post("/api/solicitud", json={"nombre": "Ana Rodríguez", "whatsapp": "+1 809 555 1234", "email": "ana@correo.com",
                                                 "pais": "us", "servicio": "certificacion_solteria", "acepta": True}).json["codigo"]
    assert client.get(f"/api/rastreo/{codigo}").json["falta_pagar"] is True
    client.post("/api/admin/login", json={"usuario": "admin", "clave": "clave-del-dueno"})
    total = next(e for e in client.get("/api/admin/expedientes").json["expedientes"] if e["codigo"] == codigo)["total_dop"]
    # pago parcial: todavía puede mandar el resto
    client.post("/api/admin/pago", json={"codigo": codigo, "tipo": "anticipo", "monto": total / 2, "metodo": "Efectivo"})
    v = client.get(f"/api/rastreo/{codigo}").json
    assert v["pago"] == "confirmado" and v["falta_pagar"] is True
    # saldado (por ejemplo en efectivo o por WhatsApp): ya no se le pide nada
    client.post("/api/admin/pago", json={"codigo": codigo, "tipo": "saldo", "monto": total / 2, "metodo": "Efectivo", "whatsapp": True})
    v = client.get(f"/api/rastreo/{codigo}").json
    assert v["pago"] == "confirmado" and v["falta_pagar"] is False


def test_cliente_sube_documentos_pedidos(client, monkeypatch, tmp_path):
    import io
    from werkzeug.security import generate_password_hash
    monkeypatch.setenv("TF_ADMIN_HASH", generate_password_hash("clave-del-dueno"))
    monkeypatch.setenv("TF_ARCHIVOS", str(tmp_path / "archivos"))
    codigo = client.post("/api/solicitud", json={"nombre": "Ana Rodríguez", "whatsapp": "+1 809 555 1234", "email": "ana@correo.com",
                                                 "pais": "us", "servicio": "residencia_dominicana", "acepta": True}).json["codigo"]
    # el cliente ve qué documentos le pedimos
    v = client.get(f"/api/rastreo/{codigo}").json
    assert v["pide_docs"] and any("Pasaporte" in x for x in v["pide_docs"]) and v["docs_enviados"] == 0
    assert v["items"][0]["docs"][0]["recibido"] is False
    # sin confirmar sus datos no puede subir nada
    assert client.post(f"/api/rastreo/{codigo}/documento", data={"dato": "0000", "archivo": (io.BytesIO(PDF), "cedula.pdf")},
                       content_type="multipart/form-data").status_code == 403
    assert client.post(f"/api/rastreo/{codigo}/documento", data={"dato": "1234", "archivo": (io.BytesIO(b"x"), "virus.exe")},
                       content_type="multipart/form-data").status_code == 400
    r = client.post(f"/api/rastreo/{codigo}/documento", data={"dato": "1234", "cual": "Acta de nacimiento apostillada",
                    "archivo": (io.BytesIO(PDF), "acta.pdf")}, content_type="multipart/form-data")
    assert r.status_code == 201
    v = client.get(f"/api/rastreo/{codigo}").json
    assert v["docs_enviados"] == 1 and v["docs_nombres"] == ["Acta de nacimiento apostillada"]
    # el cliente ve que ya lo mandó, aunque el equipo no lo haya marcado todavía
    acta = next(d for d in v["items"][0]["docs"] if d["nombre"] == "Acta de nacimiento apostillada")
    assert acta["enviado"] is True and acta["recibido"] is False
    assert "Acta de nacimiento apostillada" in v["pide_docs"]
    # el equipo lo ve junto a los suyos, sabiendo quién subió cada uno
    client.post("/api/admin/login", json={"usuario": "admin", "clave": "clave-del-dueno"})
    client.post("/api/admin/archivo", data={"codigo": codigo, "clase": "recibido", "cual": "Cédula",
                "archivo": (io.BytesIO(PDF), "cedula.pdf")}, content_type="multipart/form-data")
    e = next(x for x in client.get("/api/admin/expedientes").json["expedientes"] if x["codigo"] == codigo)
    assert [(r["usuario"], r["nota"]) for r in e["recibidos"]] == [("cliente", "Acta de nacimiento apostillada"), ("admin", "Cédula")]
    assert all(r["estado"] == "nuevo" for r in e["recibidos"])
    assert client.get("/api/admin/avisos").json["avisos"][-1]["tipo"] in ("solicitud", "recibido")
    # el cliente no puede descargarlos: son internos
    r = client.post(f"/api/rastreo/{codigo}/archivos", json={"dato": "1234"})
    assert (r.json or {}).get("archivos", []) == []
    # al marcar el documento como recibido, deja de pedírsele
    tid = e["tramites"][0]["id"]
    client.post("/api/admin/docs", json={"codigo": codigo, "tramite": tid, "docs": ["Acta de nacimiento apostillada"]})
    v = client.get(f"/api/rastreo/{codigo}").json
    assert "Acta de nacimiento apostillada" not in v["pide_docs"]
    assert [d for d in v["items"][0]["docs"] if d["recibido"]][0]["nombre"] == "Acta de nacimiento apostillada"


def test_rastreo_muestra_pago_parcial_y_completo(client, monkeypatch):
    """Amarillo mientras falte dinero (con el porcentaje), verde cuando el pago está completo."""
    from werkzeug.security import generate_password_hash
    monkeypatch.setenv("TF_ADMIN_HASH", generate_password_hash("clave-del-dueno"))
    client.post("/api/admin/login", json={"usuario": "admin", "clave": "clave-del-dueno"})
    e = client.post("/api/admin/nuevo", json={"nombre": "Pedro Gómez", "contacto": "+1 809 555 7788 · pedro@correo.com",
                    "pais": "us", "servicios": [{"servicio": "creacion_cv", "precio": 4000}]}).json["expediente"]
    codigo = e["codigo"]
    # sin pagos todavía: no hay nada cobrado y falta todo
    v = client.get(f"/api/rastreo/{codigo}").json
    assert v["pago"] is None and {k: v["saldo"][k] for k in ("total", "pagado", "falta", "pct")} == {"total": 4000, "pagado": 0, "falta": 4000, "pct": 0}
    # CV: servicio digital, fuera de la regla de honorarios -> el pago inicial es la mitad
    assert v["saldo"]["mitad"] == 2000 and v["saldo"]["falta_mitad"] == 2000 and v["archivos_bloqueados"] is True
    # mitad pagada y confirmada: sigue faltando, el cliente ve el 50 %
    pid = client.post("/api/admin/pago", json={"codigo": codigo, "monto": 2000, "metodo": "Transferencia"}).json["expediente"]["pagos"][-1]["id"]
    client.post("/api/admin/pago/validar", json={"codigo": codigo, "id": pid, "accion": "confirmar"})
    v = client.get(f"/api/rastreo/{codigo}").json
    assert v["pago"] == "confirmado" and v["falta_pagar"] is True
    assert v["saldo"]["pct"] == 50 and v["saldo"]["falta"] == 2000
    # el resto: pago completo
    pid2 = client.post("/api/admin/pago", json={"codigo": codigo, "monto": 2000, "metodo": "Transferencia"}).json["expediente"]["pagos"][-1]["id"]
    client.post("/api/admin/pago/validar", json={"codigo": codigo, "id": pid2, "accion": "confirmar"})
    v = client.get(f"/api/rastreo/{codigo}").json
    assert v["falta_pagar"] is False and v["saldo"]["pct"] == 100 and v["saldo"]["falta"] == 0


def _app_catalogo_servicios():
    import app as _app
    return _app.catalogo()["servicios"]


def _preguntas_de_la_ficha(client, ruta):
    """Las preguntas escritas en la ficha (html) y las de los datos para Google (FAQPage), en el mismo orden."""
    import json as _json, html as _h, re as _re
    r = client.get(ruta).get_data(as_text=True)
    visibles = [_h.unescape(x) for x in _re.findall(r'<details class="serv-faq"[^>]*><summary>(.*?)</summary>', r)]
    bloques = [_json.loads(x) for x in _re.findall(r'<script type="application/ld\+json">(.*?)</script>', r, _re.S)]
    ld = [q["name"] for b in bloques for n in b.get("@graph", []) if n["@type"] == "FAQPage" for q in n["mainEntity"]]
    return r, visibles, ld


def test_preguntas_frecuentes_juntan_la_ficha_del_tramite_y_las_del_catalogo(client):
    """«¿Qué es…?» y las pestañas pasaron a ser preguntas frecuentes: van en el HTML y en los datos para Google."""
    import app as _app
    cat = _app.catalogo()
    r, visibles, ld = _preguntas_de_la_ficha(client, "/servicios/pasaporte-electronico-dominicano")
    assert 'id="sBloques"' not in r and 'data-bl=' not in r and 'id="sIntro"' not in r     # ya no hay tarjeta aparte ni pestañas
    base = ["¿Qué es y cuándo te lo piden?", "¿Cómo lo hacemos, estés donde estés?", "¿Cómo funciona de principio a fin?",
            "¿Qué recibes al terminar?", "¿Cuánto cuesta y cómo se paga?", "¿Dónde lo gestionamos?"]
    serv = cat["servicios"]["pasaporte_electronico"]
    assert visibles == base + [f["q"] for f in serv["faq"]]       # primero las de la ficha, luego las del catálogo
    assert ld == visibles                                           # Google ve las mismas preguntas que el cliente
    assert '<details class="serv-faq"><summary>¿Qué es y cuándo te lo piden?' in r and "<details class=\"serv-faq\" open" not in r   # todas salen cerradas
    cuerpo = r.split("<body", 1)[1]
    assert serv["intro"][:80] in cuerpo and serv["entrega"] in cuerpo and all(x[:40] in cuerpo for x in serv["como"])
    assert "Dirección General de Pasaportes (DGP)" in cuerpo
    p = _app.calculos.pago_dividido(serv, cat["config"])
    assert f"El precio total es RD$ {p['total']:,.0f}" in cuerpo and f"Pagas RD$ {p['hoy']:,.0f} hoy" in cuerpo and f"RD$ {p['resto']:,.0f} cuando tengas tu pasaporte en la mano" in cuerpo
    assert "1. Revisión de tu caso" in cuerpo and "3. Gestión en la institución: Depositamos y damos seguimiento ante: DGP." in cuerpo
    # 100 % digital: sin «cómo funciona» ni institución, y el pago no inventa una tasa del Estado
    r, visibles, ld = _preguntas_de_la_ficha(client, "/servicios/asesoria-visa-americana")
    assert "¿Cómo funciona de principio a fin?" not in visibles and "¿Dónde lo gestionamos?" not in visibles
    assert "¿Cuánto cuesta y cómo se paga?" in visibles and ld == visibles
    assert "tasa oficial" not in r.split("¿Cuánto cuesta y cómo se paga?", 1)[1].split("</details>", 1)[0]
    # «a determinar por WhatsApp»: sin «cómo funciona» ni pago (mantiene su línea de cotización), pero sí la institución
    r, visibles, ld = _preguntas_de_la_ficha(client, "/servicios/compra-segura-de-inmueble")
    assert not {"¿Cómo funciona de principio a fin?", "¿Cuánto cuesta y cómo se paga?", "¿Cómo se paga?"} & set(visibles)
    assert "¿Dónde lo gestionamos?" in visibles and ld == visibles
    assert "Jurisdicción Inmobiliaria" in r.split("¿Dónde lo gestionamos?", 1)[1].split("</details>", 1)[0]
    # si el trámite ya pregunta «¿Cuánto cuesta…?», no se repite el total: solo se explica cómo se paga
    r, visibles, ld = _preguntas_de_la_ficha(client, "/servicios/compra-de-vuelos-para-otras-personas")
    assert "¿Cuánto cuesta en total?" in visibles and "¿Cómo se paga?" in visibles and "¿Cuánto cuesta y cómo se paga?" not in visibles
    assert "El precio total es" not in r.split("¿Cómo se paga?", 1)[1].split("</details>", 1)[0]
    # todos los trámites: preguntas sin repetir, la de «qué es» primero y las mismas en la API (cambio de trámite sin recargar)
    for sid, s in cat["servicios"].items():
        preguntas = _app._faq_servicio(s, sid, cat)
        qs = [f["q"] for f in preguntas]
        assert qs[0] == "¿Qué es y cuándo te lo piden?" and len(qs) == len(set(qs)) and len(qs) >= 4 + 2, sid
        assert all(f["a"].strip() for f in preguntas), sid
    assert client.get("/api/servicio/pasaporte_electronico").json["faq"] == _app._faq_servicio(serv, "pasaporte_electronico", cat)
    # las preguntas generales de inglés y francés existen en los tres idiomas
    ui = json.loads((Path(__file__).resolve().parent.parent / "data" / "i18n.json").read_text(encoding="utf-8"))["ui"]
    for k in ("serv.faq.t", "faq.fun.q", "faq.fun.a", "faq.pag.q", "faq.pag.a", "faq.ins.q"):
        assert len(ui[k]) == 3 and all(ui[k]), k
    # al abrir una pregunta se cierran las demás (acordeón)
    js = (Path(__file__).resolve().parents[1] / "assets" / "js" / "servicio.js").read_text(encoding="utf-8")
    assert "addEventListener('toggle'" in js and "#sFaq details.serv-faq" in js and "#sFaqGen details.serv-faq" in js
    assert "{total}" in ui["faq.pag.a"][1] and "{hoy}" in ui["faq.pag.a"][2] and "{fin}" in ui["faq.pag.a"][0]


def test_servicio_trae_su_contenido_escrito_en_el_html(client):
    """Google debe leer el trámite sin ejecutar JavaScript: título, requisitos, cómo funciona y preguntas."""
    r = client.get("/servicios/apostilla-de-documentos").get_data(as_text=True)
    cuerpo = r.split("<body", 1)[1]
    assert "Apostilla de Documentos (MIREX Cancillería)" in cuerpo          # el h1, no solo el <title>
    assert "¿Cómo lo hacemos, estés donde estés?" in cuerpo and "¿Qué recibes al terminar?" in cuerpo
    assert "¿La apostilla sirve en cualquier país?" in cuerpo               # una pregunta con su respuesta
    assert "Convenio de La Haya" in cuerpo
    assert "Preguntas frecuentes sobre Apostilla de Documentos</h2>" in cuerpo   # sin la sigla entre paréntesis
    assert '<img class="serv-img" src="/assets/img/servicios/apostilla-de-documentos.jpg"' in cuerpo
    assert 'alt="Apostilla de Documentos — lo gestionamos en RD sin que viajes · TramitaFácil RD"' in cuerpo
    # datos estructurados: servicio, migas y preguntas
    import json as _json, re as _re
    bloques = [_json.loads(x) for x in _re.findall(r'<script type="application/ld\+json">(.*?)</script>', r, _re.S)]
    tipos = {t["@type"] for b in bloques for t in b.get("@graph", [])}
    assert {"Service", "BreadcrumbList", "FAQPage"} <= tipos
    servicio = next(t for b in bloques for t in b.get("@graph", []) if t["@type"] == "Service")
    assert servicio["offers"]["priceCurrency"] == "DOP" and int(servicio["offers"]["price"]) > 0
    # los requisitos son internos: no se publican en la página del trámite
    poder = client.get("/servicios/poder-notarial-especial").get_data(as_text=True)
    assert "Datos completos del apoderado en RD" not in poder.split("<body", 1)[1]
    assert "Requisitos por trámite" not in poder
    # la información va separada del precio y del formulario: cierra con el botón Cotizar
    assert 'id="sCotizar"' in poder and 'id="cForm"' not in poder and 'id="sPrecioBox"' not in poder
    # la cotización vive en su propia página (no se indexa) y un trámite inexistente vuelve al catálogo
    c = client.get("/cotizar/poder-notarial-especial")
    assert c.status_code == 200 and 'id="cForm"' in c.get_data(as_text=True) and 'id="sPrecioBox"' in c.get_data(as_text=True)
    assert "noindex" in c.headers["X-Robots-Tag"]
    assert client.get("/cotizar/no-existe").status_code == 302
    # todos los trámites tienen su contenido propio, sin textos repetidos entre ellos
    import app as _app
    servicios = _app.catalogo()["servicios"]
    assert all(x.get("intro") and len(x.get("como", [])) >= 3 and x.get("entrega") and len(x.get("faq", [])) >= 4
               for x in servicios.values())
    intros = [x["intro"] for x in servicios.values()]
    assert len(set(intros)) == len(servicios)
    respuestas = [f["a"] for x in servicios.values() for f in x["faq"]]
    assert len(set(respuestas)) == len(respuestas) and all(len(r) >= 40 for r in respuestas)
    # al cambiar de trámite sin recargar, la página pide el contenido del nuevo
    d = client.get("/api/servicio/poderes_especiales").json
    assert d["titulo"].startswith("Poderes") and d["faq"][0]["q"] == "¿Qué es y cuándo te lo piden?" and len(d["faq"]) >= 4 + 2
    assert "intro" not in d and "como" not in d and "entrega" not in d
    assert client.get("/api/servicio/no_existe").status_code == 404
    # ese contenido no viaja en data.js: engordaría cada carga del sitio
    datos = (Path(__file__).resolve().parents[1] / "assets" / "js" / "data.js").read_text(encoding="utf-8")
    assert "¿Qué es y cuándo te lo piden?" not in datos and d["faq"][0]["a"][:60] not in datos


def test_direcciones_con_palabras_y_enlaces_internos(client):
    """La dirección oficial del trámite lleva palabras; la vieja redirige, y cada ficha enlaza a sus afines."""
    r = client.get("/servicios/apostilla-de-documentos")
    assert r.status_code == 200
    cuerpo = r.get_data(as_text=True)
    assert 'rel="canonical" href="https://tramitafacilrd.com/servicios/apostilla-de-documentos"' in cuerpo
    # la dirección vieja sigue funcionando: redirección permanente a la nueva
    v = client.get("/servicio?id=apostilla_documentos")
    assert v.status_code == 301 and v.headers["Location"] == "/servicios/apostilla-de-documentos"
    assert client.get("/servicio").status_code == 301
    assert client.get("/servicios/no-existe").status_code == 301      # slug inventado → al catálogo
    # el bloque «Trámites que suelen ir con este» ya no se muestra
    assert "Trámites que suelen ir con este" not in cuerpo
    # todos los trámites tienen dirección propia y de tres a cuatro afines válidos
    import app as _app
    srv = _app.catalogo()["servicios"]
    slugs = [s["slug"] for s in srv.values()]
    assert len(set(slugs)) == len(srv) and all(s.replace("-", "").isalnum() for s in slugs)
    for sid, s_ in srv.items():
        assert 3 <= len(s_["relacionados"]) <= 4 and sid not in s_["relacionados"]
        assert all(x in srv for x in s_["relacionados"])
    # el sitemap usa las direcciones nuevas
    mapa = (Path(__file__).resolve().parents[1] / "sitemap.xml").read_text(encoding="utf-8")
    assert "/servicios/apostilla-de-documentos" in mapa and "servicio?id=" not in mapa


def test_paginas_de_confianza(client):
    """Quiénes somos, privacidad y términos: existen, se indexan y están enlazadas desde el pie."""
    for ruta, marca in (("/nosotros", "ONAPI"), ("/privacidad", "Ley 172-13"), ("/terminos", "tasas oficiales")):
        r = client.get(ruta)
        assert r.status_code == 200
        cuerpo = r.get_data(as_text=True)
        assert marca in cuerpo and f'rel="canonical" href="https://tramitafacilrd.com{ruta}"' in cuerpo
    # el pie las enlaza en todas las páginas (lo arma el JavaScript, así que se revisa el archivo)
    pie = (Path(__file__).resolve().parents[1] / "assets" / "js" / "core.js").read_text(encoding="utf-8")
    assert 'href="/nosotros"' in pie and 'href="/privacidad"' in pie and 'href="/terminos"' in pie
    mapa = (Path(__file__).resolve().parents[1] / "sitemap.xml").read_text(encoding="utf-8")
    assert "<loc>https://tramitafacilrd.com/nosotros</loc>" in mapa
    # privacidad y términos llevan noindex a propósito (páginas legales): no van en el mapa del sitio
    assert not any(f"<loc>https://tramitafacilrd.com{x}</loc>" in mapa for x in ("/privacidad", "/terminos"))


def test_paginas_por_ciudad(client):
    """Una página por ciudad de la diáspora, con contenido propio y enlaces a los trámites."""
    ciudades = {"nueva-york": "Nueva York", "madrid": "Madrid", "miami": "Miami",
                "boston": "Boston", "barcelona": "Barcelona"}
    textos = {}
    for slug, nombre in ciudades.items():
        r = client.get(f"/diaspora/{slug}")
        assert r.status_code == 200
        cuerpo = r.get_data(as_text=True)
        assert nombre in cuerpo
        assert f'rel="canonical" href="https://tramitafacilrd.com/diaspora/{slug}"' in cuerpo
        assert '<a class="ciudad-serv" href="/servicios/' in cuerpo      # enlaza trámites de verdad
        assert cuerpo.count('class="serv-faq"') == 4
        textos[slug] = cuerpo
    # contenido realmente distinto: lo de Miami habla de propiedades; lo de Madrid, de títulos
    assert "IPI" in textos["miami"] and "MESCYT" in textos["madrid"]
    assert "Department of State" in textos["nueva-york"] and "Colegio Notarial" in textos["barcelona"]
    assert client.get("/diaspora/paris").status_code == 301       # ciudad sin página → al índice de diáspora
    mapa = (Path(__file__).resolve().parents[1] / "sitemap.xml").read_text(encoding="utf-8")
    assert all(f"/diaspora/{s}</loc>" in mapa for s in ciudades)



def test_landing_promo(client):
    r = client.get("/promo")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "noindex" in html and "api/solicitud" in html and "#cotiza" in html


def test_archivos_se_desbloquean_con_el_pago_completo_o_a_mano(client, monkeypatch):
    """Bloqueados hasta que administración confirme el 50 % restante (o los libere a mano)."""
    import io
    from werkzeug.security import generate_password_hash
    monkeypatch.setenv("TF_ADMIN_HASH", generate_password_hash("clave-del-dueno"))
    client.post("/api/admin/login", json={"usuario": "admin", "clave": "clave-del-dueno"})
    e = client.post("/api/admin/nuevo", json={"nombre": "Luis Pérez", "contacto": "+1 809 555 4321 · luis@correo.com",
                    "pais": "us", "servicios": [{"servicio": "creacion_cv", "precio": 4000}]}).json["expediente"]
    codigo = e["codigo"]
    client.post("/api/admin/archivo", data={"codigo": codigo, "clase": "entrega", "archivo": (io.BytesIO(b"%PDF-1.4\n%%EOF\n"), "cv.pdf")},
                content_type="multipart/form-data")
    # el cliente declara si su recibo es del pago inicial o final
    r = client.post(f"/api/rastreo/{codigo}/comprobante", data={"dato": "4321", "monto": "2000", "metodo": "Zelle", "concepto": "inicial",
                    "archivo": (io.BytesIO(b"%PDF-1.4\n%%EOF\n"), "r.pdf")}, content_type="multipart/form-data")
    assert r.status_code == 201
    exp = next(x for x in client.get("/api/admin/expedientes").json["expedientes"] if x["codigo"] == codigo)
    assert exp["comprobantes"][0]["nota"].startswith("Pago inicial")
    client.post(f"/api/rastreo/{codigo}/comprobante", data={"dato": "4321", "monto": "100", "metodo": "Zelle", "concepto": "extra",
                "archivo": (io.BytesIO(b"%PDF-1.4\n%%EOF\n"), "e.pdf")}, content_type="multipart/form-data")
    exp = next(x for x in client.get("/api/admin/expedientes").json["expedientes"] if x["codigo"] == codigo)
    assert any(c["nota"].startswith("Pago extra") for c in exp["comprobantes"])
    # con solo el 50 % confirmado, sigue bloqueado
    pid = client.post("/api/admin/pago", json={"codigo": codigo, "monto": 2000, "metodo": "Zelle"}).json["expediente"]["pagos"][-1]["id"]
    client.post("/api/admin/pago/validar", json={"codigo": codigo, "id": pid, "accion": "confirmar"})
    assert client.get(f"/api/rastreo/{codigo}").json["archivos_bloqueados"] is True
    assert client.post(f"/api/rastreo/{codigo}/archivos", json={"dato": "4321"}).status_code == 423
    # un recibo nuevo sin revisar no debe tapar el estado: al confirmar el pago final queda sin deuda
    client.post(f"/api/rastreo/{codigo}/comprobante", data={"dato": "4321", "monto": "2000", "metodo": "Zelle", "concepto": "final",
                "archivo": (io.BytesIO(b"%PDF-1.4\n%%EOF\n"), "f.pdf")}, content_type="multipart/form-data")
    assert client.get(f"/api/rastreo/{codigo}").json["pago"] == "por_confirmar"
    # al confirmarse el resto, se desbloquea solo
    pid = client.post("/api/admin/pago", json={"codigo": codigo, "tipo": "saldo", "monto": 2000, "metodo": "Zelle"}).json["expediente"]["pagos"][-1]["id"]
    client.post("/api/admin/pago/validar", json={"codigo": codigo, "id": pid, "accion": "confirmar"})
    v = client.get(f"/api/rastreo/{codigo}").json
    assert v["archivos_bloqueados"] is False and v["falta_pagar"] is False and v["pago"] == "por_confirmar"   # el recibo viejo sigue "nuevo", pero ya no hay deuda
    assert len(client.post(f"/api/rastreo/{codigo}/archivos", json={"dato": "4321"}).json["archivos"]) == 1
    # administración puede volver a bloquear a mano
    assert client.post("/api/admin/archivos/liberar", json={"codigo": codigo, "liberar": True}).json["ok"]
    assert client.post("/api/admin/archivos/liberar", json={"codigo": codigo, "liberar": False}).json["ok"]


def test_gestor_pide_documentos_concretos_y_cliente_adjunta_en_cada_uno(client, monkeypatch):
    """Los documentos que pide el gestor salen como espacios en Rastrear; el cliente adjunta varios en cada uno."""
    import io
    from werkzeug.security import generate_password_hash
    monkeypatch.setenv("TF_ADMIN_HASH", generate_password_hash("clave-del-dueno"))
    client.post("/api/admin/login", json={"usuario": "admin", "clave": "clave-del-dueno"})
    codigo = client.post("/api/admin/nuevo", json={"nombre": "Rosa Díaz", "contacto": "+1 809 555 9876 · rosa@correo.com",
                         "pais": "us", "servicios": [{"servicio": "creacion_cv", "precio": 1650}]}).json["expediente"]["codigo"]
    r = client.post("/api/admin/docs/pedir", json={"codigo": codigo, "docs": ["Cédula", " Pasaporte ", "Cédula", "Título"]})
    assert r.json["expediente"]["docs_pedidos"] == ["Cédula", "Pasaporte", "Título"]
    v = client.get(f"/api/rastreo/{codigo}").json
    assert [d["nombre"] for d in v["docs_extra"]] == ["Cédula", "Pasaporte", "Título"] and "Cédula" in v["pide_docs"]
    pdf = b"%PDF-1.4\n%%EOF\n"
    for nombre in ("cedula-frente.pdf", "cedula-atras.pdf"):
        assert client.post(f"/api/rastreo/{codigo}/documento", data={"dato": "9876", "cual": "Cédula", "archivo": (io.BytesIO(pdf), nombre)},
                           content_type="multipart/form-data").status_code == 201
    v = client.get(f"/api/rastreo/{codigo}").json
    assert [x["nombre"] for x in v["docs_subidos"] if x["cual"] == "Cédula"] == ["cedula-frente.pdf", "cedula-atras.pdf"]
    assert next(d for d in v["docs_extra"] if d["nombre"] == "Cédula")["enviado"] is True
    assert next(d for d in v["docs_extra"] if d["nombre"] == "Pasaporte")["enviado"] is False


def test_servicios_preguntas_e_instituciones_traen_su_contenido_en_el_html(client):
    """Para Bing y Google: el listado va escrito en el HTML, no solo pintado por JavaScript."""
    h = client.get("/servicios").get_data(as_text=True)
    assert 'href="/servicios/' in h and "Residencia Dominicana para Extranjeros" in h
    assert "¿Necesito viajar a República Dominicana" in client.get("/preguntas").get_data(as_text=True)
    assert "Dirección General de Migración" in client.get("/instituciones").get_data(as_text=True)


def test_pago_inicial_cubre_la_tasa_oficial():
    """El pago inicial es la mitad del total, o las tasas oficiales si son más: nunca se adelanta dinero propio."""
    cat = calculos.cargar_catalogo()
    srv, cfg = cat["servicios"], cat["config"]
    # apostilla: la tasa (620) es menos que la mitad (1,487) -> se queda la mitad
    ap = calculos.precio(srv["apostilla_documentos"], cfg)
    assert calculos.anticipo(ap["total"], 620) == ap["total"] / 2
    # pasaporte electrónico: la tasa (6,700) es más que la mitad -> el pago inicial cubre la tasa
    pe = calculos.precio(srv["pasaporte_electronico"], cfg)
    assert pe["total"] / 2 < 6700 and calculos.anticipo(pe["total"], 6700) == 6700
    assert calculos.anticipo(1000, 5000) == 1000          # nunca más que el total
    # tasa menor que los honorarios: se paga todo menos los honorarios, y los honorarios al terminar
    # apostilla: tasa + ITBIS (1,074) sería el 36 % -> sube al 40 %
    assert calculos.anticipo(ap["total"], 620, 1838) == round(ap["total"] * 0.4, 2)
    # soltería: tasa + ITBIS (2,040) es el 58 % -> se queda así
    so = calculos.precio(srv["certificacion_solteria"], cfg)
    assert calculos.anticipo(so["total"], 1500, 1500 + 1) == so["total"] - 1501
    # pasaporte VIP: la tasa sola es el 64 % -> se cobra la tasa completa, aunque pase del 60 %
    vip = calculos.precio(srv["pasaporte_vip"], cfg)
    assert calculos.anticipo(vip["total"], vip["tax"]) == vip["tax"] > vip["total"] * 0.6
    # tasa mayor que los honorarios: hoy se paga la tasa y el ITBIS completo (antes, solo la tasa); queda el honorario
    assert calculos.anticipo(pe["total"], 6700, 2900) == pe["total"] - 2900 == 6700 + pe["itbis"]
    # hoy nunca baja de tasa + ITBIS completo (+ extras), en todo trámite con tasa y honorarios del catálogo
    for sid, sv in srv.items():
        if sv.get("digital") or sv.get("por_whatsapp"):
            continue
        pr = calculos.precio(sv, cfg)
        hoy = calculos.anticipo(pr["total"], sv["tax"], sv["fee"])
        assert hoy >= pr["total"] - sv["fee"] - 0.005 and hoy <= pr["total"], sid
    # el reparto que se muestra en la ficha: hoy + restante = total, en pesos enteros
    for sid in ("acta_nacimiento", "pasaporte_electronico", "e_ticket"):
        if sid in srv:
            d = calculos.pago_dividido(srv[sid], cfg)
            assert d["hoy"] + d["resto"] == d["total"] and d["hoy"] == int(d["hoy"]) and d["resto"] > 0
    # composición: tasas e ITBIS de un expediente con precio del catálogo y uno puesto a mano
    comp = calculos.composicion([{"servicio_id": "pasaporte_electronico", "precio": pe["final"]},
                                 {"servicio_id": None, "precio": 1180}], srv, cfg)
    assert comp["tasas"] == 6700 and comp["itbis"] == pe["itbis"] + 180 and comp["honorarios"] == 2900 + 1000
    # un precio viejo, sin ITBIS, no suma ITBIS
    viejo = calculos.composicion([{"servicio_id": "apostilla_documentos", "precio": 2458}], srv, cfg)
    assert viejo == {"tasas": 620, "itbis": 0, "honorarios": 1838, "inicial": 983.2}   # 620 sería el 25 % -> 40 % de 2,458
    # servicios digitales (web, CV, Turnitin): fuera de la regla -> la mitad
    web = calculos.precio(srv["pagina_web_basico"], cfg)
    assert calculos.composicion([{"servicio_id": "pagina_web_basico", "precio": web["total"]}], srv, cfg)["inicial"] == web["total"] / 2


# ------------------------------------------------ seguimiento: cotizaciones sin cerrar y trámites atrasados
def _config_correo(client, monkeypatch, tmp_path):
    import avisos
    from werkzeug.security import generate_password_hash
    enviados = []
    monkeypatch.setattr(avisos, "_smtp_enviar", lambda msg: enviados.append(msg))
    for k, v in {"SMTP_HOST": "smtp.prueba", "SMTP_USER": "info@tramitafacilrd.com", "TF_CORREO_SINCRONO": "1",
                 "TF_ARCHIVOS": str(tmp_path / "archivos"), "TF_ADMIN_HASH": generate_password_hash("clave-del-dueno")}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("NOTIFY_TO", raising=False)
    assert client.post("/api/admin/login", json={"usuario": "admin", "clave": "clave-del-dueno"}).json["ok"]
    return enviados


def _envejecer(codigo, dias):
    """Hace que la solicitud tenga `dias` días de antigüedad."""
    import sqlite3
    from datetime import datetime, timedelta, timezone
    import app as app_module
    con = sqlite3.connect(app_module.DB_PATH)
    con.execute("UPDATE solicitudes SET creado=? WHERE codigo=?", ((datetime.now(timezone.utc) - timedelta(days=dias)).isoformat(timespec="seconds"), codigo))
    con.commit()
    con.close()


def _solicitud(client, nombre="Ana Rodríguez", correo="ana@correo.com", servicio="apostilla_documentos"):
    r = client.post("/api/solicitud", json={"nombre": nombre, "contacto": f"+1 809 555 1234 · {correo}", "pais": "us", "servicio": servicio, "acepta": True})
    return r.json["codigo"]


def _exp(client, codigo):
    return next(e for e in client.get("/api/admin/expedientes").json["expedientes"] if e["codigo"] == codigo)


def test_cotizacion_sin_cerrar_etapas_recordatorios_y_archivo(client, monkeypatch, tmp_path):
    import app as app_module
    enviados = _config_correo(client, monkeypatch, tmp_path)
    codigo = _solicitud(client)
    enviados.clear()
    assert _exp(client, codigo)["cot_etapa"] == "nueva"                       # recién llegó: todavía nada que hacer
    _envejecer(codigo, 3)
    e = _exp(client, codigo)
    assert e["cot_etapa"] == "recordar" and e["cot_dias"] == 3 and e["cot_tipo"] == "cot_2"
    # vista previa: no envía nada
    v = client.post("/api/admin/recordatorio", json={"codigo": codigo, "tipo": "cot", "accion": "vista"}).json
    assert v["ok"] and v["para"] == "ana@correo.com" and "RD$" in v["texto"] and codigo in v["whatsapp"] and enviados == []
    # envío manual: sale un correo y queda anotado
    r = client.post("/api/admin/recordatorio", json={"codigo": codigo, "tipo": "cot", "accion": "enviar"}).json
    assert r["ok"] and len(enviados) == 1 and enviados[0]["To"] == "ana@correo.com"
    assert [x["tipo"] for x in r["expediente"]["recordatorios"]] == ["cot_2"]
    # a los 8 días: cliente frío, y el recordatorio que toca es otro
    _envejecer(codigo, 8)
    assert _exp(client, codigo)["cot_etapa"] == "frio" and _exp(client, codigo)["cot_tipo"] == "cot_7"
    # pasados 15 días sin señales: se archiva sola (no se borra) y se puede reabrir
    _envejecer(codigo, 16)
    e = _exp(client, codigo)
    assert e["sin_respuesta"] and e["cot_etapa"] == "archivada"
    r = client.post("/api/admin/sin-respuesta", json={"codigo": codigo, "valor": False}).json["expediente"]
    assert not r["sin_respuesta"] and r["cot_etapa"] == "nueva" and r["recordatorios"] == []


def test_cotizacion_con_pago_o_avance_no_se_persigue(client, monkeypatch, tmp_path):
    enviados = _config_correo(client, monkeypatch, tmp_path)
    pago = _solicitud(client, "Luis Pérez", "luis@correo.com")
    avance = _solicitud(client, "Marta Díaz", "marta@correo.com")
    client.post("/api/admin/pago", json={"codigo": pago, "monto": 1000, "metodo": "Transferencia"})
    r = client.get(f"/api/admin/expedientes").json["expedientes"]
    t = next(e for e in r if e["codigo"] == avance)["tramites"][0]["id"]
    client.post("/api/admin/estado", json={"codigo": avance, "tramite": t, "paso": 2, "detalle": "Documentos verificados"})
    for c in (pago, avance):
        _envejecer(c, 20)
    assert _exp(client, pago)["cot_etapa"] is None and not _exp(client, pago)["sin_respuesta"]
    assert _exp(client, avance)["cot_etapa"] is None and not _exp(client, avance)["sin_respuesta"]


def test_recordatorios_automaticos_apagados_por_defecto_y_sin_duplicados(client, monkeypatch, tmp_path):
    import app as app_module
    enviados = _config_correo(client, monkeypatch, tmp_path)
    codigo = _solicitud(client)
    _envejecer(codigo, 3)
    enviados.clear()
    client.get("/api/admin/expedientes")
    assert enviados == []                                                     # apagado: no se manda nada solo
    assert client.post("/api/admin/recordatorios-auto", json={"valor": True}).json["recordatorios_auto"] is True
    client.get("/api/admin/expedientes")
    client.get("/api/admin/expedientes")
    assert len(enviados) == 1 and enviados[0]["To"] == "ana@correo.com"        # se manda una sola vez
    _envejecer(codigo, 8)
    client.get("/api/admin/expedientes")
    client.get("/api/admin/expedientes")
    assert len(enviados) == 2                                                  # el segundo recordatorio, también una vez


def test_tramite_atrasado_fecha_aviso_al_cliente_y_alerta_interna(client, monkeypatch, tmp_path):
    from datetime import timedelta
    import app as app_module
    enviados = _config_correo(client, monkeypatch, tmp_path)
    codigo = _solicitud(client)
    tid = _exp(client, codigo)["tramites"][0]["id"]
    ayer = (app_module.hoy_rd() - timedelta(days=2)).isoformat()
    r = client.post("/api/admin/entrega", json={"codigo": codigo, "tramite": tid, "fecha": ayer, "motivo": "La institución está tardando"})
    t = r.json["expediente"]["tramites"][0]
    assert t["atraso_dias"] == 2 and t["motivo_atraso"] == "La institución está tardando"
    # alerta interna: una sola vez
    n0 = len(client.get("/api/admin/avisos").json["avisos"])
    client.get("/api/admin/expedientes"); client.get("/api/admin/expedientes")
    av = [a for a in client.get("/api/admin/avisos").json["avisos"] if a["titulo"] == "Trámite atrasado"]
    assert len(av) == 1
    # con la fecha todavía vencida no se puede avisar de una «nueva fecha»
    assert client.post("/api/admin/recordatorio", json={"codigo": codigo, "tipo": "atraso", "tramite": tid, "accion": "vista"}).status_code == 400
    # correo al cliente con la nueva fecha
    nueva = (app_module.hoy_rd() + timedelta(days=5)).isoformat()
    client.post("/api/admin/entrega", json={"codigo": codigo, "tramite": tid, "fecha": nueva, "motivo": "La institución está tardando"})
    enviados.clear()
    v = client.post("/api/admin/recordatorio", json={"codigo": codigo, "tipo": "atraso", "tramite": tid, "accion": "vista"}).json
    assert "La institución está tardando" in v["texto"] and str(app_module._fecha_iso(nueva).year) in v["texto"]
    assert "La institución está tardando" in v["whatsapp"] and "Nueva fecha estimada" in v["whatsapp"]   # WhatsApp lleva lo mismo que el correo
    assert client.post("/api/admin/recordatorio", json={"codigo": codigo, "tipo": "atraso", "tramite": tid, "accion": "enviar"}).json["ok"]
    assert len(enviados) == 1 and "Nueva fecha estimada" in enviados[0]["Subject"]
    # ya no está atrasado; y un trámite listo nunca cuenta como atrasado
    assert _exp(client, codigo)["tramites"][0]["atraso_dias"] == 0
    client.post("/api/admin/entrega", json={"codigo": codigo, "tramite": tid, "fecha": ayer})
    client.post("/api/admin/estado", json={"codigo": codigo, "tramite": tid, "paso": 4, "detalle": "Listo"})
    assert _exp(client, codigo)["tramites"][0]["atraso_dias"] == 0
    assert client.post("/api/admin/entrega", json={"codigo": codigo, "tramite": tid, "fecha": "no-es-fecha"}).status_code == 400


def test_fecha_sugerida_al_entrar_a_la_institucion_y_solo_con_tiempo_oficial(client, monkeypatch, tmp_path):
    import app as app_module
    _config_correo(client, monkeypatch, tmp_path)
    a = _solicitud(client, servicio="apostilla_documentos")        # MIREX publica 3 días laborables
    b = _solicitud(client, "Pedro Gómez", "pedro@correo.com", servicio="traduccion_documentos")   # sin tiempo oficial publicado
    for codigo in (a, b):
        tid = _exp(client, codigo)["tramites"][0]["id"]
        client.post("/api/admin/estado", json={"codigo": codigo, "tramite": tid, "paso": 3, "detalle": "Depositado en la institución"})
    f = _exp(client, a)["tramites"][0]["entrega_prometida"]
    assert f and app_module._fecha_iso(f) > app_module.hoy_rd() and app_module._fecha_iso(f).weekday() < 5
    assert _exp(client, b)["tramites"][0]["entrega_prometida"] is None


def test_sumar_habiles_salta_fines_de_semana():
    import app as app_module
    from datetime import date
    assert app_module.sumar_habiles(date(2026, 11, 26), 3) == date(2026, 12, 1)   # jueves + 3 laborables = martes
    assert app_module.sumar_habiles(date(2026, 11, 26), 0) == date(2026, 11, 26)


# ------------------------------------------------ varios trámites con un solo código (desde la página)
def _pedir(client, servicios, **extra):
    return client.post("/api/solicitud", json={"nombre": "Ana Rodríguez", "whatsapp": "+1 809 555 1234", "email": "ana@correo.com",
                                               "pais": "us", "servicios": servicios, "acepta": True, **extra})


def _tramites_de(codigo):
    import sqlite3
    import app as app_module
    con = sqlite3.connect(app_module.DB_PATH)
    filas = con.execute("SELECT servicio_id, precio FROM tramites WHERE codigo=? ORDER BY id", (codigo,)).fetchall()
    con.close()
    return filas


def test_solicitud_con_varios_tramites_un_solo_codigo(client):
    r = _pedir(client, ["certificacion_solteria", "apostilla_documentos"])
    assert r.status_code == 201
    assert "Soltería" in r.json["servicio"] and "Apostilla" in r.json["servicio"]
    assert _tramites_de(r.json["codigo"]) == [("certificacion_solteria", 3500), ("apostilla_documentos", 2900)]


def test_varios_tramites_express_y_courier_se_cobran_una_sola_vez(client):
    import sqlite3
    import app as app_module
    codigo = _pedir(client, ["certificacion_solteria", "apostilla_documentos"], express=True, envio=True).json["codigo"]
    precios = [p for _, p in _tramites_de(codigo)]
    con = sqlite3.connect(app_module.DB_PATH)
    total_est = con.execute("SELECT total_estimado FROM solicitudes WHERE codigo=?", (codigo,)).fetchone()[0]
    con.close()
    assert precios == [3500 + 1750 + 600, 2900]          # el cargo extra va en el primero, una sola vez
    assert total_est == sum(precios) == 3500 + 2900 + 1750 + 600


def test_varios_tramites_limites_y_nota_de_apostilla(client):
    import sqlite3
    import app as app_module
    assert _pedir(client, ["certificacion_solteria", "no_existe"]).status_code == 400          # trámite que no existe
    muchos = ["certificacion_solteria", "apostilla_documentos", "cert_cedula_legales", "cert_cedula_bancos", "cert_cedula_vip",
              "cert_cedula_pasaportes", "cert_cedula_otras"]
    assert _pedir(client, muchos).status_code == 400                                          # más de 6
    assert _pedir(client, ["apostilla_documentos"] * 7).status_code == 400                    # más de 6 personas en un trámite
    c = _pedir(client, ["certificacion_solteria", "apostilla_documentos"]).json["codigo"]
    con = sqlite3.connect(app_module.DB_PATH)
    msg = con.execute("SELECT mensaje FROM solicitudes WHERE codigo=?", (c,)).fetchone()[0]
    con.close()
    assert "apostilla va sobre el documento" in msg and "Soltería" in msg                     # nota para quien tramita


def test_formulario_viejo_con_un_solo_servicio_sigue_funcionando(client):
    r = client.post("/api/solicitud", json={"nombre": "Luis Pérez", "whatsapp": "+1 809 555 9999", "email": "luis@correo.com",
                                            "pais": "us", "servicio": "apostilla_documentos", "acepta": True})
    assert r.status_code == 201 and _tramites_de(r.json["codigo"]) == [("apostilla_documentos", 2900)]


def test_varias_personas_en_el_mismo_tramite_un_solo_codigo(client):
    import sqlite3
    import app as app_module
    r = _pedir(client, ["certificacion_solteria"] * 3 + ["apostilla_documentos"] * 3, express=True, envio=True)
    assert r.status_code == 201
    codigo = r.json["codigo"]
    assert "×3" in r.json["servicio"]
    filas = _tramites_de(codigo)
    assert [f[0] for f in filas] == ["certificacion_solteria"] * 3 + ["apostilla_documentos"] * 3   # cada persona, su trámite
    assert [f[1] for f in filas] == [3500 + 1750 + 600, 3500, 3500, 2900, 2900, 2900]               # Express y courier, una vez
    con = sqlite3.connect(app_module.DB_PATH)
    titulos = [x[0] for x in con.execute("SELECT titulo FROM tramites WHERE codigo=? ORDER BY id", (codigo,))]
    total = con.execute("SELECT total_estimado FROM solicitudes WHERE codigo=?", (codigo,)).fetchone()[0]
    con.close()
    assert titulos[0].endswith("persona 1 de 3") and titulos[2].endswith("persona 3 de 3")
    assert total == 3 * 3500 + 3 * 2900 + 1750 + 600
    muchas = ["certificacion_solteria"] * 6 + ["apostilla_documentos"] * 6 + ["cert_cedula_vip"]
    assert _pedir(client, muchas).status_code == 400                                              # más de 12 en total


def test_solicitud_sin_whatsapp_ni_correo_queda_provisional(client):
    """Si el cliente no tiene WhatsApp o correo, se guarda un dato provisional para completarlo luego en el panel."""
    base = {"nombre": "Juan García", "pais": "us", "servicio": "apostilla_documentos", "acepta": True}
    # sin las marcas, sigue siendo obligatorio
    assert client.post("/api/solicitud", json={**base, "whatsapp": "", "email": ""}).status_code == 400
    r = client.post("/api/solicitud", json={**base, "whatsapp": "", "email": "", "sin_whatsapp": True, "sin_correo": True})
    assert r.status_code == 201 and r.get_json()["codigo"]
    import app as _app, avisos as _av
    import sqlite3 as _sq
    con = _sq.connect(_app.DB_PATH); con.row_factory = _sq.Row
    fila = con.execute("SELECT contacto, mensaje FROM solicitudes WHERE codigo=?", (r.get_json()["codigo"],)).fetchone()
    con.close()
    assert "SIN-WHATSAPP" in fila["contacto"] and f"sincorreo.{r.get_json()['codigo'].lower()}@gmail.com" in fila["contacto"]
    assert "SIN WHATSAPP" in fila["mensaje"] and "SIN CORREO" in fila["mensaje"]
    assert not _av.valido(_av.correo_de(fila["contacto"]))   # nunca se le envían correos al provisional
    # solo sin correo, con WhatsApp real
    r2 = client.post("/api/solicitud", json={**base, "whatsapp": "+18492530053", "email": "", "sin_correo": True})
    assert r2.status_code == 201


def test_cotizacion_en_pdf(client):
    """La cotización formal sale en PDF, con los trámites, lo que incluyen y el total; rechaza lo inválido."""
    r = client.get("/cotizacion.pdf?servicios=acta_nacimiento,apostilla_documentos,apostilla_documentos&express=1&moneda=USD&nombre=Juan%20Garc%C3%ADa")   # el nombre ya no se usa: no debe salir
    assert r.status_code == 200 and r.mimetype == "application/pdf" and r.data.startswith(b"%PDF-1.4") and b"%%EOF" in r.data[-20:]
    PdfReader = pytest.importorskip("pypdf").PdfReader
    import io as _io
    texto = " ".join(p.extract_text() for p in PdfReader(_io.BytesIO(r.data)).pages)
    assert "COTIZACIÓN" in texto and "Juan" not in texto and "LO QUE INCLUYE TU COTIZACIÓN" in texto
    assert "Hora de emisión" in texto and "Válida hasta" in texto and "SERVICIOS COTIZADOS" in texto
    assert "Apostilla de Documentos" in texto and "TOTAL ESTIMADO" in texto and "Servicio Express" in texto
    assert client.get("/cotizacion.pdf?servicios=no_existe").status_code == 400
    assert client.get("/cotizacion.pdf").status_code == 400


def _texto_pdf(data):
    PdfReader = pytest.importorskip("pypdf").PdfReader
    import io as _io
    import re as _re
    return _re.sub(r"\s+", " ", " ".join(p.extract_text() for p in PdfReader(_io.BytesIO(data)).pages))


def test_cotizacion_pdf_solo_con_el_total_de_cada_tramite(client):
    """La cotización al cliente trae el total de cada trámite: lo que cuesta cada parte (tasa, honorarios, ITBIS) queda en el panel."""
    cfg = CAT["config"]
    ids = ("acta_nacimiento", "apostilla_documentos")
    r = client.get("/cotizacion.pdf?servicios=" + ",".join(ids) + "&express=1")
    assert r.status_code == 200
    texto = _texto_pdf(r.data)
    total = 0
    for sid in ids:
        s = CAT["servicios"][sid]
        p = calculos.precio(s, cfg)
        assert f"RD$ {p['final']:,.0f}" in texto            # su total, con todo incluido
        for parte in (s["tax"], s["fee"], p["itbis"]):       # y ninguna de sus partes por separado
            assert f"RD$ {parte:,.0f}" not in texto, (sid, parte)
        total += p["final"]
    extra = cfg["express_fee"]
    assert f"RD$ {total + extra:,.0f}" in texto and "Servicio Express" in texto   # total = trámites + Express
    for palabra in ("Subtotal", "Tasa oficial RD$", "honorarios RD$"):
        assert palabra not in texto, palabra
    import re as _re
    assert not _re.search(r"ITBIS[^.\n]{0,25}RD\$", texto)   # el ITBIS se dice como incluido, pero no se desglosa con monto
    assert "ITBIS e impuestos externos relacionados con" in texto or "el ITBIS y los impuestos externos" in texto


def test_cotizacion_pdf_con_varios_tramites_une_lo_que_incluyen(client):
    """Con 2 trámites, lo que incluyen sale en una sola información: lo común, una sola vez; el pago de tasas, en una sola línea."""
    texto = _texto_pdf(client.get("/cotizacion.pdf?servicios=acta_nacimiento,apostilla_documentos").data)
    assert "LO QUE INCLUYE TU COTIZACIÓN" in texto and "En todos tus trámites" in texto
    assert "Pago de las tasas de la JCE y del MIREX, más los honorarios de TramitaFácil, el ITBIS y los impuestos externos relacionados con los trámites" in texto
    assert "Pago de la tasa de la JCE" not in texto and "Pago de la tasa del MIREX" not in texto
    # el acompañamiento (asesor + avisos por WhatsApp) es una sola línea y sale una sola vez
    assert texto.count("Un asesor de TramitaFácil RD te acompaña y te avisa por WhatsApp en cada paso") == 1
    for suelta in ("Un asesor dedicado a tu caso", "Asesoría para tus futuros trámites", "Te avisamos por WhatsApp en cada paso,"):
        assert suelta not in texto, suelta
    assert "Solicitud y retiro del acta en la oficialía" in texto and "Depósito en Cancillería y retiro de la apostilla" in texto   # lo propio de cada uno sigue ahí
    # el envío del documento y la entrega a un familiar en RD están incluidos, una sola vez; el courier no se promete dentro del precio
    assert texto.count("Te enviamos el documento en PDF o escaneado y, si lo pides, lo entregamos a un familiar en RD (incluido en el precio)") == 1
    assert "courier" not in texto.lower()
    # cada trámite regala su extra, y el PDF lo dice con el trámite al que pertenece
    assert "Extras gratis con estos trámites" in texto and "Trámite 1:" in texto and "Trámite 2:" in texto
    # un solo trámite conserva su detalle de siempre
    uno = _texto_pdf(client.get("/cotizacion.pdf?servicios=apostilla_documentos").data)
    assert "Extra gratis con este trámite" in uno and "Revisión de que tu documento esté listo para el país donde lo usarás" in uno
    assert "DETALLE DE LO QUE INCLUYE EL TRÁMITE" in uno and "QUÉ INCLUYE" in uno and "Pago de la tasa del MIREX, honorarios de TramitaFácil, ITBIS e impuestos externos relacionados con el trámite" in uno and "ITBIS RD$" not in uno


def test_la_pagina_de_cotizar_no_muestra_el_desglose_ni_la_tarjeta_de_hacerlo_por_tu_cuenta(client):
    slug = CAT["servicios"]["apostilla_documentos"]["slug"]
    html = client.get(f"/cotizar/{slug}").get_data(as_text=True)
    for ya_no in ("cmpSolo", "pTaxRow", "pFeeRow", "pItbisRow"):
        assert ya_no not in html, ya_no
    assert 'id="cmpCon"' in html and "opSolo" not in html and "Hazlo por tu cuenta" not in html   # queda el total con nosotros; la tarjeta «por tu cuenta» ya no está
    js = (Path(__file__).resolve().parents[1] / "assets/js/cotizar.js").read_text(encoding="utf-8")
    assert "cmpSolo" not in js and "pTax" not in js and "pItbis" not in js and "incluyeVariosHtml" in js


def test_se_puede_cambiar_el_tramite_o_empezar_de_cero_desde_la_cotizacion_y_la_calculadora(client):
    """Si el cliente se equivocó de trámite: «Cambiar trámite» (cotizar y calculadora), quitar el último y elegir otro desde cero."""
    raiz = Path(__file__).resolve().parents[1]
    slug = CAT["servicios"]["apostilla_documentos"]["slug"]
    html = client.get(f"/cotizar/{slug}").get_data(as_text=True)
    for pieza in ('id="sCambiar"', 'id="sFormas"', 'id="sResto"', 'id="sVacio"', 'id="sPickerT"'):
        assert pieza in html, pieza
    js = (raiz / "assets/js/cotizar.js").read_text(encoding="utf-8")
    for funcion in ("function cambiar(", "function abrirPicker(", "function vistaVacia(", "data-cambiar", "data-quitar"):
        assert funcion in js, funcion
    cal = (raiz / "assets/js/cotizador.js").read_text(encoding="utf-8")
    assert "data-cambiar" in cal and "cambiando" in cal and "cesta-cambiar" in (raiz / "assets/css/styles.css").read_text(encoding="utf-8")
    ui = json.loads((raiz / "data/i18n.json").read_text(encoding="utf-8"))["ui"]
    for clave in ("cart.cambiar", "cart.cambiarpor", "cart.cambiaritem", "cart.eligeNuevo", "cart.vacioCot", "cart.eligeArriba"):
        assert clave in ui and all(ui[clave]), clave   # español, inglés y francés


def test_la_api_publica_de_cotizar_solo_da_el_total(client):
    r = client.post("/api/cotizar", json={"servicio": "apostilla_documentos", "moneda": "DOP"}).json
    assert r["total"] == 2900
    for parte in ("tasas_oficiales", "honorarios", "itbis"):
        assert parte not in r


def test_cada_tramite_recibe_enlaces_escritos_en_el_html(client):
    """Google descubre y valora mejor lo que se enlaza desde varias páginas, y el menú lo dibuja el JavaScript: cada ficha trae
    escritos en su HTML de 3 a 6 enlaces a otros trámites, y todo trámite visible recibe al menos 3 de ellos."""
    import collections
    import re as _re
    visibles = {k: v for k, v in CAT["servicios"].items() if v.get("slug") and not v.get("oculto")}
    entrantes = collections.Counter()
    for sid, serv in visibles.items():
        html = client.get(f"/servicios/{serv['slug']}").get_data(as_text=True)
        assert 'id="sRel"' not in html and "Trámites relacionados" not in html      # ya no hay tarjeta aparte
        bloque = html.split('id="catGrid">')[1].split("</ul>")[0]                 # los enlaces viven dentro de «Otros servicios"
        enlaces = _re.findall(r'href="(/servicios/[^"]+)"', bloque)
        assert 3 <= len(set(enlaces)) <= 6 and f"/servicios/{serv['slug']}" not in enlaces, sid
        entrantes.update(set(enlaces))
    assert [k for k, v in visibles.items() if entrantes[f"/servicios/{v['slug']}"] < 3] == []
    # los de abogado traen además el enlace a la página de abogados; los demás, no
    con = next(v for v in visibles.values() if calculos.con_abogado(v))
    sin = next(v for v in visibles.values() if not calculos.con_abogado(v))
    assert 'href="/abogados">Mira cómo trabajamos' in client.get(f"/servicios/{con['slug']}").get_data(as_text=True)
    assert 'href="/abogados">Mira cómo trabajamos' not in client.get(f"/servicios/{sin['slug']}").get_data(as_text=True)
    # las guías van en su propia tarjeta, debajo de «Otros servicios»; la API (cambio de trámite sin recargar) manda el mismo bloque
    import app as _app
    sid = next(k for k in visibles if _app._guias_del_servicio(k))
    pagina = client.get(f"/servicios/{visibles[sid]['slug']}").get_data(as_text=True)
    guias = client.get(f"/api/servicio/{sid}").get_json()["guias"]
    assert "Guías que lo explican" in guias and guias in pagina and "()" not in guias     # sin paréntesis vacíos al quitar precios
    assert all(_app._portada_guia(g).startswith("/assets/img/guias/mini/") for g in _app.GUIAS)     # todas con la misma miniatura
    assert guias.count('class="g-foto"') == len(_app._guias_del_servicio(sid))
    assert "<span>" not in guias                                                        # solo el título de cada guía, sin descripción
    assert pagina.index('id="catGrid"') < pagina.index("Guías que lo explican")          # después de «Otros servicios»
    assert 'id="sGuias" class="mt-6" hidden' not in pagina
    assert all("()" not in _app._descripcion_guia(g) for g in _app.GUIAS)                    # ninguna guía deja paréntesis vacíos
    # sin guías ni abogado, la tarjeta queda oculta
    sin_guias = next(k for k, v in visibles.items() if not _app._guias_del_servicio(k) and not calculos.con_abogado(v))
    assert 'id="sGuias" class="mt-6" hidden>' in client.get(f"/servicios/{visibles[sin_guias]['slug']}").get_data(as_text=True)


def test_un_tramite_oculto_no_se_enlaza_como_relacionado():
    import app as app_module
    cat = app_module.catalogo_publico()
    sid = next(iter(cat["servicios"]))
    rel = [k for k, _ in app_module._relacionados_servicio(sid, cat)]
    oculto = rel[0]
    recortado = {**cat, "servicios": {k: v for k, v in cat["servicios"].items() if k != oculto}}
    assert oculto not in [k for k, _ in app_module._relacionados_servicio(sid, recortado)]


def test_el_html_trae_los_enlaces_principales_aunque_no_corra_el_javascript(client):
    """El pie lo reemplaza el JavaScript, pero el HTML ya enlaza a servicios, abogados, guías, directorio, etc."""
    for ruta in ("/", "/servicios/acta-de-nacimiento", "/guias/pasaporte-dominicano", "/abogados", "/nosotros",
                 "/directorio/registro-de-guion-cinematografico-y-documental-largometraje", "/cotizar/acta-de-nacimiento"):
        html = client.get(ruta).get_data(as_text=True)
        pie = html.split('id="tf-footer"')[1].split("</nav>")[0]
        for destino in ("/servicios", "/abogados", "/guias", "/directorio", "/casos", "/nosotros"):
            assert f'href="{destino}"' in pie, (ruta, destino)
    en = client.get("/en/dominican-birth-certificate").get_data(as_text=True).split('id="tf-footer"')[1].split("</nav>")[0]
    assert ">Lawyers<" in en and ">Services<" in en
    assert "tf-pie-sk" not in client.get("/admin").get_data(as_text=True)
    # las páginas en inglés también se enlazan desde el HTML (el cambio de idioma lo hace el JavaScript)
    inicio = client.get("/").get_data(as_text=True)
    for ruta in ("/en/dominican-birth-certificate", "/en/dominican-documents-apostille-service", "/en/dominican-power-of-attorney"):
        assert f'href="{ruta}"' in inicio and client.get(ruta).status_code == 200, ruta


def test_toda_ficha_comparte_una_imagen_que_existe(client):
    """El og:image de cada trámite (WhatsApp, Facebook, Google) tiene que abrir: foto fija en assets o tarjeta /og/…"""
    import re as _re
    for sid, serv in CAT["servicios"].items():
        if serv.get("oculto") or not serv.get("slug"):
            continue
        html = client.get(f"/servicios/{serv['slug']}").get_data(as_text=True)
        url = _re.search(r'property="og:image" content="([^"]+)"', html).group(1)
        ruta = url.replace("https://tramitafacilrd.com", "")
        if ruta.startswith("/og/"):
            r = client.get(ruta)
            assert r.status_code == 200 and r.content_type == "image/jpeg", (sid, ruta)
        else:
            assert (Path(__file__).resolve().parents[1] / ruta.lstrip("/")).exists(), (sid, ruta)


def test_vista_previa_al_compartir_cotizacion(client):
    """El enlace de cotización (el que se manda por WhatsApp) trae la foto del trámite, no la imagen genérica."""
    cat = CAT
    sid, serv = next((k, v) for k, v in cat["servicios"].items() if v.get("slug") and v["slug"] == "visa-americana-ds160")
    r = client.get(f"/cotizar/{serv['slug']}?moneda=USD&src=cotizacion")
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert f'/servicio-{serv["slug"]}.jpg' in html.split('property="og:image"')[1][:160]   # la tarjeta propia del trámite
    assert serv["title"] in html.split('property="og:title"')[1][:200]
    assert r.headers.get("X-Robots-Tag", "").startswith("noindex")   # sigue sin salir en Google
    # varios trámites en el enlace: la vista previa usa el primero
    otros = [k for k, v in cat["servicios"].items() if k != sid][:1]
    r2 = client.get(f"/?cesta={sid},{otros[0]}")
    h2 = r2.get_data(as_text=True)
    assert f'/servicio-{serv["slug"]}.jpg' in h2.split('property="og:image"')[1][:160]
    assert "twitter:image" in h2


# ------------------------------------------------ trámites legales con abogado: precio «a determinar por WhatsApp»
def _por_whatsapp():
    return {k: v for k, v in CAT["servicios"].items() if v.get("por_whatsapp")}


def test_tramites_legales_con_abogado_en_el_catalogo():
    por_wa = _por_whatsapp()
    legales = {k: v for k, v in por_wa.items() if v["category"] == "legal_abogado"}
    assert len(legales) == 29
    assert CAT["categorias"]["legal_abogado"]["label"] == "Legal con abogado"
    for sid, s in por_wa.items():
        assert s["tax"] == 0 and s["fee"] == 0, sid   # sin precio publicado
        # nunca prometen resultados ni precios
        texto = " ".join([s["desc"], s["intro"], s["entrega"], *s["como"], *(f["a"] for f in s["faq"])]).lower()
        texto = texto.replace("se puede garantizar al 100 %", "")      # aviso honesto: el vehículo usado no se garantiza
        if sid == "vehiculo_seguro_rd":
            texto = texto.replace("rd$2,100", "")                      # precio ya publicado del reporte Carfax, aparte del paquete
        assert not any(x in texto for x in ("te garantizamos", "garantizado", "100 %", "sin falta", "rd$")), sid
    # en los legales es un abogado aliado quien lleva el caso
    for sid, s in legales.items():
        assert any("abogado" in x.lower() for x in s["como"]), sid
    # los que no tienen «a determinar por WhatsApp» no se tocan: todos siguen con precio
    assert all(s["tax"] + s["fee"] > 0 for k, s in CAT["servicios"].items() if k not in por_wa)


GESTORIA_POR_WHATSAPP = ["antecedentes_penales", "acta_matrimonio", "acta_defuncion", "acta_divorcio",
                         "declaracion_tardia_nacimiento", "menaje_casa_retorno", "vehiculo_retorno",
                         "revalida_titulo_exterior", "licencia_construccion_mived",
                         "correccion_datos_seguridad_social", "traslado_restos_mirex", "inversion_extranjera_prodominicana",
                         "matricula_registro_mercantil", "rotulo_emblema_lema_onapi", "diploma_bachiller_minerd",
                         "reclamacion_proconsumidor", "pension_sobrevivencia_dgjp", "pension_antiguedad_dgjp"]

# paquetes de gestoría que se cotizan por WhatsApp pero muestran «rango estimado, a confirmar» (no es un precio firme)
PAQUETES_CON_RANGO = ["vehiculo_seguro_rd", "empresa_diaspora_cumplimiento_mensual"]


def test_tramites_de_gestoria_a_determinar_por_whatsapp(client):
    """Antecedentes penales, actas y retorno definitivo: sin precio publicado, pero sin el aviso de «abogado aliado»."""
    from calculos import con_abogado
    assert len(_por_whatsapp()) == 29 + len(GESTORIA_POR_WHATSAPP) + len(PAQUETES_CON_RANGO)
    assert CAT["instituciones"]["dga"]["sigla"] == "DGA"
    for sid in GESTORIA_POR_WHATSAPP:
        s = CAT["servicios"][sid]
        assert s["por_whatsapp"] and s["category"] != "legal_abogado" and not con_abogado(s), sid
        # la calculadora, el PDF y la página de cotizar lo rechazan con un mensaje que no habla de abogados
        r = client.post("/api/cotizar", json={"servicio": sid, "moneda": "DOP"})
        assert r.status_code == 400 and "WhatsApp" in r.json["error"] and "abogado" not in r.json["error"], sid
        assert client.get(f"/cotizacion.pdf?servicios={sid}").status_code == 400
        c = client.get(f"/cotizar/{s['slug']}")
        assert c.status_code == 302 and c.headers["Location"] == f"/servicios/{s['slug']}"
        # la ficha existe, sin precio en los datos para Google, con su imagen y sin decir «abogado aliado» en ella
        import json as _json, re as _re
        html = client.get(f"/servicios/{s['slug']}").get_data(as_text=True)
        assert 'id="sPrecioWa"' in html and "cotización por WhatsApp" in html and "con abogado aliado, por WhatsApp" not in html, sid
        bloques = [_json.loads(x) for x in _re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, _re.S)]
        servicio = next(t for b in bloques for t in b.get("@graph", []) if t["@type"] == "Service")
        assert "offers" not in servicio, sid
    # los paquetes con «rango estimado»: sin abogado, sin precio firme y con el aviso de que se confirma por WhatsApp
    for sid in PAQUETES_CON_RANGO:
        s = CAT["servicios"][sid]
        assert s["por_whatsapp"] and s["category"] != "legal_abogado" and not con_abogado(s), sid
        r = client.post("/api/cotizar", json={"servicio": sid, "moneda": "DOP"})
        assert r.status_code == 400 and "WhatsApp" in r.json["error"] and "abogado" not in r.json["error"], sid
        html = client.get(f"/servicios/{s['slug']}").get_data(as_text=True)
        assert 'id="sPrecioWa"' in html and "Rango estimado" in html and "no es un precio firme" in html, sid
    # los legales con abogado siguen hablando del abogado aliado
    assert "abogado" in client.post("/api/cotizar", json={"servicio": "cobro_deudas"}).json["error"]
    # Aduanas decide la exoneración: no prometemos resultado ni un porcentaje, y se avisa que la cita es personal
    for sid in ("menaje_casa_retorno", "vehiculo_retorno"):
        s = CAT["servicios"][sid]
        texto = " ".join([s["desc"], s["intro"], s["entrega"], *s["como"], *(f["a"] for f in s["faq"])])
        assert "Aduanas" in s["entrega"] and "%" not in texto and "personalmente" in " ".join(s["como"]), sid


def test_tramite_a_determinar_por_whatsapp_no_se_cotiza_ni_se_pide(client):
    sid, slug = "divorcio_incompatibilidad", "divorcio-por-incompatibilidad-de-caracteres"
    # la calculadora, la solicitud y el PDF lo rechazan con un mensaje claro
    r = client.post("/api/cotizar", json={"servicio": sid, "moneda": "DOP"})
    assert r.status_code == 400 and "WhatsApp" in r.json["error"]
    r = client.post("/api/solicitud", json={"nombre": "Ana Rodríguez", "contacto": "+34 600 000 000 · ana@correo.com", "pais": "es",
                                            "servicio": sid, "moneda": "EUR", "acepta": True})
    assert r.status_code == 400 and "WhatsApp" in r.json["error"]
    r = client.post("/api/solicitud", json={"nombre": "Ana Rodríguez", "contacto": "+34 600 000 000 · ana@correo.com", "pais": "es",
                                            "servicios": ["apostilla_documentos", sid], "acepta": True})
    assert r.status_code == 400
    assert client.get(f"/cotizacion.pdf?servicios={sid}").status_code == 400
    # la página de cotizar no existe para él: vuelve a la ficha
    c = client.get(f"/cotizar/{slug}")
    assert c.status_code == 302 and c.headers["Location"] == f"/servicios/{slug}"
    # la ficha se lee sin JavaScript, sin precio en los datos para Google, con sus preguntas
    import json as _json, re as _re
    html = client.get(f"/servicios/{slug}").get_data(as_text=True)
    assert "Divorcio por Incompatibilidad de Caracteres" in html and "¿Puedo divorciarme aunque mi pareja no quiera?" in html
    bloques = [_json.loads(x) for x in _re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, _re.S)]
    servicio = next(t for b in bloques for t in b.get("@graph", []) if t["@type"] == "Service")
    assert "offers" not in servicio
    assert 'id="sPrecioWa"' in html and 'id="sWaBtn"' in html
    # el catálogo estático lista la categoría nueva
    assert "Legal con abogado" in client.get("/servicios").get_data(as_text=True)
    # un trámite normal sigue igual
    assert client.post("/api/cotizar", json={"servicio": "apostilla_documentos"}).json["total"] == 2900


def test_panel_trámite_a_determinar_por_whatsapp(client):
    from werkzeug.security import generate_password_hash
    os.environ["TF_ADMIN_HASH"] = generate_password_hash("clave-whatsapp-1")
    try:
        client.post("/api/admin/login", json={"clave": "clave-whatsapp-1"})
        # el panel no deja ponerle un precio fijo en la página…
        r = client.post("/api/admin/precio", json={"servicio": "cobro_deudas", "tax": 1000, "fee": 2000})
        assert r.status_code == 400 and "WhatsApp" in r.json["error"]
        lista = {x["id"]: x for x in client.get("/api/admin/precios").json["servicios"]}
        assert lista["cobro_deudas"]["por_whatsapp"] and not lista["apostilla_documentos"]["por_whatsapp"]
        # …y para abrir el expediente hay que poner el precio acordado
        base = {"nombre": "Rosa Almonte", "contacto": "8295550000", "pais": "us"}
        assert client.post("/api/admin/nuevo", json={**base, "servicios": [{"servicio": "cobro_deudas"}]}).status_code == 400
        r = client.post("/api/admin/nuevo", json={**base, "servicios": [{"servicio": "cobro_deudas", "precio": 15000}]})
        assert r.status_code == 201 and r.json["expediente"]["total_dop"] == 15000
    finally:
        os.environ.pop("TF_ADMIN_HASH", None)


ASESORIAS_VISA = ["asesoria_visa_americana", "asesoria_visa_europea", "asesoria_visa_canadiense"]


def test_asesorias_de_visa(client):
    base = Path(__file__).resolve().parent.parent
    for sid in ASESORIAS_VISA:
        s = CAT["servicios"][sid]
        # honorario de RD$5,000 sin tasas, y es un servicio digital (sin Express ni courier)
        assert s["category"] == "viajes" and s["tax"] == 0 and s["fee"] == 5000 and s["digital"], sid
        assert s["inst"] == [], sid   # las hacemos nosotros: no hay «fecha que fija la institución»
        assert any("3 horas" in x for x in s["incluye"]), sid
        assert all(r in CAT["servicios"] for r in s["relacionados"]), sid
        # nunca prometen la visa ni resultados
        texto = " ".join([s["desc"], s["intro"], s["entrega"], *s["como"], *s["incluye"], *(f["a"] for f in s["faq"])]).lower()
        assert not any(x in texto for x in ("te garantizamos", "garantizado", "100 %", "sin falta")), sid
        assert any("garantizan la visa" in f["q"].lower() for f in s["faq"]), sid
        # se cotiza con el ITBIS del sitio y tiene su ficha e imagen
        assert client.post("/api/cotizar", json={"servicio": sid}).json["total"] == 5900, sid
        assert client.get(f"/servicios/{s['slug']}").status_code == 200, sid
        assert (base / "assets" / "img" / "servicios" / f"{s['slug']}.jpg").exists(), sid
    assert traducciones.verificar(CAT, traducciones.cargar()) == []


# ------------------------------------------------ GEO: que los asistentes de IA lean y citen la página
BOTS_DE_IA = ["OAI-SearchBot", "ChatGPT-User", "GPTBot", "Claude-SearchBot", "Claude-User", "ClaudeBot",
              "PerplexityBot", "Perplexity-User", "Google-Extended", "Applebot-Extended"]


def _bloques_ld(client, ruta):
    import json as _json
    import re as _re
    html = client.get(ruta).get_data(as_text=True)
    return [_json.loads(x) for x in _re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, _re.S)]


def _nodos_ld(client, ruta):
    return [n for b in _bloques_ld(client, ruta) for n in b.get("@graph", [])]


def test_robots_deja_leer_a_los_asistentes_de_ia(client):
    from urllib.robotparser import RobotFileParser
    texto = client.get("/robots.txt").get_data(as_text=True)
    rp = RobotFileParser()
    rp.parse(texto.splitlines())
    for bot in BOTS_DE_IA:
        assert f"User-agent: {bot}\n" in texto, bot   # nombrados a propósito: son bienvenidos
    for bot in BOTS_DE_IA + ["Googlebot", "bingbot", "*"]:
        # un bot con su propio grupo ignora el grupo "*": las reglas del panel y la API deben repetirse en su grupo
        assert rp.can_fetch(bot, "/servicios/apostilla-de-documentos"), bot
        assert rp.can_fetch(bot, "/guias/pasaporte-dominicano"), bot
        assert not rp.can_fetch(bot, "/admin"), bot
        assert not rp.can_fetch(bot, "/api/cotizar"), bot
    assert "Sitemap: https://tramitafacilrd.com/sitemap.xml" in texto


def test_llms_txt_cuenta_quienes_somos_y_sus_limites(client):
    import re as _re
    import app as app_module
    r = client.get("/llms.txt")
    assert r.status_code == 200 and r.headers["Content-Type"].startswith("text/plain")
    t = r.get_data(as_text=True)
    for seccion in ("## In English", "## Datos del negocio", "## Cómo funciona", "## Lo que debes saber",
                    "## Guías", "## Preguntas frecuentes", "## Trámites"):
        assert seccion in t, seccion
    assert "not a law firm" in t and "No somos un despacho de abogados" in t     # lo que no somos, dicho claro
    assert "No garantizamos visas" in t and "único número oficial" in t
    assert "WhatsApp las 24 horas, todos los días" in t   # atencion 24/7, igual que Google y Quienes somos
    # cada guía con su título real y su fecha de revisión
    for slug, g in app_module.GUIAS.items():
        titulo = client.get(f"/guias/{slug}").get_data(as_text=True)
        h1 = _re.search(r"<h1[^>]*>(.*?)</h1>", titulo, _re.S).group(1).strip()
        assert f"[{h1}]({CAT['config']['sitio']}/guias/{slug}): actualizada el {g['fecha']}" in t, slug
    # las preguntas generales del sitio, las mismas que se ven en /preguntas
    assert all(f["q"] in t for f in CAT["faq"])
    # no lleva precios (cambian y viven en cada ficha)
    assert not _re.search(r"RD\$\s?\d", t)


def test_llms_txt_omite_los_tramites_ocultos(client, monkeypatch):
    import app as app_module
    assert "/servicios/apostilla-de-documentos)" in client.get("/llms.txt").get_data(as_text=True)
    monkeypatch.setattr(app_module, "ocultos_guardados", lambda: {"apostilla_documentos"})
    assert "/servicios/apostilla-de-documentos)" not in client.get("/llms.txt").get_data(as_text=True)


def test_la_empresa_es_la_misma_en_todas_las_paginas(client):
    sitio = CAT["config"]["sitio"]
    org_id = sitio + "/#organizacion"
    inicio = _nodos_ld(client, "/")
    org = next(n for n in inicio if n.get("@id") == org_id)
    # ficha completa: qué es, dónde opera, cómo contactarla, en qué idiomas y cuándo atiende
    assert org["@type"] == "ProfessionalService" and org["name"] == "TramitaFácil RD"
    assert org["address"] == {"@type": "PostalAddress", "addressLocality": "Santo Domingo", "addressCountry": "DO"}
    assert org["telephone"] == "+" + CAT["config"]["whatsapp"] and org["email"] == CAT["config"]["email"]
    assert {a["name"] for a in org["areaServed"]} >= {"República Dominicana", "Estados Unidos", "España"}
    assert org["contactPoint"]["availableLanguage"] == ["Spanish", "English", "French"]
    # atención todos los días, las 24 horas (así lo dice el sitio)
    horas = org["contactPoint"]["hoursAvailable"][0]
    assert len(horas["dayOfWeek"]) == 7 and horas["opens"] == "00:00" and horas["closes"] == "23:59"
    sitio_web = next(n for n in inicio if n["@type"] == "WebSite")
    assert sitio_web["publisher"] == {"@id": org_id}
    # la ficha del trámite y la guía apuntan a la misma empresa
    servicio = next(n for n in _nodos_ld(client, "/servicios/apostilla-de-documentos") if n["@type"] == "Service")
    assert servicio["provider"]["@id"] == org_id and servicio["@id"].endswith("/servicios/apostilla-de-documentos#servicio")
    articulo = next(n for n in _nodos_ld(client, "/guias/pasaporte-dominicano") if n["@type"] == "Article")
    assert articulo["author"]["@id"] == org_id and articulo["publisher"]["@id"] == org_id
    # Quiénes somos: página sobre la empresa, con su ficha completa
    nosotros = _nodos_ld(client, "/nosotros")
    sobre = next(n for n in nosotros if n["@type"] == "AboutPage")
    assert sobre["about"] == {"@id": org_id} and any(n.get("@id") == org_id and "contactPoint" in n for n in nosotros)


def test_preguntas_frecuentes_con_datos_estructurados(client):
    faq = next(n for n in _nodos_ld(client, "/preguntas") if n["@type"] == "FAQPage")
    assert [(q["name"], q["acceptedAnswer"]["text"]) for q in faq["mainEntity"]] == [(f["q"], f["a"]) for f in CAT["faq"]]
    html = client.get("/preguntas").get_data(as_text=True)
    assert all(f["q"].replace("&", "&amp;") in html for f in CAT["faq"])   # y están escritas en la página


def test_ficha_con_resumen_escrito_en_el_html(client):
    import re as _re
    cfg = CAT["config"]
    s = CAT["servicios"]["apostilla_documentos"]
    p = calculos.precio(s, cfg)
    html = client.get("/servicios/apostilla-de-documentos").get_data(as_text=True)
    caja = _re.search(r'<div[^>]*id="sResumen">.*?</dl></div>', html, _re.S).group(0)
    # el precio de la caja es el mismo que el de los datos estructurados y el del cálculo
    assert 'Precio:' in caja and f'data-dop="{p["final"]:.2f}" data-sel="1">RD$ {p["final"]:,.0f}</span>' in caja
    assert "Todo incluido" in caja and "Desde estos precios" not in caja
    # lo que cuesta cada parte (tasa, honorarios, ITBIS) no se publica: solo el total
    assert f"RD$ {p['tax']:,.0f}" not in caja and f"RD$ {p['fee']:,.0f}" not in caja and f"RD$ {p['itbis']:,.0f}" not in caja
    servicio = next(n for n in _nodos_ld(client, "/servicios/apostilla-de-documentos") if n["@type"] == "Service")
    assert servicio["offers"]["price"] == str(p["final"])
    assert "Express" not in caja and "courier" not in caja   # esa nota ya no va en la tarjeta: Express y courier se eligen al cotizar
    assert caja.count('class="serv-pago"') == 2 and "Pagas hoy" in caja and "El restante" in caja
    for x in s["incluye"]:
        assert x in caja, x
    # «Dónde se gestiona» y «Cómo lo pides» ya no van en el resumen; la institución sigue escrita en el HTML (botones del encabezado)
    assert "Dónde se gestiona" not in caja and "Cómo lo pides" not in caja
    assert _re.search(r'id="sInstHero"[^>]*><a href="/instituciones#mirex" class="inst-chip-dark">MIREX · Ministerio de Relaciones Exteriores', html)
    assert "despacho de abogados" not in caja   # ese aviso es solo de los trámites con abogado
    # el precio ya viene escrito en los lugares donde el JavaScript lo pinta, y lo que no corresponde sale oculto
    assert f'<strong id="sDesde">RD$ {p["final"]:,.0f}</strong>' in html and f'<strong id="sDesde2">RD$ {p["final"]:,.0f}</strong>' in html
    assert _re.search(r'id="sPrecioWa"[^>]* hidden>', html) and _re.search(r'id="sCtaWa"[^>]* hidden>', html)
    assert not _re.search(r'id="sDesdeHero"[^>]*hidden', html) and not _re.search(r'id="sCtaNormal"[^>]*hidden', html)


def test_orden_de_la_ficha_resumen_listo_para_empezar_y_preguntas(client):
    """Resumen → «¿Listo para empezar?» → preguntas frecuentes (con lo que era «¿Qué es…?» y las pestañas) → aviso y confianza."""
    html = client.get("/servicios/pasaporte-electronico-dominicano").get_data(as_text=True)
    orden = [html.index(x) for x in ('id="sExtra"', 'class="serv-cta"', 'id="sFaq"', 'id="sCnf"', 'id="catGrid"', 'id="sGuias"')]
    assert orden == sorted(orden)
    assert "sExterior" not in html and "¿Vives fuera de RD?" not in html
    cuerpo = html.split("<body", 1)[1]
    assert cuerpo.index("Preguntas frecuentes sobre") < cuerpo.index("¿Qué es y cuándo te lo piden?") < cuerpo.index("¿Cómo lo hacemos, estés donde estés?")
    assert cuerpo.count("¿Qué es y cuándo te lo piden?") == 1 and html.count("¿Qué es y cuándo te lo piden?") == 2   # en la lista y en los datos para Google; ya no hay tarjeta aparte


def test_resumen_de_servicio_digital_y_de_tramite_con_abogado(client):
    import re as _re
    caja = lambda ruta: _re.search(r'<div[^>]*id="sResumen">.*?</dl></div>', client.get(ruta).get_data(as_text=True), _re.S).group(0)
    digital = caja("/servicios/asesoria-visa-americana")
    assert "RD$ 5,900" in digital and "Todo incluido" in digital and "Express" not in digital
    assert "RD$ 5,000" not in digital and "RD$ 900" not in digital
    assert "tasa oficial" not in digital   # sin tasa del Estado no se inventa una
    # un trámite con abogado no publica precio: lo dice y explica quién representa
    legal = caja("/servicios/compra-segura-de-inmueble")
    assert "A determinar por WhatsApp" in legal and "RD$" not in legal
    assert "no un despacho de abogados" in legal
    html = client.get("/servicios/compra-segura-de-inmueble").get_data(as_text=True)
    assert "Jurisdicción Inmobiliaria" in html.split('id="sInstHero"')[1].split("</div>")[0]   # la institución, en los botones del encabezado
    assert _re.search(r'id="sDesdeHero"[^>]* hidden>', html) and _re.search(r'id="sCtaNormal"[^>]* hidden>', html)
    assert not _re.search(r'id="sPrecioWa"[^>]*hidden', html) and not _re.search(r'id="sCtaWa"[^>]*hidden', html)


def test_precios_de_cuatro_cifras_terminan_en_00():
    """Regla del dueño: el total de los servicios de RD$ 1,000 a RD$ 9,999 termina en 00 (se ajustan los honorarios, nunca la tasa).
    Excepción: el NSS, de honorario fijo RD$ 990 + ITBIS (RD$ 1,168), que está publicado así en el directorio."""
    import math
    cfg = CAT["config"]
    malos = []
    for sid, s in CAT["servicios"].items():
        if s.get("por_whatsapp") or sid == "nss_seguridad_social":
            continue
        base = s["tax"] + s["fee"]
        final = calculos.precio(s, cfg)["final"]
        # el ITBIS se redondea igual en Python y en JavaScript (sin empates de .5)
        assert round(base * cfg["itbis"]) == math.floor(base * cfg["itbis"] + 0.5), sid
        if 1000 <= final <= 9999 and final % 100:
            malos.append((sid, final))
    assert not malos, malos


def test_resumen_muestra_el_precio_arriba_con_selector_de_moneda(client):
    """Arriba del resumen: «Precio:» con el total en rojo y «Todo incluido»; botones Pesos / Dólares / Euros para cambiar la moneda;
    al final de la lista, la franja «Todo incluido»."""
    import re as _re
    cfg = CAT["config"]
    s = CAT["servicios"]["pasaporte_electronico"]
    total = calculos.precio(s, cfg)["final"]
    caja = _re.search(r'<div[^>]*id="sResumen">.*?</dl></div>', client.get("/servicios/pasaporte-electronico-dominicano").get_data(as_text=True), _re.S).group(0)
    assert caja.index("Precio:") < caja.index("serv-mon-fila") < caja.index("Este precio incluye") < caja.index("<ul>") < caja.index("serv-franja")
    # el total en rojo (en pesos hasta que el navegador aplique la moneda del cliente) con «Todo incluido»
    assert _re.search(r'Precio:<span class="serv-dt-precio" data-dop="' + f"{total:.2f}" + r'" data-sel="1">RD\$ ' + f"{total:,.0f}" + '</span><span class="serv-dt-todo">Todo incluido</span>', caja)
    # los botones solo llevan la bandera (o el símbolo del euro) y el nombre: sin montos
    botones = _re.findall(r'<button type="button" class="serv-mon".*?</button>', caja, _re.S)
    assert [_re.search(r'data-cur="(\w+)"', b).group(1) for b in botones] == ["DOP", "USD", "EUR"]
    assert [_re.sub(r"<[^>]+>", "", b) for b in botones] == ["Pesos", "Dólares", "€Euros"]
    assert "<svg" in botones[0] and "<svg" in botones[1] and "serv-mon-eur" in botones[2] and "<svg" not in botones[2]
    assert 'Este precio incluye</dt>' in caja   # el subtítulo ya no lleva el precio debajo
    assert '<div class="serv-franja"><strong>Todo incluido:</strong> el proceso completo, de principio a fin.</div>' in caja
    # un trámite sin precio publicado no inventa precio, monedas ni franja
    legal = _re.search(r'<div[^>]*id="sResumen">.*?</dl></div>', client.get("/servicios/compra-segura-de-inmueble").get_data(as_text=True), _re.S).group(0)
    assert "Precio:" in legal and "A determinar por WhatsApp" in legal
    assert "serv-mon" not in legal and "serv-franja" not in legal and "US$" not in legal and "€" not in legal
    # el navegador escribe el precio en la moneda elegida y los botones la cambian para toda la página
    js = (Path(__file__).resolve().parents[1] / "assets" / "js" / "servicio.js").read_text(encoding="utf-8")
    assert "function pintarDivisas" in js and "#sResumen [data-dop][data-sel]" in js and "TF.setMoneda(b.dataset.cur)" in js


def test_resumen_muestra_lo_que_pagas_hoy_y_el_restante_al_recibir(client, monkeypatch):
    """Debajo de la franja, sin detalles: «Pagas hoy» y «El restante» con una frase corta de cuándo se paga, adaptada a cada
    trámite («cuando recibas tu acta»); los dos montos siguen la moneda elegida y suman el total."""
    import re as _re
    import app as app_module
    cfg = CAT["config"]

    def caja_de(url):
        return _re.search(r'<div[^>]*id="sResumen">.*?</dl></div>', client.get(url).get_data(as_text=True), _re.S).group(0)

    def montos(caja):
        return [(float(a), int(_re.sub(r"[^\d]", "", b))) for a, b in
                _re.findall(r'<div class="serv-pago-t"><span>.*?</span><b data-dop="([\d.]+)" data-sel="1">RD\$ ([\d,]+)</b>', caja)]
    s = CAT["servicios"]["acta_nacimiento"]
    p = calculos.precio(s, cfg)
    caja = caja_de("/servicios/acta-de-nacimiento")
    (hoy_dop, hoy), (resto_dop, resto) = montos(caja)
    assert hoy + resto == round(p["final"]) and hoy_dop == hoy and resto_dop == resto
    assert hoy >= s["tax"] + p["itbis"] - 1     # la tasa y el ITBIS completo, siempre
    assert "<span>Pagas hoy</span>" in caja and "<span>El restante</span>" in caja and "<p>Cuando recibas tu acta</p>" in caja
    # sin explicaciones: ni lo que incluye el pago de hoy ni el texto largo de lo que recibe el cliente
    bloque = caja.split("serv-pagos")[1].split("</dl>")[0]
    assert "Incluye el impuesto" not in caja and s["entrega"][:30] not in caja and bloque.count("<p>") == 1
    assert caja.index("serv-franja") < caja.index("Pagas hoy") < caja.index("El restante") < caja.index("</dl>")
    d = calculos.pago_dividido(s, cfg)   # los mismos montos que «Cómo pagas» (que pinta el navegador con core.js)
    assert (hoy, resto) == (d["hoy"], d["resto"])
    # la frase se adapta a cada trámite
    assert "Cuando tengas tu pasaporte en la mano" in caja_de("/servicios/pasaporte-electronico-dominicano")
    assert "Cuando recibas tu boleto" in caja_de("/servicios/compra-de-vuelos-para-otras-personas")
    assert "Cuando finalice el proceso" in caja_de("/servicios/extension-de-estadia")
    # un trámite sin precio publicado no muestra pagos
    legal = caja_de("/servicios/compra-segura-de-inmueble")
    assert "serv-pago" not in legal and "Pagas hoy" not in legal
    # los cambios de precio del panel cambian también los dos pagos
    monkeypatch.setattr(app_module, "precios_guardados", lambda: {"apostilla_documentos": (1000, 2000)})
    (h, _), (r, _) = montos(caja_de("/servicios/apostilla-de-documentos"))
    assert (h, r) == (1540.0, 2000.0)   # total 3,540 = tasa 1,000 + ITBIS 540 hoy; honorarios 2,000 al recibir


def test_todo_tramite_con_precio_dice_cuando_se_paga_el_restante():
    """Cada trámite con precio trae su frase corta «cuando …» (campo al_recibir), corta y sin punto final."""
    for sid, sv in CAT["servicios"].items():
        if sv.get("por_whatsapp"):
            continue
        f = sv.get("al_recibir", "")
        assert f.startswith("cuando ") and not f.endswith(".") and len(f) <= 50, sid


def test_resumen_sigue_los_cambios_de_precio_del_panel(client, monkeypatch):
    import app as app_module
    monkeypatch.setattr(app_module, "precios_guardados", lambda: {"apostilla_documentos": (1000, 2000)})
    html = client.get("/servicios/apostilla-de-documentos").get_data(as_text=True)
    assert 'data-dop="3540.00" data-sel="1">RD$ 3,540</span>' in html   # 3,000 + 18 %
    assert "tasa oficial RD$ 1,000" not in html and "honorarios RD$ 2,000" not in html


def test_api_servicio_entrega_el_resumen(client):
    d = client.get("/api/servicio/apostilla_documentos").json
    assert d["ok"] and 'id="sResumen"' in d["resumen"] and "Este precio incluye" in d["resumen"]
    html = client.get("/servicios/apostilla-de-documentos").get_data(as_text=True)
    assert d["resumen"] in html   # lo que dibuja el navegador al cambiar de trámite es lo mismo que escribe el servidor
    js = (Path(__file__).resolve().parents[1] / "assets" / "js" / "servicio.js").read_text(encoding="utf-8")
    assert "d.resumen" in js and "removeAttribute('hidden')" in js


def test_visibilidad_desde_el_servidor():
    import app as app_module
    v = app_module._visibilidad
    base = '<p class="a hidden" id="x">t</p><div id="y">u</div>'
    assert v(base, "x", True) == '<p class="a" id="x">t</p><div id="y">u</div>'
    assert v(base, "x", False) == '<p class="a hidden" id="x" hidden>t</p><div id="y">u</div>'
    assert v(base, "y", False) == '<p class="a hidden" id="x">t</p><div id="y" class="hidden" hidden>u</div>'
    assert v(v(base, "x", False), "x", True) == '<p class="a" id="x">t</p><div id="y">u</div>'   # se puede deshacer
    assert v(base, "z", False) == base   # un id que no existe no cambia nada


def test_fecha_visible_de_cada_guia_coincide_con_la_que_ve_google(client):
    import re as _re
    import app as app_module
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
             "noviembre", "diciembre"]
    for slug, g in app_module.GUIAS.items():
        html = client.get(f"/guias/{slug}").get_data(as_text=True)
        visible = _re.search(r"Última actualización: (\d+) de (\w+) de (\d{4})", html)
        if visible:   # el diseño actual de las guías no muestra la fecha; si algún día vuelve, tiene que ser la misma que ve Google
            d, m, a = visible.groups()
            assert f"{a}-{meses.index(m) + 1:02d}-{int(d):02d}" == g["fecha"], slug
        articulo = next(n for n in _nodos_ld(client, f"/guias/{slug}") if n["@type"] == "Article")
        assert articulo["dateModified"] == g["fecha"], slug


def test_una_sola_ficha_de_empresa_y_un_solo_faqpage_por_pagina(client):
    """Los datos estructurados los escribe el servidor. Si el JavaScript agregara otros, habría dos fichas de la
    empresa o dos FAQPage en la misma página (Google marca el segundo FAQPage como error)."""
    base = Path(__file__).resolve().parents[1] / "assets" / "js"
    for js in ("script.js", "preguntas.js"):
        assert "application/ld+json" not in (base / js).read_text(encoding="utf-8"), js
    for ruta in ("/", "/nosotros", "/preguntas", "/servicios/apostilla-de-documentos", "/guias/pasaporte-dominicano"):
        nodos = _nodos_ld(client, ruta)
        ids = [n["@id"] for n in nodos if "@id" in n]
        assert len(ids) == len(set(ids)), ruta                                   # ningún nodo repetido
        assert sum(n["@type"] == "FAQPage" for n in nodos) <= 1, ruta
        assert sum(n["@type"] == "ProfessionalService" for n in nodos) <= 1, ruta


# ------------------------------------------------ directorio de trámites del Estado (/directorio)
def test_directorio_de_tramites_del_estado(client):
    """La lista de gob.do sale escrita en el HTML (Google y los asistentes de IA no ejecutan JavaScript)."""
    import json as _json
    datos = _json.loads((Path(__file__).resolve().parent.parent / "data" / "directorio_estado.json").read_text(encoding="utf-8"))
    r = client.get("/directorio")
    assert r.status_code == 200
    h = r.get_data(as_text=True)
    assert 'rel="canonical" href="https://tramitafacilrd.com/directorio"' in h
    propios = len(_json.loads((Path(__file__).resolve().parent.parent / "data" / "directorio_enlaces.json").read_text(encoding="utf-8"))["enlaces"])
    assert h.count('class="dir-it"') == len(datos["servicios"]) - propios >= 600     # sin los que ya ofrecemos en /servicios
    # cada trámite enlaza a su fuente oficial, sin copiar la descripción del portal
    assert h.count('href="https://www.gob.do/servicios/') == len(datos["servicios"]) - propios
    assert "Gratis" in h and "Costo oficial" in h and "Ver en gob.do" in h
    # lo que no ofrecemos no aparece (armas de fuego, visas diplomáticas)
    assert "Armas de Fuego" not in h and "DIPLOMÁTICAS" not in h
    # el aviso deja claro que no somos el Estado
    assert "no somos parte del Estado" in h
    assert client.get("/directorio.html").status_code == 301
    # aparece en el mapa del sitio, en llms.txt y en el pie de página
    assert "/directorio</loc>" in (Path(__file__).resolve().parent.parent / "sitemap.xml").read_text(encoding="utf-8")
    assert "/directorio)" in client.get("/llms.txt").get_data(as_text=True)


def test_directorio_no_repite_los_tramites_que_ya_ofrecemos(client):
    """Los trámites del Estado que coinciden con un servicio nuestro no salen en /directorio (viven en /servicios):
    ni en la lista, ni en el sitemap, y su vieja ficha redirige a nuestra página. Sin enlaces rotos."""
    import json
    raiz = Path(__file__).resolve().parents[1]
    mapa = json.loads((raiz / "data" / "directorio_enlaces.json").read_text(encoding="utf-8"))["enlaces"]
    directorio = {f["slug"] for f in json.loads((raiz / "data" / "directorio_estado.json").read_text(encoding="utf-8"))["servicios"]}
    assert len(mapa) >= 40
    for gob, sid in mapa.items():
        assert gob in directorio, gob            # el trámite sigue existiendo en gob.do
        assert sid in CAT["servicios"], sid       # y apunta a un servicio real
    cuerpo = client.get("/directorio").get_data(as_text=True)
    sitemap = (raiz / "sitemap.xml").read_text(encoding="utf-8")
    assert cuerpo.count('class="dir-it"') == len(directorio) - len(mapa)
    assert "Lo gestionamos nosotros" not in cuerpo and 'data-f="hacemos"' not in cuerpo
    for gob, sid in mapa.items():
        assert f'href="https://www.gob.do/servicios/{gob}"' not in cuerpo and f'href="/directorio/{gob}"' not in cuerpo, gob
        assert f"/directorio/{gob}</loc>" not in sitemap, gob
        r = client.get(f"/directorio/{gob}")
        assert r.status_code == 301 and r.headers["Location"] == f'/servicios/{CAT["servicios"][sid]["slug"]}', gob
    assert 'href="/servicios"' in cuerpo and "catálogo de servicios" in cuerpo   # y la lista avisa dónde están


def test_honorario_fijo_en_tramites_gratis_y_en_linea(client):
    """Trámites gratis del Estado que se hacen en línea: honorario fijo (config.honorario_en_linea) + ITBIS, en el directorio y en el NSS."""
    import json
    raiz = Path(__file__).resolve().parents[1] / "data"
    lista = json.loads((raiz / "directorio_honorario.json").read_text(encoding="utf-8"))["tramites"]
    directorio = {f["slug"]: f for f in json.loads((raiz / "directorio_estado.json").read_text(encoding="utf-8"))["servicios"]}
    assert CAT["config"]["honorario_en_linea"] == 990 and len(lista) >= 10
    for slug in lista:   # solo trámites que el portal marca gratis y en línea
        assert slug in directorio and directorio[slug]["max"] == 0 and directorio[slug]["w"], slug
    cuerpo = client.get("/directorio").get_data(as_text=True)
    assert cuerpo.count('data-hon="RD$ 990"') == len(lista) and cuerpo.count('class="dir-nos"') == len(lista)
    assert cuerpo.count('<b class="dir-nos">RD$ 1,168</b>') == len(lista) and "RD$ 990 <span" in cuerpo   # 990 + 18 % de ITBIS
    assert "+ ITBIS" in cuerpo and "Con nosotros" in cuerpo
    # el NSS (gratis y en línea) tiene precio fijo: 990 + 18 % de ITBIS (178)
    nss = CAT["servicios"]["nss_seguridad_social"]
    assert nss["fee"] == 990 and nss["tax"] == 0 and not nss.get("por_whatsapp")
    r = client.post("/api/cotizar", json={"servicio": "nss_seguridad_social", "moneda": "DOP"})
    assert r.status_code == 200 and r.json["total_dop"] == 1168 and "itbis" not in r.json and "honorarios" not in r.json   # el público ve el total; 990 + 178 de ITBIS quedan en el panel
    assert calculos.precio(nss, CAT["config"])["itbis"] == 178


def test_directorio_sin_datos_no_falla(client, monkeypatch):
    import app as _app
    monkeypatch.setattr(_app, "_directorio_datos", lambda: {"actualizado": "", "servicios": []})
    assert client.get("/directorio").status_code == 200


# ------------------------------------------------ ficha de cada trámite del Estado (/directorio/<trámite>)
def _directorio_slugs():
    import json
    from pathlib import Path
    raiz = Path(__file__).resolve().parent.parent / "data"
    propios = set(json.loads((raiz / "directorio_enlaces.json").read_text(encoding="utf-8"))["enlaces"])   # esos están en /servicios
    return [f["slug"] for f in json.loads((raiz / "directorio_estado.json").read_text(encoding="utf-8"))["servicios"] if f["slug"] not in propios]


def test_ficha_de_tramite_del_estado(client):
    import json
    import re
    r = client.get("/directorio/solicitud-de-contrato-de-agua-potable-y-alcantarillado")
    assert r.status_code == 200
    h = r.get_data(as_text=True)
    assert 'rel="canonical" href="https://tramitafacilrd.com/directorio/solicitud-de-contrato-de-agua-potable-y-alcantarillado"' in h
    assert "<h1" in h and "Solicitud de Contrato de Agua Potable y Alcantarillado" in h
    assert "Requisitos" in h and "Título de propiedad" in h            # requisitos del portal, escritos en el HTML
    assert "Trabajamos todos los días" in h                              # dejamos claro cuándo atendemos
    assert "Consultar por WhatsApp" in h and "api.whatsapp.com/send?phone=" in h
    assert "RD$ 1,168" in h and "RD$ 990" in h                           # trámite gratis y en línea: honorario fijo + ITBIS
    assert "no somos parte del Estado" in h
    assert "@@" not in h
    ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', h, re.S).group(1).replace("<\\/", "</"))
    tipos = {x["@type"] for x in ld["@graph"]}
    assert {"WebPage", "BreadcrumbList", "FAQPage"} <= tipos
    assert len([x for x in ld["@graph"] if x["@type"] == "FAQPage"][0]["mainEntity"]) == 4


def test_ficha_de_tramite_inexistente_da_404(client):
    assert client.get("/directorio/este-tramite-no-existe").status_code == 404


def test_todas_las_fichas_del_estado_salen_bien_y_en_el_sitemap(client):
    import re
    from pathlib import Path
    sitemap = (Path(__file__).resolve().parent.parent / "sitemap.xml").read_text(encoding="utf-8")
    slugs = _directorio_slugs()
    assert len(slugs) > 600
    titulos, descripciones = {}, {}
    for slug in slugs:
        r = client.get(f"/directorio/{slug}")
        assert r.status_code == 200, slug
        h = r.get_data(as_text=True)
        assert "Consultar por WhatsApp" in h and "todos los días" in h and "@@" not in h, slug
        desc = re.search(r'<meta name="description" content="([^"]*)"', h).group(1)
        assert 60 <= len(desc) <= 165, (slug, len(desc))
        # ≤ 75 letras; solo si recortarlo lo dejaría igual al de otro trámite, va el nombre completo (hasta 160)
        titulo = re.search(r"<title>(.*?)</title>", h, re.S).group(1)
        assert len(titulo) <= 160, slug
        assert titulos.setdefault(titulo, slug) == slug, (titulo, slug, titulos[titulo])          # ningún título repetido
        assert descripciones.setdefault(desc, slug) == slug, (desc, slug, descripciones[desc])    # ni descripción repetida
        assert f"/directorio/{slug}</loc>" in sitemap, slug
    assert sum(len(t) > 75 for t in titulos) <= 12                                                # los largos son la excepción


def test_directorio_enlaza_cada_tramite_a_su_ficha(client):
    h = client.get("/directorio").get_data(as_text=True)
    for slug in _directorio_slugs()[:25]:
        assert f'href="/directorio/{slug}"' in h


# ---------------- Datos legales (RNC y verificación) ----------------

def test_datos_legales_muestra_el_rnc_y_los_enlaces_para_verificarlo(client):
    r = client.get("/datos-legales")
    assert r.status_code == 200
    h = r.get_data(as_text=True)
    assert "@@" not in h
    # RNC y nombre comercial listos para copiar
    assert 'data-copiar="133878151"' in h and 'data-copiar="Tramita Fácil RD"' in h
    # enlaces oficiales: DGII (consulta de RNC) y ONAPI (búsqueda de signos, nombres y marcas)
    assert 'href="https://dgii.gov.do/herramientas/consultas/Paginas/RNC.aspx"' in h
    assert 'href="https://www.onapi.gov.do/index.php/busqueda-de-signos-nombres-y-marcas"' in h
    # canales oficiales
    assert "tramitafacilrd@gmail.com" in h.lower() and "instagram.com/TramitaFacilRD" in h
    assert 'rel="canonical" href="https://tramitafacilrd.com/datos-legales"' in h
    assert "/terminos" in h and "/privacidad" in h


def test_datos_legales_declara_el_rnc_en_los_datos_estructurados(client):
    import json
    import re
    h = client.get("/datos-legales").get_data(as_text=True)
    bloques = [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', h, re.S)]
    planos = [n for b in bloques for n in (b.get("@graph") if isinstance(b, dict) and "@graph" in b else [b])]
    assert any(n.get("taxID") == "133878151" for n in planos if isinstance(n, dict))


def test_datos_legales_esta_en_sitemap_llms_y_se_pide_sin_html(client):
    assert "/datos-legales</loc>" in client.get("/sitemap.xml").get_data(as_text=True)
    llms = client.get("/llms.txt").get_data(as_text=True)
    assert "133878151" in llms and "/datos-legales" in llms
    assert client.get("/datos-legales.html").status_code == 301


def test_el_rnc_sale_en_la_configuracion_y_no_se_inventa_nada_mas(client):
    import json
    cfg = json.loads((Path(__file__).resolve().parent.parent / "data" / "catalogo.json").read_text(encoding="utf-8"))["config"]
    assert cfg["rnc"] == "133878151" and cfg["nombre_comercial"] == "Tramita Fácil RD"
    h = client.get("/datos-legales").get_data(as_text=True)
    # sin datos que no nos dieron: razón social, registro mercantil o dirección exacta
    assert "registro mercantil" not in h.lower() and "razón social" not in h.lower()


def test_datos_legales_dice_a_quien_servimos_b2c_b2b_b2g(client):
    h = client.get("/datos-legales").get_data(as_text=True)
    assert "@@" not in h
    for sigla in ("B2C", "B2B", "B2G"):
        assert f'<span class="lg-sigla">{sigla}</span>' in h
    # sin prometer lo imposible: se confirma antes de empezar
    assert "legalmente posible" in h and "antes de empezar" in h
    assert "api.whatsapp.com/send?phone=18492431206" in h and 'id="lgWa2"' in h
    assert "B2B" in client.get("/nosotros").get_data(as_text=True)
    llms = client.get("/llms.txt").get_data(as_text=True)
    assert "B2B" in llms and "B2G" in llms and "B2C" in llms


def test_nosotros_tambien_permite_verificar_el_rnc_y_el_nombre(client):
    h = client.get("/nosotros").get_data(as_text=True)
    assert "@@" not in h
    assert 'data-copiar="133878151"' in h and 'data-copiar="Tramita Fácil RD"' in h
    assert 'href="https://dgii.gov.do/herramientas/consultas/Paginas/RNC.aspx"' in h
    assert 'href="https://www.onapi.gov.do/index.php/busqueda-de-signos-nombres-y-marcas"' in h
    assert 'href="/datos-legales"' in h and "/assets/js/datos-legales.js" in h


# ---------------- Versiones (?v=) de CSS y JS ----------------

def test_las_versiones_de_css_y_js_corresponden_al_contenido_de_cada_archivo():
    """El servidor guarda los CSS/JS con ?v= un año: si un archivo cambia y su ?v= no, los visitantes verían la versión vieja.
    Si falla: corre `python3 manage.py build` (pone las versiones solas)."""
    import manage
    assert manage.versiones_pendientes() == [], "Hay CSS/JS cambiados sin versión nueva: corre `python3 manage.py build`"


def test_todo_enlace_a_css_o_js_propio_lleva_version():
    import re
    import manage
    base = Path(__file__).resolve().parent.parent
    sin = []
    for f in manage._archivos_con_enlaces():
        for m in manage._ENLACE_ASSET.finditer(f.read_text(encoding="utf-8")):
            if m.group(1)[1:] not in manage._SIN_VERSION and not m.group(2):
                sin.append(f"{f.name}: {m.group(1)}")
    assert not sin, f"Enlaces sin ?v= (se guardarían 30 días): {sin[:5]}"


def test_assets_con_version_se_guardan_un_ano_y_sin_version_30_dias(client):
    r = client.get("/assets/css/styles.css?v=cualquiera")
    assert r.status_code == 200 and "immutable" in r.headers["Cache-Control"] and "31536000" in r.headers["Cache-Control"]
    r = client.get("/assets/css/styles.css")
    assert r.status_code == 200 and "immutable" not in r.headers["Cache-Control"]
    # el catálogo con precios del panel sigue renovándose cada minuto, lleve o no ?v=
    assert "max-age=60" in client.get("/assets/js/data.js?v=20261220a").headers["Cache-Control"]
