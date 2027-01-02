"""
app.py — Servidor web y API de TramitaFácil RD (Flask).

Ejecutar en local:
    pip install -r requirements.txt
    python app.py            -> http://localhost:5000

Endpoints:
    GET  /api/salud                  Estado del servidor
    GET  /api/catalogo               Catálogo completo (servicios, países, instituciones, FAQ)
    GET  /api/tasas                  Tasas DOP -> USD/EUR (en vivo con caché, o de respaldo)
    POST /api/cotizar                {servicio, express, envio, moneda}
    POST /api/ipi                    {valor}
    POST /api/traspaso               {valor}
    GET  /api/rastreo/<codigo>       Estado de un expediente
    POST /api/solicitud              {nombre, whatsapp, email, pais, servicio, mensaje?, acepta} -> código de seguimiento

Panel de administración (/admin, requiere contraseña: TF_ADMIN_HASH):
    POST /api/admin/login            {clave}
    POST /api/admin/logout
    GET  /api/admin/sesion
    GET  /api/admin/expedientes      Lista de expedientes con datos del cliente
    POST /api/admin/estado           {codigo, tramite, paso, detalle, estado?}
    POST /api/admin/agregar          {codigo, servicio, titulo?, precio?}  (otro trámite, mismo código)
    POST /api/admin/quitar           {codigo, tramite}
    POST /api/admin/nuevo            {nombre, contacto, pais, mensaje?, servicios:[{servicio, titulo?, precio?}]}
    GET  /api/admin/exportar         CSV para Excel
    POST /api/admin/pago             {codigo, tipo, monto, metodo, fecha?, nota?}   · /api/admin/pago/quitar {codigo, id}
    POST /api/admin/pago/validar     {codigo, id, accion: confirmar|rechazar, motivo?}  (administración y contabilidad)
    POST /api/rastreo/<codigo>/comprobante  (público, formulario) dato, archivo, monto, metodo, nota?  Comprobante del cliente
    POST /api/rastreo/<codigo>/pago-whatsapp  (público) el cliente avisa que envía el pago por WhatsApp
    POST /api/rastreo/<codigo>/documento  (público, formulario) dato, archivo, cual?  El cliente sube un documento pedido
    GET  /api/admin/comprobante/<id> (ver) · POST /api/admin/comprobante/descartar {codigo, id, motivo}
    POST /api/admin/archivo          (formulario) codigo, clase (entrega|recibido), archivo[]
    POST /api/admin/archivo/validar  {codigo, id, accion: validar|rechazar, motivo?}   Documentos recibidos
    POST /api/admin/avisar-equipo    {codigo, texto, para: todos|confirman}   Aviso del equipo al equipo
    GET  /api/admin/registro         Quién hizo cada cambio (solo el administrador principal)
    GET  /api/admin/push/clave · POST /api/admin/push/suscribir · /quitar · /probar   Notificaciones con la app cerrada
Pagos: los registra quien tiene «pagos», pero solo cuentan como cobrados cuando los confirma alguien con
«validar_pagos» (o un administrador). Mientras tanto el cliente ve «Pago pendiente por confirmar».
    POST /api/admin/nota             {codigo, texto}                                · /api/admin/nota/quitar {codigo, id}
    POST /api/admin/docs             {codigo, tramite, docs:[…]}                    Documentos recibidos
    GET  /api/admin/precios          Precios de todos los servicios + historial + estado oculto
    POST /api/admin/precio           {servicio, tax, fee} o {servicio, restaurar: true}
    POST /api/admin/ocultar          {servicio, oculto: true/false}  Ocultar/mostrar un servicio
    POST /api/admin/incluye          {servicio, incluye: [..], destacado} o {servicio, restaurar: true}
    GET  /api/admin/respaldo         Copia de la base de datos
    GET  /api/precios                (público) precios cambiados desde el panel
    POST /api/admin/cliente          {codigo, nombre, contacto, pais, pais_detalle?}  Corregir datos del cliente
    GET  /api/admin/usuarios         Usuarios del equipo y actividad reciente (permiso «usuarios»)
    POST /api/admin/usuarios/guardar {id?, usuario, nombre, permisos, activo, clave?}
    POST /api/admin/cuenta/clave     {actual, nueva}  Cambiar mi contraseña
    POST /api/admin/cuenta/nombre    {nombre, correo?} Cambiar mi nombre y mi correo para avisos
    POST /api/admin/archivo          (formulario) codigo, archivo[]  Documentos escaneados para entregar al cliente
    POST /api/admin/archivo/quitar   {codigo, id}     · GET /api/admin/archivo/<id> (ver)
    POST /api/admin/archivo/enviar   {codigo}         Envía los documentos al correo del cliente
    POST /api/admin/avisar           {codigo}         Envía al cliente el estado actual por correo (un clic)
    POST /api/admin/eliminar         {codigo, motivo?} Mueve el cliente al zafacón (solo administradores)
    GET  /api/admin/zafacon          Clientes eliminados (se borran por completo a los 7 días)
    POST /api/admin/restaurar        {codigo}         Reactiva el cliente tal como estaba
    GET  /api/admin/mensajes         Mensajes preestablecidos por trámite y paso (el primero de cada lista es el de por defecto)
    POST /api/admin/mensajes/guardar {id?, servicio ('' = todos), paso, texto, defecto?}   (solo administradores)
    POST /api/admin/mensajes/quitar  {id}
    GET  /api/admin/avisos           Avisos de solicitudes nuevas (no los ven los usuarios de solo lectura)
    POST /api/admin/avisos/visto     {hasta}
    POST /api/rastreo/<codigo>/archivos {dato}   (público) últimos 4 del WhatsApp o el correo -> enlaces de descarga
    GET  /descarga/<token>           (público) descarga con enlace firmado (vence en 30 días)
Correos (avisos.py): al cliente cuando cambia el estado y al equipo cuando llega una solicitud. Se activan con `tramita correo`.
Cuando el administrador crea un usuario o le pone una clave nueva, esa persona debe crear su propia clave al entrar.

Usuarios: cada persona entra con usuario y clave; los permisos (PERMISOS) deciden qué puede hacer.
«admin» toma la clave de `tramita clave` (TF_ADMIN_HASH): primer acceso y llave de emergencia.
"""
from __future__ import annotations

import csv
import hashlib
import io
import html as html_lib
import json
import os
import re
import unicodedata
import secrets
import smtplib
import sqlite3
import threading
import time
import urllib.request
from urllib.parse import quote
from collections import defaultdict, deque
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from functools import wraps
from pathlib import Path

from flask import Flask, Response, abort, g, has_app_context, jsonify, redirect, request, send_file, send_from_directory, session
from itsdangerous import BadSignature, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

import base64

import avisos
from og_imagenes import OG_IMAGENES
from og_tramites import OG_EXTRA, OG_SECTORES, OG_TRAMITES
from og_compra_vuelos import OG_COMPRA_VUELOS
from og_reserva_maletas import OG_RESERVA_MALETAS
from og_guias import OG_GUIAS
from og_oceanos_azules import OG_OCEANOS_AZULES
import push
import calculos
import cotizacion_pdf
import traducciones

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("TF_DB_PATH", BASE_DIR / "instance" / "tramitafacil.db"))
PASOS = {1: "Recibido", 2: "Verificado", 3: "En la institución", 4: "Listo"}
TONO_POR_PASO = {1: "sky", 2: "sky", 3: "amber", 4: "emerald"}

app = Flask(__name__, static_folder=None)
app.json.ensure_ascii = False  # acentos legibles en las respuestas JSON
app.json.sort_keys = False     # conserva el orden (por ejemplo, el de los permisos)
app.config["MAX_CONTENT_LENGTH"] = 26 * 1024 * 1024  # solo la subida de documentos llega a esto (ver tamano_maximo)
LIMITE_JSON = 32 * 1024  # el resto son JSON pequeños
# Sesión del panel de administración (cookie firmada, solo HTTP, solo este sitio)
app.secret_key = os.environ.get("TF_SECRET_KEY") or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict",
                  SESSION_COOKIE_SECURE=os.environ.get("TF_COOKIE_SEGURA", "0") == "1",
                  SESSION_COOKIE_NAME="tf_admin", PERMANENT_SESSION_LIFETIME=timedelta(hours=12))


# ---------------------------------------------------------------- catálogo
_catalogo_cache = {"mtime": 0.0, "data": None}


def catalogo_base() -> dict:
    """Recarga data/catalogo.json automáticamente si cambió (no hace falta reiniciar)."""
    mtime = calculos.CATALOGO_PATH.stat().st_mtime
    if mtime != _catalogo_cache["mtime"]:
        _catalogo_cache.update(mtime=mtime, data=calculos.cargar_catalogo())
    return _catalogo_cache["data"]


_catalogo_precios = {"clave": None, "data": None}


def precios_guardados() -> dict[str, tuple[float, float]]:
    """Precios cambiados desde el panel (tabla `precios`): {servicio: (tasa, honorario)}."""
    try:
        if has_app_context():
            rows = get_db().execute("SELECT servicio_id, tax, fee FROM precios").fetchall()
        else:
            if not DB_PATH.exists():
                return {}
            with sqlite3.connect(DB_PATH) as db:
                db.executescript(SCHEMA)
                rows = db.execute("SELECT servicio_id, tax, fee FROM precios").fetchall()
    except sqlite3.Error:
        return {}
    return {r[0]: (r[1], r[2]) for r in rows}


def ocultos_guardados() -> set[str]:
    """Servicios marcados como ocultos desde el panel (tabla `servicios_ocultos`): conjunto de servicio_id."""
    try:
        if has_app_context():
            rows = get_db().execute("SELECT servicio_id FROM servicios_ocultos WHERE oculto=1").fetchall()
        else:
            if not DB_PATH.exists():
                return set()
            with sqlite3.connect(DB_PATH) as db:
                db.executescript(SCHEMA)
                rows = db.execute("SELECT servicio_id FROM servicios_ocultos WHERE oculto=1").fetchall()
    except sqlite3.Error:
        return set()
    return {r[0] for r in rows}


def incluye_guardados() -> dict[str, tuple[list[str], str]]:
    """Lo que incluye el precio, cambiado desde el panel (tabla `servicios_incluye`): {servicio_id: (lista, destacado)}."""
    sql = "SELECT servicio_id, incluye, destacado FROM servicios_incluye"
    try:
        if has_app_context():
            rows = get_db().execute(sql).fetchall()
        else:
            if not DB_PATH.exists():
                return {}
            with sqlite3.connect(DB_PATH) as db:
                db.executescript(SCHEMA)
                rows = db.execute(sql).fetchall()
    except sqlite3.Error:
        return {}
    out = {}
    for sid, inc, dest in rows:
        try:
            lista = [str(x) for x in json.loads(inc) if str(x).strip()]
        except (ValueError, TypeError):
            continue
        out[sid] = (lista, dest or "")
    return out


def _entero(v: float):
    return int(v) if float(v).is_integer() else v


_catalogo_publico = {"clave": None, "data": None}


def catalogo() -> dict:
    """Catálogo con los precios del panel aplicados y servicios ocultos marcados (admin ve todo)."""
    base = catalogo_base()
    guardados = {k: v for k, v in precios_guardados().items() if k in base["servicios"]}
    ocultos = ocultos_guardados()
    incluye = {k: v for k, v in incluye_guardados().items() if k in base["servicios"]}
    if not guardados and not ocultos and not incluye:
        return base
    clave = (_catalogo_cache["mtime"], tuple(sorted(guardados.items())), frozenset(ocultos),
             tuple(sorted((k, tuple(l), d) for k, (l, d) in incluye.items())))
    if _catalogo_precios["clave"] != clave:
        servicios = dict(base["servicios"])
        for sid, (tax, fee) in guardados.items():
            servicios[sid] = {**servicios[sid], "tax": _entero(tax), "fee": _entero(fee)}
        for sid, (lista, dest) in incluye.items():
            servicios[sid] = {**servicios[sid], "incluye": lista, "destacado": dest}
        for sid in ocultos:
            if sid in servicios:
                servicios[sid] = {**servicios[sid], "oculto": True}
        _catalogo_precios.update(clave=clave, data={**base, "servicios": servicios})
    return _catalogo_precios["data"]


def catalogo_publico() -> dict:
    """Catálogo público: servicios ocultos no aparecen."""
    cat = catalogo()
    ocultos = {sid for sid, s in cat["servicios"].items() if s.get("oculto")}
    if not ocultos:
        return cat
    clave = (id(cat), frozenset(ocultos))
    if _catalogo_publico["clave"] != clave:
        _catalogo_publico.update(clave=clave, data={**cat, "servicios": {k: v for k, v in cat["servicios"].items() if not v.get("oculto")}})
    return _catalogo_publico["data"]


# ---------------------------------------------------------------- base de datos
SCHEMA = """
CREATE TABLE IF NOT EXISTS solicitudes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT UNIQUE NOT NULL,
    nombre TEXT NOT NULL,
    pais TEXT NOT NULL,
    servicio TEXT NOT NULL,
    contacto TEXT NOT NULL,
    mensaje TEXT,
    moneda TEXT,
    total_estimado REAL,
    creado TEXT NOT NULL,
    idioma TEXT,
    pais_detalle TEXT
);
CREATE TABLE IF NOT EXISTS tramites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL,
    servicio_id TEXT,
    titulo TEXT NOT NULL,
    paso INTEGER NOT NULL DEFAULT 1,
    estado TEXT NOT NULL,
    detalle TEXT NOT NULL,
    precio REAL,
    actualizado TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tramites_codigo ON tramites (codigo);
CREATE TABLE IF NOT EXISTS seguimiento (
    codigo TEXT PRIMARY KEY,
    servicio TEXT NOT NULL,
    cliente TEXT NOT NULL,
    paso INTEGER NOT NULL DEFAULT 1,
    estado TEXT NOT NULL,
    detalle TEXT NOT NULL,
    actualizado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS precios (
    servicio_id TEXT PRIMARY KEY,
    tax REAL NOT NULL,
    fee REAL NOT NULL,
    actualizado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS precios_historial (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    servicio_id TEXT NOT NULL,
    tax_antes REAL, fee_antes REAL,
    tax REAL NOT NULL, fee REAL NOT NULL,
    fecha TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pagos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL,
    tipo TEXT NOT NULL,
    monto REAL NOT NULL,
    metodo TEXT,
    fecha TEXT NOT NULL,
    nota TEXT,
    creado TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pagos_codigo ON pagos (codigo);
CREATE TABLE IF NOT EXISTS notas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL,
    texto TEXT NOT NULL,
    creado TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_notas_codigo ON notas (codigo);
CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario TEXT UNIQUE NOT NULL,
    nombre TEXT NOT NULL,
    hash TEXT NOT NULL,
    permisos TEXT NOT NULL,
    activo INTEGER NOT NULL DEFAULT 1,
    version INTEGER NOT NULL DEFAULT 1,
    creado TEXT NOT NULL,
    ultimo_acceso TEXT
);
CREATE TABLE IF NOT EXISTS actividad (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario TEXT,
    accion TEXT NOT NULL,
    codigo TEXT,
    detalle TEXT,
    fecha TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_actividad_codigo ON actividad (codigo);
CREATE TABLE IF NOT EXISTS archivos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL,
    nombre TEXT NOT NULL,
    archivo TEXT NOT NULL,
    tipo TEXT NOT NULL,
    tamano INTEGER NOT NULL,
    creado TEXT NOT NULL,
    usuario TEXT,
    nota TEXT,
    clase TEXT NOT NULL DEFAULT 'entrega',
    estado TEXT NOT NULL DEFAULT '',
    revisado_por TEXT,
    motivo TEXT
);
CREATE INDEX IF NOT EXISTS idx_archivos_codigo ON archivos (codigo);
CREATE TABLE IF NOT EXISTS avisos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario TEXT,
    tipo TEXT NOT NULL,
    titulo TEXT NOT NULL,
    detalle TEXT,
    codigo TEXT,
    creado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS correos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT,
    para TEXT NOT NULL,
    asunto TEXT NOT NULL,
    tipo TEXT NOT NULL,
    estado TEXT NOT NULL,
    error TEXT,
    fecha TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_correos_codigo ON correos (codigo);
CREATE TABLE IF NOT EXISTS mensajes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    servicio_id TEXT NOT NULL DEFAULT '',
    paso INTEGER NOT NULL,
    texto TEXT NOT NULL,
    orden REAL NOT NULL,
    actualizado TEXT NOT NULL,
    usuario TEXT
);
CREATE INDEX IF NOT EXISTS idx_mensajes ON mensajes (servicio_id, paso, orden);
CREATE TABLE IF NOT EXISTS comprobantes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL,
    nombre TEXT NOT NULL,
    archivo TEXT NOT NULL,
    tipo TEXT NOT NULL,
    tamano INTEGER NOT NULL,
    monto REAL,
    moneda TEXT NOT NULL DEFAULT 'DOP',
    metodo TEXT,
    nota TEXT,
    creado TEXT NOT NULL,
    estado TEXT NOT NULL DEFAULT 'nuevo',
    via_whatsapp INTEGER NOT NULL DEFAULT 0,
    pago_id INTEGER,
    revisado_por TEXT,
    revisado_en TEXT,
    motivo TEXT
);
CREATE INDEX IF NOT EXISTS idx_comprobantes_codigo ON comprobantes (codigo);
CREATE TABLE IF NOT EXISTS push_subs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id INTEGER NOT NULL,
    endpoint TEXT UNIQUE NOT NULL,
    p256dh TEXT NOT NULL,
    auth TEXT NOT NULL,
    creado TEXT NOT NULL,
    dispositivo TEXT
);
CREATE TABLE IF NOT EXISTS ajustes (
    clave TEXT PRIMARY KEY,
    valor TEXT
);
CREATE TABLE IF NOT EXISTS servicios_ocultos (
    servicio_id TEXT PRIMARY KEY,
    oculto INTEGER NOT NULL DEFAULT 1,
    actualizado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS servicios_incluye (
    servicio_id TEXT PRIMARY KEY,
    incluye TEXT NOT NULL,
    destacado TEXT NOT NULL DEFAULT '',
    actualizado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS recordatorios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL,
    tipo TEXT NOT NULL,
    clave TEXT NOT NULL DEFAULT '',
    canal TEXT NOT NULL,
    usuario TEXT,
    fecha TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_recordatorios ON recordatorios (codigo, tipo, clave);
"""


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.executescript(SCHEMA)
        migrar(g.db)
    return g.db


def migrar(db: sqlite3.Connection) -> None:
    """Agrega columnas nuevas a bases de datos creadas con versiones anteriores."""
    cols = {r[1] for r in db.execute("PRAGMA table_info(solicitudes)")}
    for col in ("idioma", "pais_detalle", "origen", "origen_detalle", "pagina", "dispositivo"):
        if col not in cols:
            db.execute(f"ALTER TABLE solicitudes ADD COLUMN {col} TEXT")
    cols_u = {r[1] for r in db.execute("PRAGMA table_info(usuarios)")}
    if "cambiar_clave" not in cols_u:
        db.execute("ALTER TABLE usuarios ADD COLUMN cambiar_clave INTEGER NOT NULL DEFAULT 0")  # debe poner su propia clave al entrar
    if "correo" not in cols_u:
        db.execute("ALTER TABLE usuarios ADD COLUMN correo TEXT")  # para recibir avisos de solicitudes nuevas
    if "avisos_visto" not in cols_u:
        db.execute("ALTER TABLE usuarios ADD COLUMN avisos_visto INTEGER NOT NULL DEFAULT 0")
    cols_s = {r[1] for r in db.execute("PRAGMA table_info(seguimiento)")}
    for col in ("eliminado", "eliminado_por", "eliminado_motivo"):  # zafacón: fecha, quién y por qué
        if col not in cols_s:
            db.execute(f"ALTER TABLE seguimiento ADD COLUMN {col} TEXT")
    for col in ("sin_respuesta", "reabierta"):   # cotización archivada por falta de respuesta · y cuándo se volvió a abrir (fechas)
        if col not in cols_s:
            db.execute(f"ALTER TABLE seguimiento ADD COLUMN {col} TEXT")
    cols_t = {r[1] for r in db.execute("PRAGMA table_info(tramites)")}
    for col in ("entrega_prometida", "motivo_atraso"):   # fecha prometida al cliente (AAAA-MM-DD) y por qué se movió
        if col not in cols_t:
            db.execute(f"ALTER TABLE tramites ADD COLUMN {col} TEXT")
    cols_p = {r[1] for r in db.execute("PRAGMA table_info(pagos)")}
    if "estado" not in cols_p:  # los pagos de antes ya se daban por buenos
        db.execute("ALTER TABLE pagos ADD COLUMN estado TEXT NOT NULL DEFAULT 'confirmado'")
    for col in ("registrado_por", "validado_por", "validado_en", "motivo"):
        if col not in cols_p:
            db.execute(f"ALTER TABLE pagos ADD COLUMN {col} TEXT")
    if "usuario" not in {r[1] for r in db.execute("PRAGMA table_info(avisos)")}:
        db.execute("ALTER TABLE avisos ADD COLUMN usuario TEXT")   # quién lo provocó (no se le avisa a sí mismo)
    cols_a = {r[1] for r in db.execute("PRAGMA table_info(archivos)")}
    if "nota" not in cols_a:
        db.execute("ALTER TABLE archivos ADD COLUMN nota TEXT")   # qué documento es (p. ej. «Cédula»)
    if "clase" not in cols_a:   # los de antes eran todos para entregar al cliente
        db.execute("ALTER TABLE archivos ADD COLUMN clase TEXT NOT NULL DEFAULT 'entrega'")
    if "estado" not in cols_a:
        db.execute("ALTER TABLE archivos ADD COLUMN estado TEXT NOT NULL DEFAULT ''")
    for col in ("revisado_por", "motivo"):
        if col not in cols_a:
            db.execute(f"ALTER TABLE archivos ADD COLUMN {col} TEXT")
    if "comprobante_id" not in cols_p:
        db.execute("ALTER TABLE pagos ADD COLUMN comprobante_id INTEGER")  # comprobante del cliente que respalda el pago
    if "via_whatsapp" not in cols_p:
        db.execute("ALTER TABLE pagos ADD COLUMN via_whatsapp INTEGER NOT NULL DEFAULT 0")   # el comprobante llegó por WhatsApp
    cols_c = {r[1] for r in db.execute("PRAGMA table_info(comprobantes)")}
    if "revisado_en" not in cols_c:
        db.execute("ALTER TABLE comprobantes ADD COLUMN revisado_en TEXT")
    if "avisar_cliente" not in cols_c:
        db.execute("ALTER TABLE comprobantes ADD COLUMN avisar_cliente INTEGER NOT NULL DEFAULT 1")
    if "avisar_cliente" not in cols_p:
        db.execute("ALTER TABLE pagos ADD COLUMN avisar_cliente INTEGER NOT NULL DEFAULT 1")
    if "pago_wa" not in cols_s:
        db.execute("ALTER TABLE seguimiento ADD COLUMN pago_wa TEXT")   # el cliente avisó que paga por WhatsApp
    if "docs_pedidos" not in cols_s:
        db.execute("ALTER TABLE seguimiento ADD COLUMN docs_pedidos TEXT")   # documentos que el gestor pide a este cliente (lista JSON)
    for col in ("archivos_liberados", "archivos_liberados_por"):    # desbloqueo manual de los archivos finales (solo administración)
        if col not in cols_s:
            db.execute(f"ALTER TABLE seguimiento ADD COLUMN {col} TEXT")
    if "docs" not in {r[1] for r in db.execute("PRAGMA table_info(tramites)")}:
        db.execute("ALTER TABLE tramites ADD COLUMN docs TEXT")  # documentos recibidos (lista JSON)
    # Expedientes de antes de "varios trámites por código": cada uno pasa a tener su trámite
    db.execute("""INSERT INTO tramites (codigo, servicio_id, titulo, paso, estado, detalle, precio, actualizado)
                  SELECT s.codigo, o.servicio, s.servicio, s.paso, s.estado, s.detalle, NULL, s.actualizado
                  FROM seguimiento s LEFT JOIN solicitudes o ON o.codigo = s.codigo
                  WHERE NOT EXISTS (SELECT 1 FROM tramites t WHERE t.codigo = s.codigo)""")
    db.commit()


# ---------------------------------------------------------------- trámites de un expediente
DETALLE_INICIAL = "Recibimos tu solicitud. Un gestor te contactará para validar documentos y pago."


def tramites_de(db: sqlite3.Connection, codigo: str) -> list[dict]:
    rows = db.execute("SELECT * FROM tramites WHERE codigo=? ORDER BY id", (codigo,)).fetchall()
    return [{**dict(r), "tono": TONO_POR_PASO.get(r["paso"], "sky"), "docs": _lista_json(r["docs"]),
             "atraso_dias": atraso_dias(r["paso"], r["entrega_prometida"])} for r in rows]


def _lista_json(texto) -> list:
    try:
        v = json.loads(texto or "[]")
        return v if isinstance(v, list) else []
    except (TypeError, ValueError):
        return []


def agregar_tramite(db: sqlite3.Connection, codigo: str, servicio_id: str | None, titulo: str,
                    precio: float | None, ts: str, detalle: str = DETALLE_INICIAL) -> int:
    cur = db.execute("INSERT INTO tramites (codigo, servicio_id, titulo, paso, estado, detalle, precio, actualizado)"
                     " VALUES (?,?,?,?,?,?,?,?)", (codigo, servicio_id, titulo, 1, "Solicitud Recibida", detalle, precio, ts))
    return cur.lastrowid


def recalcular(db: sqlite3.Connection, codigo: str) -> None:
    """Resumen general del expediente a partir de sus trámites (lo que ve el cliente arriba)."""
    items = tramites_de(db, codigo)
    if not items:
        return
    n = len(items)
    reciente = max(items, key=lambda t: t["actualizado"])
    if n == 1:
        t = items[0]
        servicio, paso, estado, detalle = t["titulo"], t["paso"], t["estado"], t["detalle"]
    else:
        listos = sum(1 for t in items if t["paso"] == 4)
        servicio, paso = f"{n} trámites", min(t["paso"] for t in items)
        if listos == n:
            estado, detalle = "Completado", "¡Todos tus trámites están listos!"
        else:
            estado = f"{listos} de {n} listos"
            detalle = f"{reciente['titulo']}: {reciente['detalle']}"
    db.execute("UPDATE seguimiento SET servicio=?, paso=?, estado=?, detalle=?, actualizado=? WHERE codigo=?",
               (servicio, paso, estado, detalle, reciente["actualizado"], codigo))


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def ahora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------- utilidades
_hits: dict[str, deque] = defaultdict(deque)


def limitar(clave: str, maximo: int, ventana_s: int) -> bool:
    """Límite simple en memoria por IP. True si se superó el límite."""
    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "?").split(",")[0].strip()
    q, t = _hits[f"{clave}:{ip}"], time.time()
    while q and t - q[0] > ventana_s:
        q.popleft()
    if len(q) >= maximo:
        return True
    q.append(t)
    return False


def error(msg: str, status: int = 400):
    return jsonify({"ok": False, "error": msg}), status


def cuerpo_json() -> dict:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def numero(valor) -> float | None:
    try:
        return float(str(valor).replace(",", ""))
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- tasas de cambio
_tasas_cache = {"t": 0.0, "data": None}
TASAS_TTL = 6 * 3600


def obtener_tasas() -> dict:
    """Tasas en vivo (open.er-api.com, sin clave) con caché de 6 h; si falla, las de respaldo."""
    if _tasas_cache["data"] and time.time() - _tasas_cache["t"] < TASAS_TTL:
        return _tasas_cache["data"]
    cfg = catalogo()["config"]
    data = {"DOP": 1, **cfg["tasas_respaldo"], "fuente": "respaldo", "fecha": cfg["tasas_fecha"]}
    if os.environ.get("TF_TASAS_EN_VIVO", "1") == "1":
        try:
            with urllib.request.urlopen("https://open.er-api.com/v6/latest/DOP", timeout=5) as r:
                rates = json.load(r)["rates"]
            data = {"DOP": 1, "USD": rates["USD"], "EUR": rates["EUR"], "fuente": "en vivo",
                    "fecha": datetime.now().strftime("%d/%m/%Y")}
        except Exception:  # sin internet o servicio caído: usamos respaldo
            pass
    _tasas_cache.update(t=time.time(), data=data)
    return data


# ---------------------------------------------------------------- correos y avisos
def anotar_correo(codigo: str | None, para: list[str], asunto: str, tipo: str):
    """Anota el correo como «enviando» y devuelve la función que guarda cómo terminó (corre en otro hilo)."""
    db = get_db()
    cid = db.execute("INSERT INTO correos (codigo, para, asunto, tipo, estado, fecha) VALUES (?,?,?,?,?,?)",
                     (codigo, ", ".join(para), asunto[:200], tipo, "enviando", ahora())).lastrowid
    db.commit()
    ruta = DB_PATH

    def terminar(ok: bool, err: str) -> None:
        con = sqlite3.connect(ruta)
        try:
            con.execute("UPDATE correos SET estado=?, error=? WHERE id=?", ("enviado" if ok else "fallido", err or None, cid))
            con.commit()
        finally:
            con.close()
        if not ok:
            app.logger.warning("Correo %s no enviado: %s", cid, err)
    return terminar


def correos_equipo(db: sqlite3.Connection) -> list[str]:
    """A quién avisar de una solicitud nueva: usuarios activos que trabajan expedientes (no los de solo lectura)."""
    lista = [r["correo"] for r in db.execute("SELECT correo, permisos FROM usuarios WHERE activo=1 AND correo IS NOT NULL AND correo<>''")
             if "expedientes" in _permisos(r["permisos"])]
    if os.environ.get("NOTIFY_TO"):
        lista.append(os.environ["NOTIFY_TO"])
    return [c for c in lista if avisos.valido(c)]


def notificar_solicitud(datos: dict) -> None:
    """Solicitud nueva: queda un aviso en el panel (campana) y llega un correo al equipo."""
    db = get_db()
    titulo = f"Nueva solicitud: {datos['servicio_titulo']}"
    db.execute("INSERT INTO avisos (tipo, titulo, detalle, codigo, creado, usuario) VALUES (?,?,?,?,?,?)",
               ("solicitud", titulo[:200], f"{datos['nombre']} · {datos['pais']}"[:200], datos["codigo"], ahora(), None))
    db.commit()
    notificar_push(db, lambda perms: "expedientes" in perms, titulo, f"{datos['nombre']} · {datos['pais']} · {datos['codigo']}", datos["codigo"])
    para = correos_equipo(db)
    if not para or not avisos.configurado():
        return
    texto, html_ = avisos.plantilla(
        titulo, "Hola, equipo:", ["Llegó una solicitud nueva desde la página. Entra al panel para atenderla."],
        datos=[("Trámite", datos["servicio_titulo"]), ("Código", datos["codigo"]), ("Cliente", datos["nombre"]),
               ("Desde", datos["pais"]), ("Contacto", datos["contacto"]), ("Total estimado", datos["total_estimado"]),
               ("Llegó por", datos["origen"])] + ([("Nota del cliente", datos["mensaje"])] if datos.get("mensaje") else []),
        boton=("Abrir el panel", f"{avisos.sitio()}/admin"),
        pie="Aviso interno del panel de TramitaFácil RD. Lo reciben los usuarios que gestionan expedientes.")
    avisos.enviar(para, f"{titulo} · {datos['codigo']}", texto, html_,
                  al_terminar=anotar_correo(datos["codigo"], para, titulo, "equipo"))


# ---------------------------------------------------------------- documentos para entregar al cliente
TIPOS_ARCHIVO = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
MAX_ARCHIVO = 10 * 1024 * 1024
MAX_ARCHIVOS_CODIGO = 20
DIAS_ENLACE = 30


def carpeta_archivos() -> Path:
    return Path(os.environ.get("TF_ARCHIVOS") or DB_PATH.parent / "archivos")


def _firmador() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(app.secret_key, salt="tf-descarga")


def enlace_descarga(archivo_id: int) -> str:
    return f"{avisos.sitio()}/descarga/{_firmador().dumps({'a': archivo_id})}"


def _es_tipo_real(cabeza: bytes, ext: str) -> bool:
    """Revisa los primeros bytes: que un .pdf sea de verdad un PDF, etc."""
    if ext == ".pdf":
        return cabeza.startswith(b"%PDF")
    if ext in (".jpg", ".jpeg"):
        return cabeza.startswith(b"\xff\xd8\xff")
    if ext == ".png":
        return cabeza.startswith(b"\x89PNG\r\n\x1a\n")
    if ext == ".webp":
        return cabeza[:4] == b"RIFF" and cabeza[8:12] == b"WEBP"
    return False


CLASES_ARCHIVO = ("entrega", "recibido")   # entrega: va al cliente · recibido: lo mandó el cliente, uso interno


def archivos_de(db: sqlite3.Connection, codigo: str, clase: str = "entrega") -> list[dict]:
    return [dict(r) for r in db.execute(
        "SELECT id, nombre, tipo, tamano, creado, usuario, archivo, clase, estado, revisado_por, motivo, nota"
        " FROM archivos WHERE codigo=? AND clase=? ORDER BY id", (codigo, clase))]


def contacto_coincide(contacto: str, dato: str) -> bool:
    """El cliente demuestra que es él: los últimos 4 dígitos de su WhatsApp o su correo completo."""
    dato = str(dato or "").strip().lower()
    if "@" in dato:
        return bool(dato) and dato == avisos.correo_de(contacto)
    dig = re.sub(r"\D", "", dato)
    partes = [re.sub(r"\D", "", x) for x in str(contacto or "").split("·") if "@" not in x]
    return len(dig) >= 4 and any(len(p) >= 7 and p.endswith(dig[-4:]) for p in partes)


# ---------------------------------------------------------------- de dónde llega cada solicitud
ORIGENES = {  # palabra en utm_source o en el sitio que envió la visita -> categoría
    "instagram": ("instagram", "ig"), "facebook": ("facebook", "fb", "fbclid"), "whatsapp": ("whatsapp", "wa.me", "wa"),
    "google": ("google",), "tiktok": ("tiktok",), "youtube": ("youtube", "youtu.be"), "bing": ("bing",),
    "x": ("twitter", "t.co", "x.com", "x"), "referido": ("referido",), "app": ("app",), "directo": ("directo", "direct"),
}


def clasificar_origen(texto: str) -> str:
    t = (texto or "").lower().strip()
    if not t:
        return "directo"
    for cat, palabras in ORIGENES.items():
        for w in palabras:
            if t == w or (len(w) > 3 and w in t):
                return cat
    return "otro"


def tipo_dispositivo(ua: str) -> str:
    ua = ua or ""
    if re.search(r"iPad|Tablet", ua):
        return "tablet"
    return "movil" if re.search(r"Mobi|Android|iPhone|iPod", ua) else "escritorio"


def nombre_pagina(ruta: str) -> str:
    n = (ruta or "").strip().split("?")[0].strip("/").rsplit("/", 1)[-1].removesuffix(".html")
    return "inicio" if n in ("", "index") else (n if n in PAGINAS else "otra")


# ---------------------------------------------------------------- API
@app.get("/api/salud")
def salud():
    return jsonify({"ok": True, "servicio": "TramitaFácil RD", "hora": ahora()})


@app.get("/api/catalogo")
def api_catalogo():
    return jsonify(catalogo_publico())


@app.get("/api/precios")
def api_precios():
    """Precios cambiados desde el panel; la página los aplica encima de data.js. No incluye servicios ocultos."""
    base = catalogo_base()["servicios"]
    ocultos = ocultos_guardados()
    return jsonify({"ok": True,
                    "precios": {k: {"tax": _entero(t), "fee": _entero(f)}
                                for k, (t, f) in precios_guardados().items() if k in base and k not in ocultos},
                    "incluye": {k: {"incluye": l, "destacado": d}
                                for k, (l, d) in incluye_guardados().items() if k in base and k not in ocultos},
                    "ocultos": sorted(ocultos & base.keys())})


@app.get("/api/servicio/<sid>")
def api_servicio(sid: str):
    """Contenido propio de un trámite, para cuando el visitante cambia de servicio sin recargar la página."""
    serv = catalogo_publico()["servicios"].get(sid)
    if not serv:
        return error("Ese trámite no existe.", 404)
    return jsonify({"ok": True, "id": sid, "titulo": serv["title"], "faq": _faq_servicio(serv, sid, catalogo_publico()),
                    "resumen": _resumen_servicio(serv, catalogo_publico()),
                    "guias": _bloque_guias(sid, serv)})


@app.get("/api/tasas")
def api_tasas():
    return jsonify(obtener_tasas())


@app.post("/api/cotizar")
def api_cotizar():
    d = cuerpo_json()
    try:
        tasas = obtener_tasas()
        res = calculos.cotizar(catalogo_publico(), str(d.get("servicio", "")), bool(d.get("express")),
                               bool(d.get("envio")), str(d.get("moneda", "DOP")),
                               {k: tasas[k] for k in ("USD", "EUR")})
    except ValueError as exc:
        return error(str(exc))
    for parte in ("tasas_oficiales", "honorarios", "itbis"):
        res.pop(parte, None)   # lo que cuesta cada parte lo ve solo el panel: al público, el total
    return jsonify({"ok": True, **res})


@app.post("/api/ipi")
def api_ipi():
    try:
        return jsonify({"ok": True, **calculos.calcular_ipi(numero(cuerpo_json().get("valor")),
                                                            catalogo()["config"]["ipi_exencion"])})
    except (ValueError, TypeError) as exc:
        return error(str(exc) or "Valor inválido.")


@app.post("/api/traspaso")
def api_traspaso():
    cfg = catalogo()["config"]
    try:
        return jsonify({"ok": True, **calculos.calcular_traspaso(numero(cuerpo_json().get("valor")),
                                                                 cfg["traspaso_tasa"], cfg["traspaso_cargos"])})
    except (ValueError, TypeError) as exc:
        return error(str(exc) or "Valor inválido.")


def docs_pedidos_de(db: sqlite3.Connection, codigo: str) -> list[str]:
    """Documentos específicos que el gestor le pidió a este cliente, además de la lista del trámite."""
    r = db.execute("SELECT docs_pedidos FROM seguimiento WHERE codigo=?", (codigo,)).fetchone()
    return _lista_json(r["docs_pedidos"]) if r else []


@app.get("/api/rastreo/<codigo>")
def api_rastreo(codigo: str):
    if limitar("rastreo", 30, 60):
        return error("Demasiadas consultas. Intenta en un minuto.", 429)
    codigo = codigo.strip().upper()[:12]
    row = get_db().execute("SELECT * FROM seguimiento WHERE codigo = ? AND eliminado IS NULL", (codigo,)).fetchone()
    if row:
        cat_ = catalogo()
        # Lo que el propio cliente ya nos envió desde la página: aunque todavía no lo hayamos
        # marcado en la checklist, él debe ver que llegó (y no volver a mandarlo).
        enviados = {str(r["nota"] or "").strip() for r in get_db().execute(
            "SELECT nota FROM archivos WHERE codigo=? AND clase='recibido' AND usuario='cliente'", (codigo,))}
        enviados.discard("")
        subidos = [{"cual": r["nota"] or "", "nombre": r["nombre"], "estado": r["estado"]} for r in get_db().execute(
            "SELECT nota, nombre, estado FROM archivos WHERE codigo=? AND clase='recibido' AND usuario='cliente' ORDER BY id", (codigo,))]
        validados = {s_["cual"] for s_ in subidos if s_["estado"] == "validado"}
        extra = [{"nombre": x, "recibido": x in validados, "enviado": x in enviados} for x in docs_pedidos_de(get_db(), codigo)]
        pedidos, items = [x["nombre"] for x in extra if not x["recibido"]], []
        for t in tramites_de(get_db(), codigo):
            lista = (cat_["checklists"].get(t["servicio_id"]) or {}).get("items", [])
            recibidos = set(t["docs"])
            items.append({"service": t["titulo"], "step": t["paso"], "statusText": t["estado"], "detail": t["detalle"],
                          "tone": t["tono"], "updated": t["actualizado"],
                          "docs": [{"nombre": x, "recibido": x in recibidos, "enviado": x in enviados} for x in lista]})
            pedidos += [x for x in lista if x not in recibidos]
        return jsonify({"ok": True, "codigo": codigo, "service": row["servicio"], "client": row["cliente"],
                        "step": row["paso"], "statusText": row["estado"], "detail": row["detalle"],
                        "tone": TONO_POR_PASO.get(row["paso"], "sky"), "updated": row["actualizado"], "items": items,
                        "archivos": get_db().execute("SELECT COUNT(*) FROM archivos WHERE codigo=? AND clase='entrega'", (codigo,)).fetchone()[0],
                        **estado_pago_cliente(get_db(), codigo), "falta_pagar": falta_por_pagar(get_db(), codigo),
                        "saldo": saldo_cliente(get_db(), codigo),
                        "archivos_bloqueados": not archivos_desbloqueados(get_db(), codigo),
                        "pide_docs": sorted(set(pedidos)), "docs_extra": extra, "docs_subidos": subidos,
                        "docs_enviados": get_db().execute(
                            "SELECT COUNT(*) FROM archivos WHERE codigo=? AND clase='recibido' AND usuario='cliente'", (codigo,)).fetchone()[0],
                        "docs_nombres": sorted(enviados)})
    demo = catalogo()["rastreo_demo"].get(codigo)
    if demo:
        return jsonify({"ok": True, "codigo": codigo, **demo, "demo": True})
    return error("No encontramos ningún expediente con ese código.", 404)


def estado_pago_cliente(db: sqlite3.Connection, codigo: str) -> dict:
    """Lo que ve el cliente: esperando confirmación, rechazado (con el motivo) o confirmado."""
    pagos = db.execute("SELECT estado, validado_en, motivo, avisar_cliente FROM pagos WHERE codigo=?", (codigo,)).fetchall()
    comps = db.execute("SELECT estado, revisado_en, creado, motivo, avisar_cliente FROM comprobantes WHERE codigo=?", (codigo,)).fetchall()
    if any(p["estado"] == "pendiente" for p in pagos) or any(c["estado"] == "nuevo" for c in comps):
        return {"pago": "por_confirmar", "pago_motivo": ""}
    # (cuándo, prioridad, motivo): si coinciden en el tiempo, pesa más el rechazo de un pago que el de un comprobante
    rechazos = [((p["validado_en"] or ""), 1, (p["motivo"] or "")) for p in pagos if p["estado"] == "rechazado" and p["avisar_cliente"]]
    rechazos += [((c["revisado_en"] or c["creado"] or ""), 0, (c["motivo"] or "")) for c in comps
                 if c["estado"] == "descartado" and c["avisar_cliente"]]
    confirmados = [(p["validado_en"] or "") for p in pagos if p["estado"] == "confirmado"]
    if rechazos:
        cuando, _, motivo = max(rechazos, key=lambda x: (x[0], x[1]))
        if not any(c >= cuando for c in confirmados):   # si después le confirmamos un pago, ya no se le alarma
            return {"pago": "rechazado", "pago_motivo": motivo}
    if confirmados:
        return {"pago": "confirmado", "pago_motivo": ""}
    return {"pago": None, "pago_motivo": ""}


def saldo_cliente(db: sqlite3.Connection, codigo: str) -> dict:
    """Cuánto cuesta, cuánto lleva pagado y cuánto le falta (lo que ve el cliente en Rastrear)."""
    total = db.execute("SELECT SUM(precio) FROM tramites WHERE codigo=?", (codigo,)).fetchone()[0]
    pagado = db.execute("SELECT COALESCE(SUM(monto), 0) FROM pagos WHERE codigo=? AND estado='confirmado'",
                        (codigo,)).fetchone()[0] or 0
    if total is None:                      # sin precio puesto todavía no se puede decir nada de montos
        return {"total": None, "pagado": pagado, "falta": None, "pct": None}
    falta = max(0, round(total - pagado, 2))
    pct = 100 if total <= 0 else max(0, min(100, round(pagado / total * 100)))
    # pago inicial: la tasa oficial + el ITBIS completo (o la mitad, si es más); el resto, cuando el trámite esté listo
    cat = catalogo()
    comp = calculos.composicion([dict(t) for t in db.execute("SELECT servicio_id, precio FROM tramites WHERE codigo=?", (codigo,))],
                                cat["servicios"], cat["config"])
    inicial = min(total, comp["inicial"])   # suma del pago inicial de cada trámite (calculos.composicion)
    return {"total": total, "pagado": pagado, "falta": falta, "pct": pct,
            "mitad": inicial, "inicial": inicial, "falta_mitad": max(0, round(inicial - pagado, 2))}


def archivos_desbloqueados(db: sqlite3.Connection, codigo: str) -> bool:
    """Los archivos finales se entregan cuando administración confirmó todo el pago, o los desbloqueó a mano."""
    fila = db.execute("SELECT archivos_liberados FROM seguimiento WHERE codigo=?", (codigo,)).fetchone()
    if fila and fila["archivos_liberados"]:
        return True
    return not falta_por_pagar(db, codigo)


def falta_por_pagar(db: sqlite3.Connection, codigo: str) -> bool:
    """¿Al cliente todavía le queda saldo? Si no, ya no se le pide otro comprobante.
    Cuando administración confirma el pago final (saldo 50%), el cliente queda al día."""
    if db.execute("SELECT 1 FROM pagos WHERE codigo=? AND tipo='saldo' AND estado='confirmado' LIMIT 1", (codigo,)).fetchone():
        return False
    s = saldo_cliente(db, codigo)
    return True if s["total"] is None else s["falta"] > 0


@app.post("/api/rastreo/<codigo>/archivos")
def api_rastreo_archivos(codigo: str):
    """{dato}: últimos 4 dígitos del WhatsApp o el correo del cliente -> enlaces para descargar sus documentos."""
    if limitar("verificar", 8, 600):
        return error("Demasiados intentos. Espera unos minutos.", 429)
    codigo = codigo.strip().upper()[:12]
    db = get_db()
    sol = db.execute("SELECT o.contacto FROM solicitudes o JOIN seguimiento s ON s.codigo = o.codigo"
                     " WHERE o.codigo=? AND s.eliminado IS NULL", (codigo,)).fetchone()
    if not sol or not contacto_coincide(sol["contacto"], cuerpo_json().get("dato", "")):
        return error("Los datos no coinciden con este expediente.", 403)
    if not archivos_desbloqueados(db, codigo):
        return error("Tus archivos se desbloquean cuando administración confirme el pago del 50% restante.", 423)
    lista = [{"nombre": a["nombre"], "tamano": a["tamano"], "url": enlace_descarga(a["id"])} for a in archivos_de(db, codigo)]
    return jsonify({"ok": True, "archivos": lista})


@app.get("/descarga/<token>")
def descarga(token: str):
    try:
        datos = _firmador().loads(token, max_age=DIAS_ENLACE * 86400)
    except BadSignature:
        return Response("Este enlace no es válido o ya venció. Descarga tus documentos en la página de rastreo con tu código.",
                        status=410, mimetype="text/plain")
    r = get_db().execute("SELECT a.* FROM archivos a JOIN seguimiento s ON s.codigo = a.codigo"
                         " WHERE a.id=? AND a.clase='entrega' AND s.eliminado IS NULL", (int(datos.get("a", 0)),)).fetchone()
    ruta = carpeta_archivos() / r["archivo"] if r else None
    if r and not archivos_desbloqueados(get_db(), r["codigo"]):
        return Response("Tus archivos se desbloquean cuando administración confirme el pago del 50% restante. Escríbenos por WhatsApp si ya pagaste.",
                        status=423, mimetype="text/plain")
    if not r or not ruta.is_file():
        return Response("Este documento ya no está disponible. Escríbenos por WhatsApp.", status=404, mimetype="text/plain")
    resp = send_file(ruta, mimetype=r["tipo"], as_attachment=True, download_name=r["nombre"])
    resp.headers["Cache-Control"] = "private, no-store"
    resp.headers["X-Robots-Tag"] = "noindex, nofollow"
    return resp


METODOS_PAGO = ("Transferencia", "Zelle", "Remesa", "PayPal", "Tarjeta", "Efectivo", "Otro")


@app.post("/api/rastreo/<codigo>/pago-whatsapp")
def api_pago_whatsapp(codigo: str):
    """El cliente avisa que enviará el pago y el comprobante por WhatsApp. Solo deja la señal para el equipo."""
    if limitar("pago_wa", 6, 3600):
        return error("Ya recibimos tu aviso. Escríbenos por WhatsApp si necesitas algo más.", 429)
    codigo = codigo.strip().upper()[:12]
    db = get_db()
    sol = db.execute("SELECT o.nombre FROM solicitudes o JOIN seguimiento s ON s.codigo = o.codigo"
                     " WHERE o.codigo=? AND s.eliminado IS NULL", (codigo,)).fetchone()
    if not sol:
        return error("No encontramos ese expediente.", 404)
    ya = db.execute("SELECT pago_wa FROM seguimiento WHERE codigo=?", (codigo,)).fetchone()["pago_wa"]
    db.execute("UPDATE seguimiento SET pago_wa=? WHERE codigo=?", (ahora(), codigo))
    db.execute("INSERT INTO actividad (usuario, accion, codigo, detalle, fecha) VALUES (?,?,?,?,?)",
               ("cliente", "Avisó que envía el pago por WhatsApp", codigo, "", ahora()))
    db.commit()
    if not ya:   # solo se avisa la primera vez, para no repetir
        titulo = "El cliente pagará por WhatsApp"
        db.execute("INSERT INTO avisos (tipo, titulo, detalle, codigo, creado, usuario) VALUES (?,?,?,?,?,?)",
                   ("comprobante", titulo, f"{sol['nombre']} · {codigo}"[:200], codigo, ahora(), None))
        db.commit()
        avisar_equipo_correo(db, lambda perms: bool({"pagos", "validar_pagos", "usuarios"} & perms), titulo,
                             f"{sol['nombre']} · {codigo}", codigo,
                             ["El cliente avisó desde la página que enviará el pago y el comprobante por WhatsApp."])
    return jsonify({"ok": True})


@app.post("/api/rastreo/<codigo>/documento")
def api_documento_cliente(codigo: str):
    """El cliente sube un documento que le pedimos (cédula, acta, pasaporte…). Llega a «Documentos recibidos»."""
    if limitar("documento", 40, 3600):
        return error("Ya recibimos varios documentos. Si falta alguno, escríbenos por WhatsApp.", 429)
    codigo = codigo.strip().upper()[:12]
    db = get_db()
    sol = db.execute("SELECT o.contacto, o.nombre FROM solicitudes o JOIN seguimiento s ON s.codigo = o.codigo"
                     " WHERE o.codigo=? AND s.eliminado IS NULL", (codigo,)).fetchone()
    if not sol or not contacto_coincide(sol["contacto"], request.form.get("dato", "")):
        return error("Los datos no coinciden con este expediente.", 403)
    f = request.files.get("archivo")
    if not f:
        return error("Elige la foto o el PDF del documento.")
    if len(archivos_de(db, codigo, "recibido")) >= MAX_ARCHIVOS_CODIGO:
        return error("Este expediente ya tiene muchos documentos. Escríbenos por WhatsApp.")
    nombre = re.sub(r"[^\w.\- ()áéíóúñÁÉÍÓÚÑ]", "_", Path(f.filename or "documento").name)[:100] or "documento"
    ext = Path(nombre).suffix.lower()
    if ext not in TIPOS_ARCHIVO:
        return error("Sube una foto (JPG, PNG o WEBP) o un PDF.")
    datos = f.read(MAX_ARCHIVO + 1)
    if len(datos) > MAX_ARCHIVO:
        return error("El archivo pesa más de 10 MB.")
    if not _es_tipo_real(datos[:16], ext):
        return error("El archivo no parece una foto o un PDF válido.")
    cual = str(request.form.get("cual", "")).strip()[:80]
    carpeta = carpeta_archivos() / codigo
    carpeta.mkdir(parents=True, exist_ok=True)
    guardado = f"cliente-{secrets.token_hex(10)}{ext}"
    (carpeta / guardado).write_bytes(datos)
    db.execute("INSERT INTO archivos (codigo, nombre, archivo, tipo, tamano, creado, usuario, clase, estado, nota)"
               " VALUES (?,?,?,?,?,?,?,?,?,?)",
               (codigo, nombre, f"{codigo}/{guardado}", TIPOS_ARCHIVO[ext], len(datos), ahora(), "cliente", "recibido", "nuevo", cual or None))
    db.execute("INSERT INTO actividad (usuario, accion, codigo, detalle, fecha) VALUES (?,?,?,?,?)",
               ("cliente", "Envió un documento desde la página", codigo, cual or nombre, ahora()))
    titulo = f"Documento del cliente: {cual or nombre}"
    db.execute("INSERT INTO avisos (tipo, titulo, detalle, codigo, creado, usuario) VALUES (?,?,?,?,?,?)",
               ("recibido", titulo[:200], f"{sol['nombre']} · {codigo}"[:200], codigo, ahora(), None))
    db.commit()
    avisar_equipo_correo(db, lambda perms: bool({"expedientes", "pagos", "validar_pagos", "usuarios"} & perms), titulo,
                         f"{sol['nombre']} · {codigo}", codigo,
                         ["El cliente subió un documento desde la página. Está en «Documentos recibidos» del expediente, listo para revisar."])
    return jsonify({"ok": True}), 201


@app.post("/api/rastreo/<codigo>/comprobante")
def api_comprobante(codigo: str):
    """El cliente sube su comprobante de pago (opcional). Formulario: dato (últimos 4 del WhatsApp o correo), archivo, monto, metodo, nota."""
    if limitar("comprobante", 6, 3600):
        return error("Ya recibimos varios comprobantes. Si necesitas enviar otro, escríbenos por WhatsApp.", 429)
    codigo = codigo.strip().upper()[:12]
    db = get_db()
    sol = db.execute("SELECT o.contacto, o.nombre FROM solicitudes o JOIN seguimiento s ON s.codigo = o.codigo"
                     " WHERE o.codigo=? AND s.eliminado IS NULL", (codigo,)).fetchone()
    if not sol or not contacto_coincide(sol["contacto"], request.form.get("dato", "")):
        return error("Los datos no coinciden con este expediente.", 403)
    f = request.files.get("archivo")
    if not f:
        return error("Elige la foto o el PDF del comprobante.")
    monto = numero(request.form.get("monto"))
    if monto is None or not 0 < monto <= 50_000_000:
        return error("Escribe el monto que pagaste.")
    metodo = str(request.form.get("metodo", "")).strip()
    metodo = metodo if metodo in METODOS_PAGO else "Otro"
    moneda = str(request.form.get("moneda", "DOP")).upper()
    moneda = moneda if moneda in ("DOP", "USD", "EUR") else "DOP"
    simbolo = {"DOP": "RD$", "USD": "US$", "EUR": "€"}[moneda]
    if db.execute("SELECT COUNT(*) FROM comprobantes WHERE codigo=?", (codigo,)).fetchone()[0] >= 10:
        return error("Este expediente ya tiene muchos comprobantes. Escríbenos por WhatsApp.")
    nombre = re.sub(r"[^\w.\- ()áéíóúñÁÉÍÓÚÑ]", "_", Path(f.filename or "comprobante").name)[:100] or "comprobante"
    ext = Path(nombre).suffix.lower()
    if ext not in TIPOS_ARCHIVO:
        return error("Sube una foto (JPG, PNG o WEBP) o un PDF.")
    datos = f.read(MAX_ARCHIVO + 1)
    if len(datos) > MAX_ARCHIVO:
        return error("El archivo pesa más de 10 MB.")
    if not _es_tipo_real(datos[:16], ext):
        return error("El archivo no parece una foto o un PDF válido.")
    carpeta = carpeta_archivos() / codigo
    carpeta.mkdir(parents=True, exist_ok=True)
    guardado = f"comprobante-{secrets.token_hex(10)}{ext}"
    (carpeta / guardado).write_bytes(datos)
    concepto = {"inicial": "Pago inicial (50%)", "final": "Pago final (50%)", "extra": "Pago extra"}.get(str(request.form.get("concepto", "")), "")
    nota = (f"{concepto} · " if concepto else "") + str(request.form.get("nota", "")).strip()
    nota = nota.strip(" ·")[:200]
    db.execute("INSERT INTO comprobantes (codigo, nombre, archivo, tipo, tamano, monto, moneda, metodo, nota, creado) VALUES (?,?,?,?,?,?,?,?,?,?)",
               (codigo, nombre, f"{codigo}/{guardado}", TIPOS_ARCHIVO[ext], len(datos), round(monto, 2), moneda, metodo, nota, ahora()))
    db.execute("INSERT INTO actividad (usuario, accion, codigo, detalle, fecha) VALUES (?,?,?,?,?)",
               ("cliente", "Envió un comprobante de pago", codigo, f"{simbolo}{monto:,.2f} · {metodo}", ahora()))
    titulo = f"Comprobante del cliente: {simbolo}{monto:,.2f}"
    db.execute("INSERT INTO avisos (tipo, titulo, detalle, codigo, creado, usuario) VALUES (?,?,?,?,?,?)",
               ("comprobante", titulo, f"{sol['nombre']} · {metodo}"[:200], codigo, ahora(), None))
    db.commit()
    quien_cobra = lambda perms: bool({"pagos", "validar_pagos", "usuarios"} & perms)
    notificar_push(db, quien_cobra, titulo, f"{sol['nombre']} · {metodo} · {codigo}", codigo)
    para = correos_validadores(db)
    if para and avisos.configurado():
        texto, html_ = avisos.plantilla(titulo, "Hola:", ["El cliente subió su comprobante de pago desde la página. Revísalo y registra o confirma el pago en el panel."],
                                        datos=[("Código", codigo), ("Cliente", sol["nombre"]), ("Monto que indicó", f"{simbolo}{monto:,.2f}"), ("Método", metodo)]
                                        + ([("Nota", nota)] if nota else []),
                                        boton=("Revisar en el panel", f"{avisos.sitio()}/admin"), pie="Aviso interno: lo reciben administración y contabilidad.")
        avisos.enviar(para, f"{titulo} · {codigo}", texto, html_, al_terminar=anotar_correo(codigo, para, titulo, "equipo"))
    return jsonify({"ok": True}), 201


SIN_WHATSAPP = "SIN-WHATSAPP"   # marca provisional: el cliente no tiene; el equipo lo completa en el panel


@app.post("/api/solicitud")
def api_solicitud():
    if limitar("solicitud", 5, 600):
        return error("Recibimos varias solicitudes seguidas. Intenta de nuevo en unos minutos.", 429)
    d = cuerpo_json()
    if d.get("web"):  # campo trampa anti-spam (invisible para personas)
        return jsonify({"ok": True, "codigo": "RD-000000"})

    nombre = str(d.get("nombre", "")).strip()[:80]
    # WhatsApp y correo son obligatorios (para avisarle de cada avance y enviarle sus documentos)
    if "whatsapp" in d or "email" in d:
        wa_cliente = str(d.get("whatsapp", "") or "").strip()[:40]
        correo_cliente = str(d.get("email", "") or "").strip().lower()[:80]
    else:  # versiones anteriores del formulario mandaban todo junto en «contacto»
        partes = [x.strip() for x in str(d.get("contacto", "")).split("·")]
        wa_cliente = " ".join(x for x in partes if "@" not in x)[:40]
        correo_cliente = avisos.correo_de(d.get("contacto"))
    # El cliente puede no tener WhatsApp o correo: se guarda un dato provisional para que el equipo lo complete en el panel
    faltan = []
    if d.get("sin_whatsapp") and not wa_cliente:
        wa_cliente = SIN_WHATSAPP; faltan.append("SIN WHATSAPP")
    if d.get("sin_correo") and not correo_cliente:
        correo_cliente = avisos.correo_provisional("pendiente"); faltan.append("SIN CORREO")   # se completa con el código más abajo
    contacto = f"{wa_cliente} · {correo_cliente}"[:120]
    mensaje = str(d.get("mensaje", "")).strip()[:1000]
    if faltan:
        mensaje = (f"[{' / '.join(faltan)}: pedirlo por WhatsApp y completarlo en el panel] " + mensaje)[:1100]
    pais = str(d.get("pais", "")).strip()
    servicio = str(d.get("servicio", "")).strip()
    # uno o varios trámites bajo un solo código (la página manda «servicios»; los formularios viejos mandan «servicio»)
    pedidos_ids = d.get("servicios") if isinstance(d.get("servicios"), list) else [servicio]
    # un mismo trámite repetido = varias personas (familia) con su propio documento, cada una como un trámite aparte
    ids = [str(x).strip() for x in pedidos_ids if str(x).strip()]
    moneda = str(d.get("moneda", "DOP")).upper()
    idioma = str(d.get("idioma", "es"))[:2] if str(d.get("idioma", "es"))[:2] in ("es", "en", "fr") else "es"
    pais_detalle = "".join(ch for ch in str(d.get("pais_detalle", "")).upper() if ch.isalpha())[:2]
    origen_detalle = re.sub(r"[^\w.\- /:]", "", str(d.get("origen", "")))[:80]
    origen = clasificar_origen(origen_detalle)
    pagina_origen = nombre_pagina(str(d.get("pagina", "")))
    dispositivo = tipo_dispositivo(request.headers.get("User-Agent", ""))
    cat = catalogo_publico()

    if len(nombre) < 2:
        return error("Escribe tu nombre.")
    if wa_cliente != SIN_WHATSAPP and not 8 <= len(re.sub(r"\D", "", wa_cliente)) <= 15:
        return error("Escribe tu número de WhatsApp con el código de país.")
    if not avisos.provisional(correo_cliente) and not avisos.valido(correo_cliente):
        return error("Escribe un correo electrónico válido.")
    if pais not in calculos.PAISES_VALIDOS:
        return error("Selecciona desde dónde nos escribes.")
    if not ids or any(x not in cat["servicios"] for x in ids):
        return error("Selecciona un trámite válido.")
    if any(cat["servicios"][x].get("por_whatsapp") for x in ids):   # sin precio publicado: se cotizan por WhatsApp
        return error(calculos.aviso_por_whatsapp([cat["servicios"][x] for x in ids]))
    distintos = list(dict.fromkeys(ids))
    if len(distintos) > MAX_TRAMITES_WEB or len(ids) > MAX_UNIDADES_WEB:
        return error(f"Puedes pedir hasta {MAX_TRAMITES_WEB} trámites distintos y {MAX_UNIDADES_WEB} en total a la vez. Para más, escríbenos por WhatsApp.")
    if any(ids.count(x) > MAX_PERSONAS_WEB for x in distintos):
        return error(f"Máximo {MAX_PERSONAS_WEB} personas por trámite. Para más, escríbenos por WhatsApp.")
    servicio = ids[0]
    if not d.get("acepta"):
        return error("Debes aceptar el uso de tus datos para gestionar el trámite.")

    db = get_db()
    existe = lambda c: db.execute("SELECT 1 FROM solicitudes WHERE codigo=?", (c,)).fetchone() is not None
    codigo = calculos.generar_codigo(existe)
    if avisos.provisional(correo_cliente):   # el correo de relleno lleva el código de la solicitud
        contacto = contacto.replace(correo_cliente, avisos.correo_provisional(codigo))
    mon = moneda if moneda in calculos.MONEDAS else "DOP"
    # Express y courier se cobran UNA sola vez por solicitud: van en el primer trámite que no sea 100 % digital
    cargo = next((i for i, x in enumerate(ids) if not cat["servicios"][x].get("digital")), 0)
    flags = [(bool(d.get("express")) and i == cargo, bool(d.get("envio")) and i == cargo) for i in range(len(ids))]
    try:
        cots = [calculos.cotizar(cat, x, ex, en, mon) for x, (ex, en) in zip(ids, flags)]
        cot = {"total": sum(c["total"] for c in cots), "moneda": cots[0]["moneda"]}
    except ValueError:
        cot = {"total": None, "moneda": "DOP"}
    base = [cat["servicios"][x]["title"] for x in ids]
    veces = {x: ids.count(x) for x in distintos}
    vistos: dict[str, int] = {}
    titulos = []
    for x, tit in zip(ids, base):   # varias personas: «Certificación … — persona 2 de 3»
        vistos[x] = vistos.get(x, 0) + 1
        titulos.append(f"{tit} — persona {vistos[x]} de {veces[x]}" if veces[x] > 1 else tit)
    rotulo = lambda x: cat["servicios"][x]["title"] + (f" ×{veces[x]}" if veces[x] > 1 else "")
    titulo = " + ".join(rotulo(x) for x in distintos)
    # la apostilla se hace sobre el documento que sale de la certificación pedida antes: no se le pide dos veces
    docs = [rotulo(x) for x in distintos if x.startswith(("certificacion_", "cert_"))]
    if "apostilla_documentos" in ids and docs:
        mensaje = (mensaje + "\n" if mensaje else "")[:900] + f"[La apostilla va sobre el documento de: {', '.join(docs)}]"
    ts = ahora()
    db.execute("INSERT INTO solicitudes (codigo, nombre, pais, servicio, contacto, mensaje, moneda, total_estimado, creado,"
               " idioma, pais_detalle, origen, origen_detalle, pagina, dispositivo) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (codigo, nombre, pais, servicio, contacto, mensaje, cot["moneda"], cot["total"], ts, idioma, pais_detalle,
                origen, origen_detalle, pagina_origen, dispositivo))
    db.execute("INSERT INTO seguimiento (codigo, servicio, cliente, paso, estado, detalle, actualizado)"
               " VALUES (?,?,?,?,?,?,?)",
               (codigo, titulos[0], calculos.nombre_publico(nombre), 1, "Solicitud Recibida", DETALLE_INICIAL, ts))
    for x, tit, (ex, en) in zip(ids, titulos, flags):
        agregar_tramite(db, codigo, x, tit, calculos.precio(cat["servicios"][x], cat["config"], ex, en)["total"], ts)
    if len(ids) > 1:
        recalcular(db, codigo)
    db.commit()

    notificar_solicitud({"codigo": codigo, "nombre": nombre, "idioma": idioma.upper(),
                         "pais": cat["paises"][pais]["nombre"] + (f" ({pais_detalle})" if pais_detalle else ""),
                         "servicio_titulo": titulo, "contacto": contacto, "mensaje": mensaje,
                         "origen": (f"{origen} ({origen_detalle})" if origen_detalle else origen).capitalize(), "pagina": pagina_origen,
                         "total_estimado": (("RD$" if cot["moneda"] == "DOP" else cot["moneda"] + " ") + f"{cot['total']:,.2f}".removesuffix(".00")) if cot["total"] is not None else "Por cotizar"})
    return jsonify({"ok": True, "codigo": codigo, "servicio": titulo}), 201


# ---------------------------------------------------------------- panel de administración: usuarios y permisos
# Cada persona del equipo entra con su usuario y su clave. Lo que puede hacer depende de sus permisos.
PERMISOS = {
    "expedientes": "Trabajar expedientes: avance, documentos, notas, datos del cliente y expedientes nuevos",
    "pagos": "Ver y registrar pagos",
    "resumen": "Ver el resumen del negocio",
    "precios": "Cambiar precios",
    "validar_pagos": "Confirmar o rechazar los pagos registrados (administración y contabilidad)",
    "herramientas": "Descargar Excel y respaldos",
    "usuarios": "Administrar usuarios y ver la actividad del equipo",
}
MAX_TRAMITES_WEB = 6   # trámites distintos que se pueden pedir a la vez desde la página
MAX_UNIDADES_WEB = 12  # trámites en total (varias personas con el mismo trámite cuentan cada una)
MAX_PERSONAS_WEB = 6   # personas por trámite
RE_USUARIO = re.compile(r"^[a-z0-9._-]{3,30}$")


def _permisos(texto) -> list[str]:
    return [x for x in _lista_json(texto) if x in PERMISOS]


def sincronizar_dueno(db: sqlite3.Connection) -> None:
    """La clave de `tramita clave` (TF_ADMIN_HASH) es la del usuario «admin», con todos los permisos.
    Sirve para el primer acceso y como llave de emergencia si se olvida la clave."""
    h = os.environ.get("TF_ADMIN_HASH")
    if not h:
        return
    fila = db.execute("SELECT valor FROM ajustes WHERE clave='admin_hash'").fetchone()
    if fila and fila[0] == h and db.execute("SELECT 1 FROM usuarios WHERE usuario='admin'").fetchone():
        return
    ts = ahora()
    if db.execute("SELECT 1 FROM usuarios WHERE usuario='admin'").fetchone():
        db.execute("UPDATE usuarios SET hash=?, activo=1, permisos=?, version=version+1 WHERE usuario='admin'",
                   (h, json.dumps(list(PERMISOS))))
    else:
        db.execute("INSERT INTO usuarios (usuario, nombre, hash, permisos, activo, creado) VALUES (?,?,?,?,1,?)",
                   ("admin", "Administrador", h, json.dumps(list(PERMISOS)), ts))
    db.execute("INSERT INTO ajustes (clave, valor) VALUES ('admin_hash', ?) ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor", (h,))
    db.commit()


def admin_configurado() -> bool:
    return bool(os.environ.get("TF_ADMIN_HASH")) or get_db().execute("SELECT 1 FROM usuarios LIMIT 1").fetchone() is not None


def usuario_actual() -> dict | None:
    """El usuario de esta sesión (si sigue activo y no le cambiaron la clave)."""
    if "usuario" in g:
        return g.usuario
    g.usuario = None
    uid = session.get("uid")
    if uid:
        r = get_db().execute("SELECT * FROM usuarios WHERE id=?", (uid,)).fetchone()
        if r and r["activo"] and r["version"] == session.get("ver"):
            g.usuario = {"id": r["id"], "usuario": r["usuario"], "nombre": r["nombre"], "permisos": _permisos(r["permisos"]),
                         "cambiar_clave": bool(r["cambiar_clave"]), "correo": r["correo"] or ""}
    return g.usuario


def puede(permiso: str) -> bool:
    u = usuario_actual()
    return bool(u and permiso in u["permisos"])


def es_dueno() -> bool:
    """El administrador principal: el usuario que tiene todos los permisos."""
    u = usuario_actual()
    return bool(u and set(PERMISOS) <= set(u["permisos"]))


def puede_validar() -> bool:
    """Confirmar pagos: contabilidad (validar_pagos) o un administrador (usuarios)."""
    return puede("validar_pagos") or puede("usuarios")


def requiere(permiso: str | None = None):
    def deco(fn):
        @wraps(fn)
        def envoltura(*args, **kwargs):
            u = usuario_actual()
            if not u:
                return error("Tu sesión terminó. Vuelve a entrar.", 401)
            if u["cambiar_clave"] and fn.__name__ not in ("admin_mi_clave", "admin_mi_nombre"):
                return error("Primero crea tu contraseña personal (Mi cuenta).", 403)
            if permiso and not puede(permiso):
                return error("Tu usuario no tiene permiso para esto. Pídeselo al administrador.", 403)
            return fn(*args, **kwargs)
        return envoltura
    return deco


requiere_admin = requiere()  # cualquier usuario con sesión


def registrar(accion: str, codigo: str | None = None, detalle: str = "") -> None:
    """Anota quién hizo qué (se guarda con el siguiente commit)."""
    u = usuario_actual()
    get_db().execute("INSERT INTO actividad (usuario, accion, codigo, detalle, fecha) VALUES (?,?,?,?,?)",
                     (u["usuario"] if u else "sistema", accion, codigo, str(detalle)[:300], ahora()))


def expediente(db: sqlite3.Connection, row: sqlite3.Row) -> dict:
    d = dict(row)
    d["tono"] = TONO_POR_PASO.get(d["paso"], "sky")
    d["tramites"] = tramites_de(db, d["codigo"])
    precios = [t["precio"] for t in d["tramites"]]
    d["total_dop"] = sum(precios) if precios and all(p is not None for p in precios) else None
    d["pagos"] = [dict(r) for r in db.execute("SELECT id, tipo, monto, metodo, fecha, nota, estado, registrado_por, validado_por, validado_en, motivo, comprobante_id, via_whatsapp"
                                             " FROM pagos WHERE codigo=? ORDER BY fecha, id",
                                             (d["codigo"],))]
    d["pagado"] = sum(p["monto"] for p in d["pagos"] if p["estado"] == "confirmado")  # solo lo confirmado cuenta
    d["por_confirmar"] = sum(p["monto"] for p in d["pagos"] if p["estado"] == "pendiente")
    d["pendiente"] = max(0, d["total_dop"] - d["pagado"]) if d["total_dop"] is not None else None
    cat = catalogo()
    comp = calculos.composicion(d["tramites"], cat["servicios"], cat["config"])
    d["tasas_dop"], d["itbis_dop"], d["honorarios_dop"] = comp["tasas"], comp["itbis"], comp["honorarios"]   # desglose solo para el panel
    d["inicial_dop"] = None if d["total_dop"] is None else min(d["total_dop"], comp["inicial"])   # pago inicial (ver calculos.composicion)
    d["notas"] = [dict(r) for r in db.execute("SELECT id, texto, creado FROM notas WHERE codigo=? ORDER BY id DESC", (d["codigo"],))]
    d["actividad"] = [dict(r) for r in db.execute(
        "SELECT usuario, accion, detalle, fecha FROM actividad WHERE codigo=? ORDER BY id DESC LIMIT 20", (d["codigo"],))]
    d["correo_cliente"] = avisos.correo_de(d.get("contacto"))
    d["archivos"] = [{k: a[k] for k in ("id", "nombre", "tipo", "tamano", "creado", "usuario")} | {"enlace": enlace_descarga(a["id"])}
                     for a in archivos_de(db, d["codigo"])]
    d["recibidos"] = [{k: a[k] for k in ("id", "nombre", "tipo", "tamano", "creado", "usuario", "estado", "revisado_por", "motivo", "nota")}
                      for a in archivos_de(db, d["codigo"], "recibido")]
    d["correos"] = [dict(r) for r in db.execute(
        "SELECT asunto, para, tipo, estado, fecha FROM correos WHERE codigo=? AND tipo<>'equipo' ORDER BY id DESC LIMIT 10", (d["codigo"],))]
    d["docs_pedidos"] = docs_pedidos_de(db, d["codigo"])
    d["pago_wa"] = db.execute("SELECT pago_wa FROM seguimiento WHERE codigo=?", (d["codigo"],)).fetchone()["pago_wa"]
    d.update(estado_cotizacion(db, d))
    d["archivos_bloqueados"] = not archivos_desbloqueados(db, d["codigo"])
    d["archivos_liberados_manual"] = bool(db.execute("SELECT archivos_liberados FROM seguimiento WHERE codigo=?", (d["codigo"],)).fetchone()[0])
    d["comprobantes"] = [dict(r) for r in db.execute(
        "SELECT id, nombre, tipo, tamano, monto, moneda, metodo, nota, creado, estado, pago_id, revisado_por, motivo, avisar_cliente"
        " FROM comprobantes WHERE codigo=? ORDER BY id",
        (d["codigo"],))]
    if has_app_context() and usuario_actual() and not puede("pagos"):
        d["pagos"], d["pagado"], d["pendiente"], d["por_confirmar"], d["comprobantes"] = [], None, None, None, []
    if has_app_context() and usuario_actual() and not (puede("expedientes") or puede("pagos")):
        d["recibidos"] = []
    return d


CONSULTA_EXPEDIENTES = """
SELECT s.codigo, s.servicio AS servicio_titulo, s.cliente, s.paso, s.estado, s.detalle, s.actualizado, s.sin_respuesta, s.reabierta,
       o.nombre, o.contacto, o.pais, o.pais_detalle, o.mensaje, o.total_estimado, o.moneda, o.creado,
       o.idioma, o.servicio AS servicio_id, o.origen, o.origen_detalle, o.pagina, o.dispositivo
FROM seguimiento s LEFT JOIN solicitudes o ON o.codigo = s.codigo
"""


def un_expediente(db: sqlite3.Connection, codigo: str) -> dict:
    return expediente(db, db.execute(CONSULTA_EXPEDIENTES + " WHERE s.codigo=?", (codigo,)).fetchone())


def servicio_pedido(item: dict, cat: dict) -> tuple[str, str, float | None] | str:
    """Valida un trámite pedido desde el panel. Devuelve (servicio_id, título, precio) o un mensaje de error."""
    sid = str(item.get("servicio", "")).strip()
    precio = numero(item.get("precio"))
    if sid == "otro":
        titulo = str(item.get("titulo", "")).strip()[:120]
        if len(titulo) < 3:
            return "Describe el servicio personalizado."
        return "otro", titulo, precio
    if sid not in cat["servicios"]:
        return "Elige el trámite."
    s = cat["servicios"][sid]
    if precio is None and s.get("por_whatsapp"):   # trámite legal con abogado: el precio se acuerda por WhatsApp, hay que ponerlo a mano
        return "Pon el precio acordado: este trámite se cotiza por WhatsApp."
    return sid, s["title"], precio if precio is not None else calculos.precio(s, cat["config"])["final"]


@app.get("/api/admin/sesion")
def admin_sesion():
    u = usuario_actual()
    return jsonify({"ok": True, "admin": bool(u), "usuario": u, "configurado": admin_configurado(), "permisos": PERMISOS,
                    "correo_activo": avisos.configurado() if u else None})


@app.post("/api/admin/login")
def admin_login():
    """{usuario, clave}. Sin usuario se entiende «admin» (como antes, solo con contraseña)."""
    db = get_db()
    sincronizar_dueno(db)
    if not admin_configurado():
        return error("El panel no está activado. En el servidor escribe: tramita clave", 503)
    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "?").split(",")[0].strip()
    fallos = _hits[f"login:{ip}"]
    while fallos and time.time() - fallos[0] > 900:
        fallos.popleft()
    if len(fallos) >= 8:  # solo cuentan los intentos fallidos
        return error("Demasiados intentos. Espera 15 minutos e inténtalo de nuevo.", 429)
    d = cuerpo_json()
    nombre = str(d.get("usuario", "")).strip().lower()[:30] or "admin"
    clave = str(d.get("clave", ""))[:200]
    r = db.execute("SELECT * FROM usuarios WHERE usuario=?", (nombre,)).fetchone()
    if not r or not clave or not check_password_hash(r["hash"], clave):
        fallos.append(time.time())
        return error("Usuario o contraseña incorrectos.", 401)
    if not r["activo"]:
        return error("Este usuario está desactivado. Habla con el administrador.", 403)
    session.clear()
    session.permanent = True
    session["uid"], session["ver"] = r["id"], r["version"]
    db.execute("UPDATE usuarios SET ultimo_acceso=? WHERE id=?", (ahora(), r["id"]))
    g.pop("usuario", None)
    registrar("Entró al panel")
    db.commit()
    return jsonify({"ok": True})


@app.post("/api/admin/logout")
def admin_logout():
    session.clear()
    return jsonify({"ok": True})


@app.post("/api/admin/cuenta/clave")
@requiere()
def admin_mi_clave():
    """Cambiar mi propia contraseña: {actual, nueva}."""
    d = cuerpo_json()
    db, u = get_db(), usuario_actual()
    r = db.execute("SELECT * FROM usuarios WHERE id=?", (u["id"],)).fetchone()
    if not check_password_hash(r["hash"], str(d.get("actual", ""))[:200]):
        return error("La contraseña actual no es correcta.")
    nueva = str(d.get("nueva", ""))[:200]
    if len(nueva) < 8:
        return error("La contraseña nueva debe tener al menos 8 caracteres.")
    if check_password_hash(r["hash"], nueva):
        return error("La contraseña nueva debe ser distinta de la actual.")
    db.execute("UPDATE usuarios SET hash=?, version=version+1, cambiar_clave=0 WHERE id=?", (generate_password_hash(nueva), u["id"]))
    session["ver"] = r["version"] + 1
    registrar("Cambió su contraseña")
    db.commit()
    return jsonify({"ok": True})


@app.post("/api/admin/cuenta/nombre")
@requiere()
def admin_mi_nombre():
    """Cambiar el nombre que se muestra y, si viene, el correo para avisos: {nombre, correo?}."""
    d = cuerpo_json()
    nombre = str(d.get("nombre", "")).strip()[:60]
    if len(nombre) < 2:
        return error("Escribe tu nombre.")
    db, u = get_db(), usuario_actual()
    db.execute("UPDATE usuarios SET nombre=? WHERE id=?", (nombre, u["id"]))
    if "correo" in d:
        correo = str(d.get("correo") or "").strip().lower()[:120]
        if correo and not avisos.valido(correo):
            return error("El correo no es válido.")
        db.execute("UPDATE usuarios SET correo=? WHERE id=?", (correo or None, u["id"]))
    registrar("Actualizó sus datos", None, nombre)
    db.commit()
    return jsonify({"ok": True})


def _usuario_publico(r: sqlite3.Row) -> dict:
    return {"id": r["id"], "usuario": r["usuario"], "nombre": r["nombre"], "permisos": _permisos(r["permisos"]),
            "activo": bool(r["activo"]), "creado": r["creado"], "ultimo_acceso": r["ultimo_acceso"],
            "cambiar_clave": bool(r["cambiar_clave"]), "correo": r["correo"] or ""}


@app.get("/api/admin/usuarios")
@requiere("usuarios")
def admin_usuarios():
    db = get_db()
    lista = [_usuario_publico(r) for r in db.execute("SELECT * FROM usuarios ORDER BY activo DESC, usuario")]
    actividad = [dict(r) for r in db.execute("SELECT * FROM actividad ORDER BY id DESC LIMIT 100")]
    return jsonify({"ok": True, "usuarios": lista, "actividad": actividad, "permisos": PERMISOS})


@app.post("/api/admin/usuarios/guardar")
@requiere("usuarios")
def admin_usuario_guardar():
    """Crear o editar un usuario: {id?, usuario, nombre, permisos:[…], activo, clave?}."""
    d = cuerpo_json()
    db, yo = get_db(), usuario_actual()
    nombre = str(d.get("nombre", "")).strip()[:60]
    permisos = [x for x in (d.get("permisos") or []) if x in PERMISOS] if isinstance(d.get("permisos"), list) else []
    activo = 1 if d.get("activo", True) else 0
    clave = str(d.get("clave", "") or "")[:200]
    correo = str(d.get("correo", "") or "").strip().lower()[:120]
    if len(nombre) < 2:
        return error("Escribe el nombre de la persona.")
    if correo and not avisos.valido(correo):
        return error("El correo no es válido.")
    if clave and len(clave) < 8:
        return error("La contraseña debe tener al menos 8 caracteres.")
    uid = d.get("id")
    if uid:
        r = db.execute("SELECT * FROM usuarios WHERE id=?", (numero(uid),)).fetchone()
        if not r:
            return error("Ese usuario no existe.", 404)
        if r["id"] == yo["id"] and (not activo or "usuarios" not in permisos):
            return error("No puedes quitarte a ti mismo el acceso ni el permiso de administrar usuarios.")
        otros_admin = db.execute("SELECT COUNT(*) FROM usuarios WHERE activo=1 AND id<>? AND permisos LIKE '%\"usuarios\"%'",
                                 (r["id"],)).fetchone()[0]
        if (not activo or "usuarios" not in permisos) and not otros_admin:
            return error("Debe quedar al menos un usuario activo que pueda administrar usuarios.")
        nuevo_usuario = str(d.get("usuario", r["usuario"]) or r["usuario"]).strip().lower()
        if nuevo_usuario != r["usuario"]:
            if r["usuario"] == "admin":
                return error("El usuario «admin» no se puede renombrar (es la llave de emergencia de `tramita clave`).")
            if not RE_USUARIO.match(nuevo_usuario) or nuevo_usuario == "admin":
                return error("El usuario debe tener de 3 a 30 letras minúsculas, números, punto, guion o guion bajo (sin espacios).")
            if db.execute("SELECT 1 FROM usuarios WHERE usuario=? AND id<>?", (nuevo_usuario, r["id"])).fetchone():
                return error("Ya existe un usuario con ese nombre.")
        cambia_clave = bool(clave)
        propio = r["id"] == yo["id"]
        campos = ["usuario=?", "nombre=?", "permisos=?", "activo=?", "correo=?"]
        valores = [nuevo_usuario, nombre, json.dumps(permisos), activo, correo or None]
        if cambia_clave:
            campos += ["hash=?", "cambiar_clave=?"]
            valores += [generate_password_hash(clave), 0 if propio else 1]
        if cambia_clave or not activo or nuevo_usuario != r["usuario"] or permisos != _permisos(r["permisos"]):
            campos.append("version=version+1")  # cierra sus sesiones abiertas para que entre con lo nuevo
        db.execute(f"UPDATE usuarios SET {', '.join(campos)} WHERE id=?", (*valores, r["id"]))
        if propio:
            session["ver"] = db.execute("SELECT version FROM usuarios WHERE id=?", (r["id"],)).fetchone()[0]
        cambios = [f"permisos: {', '.join(permisos) or 'ninguno'}"]
        if nuevo_usuario != r["usuario"]:
            cambios.append(f"usuario: {r['usuario']} → {nuevo_usuario}")
        if r["nombre"] != nombre:
            cambios.append(f"nombre: {r['nombre']} → {nombre}")
        if (r["correo"] or "") != correo:
            cambios.append(f"correo: {correo or 'sin correo'}")
        if not activo:
            cambios.append("desactivado")
        elif not r["activo"]:
            cambios.append("reactivado")
        if cambia_clave:
            cambios.append("contraseña nueva (deberá cambiarla al entrar)" if not propio else "contraseña nueva")
        registrar(f"Editó el usuario {r['usuario']}", None, "; ".join(cambios))
    else:
        usuario = str(d.get("usuario", "")).strip().lower()
        if not RE_USUARIO.match(usuario):
            return error("El usuario debe tener de 3 a 30 letras minúsculas, números, punto, guion o guion bajo (sin espacios).")
        if db.execute("SELECT 1 FROM usuarios WHERE usuario=?", (usuario,)).fetchone():
            return error("Ya existe un usuario con ese nombre.")
        if len(clave) < 8:
            return error("Ponle una contraseña de al menos 8 caracteres.")
        ultimo = db.execute("SELECT COALESCE(MAX(id), 0) FROM avisos").fetchone()[0]  # empieza sin avisos viejos pendientes
        db.execute("INSERT INTO usuarios (usuario, nombre, hash, permisos, activo, creado, cambiar_clave, correo, avisos_visto)"
                   " VALUES (?,?,?,?,?,?,1,?,?)",
                   (usuario, nombre, generate_password_hash(clave), json.dumps(permisos), activo, ahora(), correo or None, ultimo))
        registrar(f"Creó el usuario {usuario}", None, f"permisos: {', '.join(permisos) or 'ninguno'}")
    db.commit()
    return jsonify({"ok": True})


@app.post("/api/admin/cliente")
@requiere("expedientes")
def admin_cliente():
    """Corrige los datos del cliente: {codigo, nombre, contacto, pais, pais_detalle?}."""
    d = cuerpo_json()
    codigo = _codigo_existente(d)
    if not codigo:
        return error("No existe ese código.", 404)
    nombre = str(d.get("nombre", "")).strip()[:80]
    contacto = str(d.get("contacto", "")).strip()[:120]
    pais = str(d.get("pais", "")).strip()
    pais_detalle = "".join(ch for ch in str(d.get("pais_detalle", "")).upper() if ch.isalpha())[:2]
    if len(nombre) < 2:
        return error("Escribe el nombre del cliente.")
    if pais not in calculos.PAISES_VALIDOS:
        return error("Elige el país.")
    db = get_db()
    antes = db.execute("SELECT nombre, contacto, pais FROM solicitudes WHERE codigo=?", (codigo,)).fetchone()
    if antes:
        db.execute("UPDATE solicitudes SET nombre=?, contacto=?, pais=?, pais_detalle=? WHERE codigo=?",
                   (nombre, contacto, pais, pais_detalle, codigo))
    else:  # expediente viejo creado solo con el rastreo
        s = db.execute("SELECT * FROM seguimiento WHERE codigo=?", (codigo,)).fetchone()
        db.execute("INSERT INTO solicitudes (codigo, nombre, pais, servicio, contacto, mensaje, moneda, total_estimado, creado,"
                   " idioma, pais_detalle, origen, origen_detalle, pagina, dispositivo) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (codigo, nombre, pais, "", contacto, "", "DOP", None, s["actualizado"], "es", pais_detalle, "", "", "", ""))
    db.execute("UPDATE seguimiento SET cliente=? WHERE codigo=?", (calculos.nombre_publico(nombre), codigo))
    cambios = []
    if antes:
        for campo, nuevo in (("nombre", nombre), ("contacto", contacto), ("pais", pais)):
            if (antes[campo] or "") != nuevo:
                cambios.append(f"{campo}: «{antes[campo] or '—'}» → «{nuevo or '—'}»")
    registrar("Editó los datos del cliente", codigo, "; ".join(cambios) or "sin cambios")
    db.commit()
    return jsonify({"ok": True, "expediente": un_expediente(db, codigo)})


@app.get("/api/admin/expedientes")
@requiere_admin
def admin_expedientes():
    db = get_db()
    purgar_zafacon(db)
    mantenimiento_seguimiento(db)
    rows = db.execute(CONSULTA_EXPEDIENTES + " WHERE s.eliminado IS NULL ORDER BY s.actualizado DESC LIMIT 1000").fetchall()
    lista = [expediente(db, r) for r in rows]
    conteo = {str(p): sum(1 for e in lista if e["paso"] == p) for p in PASOS}
    return jsonify({"ok": True, "expedientes": lista, "conteo": conteo, "pasos": PASOS,
                    "recordatorios_auto": ajuste(db, "recordatorios_auto") == "1"})


@app.post("/api/admin/estado")
@requiere("expedientes")
def admin_estado():
    """Mueve un trámite del expediente: {codigo, tramite (id), paso, detalle, estado?}."""
    d = cuerpo_json()
    codigo = str(d.get("codigo", "")).strip().upper()[:12]
    try:
        paso = int(d.get("paso"))
    except (TypeError, ValueError):
        paso = 0
    if paso not in PASOS:
        return error("Elige un paso del 1 al 4.")
    detalle = str(d.get("detalle", "")).strip()[:500]
    if len(detalle) < 3:
        return error("Escribe un mensaje para el cliente.")
    estado = str(d.get("estado", "")).strip()[:60] or PASOS[paso]
    db = get_db()
    items = tramites_de(db, codigo) if _codigo_existente({"codigo": codigo}) else []
    if not items:
        return error("No existe ese código.", 404)
    try:
        tid = int(d["tramite"]) if d.get("tramite") is not None else (items[0]["id"] if len(items) == 1 else 0)
    except (TypeError, ValueError):
        tid = 0
    if tid not in {t["id"] for t in items}:
        return error("Elige cuál de los trámites quieres actualizar.")
    db.execute("UPDATE tramites SET paso=?, estado=?, detalle=?, actualizado=? WHERE id=? AND codigo=?",
               (paso, estado, detalle, ahora(), tid, codigo))
    sid = next(t["servicio_id"] for t in items if t["id"] == tid)
    if paso == 3 and sid in DIAS_OFICIALES and not next(t["entrega_prometida"] for t in items if t["id"] == tid):
        # al entrar a la institución se propone la fecha con el tiempo que publica la propia institución (la puedes cambiar)
        db.execute("UPDATE tramites SET entrega_prometida=? WHERE id=?", (sumar_habiles(hoy_rd(), DIAS_OFICIALES[sid]).isoformat(), tid))
    recalcular(db, codigo)
    titulo = next(t["titulo"] for t in items if t["id"] == tid)
    registrar(f"Movió a paso {paso} ({PASOS[paso]})", codigo, f"{titulo}: {detalle}")
    db.commit()
    avisar_cambio_estado(db, codigo, titulo, paso, estado)
    correo = "desactivado"
    if d.get("avisar") is True:  # el aviso por correo es opcional: solo si se pide
        correo = correo_estado(db, codigo, titulo, paso, estado, detalle)
    return jsonify({"ok": True, "expediente": un_expediente(db, codigo), "correo": correo})


def avisar_cambio_estado(db: sqlite3.Connection, codigo: str, titulo: str, paso: int, estado: str) -> None:
    """El administrador principal se entera de quién movió cada expediente (no de sus propios cambios)."""
    yo = usuario_actual()
    sol = db.execute("SELECT nombre FROM solicitudes WHERE codigo=?", (codigo,)).fetchone()
    cliente = sol["nombre"] if sol else codigo
    db.execute("INSERT INTO avisos (tipo, titulo, detalle, codigo, creado, usuario) VALUES (?,?,?,?,?,?)",
               ("estado", f"{yo['nombre']} movió un trámite a «{PASOS[paso]}»"[:200], f"{cliente} · {titulo}"[:200], codigo, ahora(), yo["usuario"]))
    db.commit()
    duenos = [r["id"] for r in db.execute("SELECT id, permisos FROM usuarios WHERE activo=1")
              if set(PERMISOS) <= set(_permisos(r["permisos"])) and r["id"] != yo["id"]]
    for uid in duenos:
        notificar_push(db, None, f"{yo['nombre']} movió un trámite a «{PASOS[paso]}»", f"{cliente} · {titulo} · {codigo}",
                       codigo, solo_usuario=uid)


@app.get("/api/admin/registro")
@requiere_admin
def admin_registro():
    """Quién hizo qué, con búsqueda. Solo el administrador principal (el que tiene todos los permisos)."""
    if not es_dueno():
        return error("Solo el administrador principal puede ver el registro completo.", 403)
    db = get_db()
    q = f"%{str(request.args.get('q', '')).strip()[:60]}%"
    usuario = str(request.args.get("usuario", "")).strip()[:30]
    solo_estados = request.args.get("estados") == "1"
    sql = "SELECT id, usuario, accion, codigo, detalle, fecha FROM actividad WHERE (accion LIKE ? OR detalle LIKE ? OR codigo LIKE ?)"
    args: list = [q, q, q]
    if usuario:
        sql += " AND usuario=?"
        args.append(usuario)
    if solo_estados:
        sql += " AND accion LIKE 'Movió a paso%'"
    sql += " ORDER BY id DESC LIMIT 300"
    filas = [dict(r) for r in db.execute(sql, args)]
    quienes = [r[0] for r in db.execute("SELECT DISTINCT usuario FROM actividad ORDER BY usuario")]
    nombres = {r["usuario"]: r["nombre"] for r in db.execute("SELECT usuario, nombre FROM usuarios")}
    return jsonify({"ok": True, "registro": filas, "usuarios": quienes, "nombres": nombres,
                    "total": db.execute("SELECT COUNT(*) FROM actividad").fetchone()[0]})


def correo_estado(db: sqlite3.Connection, codigo: str, titulo: str, paso: int, estado: str, detalle: str) -> str:
    """Correo al cliente cuando cambia el estado. Devuelve: enviando | sin_correo | no_configurado."""
    sol = db.execute("SELECT nombre, contacto, idioma FROM solicitudes WHERE codigo=?", (codigo,)).fetchone()
    para = avisos.correo_de(sol["contacto"]) if sol else ""
    if not para:
        return "sin_correo"
    if not avisos.configurado():
        return "no_configurado"
    T = avisos.textos(sol["idioma"])
    todos = archivos_de(db, codigo) if paso == 4 else []
    libres = archivos_desbloqueados(db, codigo)
    archivos = todos if libres else []          # sin pago confirmado no se mandan enlaces
    if paso == 4:
        parrafos = [T["listo"] if archivos else (T["listo_pago"] if todos else T["listo_sin"])]
    else:
        parrafos = [T["intro"]]
    texto, html_ = avisos.plantilla(
        T["listo_t"] if paso == 4 else T["titulo"], T["hola"].format(nombre=sol["nombre"].split()[0]), parrafos,
        datos=[(T["tramite"], titulo), (T["codigo"], codigo), (T["estado"], f"{estado} · {T['paso'].format(n=paso)}"), (T["mensaje"], detalle)],
        enlaces=[(a["nombre"], enlace_descarga(a["id"])) for a in archivos],
        boton=(T["boton"], f"{avisos.sitio()}/rastreo?c={codigo}"),
        pie=(T["vence"] + " " if archivos else "") + T["pie"])
    asunto = T["asunto"].format(codigo=codigo)
    avisos.enviar([para], asunto, texto, html_, al_terminar=anotar_correo(codigo, [para], asunto, "estado"))
    registrar("Envió un correo al cliente", codigo, f"{asunto} → {para}")
    db.commit()
    return "enviando"


@app.post("/api/admin/avisar")
@requiere("expedientes")
def admin_avisar():
    """Envía al cliente, con un clic, el estado actual de su expediente por correo: {codigo}."""
    codigo = str(cuerpo_json().get("codigo", "")).strip().upper()[:12]
    db = get_db()
    sol = db.execute("SELECT nombre, contacto, idioma FROM solicitudes WHERE codigo=?", (codigo,)).fetchone()
    items = tramites_de(db, codigo)
    if not items:
        return error("No existe ese código.", 404)
    para = avisos.correo_de(sol["contacto"]) if sol else ""
    if not para:
        return error("Este cliente no tiene correo. Agrégalo en «Editar datos del cliente» o avísale por WhatsApp.")
    if not avisos.configurado():
        return error("El envío de correos aún no está activado. En el servidor escribe: tramita correo", 503)
    T = avisos.textos(sol["idioma"])
    listo = all(t["paso"] == 4 for t in items)
    todos = archivos_de(db, codigo) if any(t["paso"] == 4 for t in items) else []
    archivos = todos if archivos_desbloqueados(db, codigo) else []
    datos = [(T["codigo"], codigo)]
    for t in items:
        datos += [(T["tramite"], t["titulo"]), (T["estado"], f"{t['estado']} · {T['paso'].format(n=t['paso'])}"), (T["mensaje"], t["detalle"])]
    texto, html_ = avisos.plantilla(
        T["listo_t"] if listo else T["titulo"], T["hola"].format(nombre=sol["nombre"].split()[0]),
        [T["listo"] if archivos else (T["listo_pago"] if todos else (T["listo_sin"] if listo else T["intro"]))], datos=datos,
        enlaces=[(a["nombre"], enlace_descarga(a["id"])) for a in archivos],
        boton=(T["boton"], f"{avisos.sitio()}/rastreo?c={codigo}"), pie=(T["vence"] + " " if archivos else "") + T["pie"])
    asunto = T["asunto"].format(codigo=codigo)
    avisos.enviar([para], asunto, texto, html_, al_terminar=anotar_correo(codigo, [para], asunto, "aviso"))
    registrar("Envió un correo al cliente", codigo, f"{asunto} → {para}")
    db.commit()
    return jsonify({"ok": True, "para": para, "expediente": un_expediente(db, codigo)})


# ---------------------------------------------------------------- seguimiento: cotizaciones sin cerrar y trámites atrasados
DIAS_REC1, DIAS_REC2, DIAS_ARCHIVO = 2, 7, 15       # días desde que el cliente pidió y no paga
TZ_RD = timezone(timedelta(hours=-4))               # República Dominicana no cambia de hora
# Tiempo máximo que publica cada institución (en días hábiles). Solo se usa para SUGERIR una fecha; la decides tú.
DIAS_OFICIALES = {"e_ticket": 0, "pasaporte_normal": 3, "pasaporte_electronico": 2, "pasaporte_vip": 0,
                  "certificacion_solteria": 0, "apostilla_documentos": 3, "legalizacion_mescyt": 15,
                  "estado_juridico_inmueble": 30, "certificacion_no_registro_vehicular": 3}
MESES = {"es": "ene feb mar abr may jun jul ago sep oct nov dic", "en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec",
         "fr": "janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc."}


def hoy_rd() -> date:
    return datetime.now(TZ_RD).date()


def _fecha_iso(valor) -> date | None:
    try:
        return date.fromisoformat(str(valor or "")[:10])
    except ValueError:
        return None


def atraso_dias(paso: int, entrega_prometida) -> int:
    """Días que lleva pasada la fecha prometida (0 si no hay fecha, no ha pasado o el trámite ya está listo)."""
    f = _fecha_iso(entrega_prometida)
    return max(0, (hoy_rd() - f).days) if f and paso < 4 else 0


def sumar_habiles(desde: date, n: int) -> date:
    f = desde
    while n > 0:
        f += timedelta(days=1)
        if f.weekday() < 5:
            n -= 1
    return f


def fecha_corta(f: date, idioma: str | None) -> str:
    lang = (idioma or "es")[:2]
    mes = MESES.get(lang, MESES["es"]).split()[f.month - 1]
    return f"{f.day} {mes} {f.year}" if lang != "en" else f"{mes} {f.day}, {f.year}"


def dias_desde(iso) -> int:
    try:
        d = datetime.fromisoformat(str(iso))
    except ValueError:
        return 0
    return max(0, (datetime.now(timezone.utc) - (d if d.tzinfo else d.replace(tzinfo=timezone.utc))).days)


def cotizacion_abierta(db: sqlite3.Connection, codigo: str) -> bool:
    """Pidió el trámite y no ha dado señales: nada pagado, ni comprobante, ni documentos, ni avance."""
    if db.execute("SELECT 1 FROM tramites WHERE codigo=? AND paso>1 LIMIT 1", (codigo,)).fetchone():
        return False
    for sql in ("SELECT 1 FROM pagos WHERE codigo=?", "SELECT 1 FROM comprobantes WHERE codigo=?",
                "SELECT 1 FROM archivos WHERE codigo=? AND clase='recibido'",
                "SELECT 1 FROM seguimiento WHERE codigo=? AND COALESCE(pago_wa,'')<>''"):
        if db.execute(sql + " LIMIT 1", (codigo,)).fetchone():
            return False
    return True


def estado_cotizacion(db: sqlite3.Connection, d: dict) -> dict:
    """Etapa de seguimiento de un expediente (para el panel)."""
    codigo = d["codigo"]
    enviados = [dict(r) for r in db.execute("SELECT tipo, canal, usuario, fecha FROM recordatorios WHERE codigo=? ORDER BY id", (codigo,))]
    out = {"recordatorios": enviados, "cot_dias": None, "cot_etapa": None, "cot_tipo": None}
    if d.get("sin_respuesta"):
        out["cot_etapa"] = "archivada"
        return out
    if not cotizacion_abierta(db, codigo):
        return out
    dias = dias_desde(d.get("reabierta") or d.get("creado") or d.get("actualizado"))
    out["cot_dias"] = dias
    hechos = {r["tipo"] for r in enviados}
    if dias >= DIAS_ARCHIVO:
        out["cot_etapa"] = "archivar"
    elif dias >= DIAS_REC2:
        out["cot_etapa"] = "frio"
        out["cot_tipo"] = "cot_7"
    elif dias >= DIAS_REC1:
        out["cot_etapa"] = "recordar"
        out["cot_tipo"] = "cot_2"
    else:
        out["cot_etapa"] = "nueva"
    out["cot_enviado"] = out["cot_tipo"] in hechos if out["cot_tipo"] else False
    return out


def ajuste(db: sqlite3.Connection, clave: str, defecto: str = "") -> str:
    r = db.execute("SELECT valor FROM ajustes WHERE clave=?", (clave,)).fetchone()
    return r["valor"] if r else defecto


def moneda_rd(v: float) -> str:
    return "RD$ " + f"{round(v):,}"


def armar_recordatorio(db: sqlite3.Connection, codigo: str, tipo: str, tramite: int | None = None) -> dict | None:
    """Prepara el correo y el texto de WhatsApp de un recordatorio (sin enviar nada)."""
    sol = db.execute("SELECT nombre, contacto, idioma FROM solicitudes WHERE codigo=?", (codigo,)).fetchone()
    items = tramites_de(db, codigo) if sol else []
    if not sol or not items:
        return None
    T = avisos.textos(sol["idioma"])
    nombre = (sol["nombre"].split() or [""])[0]
    enlace = f"{avisos.sitio()}/rastreo?c={codigo}"
    if tipo in ("cot_2", "cot_7"):
        datos = [(T["tramite"], t["titulo"]) for t in items] + [(T["codigo"], codigo)]
        precios = [t["precio"] for t in items]
        if precios and all(p is not None for p in precios):
            cat = catalogo()
            comp = calculos.composicion(items, cat["servicios"], cat["config"])
            datos.append((T["rec_pago"], moneda_rd(min(sum(precios), comp["inicial"]))))
        parrafos = [T["rec1"] if tipo == "cot_2" else T["rec2"], T["rec_nota"]]
        titulo, asunto = T["rec_t"], T["rec_asunto"].format(codigo=codigo)
        boton = (T["boton"], enlace)
    elif tipo == "atraso":
        t = next((x for x in items if x["id"] == tramite), None)
        f = _fecha_iso(t["entrega_prometida"]) if t else None
        if not t or not f:
            return None
        datos = [(T["tramite"], t["titulo"]), (T["codigo"], codigo), (T["atraso_fecha"], fecha_corta(f, sol["idioma"]))]
        if t.get("motivo_atraso"):
            datos.append((T["atraso_motivo"], t["motivo_atraso"]))
        parrafos = [T["atraso"]]
        titulo, asunto = T["atraso_t"], T["atraso_asunto"].format(codigo=codigo)
        boton = (T["boton"], enlace)
    else:
        return None
    saludo = T["hola"].format(nombre=nombre)
    texto, html_ = avisos.plantilla(titulo, saludo, parrafos, datos=datos, boton=boton, pie=T["pie"])
    wa = "\n\n".join([saludo] + parrafos + ["\n".join(f"{k}: {v}" for k, v in datos), enlace, "— TramitaFácil RD"])
    return {"asunto": asunto, "titulo": titulo, "texto": texto, "html": html_, "para": avisos.correo_de(sol["contacto"]),
            "whatsapp": wa, "idioma": (sol["idioma"] or "es")[:2]}


def reclamar_recordatorio(db: sqlite3.Connection, codigo: str, tipo: str, clave: str, canal: str, usuario: str = "sistema") -> bool:
    """Anota el envío SOLO si nadie lo había anotado (así dos procesos nunca mandan lo mismo dos veces)."""
    cur = db.execute("INSERT INTO recordatorios (codigo, tipo, clave, canal, usuario, fecha)"
                     " SELECT ?,?,?,?,?,? WHERE NOT EXISTS (SELECT 1 FROM recordatorios WHERE codigo=? AND tipo=? AND clave=?)",
                     (codigo, tipo, clave, canal, usuario, ahora(), codigo, tipo, clave))
    db.commit()
    return cur.rowcount == 1


def enviar_recordatorio(db: sqlite3.Connection, codigo: str, tipo: str, tramite: int | None = None) -> str:
    """Manda el correo. Devuelve el correo al que fue, o '' si no se pudo (sin correo o correo sin activar)."""
    m = armar_recordatorio(db, codigo, tipo, tramite)
    if not m or not m["para"] or not avisos.configurado():
        return ""
    avisos.enviar([m["para"]], m["asunto"], m["texto"], m["html"], al_terminar=anotar_correo(codigo, [m["para"]], m["asunto"], "recordatorio"))
    return m["para"]


def aviso_interno(db: sqlite3.Connection, tipo: str, titulo: str, detalle: str, codigo: str) -> None:
    db.execute("INSERT INTO avisos (tipo, titulo, detalle, codigo, creado, usuario) VALUES (?,?,?,?,?,?)",
               (tipo, titulo[:200], detalle[:200], codigo, ahora(), None))
    db.commit()
    notificar_push(db, lambda p: "expedientes" in p, titulo, detalle, codigo)


def mantenimiento_seguimiento(db: sqlite3.Connection) -> dict:
    """Se corre solo cada pocos minutos: archiva cotizaciones sin respuesta, manda recordatorios (si están activados)
    y avisa al equipo de los trámites que vencen mañana o ya vencieron. Cada cosa se hace una sola vez."""
    res = {"archivadas": 0, "enviados": 0, "avisos": 0}
    auto = ajuste(db, "recordatorios_auto") == "1" and avisos.configurado()
    for r in db.execute("SELECT s.codigo, COALESCE(s.reabierta, o.creado) AS creado, o.nombre FROM seguimiento s JOIN solicitudes o ON o.codigo=s.codigo"
                        " WHERE s.eliminado IS NULL AND s.sin_respuesta IS NULL AND s.paso=1").fetchall():
        if not cotizacion_abierta(db, r["codigo"]):
            continue
        dias = dias_desde(r["creado"])
        if dias >= DIAS_ARCHIVO:
            db.execute("UPDATE seguimiento SET sin_respuesta=? WHERE codigo=?", (ahora(), r["codigo"]))
            db.execute("INSERT INTO actividad (usuario, accion, codigo, detalle, fecha) VALUES (?,?,?,?,?)",
                       ("sistema", "Marcó la solicitud «Sin respuesta»", r["codigo"], f"{dias} días sin pagar ni responder", ahora()))
            db.commit()
            res["archivadas"] += 1
        elif auto and dias >= DIAS_REC1:
            tipo = "cot_7" if dias >= DIAS_REC2 else "cot_2"
            m = armar_recordatorio(db, r["codigo"], tipo)
            if m and m["para"] and reclamar_recordatorio(db, r["codigo"], tipo, "", "correo (automático)"):
                if enviar_recordatorio(db, r["codigo"], tipo):
                    db.execute("INSERT INTO actividad (usuario, accion, codigo, detalle, fecha) VALUES (?,?,?,?,?)",
                               ("sistema", "Envió un recordatorio automático", r["codigo"], f"{tipo} → {m['para']}", ahora()))
                    db.commit()
                    res["enviados"] += 1
    hoy = hoy_rd()
    for t in db.execute("SELECT t.id, t.codigo, t.titulo, t.entrega_prometida, o.nombre FROM tramites t"
                        " JOIN seguimiento s ON s.codigo=t.codigo LEFT JOIN solicitudes o ON o.codigo=t.codigo"
                        " WHERE s.eliminado IS NULL AND t.paso<4 AND t.entrega_prometida IS NOT NULL AND t.entrega_prometida<>''").fetchall():
        f = _fecha_iso(t["entrega_prometida"])
        if not f:
            continue
        cliente = t["nombre"] or t["codigo"]
        clave = f"{t['id']}:{f.isoformat()}"
        if f == hoy + timedelta(days=1) and reclamar_recordatorio(db, t["codigo"], "vence_manana", clave, "interno"):
            aviso_interno(db, "vence", "Mañana vence un trámite", f"{cliente} · {t['titulo']}", t["codigo"])
            res["avisos"] += 1
        elif f < hoy and reclamar_recordatorio(db, t["codigo"], "atrasado", clave, "interno"):
            aviso_interno(db, "vence", "Trámite atrasado", f"{cliente} · {t['titulo']} · prometido para el {fecha_corta(f, 'es')}", t["codigo"])
            res["avisos"] += 1
    return res


_ultimo_mantenimiento = 0.0


@app.before_request
def mantenimiento_periodico():
    """Cada 10 minutos, con la primera visita que llegue (la página no necesita un programa aparte)."""
    global _ultimo_mantenimiento
    if request.path.startswith(("/assets", "/static")) or time.time() - _ultimo_mantenimiento < 600:
        return None
    _ultimo_mantenimiento = time.time()
    try:
        mantenimiento_seguimiento(get_db())
    except Exception:  # noqa: BLE001 — un fallo aquí nunca debe tumbar la página
        app.logger.exception("mantenimiento_seguimiento")
    return None


@app.post("/api/admin/recordatorio")
@requiere("expedientes")
def admin_recordatorio():
    """{codigo, tipo: cot|atraso, accion: vista|enviar|marcar, canal?, tramite?}
    vista = ver cómo quedaría (no envía) · enviar = manda el correo · marcar = anota que lo mandaste por WhatsApp."""
    d = cuerpo_json()
    codigo = str(d.get("codigo", "")).strip().upper()[:12]
    db = get_db()
    r = db.execute(CONSULTA_EXPEDIENTES + " WHERE s.codigo=? AND s.eliminado IS NULL", (codigo,)).fetchone()
    if not r:
        return error("No existe ese código.", 404)
    exp = dict(r)
    tipo = str(d.get("tipo", "cot"))
    tramite = None
    if tipo == "cot":
        etapa = estado_cotizacion(db, exp)
        tipo = etapa["cot_tipo"] or ("cot_7" if dias_desde(exp.get("reabierta") or exp.get("creado")) >= DIAS_REC2 else "cot_2")
        clave = ""
    elif tipo == "atraso":
        try:
            tramite = int(d.get("tramite"))
        except (TypeError, ValueError):
            return error("Elige el trámite.")
        t = next((x for x in tramites_de(db, codigo) if x["id"] == tramite), None)
        if not t or not t["entrega_prometida"]:
            return error("Ese trámite no tiene fecha de entrega.")
        if t["atraso_dias"] > 0:
            return error("La fecha prometida ya pasó. Pon la nueva fecha, guarda y entonces avisa al cliente.")
        clave = f"{tramite}:{t['entrega_prometida']}"
    else:
        return error("Tipo de recordatorio no válido.")
    m = armar_recordatorio(db, codigo, tipo, tramite)
    if not m:
        return error("No se pudo preparar el mensaje.")
    antes = db.execute("SELECT canal, fecha FROM recordatorios WHERE codigo=? AND tipo=? AND clave=? ORDER BY id DESC LIMIT 1", (codigo, tipo, clave)).fetchone()
    accion = str(d.get("accion", "vista"))
    if accion == "vista":
        return jsonify({"ok": True, "tipo": tipo, "asunto": m["asunto"], "texto": m["texto"], "para": m["para"], "whatsapp": m["whatsapp"],
                        "correo_activo": avisos.configurado(), "antes": dict(antes) if antes else None})
    u = usuario_actual()["usuario"]
    if accion == "enviar":
        if not m["para"]:
            return error("Este cliente no tiene correo. Avísale por WhatsApp.")
        if not avisos.configurado():
            return error("El envío de correos aún no está activado. En el servidor escribe: tramita correo", 503)
        enviar_recordatorio(db, codigo, tipo, tramite)
        db.execute("INSERT INTO recordatorios (codigo, tipo, clave, canal, usuario, fecha) VALUES (?,?,?,?,?,?)", (codigo, tipo, clave, "correo", u, ahora()))
        registrar("Envió un recordatorio por correo", codigo, f"{tipo} → {m['para']}")
    elif accion == "marcar":
        db.execute("INSERT INTO recordatorios (codigo, tipo, clave, canal, usuario, fecha) VALUES (?,?,?,?,?,?)", (codigo, tipo, clave, "whatsapp", u, ahora()))
        registrar("Envió un recordatorio por WhatsApp", codigo, tipo)
    else:
        return error("Acción no válida.")
    db.commit()
    return jsonify({"ok": True, "expediente": un_expediente(db, codigo)})


@app.post("/api/admin/sin-respuesta")
@requiere("expedientes")
def admin_sin_respuesta():
    """{codigo, valor}: archiva la cotización como «Sin respuesta» (true) o la reabre (false). No se borra nada."""
    d = cuerpo_json()
    codigo = str(d.get("codigo", "")).strip().upper()[:12]
    db = get_db()
    if not db.execute("SELECT 1 FROM seguimiento WHERE codigo=? AND eliminado IS NULL", (codigo,)).fetchone():
        return error("No existe ese código.", 404)
    archivar = d.get("valor") is True
    if archivar:
        db.execute("UPDATE seguimiento SET sin_respuesta=? WHERE codigo=?", (ahora(), codigo))
    else:   # al reabrir, el conteo de días vuelve a empezar: se borran los recordatorios para poder usarlos otra vez
        db.execute("UPDATE seguimiento SET sin_respuesta=NULL, reabierta=? WHERE codigo=?", (ahora(), codigo))
        db.execute("DELETE FROM recordatorios WHERE codigo=? AND tipo IN ('cot_2','cot_7')", (codigo,))
    registrar("Marcó «Sin respuesta»" if archivar else "Reabrió la solicitud", codigo)
    db.commit()
    return jsonify({"ok": True, "expediente": un_expediente(db, codigo)})


@app.post("/api/admin/entrega")
@requiere("expedientes")
def admin_entrega():
    """{codigo, tramite, fecha (AAAA-MM-DD o vacío para quitarla), motivo?}: la fecha que le prometes al cliente."""
    d = cuerpo_json()
    codigo = str(d.get("codigo", "")).strip().upper()[:12]
    db = get_db()
    try:
        tid = int(d.get("tramite"))
    except (TypeError, ValueError):
        return error("Elige el trámite.")
    t = db.execute("SELECT id, titulo, entrega_prometida FROM tramites WHERE id=? AND codigo=?", (tid, codigo)).fetchone()
    if not t:
        return error("No existe ese trámite.", 404)
    texto = str(d.get("fecha", "")).strip()
    f = _fecha_iso(texto) if texto else None
    if texto and (not f or f.year < 2024 or f.year > 2100):
        return error("La fecha no es válida.")
    motivo = str(d.get("motivo", "")).strip()[:200] or None
    db.execute("UPDATE tramites SET entrega_prometida=?, motivo_atraso=? WHERE id=?", (f.isoformat() if f else None, motivo if f else None, tid))
    registrar("Fijó la fecha de entrega" if f else "Quitó la fecha de entrega", codigo,
              f"{t['titulo']}: {f.isoformat()}" + (f" · {motivo}" if motivo else "") if f else t["titulo"])
    db.commit()
    return jsonify({"ok": True, "expediente": un_expediente(db, codigo)})


@app.post("/api/admin/recordatorios-auto")
@requiere("usuarios")
def admin_recordatorios_auto():
    """{valor}: activa o apaga el envío automático de recordatorios de cotizaciones (solo el administrador principal)."""
    if not es_dueno():
        return error("Solo el administrador principal puede cambiar esto.", 403)
    on = cuerpo_json().get("valor") is True
    db = get_db()
    db.execute("INSERT INTO ajustes (clave, valor) VALUES ('recordatorios_auto', ?) ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor", ("1" if on else "0",))
    registrar("Activó los recordatorios automáticos" if on else "Apagó los recordatorios automáticos")
    db.commit()
    return jsonify({"ok": True, "recordatorios_auto": on})


@app.post("/api/admin/agregar")
@requiere("expedientes")
def admin_agregar():
    """Agrega otro trámite al mismo código: {codigo, servicio, titulo?, precio?}."""
    d = cuerpo_json()
    codigo = str(d.get("codigo", "")).strip().upper()[:12]
    db = get_db()
    if not db.execute("SELECT 1 FROM seguimiento WHERE codigo=?", (codigo,)).fetchone():
        return error("No existe ese código.", 404)
    pedido = servicio_pedido(d, catalogo())
    if isinstance(pedido, str):
        return error(pedido)
    if len(tramites_de(db, codigo)) >= 15:
        return error("Un expediente puede tener hasta 15 trámites.")
    agregar_tramite(db, codigo, *pedido, ahora())
    recalcular(db, codigo)
    registrar("Agregó un trámite", codigo, pedido[1])
    db.commit()
    return jsonify({"ok": True, "expediente": un_expediente(db, codigo)}), 201


@app.post("/api/admin/quitar")
@requiere("expedientes")
def admin_quitar():
    """Quita un trámite agregado por error (el expediente debe quedar con al menos uno)."""
    d = cuerpo_json()
    codigo = str(d.get("codigo", "")).strip().upper()[:12]
    db = get_db()
    items = tramites_de(db, codigo)
    try:
        tid = int(d.get("tramite"))
    except (TypeError, ValueError):
        tid = 0
    if tid not in {t["id"] for t in items}:
        return error("Ese trámite no existe.", 404)
    if len(items) == 1:
        return error("El expediente debe tener al menos un trámite.")
    db.execute("DELETE FROM tramites WHERE id=? AND codigo=?", (tid, codigo))
    recalcular(db, codigo)
    registrar("Quitó un trámite", codigo, next(t["titulo"] for t in items if t["id"] == tid))
    db.commit()
    return jsonify({"ok": True, "expediente": un_expediente(db, codigo)})


@app.post("/api/admin/nuevo")
@requiere("expedientes")
def admin_nuevo():
    """Crea un expediente (uno o varios trámites con un solo código) para un cliente de WhatsApp."""
    d = cuerpo_json()
    nombre = str(d.get("nombre", "")).strip()[:80]
    contacto = str(d.get("contacto", "")).strip()[:120]
    pais = str(d.get("pais", "rd")).strip()
    mensaje = str(d.get("mensaje", "")).strip()[:1000]
    origen = str(d.get("origen", "")).strip()[:40]
    cat = catalogo()
    if len(nombre) < 2:
        return error("Escribe el nombre del cliente.")
    pedidos_raw = d.get("servicios") or [{"servicio": d.get("servicio"), "titulo": d.get("titulo"), "precio": d.get("precio")}]
    if not isinstance(pedidos_raw, list) or not 1 <= len(pedidos_raw) <= 15:
        return error("Agrega entre 1 y 15 trámites.")
    pedidos = []
    for item in pedidos_raw:
        p = servicio_pedido(item if isinstance(item, dict) else {}, cat)
        if isinstance(p, str):
            return error(p)
        pedidos.append(p)
    if pais not in calculos.PAISES_VALIDOS:
        pais = "rd"
    db = get_db()
    existe = lambda c: db.execute("SELECT 1 FROM seguimiento WHERE codigo=?", (c,)).fetchone() is not None
    codigo = calculos.generar_codigo(existe)
    precios = [p[2] for p in pedidos]
    total = sum(precios) if all(x is not None for x in precios) else None
    ts = ahora()
    db.execute("INSERT INTO solicitudes (codigo, nombre, pais, servicio, contacto, mensaje, moneda, total_estimado, creado,"
               " idioma, pais_detalle, origen, origen_detalle, pagina, dispositivo) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (codigo, nombre, pais, pedidos[0][0], contacto, mensaje, "DOP", total, ts, "es", "",
                clasificar_origen(origen) if origen else "whatsapp", origen or "creado en el panel", "panel", ""))
    db.execute("INSERT INTO seguimiento (codigo, servicio, cliente, paso, estado, detalle, actualizado)"
               " VALUES (?,?,?,?,?,?,?)",
               (codigo, pedidos[0][1], calculos.nombre_publico(nombre), 1, "Solicitud Recibida", DETALLE_INICIAL, ts))
    for sid, titulo, precio in pedidos:
        agregar_tramite(db, codigo, sid, titulo, precio, ts)
    recalcular(db, codigo)
    registrar("Creó el expediente", codigo, f"{nombre}: " + ", ".join(p[1] for p in pedidos))
    db.commit()
    return jsonify({"ok": True, "expediente": un_expediente(db, codigo)}), 201


def _codigo_existente(d: dict) -> str | None:
    codigo = str(d.get("codigo", "")).strip().upper()[:12]
    return codigo if get_db().execute("SELECT 1 FROM seguimiento WHERE codigo=? AND eliminado IS NULL", (codigo,)).fetchone() else None


def _fecha_dia(valor) -> str:
    """'2026-10-29' (si no viene o es inválida, hoy)."""
    try:
        return datetime.strptime(str(valor)[:10], "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        return datetime.now(timezone(timedelta(hours=-4))).strftime("%Y-%m-%d")  # hoy en República Dominicana


TIPOS_PAGO = {"anticipo": "Anticipo 50%", "saldo": "Saldo 50%", "otro": "Otro pago"}


@app.post("/api/admin/pago")
@requiere("pagos")
def admin_pago():
    """Registra un pago del cliente: {codigo, tipo (anticipo|saldo|otro), monto, metodo, fecha?, nota?}."""
    d = cuerpo_json()
    codigo = _codigo_existente(d)
    if not codigo:
        return error("No existe ese código.", 404)
    monto = numero(d.get("monto"))
    if monto is None or not 0 < monto <= 50_000_000:
        return error("Escribe el monto recibido.")
    tipo = str(d.get("tipo", "otro")) if str(d.get("tipo")) in TIPOS_PAGO else "otro"
    db, yo = get_db(), usuario_actual()
    # lo que registra administración o contabilidad ya queda confirmado; lo demás espera su confirmación
    estado = "confirmado" if puede_validar() else "pendiente"
    metodo = str(d.get("metodo", "")).strip()[:40]
    db.execute("INSERT INTO pagos (codigo, tipo, monto, metodo, fecha, nota, creado, estado, registrado_por, validado_por, validado_en, via_whatsapp)"
               " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
               (codigo, tipo, round(monto, 2), metodo, _fecha_dia(d.get("fecha")), str(d.get("nota", "")).strip()[:200], ahora(),
                estado, yo["usuario"], yo["usuario"] if estado == "confirmado" else None, ahora() if estado == "confirmado" else None,
                1 if d.get("whatsapp") else 0))
    pid = db.execute("SELECT last_insert_rowid()").fetchone()[0]
    comp = db.execute("SELECT id FROM comprobantes WHERE id=? AND codigo=? AND estado='nuevo'", (numero(d.get("comprobante_id")), codigo)).fetchone() \
        if d.get("comprobante_id") else None
    if comp:
        db.execute("UPDATE pagos SET comprobante_id=? WHERE id=?", (comp["id"], pid))
        db.execute("UPDATE comprobantes SET estado='usado', pago_id=?, revisado_por=?, revisado_en=? WHERE id=?", (pid, yo["usuario"], ahora(), comp["id"]))
    registrar("Registró un pago" + (" (por confirmar)" if estado == "pendiente" else "") + (" con el comprobante del cliente" if comp else ""), codigo,
              f"RD${monto:,.2f} · {TIPOS_PAGO[tipo]} · {metodo}" + (" · llegó por WhatsApp" if d.get("whatsapp") else ""))
    db.commit()
    if estado == "pendiente":
        avisar_pago_por_confirmar(db, codigo, monto, metodo, yo["nombre"])
    return jsonify({"ok": True, "estado": estado, "expediente": un_expediente(db, codigo)}), 201


def correos_validadores(db: sqlite3.Connection) -> list[str]:
    lista = [r["correo"] for r in db.execute("SELECT correo, permisos FROM usuarios WHERE activo=1 AND correo IS NOT NULL AND correo<>''")
             if {"validar_pagos", "usuarios"} & set(_permisos(r["permisos"]))]
    if os.environ.get("NOTIFY_TO"):
        lista.append(os.environ["NOTIFY_TO"])
    return [c for c in lista if avisos.valido(c)]


def avisar_pago_por_confirmar(db: sqlite3.Connection, codigo: str, monto: float, metodo: str, quien: str) -> None:
    """Aviso en la campana (solo para quien confirma pagos) y correo a administración y contabilidad."""
    sol = db.execute("SELECT nombre FROM solicitudes WHERE codigo=?", (codigo,)).fetchone()
    nombre = sol["nombre"] if sol else codigo
    titulo = f"Pago por confirmar: RD${monto:,.2f}"
    db.execute("INSERT INTO avisos (tipo, titulo, detalle, codigo, creado, usuario) VALUES (?,?,?,?,?,?)",
               ("pago", titulo, f"{nombre} · {metodo or 'sin método'} · registró {quien}"[:200], codigo, ahora(), usuario_actual()["usuario"] if usuario_actual() else None))
    db.commit()
    notificar_push(db, lambda perms: bool({"validar_pagos", "usuarios"} & perms), titulo, f"{nombre} · {codigo} · registró {quien}", codigo)
    para = correos_validadores(db)
    if not para or not avisos.configurado():
        return
    texto, html_ = avisos.plantilla(titulo, "Hola:", ["Un gestor registró un pago que necesita tu confirmación. Revisa que el dinero llegó antes de confirmarlo."],
                                    datos=[("Código", codigo), ("Cliente", nombre), ("Monto", f"RD${monto:,.2f}"), ("Método", metodo or "—"), ("Registró", quien)],
                                    boton=("Revisar en el panel", f"{avisos.sitio()}/admin"),
                                    pie="Aviso interno: lo reciben administración y contabilidad.")
    avisos.enviar(para, f"{titulo} · {codigo}", texto, html_, al_terminar=anotar_correo(codigo, para, titulo, "equipo"))


@app.post("/api/admin/pago/validar")
@requiere("pagos")
def admin_pago_validar():
    """Administración o contabilidad confirma o rechaza un pago: {codigo, id, accion: confirmar|rechazar, motivo?}."""
    if not puede_validar():
        return error("Solo administración o contabilidad pueden confirmar pagos.", 403)
    d = cuerpo_json()
    codigo = _codigo_existente(d)
    db = get_db()
    fila = db.execute("SELECT * FROM pagos WHERE id=? AND codigo=?", (numero(d.get("id")), codigo)).fetchone() if codigo else None
    if not fila:
        return error("Ese pago no existe.", 404)
    accion = str(d.get("accion", ""))
    motivo = str(d.get("motivo", "") or "").strip()[:200]
    if accion not in ("confirmar", "rechazar"):
        return error("Elige confirmar o rechazar.")
    if accion == "rechazar" and len(motivo) < 3:
        return error("Escribe por qué se rechaza (por ejemplo: no llegó la transferencia).")
    estado = "confirmado" if accion == "confirmar" else "rechazado"
    avisar = 0 if d.get("avisar") is False else 1
    db.execute("UPDATE pagos SET estado=?, validado_por=?, validado_en=?, motivo=?, avisar_cliente=? WHERE id=?",
               (estado, usuario_actual()["usuario"], ahora(), motivo or None, avisar, fila["id"]))
    registrar("Confirmó un pago" if estado == "confirmado" else "Rechazó un pago", codigo,
              f"RD${fila['monto']:,.2f} · {TIPOS_PAGO.get(fila['tipo'], fila['tipo'])}" + (f" · {motivo}" if motivo else "")
              + ("" if avisar or estado == "confirmado" else " (sin avisar al cliente)"))
    db.commit()
    return jsonify({"ok": True, "estado": estado, "expediente": un_expediente(db, codigo)})


@app.post("/api/admin/archivos/liberar")
@requiere("pagos")
def admin_archivos_liberar():
    """Administración o contabilidad desbloquea (o vuelve a bloquear) los archivos finales: {codigo, liberar: true|false}."""
    if not puede_validar():
        return error("Solo administración o contabilidad pueden desbloquear los archivos.", 403)
    d = cuerpo_json()
    codigo = _codigo_existente(d)
    if not codigo:
        return error("No existe ese código.", 404)
    db, yo = get_db(), usuario_actual()
    liberar = d.get("liberar") is not False
    db.execute("UPDATE seguimiento SET archivos_liberados=?, archivos_liberados_por=? WHERE codigo=?",
               (ahora() if liberar else None, yo["usuario"] if liberar else None, codigo))
    registrar("Desbloqueó los archivos del cliente" if liberar else "Quitó el desbloqueo manual de los archivos", codigo)
    db.commit()
    return jsonify({"ok": True, "expediente": un_expediente(db, codigo)})


@app.post("/api/admin/pago/quitar")
@requiere("pagos")
def admin_pago_quitar():
    d = cuerpo_json()
    codigo = _codigo_existente(d)
    db = get_db()
    fila = db.execute("SELECT monto, tipo, estado, registrado_por FROM pagos WHERE id=? AND codigo=?",
                      (numero(d.get("id")), codigo)).fetchone() if codigo else None
    if not fila:
        return error("Ese pago no existe.", 404)
    if not puede_validar() and not (fila["estado"] == "pendiente" and fila["registrado_por"] == usuario_actual()["usuario"]):
        return error("Solo administración o contabilidad pueden borrar un pago ya confirmado.", 403)
    db.execute("DELETE FROM pagos WHERE id=? AND codigo=?", (numero(d.get("id")), codigo))
    registrar("Borró un pago", codigo, f"RD${fila['monto']:,.2f} · {TIPOS_PAGO.get(fila['tipo'], fila['tipo'])}")
    db.commit()
    return jsonify({"ok": True, "expediente": un_expediente(db, codigo)})


@app.post("/api/admin/nota")
@requiere("expedientes")
def admin_nota():
    """Nota interna del expediente (el cliente no la ve): {codigo, texto}."""
    d = cuerpo_json()
    codigo = _codigo_existente(d)
    if not codigo:
        return error("No existe ese código.", 404)
    texto = str(d.get("texto", "")).strip()[:1000]
    if len(texto) < 2:
        return error("Escribe la nota.")
    db = get_db()
    db.execute("INSERT INTO notas (codigo, texto, creado) VALUES (?,?,?)", (codigo, texto, ahora()))
    registrar("Agregó una nota", codigo, texto[:120])
    db.commit()
    return jsonify({"ok": True, "expediente": un_expediente(db, codigo)}), 201


@app.post("/api/admin/nota/quitar")
@requiere("expedientes")
def admin_nota_quitar():
    d = cuerpo_json()
    codigo = _codigo_existente(d)
    db = get_db()
    if not codigo or not db.execute("DELETE FROM notas WHERE id=? AND codigo=?", (numero(d.get("id")), codigo)).rowcount:
        return error("Esa nota no existe.", 404)
    registrar("Borró una nota", codigo)
    db.commit()
    return jsonify({"ok": True, "expediente": un_expediente(db, codigo)})


@app.post("/api/admin/docs")
@requiere("expedientes")
def admin_docs():
    """Documentos recibidos de un trámite: {codigo, tramite, docs: ["Pasaporte…", …]}."""
    d = cuerpo_json()
    codigo = _codigo_existente(d)
    if not codigo:
        return error("No existe ese código.", 404)
    docs = d.get("docs")
    if not isinstance(docs, list):
        return error("Lista de documentos inválida.")
    docs = [str(x).strip()[:160] for x in docs if str(x).strip()][:30]
    db = get_db()
    if not db.execute("UPDATE tramites SET docs=? WHERE id=? AND codigo=?",
                      (json.dumps(docs, ensure_ascii=False), numero(d.get("tramite")), codigo)).rowcount:
        return error("Ese trámite no existe.", 404)
    registrar("Actualizó documentos recibidos", codigo, f"{len(docs)} recibidos")
    db.commit()
    return jsonify({"ok": True, "expediente": un_expediente(db, codigo)})


@app.post("/api/admin/docs/pedir")
@requiere("expedientes")
def admin_docs_pedir():
    """Documentos específicos que se le piden al cliente (cada uno tendrá su espacio en Rastrear): {codigo, docs: [...]}."""
    d = cuerpo_json()
    codigo = _codigo_existente(d)
    if not codigo:
        return error("No existe ese código.", 404)
    docs = d.get("docs")
    if not isinstance(docs, list):
        return error("Lista de documentos inválida.")
    limpio = []
    for x in docs:
        x = re.sub(r"\s+", " ", str(x)).strip()[:80]
        if x and x not in limpio:
            limpio.append(x)
    db = get_db()
    db.execute("UPDATE seguimiento SET docs_pedidos=? WHERE codigo=?", (json.dumps(limpio[:20], ensure_ascii=False), codigo))
    registrar("Actualizó los documentos que pide al cliente", codigo, ", ".join(limpio[:20])[:200])
    db.commit()
    return jsonify({"ok": True, "expediente": un_expediente(db, codigo)})


@app.post("/api/admin/archivo")
@requiere_admin
def admin_archivo():
    """Sube documentos: clase «entrega» (para el cliente) o «recibido» (lo que mandó el cliente). Formulario: codigo, clase, archivo."""
    clase = str(request.form.get("clase", "entrega"))
    if clase not in CLASES_ARCHIVO:
        return error("Clase de documento no válida.")
    if clase == "entrega" and not puede("expedientes"):
        return error("Tu usuario no tiene permiso para esto. Pídeselo al administrador.", 403)
    if clase == "recibido" and not (puede("expedientes") or puede("pagos")):
        return error("Tu usuario no tiene permiso para esto. Pídeselo al administrador.", 403)
    codigo = str(request.form.get("codigo", "")).strip().upper()[:12]
    db = get_db()
    if not db.execute("SELECT 1 FROM seguimiento WHERE codigo=? AND eliminado IS NULL", (codigo,)).fetchone():
        return error("No existe ese código.", 404)
    subidos = request.files.getlist("archivo")
    if not subidos:
        return error("Elige al menos un archivo.")
    if len(archivos_de(db, codigo, clase)) + len(subidos) > MAX_ARCHIVOS_CODIGO:
        return error(f"Un expediente puede tener hasta {MAX_ARCHIVOS_CODIGO} documentos.")
    carpeta = carpeta_archivos() / codigo
    carpeta.mkdir(parents=True, exist_ok=True)
    nombres = []
    for f in subidos:
        nombre = re.sub(r"[^\w.\- ()áéíóúñÁÉÍÓÚÑ]", "_", Path(f.filename or "documento").name)[:100] or "documento"
        ext = Path(nombre).suffix.lower()
        if ext not in TIPOS_ARCHIVO:
            return error(f"«{nombre}»: solo se aceptan PDF, JPG, PNG o WEBP.")
        datos = f.read(MAX_ARCHIVO + 1)
        if len(datos) > MAX_ARCHIVO:
            return error(f"«{nombre}» pesa más de 10 MB.")
        if not _es_tipo_real(datos[:16], ext):
            return error(f"«{nombre}» no parece un {ext[1:].upper()} válido.")
        guardado = f"{secrets.token_hex(12)}{ext}"
        (carpeta / guardado).write_bytes(datos)
        db.execute("INSERT INTO archivos (codigo, nombre, archivo, tipo, tamano, creado, usuario, clase, estado, nota)"
                   " VALUES (?,?,?,?,?,?,?,?,?,?)",
                   (codigo, nombre, f"{codigo}/{guardado}", TIPOS_ARCHIVO[ext], len(datos), ahora(), usuario_actual()["usuario"],
                    clase, "nuevo" if clase == "recibido" else "", str(request.form.get("cual", "")).strip()[:80] or None))
        nombres.append(nombre)
    yo = usuario_actual()
    registrar("Subió documentos para entregar" if clase == "entrega" else "Subió documentos recibidos del cliente", codigo, ", ".join(nombres))
    db.commit()
    if clase == "recibido":
        sol = db.execute("SELECT nombre FROM solicitudes WHERE codigo=?", (codigo,)).fetchone()
        cliente = sol["nombre"] if sol else codigo
        titulo = f"Documento recibido: {nombres[0]}" + (f" y {len(nombres) - 1} más" if len(nombres) > 1 else "")
        db.execute("INSERT INTO avisos (tipo, titulo, detalle, codigo, creado, usuario) VALUES (?,?,?,?,?,?)",
                   ("recibido", titulo[:200], f"{cliente} · lo subió {yo['nombre']}"[:200], codigo, ahora(), yo["usuario"]))
        db.commit()
        avisar_equipo_correo(db, lambda perms: bool({"pagos", "validar_pagos", "usuarios"} & perms), titulo,
                             f"{cliente} · {codigo} · lo subió {yo['nombre']}", codigo,
                             ["Un documento del cliente está en el expediente, listo para revisar o validar."], excluir=yo["id"])
    return jsonify({"ok": True, "expediente": un_expediente(db, codigo)}), 201


def avisar_equipo_correo(db: sqlite3.Connection, a_quien, titulo: str, cuerpo: str, codigo: str | None,
                         parrafos: list[str], excluir: int | None = None) -> None:
    """Notificación al teléfono + correo a los usuarios del equipo que cumplen a_quien(permisos)."""
    notificar_push(db, a_quien, titulo, cuerpo, codigo, excluir=excluir)
    para = [r["correo"] for r in db.execute("SELECT id, correo, permisos FROM usuarios WHERE activo=1 AND correo IS NOT NULL AND correo<>''")
            if r["id"] != excluir and a_quien(set(_permisos(r["permisos"]))) and avisos.valido(r["correo"])]
    if not para or not avisos.configurado():
        return
    texto, html_ = avisos.plantilla(titulo, "Hola:", parrafos,
                                    datos=[("Código", codigo or "—"), ("Detalle", cuerpo)],
                                    boton=("Abrir el panel", f"{avisos.sitio()}/admin"),
                                    pie="Aviso interno del panel de TramitaFácil RD.")
    avisos.enviar(para, f"{titulo}" + (f" · {codigo}" if codigo else ""), texto, html_,
                  al_terminar=anotar_correo(codigo, para, titulo, "equipo"))


@app.post("/api/admin/archivo/quitar")
@requiere_admin
def admin_archivo_quitar():
    d = cuerpo_json()
    codigo = str(d.get("codigo", "")).strip().upper()[:12]
    db = get_db()
    r = db.execute("SELECT * FROM archivos WHERE id=? AND codigo=?", (numero(d.get("id")), codigo)).fetchone()
    if not r:
        return error("Ese documento no existe.", 404)
    if r["clase"] == "entrega" and not puede("expedientes"):
        return error("Tu usuario no tiene permiso para esto. Pídeselo al administrador.", 403)
    if r["clase"] == "recibido" and not (puede("expedientes") or puede("pagos")):
        return error("Tu usuario no tiene permiso para esto. Pídeselo al administrador.", 403)
    (carpeta_archivos() / r["archivo"]).unlink(missing_ok=True)
    db.execute("DELETE FROM archivos WHERE id=?", (r["id"],))
    registrar("Quitó un documento" + (" recibido" if r["clase"] == "recibido" else " para entregar"), codigo, r["nombre"])
    db.commit()
    return jsonify({"ok": True, "expediente": un_expediente(db, codigo)})


@app.get("/api/admin/archivo/<int:aid>")
@requiere_admin
def admin_archivo_ver(aid: int):
    r = get_db().execute("SELECT * FROM archivos WHERE id=?", (aid,)).fetchone()
    ruta = carpeta_archivos() / r["archivo"] if r else None
    if not r or not ruta.is_file():
        return error("Ese documento no existe.", 404)
    return send_file(ruta, mimetype=r["tipo"], download_name=r["nombre"])


@app.post("/api/admin/archivo/validar")
@requiere_admin
def admin_archivo_validar():
    """Valida o rechaza un documento recibido del cliente: {codigo, id, accion: validar|rechazar, motivo?}."""
    if not puede_validar():
        return error("Solo administración o contabilidad pueden validar documentos.", 403)
    d = cuerpo_json()
    codigo = _codigo_existente(d)
    db = get_db()
    r = db.execute("SELECT * FROM archivos WHERE id=? AND codigo=? AND clase='recibido'", (numero(d.get("id")), codigo)).fetchone() if codigo else None
    if not r:
        return error("Ese documento no existe.", 404)
    accion = str(d.get("accion", ""))
    motivo = str(d.get("motivo", "") or "").strip()[:200]
    if accion not in ("validar", "rechazar"):
        return error("Elige validar o rechazar.")
    if accion == "rechazar" and len(motivo) < 3:
        return error("Escribe por qué se rechaza (por ejemplo: ilegible o no corresponde).")
    estado = "validado" if accion == "validar" else "rechazado"
    yo = usuario_actual()
    db.execute("UPDATE archivos SET estado=?, revisado_por=?, motivo=? WHERE id=?", (estado, yo["usuario"], motivo or None, r["id"]))
    registrar("Validó un documento recibido" if estado == "validado" else "Rechazó un documento recibido", codigo,
              r["nombre"] + (f" · {motivo}" if motivo else ""))
    db.commit()
    # al gestor que lo subió le interesa saberlo
    quien = db.execute("SELECT id FROM usuarios WHERE usuario=? AND activo=1", (r["usuario"],)).fetchone()
    if quien and quien["id"] != yo["id"]:
        notificar_push(db, None, f"Documento {estado}: {r['nombre']}"[:120],
                       f"{codigo} · {yo['nombre']}" + (f": {motivo}" if motivo else ""), codigo, solo_usuario=quien["id"])
    return jsonify({"ok": True, "expediente": un_expediente(db, codigo)})


@app.post("/api/admin/avisar-equipo")
@requiere_admin
def admin_avisar_equipo():
    """Aviso de un miembro del equipo al equipo: {codigo, texto, para: todos|confirman}."""
    d = cuerpo_json()
    codigo = _codigo_existente(d)
    if not codigo:
        return error("No existe ese código.", 404)
    texto = str(d.get("texto", "") or "").strip()[:200]
    if len(texto) < 3:
        return error("Escribe el aviso para el equipo.")
    yo = usuario_actual()
    db = get_db()
    solo_confirman = str(d.get("para", "confirman")) == "confirman"
    a_quien = (lambda perms: bool({"validar_pagos", "usuarios"} & perms)) if solo_confirman \
        else (lambda perms: bool({"expedientes", "pagos", "validar_pagos", "usuarios"} & perms))
    sol = db.execute("SELECT nombre FROM solicitudes WHERE codigo=?", (codigo,)).fetchone()
    cliente = sol["nombre"] if sol else codigo
    titulo = f"Aviso de {yo['nombre']}: {texto}"[:120]
    db.execute("INSERT INTO avisos (tipo, titulo, detalle, codigo, creado, usuario) VALUES (?,?,?,?,?,?)",
               ("equipo" if not solo_confirman else "recibido", titulo[:200], f"{cliente} · {codigo}"[:200], codigo, ahora(), yo["usuario"]))
    registrar("Avisó al equipo", codigo, texto)
    db.commit()
    avisar_equipo_correo(db, a_quien, titulo, f"{cliente} · {codigo}", codigo,
                         [f"{yo['nombre']} dejó este aviso sobre el expediente {codigo}:", texto], excluir=yo["id"])
    return jsonify({"ok": True})


@app.post("/api/admin/archivo/enviar")
@requiere("expedientes")
def admin_archivo_enviar():
    """Envía al correo del cliente sus documentos (adjuntos si caben, y siempre los enlaces)."""
    codigo = str(cuerpo_json().get("codigo", "")).strip().upper()[:12]
    db = get_db()
    sol = db.execute("SELECT nombre, contacto, idioma FROM solicitudes WHERE codigo=?", (codigo,)).fetchone()
    archivos = archivos_de(db, codigo)
    if not archivos:
        return error("Primero sube los documentos.")
    if not archivos_desbloqueados(db, codigo):
        return error("Los archivos siguen bloqueados: el cliente aún no completa el 50% restante. Confirma su pago o desbloquéalos antes de enviarlos.")
    para = avisos.correo_de(sol["contacto"]) if sol else ""
    if not para:
        return error("Este cliente no tiene correo. Agrégalo en «Editar datos del cliente» o envíalos por WhatsApp.")
    if not avisos.configurado():
        return error("El envío de correos aún no está activado. En el servidor escribe: tramita correo", 503)
    T = avisos.textos(sol["idioma"])
    texto, html_ = avisos.plantilla(T["docs_t"], T["hola"].format(nombre=sol["nombre"].split()[0]), [T["docs"]],
                                    datos=[(T["codigo"], codigo)],
                                    enlaces=[(a["nombre"], enlace_descarga(a["id"])) for a in archivos],
                                    boton=(T["boton"], f"{avisos.sitio()}/rastreo?c={codigo}"), pie=T["vence"] + " " + T["pie"])
    asunto = T["docs_asunto"].format(codigo=codigo)
    avisos.enviar([para], asunto, texto, html_, adjuntos=[(a["nombre"], carpeta_archivos() / a["archivo"]) for a in archivos],
                  al_terminar=anotar_correo(codigo, [para], asunto, "documentos"))
    registrar("Envió los documentos por correo", codigo, para)
    db.commit()
    return jsonify({"ok": True, "para": para, "expediente": un_expediente(db, codigo)})


# ---------------------------------------------------------------- zafacón (solo administradores)
DIAS_ZAFACON = 7
TABLAS_CLIENTE = ("tramites", "pagos", "notas", "archivos", "comprobantes", "correos", "avisos", "recordatorios", "solicitudes", "seguimiento")


def _digitos_tel(contacto: str | None) -> set[str]:
    return {re.sub(r"\D", "", x)[-8:] for x in str(contacto or "").split("·") if "@" not in x and len(re.sub(r"\D", "", x)) >= 7}


def purgar_zafacon(db: sqlite3.Connection) -> int:
    """Borra por completo (con sus documentos) lo que lleva más de 7 días en el zafacón."""
    limite = (datetime.now(timezone.utc) - timedelta(days=DIAS_ZAFACON)).isoformat(timespec="seconds")
    viejos = [r[0] for r in db.execute("SELECT codigo FROM seguimiento WHERE eliminado IS NOT NULL AND eliminado < ?", (limite,))]
    for codigo in viejos:
        for a in db.execute("SELECT archivo FROM archivos WHERE codigo=? UNION ALL SELECT archivo FROM comprobantes WHERE codigo=?", (codigo, codigo)).fetchall():
            (carpeta_archivos() / a[0]).unlink(missing_ok=True)
        try:
            (carpeta_archivos() / codigo).rmdir()
        except OSError:
            pass
        for tabla in TABLAS_CLIENTE:
            db.execute(f"DELETE FROM {tabla} WHERE codigo=?", (codigo,))
        db.execute("DELETE FROM actividad WHERE codigo=?", (codigo,))  # el historial tenía datos personales
        db.execute("INSERT INTO actividad (usuario, accion, codigo, detalle, fecha) VALUES (?,?,?,?,?)",
                   ("sistema", "Borró definitivamente un cliente del zafacón", None, f"{codigo} (pasaron {DIAS_ZAFACON} días)", ahora()))
    if viejos:
        db.commit()
    return len(viejos)


@app.post("/api/admin/eliminar")
@requiere("usuarios")
def admin_eliminar():
    """Mueve un cliente al zafacón: {codigo, motivo?}. Se puede reactivar durante 7 días."""
    d = cuerpo_json()
    codigo = _codigo_existente(d)
    if not codigo:
        return error("No existe ese código.", 404)
    motivo = str(d.get("motivo", "") or "").strip()[:200]
    db = get_db()
    db.execute("UPDATE seguimiento SET eliminado=?, eliminado_por=?, eliminado_motivo=? WHERE codigo=?",
               (ahora(), usuario_actual()["usuario"], motivo or None, codigo))
    registrar("Movió el cliente al zafacón", codigo, motivo or f"se borrará en {DIAS_ZAFACON} días si no se reactiva")
    db.commit()
    return jsonify({"ok": True, "dias": DIAS_ZAFACON})


@app.get("/api/admin/zafacon")
@requiere("usuarios")
def admin_zafacon():
    db = get_db()
    purgar_zafacon(db)
    filas = db.execute("SELECT codigo FROM seguimiento WHERE eliminado IS NOT NULL ORDER BY eliminado DESC").fetchall()
    activos = db.execute("SELECT o.contacto, o.creado FROM solicitudes o JOIN seguimiento s ON s.codigo = o.codigo WHERE s.eliminado IS NULL").fetchall()
    lista = []
    for f in filas:
        e = un_expediente(db, f["codigo"])
        s = db.execute("SELECT eliminado, eliminado_por, eliminado_motivo FROM seguimiento WHERE codigo=?", (f["codigo"],)).fetchone()
        vence = datetime.fromisoformat(s["eliminado"]) + timedelta(days=DIAS_ZAFACON)
        quedan = max(0, (vence - datetime.now(timezone.utc)).total_seconds())
        # ¿volvió a aparecer? otra solicitud activa, después de eliminarlo, con el mismo correo o el mismo WhatsApp
        correo, tels = avisos.correo_de(e.get("contacto")), _digitos_tel(e.get("contacto"))
        volvio = any((o["creado"] or "") >= s["eliminado"] and ((correo and avisos.correo_de(o["contacto"]) == correo) or (tels & _digitos_tel(o["contacto"])))
                     for o in activos)
        lista.append({"codigo": e["codigo"], "nombre": e.get("nombre") or e.get("cliente"), "contacto": e.get("contacto"), "pais": e.get("pais"),
                      "tramites": [t["titulo"] for t in e["tramites"]], "paso": e["paso"], "estado": e["estado"],
                      "eliminado": s["eliminado"], "eliminado_por": s["eliminado_por"], "motivo": s["eliminado_motivo"],
                      "vence": vence.isoformat(timespec="seconds"), "dias_restantes": int(quedan // 86400) + (1 if quedan % 86400 else 0),
                      "volvio": volvio})
    return jsonify({"ok": True, "zafacon": lista, "dias": DIAS_ZAFACON})


@app.post("/api/admin/restaurar")
@requiere("usuarios")
def admin_restaurar():
    """Reactiva un cliente del zafacón tal como estaba: {codigo}."""
    codigo = str(cuerpo_json().get("codigo", "")).strip().upper()[:12]
    db = get_db()
    if not db.execute("SELECT 1 FROM seguimiento WHERE codigo=? AND eliminado IS NOT NULL", (codigo,)).fetchone():
        return error("Ese cliente ya no está en el zafacón.", 404)
    db.execute("UPDATE seguimiento SET eliminado=NULL, eliminado_por=NULL, eliminado_motivo=NULL WHERE codigo=?", (codigo,))
    registrar("Reactivó el cliente desde el zafacón", codigo)
    db.commit()
    return jsonify({"ok": True, "expediente": un_expediente(db, codigo)})


@app.get("/api/admin/comprobante/<int:cid>")
@requiere("pagos")
def admin_comprobante_ver(cid: int):
    r = get_db().execute("SELECT * FROM comprobantes WHERE id=?", (cid,)).fetchone()
    ruta = carpeta_archivos() / r["archivo"] if r else None
    if not r or not ruta.is_file():
        return error("Ese comprobante no existe.", 404)
    return send_file(ruta, mimetype=r["tipo"], download_name=r["nombre"])


@app.post("/api/admin/comprobante/descartar")
@requiere("pagos")
def admin_comprobante_descartar():
    """Marca un comprobante como no válido: {codigo, id, motivo} (administración o contabilidad)."""
    if not puede_validar():
        return error("Solo administración o contabilidad pueden descartar un comprobante.", 403)
    d = cuerpo_json()
    codigo = _codigo_existente(d)
    motivo = str(d.get("motivo", "") or "").strip()[:200]
    db = get_db()
    r = db.execute("SELECT * FROM comprobantes WHERE id=? AND codigo=? AND estado='nuevo'", (numero(d.get("id")), codigo)).fetchone() if codigo else None
    if not r:
        return error("Ese comprobante ya fue revisado o no existe.", 404)
    if len(motivo) < 3:
        return error("Escribe por qué se descarta (por ejemplo: comprobante ilegible o de otro cliente).")
    avisar = 0 if d.get("avisar") is False else 1
    db.execute("UPDATE comprobantes SET estado='descartado', revisado_por=?, revisado_en=?, motivo=?, avisar_cliente=? WHERE id=?",
               (usuario_actual()["usuario"], ahora(), motivo, avisar, r["id"]))
    registrar("Descartó un comprobante del cliente", codigo, f"RD${(r['monto'] or 0):,.2f} · {motivo}" + ("" if avisar else " (sin avisar al cliente)"))
    db.commit()
    return jsonify({"ok": True, "expediente": un_expediente(db, codigo)})


# ---------------------------------------------------------------- notificaciones con la app cerrada (Web Push)
def claves_vapid(db: sqlite3.Connection) -> tuple[str, str] | None:
    if not push.DISPONIBLE:
        return None
    filas = dict(db.execute("SELECT clave, valor FROM ajustes WHERE clave IN ('vapid_privada', 'vapid_publica')").fetchall())
    if len(filas) < 2:
        privada, publica = push.nuevas_claves()
        db.execute("INSERT OR REPLACE INTO ajustes (clave, valor) VALUES ('vapid_privada', ?)", (privada,))
        db.execute("INSERT OR REPLACE INTO ajustes (clave, valor) VALUES ('vapid_publica', ?)", (publica,))
        db.commit()
        return privada, publica
    return filas["vapid_privada"], filas["vapid_publica"]


def notificar_push(db: sqlite3.Connection, a_quien, titulo: str, cuerpo: str, codigo: str | None = None,
                   solo_usuario: int | None = None, excluir: int | None = None) -> int:
    """Envía la notificación a los dispositivos de los usuarios activos que cumplen a_quien(permisos)."""
    claves = claves_vapid(db)
    if not claves:
        return 0
    ids = {r["id"] for r in db.execute("SELECT id, permisos FROM usuarios WHERE activo=1")
           if (r["id"] == solo_usuario if solo_usuario else a_quien(set(_permisos(r["permisos"])))) and r["id"] != excluir}
    subs = [dict(r) for r in db.execute("SELECT endpoint, p256dh, auth, usuario_id FROM push_subs").fetchall() if r["usuario_id"] in ids]
    ruta = DB_PATH

    def vencida(endpoint: str) -> None:
        con = sqlite3.connect(ruta)
        try:
            con.execute("DELETE FROM push_subs WHERE endpoint=?", (endpoint,))
            con.commit()
        finally:
            con.close()
    push.enviar(subs, {"titulo": titulo, "cuerpo": cuerpo, "url": "/admin" + (f"?c={codigo}" if codigo else ""), "tag": f"tf-{codigo or 'aviso'}"},
                claves[0], "mailto:" + (os.environ.get("NOTIFY_TO") or "Tramitafacilrd@gmail.com"), vencida)
    return len(subs)


@app.get("/api/admin/push/clave")
@requiere_admin
def admin_push_clave():
    claves = claves_vapid(get_db())
    u = usuario_actual()
    n = get_db().execute("SELECT COUNT(*) FROM push_subs WHERE usuario_id=?", (u["id"],)).fetchone()[0]
    return jsonify({"ok": True, "disponible": bool(claves), "clave": claves[1] if claves else None, "dispositivos": n})


@app.post("/api/admin/push/suscribir")
@requiere_admin
def admin_push_suscribir():
    d = cuerpo_json()
    endpoint = str(d.get("endpoint", ""))[:600]
    llaves = d.get("keys") or {}
    if not endpoint.startswith("https://") or not llaves.get("p256dh") or not llaves.get("auth"):
        return error("Suscripción no válida.")
    db = get_db()
    db.execute("INSERT INTO push_subs (usuario_id, endpoint, p256dh, auth, creado, dispositivo) VALUES (?,?,?,?,?,?)"
               " ON CONFLICT(endpoint) DO UPDATE SET usuario_id=excluded.usuario_id, p256dh=excluded.p256dh, auth=excluded.auth",
               (usuario_actual()["id"], endpoint, str(llaves["p256dh"])[:200], str(llaves["auth"])[:100], ahora(),
                tipo_dispositivo(request.headers.get("User-Agent", ""))))
    registrar("Activó las notificaciones en un dispositivo")
    db.commit()
    return jsonify({"ok": True})


@app.post("/api/admin/push/quitar")
@requiere_admin
def admin_push_quitar():
    db = get_db()
    db.execute("DELETE FROM push_subs WHERE endpoint=? AND usuario_id=?", (str(cuerpo_json().get("endpoint", ""))[:600], usuario_actual()["id"]))
    db.commit()
    return jsonify({"ok": True})


@app.post("/api/admin/push/probar")
@requiere_admin
def admin_push_probar():
    u = usuario_actual()
    n = notificar_push(get_db(), None, "Notificaciones activadas", f"Hola, {u['nombre'].split()[0]}: así te avisaremos de solicitudes y pagos.",
                       solo_usuario=u["id"])
    if not n:
        return error("Este usuario todavía no tiene notificaciones activadas en ningún dispositivo.", 404)
    return jsonify({"ok": True, "dispositivos": n})


@app.get("/api/admin/avisos")
@requiere_admin
def admin_avisos():
    """Solicitudes nuevas para la campana del panel. Los usuarios de solo lectura no reciben avisos."""
    tipos = (["solicitud", "equipo", "vence"] if puede("expedientes") else []) + (["pago"] if puede_validar() else []) \
        + (["comprobante", "recibido"] if puede("pagos") or puede_validar() else []) + (["estado"] if es_dueno() else [])
    if not tipos:
        return jsonify({"ok": True, "avisos": [], "sin_leer": 0, "ultimo": 0, "solo_lectura": True})
    db = get_db()
    visto = db.execute("SELECT avisos_visto FROM usuarios WHERE id=?", (usuario_actual()["id"],)).fetchone()[0]
    marcas = ",".join("?" * len(tipos))
    mio = usuario_actual()["usuario"]
    lista = [dict(r) | {"nuevo": r["id"] > visto, "propio": r["usuario"] == mio} for r in db.execute(
        f"SELECT a.* FROM avisos a LEFT JOIN seguimiento s ON s.codigo = a.codigo WHERE s.eliminado IS NULL AND a.tipo IN ({marcas})"
        " ORDER BY a.id DESC LIMIT 30", tipos)]
    sin_leer = db.execute(f"SELECT COUNT(*) FROM avisos WHERE id>? AND tipo IN ({marcas})", (visto, *tipos)).fetchone()[0]
    return jsonify({"ok": True, "avisos": lista, "sin_leer": sin_leer, "ultimo": lista[0]["id"] if lista else 0})


@app.post("/api/admin/avisos/visto")
@requiere_admin
def admin_avisos_visto():
    hasta = int(numero(cuerpo_json().get("hasta")) or 0)
    db = get_db()
    db.execute("UPDATE usuarios SET avisos_visto=MAX(avisos_visto, ?) WHERE id=?", (hasta, usuario_actual()["id"]))
    db.commit()
    return jsonify({"ok": True})


# ---------------------------------------------------------------- mensajes preestablecidos para el cliente
# servicio_id '' = sirven para todos los trámites. En cada (trámite, paso) el primero (menor «orden») es el de por defecto.
MENSAJE_RECIBIDO_ANTES = "Recibimos tu solicitud. Te contactaremos pronto para validar documentos y pago."
MENSAJE_RECIBIDO = ("¡Hola! 👋 Recibimos tu solicitud en TramitaFácil RD ✅\n\nYa un asesor la está revisando. En breve te escribimos "
                    "para confirmar tus documentos y el pago, y arrancamos con tu trámite.\n\nSi tienes dudas, responde por aquí. ¡Estamos contigo! 🇩🇴")
MENSAJES_INICIALES = [
    ("", 1, MENSAJE_RECIBIDO),
    ("", 2, "Documentos y pago confirmados. Ya estamos preparando tu expediente."),
    ("", 3, "Tu expediente fue depositado en la institución. Te avisaremos de cualquier novedad."),
    ("", 4, "¡Tu trámite está listo! Te contactaremos para coordinar la entrega."),
    ("e_ticket", 1, "Para completar tu E-Ticket necesitamos: foto de la página principal de tu pasaporte y el día y la fecha de tu vuelo."),
    ("e_ticket", 4, "¡Tu E-Ticket está listo! Te enviamos el código QR para que lo presentes en el aeropuerto."),
]


def mensajes_lista(db: sqlite3.Connection) -> list[dict]:
    if not db.execute("SELECT 1 FROM ajustes WHERE clave='mensajes_iniciales'").fetchone():
        ts = ahora()
        for i, (sid, paso, texto) in enumerate(MENSAJES_INICIALES):
            db.execute("INSERT INTO mensajes (servicio_id, paso, texto, orden, actualizado, usuario) VALUES (?,?,?,?,?,?)",
                       (sid, paso, texto, i, ts, "sistema"))
        db.execute("INSERT INTO ajustes (clave, valor) VALUES ('mensajes_iniciales', ?)", (ts,))
        db.commit()
    # Una sola vez: el mensaje general de «Recibido» pasa al texto nuevo, solo si nadie lo había editado desde el panel
    if not db.execute("SELECT 1 FROM ajustes WHERE clave='mensaje_recibido_v2'").fetchone():
        db.execute("UPDATE mensajes SET texto=?, actualizado=? WHERE servicio_id='' AND paso=1 AND usuario='sistema' AND texto=?",
                   (MENSAJE_RECIBIDO, ahora(), MENSAJE_RECIBIDO_ANTES))
        db.execute("INSERT INTO ajustes (clave, valor) VALUES ('mensaje_recibido_v2', ?)", (ahora(),))
        db.commit()
    return [dict(r) for r in db.execute("SELECT id, servicio_id, paso, texto, orden, actualizado, usuario FROM mensajes ORDER BY servicio_id, paso, orden, id")]


@app.get("/api/admin/mensajes")
@requiere_admin
def admin_mensajes():
    return jsonify({"ok": True, "mensajes": mensajes_lista(get_db()), "pasos": PASOS})


@app.post("/api/admin/mensajes/guardar")
@requiere("usuarios")
def admin_mensaje_guardar():
    """Crea o edita un mensaje: {id?, servicio, paso, texto, defecto?}. «defecto» lo pone primero en su lista."""
    d = cuerpo_json()
    db = get_db()
    mensajes_lista(db)
    sid = str(d.get("servicio", "") or "").strip()
    try:
        paso = int(d.get("paso"))
    except (TypeError, ValueError):
        paso = 0
    texto = str(d.get("texto", "") or "").strip()[:500]
    if sid and sid not in catalogo()["servicios"]:
        return error("Elige un trámite válido.")
    if paso not in PASOS:
        return error("Elige un paso del 1 al 4.")
    if len(texto) < 5:
        return error("Escribe el mensaje (mínimo 5 caracteres).")
    minimo = db.execute("SELECT MIN(orden) FROM mensajes WHERE servicio_id=? AND paso=?", (sid, paso)).fetchone()[0]
    maximo = db.execute("SELECT MAX(orden) FROM mensajes WHERE servicio_id=? AND paso=?", (sid, paso)).fetchone()[0]
    nombre_srv = catalogo()["servicios"][sid]["title"] if sid else "todos los trámites"
    if d.get("id"):
        r = db.execute("SELECT * FROM mensajes WHERE id=?", (numero(d.get("id")),)).fetchone()
        if not r:
            return error("Ese mensaje ya no existe.", 404)
        orden = (minimo - 1) if d.get("defecto") and minimo is not None else r["orden"]
        db.execute("UPDATE mensajes SET texto=?, orden=?, actualizado=?, usuario=? WHERE id=?",
                   (texto, orden, ahora(), usuario_actual()["usuario"], r["id"]))
        registrar("Editó un mensaje preestablecido", None, f"{nombre_srv} · paso {paso}" + (" (por defecto)" if d.get("defecto") else ""))
    else:
        orden = ((minimo - 1) if minimo is not None else 0) if d.get("defecto") else ((maximo + 1) if maximo is not None else 0)
        db.execute("INSERT INTO mensajes (servicio_id, paso, texto, orden, actualizado, usuario) VALUES (?,?,?,?,?,?)",
                   (sid, paso, texto, orden, ahora(), usuario_actual()["usuario"]))
        registrar("Agregó un mensaje preestablecido", None, f"{nombre_srv} · paso {paso}")
    db.commit()
    return jsonify({"ok": True, "mensajes": mensajes_lista(db)})


@app.post("/api/admin/mensajes/quitar")
@requiere("usuarios")
def admin_mensaje_quitar():
    db = get_db()
    r = db.execute("SELECT * FROM mensajes WHERE id=?", (numero(cuerpo_json().get("id")),)).fetchone()
    if not r:
        return error("Ese mensaje ya no existe.", 404)
    db.execute("DELETE FROM mensajes WHERE id=?", (r["id"],))
    registrar("Quitó un mensaje preestablecido", None, r["texto"][:80])
    db.commit()
    return jsonify({"ok": True, "mensajes": mensajes_lista(db)})


@app.get("/api/admin/precios")
@requiere("precios")
def admin_precios():
    """Precios de todos los servicios (catálogo + cambios del panel) y el historial de cambios."""
    base, guardados = catalogo_base(), precios_guardados()
    ocultos = ocultos_guardados()
    incluye = incluye_guardados()
    servicios = []
    for sid, s in base["servicios"].items():
        tax, fee = guardados.get(sid, (s["tax"], s["fee"]))
        inc, dest = incluye.get(sid, (s.get("incluye", []), s.get("destacado", "")))
        servicios.append({"id": sid, "title": s["title"], "category": s["category"], "tax": _entero(tax), "fee": _entero(fee),
                          "tax_base": s["tax"], "fee_base": s["fee"], "modificado": sid in guardados, "oculto": sid in ocultos,
                          "incluye": inc, "destacado": dest, "incluye_mod": sid in incluye, "por_whatsapp": bool(s.get("por_whatsapp"))})
    historial = [dict(r) for r in get_db().execute(
        "SELECT * FROM precios_historial ORDER BY id DESC LIMIT 100").fetchall()]
    for h in historial:
        h["title"] = base["servicios"].get(h["servicio_id"], {}).get("title", h["servicio_id"])
    return jsonify({"ok": True, "servicios": servicios, "historial": historial,
                    "categorias": {k: v.get("label", k) for k, v in base["categorias"].items()}})


@app.post("/api/admin/precio")
@requiere("precios")
def admin_precio():
    """Cambia la tasa oficial y el honorario de un servicio: {servicio, tax, fee} o {servicio, restaurar: true}."""
    d = cuerpo_json()
    base = catalogo_base()["servicios"]
    sid = str(d.get("servicio", ""))
    if sid not in base:
        return error("Ese servicio no existe.", 404)
    if base[sid].get("por_whatsapp"):
        return error("Este trámite se cotiza por WhatsApp: no tiene precio fijo en la página.")
    antes = catalogo()["servicios"][sid]
    if d.get("restaurar"):
        tax, fee = base[sid]["tax"], base[sid]["fee"]
    else:
        tax, fee = numero(d.get("tax")), numero(d.get("fee"))
        if tax is None or fee is None or not (0 <= tax <= 10_000_000 and 0 <= fee <= 10_000_000):
            return error("Escribe la tasa y el honorario en pesos (números de 0 en adelante).")
        tax, fee = round(tax, 2), round(fee, 2)
    if (tax, fee) == (antes["tax"], antes["fee"]):
        return error("Ese servicio ya tiene esos precios.")
    db = get_db()
    if (tax, fee) == (base[sid]["tax"], base[sid]["fee"]):
        db.execute("DELETE FROM precios WHERE servicio_id=?", (sid,))
    else:
        db.execute("INSERT INTO precios (servicio_id, tax, fee, actualizado) VALUES (?,?,?,?) ON CONFLICT(servicio_id)"
                   " DO UPDATE SET tax=excluded.tax, fee=excluded.fee, actualizado=excluded.actualizado", (sid, tax, fee, ahora()))
    db.execute("INSERT INTO precios_historial (servicio_id, tax_antes, fee_antes, tax, fee, fecha) VALUES (?,?,?,?,?,?)",
               (sid, antes["tax"], antes["fee"], tax, fee, ahora()))
    registrar("Cambió un precio", None, f"{base[sid]['title']}: RD${antes['tax'] + antes['fee']:,.0f} → RD${tax + fee:,.0f}")
    db.commit()
    return jsonify({"ok": True, "servicio": {"id": sid, "tax": _entero(tax), "fee": _entero(fee),
                                             "modificado": (tax, fee) != (base[sid]["tax"], base[sid]["fee"])}})


@app.post("/api/admin/incluye")
@requiere("precios")
def admin_incluye():
    """Lo que incluye el precio de un servicio: {servicio, incluye: [..], destacado} o {servicio, restaurar: true}."""
    d = cuerpo_json()
    base = catalogo_base()["servicios"]
    sid = str(d.get("servicio", ""))
    if sid not in base:
        return error("Ese servicio no existe.", 404)
    db = get_db()
    if d.get("restaurar"):
        db.execute("DELETE FROM servicios_incluye WHERE servicio_id=?", (sid,))
        registrar("Restauró lo que incluye un servicio", None, base[sid]["title"])
    else:
        lista = d.get("incluye")
        if not isinstance(lista, list):
            return error("Falta la lista de lo que incluye.")
        lista = [re.sub(r"^[\s•*\-✓✅]+", "", str(x)).strip()[:120] for x in lista]
        lista = [x for x in lista if x][:12]
        dest = str(d.get("destacado") or "").strip()[:120]
        db.execute("INSERT INTO servicios_incluye (servicio_id, incluye, destacado, actualizado) VALUES (?,?,?,?) "
                   "ON CONFLICT(servicio_id) DO UPDATE SET incluye=excluded.incluye, destacado=excluded.destacado, "
                   "actualizado=excluded.actualizado", (sid, json.dumps(lista, ensure_ascii=False), dest, ahora()))
        registrar("Cambió lo que incluye un servicio", None, base[sid]["title"])
    db.commit()
    _catalogo_precios.update(clave=None, data=None)
    _catalogo_publico.update(clave=None, data=None)
    return jsonify({"ok": True})


@app.post("/api/admin/ocultar")
@requiere("precios")
def admin_ocultar():
    """Oculta o muestra un servicio en la página pública: {servicio, oculto: true/false}."""
    d = cuerpo_json()
    base = catalogo_base()["servicios"]
    sid = str(d.get("servicio", ""))
    if sid not in base:
        return error("Ese servicio no existe.", 404)
    oculto = bool(d.get("oculto", True))
    db = get_db()
    if oculto:
        db.execute("INSERT INTO servicios_ocultos (servicio_id, oculto, actualizado) VALUES (?,1,?) "
                   "ON CONFLICT(servicio_id) DO UPDATE SET oculto=1, actualizado=excluded.actualizado", (sid, ahora()))
    else:
        db.execute("DELETE FROM servicios_ocultos WHERE servicio_id=?", (sid,))
    registrar("Ocultó un servicio" if oculto else "Mostró un servicio", None, base[sid]["title"])
    db.commit()
    # Invalidar la caché del catálogo
    _catalogo_precios.update(clave=None, data=None)
    _catalogo_publico.update(clave=None, data=None)
    return jsonify({"ok": True, "servicio": sid, "oculto": oculto})


@app.get("/api/admin/respaldo")
@requiere("herramientas")
def admin_respaldo():
    """Copia completa de la base de datos (se abre con cualquier visor de SQLite)."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        destino = Path(tmp) / "respaldo.db"
        copia = sqlite3.connect(destino)
        get_db().backup(copia)
        copia.close()
        datos = destino.read_bytes()
    nombre = f"tramitafacil-respaldo-{datetime.now().strftime('%Y-%m-%d')}.db"
    return Response(datos, mimetype="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{nombre}"'})


@app.get("/api/admin/exportar")
@requiere("herramientas")
def admin_exportar():
    """Excel: una fila por trámite (los trámites del mismo cliente comparten el código)."""
    db = get_db()
    rows = db.execute("""SELECT t.*, o.nombre, o.contacto, o.pais, o.mensaje, o.creado, o.origen, s.cliente
                         FROM tramites t JOIN seguimiento s ON s.codigo = t.codigo
                         LEFT JOIN solicitudes o ON o.codigo = t.codigo
                         WHERE s.eliminado IS NULL
                         ORDER BY COALESCE(o.creado, s.actualizado), t.id""").fetchall()
    salida = io.StringIO()
    w = csv.writer(salida)
    w.writerow(["Código", "Nombre", "Contacto", "País", "Trámite", "Paso", "Estado", "Mensaje al cliente",
                "Precio (RD$)", "Nota del cliente", "Llegó por", "Creado", "Última actualización"])
    for r in rows:
        w.writerow([r["codigo"], r["nombre"] or r["cliente"], r["contacto"] or "", r["pais"] or "", r["titulo"],
                    r["paso"], r["estado"], r["detalle"], "" if r["precio"] is None else r["precio"],
                    r["mensaje"] or "", r["origen"] or "", (r["creado"] or "")[:16], (r["actualizado"] or "")[:16]])
    nombre = f"solicitudes-{datetime.now().strftime('%Y-%m-%d')}.csv"
    return Response("\ufeff" + salida.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{nombre}"'})


@app.errorhandler(404)
def no_encontrado(_e):
    if request.path.startswith("/api/"):
        return error("Ruta no encontrada.", 404)
    return send_from_directory(BASE_DIR, "index.html"), 404


# ---------------------------------------------------------------- sitio estático
# Solo servimos lo público: nunca app.py, la base de datos ni .env
# Direcciones limpias: /servicios, /servicio?id=…, /rastreo… (sin ".html").
# Guías: /guias/<slug> lo sirve guia-<slug>.html. Añadir una guía = crear el archivo y una línea aquí.
GUIAS = {
    # slug → fecha de la última revisión (sitemap y datos de Google) y los trámites que resuelven lo que cuenta
    "pasaporte-dominicano": {"fecha": "2026-12-22",
                             "servicios": ["pasaporte_electronico", "pasaporte_vip", "rectificacion_actas_jce"]},
    "apostilla-de-documentos": {"fecha": "2026-12-22",
                                "servicios": ["apostilla_documentos", "legalizacion_documentos",
                                              "traduccion_documentos", "legalizacion_mescyt"]},
    "poder-notarial-desde-el-exterior": {"fecha": "2026-12-22",
                                         "servicios": ["poderes_especiales", "declaracion_jurada",
                                                       "apostilla_documentos", "contrato_notarial"]},
    "error-en-acta-de-nacimiento": {"fecha": "2026-11-11",
                                    "servicios": ["rectificacion_actas_jce", "acta_nacimiento", "apostilla_documentos",
                                                  "certificacion_solteria"]},
    "acta-de-nacimiento-desde-el-exterior": {"fecha": "2026-12-22",
                                             "servicios": ["acta_nacimiento", "apostilla_documentos",
                                                           "rectificacion_actas_jce"]},
    "licencia-de-conducir-desde-el-exterior": {"fecha": "2026-11-26",
                                               "servicios": ["renovacion_licencia", "multas_transito",
                                                             "pagos_impuestos"]},
    "ipi-propiedad-desde-el-exterior": {"fecha": "2026-11-11",
                                        "servicios": ["ipi_impuesto", "estado_juridico_inmueble",
                                                      "pagos_impuestos", "poderes_especiales"]},
    "visa-schengen-para-dominicanos": {"fecha": "2026-12-05",
                                       "servicios": ["visa_europea", "pasaporte_electronico", "acta_nacimiento",
                                                     "apostilla_documentos"]},
    "vivir-en-espana-siendo-dominicano": {"fecha": "2026-12-05",
                                          "servicios": ["pasaporte_electronico", "acta_nacimiento", "legalizacion_mescyt",
                                                        "apostilla_documentos", "legalizacion_documentos",
                                                        "poderes_especiales"]},
    "cedula-dominicana-desde-el-exterior": {"fecha": "2026-12-29",
                                           "servicios": ["cert_cedula_pasaportes", "cert_cedula_bancos", "cert_cedula_legales", "apostilla_documentos"]},
    "acta-de-matrimonio-dominicana": {"fecha": "2026-12-29",
                                     "servicios": ["acta_matrimonio", "apostilla_documentos", "certificacion_solteria", "traduccion_documentos"]},
    "divorcio-en-republica-dominicana-desde-el-exterior": {"fecha": "2026-12-29",
                                                          "servicios": ["divorcio_mutuo_acuerdo", "acta_divorcio", "poderes_especiales", "particion_bienes_divorcio"]},
    "residencia-dominicana-para-extranjeros": {"fecha": "2026-12-29",
                                              "servicios": ["residencia_dominicana", "apostilla_documentos", "traduccion_documentos", "movimientos_migratorios"]},
    "visa-americana-b1-b2-desde-republica-dominicana": {"fecha": "2026-12-29",
                                                       "servicios": ["visa_ds160", "asesoria_visa_americana", "pasaporte_electronico", "acta_nacimiento"]},
    "legalizacion-de-titulo-universitario-mescyt": {"fecha": "2026-12-29",
                                                   "servicios": ["legalizacion_mescyt", "apostilla_documentos", "record_notas_minerd_mescyt", "traduccion_documentos"]},
    "traspaso-de-vehiculo-en-republica-dominicana": {"fecha": "2026-12-29",
                                                    "servicios": ["traspaso_vehicular", "multas_transito", "poderes_especiales", "pagos_impuestos"]},
    "constituir-una-empresa-srl-en-republica-dominicana": {"fecha": "2026-12-29",
                                                          "servicios": ["constitucion_empresas", "registro_empresa_onapi", "pagos_impuestos", "contrato_notarial"]},
    "registrar-nombre-comercial-y-marca-onapi": {"fecha": "2026-12-29",
                                                "servicios": ["registro_empresa_onapi", "nombre_comercial_persona_fisica_onapi", "constitucion_empresas"]},
    "certificado-de-no-antecedentes-penales": {"fecha": "2026-12-29",
                                              "servicios": ["antecedentes_penales", "apostilla_documentos", "traduccion_documentos", "residencia_dominicana"]},
    "verificar-choques-antes-de-comprar-vehiculo-importado": {"fecha": "2026-12-29",
                                                             "servicios": ["carfax_vehicular", "certificacion_no_registro_vehicular", "traspaso_vehicular", "levantamiento_oposicion"]},
    "como-leer-reporte-carfax-vehiculo-importado": {"fecha": "2026-12-29",
                                                   "servicios": ["carfax_vehicular", "certificacion_no_registro_vehicular", "traspaso_vehicular", "multas_transito"]},
    "titulo-salvage-y-rebuilt-que-significa": {"fecha": "2026-12-29",
                                              "servicios": ["carfax_vehicular", "certificacion_no_registro_vehicular", "traspaso_vehicular", "levantamiento_oposicion"]},
    "verificar-vin-odometro-e-historial-vehiculo-importado": {"fecha": "2026-12-29",
                                                             "servicios": ["carfax_vehicular", "certificacion_no_registro_vehicular", "multas_transito", "traspaso_vehicular"]},
    "certificacion-de-solteria-dominicana": {"fecha": "2026-12-29",
                                            "servicios": ["certificacion_solteria", "apostilla_documentos", "declaracion_jurada", "poderes_especiales"]},
    "declaracion-tardia-de-nacimiento": {"fecha": "2026-12-29",
                                        "servicios": ["declaracion_tardia_nacimiento", "acta_nacimiento", "rectificacion_actas_jce", "poderes_especiales"]},
    "casarse-en-republica-dominicana": {"fecha": "2026-12-29",
                                       "servicios": ["acta_nacimiento", "certificacion_solteria", "apostilla_documentos", "traduccion_documentos"]},
    "permiso-de-salida-de-menores": {"fecha": "2026-12-29",
                                    "servicios": ["permiso_menores", "poderes_especiales", "acta_nacimiento", "apostilla_documentos"]},
    "renovar-residencia-temporal-republica-dominicana": {"fecha": "2026-12-29",
                                                        "servicios": ["renovacion_residencia_temporal", "residencia_dominicana", "antecedentes_penales"]},
    "menaje-y-vehiculo-al-regresar-a-republica-dominicana": {"fecha": "2026-12-29",
                                                            "servicios": ["menaje_casa_retorno", "vehiculo_retorno", "acta_matrimonio"]},
    "deposito-de-alquileres-banco-agricola": {"fecha": "2026-12-29",
                                             "servicios": ["deposito_banco_agricola", "contratos_alquiler", "poderes_especiales"]},
    "cambiar-estado-civil-en-la-cedula-dominicana": {"fecha": "2026-12-29",
                                                    "servicios": ["certificacion_solteria", "acta_matrimonio", "acta_divorcio", "apostilla_documentos"]},
    "certificacion-de-estado-juridico-del-inmueble": {"fecha": "2026-12-29",
                                                     "servicios": ["estado_juridico_inmueble", "compra_segura_inmueble", "ipi_impuesto", "poderes_especiales"]},
    "impuesto-sobre-sucesiones-en-republica-dominicana": {"fecha": "2026-12-29",
                                                         "servicios": ["sucesion_impuesto", "determinacion_herederos", "acta_defuncion", "estado_juridico_inmueble"]},
    "acta-de-divorcio-dominicana": {"fecha": "2026-12-29",
                                   "servicios": ["acta_divorcio", "apostilla_documentos", "traduccion_documentos", "acta_matrimonio"]},
    "levantar-oposicion-de-vehiculo-dgii": {"fecha": "2026-12-29",
                                           "servicios": ["levantamiento_oposicion", "traspaso_vehicular", "certificacion_no_registro_vehicular", "poderes_especiales"]},
    "auditoria-inmobiliaria-antes-de-enviar-dinero": {"fecha": "2026-12-29",
                                                     "servicios": ["auditoria_inmobiliaria_antes_de_enviar_dinero", "compra_segura_inmueble", "estado_juridico_inmueble", "poderes_especiales"]},
    "vehiculo-seguro-rd": {"fecha": "2026-12-29",
                          "servicios": ["vehiculo_seguro_rd", "carfax_vehicular", "traspaso_vehicular", "certificacion_no_registro_vehicular"]},
    "sucesiones-transfronterizas-diagnostico": {"fecha": "2026-12-29",
                                               "servicios": ["sucesiones_transfronterizas_diagnostico", "determinacion_herederos", "sucesion_impuesto", "acta_defuncion"]},
    "empresa-diaspora-cumplimiento-mensual": {"fecha": "2026-12-29",
                                             "servicios": ["empresa_diaspora_cumplimiento_mensual", "constitucion_empresas", "registro_empresa_onapi", "pagos_impuestos"]},
}


# Páginas de servicio por país (P2) y en inglés indexables (P1), del análisis de competencia 2026-12-22.
# archivo .html (sin extensión) -> dirección pública, idioma y versiones en el otro idioma (hreflang)
LANDINGS = {
    "acta-de-nacimiento-dominicana-desde-espana": ("/acta-de-nacimiento-dominicana-desde-espana", "es",
        {"es": "/acta-de-nacimiento-dominicana-desde-espana", "en": "/en/dominican-birth-certificate"}),
    "acta-de-nacimiento-dominicana-desde-estados-unidos": ("/acta-de-nacimiento-dominicana-desde-estados-unidos", "es",
        {"es": "/acta-de-nacimiento-dominicana-desde-estados-unidos", "en": "/en/dominican-birth-certificate"}),
    "apostilla-documentos-dominicanos-desde-espana": ("/apostilla-documentos-dominicanos-desde-espana", "es",
        {"es": "/apostilla-documentos-dominicanos-desde-espana", "en": "/en/dominican-documents-apostille-service"}),
    "apostilla-documentos-dominicanos-desde-estados-unidos": ("/apostilla-documentos-dominicanos-desde-estados-unidos", "es",
        {"es": "/apostilla-documentos-dominicanos-desde-estados-unidos", "en": "/en/dominican-documents-apostille-service"}),
    "poder-notarial-dominicano-desde-el-exterior": ("/poder-notarial-dominicano-desde-el-exterior", "es",
        {"es": "/poder-notarial-dominicano-desde-el-exterior", "en": "/en/dominican-power-of-attorney"}),
    "en-dominican-birth-certificate": ("/en/dominican-birth-certificate", "en",
        {"en": "/en/dominican-birth-certificate", "es": "/acta-de-nacimiento-dominicana-desde-estados-unidos"}),
    "en-dominican-documents-apostille": ("/en/dominican-documents-apostille-service", "en",
        {"en": "/en/dominican-documents-apostille-service", "es": "/apostilla-documentos-dominicanos-desde-estados-unidos"}),
    "en-dominican-power-of-attorney": ("/en/dominican-power-of-attorney", "en",
        {"en": "/en/dominican-power-of-attorney", "es": "/poder-notarial-dominicano-desde-el-exterior"}),
}

PAGINAS = set(LANDINGS) | {"promo", "servicios", "servicio", "casos", "instituciones", "directorio", "diaspora", "rastreo", "preguntas", "calculadora",
           "nosotros", "privacidad", "terminos", "offline", "admin", "guias", "datos-legales", "abogados",
           "planes", "para-tu-familia", "aliados"} | {f"guia-{g}" for g in GUIAS}
# 33200d87b13a122cdb2087cad4e581ff.txt: clave de IndexNow (Bing, Yandex…) para avisar a los buscadores de páginas nuevas
INDEXNOW_KEY = "33200d87b13a122cdb2087cad4e581ff"
ARCHIVOS_RAIZ = {"sw.js", "robots.txt", "sitemap.xml", "BingSiteAuth.xml", "site.webmanifest", f"{INDEXNOW_KEY}.txt", "9d50825e306b4b0487bb2751161266d3.txt"}


def _con_busqueda(destino: str) -> str:
    q = request.query_string.decode("utf-8", "ignore")
    return f"{destino}?{q}" if q else destino


# ---------------------------------------------------------------- SEO
# Cada página sale del servidor con su dirección oficial (canonical) y su vista previa para
# WhatsApp/Facebook/Google (Open Graph). La página de cada servicio lleva su propio título y descripción.
SEO_PAGINAS = set(LANDINGS) | {"index", "servicios", "servicio", "casos", "instituciones", "directorio", "diaspora", "rastreo", "preguntas",
               "calculadora", "nosotros", "privacidad", "terminos", "datos-legales", "abogados", "planes", "para-tu-familia",
               "aliados"} | {f"diaspora-{c}" for c in
               ("nueva-york", "madrid", "miami", "boston", "barcelona")} | {"guias"} | {f"guia-{g}" for g in GUIAS}
_html_cache: dict = {}


def _leer_html(nombre: str) -> str:
    ruta = BASE_DIR / f"{nombre}.html"
    mtime = ruta.stat().st_mtime
    if _html_cache.get(nombre, (0, ""))[0] != mtime:
        _html_cache[nombre] = (mtime, ruta.read_text(encoding="utf-8"))
    return _html_cache[nombre][1]


_PIE_ES = [("/servicios", "Servicios"), ("/casos", "Casos reales"), ("/calculadora", "Calculadoras"), ("/rastreo", "Rastrear mi trámite"),
           ("/preguntas", "Preguntas frecuentes"), ("/abogados", "Abogados"), ("/guias", "Guías"), ("/directorio", "Directorio de trámites"),
           ("/instituciones", "Instituciones"), ("/diaspora", "Dominicanos en el exterior"), ("/nosotros", "Quiénes somos"),
           ("/datos-legales", "Datos legales"), ("/planes", "Planes por situación"),
           ("/para-tu-familia", "Para tu familia en RD"), ("/aliados", "Para aliados")]
_PIE_EN = ["Services", "Real cases", "Calculators", "Track my request", "FAQ", "Lawyers", "Guides", "Directory", "Institutions",
           "Dominicans abroad", "About us", "Legal data", "Plans by situation", "For your family in DR", "For partners"]


def _con_pie_de_enlaces(html: str, nombre: str = "") -> str:
    """El menú y el pie los dibuja el JavaScript. Para quien lee el HTML sin ejecutarlo (el primer paso de Google, otros
    buscadores y asistentes) el pie ya lleva los enlaces principales; el JavaScript lo reemplaza por el pie completo al cargar."""
    marca = '<div id="tf-footer"></div>'
    if marca not in html:
        return html
    cfg = catalogo()["config"]
    host = _host_abogados(cfg)
    ab = f"https://{host}/" if host and cfg.get("abogados_activo") else "/abogados"
    en = nombre.startswith("en-")
    enlaces = "".join(
        f'<a href="{ab if u == "/abogados" else u}">{_atr(_PIE_EN[i] if en else t)}</a>' for i, (u, t) in enumerate(_PIE_ES))
    # las tres páginas en inglés: el cambio de idioma lo hace el JavaScript, así que sin él nadie las enlazaba
    ingles = "".join(f'<a href="{r}" hreflang="en" lang="en">{t}</a>' for r, t in (
        ("/en/dominican-birth-certificate", "Dominican birth certificate"),
        ("/en/dominican-documents-apostille-service", "Apostille for Dominican documents"),
        ("/en/dominican-power-of-attorney", "Dominican power of attorney")))
    return html.replace(marca, f'<div id="tf-footer"><nav class="tf-pie-sk" aria-label="{"Main links" if en else "Enlaces principales"}">{enlaces}{ingles}</nav></div>', 1)


def _atr(texto: str) -> str:
    return (texto or "").replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")


def ruta_servicio(sid: str, serv: dict | None = None) -> str:
    """Dirección oficial del trámite: /servicios/<palabras>. La vieja (/servicio?id=…) redirige aquí."""
    serv = serv if serv is not None else catalogo()["servicios"].get(sid, {})
    slug = serv.get("slug")
    return f"/servicios/{slug}" if slug else f"/servicio?id={sid}"


def _rellenar(html: str, elemento_id: str, dentro: str) -> str:
    """Escribe `dentro` en el elemento vacío con ese id (el JavaScript lo vuelve a pintar igual al cargar)."""
    patron = re.compile(r'(<([a-zA-Z0-9]+)[^>]*\bid="' + re.escape(elemento_id) + r'"[^>]*>)(</\2>)')
    return patron.sub(lambda m: m.group(1) + dentro + m.group(3), html, count=1)


def _dop(n: float) -> str:
    return f"RD$ {n:,.0f}"


# Banderas dibujadas (no emoji: en Windows los emoji de bandera salen como letras y la captura se vería mal)
_BANDERA_DO = ('<svg class="serv-mon-b" viewBox="0 0 30 20" aria-hidden="true"><rect width="30" height="20" fill="#fff"/>'
               '<rect width="13" height="8.5" fill="#002D62"/><rect x="17" width="13" height="8.5" fill="#CE1126"/>'
               '<rect y="11.5" width="13" height="8.5" fill="#CE1126"/><rect x="17" y="11.5" width="13" height="8.5" fill="#002D62"/></svg>')
_BANDERA_US = ('<svg class="serv-mon-b" viewBox="0 0 30 20" aria-hidden="true"><rect width="30" height="20" fill="#fff"/>'
               + "".join(f'<rect y="{i * 20 / 13:.2f}" width="30" height="{20 / 13:.2f}" fill="#B22234"/>' for i in range(0, 13, 2))
               + '<rect width="12.5" height="10.77" fill="#3C3B6E"/>'
               + "".join(f'<circle cx="{2 + c * 3.1:.1f}" cy="{2 + r * 2.5:.1f}" r=".6" fill="#fff"/>' for r in range(4) for c in range(4))
               + '</svg>')
_SIMBOLO_EUR = '<span class="serv-mon-b serv-mon-eur" aria-hidden="true">€</span>'


def _selector_moneda() -> str:
    """Tres botones (pesos, dólares, euros) para que el cliente elija en qué moneda ve el precio; el navegador los activa."""
    opciones = [("DOP", "Pesos", _BANDERA_DO), ("USD", "Dólares", _BANDERA_US), ("EUR", "Euros", _SIMBOLO_EUR)]
    botones = "".join(f'<button type="button" class="serv-mon" data-cur="{c}" aria-pressed="{"true" if c == "DOP" else "false"}">'
                      f'{ico}<span>{n}</span></button>' for c, n, ico in opciones)
    return f'<div class="serv-mon-fila" role="group" aria-label="Moneda del precio">{botones}</div>'


def _pagos_del_servicio(serv: dict, cfg: dict) -> str:
    """Los dos pagos de un trámite, sin detalles: lo que se paga hoy (la tasa oficial y el ITBIS completo van dentro) y el
    restante, con una frase corta de cuándo se paga («cuando tengas tu pasaporte en la mano»; campo «al_recibir» del catálogo).
    Mismo cálculo que el navegador (calculos.anticipo / core.js precio)."""
    p = calculos.pago_dividido(serv, cfg)
    cuando = _atr(str(serv.get("al_recibir") or "").strip() or "cuando finalice el proceso")

    def monto(n):
        return f'<b data-dop="{n:.2f}" data-sel="1">{_dop(n)}</b>'
    return ('<div class="serv-pagos">'
            f'<div class="serv-pago"><div class="serv-pago-t"><span>Pagas hoy</span>{monto(p["hoy"])}</div></div>'
            f'<div class="serv-pago"><div class="serv-pago-t"><span>El restante</span>{monto(p["resto"])}</div>'
            f'<p>{cuando[:1].upper() + cuando[1:]}</p></div>'
            '</div>')


def _resumen_servicio(serv: dict, cat_: dict) -> str:
    """«En resumen»: precio y qué incluye, escritos en el HTML. Los asistentes de IA (ChatGPT, Claude,
    Perplexity) leen la página sin ejecutar JavaScript: sin esto no verían ni el precio ni lo que incluye."""
    filas = []
    precio_total = None
    if serv.get("por_whatsapp"):
        if calculos.con_abogado(serv):
            precio = ("A determinar por WhatsApp. Un abogado aliado revisa tu caso y te dice el costo antes de empezar, "
                      "con los honorarios del abogado y las tasas del Estado por separado.")
        else:
            precio = ("A determinar por WhatsApp. Te decimos el costo antes de empezar, con la tasa del Estado y "
                      "nuestros honorarios por separado.")
    else:
        p = calculos.precio(serv, cat_["config"])
        # solo el total: lo que cuesta cada parte (tasa, honorarios, ITBIS) queda en el panel
        precio_total = p["final"]
    if precio_total is not None:   # con precio: arriba el total en rojo con «Todo incluido» y las tres divisas
        titulo = (f'Precio:<span class="serv-dt-precio" data-dop="{precio_total:.2f}" data-sel="1">{_dop(precio_total)}</span>'
                  '<span class="serv-dt-todo">Todo incluido</span>')
        filas.append((titulo, _selector_moneda()))
    else:                          # «A determinar por WhatsApp»: sin precio inventado
        filas.append(("Precio:", f"<p>{_atr(precio)}</p>"))
    incluye = [str(x) for x in serv.get("incluye", []) if str(x).strip()]
    if incluye:
        lista = "<ul>" + "".join(f"<li>{_atr(x)}</li>" for x in incluye) + "</ul>"
        extra = str(serv.get("destacado") or "").strip()
        if extra:   # el regalo por hacer el trámite con nosotros (solo lo reciben quienes lo hacen con TramitaFácil RD)
            lista += ('<div class="regalo"><span class="regalo-i" aria-hidden="true"></span><div class="regalo-c">'
                      f'<span class="regalo-t">Extra gratis con este trámite</span><b>{_atr(extra)}</b></div></div>')
        if precio_total is not None:   # franja de cierre: el proceso completo está dentro del precio
            lista += '<div class="serv-franja"><strong>Todo incluido:</strong> el proceso completo, de principio a fin.</div>'
            lista += _pagos_del_servicio(serv, cat_["config"])
        filas.append(("Este precio incluye" if not serv.get("por_whatsapp") else "El servicio incluye", lista))
    if calculos.con_abogado(serv):
        filas.append(("Quién lo hace", "<p>TramitaFácil RD es una gestoría, no un despacho de abogados: la representación "
                                       "legal la ejerce un abogado aliado. No prometemos resultados ni plazos: los decide "
                                       "el tribunal o la institución.</p>"))
    dl = "".join(f"<div><dt>{t}</dt><dd>{d}</dd></div>" for t, d in filas)
    return ('<div class="bg-white rounded-3xl border border-slate-200 p-6 sm:p-8" id="sResumen">'
            '<h2 class="text-lg font-extrabold text-slate-900">En resumen</h2>'
            f'<dl class="serv-resumen mt-4">{dl}</dl></div>')


def _visibilidad(html: str, elemento_id: str, visible: bool) -> str:
    """Deja un elemento visible u oculto ya desde el servidor, igual que lo hará el JavaScript (clase y atributo `hidden`).
    Así quien lee el HTML sin JavaScript no ve, por ejemplo, «A determinar por WhatsApp» en un trámite con precio fijo."""
    patron = re.compile(r'<([a-zA-Z0-9]+)([^>]*\bid="' + re.escape(elemento_id) + r'"[^>]*)>')

    def cambiar(m):
        attrs = re.sub(r"\s+hidden(?=\s|$)", "", m.group(2))
        clase = re.search(r'\bclass="([^"]*)"', attrs)
        clases = [c for c in (clase.group(1).split() if clase else []) if c != "hidden"]
        if not visible:
            clases.append("hidden")
        if clase:
            attrs = attrs.replace(clase.group(0), f'class="{" ".join(clases)}"')
        elif clases:
            attrs += f' class="{" ".join(clases)}"'
        return f"<{m.group(1)}{attrs}{'' if visible else ' hidden'}>"
    return patron.sub(cambiar, html, count=1)


def _relacionados_servicio(sid: str, cat_: dict, maximo: int = 6) -> list[tuple[str, dict]]:
    """Trámites que se enlazan desde la ficha: primero los que eligió Jonathan (campo «relacionados» del catálogo) y luego los
    siguientes de su misma categoría, en círculo. Así cada trámite recibe enlaces de otras fichas, y Google lo descubre y lo
    valora mejor que si solo apareciera en la lista de servicios. Los ocultos no están en `cat_`, así que no se enlazan."""
    todos = cat_["servicios"]
    serv = todos.get(sid)
    if not serv:
        return []
    ids = [r for r in serv.get("relacionados", []) if r in todos and r != sid]
    misma = [k for k, x in todos.items() if x.get("category") == serv.get("category")]
    if sid in misma:
        pos = misma.index(sid)
        for paso in range(1, len(misma)):
            if len(ids) >= maximo:
                break
            k = misma[(pos + paso) % len(misma)]
            if k not in ids:
                ids.append(k)
    return [(k, todos[k]) for k in ids[:maximo]]


def _portada_guia(slug: str) -> str:
    """La miniatura de la guía para «Guías que lo explican»: su foto recortada igual que las demás (tools/miniaturas_guias.py).
    Si una guía nueva aún no la tiene, se usa su imagen para compartir."""
    mini = BASE_DIR / "assets" / "img" / "guias" / "mini" / f"{slug}.jpg"
    if mini.exists():
        return f"/assets/img/guias/mini/{slug}.jpg"
    if slug in {**OG_GUIAS, **OG_OCEANOS_AZULES}:
        return f"/og/guia-{slug}.jpg"
    for ext in ("jpg", "svg"):
        if (BASE_DIR / "assets" / "img" / "guias" / f"{slug}.{ext}").exists():
            return f"/assets/img/guias/{slug}.{ext}"
    return ""


def _bloque_guias(sid: str, serv: dict) -> str:
    """«Guías que lo explican»: tarjeta al final de la ficha, debajo de «Otros servicios» (más el aviso de abogados si aplica)."""
    temas = _tarjetas_guias()

    def tarjeta(g):   # portada (misma para todas) con la etiqueta del tema, y el título; sin descripción
        img = _portada_guia(g)
        tema = _TEMAS_GUIA.get(temas.get(g, {}).get("tema"), _TEMAS_GUIA["documentos"])[0]
        foto = (f'<span class="g-foto"><img src="{img}" alt="" width="720" height="378" loading="lazy" decoding="async">'
                f'<span class="g-tag">Guía · {_atr(tema)}</span></span>') if img else ""
        return f'<li><a href="/guias/{g}">{foto}<b>{_atr(_titulo_guia(g))}</b></a></li>'
    guias = "".join(tarjeta(g) for g in _guias_del_servicio(sid))
    abogado = ('<p class="serv-rel-ab">¿Buscas un abogado en República Dominicana? '
               '<a href="/abogados">Mira cómo trabajamos con abogados aliados</a>.</p>') if calculos.con_abogado(serv) else ""
    if not guias and not abogado:
        return ""
    lista = f'<ul class="serv-guias mt-4">{guias}</ul>' if guias else ""
    titulo = '<h2 class="text-xl font-extrabold text-domBlue">Guías que lo explican</h2>' if guias else ""
    margen = "p-5 sm:p-8" if guias else "p-4 sm:p-5"   # solo el aviso de abogados: tarjeta más baja
    return (f'<div class="bg-white rounded-3xl shadow-xl border border-slate-200 {margen}">'
            f'{titulo}{lista}{abogado.replace("serv-rel-ab", "serv-rel-ab serv-rel-ab-solo") if not guias else abogado}</div>')


def _enlaces_otros_servicios(sid: str, cat_: dict) -> str:
    """Los enlaces a otros trámites, escritos en el HTML dentro de «Otros servicios» (3 elegidos en el catálogo + los siguientes de
    su categoría). El JavaScript los reemplaza por el catálogo completo al cargar; quien lee el HTML sin JavaScript (Google, Bing) los
    sigue viendo, y cada trámite recibe así enlaces de otras fichas sin ocupar un bloque aparte en la página."""
    rel = _relacionados_servicio(sid, cat_)
    if not rel:
        return ""
    items = "".join(
        f'<li><a href="{_atr(ruta_servicio(k, x))}"><b>{_atr(_sin_sigla(x["title"]))}</b>'
        f'<span>{_atr(_corto(x.get("desc", ""), 110))}</span></a></li>' for k, x in rel)
    return f'<div class="cat-page"><ul class="serv-rel">{items}</ul></div>'


def _sin_sigla(titulo: str) -> str:
    """El nombre del trámite sin la sigla entre paréntesis: «Apostilla de Documentos (MIREX…)» → «Apostilla de Documentos»."""
    return re.sub(r"\s*\([^)]*\)", "", titulo).strip()


def _corto(texto: str, largo: int) -> str:
    """Recorta en una palabra completa, con puntos suspensivos."""
    t = " ".join(str(texto or "").split())
    if len(t) <= largo:
        return t
    return t[:largo].rsplit(" ", 1)[0].rstrip(" ,;:.") + "…"


_TEXTOS_ES: dict = {}


def _textos_es() -> dict:
    """Los textos de la interfaz en español (data/i18n.json), para escribir en el HTML las mismas frases que pone el navegador."""
    if not _TEXTOS_ES:
        ui = json.loads((BASE_DIR / "data" / "i18n.json").read_text(encoding="utf-8"))["ui"]
        _TEXTOS_ES.update({k: v[0] for k, v in ui.items()})
    return _TEXTOS_ES


def _faq_servicio(serv: dict, sid: str, cat_: dict) -> list[dict]:
    """Las preguntas frecuentes de un trámite, en una sola lista: primero las que salen de la ficha del propio trámite (qué es y
    cuándo te lo piden, cómo lo hacemos, cómo funciona, qué recibes, cuánto cuesta y cómo se paga, dónde se gestiona) y después las
    que ya tenía en el catálogo. Todo queda escrito en el HTML y en los datos para Google (FAQPage), así el texto del trámite
    sigue saliendo en los buscadores. Mismas reglas que tenían las pestañas: los trámites 100 % digitales no llevan «cómo funciona»
    ni institución, y los de «a determinar por WhatsApp» no llevan «cómo funciona» ni pago (mantienen su línea de cotización)."""
    ui = _textos_es()
    digital, por_wa = bool(serv.get("digital")), bool(serv.get("por_whatsapp"))
    propias = [f for f in serv.get("faq", []) if f.get("q") and f.get("a")]
    nuevas = []
    if serv.get("intro"):
        nuevas.append({"q": "¿Qué es y cuándo te lo piden?", "a": str(serv["intro"]).strip()})
    como = [str(x).strip() for x in serv.get("como", []) if str(x).strip()]
    if como:
        nuevas.append({"q": "¿Cómo lo hacemos, estés donde estés?",
                       "a": f"Son {len(como)} pasos, estés donde estés:\n" + "\n".join(f"{n}. {x}" for n, x in enumerate(como, 1))})
    insts = [x for x in (cat_.get("instituciones", {}).get(i) for i in serv.get("inst", [])) if x]
    if not digital and not por_wa:
        siglas = ", ".join(x.get("sigla", "") for x in insts)
        pasos = []
        for n in (1, 2, 3, 4):
            k = f"serv.p{n}" + ("b" if n == 3 and not insts else "")
            pasos.append(f"{n}. {ui[k + '.t']}: {ui[k + '.d'].replace('{inst}', siglas)}")
        nuevas.append({"q": ui["faq.fun.q"], "a": ui["faq.fun.a"] + "\n" + "\n".join(pasos)})
    if str(serv.get("entrega") or "").strip():
        nuevas.append({"q": "¿Qué recibes al terminar?", "a": str(serv["entrega"]).strip()})
    if not por_wa:
        p = calculos.pago_dividido(serv, cat_["config"])
        cuando = str(serv.get("al_recibir") or "").strip() or "cuando finalice el proceso"
        cubre = " (cubre la tasa oficial del trámite y el ITBIS completo)" if (serv.get("tax") or 0) > 0 else ""
        # si el trámite ya tiene su propia pregunta de «cuánto cuesta», no se repite el total: solo se explica el pago
        ya_precio = any(re.match(r"¿cuánto (cuesta|vale)\b", f["q"], re.I) and "tasa" not in f["q"].lower() for f in propias)
        total = "" if ya_precio else f"El precio total es {_dop(p['total'])}, todo incluido: cotizas gratis y ves el total antes de decidir. "
        if p["resto"] > 0:
            cobro = (f"Pagas {_dop(p['hoy'])} hoy para empezar{cubre} y {_dop(p['resto'])} {cuando}, no antes. "
                     "Al hacer el pago inicial recibes tu código de seguimiento y cada paso te llega por WhatsApp.")
        else:
            cobro = (f"Pagas {_dop(p['hoy'])} para empezar{cubre}. "
                     "Al hacer el pago inicial recibes tu código de seguimiento y cada paso te llega por WhatsApp.")
        nuevas.append({"q": "¿Cómo se paga?" if ya_precio else ui["faq.pag.q"], "a": total + cobro})
    if not digital and insts:
        lineas = [f"{x.get('nombre', '')} ({x.get('sigla', '')}). {x.get('desc', '')}".strip() for x in insts]
        nuevas.append({"q": ui["faq.ins.q"], "a": ui["serv.ante.t"] + ":\n" + "\n".join(lineas) if len(lineas) > 1
                       else f"{ui['serv.ante.t']}: {lineas[0]}"})
    return nuevas + propias


def _respuesta_html(texto: str) -> str:
    """Una respuesta con varias líneas (los pasos) se escribe como varios párrafos."""
    return "".join(f"<p>{_atr(x)}</p>" for x in str(texto).split("\n") if x.strip())


def _bloque_servicio(serv: dict, sid: str, cat_: dict, parte: str = "arriba") -> str:
    """Lo propio del trámite escrito en el HTML, no por el navegador. parte="arriba": imagen y resumen;
    parte="faq": preguntas frecuentes, con lo que antes eran «¿Qué es…?» y las pestañas (van después del botón de cotizar)."""
    partes = []
    slug = serv.get("slug", "")
    if parte == "arriba" and slug and (BASE_DIR / "assets" / "img" / "servicios" / f"{slug}.jpg").exists():
        titulo_img = re.sub(r"\s*\([^)]*\)", "", serv["title"]).strip()
        partes.append(f'<img class="serv-img" src="/assets/img/servicios/{slug}.jpg" width="1200" height="630"'
                      f' loading="lazy" decoding="async"'
                      f' alt="{_atr(titulo_img)} — {"con abogado aliado, por WhatsApp" if calculos.con_abogado(serv) else "cotización por WhatsApp" if serv.get("por_whatsapp") else "lo gestionamos en RD sin que viajes"} · TramitaFácil RD">')
    if parte == "arriba":
        partes.append(_resumen_servicio(serv, cat_))
    if parte == "faq":
        preguntas = _faq_servicio(serv, sid, cat_)
        if preguntas:
            corto = re.sub(r"\s*\([^)]*\)", "", serv["title"]).strip()   # sin la sigla entre paréntesis, para el título
            lista = "".join(
                f'<details class="serv-faq"{" open" if n == 0 else ""}><summary>{_atr(f["q"])}</summary>{_respuesta_html(f["a"])}</details>'
                for n, f in enumerate(preguntas))
            partes.append('<div class="bg-white rounded-3xl border border-slate-200 p-6 sm:p-8">'
                          f'<h2 class="text-lg font-extrabold text-slate-900">Preguntas frecuentes sobre {_atr(corto)}</h2>'
                          f'<div class="mt-4">{lista}</div></div>')
    return '<div class="space-y-6">' + "".join(partes) + "</div>" if partes else ""


def _org_ref(sitio: str) -> dict:
    """La empresa con el mismo @id en todas las páginas: así Google y los asistentes de IA entienden que el trámite,
    la guía y la portada hablan de una sola empresa."""
    return {"@type": "ProfessionalService", "@id": sitio + "/#organizacion", "name": "TramitaFácil RD", "url": sitio + "/"}


def _org_completa(cfg: dict, sitio: str) -> dict:
    """Ficha completa de la empresa (portada y Quiénes somos): qué hace, dónde opera, cómo contactarla y en qué idiomas."""
    h = cfg.get("horario", {})
    horas = []
    if h.get("siempre"):
        horas.append({"@type": "OpeningHoursSpecification",
                      "dayOfWeek": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
                      "opens": "00:00", "closes": "23:59"})
    if h.get("lun_vie"):
        horas.append({"@type": "OpeningHoursSpecification", "dayOfWeek": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
                      "opens": f"{h['lun_vie'][0]:02d}:00", "closes": f"{h['lun_vie'][1]:02d}:00"})
    if h.get("sabado"):
        horas.append({"@type": "OpeningHoursSpecification", "dayOfWeek": "Saturday",
                      "opens": f"{h['sabado'][0]:02d}:00", "closes": f"{h['sabado'][1]:02d}:00"})
    contacto = {"@type": "ContactPoint", "contactType": "customer service", "telephone": "+" + cfg.get("whatsapp", ""),
                "email": cfg.get("email", ""), "availableLanguage": ["Spanish", "English", "French"]}
    if horas:
        contacto["hoursAvailable"] = horas   # horario de República Dominicana
    return {**_org_ref(sitio), "alternateName": "TramitaFacilRD",
            "description": ("Gestoría digital dominicana: hacemos trámites en República Dominicana (pasaportes, apostillas, poderes, "
                            "actas, residencias, visas, licencia e inmobiliarios) para dominicanos que viven en el exterior y para "
                            "extranjeros en RD, sin que tengan que viajar."),
            "slogan": "Todos tus trámites en un solo lugar",
            "logo": sitio + "/assets/img/app/icon-512.png", "image": sitio + "/assets/img/og-tramitafacil.png",
            "email": cfg.get("email", ""), "telephone": "+" + cfg.get("whatsapp", ""),
            "address": {"@type": "PostalAddress", "addressLocality": "Santo Domingo", "addressCountry": "DO"},
            "areaServed": [{"@type": "Country", "name": "República Dominicana"}, {"@type": "Country", "name": "Estados Unidos"},
                           {"@type": "Country", "name": "España"}, {"@type": "Continent", "name": "Europa"}],
            "knowsLanguage": ["es", "en", "fr"], "contactPoint": contacto,
            **({"taxID": cfg["rnc"]} if cfg.get("rnc") else {}),
            "sameAs": [f"https://www.instagram.com/{cfg.get('instagram', '')}"] + [u for u in (cfg.get("redes") or {}).values() if u]}


def _datos_servicio(serv: dict, sid: str, cat_: dict, sitio: str) -> str:
    """Datos estructurados del trámite para Google: el servicio, las migas y las preguntas."""
    url = sitio + ruta_servicio(sid, serv)
    tax, fee = precios_guardados().get(sid, (serv.get("tax", 0), serv.get("fee", 0)))
    grafo = [{"@type": "Service", "@id": url + "#servicio", "name": serv["title"], "description": serv.get("desc", ""),
              "serviceType": serv["title"], "url": url, "areaServed": {"@type": "Country", "name": "República Dominicana"},
              "provider": _org_ref(sitio)},
             {"@type": "BreadcrumbList", "itemListElement": [
                 {"@type": "ListItem", "position": 1, "name": "Inicio", "item": sitio + "/"},
                 {"@type": "ListItem", "position": 2, "name": "Servicios", "item": sitio + "/servicios"},
                 {"@type": "ListItem", "position": 3, "name": serv["title"], "item": url}]}]
    if not serv.get("por_whatsapp"):   # los trámites «a determinar por WhatsApp» no publican un precio
        grafo[0]["offers"] = {"@type": "Offer", "url": url, "price": str(calculos.precio({"tax": _entero(tax), "fee": _entero(fee)}, cat_["config"])["final"]),
                              "priceCurrency": "DOP", "availability": "https://schema.org/InStock"}
    preguntas = _faq_servicio(serv, sid, cat_)   # las mismas que se ven escritas en la página
    if preguntas:
        grafo.append({"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": f["q"],
             "acceptedAnswer": {"@type": "Answer", "text": f["a"]}} for f in preguntas]})
    datos = {"@context": "https://schema.org", "@graph": grafo}
    return '\n    <script type="application/ld+json">' + json.dumps(datos, ensure_ascii=False).replace("</", "<\\/") + "</script>"


def _datos_guia(slug: str, titulo: str, desc: str, url: str, sitio: str, html: str, imagen: str = "") -> str:
    """Para Google: artículo con su fecha, migas de pan y las preguntas que ya están escritas en la página."""
    fecha = GUIAS.get(slug, {}).get("fecha", "")
    nombre = re.sub(r"\s*[:·|].*$", "", titulo).strip() or titulo
    grafo = [{"@type": "Article", "@id": url + "#articulo", "headline": titulo[:110], "description": desc,
              "abstract": desc, "url": url,
              "inLanguage": "es-DO", "datePublished": fecha, "dateModified": fecha,
              **({"image": {"@type": "ImageObject", "url": imagen, "width": 1200, "height": 630}} if imagen else {}),
              "isPartOf": {"@type": "WebSite", "@id": sitio + "/#sitio", "name": "TramitaFácil RD", "url": sitio + "/"},
              "mainEntityOfPage": {"@type": "WebPage", "@id": url},
              "author": _org_ref(sitio),
              "publisher": {**_org_ref(sitio), "logo": {"@type": "ImageObject", "url": f"{sitio}/assets/img/og-tramitafacil.png"}}},
             {"@type": "BreadcrumbList", "@id": url + "#migas", "itemListElement": [
                 {"@type": "ListItem", "position": 1, "name": "Inicio", "item": sitio + "/"},
                 {"@type": "ListItem", "position": 2, "name": "Guías", "item": sitio + "/guias"},
                 {"@type": "ListItem", "position": 3, "name": nombre, "item": url}]}]
    preguntas = re.findall(r"<details class=\"serv-faq\"><summary>(.*?)</summary><p>(.*?)</p></details>", html, re.S)
    if preguntas:
        limpio = lambda t: html_lib.unescape(re.sub(r"<[^>]+>", "", t)).strip()
        grafo.append({"@type": "FAQPage", "@id": url + "#faq", "mainEntity": [
            {"@type": "Question", "name": limpio(q),
             "acceptedAnswer": {"@type": "Answer", "text": limpio(r)}} for q, r in preguntas]})
    datos = {"@context": "https://schema.org", "@graph": grafo}
    return '\n    <script type="application/ld+json">' + json.dumps(datos, ensure_ascii=False).replace("</", "<\\/") + "</script>"


def _servicios_guia(slug: str, cat_: dict) -> str:
    """Los trámites que resuelven lo que la guía explica, con su precio y el botón de cotizar."""
    tarjetas = []
    for sid in GUIAS.get(slug, {}).get("servicios", []):
        sv = cat_["servicios"].get(sid)
        if not sv:
            continue   # oculto desde el panel: no se ofrece
        total = _entero(sv.get("tax", 0)) + _entero(sv.get("fee", 0))
        tarjetas.append(
            f'<article class="cat-card"><h3><a class="hover:text-domBlue" href="{ruta_servicio(sid, sv)}">{_atr(sv["title"])}</a></h3>'
            f'<p>{_atr(sv.get("desc", ""))}</p>'
            f'<div class="flex items-end justify-between gap-2 mt-4"><div class="cat-precio">Desde<strong>RD$ {total:,.0f}</strong></div>'
            f'<div class="flex gap-1.5"><a class="cat-btn cat-btn-ghost" href="{ruta_servicio(sid, sv)}">Ver más</a>'
            f'<a class="cat-btn cat-btn-primary" href="/#cotizar={sid}">Cotizar</a></div></div></article>')
    if not tarjetas:
        return ""
    return '<div class="grid sm:grid-cols-2 gap-4">' + "".join(tarjetas) + "</div>"


# Oferta al final de cada guía: el servicio más básico para empezar + 10 % si se paga el total el mismo día (detalles por WhatsApp).
# Se cambia aquí: slug de la guía → (trámite que se ofrece, título del bloque, texto que le vende la solución).
# El texto parte del problema que el lector acaba de leer y dice qué hacemos nosotros por él. Reglas: todo lo que se afirma sale
# de lo que dice la guía o de lo que incluye el trámite en el catálogo; nada de cupos, cuentas regresivas ni promesas de resultado.
DESCUENTO_GUIA = 10
OFERTAS_GUIA = {
    "pasaporte-dominicano": ("pasaporte_electronico",
        "Consigue tu pasaporte sin dar vueltas",
        "Lo complicado no es llenar la solicitud: es conseguir la cita y que no te la devuelvan por un detalle. Nosotros te conseguimos la cita, revisamos tus documentos antes de presentarlos y te acompañamos el día de la gestión. La foto y las huellas te las toman a ti en persona; de todo lo demás nos encargamos nosotros."),
    "apostilla-de-documentos": ("apostilla_documentos",
        "Apostilla tu documento sin pisar la Cancillería",
        "Un documento sin la legalización previa que le toca se devuelve, y eso es tiempo perdido. Nosotros conseguimos la certificación previa, subimos la solicitud, pagamos la tasa y te mandamos el documento apostillado, listo para usarlo donde lo necesites."),
    "poder-notarial-desde-el-exterior": ("poderes_especiales",
        "Un poder bien hecho te ahorra el viaje",
        "Sin un poder, tu familiar no puede hacer trámites a tu nombre; y con uno mal redactado, gastas una cita del consulado para que te devuelvan el papel. Redactamos el poder con el texto que te van a pedir, te decimos qué datos del apoderado y del bien hacen falta y te lo dejamos revisado antes de que lo firmes."),
    "error-en-acta-de-nacimiento": ("rectificacion_actas_jce",
        "Corrige el error de tu acta de una vez",
        "Un error en el acta se arrastra a la cédula, al pasaporte y a la visa, y cada trámite que hagas con él puede terminar devuelto. Revisamos tu acta, te decimos si tu caso es administrativo o judicial antes de pagar nada, reunimos los documentos de sustento y damos seguimiento hasta que salga corregida."),
    "acta-de-nacimiento-desde-el-exterior": ("acta_nacimiento",
        "Tu acta de nacimiento, sin viajar a RD",
        "De ella salen la cédula, el pasaporte, el matrimonio y casi todos los trámites migratorios: sin el acta, lo demás espera. La pedimos en la JCE en el formato vigente, la retiramos y te la enviamos escaneada; si la necesitas fuera del país, también la apostillamos."),
    "licencia-de-conducir-desde-el-exterior": ("renovacion_licencia",
        "Renueva tu licencia en una sola visita",
        "Si vienes a RD por pocos días, lo último que quieres es perderlos en vueltas. Nosotros pagamos los impuestos, te conseguimos la cita en el INTRANT y te enviamos la lista de lo que debes llevar, para que tu visita sea de una sola vez."),
    "ipi-propiedad-desde-el-exterior": ("ipi_impuesto",
        "Ponte al día con el IPI de tu propiedad",
        "Tu propiedad en RD sigue generando obligaciones aunque vivas fuera, y una deuda sin revisar solo se acumula. Revisamos cuánto debes de IPI, presentamos la declaración, hacemos el pago y te mandamos el comprobante, sin que viajes ni le des la clave de tu cuenta a nadie."),
    "visa-schengen-para-dominicanos": ("visa_europea",
        "Llega a tu cita de visa con el expediente listo",
        "Llegar a la cita con un papel de menos es lo que más conviene evitar. Armamos tu expediente: la lista exacta de documentos que te toca, el formulario, las reservas, el seguro de viaje y tu cita en BLS, y lo revisamos contigo antes de presentarlo. La visa la decide el consulado y no la prometemos; sí te ayudamos a llegar preparado."),
    "vivir-en-espana-siendo-dominicano": ("acta_nacimiento",
        "Deja lista tu parte dominicana del expediente",
        "Para vivir en España te van a pedir papeles dominicanos, y casi todos parten del acta de nacimiento. Nosotros resolvemos la parte dominicana: acta, pasaporte, legalización de títulos, apostilla y poderes. El visado y el permiso de España los decide el Gobierno español y no los tramitamos."),
    "certificacion-de-solteria-dominicana": ("certificacion_solteria",
        "Pide la certificación correcta a la primera",
        "Para casarte, tramitar una residencia o hacer otro trámite te piden un documento específico, y pedir el equivocado es pagar dos veces. Cuéntanos para qué la necesitas y en qué país la vas a usar: te decimos qué documento conviene, la solicitamos en la JCE, la legalizamos y apostillamos si hace falta y te la enviamos donde estés."),
    "declaracion-tardia-de-nacimiento": ("declaracion_tardia_nacimiento",
        "Declara el nacimiento y destraba tus demás trámites",
        "Sin acta de nacimiento no hay cédula ni pasaporte, y los requisitos cambian según quién declara. Revisamos tu caso, preparamos el expediente y damos seguimiento ante la JCE; si hace falta un abogado, te lo decimos desde el principio, antes de que pagues."),
    "casarse-en-republica-dominicana": ("acta_nacimiento",
        "Llega a la oficialía con todo listo",
        "Con la fecha del matrimonio encima, lo último que quieres es descubrir que falta un acta o una apostilla. Empieza por el acta de nacimiento: la pedimos en la JCE, la retiramos y te la enviamos, y te ayudamos a armar el resto de la lista (certificación de soltería, apostillas y traducciones)."),
    "permiso-de-salida-de-menores": ("permiso_menores",
        "Que tu hijo viaje sin sorpresas en el aeropuerto",
        "El permiso hay que tenerlo antes del viaje y puede tardar hasta 24 horas hábiles, así que no conviene dejarlo para el último día. Revisamos los datos y las firmas que hacen falta, damos seguimiento al trámite y te avisamos por WhatsApp en cada paso."),
    "renovar-residencia-temporal-republica-dominicana": ("renovacion_residencia_temporal",
        "Renueva tu residencia antes de que venza",
        "La DGM pide hacerlo con 45 días de antelación y cada mes de atraso suma un recargo. Revisamos tu categoría, dejamos tus documentos listos, depositamos tu renovación en la DGM y te recordamos la fecha de vencimiento para que no se te pase."),
    "menaje-y-vehiculo-al-regresar-a-republica-dominicana": ("menaje_casa_retorno",
        "Regresa a RD con tu mudanza en regla",
        "Embarcar la mudanza sin saber si cumples las condiciones de Aduanas es la forma más cara de enterarte. Revisamos si cumples, armamos la lista de documentos y te orientamos con los formularios y con tu cita, antes de que embarques nada."),
    "deposito-de-alquileres-banco-agricola": ("deposito_banco_agricola",
        "Deposita el alquiler en regla, aunque vivas fuera",
        "La Ley 17-88 da 15 días para registrar el depósito y pasarse trae penalización. Revisamos el contrato, hacemos el depósito a nombre de quien corresponde y te damos el comprobante, para que tu propiedad esté al día sin que tengas que estar en RD."),
    "cambiar-estado-civil-en-la-cedula-dominicana": ("certificacion_solteria",
        "Que todos tus documentos digan lo mismo",
        "Un estado civil desactualizado frena otros trámites, y el primer paso es tener el papel que pide la JCE. Te conseguimos las actas y certificaciones que necesitas, con apostilla si hace falta, y te las enviamos en PDF."),
    "certificacion-de-estado-juridico-del-inmueble": ("estado_juridico_inmueble",
        "Mira el título antes de pagar por el inmueble",
        "Antes de entregar dinero, conviene saber a nombre de quién está el inmueble y si tiene cargas. Pagamos la tasa, solicitamos la certificación por ti, te la enviamos en PDF y te explicamos cada carga que aparezca."),
    "impuesto-sobre-sucesiones-en-republica-dominicana": ("acta_defuncion",
        "Empieza la sucesión por el documento que todo lo pide",
        "La declaración de la herencia tiene 90 días desde el fallecimiento y el recargo sube cada mes. El acta de defunción es el primer documento que pide la DGII: nosotros la conseguimos y ordenamos tus papeles, y el abogado aliado revisa tu caso y presenta la declaración ante la DGII."),
    "acta-de-divorcio-dominicana": ("acta_divorcio",
        "Tu acta de divorcio, sin viajar",
        "Si vas a casarte otra vez o a actualizar tu estado civil, la JCE te la pide. Pedimos tu acta en la JCE, revisamos los datos de los dos excónyuges y te la enviamos escaneada, con apostilla si hace falta."),
    "levantar-oposicion-de-vehiculo-dgii": ("levantamiento_oposicion",
        "Libera tu vehículo para poder traspasarlo",
        "Mientras la oposición siga en la matrícula, el vehículo no se puede traspasar. Verificamos quién la puso, gestionamos la carta de saldo y damos seguimiento ante la DGII en cada paso."),
    "cedula-dominicana-desde-el-exterior": ("cert_cedula_pasaportes",
        "Pide la certificación de tu cédula sin viajar",
        "Consulados, bancos y trámites legales piden una certificación de la cédula. La solicitamos y la retiramos en la JCE, revisamos antes que tus datos estén correctos y, si hace falta, la apostillamos y te la enviamos a donde estés."),
    "divorcio-en-republica-dominicana-desde-el-exterior": ("acta_divorcio",
        "Divorcio desde el exterior, con quien te guíe",
        "Hacerlo desde otro país exige coordinar poderes, firmas y documentos. Somos una gestoría, no un despacho: te orientamos, preparamos los documentos y coordinamos con un abogado aliado que lleva el proceso. Te mostramos el acuerdo completo antes de firmar y, al final, te entregamos el acta de divorcio."),
    "residencia-dominicana-para-extranjeros": ("antecedentes_penales",
        "Empieza tu residencia por el certificado de antecedentes",
        "Entre los documentos que pide la DGM está el certificado de no antecedentes penales, y un papel sin apostillar detiene el expediente. Armamos y depositamos tu expediente en la DGM y le damos seguimiento hasta tu carné; la decisión es de la DGM y no la prometemos."),
    "visa-americana-b1-b2-desde-republica-dominicana": ("asesoria_visa_americana",
        "Llega preparado a tu entrevista de visa",
        "Nadie puede garantizar la visa, pero sí puedes llegar con el formulario bien llenado y con tus respuestas practicadas. Te ayudamos a llenar y revisar tu DS-160, agendamos tu cita y te preparamos para la entrevista, sin prometer lo que no podemos prometer."),
    "legalizacion-de-titulo-universitario-mescyt": ("legalizacion_mescyt",
        "Deja tu título listo para usarlo en el exterior",
        "El MESCYT legaliza el título y solo después se puede apostillar para usarlo fuera. Nosotros pagamos la tasa, depositamos el documento, te orientamos sobre la apostilla y te enviamos el título donde estés."),
    "traspaso-de-vehiculo-en-republica-dominicana": ("traspaso_vehicular",
        "Traspasa tu vehículo dentro del plazo",
        "El traspaso tiene 90 días para hacerse y, pasado ese plazo, la DGII cobra recargos. Verificamos que el vehículo no tenga deudas ni oposiciones, redactamos el acto de venta y tramitamos la matrícula nueva, aunque alguna de las partes viva fuera."),
    "constituir-una-empresa-srl-en-republica-dominicana": ("registro_empresa_onapi",
        "Empieza tu empresa por el nombre",
        "El nombre comercial es uno de los primeros pasos para constituir una SRL, y tenerlo registrado te deja avanzar con lo demás. Nosotros pagamos las tasas y registramos el nombre en ONAPI, y te acompañamos con el resto: estatutos, registro mercantil y RNC, con seguimiento por WhatsApp."),
    "registrar-nombre-comercial-y-marca-onapi": ("registro_empresa_onapi",
        "Registra el nombre de tu negocio antes de invertir en él",
        "Imprimir tarjetas, letreros o redes con un nombre que no puedes registrar es perder dinero. Nosotros verificamos que el nombre esté disponible antes de pagar, pagamos la tasa de ONAPI, depositamos la solicitud y te entregamos el certificado en PDF. Tú solo nos dices el nombre y a qué te dedicas."),
    "certificado-de-no-antecedentes-penales": ("antecedentes_penales",
        "Pide tu certificado una sola vez y bien",
        "Según el trámite, te lo piden con cierta antigüedad y a veces apostillado o traducido. Lo pedimos en la PGR, pagamos la tasa oficial y te lo enviamos en PDF; dinos para qué país o trámite lo necesitas y te decimos si lleva apostilla o traducción."),
    "acta-de-matrimonio-dominicana": ("acta_matrimonio",
        "Tu acta de matrimonio, sin viajar",
        "Pídela con el formato y las legalizaciones correctas desde el principio. Nosotros la pedimos en la JCE, la retiramos en la oficialía, la apostillamos si hace falta y la recibes en PDF, vivas donde vivas."),
    "verificar-choques-antes-de-comprar-vehiculo-importado": ("carfax_vehicular",
        "Conoce el historial del carro antes de pagarlo",
        "Un vehículo importado puede traer accidentes que no se ven a simple vista. Pedimos tu reporte Carfax con el VIN, te lo entregamos en PDF y te señalamos los accidentes, las marcas de título y las alertas de millaje, antes de que pagues."),
    "como-leer-reporte-carfax-vehiculo-importado": ("carfax_vehicular",
        "Que alguien te explique tu reporte Carfax",
        "Un reporte Carfax trae mucha información y no toda pesa igual. Pedimos el reporte con el VIN, te lo enviamos en PDF y te señalamos en español qué alertas importan y cuáles no, antes de que decidas la compra."),
    "titulo-salvage-y-rebuilt-que-significa": ("carfax_vehicular",
        "Confirma la marca de título antes de comprar",
        "Un título salvage o rebuilt aparece en el historial del vehículo, y conviene verlo antes de pagar. Hacemos la verificación con el reporte Carfax por el VIN y te señalamos la marca de título y los demás puntos de alerta antes de que decidas."),
    "verificar-vin-odometro-e-historial-vehiculo-importado": ("carfax_vehicular",
        "Verifica el VIN y el millaje antes de pagar",
        "El reporte por VIN muestra el historial de accidentes, millaje y robos. Pedimos el Carfax, te lo entregamos en PDF con las alertas de odómetro e historial señaladas, y te apoyamos con la certificación, las multas y el traspaso en la DGII."),
    "auditoria-inmobiliaria-antes-de-enviar-dinero": ("auditoria_inmobiliaria_antes_de_enviar_dinero",
        "Revisemos la propiedad antes de que envíes el dinero",
        "El inicial es el paso difícil de deshacer. Revisamos título, vendedor, contrato y señales de riesgo, te entregamos un semáforo verde, amarillo o rojo y te explicamos los próximos pasos antes de pagar. Si el caso requiere opinión legal, coordinamos con un abogado aliado y te informamos su costo antes."),
    "vehiculo-seguro-rd": ("vehiculo_seguro_rd",
        "Verifica el carro antes de soltar el dinero",
        "Las fotos no muestran choques, millas alteradas ni un VIN que no coincide. Verificamos el historial tipo Carfax cuando aplique, revisamos los documentos dominicanos y, si lo necesitas, coordinamos la inspección presencial. Te entregamos un informe en español: comprar, negociar o no comprar."),
    "sucesiones-transfronterizas-diagnostico": ("sucesiones_transfronterizas_diagnostico",
        "Ordena la herencia sin mudarte a resolverla",
        "Hermanos en distintos países y papeles por todas partes: así se bloquea una herencia. Revisamos herederos, bienes y documentos, te damos una ruta por etapas y coordinamos con abogado aliado los actos legales, con seguimiento por WhatsApp en cada hito."),
    "empresa-diaspora-cumplimiento-mensual": ("empresa_diaspora_cumplimiento_mensual",
        "Crea tu empresa en RD y no la dejes abandonada",
        "Constituir es solo el primer paso; lo que trae multas es olvidar las obligaciones. Definimos si te conviene empresa, coordinamos registros y RNC según alcance y te acompañamos cada mes con recordatorios, presentación acordada y resumen, con contador aliado cuando corresponda."),
}
_WA_SVG = ('<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12.04 2C6.58 2 2.13 6.45 2.13 11.91c0 1.75.46 3.45 1.32 4.95L2 22l5.25-1.38a9.9 9.9 0 0 0 4.79 1.22c5.46 0 9.9-4.45 9.9-9.91C21.94 6.45 17.5 2 12.04 2zm0 18.13a8.2 8.2 0 0 1-4.19-1.15l-.3-.18-3.12.82.83-3.04-.2-.31a8.2 8.2 0 0 1-1.26-4.38c0-4.54 3.7-8.24 8.24-8.24 4.54 0 8.24 3.7 8.24 8.24 0 4.55-3.7 8.24-8.24 8.24zm4.52-6.16c-.25-.13-1.47-.72-1.69-.81-.23-.08-.39-.12-.56.13-.16.24-.64.8-.78.97-.14.16-.29.18-.54.06-.25-.13-1.05-.39-2-1.23-.74-.66-1.23-1.47-1.38-1.72-.14-.25-.01-.38.11-.51.11-.11.25-.29.37-.43.12-.15.16-.25.25-.41.08-.17.04-.31-.02-.43-.06-.13-.56-1.35-.77-1.84-.2-.49-.41-.42-.56-.43h-.48c-.16 0-.43.06-.66.31-.22.25-.86.85-.86 2.07 0 1.22.89 2.4 1.01 2.56.12.17 1.75 2.67 4.23 3.74.59.26 1.05.41 1.41.52.6.19 1.13.16 1.56.1.48-.07 1.47-.6 1.67-1.18.21-.58.21-1.07.15-1.18-.06-.1-.23-.16-.48-.28z"/></svg>')
_CSS_OFERTA = (
    ".oferta-guia{position:relative;margin:1.25rem 0;border-radius:1.6rem;padding:1.7rem 1.75rem;color:#fff;overflow:hidden;"
    "background:linear-gradient(135deg,#0a2a52 0%,#06203f 55%,#04182f 100%);border:2px solid #f5c542;box-shadow:0 10px 28px rgba(0,45,98,.28)}"
    ".oferta-guia .og-sello{display:inline-flex;align-items:center;gap:.4rem;background:#f5c542;color:#06203f;font-weight:900;font-size:.8rem;"
    "letter-spacing:.06em;text-transform:uppercase;padding:.35rem .8rem;border-radius:999px}"
    ".oferta-guia h2{margin:.85rem 0 0;color:#fff;font-size:1.55rem;font-weight:800;line-height:1.2}"
    ".oferta-guia .og-gancho{margin:.6rem 0 0;color:#dbe6f5;font-size:1.02rem;line-height:1.55;max-width:46rem}"
    ".oferta-guia .og-lista{list-style:none;margin:1rem 0 0;padding:0;display:grid;gap:.45rem}"
    ".oferta-guia .og-lista li{position:relative;padding-left:1.7rem;color:#eef3fa;font-size:.96rem;line-height:1.45}"
    ".oferta-guia .og-lista li:before{content:'';position:absolute;left:0;top:.2rem;width:1.1rem;height:1.1rem;border-radius:50%;background:#00c853 "
    "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='white' stroke-width='3.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 12 4 4 8-8'/%3E%3C/svg%3E\") center/70% no-repeat}"
    ".oferta-guia .og-precio{margin:1.1rem 0 0;color:#fff;font-size:1.05rem}.oferta-guia .og-precio strong{font-size:1.5rem;font-weight:900}"
    ".oferta-guia .og-desc{margin:.8rem 0 0;background:rgba(245,197,66,.14);border:1px dashed #f5c542;border-radius:1rem;padding:.8rem 1rem;color:#fff;font-size:1rem;line-height:1.45}"
    ".oferta-guia .og-desc strong{color:#f5c542}"
    ".oferta-guia .og-btn{display:inline-flex;align-items:center;gap:.6rem;margin-top:1.2rem;background:#00c853;background:linear-gradient(180deg,#00d65f,#00b84f);"
    "color:#fff;font-weight:800;font-size:1.05rem;padding:.95rem 1.6rem;border-radius:.9rem;text-decoration:none;box-shadow:0 6px 16px rgba(0,0,0,.28)}"
    ".oferta-guia .og-btn:hover{filter:brightness(1.06)}.oferta-guia .og-btn svg{width:1.35rem;height:1.35rem;flex-shrink:0}"
    ".oferta-guia .og-nota{margin:.8rem 0 0;color:#a9bbd3;font-size:.8rem;line-height:1.45}"
    ".oferta-guia .og-precio strong.og-precio-wa{font-size:1.05rem}"
    ".oferta-guia .og-monedas{margin:.75rem 0 0}.oferta-guia .og-monedas .otras-divisas{margin:.6rem 0 0}"
    ".oferta-guia .serv-mon{background:rgba(255,255,255,.1);border-color:rgba(255,255,255,.35);color:#fff}"
    ".oferta-guia .serv-mon:hover{background:rgba(255,255,255,.2);border-color:#fff}"
    ".oferta-guia .serv-mon[aria-pressed=\"true\"]{background:#f5c542;border-color:#f5c542;color:#06203f}"
    "@media(max-width:640px){.oferta-guia{padding:1.4rem 1.15rem}.oferta-guia h2{font-size:1.3rem}.oferta-guia .og-btn{width:100%;justify-content:center;padding:1rem 1rem}}")


def _oferta_guia(slug: str, cat_: dict) -> str:
    """El cierre de cada guía: el servicio más básico para empezar, el motivo de hacerlo ya y el 10 % por pagar el total el mismo día."""
    oferta = OFERTAS_GUIA.get(slug)
    if not oferta:
        return ""
    sid, titulo, gancho = oferta
    sv = cat_["servicios"].get(sid)
    if not sv:
        return ""   # trámite oculto desde el panel: no se ofrece
    nombre = re.sub(r"\s*\(.*$", "", sv["title"]).strip()
    cuerpo = [x for x in sv.get("incluye", []) if "honorario" not in x.lower() and "cotización te llega" not in x.lower()][:3]
    lista = "".join(f"<li>{_atr(x)}</li>" for x in cuerpo)
    if sv.get("por_whatsapp"):
        precio = '<p class="og-precio">Te cotizamos por WhatsApp, <strong class="og-precio-wa">sin compromiso</strong>, antes de empezar.</p>'
    else:
        final = calculos.precio(sv, cat_["config"])["final"]
        # va escrito en pesos (para Google y para quien no tiene JavaScript); el navegador lo pasa a la moneda del cliente
        precio = (f'<p class="og-precio">Desde <strong data-dop="{final:.2f}" data-sel="1">{_dop(final)}</strong>, todo incluido.</p>'
                  f'<div class="og-monedas">{_selector_moneda()}<p class="otras-divisas" data-dop-otras="{final:.2f}"></p></div>')
    msg = (f"Hola, leí la guía «{titulo}» y quiero {nombre}. "
           f"Quiero aprovechar el {DESCUENTO_GUIA}% de descuento pagando el total hoy. ¿Me dan los detalles?")
    wa = f"https://api.whatsapp.com/send?phone={cat_['config'].get('whatsapp', '')}&text={quote(msg)}"
    return (f'<aside class="oferta-guia" aria-label="Oferta de esta guía"><style>{_CSS_OFERTA}</style>'
            f'<span class="og-sello">{DESCUENTO_GUIA}% de descuento</span>'
            f'<h2>{_atr(titulo)}</h2><p class="og-gancho">{_atr(gancho)}</p>'
            f'<ul class="og-lista">{lista}</ul>{precio}'
            f'<p class="og-desc"><strong>{DESCUENTO_GUIA}% de descuento</strong> si pagas el trámite completo el mismo día en que lo pides. '
            f'Pregúntanos los detalles por WhatsApp.</p>'
            f'<a class="og-btn" id="guiaOfertaWa" href="{_atr(wa)}" target="_blank" rel="noopener" '
            f'data-oferta-guia="{_atr(slug)}" data-servicio="{_atr(sid)}">{_WA_SVG}Quiero mi {DESCUENTO_GUIA}% por WhatsApp</a>'
            f'<p class="og-nota">Sin compromiso. Te respondemos las 24 horas. Las condiciones del descuento te las confirmamos por WhatsApp antes de pagar.</p></aside>')


# ---------------------------------------------------------------- Planes por situación, «para tu familia» y aliados
# Cada plan junta trámites del catálogo que casi siempre van juntos. «items» se separan solos según el catálogo:
# los de precio cerrado van en la cotización con un solo código; los «por WhatsApp» se cotizan aparte. Si un trámite se
# oculta desde el panel, deja de salir en el plan. Nada de esto inventa precios: salen de calculos.precio().
PLANES = [
    {"id": "regreso", "icono": "fa-house-circle-check", "situacion": "Me mudo de vuelta a mi país", "titulo": "Regreso a vivir a RD",
     "gancho": "Volver ya es bastante trabajo. Dejamos listos los papeles que se piden primero y revisamos contigo si tu mudanza "
               "califica para la exoneración de menaje de Aduanas.",
     "items": ["renovacion_licencia", "acta_nacimiento", "menaje_casa_retorno"],
     "nota": "La exoneración de menaje depende de que cumplas las condiciones de Aduanas: la revisamos contigo antes de empezar."},
    {"id": "viaje", "icono": "fa-plane-arrival", "situacion": "Viajo a RD pocos días", "titulo": "Citas listas antes de aterrizar",
     "gancho": "Si tienes dos semanas, no las gastes en oficinas. Te conseguimos las citas del pasaporte y de la licencia, "
               "y tú vas solo a lo que tiene que hacerse en persona.",
     "items": ["pasaporte_electronico", "renovacion_licencia"],
     "nota": "La foto y las huellas del pasaporte se toman en persona: te decimos qué llevar y cuándo ir. La fecha de cada cita la da la institución."},
    {"id": "fallecimiento", "icono": "fa-dove", "situacion": "Murió un familiar en RD", "titulo": "Fallecimiento y herencia",
     "gancho": "Lo último que necesitas ahora son filas. Nos encargamos del acta de defunción y, si hay bienes, "
               "un abogado aliado revisa tu caso para la determinación de herederos y la sucesión.",
     "items": ["acta_defuncion", "determinacion_herederos", "sucesion_impuesto"],
     "nota": "Herederos y sucesión los hace un abogado aliado: TramitaFácil RD es una gestoría. Los plazos los fijan el tribunal y la DGII, y no los prometemos."},
    {"id": "boda", "icono": "fa-ring", "situacion": "Me voy a casar", "titulo": "Papeles dominicanos para tu boda",
     "gancho": "Tu acta de nacimiento, tu certificación de soltería y la apostilla, listas antes de la fecha, "
               "para que no se te complique el trámite del matrimonio.",
     "items": ["acta_nacimiento", "certificacion_solteria", "apostilla_documentos"],
     "nota": "La lista exacta la fija la oficialía o el consulado donde te casas, y la apostilla solo hace falta si el documento se usará fuera de RD. "
             "Si tu pareja es extranjera, sus documentos los emite su país."},
    {"id": "propiedad", "icono": "fa-house", "situacion": "Voy a comprar casa o terreno", "titulo": "Compra de un inmueble en RD",
     "gancho": "Antes de pagar, comprueba que el inmueble esté libre de cargas y deja listo el poder para que alguien firme por ti. "
               "Si quieres, un abogado aliado revisa la compra.",
     "items": ["estado_juridico_inmueble", "poderes_especiales", "compra_segura_inmueble"],
     "nota": "La revisión legal y el contrato los hace un abogado aliado y se cotizan por WhatsApp. TramitaFácil RD es una gestoría, no una firma de abogados."},
    {"id": "vehiculo", "icono": "fa-car", "situacion": "Compro o vendo un vehículo", "titulo": "Vehículo: revisar y traspasar",
     "gancho": "Si es importado, el Carfax te muestra accidentes, millaje y robos antes de pagar. "
               "El traspaso en la DGII, con el acto de venta y la verificación de oposición, queda en nuestras manos.",
     "items": ["carfax_vehicular", "traspaso_vehicular"],
     "nota": "El Carfax aplica a vehículos importados de EE.UU. y Canadá. Si el vehículo tiene una oposición, agrega «Levantamiento de oposición» al cotizar."},
]
# Trámites que más se piden para un familiar en RD (la página «para tu familia»)
FAMILIA = [("pasaporte_electronico", "fa-passport", "Que viaje con su pasaporte al día"),
           ("renovacion_licencia", "fa-id-card", "Que su licencia no se venza"),
           ("acta_nacimiento", "fa-file-lines", "El acta que necesita para sus trámites"),
           ("ipi_impuesto", "fa-house-chimney", "Que la casa familiar esté al día con la DGII")]


def _nombre_corto(sv: dict) -> str:
    return re.sub(r"\s*\(.*$", "", sv["title"]).strip()


def _wa_url(cat_: dict, mensaje: str) -> str:
    return f"https://api.whatsapp.com/send?phone={cat_['config'].get('whatsapp', '')}&text={quote(mensaje)}"


def _enlace_cotizar(ids: list, servicios: dict) -> str:
    primero = servicios[ids[0]].get("slug", "")
    return f"/cotizar/{primero}" + (f"?cesta={','.join(ids)}" if len(ids) > 1 else "")


def _planes_html(cat_: dict) -> str:
    sv, cfg, tarjetas = cat_["servicios"], cat_["config"], []
    for p in PLANES:
        ids = [k for k in p["items"] if k in sv]
        cesta = [k for k in ids if not sv[k].get("por_whatsapp")]
        por_wa = [k for k in ids if sv[k].get("por_whatsapp")]
        if not ids:
            continue   # todos los trámites del plan están ocultos
        filas = "".join(
            f'<li><a href="{ruta_servicio(k, sv[k])}">{_atr(_nombre_corto(sv[k]))}</a>'
            f'<span class="pl-p" data-dop="{calculos.precio(sv[k], cfg)["final"]:.2f}" data-sel="1">{_dop(calculos.precio(sv[k], cfg)["final"])}</span></li>'
            for k in cesta)
        filas += "".join(f'<li><a href="{ruta_servicio(k, sv[k])}">{_atr(_nombre_corto(sv[k]))}</a><span class="pl-p-wa">Por WhatsApp</span></li>' for k in por_wa)
        total = sum(calculos.precio(sv[k], cfg)["final"] for k in cesta)
        if cesta:
            etiqueta = "Lo que ya tiene precio, junto" if por_wa else "Todo el plan, junto"
            caja = f'<div class="pl-total"><span>{etiqueta}</span><strong data-dop="{total:.2f}" data-sel="1">{_dop(total)}</strong></div>'
        else:
            caja = '<div class="pl-total pl-total-wa"><span>Te cotizamos por WhatsApp</span><strong>Sin compromiso</strong></div>'
        nombres = ", ".join(_nombre_corto(sv[k]) for k in ids)
        wa = _wa_url(cat_, f"Hola, quiero el plan «{p['titulo']}» de TramitaFácil RD. Incluye: {nombres}. ¿Me ayudan a armarlo?")
        boton_cot = (f'<a class="pl-btn" href="{_atr(_enlace_cotizar(cesta, sv))}" data-plan="{p["id"]}" data-destino="cotizar">Cotizar este plan</a>'
                     if cesta else "")
        texto_wa = ("Consultar lo de WhatsApp" if por_wa else "Preguntar por WhatsApp") if cesta else "Armar mi plan por WhatsApp"
        tarjetas.append(
            f'<article class="pl-card" id="plan-{p["id"]}"><div class="pl-top"><span class="pl-ico"><i class="fa-solid {p["icono"]}" aria-hidden="true"></i></span>'
            f'<div><p class="pl-sit">«{_atr(p["situacion"])}»</p><h3>{_atr(p["titulo"])}</h3></div></div>'
            f'<p class="pl-gancho">{_atr(p["gancho"])}</p><ul class="pl-lista">{filas}</ul><p class="pl-nota">{_atr(p["nota"])}</p>{caja}'
            f'<div class="pl-acc">{boton_cot}<a class="pl-btn-wa" href="{_atr(wa)}" target="_blank" rel="noopener" data-plan="{p["id"]}" data-destino="whatsapp">'
            f'{_WA_SVG}{texto_wa}</a></div></article>')
    return "".join(tarjetas)


def _familia_html(cat_: dict) -> str:
    sv, cfg, tarjetas = cat_["servicios"], cat_["config"], []
    for k, icono, situacion in FAMILIA:
        s = sv.get(k)
        if not s or s.get("por_whatsapp"):
            continue
        final = calculos.precio(s, cfg)["final"]
        incluye = [x for x in s.get("incluye", []) if "honorario" not in x.lower() and "cotización te llega" not in x.lower()][:3]
        filas = "".join(f"<li><span>{_atr(x)}</span></li>" for x in incluye)
        wa = _wa_url(cat_, f"Hola, quiero pagar desde el exterior el trámite «{_nombre_corto(s)}» para un familiar mío en RD. ¿Me ayudan?")
        tarjetas.append(
            f'<article class="pl-card" id="fam-{k}"><div class="pl-top"><span class="pl-ico"><i class="fa-solid {icono}" aria-hidden="true"></i></span>'
            f'<div><p class="pl-sit">«{_atr(situacion)}»</p><h3>{_atr(_nombre_corto(s))}</h3></div></div>'
            f'<p class="pl-gancho">{_atr(s.get("desc", ""))}</p><ul class="pl-lista" style="flex:1 1 auto">{filas}</ul>'
            f'<div class="pl-total"><span>Todo incluido</span><strong data-dop="{final:.2f}" data-sel="1">{_dop(final)}</strong></div>'
            f'<div class="pl-acc"><a class="pl-btn" href="{_atr(_enlace_cotizar([k], sv))}" data-plan="familia-{k}" data-destino="cotizar">Pagar para mi familiar</a>'
            f'<a class="pl-btn-wa" href="{_atr(wa)}" target="_blank" rel="noopener" data-plan="familia-{k}" data-destino="whatsapp">{_WA_SVG}Preguntar por WhatsApp</a></div></article>')
    return "".join(tarjetas)


def _pagina_planes(nombre: str, html: str, cat_: dict) -> str:
    """Rellena /planes, /para-tu-familia y /aliados en el servidor: tarjetas, precios y enlaces de WhatsApp ya escritos en el HTML."""
    if nombre == "planes":
        html = _rellenar(html, "plGrid", _planes_html(cat_))
    elif nombre == "para-tu-familia":
        html = _rellenar(html, "famGrid", _familia_html(cat_))
    if nombre in ("planes", "para-tu-familia"):
        html = _rellenar(html, "plMonedas", _selector_moneda())
    general = _wa_url(cat_, "Hola, quiero que me armen un plan de trámites en República Dominicana. Mi situación es: ")
    familia = _wa_url(cat_, "Hola, quiero pagar desde el exterior un trámite para un familiar mío en RD. Es: ")
    return (html.replace("%%WA_SVG%%", _WA_SVG).replace("%%WA_GENERAL%%", _atr(general)).replace("%%WA_FAMILIA%%", _atr(familia)))


def _guias_del_servicio(sid: str) -> list:
    """Las guías que explican este trámite (GUIAS → servicios), para enlazarlas desde su ficha."""
    return [slug for slug, g in GUIAS.items() if sid in g.get("servicios", [])][:4]


def _catalogo_estatico(cat_: dict) -> str:
    """Los servicios agrupados por área, como enlaces con texto real (el JavaScript los vuelve a pintar como tarjetas)."""
    grupos = []
    for cid, c in cat_["categorias"].items():
        items = [(sid, sv) for sid, sv in cat_["servicios"].items() if sv.get("category") == cid]
        if not items:
            continue
        lis = "".join(f'<li class="py-1"><a class="font-bold text-domBlue hover:underline" href="{ruta_servicio(sid, sv)}">{_atr(sv["title"])}</a>'
                      f' <span class="text-slate-500 text-sm">— {_atr(sv.get("desc", ""))}</span></li>' for sid, sv in items)
        grupos.append(f'<section class="mb-6"><h2 class="text-lg font-extrabold text-slate-900">{_atr(c.get("label", ""))}</h2>'
                      f'<p class="text-sm text-slate-500 mb-2">{_atr(c.get("resumen", ""))}</p><ul>{lis}</ul></section>')
    return '<div class="cat-page">' + "".join(grupos) + "</div>"


# Catálogo de guías (/guias): mismas tarjetas y filtros que el catálogo de servicios. Los datos de cada tarjeta (tema, título,
# resumen, minutos de lectura) viven en data/guias_tarjetas.json; la fecha de revisión sale de GUIAS y el trámite que se ofrece
# (con su precio y sus instituciones) de OFERTAS_GUIA, así nada se escribe dos veces.
GUIAS_TARJETAS_PATH = BASE_DIR / "data" / "guias_tarjetas.json"
_TEMAS_GUIA = {"documentos": ("Documentos", "📄", "fa-file-lines"), "viajes": ("Viajes", "✈️", "fa-passport"),
               "legal": ("Legal", "⚖️", "fa-scale-balanced"), "vehiculos": ("Vehículos", "🚘", "fa-car"),
               "propiedad": ("Propiedad", "🏠", "fa-house-lock"), "empresas": ("Empresas", "🏢", "fa-briefcase")}
_MESES_CORTOS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def _tarjetas_guias() -> dict:
    try:
        return json.loads(GUIAS_TARJETAS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _fecha_corta(iso: str) -> str:
    try:
        a, m, d = iso.split("-")
        return f"{int(d)} {_MESES_CORTOS[int(m) - 1]} {a}"
    except (ValueError, IndexError):
        return iso


def _tarjeta_guia(slug: str, d: dict, cat_: dict) -> str:
    etiqueta, _emoji, icono = _TEMAS_GUIA.get(d.get("tema"), _TEMAS_GUIA["documentos"])
    oferta = OFERTAS_GUIA.get(slug)
    sv = cat_["servicios"].get(oferta[0]) if oferta else None
    siglas = [cat_["instituciones"][i].get("sigla", "") for i in (sv or {}).get("inst", []) if i in cat_.get("instituciones", {})]
    insts = ""
    if sv and sv.get("inst"):
        insts = '<div class="cat-insts flex flex-wrap gap-1 mt-3">' + "".join(
            f'<a href="/instituciones#{_atr(i)}" class="inst-tag">{_atr(cat_["instituciones"][i].get("sigla", ""))}</a>'
            for i in sv["inst"] if i in cat_.get("instituciones", {}) and cat_["instituciones"][i].get("sigla")) + "</div>"
    ficha = ""
    if not sv:
        precio = ""
    elif sv.get("por_whatsapp"):
        precio = '<div class="cat-precio cat-precio-wa"><strong>A determinar por WhatsApp</strong></div>'
        ficha = f'<a class="cat-btn cat-btn-ghost" href="{ruta_servicio(oferta[0], sv)}">Ver trámite</a>'
    else:
        final = calculos.precio(sv, cat_["config"])["final"]
        precio = f'<div class="cat-precio">Trámite desde<strong data-dop="{final:.2f}" data-sel="1">{_dop(final)}</strong></div>'
        ficha = f'<a class="cat-btn cat-btn-ghost" href="{ruta_servicio(oferta[0], sv)}">Ver trámite</a>'
    buscar = " ".join([d.get("titulo", ""), d.get("resumen", ""), etiqueta, sv["title"] if sv else "", *siglas]).lower()
    fecha = _fecha_corta(GUIAS.get(slug, {}).get("fecha", ""))
    return (f'<article class="cat-card gd-item" data-tema="{_atr(d.get("tema", ""))}" data-buscar="{_atr(buscar)}">'
            f'<div class="cat-top flex items-start justify-between gap-2 mb-2">'
            f'<span class="text-[10px] font-bold uppercase tracking-wider text-slate-400"><i class="fa-solid {icono} mr-1 text-domBlue" aria-hidden="true"></i>{etiqueta}</span>'
            f'<span class="gd-rev" title="Fecha de la última revisión">Revisada {fecha}</span></div>'
            f'<h3><a href="/guias/{slug}" class="hover:text-domBlue">{_atr(d.get("titulo", slug))}</a></h3><p>{_atr(d.get("resumen", ""))}</p>'
            f'<div class="tiempo-chip"><i class="fa-regular fa-clock" aria-hidden="true"></i>{int(d.get("minutos", 5))} min de lectura</div>{insts}'
            f'<div class="cat-bottom flex items-end justify-between gap-2 mt-4">{precio}'
            f'<div class="flex gap-1.5">{ficha}<a class="cat-btn cat-btn-primary" href="/guias/{slug}">Leer guía</a></div></div></article>')


def _catalogo_guias(cat_: dict) -> tuple[str, str]:
    """(botones de tema, tarjetas) de /guias, escritos en el HTML para que Google los lea; el navegador los ordena en páginas."""
    datos = _tarjetas_guias()
    slugs = [g for g in GUIAS if g in datos]
    usados = [t for t in _TEMAS_GUIA if any(datos[g].get("tema") == t for g in slugs)]
    chips = '<button type="button" class="chip is-active" data-cat="todos">Todas</button>' + "".join(
        f'<button type="button" class="chip" data-cat="{t}">{_TEMAS_GUIA[t][1]} {_TEMAS_GUIA[t][0]}</button>' for t in usados)
    tarjetas = "".join(_tarjeta_guia(g, datos[g], cat_) for g in slugs)
    return chips, '<div class="cat-page grid sm:grid-cols-2 lg:grid-cols-3 gap-4" data-pagina="0">' + tarjetas + "</div>"


def _host_abogados(cfg: dict) -> str:
    """Dirección del site aparte de abogados (data/catalogo.json → config.abogados_host), o "" si no hay."""
    return (cfg.get("abogados_host") or "").strip().lower()


def _en_sitio_abogados(cfg: dict) -> bool:
    """¿La visita llegó por la dirección del site aparte (abogados.tramitafacilrd.com)?"""
    host = _host_abogados(cfg)
    return bool(host) and (request.host or "").lower().split(":")[0] == host


def _abogados_pagina(html: str, cat_: dict, base: str = "") -> str:
    """/abogados: en cada tarjeta de área, los trámites (enlaces con texto real) que ese bloque lista en data-servs.
    Los que se ocultan desde el panel no salen; el JavaScript vuelve a pintar la lista igual, ya traducida.
    En el site aparte (`base` = https://tramitafacilrd.com) los trámites apuntan al sitio principal
    (el encabezado y el pie, que dibuja core.js, ya corrigen sus propios enlaces)."""
    def lista(m):
        ids = [i.strip() for i in m.group(2).split(",") if i.strip() in cat_["servicios"]]
        lis = "".join(f'<li><a data-serv="{i}" href="{base}{ruta_servicio(i, cat_["servicios"][i])}">{_atr(cat_["servicios"][i]["title"])}</a></li>'
                      for i in ids)
        return m.group(1) + lis + "</ul>"
    html = re.sub(r'(<ul class="ab-lista" data-servs="([^"]*)">)</ul>', lista, html)
    return html


def _preguntas_estaticas(cat_: dict) -> str:
    return "".join(f'<details class="serv-faq"><summary>{_atr(f["q"])}</summary><p>{_atr(f["a"])}</p></details>'
                   for f in cat_.get("faq", []))


def _instituciones_estaticas(cat_: dict) -> str:
    return "".join(f'<article class="bg-white border border-slate-200 rounded-2xl p-4"><h2 class="font-extrabold text-slate-900">'
                   f'{_atr(i.get("nombre", ""))}{" (" + _atr(i["sigla"]) + ")" if i.get("sigla") else ""}</h2>'
                   f'<p class="text-sm text-slate-600 mt-1">{_atr(i.get("desc", ""))}</p></article>'
                   for i in cat_.get("instituciones", {}).values())


# ---------------------------------------------------------------- Directorio de trámites del Estado
# data/directorio_estado.json sale de tools/directorio_gobdo.py (lista pública de gob.do: solo nombre, institución, sector,
# canales y costo oficial). Se escribe en el HTML para que Google y los asistentes de IA lo lean sin ejecutar JavaScript.
_DIR_PRIORIDAD = ("Relaciones Exteriores", "Interior y Policía", "Hacienda", "Educación Superior, Ciencia y Tecnología",
                  "Justicia", "Trabajo", "Vivienda, Hábitat y Edificaciones", "Obras Públicas y Comunicaciones",
                  "Salud", "Educación", "Turismo")
_MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
          "noviembre", "diciembre")
_dir_cache: dict = {"mtime": 0, "datos": None}


def _directorio_datos_crudos() -> dict:
    ruta = BASE_DIR / "data" / "directorio_estado.json"
    if not ruta.exists():
        return {"actualizado": "", "servicios": []}
    mtime = ruta.stat().st_mtime
    if _dir_cache["mtime"] != mtime:
        _dir_cache.update(mtime=mtime, datos=json.loads(ruta.read_text(encoding="utf-8")))
    return _dir_cache["datos"]


_dir_vis_cache: dict = {"clave": None, "datos": {}}


def _directorio_datos() -> dict:
    """Lista que se muestra en /directorio: los trámites del Estado SIN los que ya ofrecemos en nuestro catálogo
    (pasaportes, apostillas, residencias…): esos viven en /servicios y no se repiten aquí."""
    crudo = _directorio_datos_crudos()
    propios = _directorio_enlaces()
    clave = (_dir_cache["mtime"], _dir_enl_cache["mtime"], id(crudo))
    if _dir_vis_cache["clave"] != clave:
        _dir_vis_cache.update(clave=clave, datos={**crudo, "servicios": [f for f in crudo.get("servicios", []) if f["slug"] not in propios]})
    return _dir_vis_cache["datos"]


_dir_enl_cache: dict = {"mtime": 0, "datos": {}}


def _directorio_enlaces() -> dict:
    """Trámites de gob.do que nosotros gestionamos: {slug de gob.do: dirección de nuestra ficha}. Sale de data/directorio_enlaces.json."""
    ruta = BASE_DIR / "data" / "directorio_enlaces.json"
    if not ruta.exists():
        return {}
    mtime = max(ruta.stat().st_mtime, (BASE_DIR / "data" / "catalogo.json").stat().st_mtime)
    if _dir_enl_cache["mtime"] != mtime:
        servicios = catalogo().get("servicios", {})
        mapa = json.loads(ruta.read_text(encoding="utf-8")).get("enlaces", {})
        _dir_enl_cache.update(mtime=mtime, datos={g: f"/servicios/{servicios[sid]['slug']}" for g, sid in mapa.items() if sid in servicios})
    return _dir_enl_cache["datos"]


def _directorio_honorario() -> set:
    """Trámites gratis y en línea donde cobramos un honorario fijo (lista revisada a mano: data/directorio_honorario.json)."""
    ruta = BASE_DIR / "data" / "directorio_honorario.json"
    if not ruta.exists():
        return set()
    return set(json.loads(ruta.read_text(encoding="utf-8")).get("tramites", []))


def _dir_costo(f: dict) -> str:
    mn, mx = f.get("min"), f.get("max")
    if mn is None or mx is None:
        return '<b class="dir-nd" data-i18n="dir.confirmar">Por confirmar</b>'
    if mx == 0:
        return '<b class="dir-gratis" data-i18n="dir.gratis">Gratis</b>'
    if f.get("m"):   # varias tarifas (regular/expreso, foto, por documento…): sin un solo monto que mostrar
        return '<b class="dir-nd" data-i18n="dir.varias">Varias tarifas</b>'
    if mn == 0:
        return '<b data-i18n="dir.varia">Según el caso</b>'
    if mn == mx:
        return f"<b>{_dop(mn)}</b>"
    return f'<b><span data-i18n="dir.desde">Desde</span> {_dop(mn)}</b>'


def _dir_item(f: dict, honorario: int = 0, itbis: float = 0) -> str:
    canales = "".join(letra for letra, clave in (("w", "w"), ("t", "t"), ("p", "p")) if f.get(clave))
    gratis = f.get("max") == 0
    etiquetas = {"w": "En línea", "t": "Teléfono", "p": "Presencial"}
    pills = "".join(f'<em class="dir-c" data-i18n="dir.c.{c}">{etiquetas[c]}</em>' for c in canales)
    diy = '<em class="dir-diy" data-i18n="dir.diy">Puedes hacerlo tú mismo en línea</em>' if gratis and "w" in canales else ""
    # precio final (honorario + ITBIS, igual que el cotizador) y debajo cómo se compone
    hon = (f'<small class="dir-nos-t" data-i18n="dir.nos">Con nosotros</small><b class="dir-nos">{_dop(honorario + round(honorario * itbis))}</b>'
           f'<span class="dir-nos-d">{_dop(honorario)} <span data-i18n="dir.nos.mas">+ ITBIS</span></span>'
           if honorario else "")
    return (f'<li class="dir-it" data-c="{canales}" data-g="{int(gratis)}"'
            f'{f" data-hon={chr(34)}{_dop(honorario)}{chr(34)}" if honorario else ""}><div class="dir-main">'
            f'<strong class="dir-n"><a href="/directorio/{_atr(f["slug"])}">{_atr(f["n"])}</a></strong><span class="dir-sub"><abbr class="dir-i">{_atr(f["i"])}</abbr>{pills}{diy}</span>'
            f'<a class="dir-mas" href="/directorio/{_atr(f["slug"])}" data-i18n="dir.mas">Requisitos y más información ›</a></div>'
            f'<div class="dir-costo"><small data-i18n="dir.costo">Costo oficial</small>{_dir_costo(f)}{hon}</div>'
            f'<div class="dir-acc"><a class="dir-gob" href="https://www.gob.do/servicios/{_atr(f["slug"])}" target="_blank" '
            f'rel="noopener nofollow" data-i18n="dir.vergob">Ver en gob.do</a></div></li>')


def _directorio_estatico(datos: dict) -> str:
    fijos = _directorio_honorario()
    cfg = catalogo().get("config", {})
    monto, itbis = int(cfg.get("honorario_en_linea", 0) or 0), cfg.get("itbis", 0)
    sectores: dict[str, list] = {}
    for f in datos.get("servicios", []):
        sectores.setdefault(f["s"], []).append(f)
    orden = sorted(sectores, key=lambda n: (_DIR_PRIORIDAD.index(n) if n in _DIR_PRIORIDAD else len(_DIR_PRIORIDAD), -len(sectores[n]), n))
    return "".join(
        f'<details class="dir-sec" data-n="{_atr(n)}"><summary><span class="dir-sec-n">{_atr(n)}</span>'
        f'<span class="dir-sec-c" data-total="{len(sectores[n])}">{len(sectores[n])}</span></summary>'
        f'<ul class="dir-ul">{"".join(_dir_item(f, monto if f["slug"] in fijos and f.get("max") == 0 else 0, itbis) for f in sectores[n])}</ul></details>' for n in orden)


def _directorio_pagina(html: str) -> str:
    datos = _directorio_datos()
    lista = datos.get("servicios", [])
    fecha = datos.get("actualizado", "")
    try:
        a, m, d = (int(x) for x in fecha.split("-"))
        fecha_txt = f"{d} de {_MESES[m - 1]} de {a}"
    except (ValueError, IndexError):
        fecha_txt = fecha
    html = _rellenar(html, "dirLista", _directorio_estatico(datos))
    html = _rellenar(html, "dTot", str(len(lista)))
    html = _rellenar(html, "dLinea", str(sum(1 for f in lista if f.get("w"))))
    html = _rellenar(html, "dGratis", str(sum(1 for f in lista if f.get("max") == 0)))
    html = _rellenar(html, "dFuente", f"Fuente: portal del Estado (gob.do). Información verificada el {fecha_txt}.")
    return html.replace('id="dFuente"', f'id="dFuente" data-fecha="{_atr(fecha)}"', 1)


# ---------------------------------------------------------------- Ficha de cada trámite del Estado (/directorio/<trámite>)
# Una página informativa por trámite (requisitos, costo, dónde se hace, quién lo atiende) para que quien busque en Google
# lo encuentre, aunque no lo haga con nosotros. Los datos salen de data/directorio_detalle.json (tools/directorio_detalle.py).
# El texto lo armamos nosotros con esos datos: no se copian las descripciones ni el paso a paso del portal.
_dir_det_cache: dict = {"mtime": 0, "datos": {}}
_dir_idx_cache: dict = {"id": None, "slug": {}, "inst": {}, "sector": {}}
_HORA12 = re.compile(r"^(\d{1,2}):(\d{2})$")


def _directorio_detalle() -> dict:
    ruta = BASE_DIR / "data" / "directorio_detalle.json"
    if not ruta.exists():
        return {}
    mtime = ruta.stat().st_mtime
    if _dir_det_cache["mtime"] != mtime:
        _dir_det_cache.update(mtime=mtime, datos=json.loads(ruta.read_text(encoding="utf-8")).get("tramites", {}))
    return _dir_det_cache["datos"]


def _directorio_indice() -> dict:
    datos = _directorio_datos()
    if _dir_idx_cache["id"] is not datos:
        lista = datos.get("servicios", [])
        por_inst: dict = {}
        por_sector: dict = {}
        for f in sorted(lista, key=lambda f: (-(f.get("v") or 0), f["n"])):
            por_inst.setdefault(f["i"], []).append(f)
            por_sector.setdefault(f["s"], []).append(f)
        _dir_idx_cache.update(id=datos, slug={f["slug"]: f for f in lista}, inst=por_inst, sector=por_sector)
    return _dir_idx_cache


def _lista_es(partes: list) -> str:
    partes = [p for p in partes if p]
    return partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " y " + partes[-1] if partes else ""


def _hora12(h: str) -> str:
    m = _HORA12.match(h or "")
    if not m:
        return h
    n, mi = int(m.group(1)), m.group(2)
    return f"{(n % 12) or 12}:{mi} {'a. m.' if n < 12 else 'p. m.'}"


def _dir_canales(f: dict) -> list:
    return [txt for clave, txt in (("w", "en línea"), ("t", "por teléfono"), ("p", "de forma presencial")) if f.get(clave)]


def _dir_costo_oracion(f: dict) -> str:
    """El costo oficial, como frase completa (sin el nombre del trámite): «Es gratis…», «Es de RD$ 500.»…"""
    mn, mx = f.get("min"), f.get("max")
    if mn is None or mx is None:
        return "No se muestra un costo claro: confírmalo con la institución o consúltanos."
    if mx == 0:
        return "Es gratis: el Estado no cobra por este trámite."
    if f.get("m"):
        return "Depende de la opción o tarifa que elijas."
    if mn == 0:
        return "Varía según el caso."
    return f"Es de {_dop(mn)}." if mn == mx else f"Empieza en {_dop(mn)}, según la opción que elijas."


def _dir_costo_corto(f: dict) -> str:
    mn, mx = f.get("min"), f.get("max")
    if mn is None or mx is None:
        return "Por confirmar"
    if mx == 0:
        return "Gratis"
    if f.get("m"):
        return "Varias tarifas"
    if mn == 0:
        return "Según el caso"
    return _dop(mn) if mn == mx else f"Desde {_dop(mn)}"


def _dir_requisitos(det: dict) -> list:
    return det.get("r", [])


def _dir_objetivo(det: dict) -> list:
    return [o for o in det.get("o", []) if not o.endswith("…") and len(o) <= 80 and not o.startswith("A ")]


def _dir_tipo_frase(det: dict) -> str:
    return {"Informativo": "El portal lo clasifica como un servicio informativo: sirve para consultar o recibir información de la institución.",
            "Transaccional": "El portal lo clasifica como un servicio transaccional: se presenta una solicitud a la institución.",
            "Interactivo": "El portal lo clasifica como un servicio interactivo: implica intercambiar datos o documentos con la institución."
            }.get(det.get("ti", ""), "")


def _dir_wa_url(cfg: dict, texto: str) -> str:
    return f"https://api.whatsapp.com/send?phone={cfg.get('whatsapp', '')}&text={quote(texto)}"


_dir_choques_cache: dict = {}


def _dir_nombres_que_chocan(disponible: int) -> set:
    """Nombres del directorio que, recortados a `disponible` letras, quedarían iguales al recorte de otro trámite."""
    datos = _directorio_datos_crudos()
    if _dir_choques_cache.get("datos") is not datos:   # el directorio cambió (o es la primera vez): se vuelve a calcular
        _dir_choques_cache.clear()
        _dir_choques_cache["datos"] = datos
    if disponible not in _dir_choques_cache:
        vistos: dict = {}
        for f in datos.get("servicios", []):
            vistos.setdefault(_recortar_nombre(f["n"], disponible), []).append(f["n"])
        _dir_choques_cache[disponible] = {n for lista in vistos.values() if len(lista) > 1 for n in lista}
    return _dir_choques_cache[disponible]


def _recortar_nombre(nombre: str, disponible: int) -> str:
    """Nombre del trámite que cabe en `disponible` letras. Si no cabe, conserva el principio Y el final: en el directorio lo que
    distingue un trámite de otro casi siempre está al final («… Largometraje» / «… Cortometraje»), y dos títulos iguales
    se canibalizan entre sí en Google."""
    if len(nombre) <= disponible:
        return nombre
    palabras = nombre.split()
    for cola in (2, 3, 4):
        fin = " ".join(palabras[-cola:])
        cabe = disponible - len(fin) - 2
        if cabe >= 18:
            ini = nombre[:cabe].rsplit(" ", 1)[0].rstrip(" ,;:")
            if ini and len(ini) + len(fin) + 2 <= disponible and ini != nombre[:len(ini)] + "x":
                return f"{ini}… {fin}"
    return nombre[:disponible - 1].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


def _dir_titulo_ficha(f: dict, det: dict) -> tuple[str, str]:
    """(título, descripción) pensados para Google: nombre del trámite + lo que se busca (requisitos, costo) + nuestra oferta."""
    sigla = det.get("ac") or f["i"]
    nombre = f["n"]
    sufijo = ": requisitos y costo"
    corto = _recortar_nombre(nombre, 70 - len(sufijo))
    if nombre in _dir_nombres_que_chocan(70 - len(sufijo)):
        corto = nombre   # recortado quedaría igual al de otro trámite; con el nombre completo cada título es único
    base = f"{corto}{sufijo}"
    titulo = f"{base} ({sigla})" if len(base) + len(sigla) + 3 <= 62 else base
    if len(titulo) + 18 <= 68:
        titulo += " | TramitaFácil RD"
    costo = _dir_costo_corto(f).lower()
    canales = _lista_es(_dir_canales(f))
    cierre = "¿Lo hacemos por ti? Consúltanos por WhatsApp, "
    variantes = (
        f"{nombre} ({sigla}): costo oficial {costo}" + (f", se hace {canales}" if canales else "") + f". Requisitos y dónde solicitarlo. {cierre}atendemos todos los días.",
        f"{nombre}: costo oficial {costo}, requisitos y dónde se hace. {cierre}atendemos todos los días.",
        f"{nombre}: costo {costo}, requisitos y dónde se hace. {cierre}todos los días.",
        f"{nombre}: requisitos y costo. {cierre}todos los días.")
    resto = f": requisitos y costo. {cierre}todos los días."
    recortado = _recortar_nombre(nombre, 160 - len(resto))
    if recortado != nombre and nombre in _dir_nombres_que_chocan(160 - len(resto)):
        recortado = nombre
    desc = next((v for v in variantes if len(v) <= 160), f"{recortado}{resto}")
    return titulo, desc


def _dir_faq(f: dict, det: dict, hon_total: str, hon_base: str) -> list:
    """Cuatro preguntas con respuesta propia de cada trámite (las mismas que se leen en la página)."""
    n = f["n"]
    sigla = det.get("ac") or f["i"]
    tarifas = det.get("t", []) if f.get("min") is not None else []
    r1 = f"Costo oficial de «{n}», según el portal del Estado: {_dir_costo_oracion(f)}"
    if tarifas and not (f.get("min") == f.get("max") and len(tarifas) == 1):
        r1 += " Tarifas publicadas: " + "; ".join(f"{t[0]} ({_dop(t[1])})" for t in tarifas[:4]) + "."
    r1 += (f" Si quieres que lo hagamos nosotros, nuestro honorario es {hon_base} + ITBIS ({hon_total} en total)."
           if hon_total else " El costo de nuestro servicio, si quieres que lo hagamos nosotros, te lo confirmamos por WhatsApp antes de empezar.")
    canales = _lista_es(_dir_canales(f))
    r2 = f"Lo gestiona {det.get('in') or sigla}" + (f" y se hace {canales}." if canales else ".")
    if f.get("p") or f.get("t"):
        r2 += " " + " ".join(x for x in (
            f"Oficina: {det['di']}." if det.get("di") else "",
            f"Teléfono: {_dir_tel(det['te'])}." if det.get("te") else "") if x)
    r2 += " Los datos salen del portal del Estado y pueden cambiar: confírmalos con la institución."
    reqs = _dir_requisitos(det)
    if reqs:
        r3 = (f"El portal del Estado publica {len(reqs)} requisito{'s' if len(reqs) != 1 else ''} para «{n}» (los ves completos en esta página). "
              f"Por ejemplo: {reqs[0].rstrip('.')}. Antes de empezar, confirma en la institución si piden algo más en tu caso.")
    else:
        r3 = (f"El portal del Estado no publica una lista de requisitos para «{n}». Pregunta en {sigla} qué piden en tu caso o "
              "consúltanos por WhatsApp y te ayudamos a averiguarlo.")
    r4 = (f"Sí, si lo prefieres. Consúltanos por WhatsApp sobre «{n}»: te decimos si lo gestionamos, qué documentos hacen falta y cuánto "
          "cuesta nuestro servicio, antes de empezar. Atendemos todos los días. Somos gestores independientes y no somos parte del Estado.")
    return [(f"¿Cuánto cuesta «{n}»?", r1), (f"¿Dónde y cómo se solicita «{n}»?", r2),
            (f"¿Qué necesito para «{n}»?", r3), (f"¿Pueden hacer «{n}» por mí?", r4)]


def _dir_tel(t: str) -> str:
    return f"{t[:3]}-{t[3:6]}-{t[6:]}" if len(t) == 10 else t


def _directorio_ficha(slug: str):
    """Página /directorio/<trámite>. None si el trámite no existe."""
    idx = _directorio_indice()
    f = idx["slug"].get(slug)
    if not f:
        return None
    det = _directorio_detalle().get(slug, {})
    datos = _directorio_datos()
    cat = catalogo_publico()
    cfg = cat["config"]
    sitio = cfg.get("sitio", "").rstrip("/")
    ruta = f"/directorio/{slug}"
    url = sitio + ruta
    monto, itbis = int(cfg.get("honorario_en_linea", 0) or 0), cfg.get("itbis", 0)
    fijo = slug in _directorio_honorario() and f.get("max") == 0
    hon_base = _dop(monto) if fijo else ""
    hon_total = _dop(monto + round(monto * itbis)) if fijo else ""
    nombre, sigla = f["n"], det.get("ac") or f["i"]
    institucion = det.get("in") or sigla
    canales = _dir_canales(f)
    titulo, desc = _dir_titulo_ficha(f, det)
    wa_txt = (f"Quiero que ustedes hagan este trámite del Estado por mí: {nombre} ({sigla}). Vi que su honorario es {hon_base} + ITBIS. ¿Qué necesitan para empezar?"
              if fijo else f"Quisiera consultar este trámite del Estado: {nombre} ({sigla}). ¿Pueden gestionarlo y cuánto cuesta su servicio?")
    wa_attrs = (f'data-wa data-n="{_atr(nombre)}" data-i="{_atr(sigla)}"' + (f' data-hon="{_atr(hon_base)}"' if fijo else "") +
                f' href="{_atr(_dir_wa_url(cfg, wa_txt))}" target="_blank" rel="noopener"')

    def boton_wa(clase: str = "dir-btn-wa") -> str:
        return (f'<a class="{clase}" {wa_attrs}><i class="fa-brands fa-whatsapp" aria-hidden="true"></i> '
                f'<span data-i18n="dir.consultar">Consultar por WhatsApp</span></a>')

    pills = "".join(f'<em class="dir-c" data-i18n="dir.c.{c}">{n}</em>' for c, n in (("w", "En línea"), ("t", "Teléfono"), ("p", "Presencial")) if f.get(c))
    gratis_en_linea = f.get("max") == 0 and f.get("w")
    diy = '<em class="dir-diy" data-i18n="dir.diy">Puedes hacerlo tú mismo en línea</em>' if gratis_en_linea else ""

    # --- datos rápidos
    costo_html = f'<b>{_atr(_dir_costo_corto(f))}</b>'
    if fijo:
        costo_html += (f'<small class="dt-nos"><span data-i18n="dir.nos">Con nosotros</span>: <b>{hon_total}</b> '
                       f'<span class="dt-nos-d">({hon_base} <span data-i18n="dir.nos.mas">+ ITBIS</span>)</span></small>')
    rapidos = (
        f'<div class="dt-q"><small data-i18n="dir.costo">Costo oficial</small>{costo_html}</div>'
        f'<div class="dt-q"><small data-i18n="dt.q.donde">Se hace</small><b>{_atr(_lista_es([c.capitalize() if i == 0 else c for i, c in enumerate(canales)]) or "Consulta la institución")}</b></div>'
        f'<div class="dt-q"><small data-i18n="dt.q.inst">Institución</small><b>{_atr(sigla)}</b></div>'
        f'<div class="dt-q dt-q-wa"><small data-i18n="dt.q.atencion">Nuestra atención</small><b data-i18n="dt.q.dias">Todos los días</b></div>')

    # --- qué es
    partes = [f"«{_atr(nombre)}» es un trámite del sector {_atr(f['s'])} que gestiona {_atr(institucion)}."]
    if canales:
        partes.append(f"Según el portal del Estado, se hace {_atr(_lista_es(canales))}.")
    obj = _dir_objetivo(det)
    if obj:
        partes.append("Está dirigido a: " + _atr(_lista_es(obj)) + ".")
    tipo = _dir_tipo_frase(det)
    if tipo:
        partes.append(_atr(tipo))
    if f.get("w"):
        exterior = ("Como se puede iniciar en línea, puedes empezarlo desde donde estés, incluso fuera del país. "
                    "Si prefieres no hacerlo tú mismo, consúltanos por WhatsApp y te decimos si lo gestionamos por ti.")
    else:
        medio = _lista_es([c for c in canales]) or "con la institución"
        exterior = (f"Este trámite se hace {_atr(medio)}. Si vives en el exterior, consúltanos por WhatsApp: te decimos si podemos "
                    "gestionarlo por ti y qué necesitarías enviarnos.")
    que_es = f'<p>{" ".join(partes)}</p><p class="dt-ext"><i class="fa-solid fa-earth-americas" aria-hidden="true"></i> {exterior}</p>'

    # --- requisitos
    reqs = _dir_requisitos(det)
    if reqs:
        bloque_req = '<ul class="dt-lista">' + "".join(f"<li>{_atr(r)}</li>" for r in reqs) + "</ul>"
        nota_req = '<p class="dt-nota" data-i18n="dt.req.nota">Lista publicada por la institución en el portal del Estado. Pueden pedirte algo más según tu caso: confírmalo antes de empezar.</p>'
    else:
        bloque_req = (f'<p>El portal del Estado no publica una lista de requisitos para este trámite. Pregunta en {_atr(sigla)} qué piden en tu caso, '
                      f'o consúltanos por WhatsApp y te ayudamos a averiguarlo.</p>')
        nota_req = ""

    # --- costo
    tarifas = det.get("t", []) if f.get("min") is not None else []
    filas = "".join(f"<li><span>{_atr(t[0])}</span><b>{_dop(t[1])}</b></li>" for t in tarifas)
    bloque_costo = f'<p>Costo oficial de «{_atr(nombre)}», según el portal del Estado: {_atr(_dir_costo_oracion(f))}</p>'
    if filas and not (f.get("min") == f.get("max") and len(tarifas) == 1):
        bloque_costo += f'<ul class="dt-tarifas">{filas}</ul>'
    if det.get("p"):
        bloque_costo += f'<p class="dt-nota"><span data-i18n="dt.pago">Formas de pago publicadas</span>: {_atr(_lista_es([p.lower() for p in det["p"]]))}.</p>'
    if fijo:
        bloque_costo += (f'<p class="dt-nos-caja"><span data-i18n="dt.nuestro.hon">Si quieres que lo hagamos nosotros</span>: '
                         f'<b>{hon_total}</b> ({hon_base} <span data-i18n="dir.nos.mas">+ ITBIS</span>).</p>')

    # --- dónde y cómo
    filas_d = []
    if det.get("in"):
        filas_d.append(f'<li><i class="fa-solid fa-building-columns" aria-hidden="true"></i><span>{_atr(det["in"])}</span></li>')
    if det.get("di"):
        filas_d.append(f'<li><i class="fa-solid fa-location-dot" aria-hidden="true"></i><span>{_atr(det["di"])}</span></li>')
    if det.get("te"):
        tel = det["te"]
        filas_d.append(f'<li><i class="fa-solid fa-phone" aria-hidden="true"></i><a href="tel:+1{_atr(tel)}">{_atr(_dir_tel(tel))}</a></li>' if len(tel) == 10
                       else f'<li><i class="fa-solid fa-phone" aria-hidden="true"></i><span>{_atr(tel)}</span></li>')
    if det.get("we"):
        filas_d.append(f'<li><i class="fa-solid fa-globe" aria-hidden="true"></i><a href="https://{_atr(det["we"])}" target="_blank" rel="noopener nofollow">{_atr(det["we"])}</a></li>')
    if det.get("ho"):
        a, b = det["ho"][0]
        filas_d.append(f'<li><i class="fa-regular fa-clock" aria-hidden="true"></i><span><span data-i18n="dt.horario">Horario publicado</span>: {_hora12(a)} – {_hora12(b)}</span></li>')
    enlace_directo = det.get("en", "")
    directo = ""
    if enlace_directo and "gob.do/servicios" not in enlace_directo:
        directo = (f'<a class="dt-enlace" href="{_atr(enlace_directo)}" target="_blank" rel="noopener nofollow"><i class="fa-solid fa-arrow-up-right-from-square" aria-hidden="true"></i> '
                   f'<span data-i18n="dt.directo">Ir al servicio de la institución</span></a>')
    bloque_donde = (f'<ul class="dt-datos">{"".join(filas_d)}</ul>' if filas_d else "") + (
        f'<div class="dt-enlaces"><a class="dt-enlace" href="https://www.gob.do/servicios/{_atr(slug)}" target="_blank" rel="noopener nofollow">'
        f'<i class="fa-solid fa-arrow-up-right-from-square" aria-hidden="true"></i> <span data-i18n="dir.vergob">Ver en gob.do</span></a>{directo}</div>')

    # --- nuestra oferta
    cta = (f'<section class="dt-cta" id="hacemos"><div class="dt-cta-t"><h2 data-i18n="dt.cta.t">¿Quieres que lo hagamos nosotros?</h2>'
           f'<p data-i18n="dt.cta.d">Consúltanos por WhatsApp. Te decimos si lo gestionamos, qué documentos hacen falta y cuánto cuesta nuestro servicio, antes de empezar.</p>'
           f'<p class="dt-dias"><i class="fa-regular fa-calendar-check" aria-hidden="true"></i> <b data-i18n="dt.cta.dias">Trabajamos todos los días</b></p>'
           + f'</div>{boton_wa()}</section>')

    # --- preguntas
    faq = _dir_faq(f, det, hon_total, hon_base)
    bloque_faq = "".join(f'<details class="dt-faq"><summary>{_atr(q)}</summary><p>{_atr(a)}</p></details>' for q, a in faq)

    # --- relacionados
    rel, vistos = [], {slug}
    for grupo in (idx["inst"].get(f["i"], []), idx["sector"].get(f["s"], [])):
        for g in grupo:
            if g["slug"] not in vistos and len(rel) < 6:
                vistos.add(g["slug"])
                rel.append(g)
    bloque_rel = ('<ul class="dt-rel">' + "".join(
        f'<li><a href="/directorio/{_atr(g["slug"])}"><b>{_atr(g["n"])}</b><span>{_atr(g["i"])} · {_atr(_dir_costo_corto(g))}</span></a></li>' for g in rel) + "</ul>") if rel else ""

    fecha = datos.get("actualizado", "")
    try:
        a_, m_, d_ = (int(x) for x in fecha.split("-"))
        fecha_txt = f"{d_} de {_MESES[m_ - 1]} de {a_}"
    except (ValueError, IndexError):
        fecha_txt = fecha

    main = f"""
    <section class="bg-gradient-to-b from-slate-900 via-domBlue to-slate-900 text-white py-10 md:py-14 relative overflow-hidden">
        <div class="hero-grid absolute inset-0 pointer-events-none"></div>
        <div class="max-w-4xl mx-auto px-4 sm:px-6 relative">
            <nav class="breadcrumb" aria-label="breadcrumb"><a href="/" data-i18n="foot.inicio">Inicio</a><span>›</span><a href="/directorio" data-i18n="nav.directorio">Trámites del Estado</a><span>›</span><span>{_atr(sigla)}</span></nav>
            <h1 class="dt-h1">{_atr(nombre)}</h1>
            <p class="dt-sub">{_atr(institucion)}</p>
            <p class="dt-etiquetas"><abbr class="dir-i">{_atr(sigla)}</abbr>{pills}{diy}</p>
        </div>
    </section>
    <section class="dt-main">
        <div class="max-w-4xl mx-auto px-4 sm:px-6">
            <div class="dt-rapidos">{rapidos}</div>
            <div class="dt-cuerpo">
                <article class="dt-sec"><h2 data-i18n="dt.que">¿Qué es y para quién es?</h2>{que_es}</article>
                <article class="dt-sec" id="requisitos"><h2 data-i18n="dt.req">Requisitos</h2>{bloque_req}{nota_req}</article>
                <article class="dt-sec" id="costo"><h2 data-i18n="dt.cuesta">¿Cuánto cuesta?</h2>{bloque_costo}</article>
                <article class="dt-sec" id="donde"><h2 data-i18n="dt.donde">Dónde y cómo se hace</h2>{bloque_donde}</article>
            </div>
            {cta}
            <section class="dt-sec dt-faqs"><h2 data-i18n="dt.faq">Preguntas frecuentes</h2>{bloque_faq}</section>
            {f'<section class="dt-sec"><h2 data-i18n="dt.rel">Otros trámites que te pueden interesar</h2>{bloque_rel}</section>' if bloque_rel else ""}
            <p class="dt-pie" id="dtFuente" data-fecha="{_atr(fecha)}">Fuente: portal del Estado (gob.do). Información verificada el {_atr(fecha_txt)}.</p>
            <p class="dt-pie" data-i18n="dir.nombres">Los nombres de los trámites se muestran como los publica el Estado, en español.</p>
            <p class="dt-pie" data-i18n="dir.aviso">Somos gestores independientes y no somos parte del Estado. Esta lista se basa en lo publicado en gob.do y puede cambiar: confirma siempre en la fuente oficial. Que un trámite aparezca aquí no significa que lo gestionemos: escríbenos y te lo confirmamos.</p>
        </div>
    </section>"""

    migas = [{"@type": "ListItem", "position": 1, "name": "Inicio", "item": sitio + "/"},
             {"@type": "ListItem", "position": 2, "name": "Trámites del Estado", "item": sitio + "/directorio"},
             {"@type": "ListItem", "position": 3, "name": nombre, "item": url}]
    grafo = [{"@type": "WebPage", "name": titulo, "description": desc, "url": url, "inLanguage": "es-DO",
              "isPartOf": {"@type": "WebSite", "@id": sitio + "/#sitio", "name": "TramitaFácil RD", "url": sitio + "/"},
              **({"dateModified": fecha} if fecha else {})},
             {"@type": "BreadcrumbList", "itemListElement": migas},
             {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}]
    og_titulo = titulo if "TramitaFácil RD" in titulo else f"{titulo} | TramitaFácil RD"
    sector_slug = re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", f.get("s", "")).encode("ascii", "ignore").decode().lower()).strip("-")
    imagen = f"{sitio}/og/sector-{sector_slug}.jpg" if sector_slug in OG_SECTORES else f"{sitio}/assets/img/og-tramitafacil.png"
    etiquetas = f"""
    <link rel="canonical" href="{_atr(url)}">
    <meta property="og:site_name" content="TramitaFácil RD">
    <meta property="og:type" content="website">
    <meta property="og:locale" content="es_DO">
    <meta property="og:url" content="{_atr(url)}">
    <meta property="og:title" content="{_atr(og_titulo)}">
    <meta property="og:description" content="{_atr(desc)}">
    <meta property="og:image" content="{imagen}">
    <meta property="og:image:secure_url" content="{imagen}">
    <meta property="og:image:type" content="image/{"png" if imagen.endswith(".png") else "svg+xml" if imagen.endswith(".svg") else "jpeg"}">
    <meta property="og:image:width" content="1200">
    <meta property="og:image:height" content="630">
    <meta property="og:image:alt" content="{_atr(og_titulo)}">
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:title" content="{_atr(og_titulo)}">
    <meta name="twitter:description" content="{_atr(desc)}">
    <meta name="twitter:image" content="{imagen}">
    <meta name="twitter:image:alt" content="{_atr(og_titulo)}">
    <script type="application/ld+json">{json.dumps({"@context": "https://schema.org", "@graph": grafo}, ensure_ascii=False).replace("</", "<\\/")}</script>"""
    html = _con_pie_de_enlaces(_leer_html("directorio-tramite"))
    html = html.replace("@@TITULO@@", _atr(titulo), 1).replace("@@DESC@@", _atr(desc), 1)
    html = html.replace("</title>", "</title>" + etiquetas, 1).replace("@@MAIN@@", main, 1)
    return Response(html, mimetype="text/html")


_REDES_ICONO = {"facebook": "fa-brands fa-facebook", "tiktok": "fa-brands fa-tiktok", "youtube": "fa-brands fa-youtube",
                "linkedin": "fa-brands fa-linkedin", "x": "fa-brands fa-x-twitter", "threads": "fa-brands fa-threads"}


def _datos_legales_pagina(html: str, cfg: dict) -> str:
    """/datos-legales: RNC, nombre comercial, canales oficiales y enlaces para verificarlos (DGII y ONAPI).
    Todo sale de data/catalogo.json → config (rnc, nombre_comercial, dgii_url, onapi_url, whatsapp, email, instagram, redes)."""
    sitio = cfg.get("sitio", "").rstrip("/")
    wa = cfg.get("whatsapp", "")
    wa_txt = f"+{wa[0]} ({wa[1:4]}) {wa[4:7]}-{wa[7:]}" if len(wa) == 11 else f"+{wa}"
    ig = cfg.get("instagram", "")
    boton = lambda dato: (f'<button type="button" class="lg-copiar" data-copiar="{_atr(dato)}"><i class="fa-regular fa-copy" aria-hidden="true"></i> '
                          f'<span data-i18n="lg.copiar">Copiar</span></button>')
    filas = [f'<li><div><small>Instagram</small><b>@{_atr(ig)}</b></div><a class="lg-ir" href="https://www.instagram.com/{_atr(ig)}/" '
             f'target="_blank" rel="noopener" aria-label="Instagram"><i class="fa-brands fa-instagram" aria-hidden="true"></i></a>{boton("@" + ig)}</li>'] if ig else []
    for nombre, url in (cfg.get("redes") or {}).items():
        if url:
            filas.append(f'<li><div><small>{_atr(nombre.capitalize())}</small><b>{_atr(url.replace("https://", "").rstrip("/"))}</b></div>'
                         f'<a class="lg-ir" href="{_atr(url)}" target="_blank" rel="noopener" aria-label="{_atr(nombre)}">'
                         f'<i class="{_REDES_ICONO.get(nombre.lower(), "fa-solid fa-link")}" aria-hidden="true"></i></a>{boton(url)}</li>')
    wa_link = f"https://api.whatsapp.com/send?phone={wa}&text={quote('Quiero confirmar un dato legal de TramitaFácil RD.')}"
    wa_link2 = f"https://api.whatsapp.com/send?phone={wa}&text={quote('Quiero consultar un servicio para mi caso o mi empresa.')}"
    cambios = {"@@NOMBRE@@": cfg.get("nombre_comercial", "Tramita Fácil RD"), "@@RNC@@": cfg.get("rnc", ""), "@@WALINK2@@": wa_link2,
               "@@DGII@@": cfg.get("dgii_url", ""), "@@ONAPI@@": cfg.get("onapi_url", ""), "@@WA@@": wa_txt, "@@WALINK@@": wa_link,
               "@@EMAIL@@": cfg.get("email", ""), "@@SITIO@@": sitio + "/", "@@SITIO_TXT@@": sitio.replace("https://", ""),
               "@@REDES@@": "".join(filas)}
    for marca, valor in cambios.items():
        html = html.replace(marca, valor if marca == "@@REDES@@" else _atr(valor))
    return html


def _imagen_servicio(serv: dict | None, sitio: str) -> str:
    """Tarjeta del trámite para compartir: foto alusiva a su familia de trámite con su
    nombre (og_tramites.py); si no tiene, su foto y, en último caso, la imagen de marca."""
    if serv and serv.get("slug") in {**OG_TRAMITES, **OG_COMPRA_VUELOS, **OG_RESERVA_MALETAS, **OG_OCEANOS_AZULES}:
        return f'{sitio}/og/servicio-{serv["slug"]}.jpg'
    if serv and serv.get("slug") and (BASE_DIR / "assets" / "img" / "servicios" / f'{serv["slug"]}.jpg').exists():
        return f'{sitio}/assets/img/servicios/{serv["slug"]}.jpg'
    return f"{sitio}/assets/img/og-tramitafacil.png"


def _vista_previa(url: str, titulo: str, desc: str, imagen: str, alt: str) -> str:
    """Etiquetas Open Graph (lo que lee WhatsApp, Facebook e Instagram al pegar un enlace)."""
    return f"""
    <meta property="og:site_name" content="TramitaFácil RD">
    <meta property="og:type" content="website">
    <meta property="og:locale" content="es_DO">
    <meta property="og:url" content="{_atr(url)}">
    <meta property="og:title" content="{_atr(titulo)}">
    <meta property="og:description" content="{_atr(desc)}">
    <meta property="og:image" content="{_atr(imagen)}">
    <meta property="og:image:secure_url" content="{_atr(imagen)}">
    <meta property="og:image:type" content="image/{"png" if imagen.endswith(".png") else "svg+xml" if imagen.endswith(".svg") else "jpeg"}">
    <meta property="og:image:width" content="1200">
    <meta property="og:image:height" content="630">
    <meta property="og:image:alt" content="{_atr(alt)}">
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:title" content="{_atr(titulo)}">
    <meta name="twitter:description" content="{_atr(desc)}">
    <meta name="twitter:image" content="{_atr(imagen)}">
    <meta name="twitter:image:alt" content="{_atr(alt)}">"""


# Tarjeta de vista previa propia por página (og_imagenes.py): al pegar el enlace en WhatsApp
# se ve de qué trata esa página, no la imagen genérica. Servicios y guías ya traen su foto.
OG_PAGINAS = {
    "servicios": "servicios", "casos": "casos", "nosotros": "nosotros", "preguntas": "preguntas",
    "guias": "guias", "diaspora": "diaspora", "instituciones": "instituciones",
    "directorio": "directorio", "calculadora": "calculadora", "rastreo": "rastreo",
    "datos-legales": "datos-legales",
    "acta-de-nacimiento-dominicana-desde-espana": "acta-espana",
    "acta-de-nacimiento-dominicana-desde-estados-unidos": "acta-estados-unidos",
    "apostilla-documentos-dominicanos-desde-espana": "apostilla-espana",
    "apostilla-documentos-dominicanos-desde-estados-unidos": "apostilla-estados-unidos",
    "poder-notarial-dominicano-desde-el-exterior": "poder-exterior",
    "en-dominican-birth-certificate": "en-birth-certificate",
    "en-dominican-documents-apostille": "en-apostille",
    "en-dominican-power-of-attorney": "en-power-of-attorney",
}


@app.get("/og/<slug>.jpg")
def og_imagen(slug: str):
    """Sirve la tarjeta Open Graph 1200x630 de una página (JPEG guardado en og_imagenes.py)."""
    datos = OG_IMAGENES.get(slug)
    if not datos and slug.startswith("servicio-"):
        datos = OG_TRAMITES.get(slug[len("servicio-"):]) or OG_COMPRA_VUELOS.get(slug[len("servicio-"):]) or OG_RESERVA_MALETAS.get(slug[len("servicio-"):]) or OG_OCEANOS_AZULES.get(slug[len("servicio-"):])
    if not datos and slug.startswith("sector-"):
        datos = OG_SECTORES.get(slug[len("sector-"):])
    if not datos and slug.startswith("guia-"):
        datos = OG_GUIAS.get(slug[len("guia-"):]) or OG_OCEANOS_AZULES.get(slug[len("guia-"):])
    if not datos:
        datos = OG_EXTRA.get(slug)
    if not datos:
        abort(404)
    return Response(base64.b64decode(datos), mimetype="image/jpeg",
                    headers={"Cache-Control": "public, max-age=604800, immutable"})


def pagina(nombre: str, sid: str = ""):
    """Sirve una página pública con canonical y Open Graph ya puestos (sin esperar al JavaScript)."""
    html = _leer_html(nombre)
    if not (nombre == "abogados" and _en_sitio_abogados(catalogo()["config"])):   # el site aparte no lleva el pie del principal
        html = _con_pie_de_enlaces(html, nombre)
    if nombre not in SEO_PAGINAS:
        return Response(html, mimetype="text/html")
    cat = catalogo_publico()
    sitio = cat["config"].get("sitio", "").rstrip("/")
    ruta = LANDINGS[nombre][0] if nombre in LANDINGS else "/" if nombre == "index" else (
        "/diaspora/" + nombre[len("diaspora-"):] if nombre.startswith("diaspora-")
        else "/guias/" + nombre[len("guia-"):] if nombre.startswith("guia-") else f"/{nombre}")
    principal = sitio
    aparte = nombre == "abogados" and _en_sitio_abogados(cat["config"])   # el site aparte: abogados.tramitafacilrd.com
    if aparte:
        sitio, ruta = "https://" + _host_abogados(cat["config"]), "/"
    titulo = re.search(r"<title>(.*?)</title>", html, re.S).group(1).strip()
    m = re.search(r'<meta name="description" content="([^"]*)"', html)
    desc = m.group(1) if m else ""
    serv = None
    if nombre == "servicio":
        sid = sid or request.args.get("id", "")
        serv = cat["servicios"].get(sid)
        if serv:
            ruta = ruta_servicio(sid, serv)
            # título pensado para Google (data/catalogo.json → "seo_titulo"); si falta, el nombre del servicio
            titulo = serv.get("seo_titulo") or serv["title"]
            # texto pensado para Google (data/catalogo.json → "seo"); si falta, la descripción del servicio
            desc = " ".join((serv.get("seo") or serv.get("desc", "")).split())[:300]
            html = re.sub(r"<title>.*?</title>", f"<title>{_atr(titulo)}</title>", html, count=1, flags=re.S)
            html = re.sub(r'<meta name="description" content="[^"]*"', f'<meta name="description" content="{_atr(desc)}"', html, count=1)
            # El contenido del trámite, escrito en el HTML: Google ya no depende de que corra el JavaScript
            html = _rellenar(html, "sTitle", _atr(serv["title"]))
            html = _rellenar(html, "sDesc", _atr(serv.get("desc", "")))
            html = _rellenar(html, "bcCat", _atr((cat["categorias"].get(serv["category"], {}) or {}).get("label", "")))
            html = _rellenar(html, "sExtra", _bloque_servicio(serv, sid, cat))
            html = _rellenar(html, "sFaq", _bloque_servicio(serv, sid, cat, "faq"))
            # las instituciones, escritas en el HTML (el JavaScript pinta los mismos botones al cargar)
            html = _rellenar(html, "sInstHero", "".join(
                f'<a href="/instituciones#{_atr(i)}" class="inst-chip-dark">{_atr(x.get("sigla", ""))} · {_atr(x.get("nombre", ""))}</a>'
                for i, x in ((i, cat["instituciones"][i]) for i in serv.get("inst", []) if i in cat.get("instituciones", {}))))
            guias = _bloque_guias(sid, serv)
            if guias:   # la tarjeta sale oculta en la plantilla; solo se muestra si este trámite tiene guías (o el aviso de abogados)
                html = _rellenar(html, "sGuias", guias).replace('id="sGuias" class="mt-6" hidden>', 'id="sGuias" class="mt-6">', 1)
            html = _rellenar(html, "catGrid", _enlaces_otros_servicios(sid, cat))
            # El precio y el bloque que corresponde ya vienen en el HTML (el JavaScript hace lo mismo al cargar)
            por_wa = bool(serv.get("por_whatsapp"))
            if not por_wa:
                desde = _dop(calculos.precio(serv, cat["config"])["final"])
                html = _rellenar(html, "sDesde", desde)
                html = _rellenar(html, "sDesde2", desde)
            for elemento, visible in (("sDesdeHero", not por_wa), ("sCtaNormal", not por_wa),
                                      ("sPrecioWa", por_wa), ("sCtaWa", por_wa)):
                html = _visibilidad(html, elemento, visible)
            html = html.replace("</title>", "</title>" + _datos_servicio(serv, sid, cat, sitio), 1)
        else:
            ruta = "/servicios"   # sin servicio válido: la dirección oficial es el catálogo
    # Contenido escrito en el HTML (no solo pintado por JavaScript): lo leen Bing y Google aunque no ejecuten el script
    if nombre == "servicios":
        html = _rellenar(html, "catGrid", _catalogo_estatico(cat))
    if nombre == "guias":
        chips_guias, tarjetas_guias = _catalogo_guias(cat)
        html = _rellenar(html, "catChips", chips_guias)
        html = _rellenar(html, "catGrid", tarjetas_guias)
    elif nombre in ("planes", "para-tu-familia", "aliados"):
        html = _pagina_planes(nombre, html, cat)
    elif nombre == "preguntas":
        html = _rellenar(html, "faqContainer", _preguntas_estaticas(cat))
    elif nombre == "instituciones":
        html = _rellenar(html, "iGrid", _instituciones_estaticas(cat))
    elif nombre == "directorio":
        html = _directorio_pagina(html)
    elif nombre in ("datos-legales", "nosotros"):   # RNC, nombre y enlaces de la DGII y la ONAPI
        html = _datos_legales_pagina(html, cat["config"])
    elif nombre == "abogados":
        html = _abogados_pagina(html, cat, principal if aparte else "")
    url = sitio + ruta
    imagen = f"{sitio}/assets/img/og-abogados.png" if nombre == "abogados" else f"{sitio}/assets/img/og-tramitafacil.png"
    tarjeta = OG_PAGINAS.get(nombre) or (nombre if nombre.startswith("diaspora-") else None)
    if tarjeta in OG_IMAGENES:
        imagen = f"{sitio}/og/{tarjeta}.jpg"
    if nombre == "servicio" and serv:
        imagen = _imagen_servicio(serv, sitio)
    if nombre in OG_EXTRA:
        imagen = f"{sitio}/og/{nombre}.jpg"
    if nombre.startswith("guia-") and nombre[len("guia-"):] in {**OG_GUIAS, **OG_OCEANOS_AZULES}:
        # tarjeta propia 1200x630 de la guía (og_guias.py): las nuevas no tienen .jpg en assets
        imagen = f'{sitio}/og/guia-{nombre[len("guia-"):]}.jpg'
    elif nombre.startswith("guia-") and (BASE_DIR / "assets" / "img" / "guias" / f'{nombre[len("guia-"):]}.jpg').exists():
        imagen = f'{sitio}/assets/img/guias/{nombre[len("guia-"):]}.jpg'
    elif nombre.startswith("guia-") and (BASE_DIR / "assets" / "img" / "guias" / f'{nombre[len("guia-"):]}.svg').exists():
        imagen = f'{sitio}/assets/img/guias/{nombre[len("guia-"):]}.svg'
    # Al compartir el enlace (WhatsApp, Facebook) sí se ve la marca, aunque el título de Google no la lleve
    og_titulo = titulo if "TramitaFácil RD" in titulo else f"{titulo} | TramitaFácil RD"
    etiquetas = f"""
    <link rel="canonical" href="{_atr(url)}">
    <meta property="og:site_name" content="TramitaFácil RD">
    <meta property="og:type" content="website">
    <meta property="og:locale" content="es_DO">
    <meta property="og:url" content="{_atr(url)}">
    <meta property="og:title" content="{_atr(og_titulo)}">
    <meta property="og:description" content="{_atr(desc)}">
    <meta property="og:image" content="{imagen}">
    <meta property="og:image:secure_url" content="{imagen}">
    <meta property="og:image:type" content="image/{"png" if imagen.endswith(".png") else "svg+xml" if imagen.endswith(".svg") else "jpeg"}">
    <meta property="og:image:width" content="1200">
    <meta property="og:image:height" content="630">
    <meta property="og:image:alt" content="{_atr(og_titulo)}">
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:title" content="{_atr(og_titulo)}">
    <meta name="twitter:description" content="{_atr(desc)}">
    <meta name="twitter:image" content="{imagen}">
    <meta name="twitter:image:alt" content="{_atr(og_titulo)}">"""
    if nombre in LANDINGS:
        # hreflang ES/EN: Google sirve cada versión a quien busca en ese idioma
        for lang, alt in LANDINGS[nombre][2].items():
            etiquetas += f'\n    <link rel="alternate" hreflang="{lang}" href="{sitio}{alt}">'
        etiquetas += f'\n    <link rel="alternate" hreflang="x-default" href="{sitio}{LANDINGS[nombre][2].get("es", ruta)}">'
        if LANDINGS[nombre][1] == "en":
            etiquetas = etiquetas.replace('property="og:locale" content="es_DO"',
                                          'property="og:locale" content="en_US"')
    if nombre.startswith("guia-"):
        html = _rellenar(html, "gServicios", _servicios_guia(nombre[len("guia-"):], cat))
        html = _rellenar(html, "gOferta", _oferta_guia(nombre[len("guia-"):], cat))
        html = html.replace("</title>", "</title>" + _datos_guia(nombre[len("guia-"):], titulo, desc, url, sitio, html, imagen), 1)
    if aparte:
        # El site aparte es una portada propia: su WebSite, su página y la empresa de siempre como editora (sin migas de pan)
        grafo_ab = [{"@type": "WebSite", "@id": sitio + "/#sitio", "name": "TramitaFácil RD · Abogados", "url": sitio + "/",
                     "inLanguage": "es-DO", "publisher": {"@id": principal + "/#organizacion"}},
                    {"@type": "WebPage", "name": titulo, "description": desc, "url": url, "inLanguage": "es-DO",
                     "isPartOf": {"@id": sitio + "/#sitio"}}]
        etiquetas += '\n    <script type="application/ld+json">' + json.dumps(
            {"@context": "https://schema.org", "@graph": grafo_ab}, ensure_ascii=False).replace("</", "<\\/") + "</script>"
    elif nombre in PAGINAS_CON_MIGAS:
        # Para Google: migas de pan (Inicio › Diáspora › Nueva York) escritas en el HTML
        nombre_pag = re.sub(r"\s*[:·|\u2013\u2014-].*$", "", titulo).strip() or titulo
        migas = [{"@type": "ListItem", "position": 1, "name": "Inicio", "item": sitio + "/"}]
        if ruta.startswith("/diaspora/"):
            migas.append({"@type": "ListItem", "position": 2, "name": "Diáspora", "item": sitio + "/diaspora"})
        migas.append({"@type": "ListItem", "position": len(migas) + 1, "name": nombre_pag, "item": url})
        pagina_ld = {"@type": "AboutPage" if nombre == "nosotros" else "WebPage", "name": titulo, "description": desc,
                     "url": url, "inLanguage": "en" if LANDINGS.get(nombre, ("", "es"))[1] == "en" else "es-DO",
                     "isPartOf": {"@type": "WebSite", "@id": sitio + "/#sitio", "name": "TramitaFácil RD", "url": sitio + "/"}}
        grafo_pag = [pagina_ld, {"@type": "BreadcrumbList", "itemListElement": migas}]
        if nombre in ("nosotros", "datos-legales"):   # las páginas sobre la empresa: aquí va su ficha completa (con el RNC)
            pagina_ld["about"] = {"@id": sitio + "/#organizacion"}
            grafo_pag.append(_org_completa(cat["config"], sitio))
        if nombre in LANDINGS or nombre in ("abogados", "planes", "para-tu-familia"):   # las preguntas escritas en la página, también para Google
            preguntas = re.findall(r'<details class="serv-faq"><summary[^>]*>(.*?)</summary><p[^>]*>(.*?)</p></details>', html, re.S)
            if preguntas:
                limpio = lambda x: html_lib.unescape(re.sub(r"<[^>]+>", "", x)).strip()
                grafo_pag.append({"@type": "FAQPage", "mainEntity": [
                    {"@type": "Question", "name": limpio(q),
                     "acceptedAnswer": {"@type": "Answer", "text": limpio(r)}} for q, r in preguntas]})
        if nombre == "preguntas" and cat.get("faq"):   # las mismas preguntas que se ven escritas en la página
            grafo_pag.append({"@type": "FAQPage", "mainEntity": [
                {"@type": "Question", "name": f["q"], "acceptedAnswer": {"@type": "Answer", "text": f["a"]}}
                for f in cat["faq"]]})
        datos_pag = {"@context": "https://schema.org", "@graph": grafo_pag}
        etiquetas += '\n    <script type="application/ld+json">' + json.dumps(datos_pag, ensure_ascii=False).replace("</", "<\\/") + "</script>"
    if nombre == "index":
        # Para Google: nombre del sitio y logo de la empresa (no depende del JavaScript)
        org = {"@context": "https://schema.org", "@graph": [
            {"@type": "WebSite", "@id": sitio + "/#sitio", "name": "TramitaFácil RD", "alternateName": "TramitaFacilRD",
             "url": sitio + "/", "inLanguage": "es-DO", "publisher": {"@id": sitio + "/#organizacion"}},
            _org_completa(cat["config"], sitio)]}
        etiquetas += '\n    <script type="application/ld+json">' + json.dumps(org, ensure_ascii=False).replace("</", "<\\/") + "</script>"
    html = html.replace("</title>", "</title>" + etiquetas, 1)
    return Response(html, mimetype="text/html")


# Páginas públicas que llevan migas de pan y WebPage (las fichas y las guías ya tienen sus propios datos)
PAGINAS_CON_MIGAS = set(LANDINGS) | {"calculadora", "casos", "diaspora", "directorio", "diaspora-nueva-york", "diaspora-madrid", "diaspora-miami",
                     "diaspora-boston", "diaspora-barcelona", "guias", "instituciones", "nosotros", "preguntas",
                     "privacidad", "rastreo", "servicios", "terminos", "datos-legales", "abogados", "planes", "para-tu-familia", "aliados"}


@app.before_request
def sin_barra_final():
    """/servicios/ → /servicios (una sola dirección por página: Google no la toma como duplicada ni como 404)."""
    ruta = request.path
    if request.method == "GET" and len(ruta) > 1 and ruta.endswith("/") and not ruta.startswith(("/api/", "/admin")):
        destino = ruta.rstrip("/") or "/"
        return redirect(destino + ("?" + request.query_string.decode() if request.query_string else ""), 301)
    return None


@app.before_request
def sin_www():
    """www.tramitafacilrd.com → tramitafacilrd.com (una sola dirección para Google)."""
    host = (request.host or "").lower()
    if host.startswith("www."):
        destino = "https://" + host[4:] + request.full_path.rstrip("?")
        return redirect(destino, 301)
    return None


@app.get("/")
def inicio():
    resp = pagina("index")
    ids = [x.strip() for x in request.args.get("cesta", "").split(",") if x.strip()]
    if ids and resp.status_code == 200:
        # Enlace de cotización con varios trámites: la vista previa muestra el primero y los nombra
        cat = catalogo_publico()
        sitio = cat["config"].get("sitio", "").rstrip("/")
        servs = [cat["servicios"][k] for k in dict.fromkeys(ids) if k in cat["servicios"]]
        if servs:
            nombres = [x["title"] for x in servs]
            titulo = " + ".join(nombres) if len(nombres) <= 3 else f"{len(nombres)} trámites en RD"
            html = resp.get_data(as_text=True)
            for patron, valor in (('og:title', f"{titulo}: tu cotización | TramitaFácil RD"),
                                  ('og:image:alt', f"{titulo} · TramitaFácil RD")):
                html = re.sub(rf'(<meta property="{patron}" content=")[^"]*(")', lambda m: m.group(1) + _atr(valor) + m.group(2), html, count=1)
            img = _imagen_servicio(servs[0], sitio)
            html = re.sub(r'(<meta property="og:image" content=")[^"]*(")', lambda m: m.group(1) + img + m.group(2), html, count=1)
            html = re.sub(r'(<meta name="twitter:image" content=")[^"]*(")', lambda m: m.group(1) + img + m.group(2), html, count=1)
            resp.set_data(html)
    return resp


CIUDADES = ("nueva-york", "madrid", "miami", "boston", "barcelona")


@app.get("/guias/<slug>")
def guia(slug: str):
    """Una guía: /guias/pasaporte-dominicano."""
    if slug not in GUIAS:
        return redirect("/guias", 301)
    return pagina(f"guia-{slug}")


@app.get("/diaspora/<ciudad>")
def pagina_ciudad(ciudad: str):
    """Trámites desde una ciudad con mucha diáspora: /diaspora/nueva-york."""
    if ciudad not in CIUDADES:
        return redirect("/diaspora", 301)
    return pagina(f"diaspora-{ciudad}")


@app.get("/en/<slug>")
def pagina_en(slug: str):
    """Páginas en inglés indexables: /en/dominican-birth-certificate (no solo el selector de idioma)."""
    for nombre, (ruta, lang, _alt) in LANDINGS.items():
        if lang == "en" and ruta == f"/en/{slug}":
            return pagina(nombre)
    return redirect("/servicios", 301)


@app.get("/servicios/<slug>")
def pagina_servicio(slug: str):
    """Dirección oficial del trámite, con palabras: /servicios/apostilla-de-documentos."""
    for sid, serv in catalogo_publico()["servicios"].items():
        if serv.get("slug") == slug:
            return pagina("servicio", sid)
    # oculto desde el panel: desvío temporal (302) para que Google no lo dé por eliminado si vuelve a mostrarse
    if any(s.get("slug") == slug for s in catalogo_base()["servicios"].values()):
        return redirect("/servicios", 302)
    return redirect("/servicios", 301)


# Direcciones viejas que Google todavía conoce y hoy dan 404 (Search Console, 2026-12-27):
# se desvían de forma permanente a la página actual equivalente, sin crear páginas nuevas.
# Solo se aplican cuando la dirección no es una página viva: una ficha real del directorio
# o una página del catálogo siempre gana y nunca queda tapada por una redirección.
DIRECTORIO_LEGACY = {
    "abogados": "/abogados",
    "firmas": "/abogados",
    "bufetes": "/abogados",
    "notarios": "/poder-notarial-dominicano-desde-el-exterior",
    "notarias": "/poder-notarial-dominicano-desde-el-exterior",
}
LANDINGS_LEGACY = {
    "apostillar-documentos-dominicanos-desde-usa": "/apostilla-documentos-dominicanos-desde-estados-unidos",
    "apostillar-documentos-dominicanos-desde-eeuu": "/apostilla-documentos-dominicanos-desde-estados-unidos",
    "apostilla-documentos-dominicanos-desde-usa": "/apostilla-documentos-dominicanos-desde-estados-unidos",
    "apostilla-documentos-dominicanos-desde-eeuu": "/apostilla-documentos-dominicanos-desde-estados-unidos",
    "apostillar-documentos-dominicanos-desde-espana": "/apostilla-documentos-dominicanos-desde-espana",
    "acta-nacimiento-dominicana-desde-usa": "/acta-de-nacimiento-dominicana-desde-estados-unidos",
    "acta-nacimiento-dominicana-desde-eeuu": "/acta-de-nacimiento-dominicana-desde-estados-unidos",
    "acta-de-nacimiento-dominicana-desde-usa": "/acta-de-nacimiento-dominicana-desde-estados-unidos",
    "acta-de-nacimiento-dominicana-desde-eeuu": "/acta-de-nacimiento-dominicana-desde-estados-unidos",
    "acta-nacimiento-dominicana-desde-espana": "/acta-de-nacimiento-dominicana-desde-espana",
}


@app.get("/directorio/<slug>")
def pagina_directorio_tramite(slug: str):
    """Ficha informativa de un trámite del Estado: /directorio/solicitud-de-contrato-de-agua-potable-y-alcantarillado."""
    resp = _directorio_ficha(slug)
    if resp is None:
        propia = _directorio_enlaces().get(slug)   # un trámite que ya ofrecemos: va a nuestra página, no a una ficha del Estado
        if propia:
            return redirect(propia, 301)
        if slug in DIRECTORIO_LEGACY:   # categorías viejas del directorio: /directorio/abogados → /abogados
            return redirect(_con_busqueda(DIRECTORIO_LEGACY[slug]), 301)
        abort(404)
    return resp


@app.get("/directorio/<categoria>/<path:resto>")
def pagina_directorio_legacy(categoria: str, resto: str):
    """Categorías viejas con subruta: /directorio/abogados/santo-domingo → /abogados."""
    if categoria in DIRECTORIO_LEGACY:
        return redirect(_con_busqueda(DIRECTORIO_LEGACY[categoria]), 301)
    abort(404)


@app.get("/abogados/<path:resto>")
def pagina_abogados_legacy(resto: str):
    """Abogados por ciudad de la estructura vieja: /abogados/la-romana/… → /abogados (la única página actual).
    En el subdominio abogados.tramitafacilrd.com no se llega aquí: sitio_abogados() responde 404 antes."""
    return redirect(_con_busqueda("/abogados"), 301)


@app.get("/cotizar/<slug>")
def pagina_cotizar(slug: str):
    """Cotización de un trámite: precio detallado y datos del cliente. Página de uso, no de búsqueda (noindex)."""
    for sid, serv in catalogo_publico()["servicios"].items():
        if serv.get("slug") == slug:
            if serv.get("por_whatsapp"):   # sin precio publicado: se consulta desde la ficha del trámite
                return redirect(ruta_servicio(sid, serv), 302)
            cat = catalogo_publico()
            sitio = cat["config"].get("sitio", "").rstrip("/")
            html = _con_pie_de_enlaces(_leer_html("cotizar"))
            # Al compartir la cotización (WhatsApp, Facebook) sale la foto y el nombre del trámite, no la imagen genérica
            desc = " ".join((serv.get("desc") or "").split())[:200] or "Precio detallado de tu trámite en RD y formulario para enviar tus datos."
            html = html.replace("</title>", "</title>" + _vista_previa(
                f"{sitio}/cotizar/{slug}", f'{serv["title"]}: tu cotización | TramitaFácil RD', desc,
                _imagen_servicio(serv, sitio), f'{serv["title"]} · TramitaFácil RD'), 1)
            resp = Response(html, mimetype="text/html")
            resp.headers["X-Robots-Tag"] = "noindex, follow"
            return resp
    return redirect("/servicios", 302)


@app.get("/cotizacion.pdf")
def cotizacion_pdf_ruta():
    """Cotización formal en PDF: ?servicios=a,b,b (repetido = otra persona)&express=1&envio=1&moneda=USD"""
    if limitar("pdf", 30, 600):
        return error("Demasiadas descargas seguidas. Intenta de nuevo en unos minutos.", 429)
    cat = catalogo_publico()
    cfg = cat["config"]
    ids = [x.strip() for x in request.args.get("servicios", "").split(",") if x.strip()]
    if not ids or any(x not in cat["servicios"] for x in ids):
        return error("Selecciona un trámite válido.")
    if any(cat["servicios"][x].get("por_whatsapp") for x in ids):
        return error(calculos.aviso_por_whatsapp([cat["servicios"][x] for x in ids]))
    distintos = list(dict.fromkeys(ids))
    if len(distintos) > MAX_TRAMITES_WEB or len(ids) > MAX_UNIDADES_WEB or any(ids.count(x) > MAX_PERSONAS_WEB for x in distintos):
        return error("Demasiados trámites en una sola cotización.")
    moneda = request.args.get("moneda", "DOP").upper()
    moneda = moneda if moneda in calculos.MONEDAS else "DOP"
    express, envio = request.args.get("express") == "1", request.args.get("envio") == "1"
    try:
        tasas = obtener_tasas()
        cambio = {"DOP": 1.0, "USD": float(tasas["USD"]), "EUR": float(tasas["EUR"])}
    except Exception:  # noqa: BLE001 — sin tasas en vivo, las de respaldo
        cambio = {"DOP": 1.0, **{k: float(v) for k, v in cfg.get("tasas_respaldo", {}).items()}}
    simbolo = {"DOP": "RD$", "USD": "US$", "EUR": "€"}

    def en(dop: float, m: str) -> str:
        v = dop * cambio.get(m, 1.0)
        return f"{simbolo[m]} {v:,.0f}" if m == "DOP" else f"{simbolo[m]} {v:,.2f}"

    # Express y courier se cobran una sola vez: en el primer trámite que no sea 100 % digital (igual que en la solicitud)
    cargo = next((i for i, x in enumerate(ids) if not cat["servicios"][x].get("digital")), 0)
    precios = [calculos.precio(cat["servicios"][x], cfg, express and i == cargo, envio and i == cargo) for i, x in enumerate(ids)]
    total = sum(p["total"] for p in precios)
    hoy = sum(calculos.anticipo(p["total"], cat["servicios"][x]["tax"], None if cat["servicios"][x].get("digital") else cat["servicios"][x]["fee"])
              for p, x in zip(precios, ids))
    ui = traducciones.cargar()["ui"]
    ahora_ = datetime.now(timezone(timedelta(hours=-4)))   # hora de República Dominicana (UTC-4, sin horario de verano)
    items = []
    for x in distintos:
        s_ = cat["servicios"][x]
        n = ids.count(x)
        p1 = calculos.precio(s_, cfg, False, False)
        unit = p1["final"]   # el total del trámite (tasa + honorarios + ITBIS): el desglose no sale en la cotización, solo en el panel
        tiempo = (cat.get("tiempos", {}).get(x) or {}).get("es")
        items.append({"id": x, "titulo": s_["title"], "personas": n, "desc": s_.get("desc", ""), "incluye": s_.get("incluye", []), "destacado": s_.get("destacado", ""),
                      "inst": ", ".join(f'{cat["instituciones"][i]["sigla"]} · {cat["instituciones"][i]["nombre"]}' for i in s_.get("inst", []) if i in cat["instituciones"]),
                      "tiempo": tiempo, "con_tasa": bool(p1["tax"]), "unitario": unit, "importe": unit * n})
    sitio = cfg.get("sitio", "https://tramitafacilrd.com").rstrip("/")
    primero = cat["servicios"][ids[0]]
    ref = cotizacion_pdf.referencia(ahora_, ",".join(ids) + str(express) + str(envio))
    datos = {
        "fecha": ahora_, "vence": ahora_ + timedelta(hours=48), "ref": ref, "moneda": moneda, "items": items,
        "fmt": lambda v: en(v, moneda),
        "otras": lambda v: "  ·  ".join(en(v, m) for m in calculos.MONEDAS if m != moneda),
        "express": sum(p["express"] for p in precios), "envio": sum(p["envio"] for p in precios),
        "total": total, "hoy": hoy, "fin": total - hoy,
        "pasos": [(ui[f"pago.{i}.t"][0], ui[f"pago.{i}.d"][0]) for i in range(1, 5)],
        "contacto": {"whatsapp": "+1 (849) 243-1206", "email": cfg.get("email", ""), "sitio": sitio},
        "url": f"{sitio}/cotizar/{primero['slug']}" if primero.get("slug") else sitio,
    }
    pdf = cotizacion_pdf.generar(datos)
    resp = Response(pdf, mimetype="application/pdf")
    resp.headers["Content-Disposition"] = f'inline; filename="Cotizacion-TramitaFacil-{ref}.pdf"'
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["X-Robots-Tag"] = "noindex"
    return resp


@app.get("/sitemap.xml")
def sitemap():
    """El sitemap sin los trámites ocultos desde el panel (Google no debe recibir páginas que redirigen)."""
    texto = (BASE_DIR / "sitemap.xml").read_text(encoding="utf-8")
    base = catalogo_base()["servicios"]
    sitio = catalogo_base()["config"].get("sitio", "").rstrip("/")
    for sid in ocultos_guardados() & base.keys():
        slug = base[sid].get("slug")
        if slug:
            texto = re.sub(r"\s*<url><loc>" + re.escape(f"{sitio}/servicios/{slug}") + r"</loc>.*?</url>", "", texto)
    return Response(texto, mimetype="application/xml")


def _descripcion_guia(slug: str) -> str:
    """La descripción escrita en la guía (meta description), sin precios: respuesta directa
    citable para asistentes de IA en llms.txt y en los enlaces desde las fichas."""
    m = re.search(r'<meta name="description" content="([^"]*)"', _leer_html(f"guia-{slug}"))
    desc = html_lib.unescape(m.group(1)).strip() if m else ""
    desc = re.sub(r"\s*(desde\s+)?RD\$\s?[\d.,]+", "", desc, flags=re.I)
    desc = re.sub(r"\s*\(\s*\)", "", desc)   # «90 euros (RD$ 5,400)» quedaba como «90 euros ()»
    return " ".join(desc.split()).strip(" :;,.")


def _titulo_guia(slug: str) -> str:
    """El título (h1) escrito en el archivo de la guía."""
    m = re.search(r"<h1[^>]*>(.*?)</h1>", _leer_html(f"guia-{slug}"), re.S)
    return html_lib.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip() if m else slug.replace("-", " ").capitalize()


@app.get("/llms.txt")
def llms_txt():
    """Resumen del sitio en texto simple para asistentes de IA (ChatGPT, Gemini, Perplexity, Claude…).
    Se arma solo con el catálogo vigente: no lleva precios (cambian) y omite los trámites ocultos."""
    cat = catalogo_base()
    cfg = cat["config"]
    sitio = cfg.get("sitio", "").rstrip("/")
    ocultos = ocultos_guardados()
    h = cfg.get("horario", {})
    L = [
        "# TramitaFácil RD",
        "",
        "> Gestoría digital dominicana. Hacemos trámites en República Dominicana (pasaportes, apostillas, poderes, "
        "actas, residencias, visas, licencia, inmobiliarios y más) para dominicanos que viven en el exterior y para "
        "extranjeros en RD, sin que tengan que viajar. La cotización se hace en línea y el seguimiento por WhatsApp.",
        "",
        "## In English",
        "TramitaFácil RD is a Dominican online paperwork agency (a gestoría) based in Santo Domingo. It handles "
        "procedures in the Dominican Republic on behalf of Dominicans living abroad and of foreigners in the country: "
        "passports, apostilles, powers of attorney, birth certificates and other civil records, residency, driver's "
        "licenses, property tax (IPI), visa support and more. It is a private service, not a government office, and "
        "not a law firm: legal acts are signed by allied lawyers and notaries. Quotes are free, show the official fee "
        "and the service fee separately, and are given in DOP, USD or EUR. The main contact channel is WhatsApp. "
        "The website interface is available in Spanish, English and French. Key services also have indexable "
        "English pages: /en/dominican-birth-certificate, /en/dominican-documents-apostille-service and "
        "/en/dominican-power-of-attorney. The detailed service pages and guides are written in Spanish.",
        "",
        "## Datos del negocio",
        f"- Sitio: {sitio}",
        "- Oficina: Santo Domingo, República Dominicana",
        "- Atendemos clientes en Estados Unidos, España, el resto de Europa y cualquier otro país",
        "- Servimos a personas (B2C), empresas (B2B) e instituciones del Estado (B2G), y hacemos cualquier gestión o negocio que sea "
        "legalmente posible; antes de empezar confirmamos si podemos hacerlo y cómo",
        f"- WhatsApp: +{cfg.get('whatsapp', '')} (único número oficial)",
        f"- Correo: {cfg.get('email', '')}",
        f"- Instagram: https://www.instagram.com/{cfg.get('instagram', '')}",
        *([f"- RNC (DGII): {cfg['rnc']}; nombre comercial «{cfg.get('nombre_comercial', 'Tramita Fácil RD')}». "
           f"Datos legales y cómo verificarlos en la DGII y la ONAPI: {sitio}/datos-legales"] if cfg.get("rnc") else []),
    ]
    if h.get("siempre"):
        L.append("- Horario de atención: WhatsApp las 24 horas, todos los días")
    elif h.get("lun_vie") and h.get("sabado"):
        L.append(f"- Horario de atención (hora de República Dominicana): lunes a viernes de {h['lun_vie'][0]}:00 a {h['lun_vie'][1]}:00; "
                 f"sábado de {h['sabado'][0]}:00 a {h['sabado'][1]}:00")
    L += [
        "- Idiomas del sitio: español, inglés y francés",
        "- Monedas de cotización: RD$, US$ y €",
        "- Los precios vigentes de cada trámite están en su página; el total depende de la tasa oficial y los honorarios.",
        "",
        "## Cómo funciona",
        "1. Cotizas en línea (la tasa oficial y los honorarios se muestran por separado) o por WhatsApp. Cotizar es gratis.",
        "2. Haces un pago inicial, que cubre la tasa oficial, y recibes un código de expediente.",
        "3. Hacemos el trámite en las instituciones y lo sigues con tu código en la página de rastreo.",
        "4. Te entregamos el resultado y pagas el resto.",
        "",
        "## Lo que debes saber",
        "- No somos una oficina del gobierno ni tenemos vínculo con ninguna institución pública: es un servicio privado.",
        "- No somos un despacho de abogados: los actos que exigen un profesional los firma un abogado o notario aliado.",
        "- No garantizamos visas, residencias ni aprobaciones, y no prometemos plazos: lo deciden los consulados y las instituciones.",
        "- Algunos trámites exigen presencia del titular, por ejemplo la foto y las huellas del pasaporte.",
        "- Si alguien escribe desde otro número diciendo que es TramitaFácil RD, confírmalo por el WhatsApp oficial antes de enviar dinero.",
        "",
        "## Páginas principales",
        f"- [Todos los trámites]({sitio}/servicios)",
        f"- [Abogado en República Dominicana desde el exterior]({sitio}/abogados): para quien busca un abogado en RD viviendo en RD, Estados Unidos, España o Europa (divorcio, herencia, pensión, inmuebles). TramitaFácil RD es una gestoría, no un despacho: orienta, gestiona los documentos y coordina con un abogado aliado, que ejerce la representación legal. Cotización por WhatsApp antes de empezar, en RD$, US$ o €; sin promesa de resultado ni de plazo.",
        f"- [Guía para la diáspora]({sitio}/diaspora)",
        f"- [Preguntas frecuentes]({sitio}/preguntas)",
        f"- [Instituciones donde gestionamos]({sitio}/instituciones)",
        f"- [Directorio de trámites del Estado (costo oficial y canales)]({sitio}/directorio): cada trámite tiene su ficha en {sitio}/directorio/<trámite> con requisitos, costo y dónde se hace",
        f"- [Calculadoras (IPI, traspaso, costo de un trámite)]({sitio}/calculadora)",
        f"- [Casos reales]({sitio}/casos)",
        f"- [Rastrear una solicitud]({sitio}/rastreo)",
        f"- [Acta de nacimiento dominicana desde España]({sitio}/acta-de-nacimiento-dominicana-desde-espana)",
        f"- [Acta de nacimiento dominicana desde Estados Unidos]({sitio}/acta-de-nacimiento-dominicana-desde-estados-unidos)",
        f"- [Apostilla de documentos dominicanos desde España]({sitio}/apostilla-documentos-dominicanos-desde-espana)",
        f"- [Apostilla de documentos dominicanos desde Estados Unidos]({sitio}/apostilla-documentos-dominicanos-desde-estados-unidos)",
        f"- [Poder notarial dominicano desde el exterior]({sitio}/poder-notarial-dominicano-desde-el-exterior)",
        f"- [Dominican birth certificate (English)]({sitio}/en/dominican-birth-certificate)",
        f"- [Dominican documents apostille service (English)]({sitio}/en/dominican-documents-apostille-service)",
        f"- [Dominican power of attorney (English)]({sitio}/en/dominican-power-of-attorney)",
        f"- [Quiénes somos]({sitio}/nosotros)",
        "",
        "## Guías",
    ]
    for slug, g in GUIAS.items():
        # título, fecha y la respuesta directa de la guía: así el asistente puede citarla sin abrirla
        L.append(f"- [{_titulo_guia(slug)}]({sitio}/guias/{slug}): actualizada el {g['fecha']}. "
                 f"{_descripcion_guia(slug)}")
    L += ["", "## Preguntas frecuentes"]
    for f in cat.get("faq", []):
        L.append(f"- **{f['q']}** {' '.join(f['a'].split())}")
    L += ["", "## Trámites"]
    cats = cat["categorias"]
    por_cat = {}
    for sid, sv in cat["servicios"].items():
        if sid in ocultos or not sv.get("slug"):
            continue
        por_cat.setdefault(sv.get("category", ""), []).append(sv)
    for ck, lista in por_cat.items():
        L.append(f"### {cats.get(ck, {}).get('label', ck)}")
        for sv in lista:
            desc = (sv.get("desc") or "").strip().replace("\n", " ")
            L.append(f"- [{sv['title']}]({sitio}/servicios/{sv['slug']}): {desc}")
        L.append("")
    return Response("\n".join(L), mimetype="text/plain")


@app.get("/assets/js/data.js")
def assets_data():
    """data.js con los cambios del panel ya puestos (precios y trámites ocultos): la página nace con lo
    actual y no muestra por un instante un precio viejo o un trámite oculto."""
    texto = (BASE_DIR / "assets" / "js" / "data.js").read_text(encoding="utf-8")
    base = catalogo_base()["servicios"]
    ocultos = sorted(ocultos_guardados() & base.keys())
    precios = {k: {"tax": _entero(t), "fee": _entero(f)} for k, (t, f) in precios_guardados().items()
               if k in base and k not in ocultos}
    incluye = {k: {"incluye": l, "destacado": d} for k, (l, d) in incluye_guardados().items()
               if k in base and k not in ocultos}
    if precios or ocultos or incluye:
        texto += ("\n;(function (S, P, O, I) { if (!S) return; Object.keys(P).forEach(function (k) { if (S[k]) { S[k].tax = P[k].tax; S[k].fee = P[k].fee; } });"
                  " Object.keys(I).forEach(function (k) { if (S[k]) { S[k].incluye = I[k].incluye; S[k].destacado = I[k].destacado; } });"
                  " O.forEach(function (k) { delete S[k]; }); })(window.TF_DATA && window.TF_DATA.servicios, "
                  + json.dumps(precios) + ", " + json.dumps(ocultos) + ", " + json.dumps(incluye, ensure_ascii=False) + ");\n")
    resp = Response(texto, mimetype="text/javascript")
    # 1 min de frescura (un cambio del panel llega enseguida) + ETag: si no cambió, el
    # navegador revalida con un 304 sin volver a descargar los ~120 KB del catálogo
    resp.headers["Cache-Control"] = "public, max-age=60, stale-while-revalidate=86400"
    resp.set_etag(hashlib.sha256(texto.encode("utf-8")).hexdigest())
    return resp.make_conditional(request)


@app.get("/assets/<path:ruta>")
def assets(ruta: str):
    # Caché larga: los CSS/JS se piden con ?v= (al cambiar el contenido se sube la
    # versión en el HTML y la URL nueva no choca con la guardada); el resto, 30 días.
    if request.args.get("v"):
        resp = send_from_directory(BASE_DIR / "assets", ruta, max_age=31536000)
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return resp
    return send_from_directory(BASE_DIR / "assets", ruta, max_age=2592000)


@app.get("/.well-known/assetlinks.json")
def assetlinks():
    """Vincula la app de Android (Google Play) con este dominio: la app abre sin barra del navegador."""
    resp = send_from_directory(BASE_DIR / ".well-known", "assetlinks.json", mimetype="application/json")
    resp.headers["Cache-Control"] = "public, max-age=3600"
    return resp


@app.get("/<nombre>")
def archivo_raiz(nombre: str):
    if nombre == "servicio":
        # dirección vieja: /servicio?id=apostilla_documentos → /servicios/apostilla-de-documentos
        serv = catalogo_publico()["servicios"].get(request.args.get("id", ""))
        return redirect(ruta_servicio(request.args.get("id", ""), serv) if serv else "/servicios", 301)
    if nombre in PAGINAS:
        return pagina(nombre)
    if nombre in LANDINGS_LEGACY:   # landings viejas: /apostillar-…-desde-usa → la página actual por país
        return redirect(_con_busqueda(LANDINGS_LEGACY[nombre]), 301)
    if nombre.endswith(".html"):
        # enlaces viejos (servicios.html, index.html…) → dirección limpia, permanente
        limpio = nombre[:-5]
        if limpio == "index":
            return redirect(_con_busqueda("/"), 301)
        if limpio == "servicio":   # servicio.html?id=… → directo a la dirección con palabras, sin pasos intermedios
            serv = catalogo_publico()["servicios"].get(request.args.get("id", ""))
            return redirect(ruta_servicio(request.args.get("id", ""), serv) if serv else "/servicios", 301)
        if limpio in PAGINAS:
            return redirect(_con_busqueda(f"/{limpio}"), 301)
        if limpio in LANDINGS_LEGACY:   # la misma landing vieja con .html, directo a la página actual
            return redirect(_con_busqueda(LANDINGS_LEGACY[limpio]), 301)
        abort(404)
    if nombre in ARCHIVOS_RAIZ:
        return send_from_directory(BASE_DIR, nombre)
    if nombre == "favicon.ico":  # Google y los navegadores lo buscan en la raíz
        return send_from_directory(BASE_DIR / "assets" / "img", "favicon.ico", max_age=86400)
    abort(404)


@app.before_request
def tamano_maximo():
    grande = request.path == "/api/admin/archivo" or (request.path.startswith("/api/rastreo/") and request.path.endswith("/comprobante"))
    if not grande and (request.content_length or 0) > LIMITE_JSON:
        return error("La solicitud es demasiado grande.", 413)
    return None


# Pausa (mantenimiento): con TF_PAUSA=1 los visitantes ven "Volvemos pronto"; el panel /admin sigue funcionando.
@app.before_request
def pausa():
    if os.environ.get("TF_PAUSA") != "1":
        return None
    ruta = request.path
    if ruta == "/admin" or ruta.startswith(("/api/admin", "/assets/", "/descarga/")) or ruta in ("/robots.txt", "/sw.js", "/llms.txt"):
        return None
    if ruta.startswith("/api/"):
        return error("Estamos en mantenimiento. Escríbenos por WhatsApp: +1 (849) 243-1206.", 503)
    resp = send_from_directory(BASE_DIR, "pausa.html")
    resp.status_code = 503
    resp.headers["Retry-After"] = "1800"
    resp.headers["Cache-Control"] = "no-store"
    return resp


# ---------------------------------------------------------------- site aparte: abogados.tramitafacilrd.com (APAGADO)
# Decisión de Jonathan (2026-12-22): el único sitio de abogados es tramitafacilrd.com/abogados.
# Mientras config.abogados_activo sea false, el subdominio no sirve nada (404): ni página duplicada ni redirección.
# El mecanismo queda dormido por si algún día se decide activarlo; activarlo exigiría poner el interruptor en true.
_ABOGADOS_PERMITIDO = ("/assets/", "/api/")
# Además de los iconos: la clave de IndexNow y la verificación de Bing, que cada «host» necesita en su propia raíz
_ABOGADOS_ARCHIVOS = {"/favicon.ico", "/apple-touch-icon.png", f"/{INDEXNOW_KEY}.txt", "/BingSiteAuth.xml"}


def _robots_abogados(sitio: str) -> str:
    """Los mismos permisos del robots.txt principal, con el mapa del site aparte."""
    base = (BASE_DIR / "robots.txt").read_text(encoding="utf-8")
    base = "\n".join(l for l in base.splitlines() if not l.lower().startswith("sitemap:")).rstrip()
    return f"{base}\n\nSitemap: {sitio}/sitemap.xml\n"


@app.before_request
def sitio_abogados():
    cfg = catalogo()["config"]
    host = _host_abogados(cfg)
    if not host or request.method not in ("GET", "HEAD"):
        return None
    ruta = request.path
    if _en_sitio_abogados(cfg) and not cfg.get("abogados_activo"):
        abort(404)   # site aparte apagado: el único sitio de abogados es tramitafacilrd.com/abogados
    if not _en_sitio_abogados(cfg):
        # En el dominio principal: cuando el site aparte ya funciona (config.abogados_activo), /abogados se va allá
        if ruta in ("/abogados", "/abogados.html") and cfg.get("abogados_activo"):
            return redirect(f"https://{host}/", 301)
        return None
    sitio = f"https://{host}"
    if ruta == "/":
        return pagina("abogados")
    if ruta in ("/abogados", "/abogados.html", "/index.html"):
        return redirect("/", 301)
    if ruta == "/robots.txt":
        return Response(_robots_abogados(sitio), mimetype="text/plain")
    if ruta == "/sitemap.xml":
        hoy = datetime.now().date().isoformat()
        return Response('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                        f"  <url><loc>{sitio}/</loc><lastmod>{hoy}</lastmod><priority>1.0</priority></url>\n</urlset>\n",
                        mimetype="application/xml")
    if ruta.startswith(_ABOGADOS_PERMITIDO) or ruta in _ABOGADOS_ARCHIVOS:
        return None
    principal = cfg.get("sitio", "").rstrip("/")
    return redirect(principal + request.full_path.rstrip("?"), 301)


@app.after_request
def cabeceras(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    if request.path.startswith("/api/") or request.path == "/admin":
        resp.headers["Cache-Control"] = "no-store"
        if request.path.startswith("/api/admin") or request.path == "/admin":
            resp.headers["X-Robots-Tag"] = "noindex, nofollow"
            resp.headers["X-Frame-Options"] = "DENY"
    elif request.path == "/sw.js":
        # el navegador debe revisar siempre si hay una versión nueva de la app
        resp.headers["Cache-Control"] = "no-cache"
        resp.headers["Service-Worker-Allowed"] = "/"
    elif request.path == "/site.webmanifest":
        resp.headers["Content-Type"] = "application/manifest+json"
    return resp


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)),
            debug=os.environ.get("FLASK_DEBUG") == "1")
