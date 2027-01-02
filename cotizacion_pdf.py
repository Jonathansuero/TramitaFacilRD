"""
cotizacion_pdf.py — Cotización formal en PDF, sin librerías externas (solo Python estándar).

Escribe un PDF A4 con las fuentes básicas (Helvetica) y colores de la marca. Se usa desde
GET /cotizacion.pdf (app.py). Los anchos de letra están en ANCHOS (milésimas de punto) para
poder ajustar las líneas sin necesitar ninguna librería.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
import zlib
from datetime import datetime

# Anchos de Helvetica, Helvetica-Bold y Helvetica-Oblique para los caracteres 32..255 (cp1252), en milésimas.
ANCHOS = {
    "Helvetica": [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584, 761, 556, 556, 222, 556, 333, 1000, 556, 556, 333, 1000, 667, 333, 1000, 556, 611, 556, 556, 222, 222, 333, 333, 350, 556, 1000, 333, 1000, 500, 333, 944, 556, 500, 667, 278, 333, 556, 556, 556, 556, 260, 556, 333, 737, 370, 556, 584, 333, 737, 333, 400, 584, 333, 333, 333, 556, 537, 278, 333, 333, 365, 556, 834, 834, 834, 611, 667, 667, 667, 667, 667, 667, 1000, 722, 667, 667, 667, 667, 278, 278, 278, 278, 722, 722, 778, 778, 778, 778, 778, 584, 778, 722, 722, 722, 722, 667, 667, 611, 556, 556, 556, 556, 556, 556, 889, 500, 556, 556, 556, 556, 278, 278, 278, 278, 556, 556, 556, 556, 556, 556, 556, 584, 611, 556, 556, 556, 556, 500, 556, 500],
    "Helvetica-Bold": [278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 333, 333, 584, 584, 584, 611, 975, 722, 722, 722, 722, 667, 611, 778, 722, 278, 556, 722, 611, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 333, 278, 333, 584, 556, 333, 556, 611, 556, 611, 556, 333, 611, 611, 278, 278, 556, 278, 889, 611, 611, 611, 611, 389, 556, 333, 611, 556, 778, 556, 556, 500, 389, 280, 389, 584, 761, 556, 611, 278, 556, 500, 1000, 556, 556, 333, 1000, 667, 333, 1000, 611, 611, 611, 611, 278, 278, 500, 500, 350, 556, 1000, 333, 1000, 556, 333, 944, 611, 500, 667, 278, 333, 556, 556, 556, 556, 280, 556, 333, 737, 370, 556, 584, 333, 737, 333, 400, 584, 333, 333, 333, 611, 556, 278, 333, 333, 365, 556, 834, 834, 834, 611, 722, 722, 722, 722, 722, 722, 1000, 722, 667, 667, 667, 667, 278, 278, 278, 278, 722, 722, 778, 778, 778, 778, 778, 584, 778, 722, 722, 722, 722, 667, 667, 611, 556, 556, 556, 556, 556, 556, 889, 556, 556, 556, 556, 556, 278, 278, 278, 278, 611, 611, 611, 611, 611, 611, 611, 584, 611, 611, 611, 611, 611, 556, 611, 556],
    "Helvetica-Oblique": [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584, 761, 556, 556, 222, 556, 333, 1000, 556, 556, 333, 1000, 667, 333, 1000, 556, 611, 556, 556, 222, 222, 333, 333, 350, 556, 1000, 333, 1000, 500, 333, 944, 556, 500, 667, 278, 333, 556, 556, 556, 556, 260, 556, 333, 737, 370, 556, 584, 333, 737, 333, 400, 584, 333, 333, 333, 556, 537, 278, 333, 333, 365, 556, 834, 834, 834, 611, 667, 667, 667, 667, 667, 667, 1000, 722, 667, 667, 667, 667, 278, 278, 278, 278, 722, 722, 778, 778, 778, 778, 778, 584, 778, 722, 722, 722, 722, 667, 667, 611, 556, 556, 556, 556, 556, 556, 889, 500, 556, 556, 556, 556, 278, 278, 278, 278, 556, 556, 556, 556, 556, 556, 556, 584, 611, 556, 556, 556, 556, 500, 556, 500],
}

AZUL, ROJO, DORADO = (0.0, 0.176, 0.384), (0.808, 0.067, 0.149), (0.914, 0.725, 0.286)
GRIS, GRIS_CLARO, BORDE, BLANCO = (0.29, 0.33, 0.41), (0.945, 0.953, 0.969), (0.886, 0.91, 0.941), (1, 1, 1)
TINTA = (0.078, 0.129, 0.239)
W, H = 595.28, 841.89
MARGEN = 40.0
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
FUENTES = {"F1": "Helvetica", "F2": "Helvetica-Bold", "F3": "Helvetica-Oblique"}


def _cod(texto: str) -> bytes:
    return texto.encode("cp1252", "replace")


def ancho(texto: str, fuente: str, tam: float) -> float:
    tabla = ANCHOS[FUENTES[fuente]]
    total = 0
    for b in _cod(texto):
        total += tabla[b - 32] if 32 <= b <= 255 else 556
    return total * tam / 1000.0


def ajustar(texto: str, fuente: str, tam: float, max_ancho: float) -> list[str]:
    """Parte el texto en líneas que caben en max_ancho."""
    lineas: list[str] = []
    for parrafo in str(texto).split("\n"):
        actual = ""
        for palabra in parrafo.split():
            prueba = (actual + " " + palabra).strip()
            if ancho(prueba, fuente, tam) <= max_ancho or not actual:
                actual = prueba
            else:
                lineas.append(actual)
                actual = palabra
        lineas.append(actual)
    return lineas


def _esc(b: bytes) -> bytes:
    return b.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def _color(c, trazo=False) -> str:
    return "%.3f %.3f %.3f %s" % (c[0], c[1], c[2], "RG" if trazo else "rg")


class Pagina:
    def __init__(self) -> None:
        self.cmds: list[str] = []
        self.enlaces: list[tuple[float, float, float, float, str]] = []

    # coordenadas con origen arriba a la izquierda (más natural al maquetar)
    def rect(self, x, y, w, h, relleno=None, borde=None, radio=0.0, grosor=0.8) -> None:
        yy = H - y - h
        c = []
        if relleno:
            c.append(_color(relleno))
        if borde:
            c.append(_color(borde, True)); c.append("%.2f w" % grosor)
        if radio > 0:
            r, k = radio, radio * 0.5523
            c.append("%.2f %.2f m" % (x + r, yy))
            c.append("%.2f %.2f l" % (x + w - r, yy))
            c.append("%.2f %.2f %.2f %.2f %.2f %.2f c" % (x + w - r + k, yy, x + w, yy + r - k, x + w, yy + r))
            c.append("%.2f %.2f l" % (x + w, yy + h - r))
            c.append("%.2f %.2f %.2f %.2f %.2f %.2f c" % (x + w, yy + h - r + k, x + w - r + k, yy + h, x + w - r, yy + h))
            c.append("%.2f %.2f l" % (x + r, yy + h))
            c.append("%.2f %.2f %.2f %.2f %.2f %.2f c" % (x + r - k, yy + h, x, yy + h - r + k, x, yy + h - r))
            c.append("%.2f %.2f l" % (x, yy + r))
            c.append("%.2f %.2f %.2f %.2f %.2f %.2f c" % (x, yy + r - k, x + r - k, yy, x + r, yy))
            c.append("h")
        else:
            c.append("%.2f %.2f %.2f %.2f re" % (x, yy, w, h))
        c.append("B" if relleno and borde else "f" if relleno else "S")
        self.cmds.append("q " + " ".join(c) + " Q")

    def linea(self, x1, y1, x2, y2, color=BORDE, grosor=0.8) -> None:
        self.cmds.append("q %s %.2f w %.2f %.2f m %.2f %.2f l S Q" % (_color(color, True), grosor, x1, H - y1, x2, H - y2))

    def texto(self, x, y, txt, fuente="F1", tam=10, color=TINTA, alinear="i", enlace=None) -> None:
        """y = línea base, medida desde arriba. alinear: i (izquierda), d (derecha), c (centro)."""
        w = ancho(txt, fuente, tam)
        if alinear == "d":
            x -= w
        elif alinear == "c":
            x -= w / 2
        self.cmds.append("BT %s /%s %.2f Tf %.2f %.2f Td (%s) Tj ET" % (_color(color), fuente, tam, x, H - y, _esc(_cod(txt)).decode("latin-1")))
        if enlace:
            self.enlaces.append((x, H - y - tam * 0.25, x + w, H - y + tam * 0.85, enlace))


def _escribir(paginas: list[Pagina], titulo: str) -> bytes:
    """Arma el archivo PDF (objetos, referencias y tabla de posiciones)."""
    objs: list[bytes] = []

    def nuevo(contenido: bytes) -> int:
        objs.append(contenido)
        return len(objs)

    cat = nuevo(b"")        # 1 catálogo (se completa al final)
    arbol = nuevo(b"")      # 2 árbol de páginas
    fuentes = {}
    for clave, base in FUENTES.items():
        fuentes[clave] = nuevo(("<< /Type /Font /Subtype /Type1 /BaseFont /%s /Encoding /WinAnsiEncoding >>" % base).encode())
    recursos = "<< /Font << %s >> >>" % " ".join("/%s %d 0 R" % (k, v) for k, v in fuentes.items())
    ids_pag = []
    for pg in paginas:
        flujo = zlib.compress("\n".join(pg.cmds).encode("latin-1", "replace"))
        cont = nuevo(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(flujo) + flujo + b"\nendstream")
        anots = []
        for (x1, y1, x2, y2, url) in pg.enlaces:
            a = nuevo(("<< /Type /Annot /Subtype /Link /Rect [%.2f %.2f %.2f %.2f] /Border [0 0 0] /A << /S /URI /URI (%s) >> >>"
                       % (x1, y1, x2, y2, url)).encode())
            anots.append(a)
        pid = nuevo(("<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %.2f %.2f] /Resources %s /Contents %d 0 R%s >>"
                     % (arbol, W, H, recursos, cont, (" /Annots [%s]" % " ".join("%d 0 R" % a for a in anots)) if anots else "")).encode())
        ids_pag.append(pid)
    objs[arbol - 1] = ("<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join("%d 0 R" % i for i in ids_pag), len(ids_pag))).encode()
    objs[cat - 1] = ("<< /Type /Catalog /Pages %d 0 R >>" % arbol).encode()
    info = nuevo(b"<< /Title (" + _esc(_cod(titulo)) + b") /Producer (TramitaFacil RD) /Creator (TramitaFacil RD) >>")
    salida = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    pos = []
    for i, o in enumerate(objs, 1):
        pos.append(len(salida))
        salida += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(salida)
    salida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for p in pos:
        salida += b"%010d 00000 n \n" % p
    salida += b"trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, cat, info, xref)
    return bytes(salida)


_ASESOR = "Un asesor dedicado a tu caso, de principio a fin"
_AVISOS = "Te avisamos por WhatsApp en cada paso, sin que tengas que estar preguntando"
_RE_PAGO = re.compile(r"^Pago de las? tasas? (?:oficial(?:es)? )?(de la|del|de) ([A-ZÁÉÍÓÚÑ]{2,})$")


def _norm(x: str) -> str:
    sin = "".join(c for c in unicodedata.normalize("NFD", str(x).lower()) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", sin).strip()


_ACOMPANA = "Un asesor de TramitaFácil RD te acompaña y te avisa por WhatsApp en cada paso"
_EQUIVALE = {_norm(_ASESOR): [_ACOMPANA], _norm(_AVISOS): [_ACOMPANA]}


def fusionar_incluye(por_tramite: list[dict]) -> dict:
    """Une «lo que incluye» de varios trámites en una sola lista: cada cosa una sola vez, y lo que es de todos, aparte.
    La misma lógica está en assets/js/core.js (fusionarIncluye); tests/test_incluye_fusion.py comprueba que dan lo mismo.
    por_tramite: [{id, lineas}] -> {tasas: ['de la JCE', ...], grupos: [{ids, lineas}], todos: [texto, ...]}"""
    ids = [p["id"] for p in por_tramite]
    tasas: list[str] = []
    vistas: dict[str, dict] = {}
    orden: list[str] = []
    for idx, p in enumerate(por_tramite):
        propias: set[str] = set()
        for x in p.get("lineas") or []:
            m = _RE_PAGO.match(str(x).strip())
            if m:
                cola = f"{m.group(1)} {m.group(2)}"
                if cola not in tasas:
                    tasas.append(cola)
                continue
            for linea in _EQUIVALE.get(_norm(x), [x]):
                k = _norm(linea)
                if not k or k in propias:
                    continue
                propias.add(k)
                if k not in vistas:
                    vistas[k] = {"texto": linea, "idx": set()}
                    orden.append(k)
                vistas[k]["idx"].add(idx)
    todos: list[str] = []
    por_grupo: dict[tuple, dict] = {}
    for k in orden:
        v = vistas[k]
        if len(v["idx"]) == len(ids):
            todos.append(v["texto"])
            continue
        pos = tuple(sorted(v["idx"]))
        g = por_grupo.setdefault(pos, {"ids": [ids[i] for i in pos], "lineas": [], "pos": pos})
        g["lineas"].append(v["texto"])
    grupos = [{"ids": g["ids"], "lineas": g["lineas"]} for g in sorted(por_grupo.values(), key=lambda g: (g["pos"][0], len(g["pos"]), g["pos"]))]
    return {"tasas": tasas, "grupos": grupos, "todos": todos}


# La primera línea de «lo que incluye» (igual que en la página): lo que se paga, con honorarios, ITBIS e impuestos externos.
PAGO_UNO = ", honorarios de TramitaFácil, ITBIS e impuestos externos relacionados con el trámite"
PAGO_VARIOS = ", más los honorarios de TramitaFácil, el ITBIS y los impuestos externos relacionados con los trámites"
PAGO_SIN_PAGO_ESTADO = "Honorarios de TramitaFácil e ITBIS"
PAGO_TASA_GENERICA = "Tasa oficial, honorarios de TramitaFácil, ITBIS e impuestos externos relacionados con el trámite"
_RE_LINEA_PAGO = re.compile(r"^(pago|payment|paiement)\b.*\b(tasas?|impuestos?|gastos|taxe|fees?|tax|costs)\b", re.I)


def incluye_con_pago(lineas: list[str], con_tasa: bool) -> list[str]:
    """Un solo trámite: su línea «Pago de la tasa…» pasa a decir también honorarios, ITBIS e impuestos externos (como en la página)."""
    resto = list(lineas or [])
    i = next((j for j, x in enumerate(resto) if con_tasa and _RE_LINEA_PAGO.search(x)), -1)
    if i >= 0:
        return [resto.pop(i) + PAGO_UNO] + resto
    return [PAGO_TASA_GENERICA if con_tasa else PAGO_SIN_PAGO_ESTADO] + resto


def linea_tasas(tasas: list[str]) -> str:
    """«Pago de la tasa de la JCE» / «Pago de las tasas de la JCE y del MIREX»."""
    if not tasas:
        return ""
    if len(tasas) == 1:
        return f"Pago de la tasa {tasas[0]}"
    return f"Pago de las tasas {', '.join(tasas[:-1])} y {tasas[-1]}"


def fecha_larga(d: datetime) -> str:
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def hora_texto(d: datetime) -> str:
    h12 = d.hour % 12 or 12
    return f"{h12}:{d.minute:02d} {'a. m.' if d.hour < 12 else 'p. m.'}"


def generar(datos: dict) -> bytes:
    """datos:
        fecha (datetime), vence (datetime), ref, moneda, fmt (DOP->texto en la moneda), otras (DOP->texto de las otras monedas),
        items: [{id, titulo, personas, inst, desc, incluye, tiempo, unitario, importe, con_tasa}]  (unitario e importe: el total del trámite),
        express, envio, total, hoy, fin, pasos: [(titulo, detalle)],
        contacto: {whatsapp, email, sitio}, url
    """
    paginas: list[Pagina] = []
    pg = Pagina()
    paginas.append(pg)
    ancho_util = W - 2 * MARGEN
    fmt = datos["fmt"]
    c = datos["contacto"]
    claro = (0.82, 0.88, 0.95)

    # ---- encabezado
    pg.rect(0, 0, W, 104, relleno=AZUL)
    pg.rect(0, 100, W * 0.62, 4, relleno=ROJO)
    pg.rect(MARGEN, 28, 46, 46, relleno=BLANCO, radio=10)
    pg.rect(MARGEN, 68, 46, 6, relleno=ROJO)
    pg.texto(MARGEN + 23, 59, "TF", "F2", 22, AZUL, "c")
    pg.texto(MARGEN + 58, 50, "TramitaFácil", "F2", 21, BLANCO)
    pg.texto(MARGEN + 58 + ancho("TramitaFácil", "F2", 21), 50, " RD", "F2", 21, (1, 0.3, 0.37))
    pg.texto(MARGEN + 58, 66, "GESTORÍA DIGITAL DOMINICANA", "F1", 7.5, (0.78, 0.84, 0.92))
    pg.texto(W - MARGEN, 48, "COTIZACIÓN", "F2", 21, BLANCO, "d")
    pg.texto(W - MARGEN, 66, "No. " + datos["ref"], "F2", 10.5, DORADO, "d")
    pg.texto(W - MARGEN, 82, "Documento informativo · no es una factura", "F3", 8, claro, "d")

    # ---- datos de la cotización (emisor y fechas)
    y = 122.0
    mitad = (ancho_util - 12) / 2
    alto_info = 92
    pg.rect(MARGEN, y, mitad, alto_info, relleno=BLANCO, borde=BORDE, radio=8)
    pg.rect(MARGEN + mitad + 12, y, mitad, alto_info, relleno=BLANCO, borde=BORDE, radio=8)
    pg.texto(MARGEN + 14, y + 17, "EMITIDA POR", "F2", 7.5, AZUL)
    pg.texto(MARGEN + 14, y + 33, "TramitaFácil RD", "F2", 11, TINTA)
    pg.texto(MARGEN + 14, y + 46, "Gestoría digital dominicana", "F1", 8.5, GRIS)
    pg.texto(MARGEN + 14, y + 60, "WhatsApp " + c["whatsapp"], "F1", 8.5, GRIS)
    pg.texto(MARGEN + 14, y + 72, c["email"], "F1", 8.5, GRIS)
    pg.texto(MARGEN + 14, y + 84, c["sitio"].replace("https://", ""), "F1", 8.5, GRIS)
    x2 = MARGEN + mitad + 12 + 14
    pg.texto(x2, y + 17, "DATOS DE LA COTIZACIÓN", "F2", 7.5, AZUL)
    filas_info = [("Fecha de emisión", fecha_larga(datos["fecha"])),
                  ("Hora de emisión", hora_texto(datos["fecha"]) + " (hora de RD)"),
                  ("Válida hasta", fecha_larga(datos["vence"]) + ", " + hora_texto(datos["vence"])),
                  ("Moneda", {"DOP": "Pesos dominicanos (RD$)", "USD": "Dólares (US$)", "EUR": "Euros (€)"}.get(datos["moneda"], datos["moneda"]))]
    for i, (k, v) in enumerate(filas_info):
        pg.texto(x2, y + 34 + i * 14, k, "F1", 8.5, GRIS)
        pg.texto(MARGEN + 2 * mitad + 12 - 14, y + 34 + i * 14, v, "F2", 8.5, TINTA, "d")
    y += alto_info + 22

    def nueva_pagina() -> float:
        nonlocal pg
        pg = Pagina(); paginas.append(pg)
        pg.rect(0, 0, W, 6, relleno=AZUL)
        pg.texto(MARGEN, 32, "TramitaFácil RD · Cotización No. " + datos["ref"], "F2", 9, GRIS)
        pg.linea(MARGEN, 40, W - MARGEN, 40)
        return 62.0

    def asegurar(alto: float, y_actual: float) -> float:
        return nueva_pagina() if y_actual + alto > H - 62 else y_actual

    # ---- tabla de trámites
    cx = [MARGEN, MARGEN + 26, MARGEN + 26 + 236, MARGEN + 26 + 236 + 40, MARGEN + 26 + 236 + 40 + 106]   # #, descripción, cant., unitario, importe
    der_unit, der_imp = cx[4] - 8, MARGEN + ancho_util - 8
    pg.texto(MARGEN, y, "SERVICIOS COTIZADOS", "F2", 9, AZUL)
    y += 10

    def cabecera_tabla(yy: float) -> float:
        pg.rect(MARGEN, yy, ancho_util, 22, relleno=AZUL, radio=4)
        pg.texto(cx[0] + 9, yy + 14.5, "No.", "F2", 8, BLANCO)
        pg.texto(cx[1] + 4, yy + 14.5, "DESCRIPCIÓN", "F2", 8, BLANCO)
        pg.texto(cx[3] - 6, yy + 14.5, "CANT.", "F2", 8, BLANCO, "d")
        pg.texto(der_unit, yy + 14.5, "PRECIO UNIT.", "F2", 8, BLANCO, "d")
        pg.texto(der_imp, yy + 14.5, "IMPORTE", "F2", 8, BLANCO, "d")
        return yy + 22

    y = cabecera_tabla(y)
    for n, it in enumerate(datos["items"], 1):
        lineas_t = ajustar(it["titulo"], "F2", 10, cx[3] - cx[1] - 14)
        alto = 8 + len(lineas_t) * 12.5 + 6 + 8
        if y + alto > H - 62:
            y = cabecera_tabla(nueva_pagina())
        if n % 2 == 0:
            pg.rect(MARGEN, y, ancho_util, alto, relleno=GRIS_CLARO)
        yy = y + 8 + 8
        pg.texto(cx[0] + 9, yy, str(n), "F1", 9.5, GRIS)
        for i, l in enumerate(lineas_t):
            pg.texto(cx[1] + 4, yy + i * 12.5, l, "F2", 10, TINTA)
        pg.texto(cx[3] - 6, yy, str(it["personas"]), "F1", 9.5, TINTA, "d")
        pg.texto(der_unit, yy, fmt(it["unitario"]), "F1", 9.5, TINTA, "d")
        pg.texto(der_imp, yy, fmt(it["importe"]), "F2", 9.5, TINTA, "d")
        y += alto
        pg.linea(MARGEN, y, MARGEN + ancho_util, y, BORDE, 0.6)
    y += 14

    # ---- totales (derecha) y condiciones de pago (izquierda)
    # el precio de cada trámite ya es su total; solo Express y el courier (cargos fijos) se muestran aparte
    filas = []
    if datos.get("express") or datos.get("envio"):
        filas.append(("Trámites cotizados", sum(it["importe"] for it in datos["items"])))
    if datos.get("express"):
        filas.append(("Servicio Express", datos["express"]))
    if datos.get("envio"):
        filas.append(("Envío por mensajería (courier)", datos["envio"]))
    ancho_tot = 262.0
    xt = MARGEN + ancho_util - ancho_tot
    alto_tot = max(12 + len(filas) * 17 + 8 + 38 + 16, 104)
    y = asegurar(alto_tot + 8, y)
    yy = y + 6
    for rot, val in filas:
        pg.texto(xt + 4, yy + 11, rot, "F1", 9, GRIS)
        pg.texto(xt + ancho_tot - 8, yy + 11, fmt(val), "F2", 9.5, TINTA, "d")
        yy += 17
    yy += 4
    pg.rect(xt, yy, ancho_tot, 36, relleno=AZUL, radio=6)
    pg.texto(xt + 12, yy + 22.5, "TOTAL ESTIMADO", "F2", 9.5, BLANCO)
    pg.texto(xt + ancho_tot - 12, yy + 24, fmt(datos["total"]), "F2", 16, DORADO, "d")
    pg.texto(xt + ancho_tot - 4, yy + 49, "Equivalente aprox.: " + datos["otras"](datos["total"]), "F1", 8, GRIS, "d")
    # condiciones de pago, a la izquierda
    ancho_cond = ancho_util - ancho_tot - 18
    pg.rect(MARGEN, y + 2, ancho_cond, alto_tot - 8, relleno=GRIS_CLARO, radio=8)
    pg.texto(MARGEN + 12, y + 20, "CONDICIONES DE PAGO", "F2", 7.5, AZUL)
    pg.texto(MARGEN + 12, y + 40, "Pago inicial (hoy, al empezar)", "F1", 8.5, GRIS)
    pg.texto(MARGEN + ancho_cond - 12, y + 40, fmt(datos["hoy"]), "F2", 10, TINTA, "d")
    pg.texto(MARGEN + 12, y + 58, "Pago final (al entregar)", "F1", 8.5, GRIS)
    pg.texto(MARGEN + ancho_cond - 12, y + 58, fmt(datos["fin"]), "F2", 10, TINTA, "d")
    for j, l in enumerate(ajustar("El pago inicial permite que la gestión arranque sin esperas.", "F3", 8, ancho_cond - 24)):
        pg.texto(MARGEN + 12, y + 76 + j * 10, l, "F3", 8, GRIS)
    y += alto_tot + 18

    # ---- detalle de lo que incluye: un trámite = su tarjeta; varios = UNA tarjeta con lo propio de cada uno y lo común una sola vez
    sangria = 16.0
    interior = ancho_util - 2 * sangria

    def seccion(numero, titulo, inst="", desc="", incluye=None, tiempo=None, rotulo="", regalo=False) -> dict:
        """Una parte de la tarjeta: encabezado (con número o sin él) y sus líneas ya partidas al ancho."""
        desplazo = 30 if numero else (12 if regalo else 0)   # el regalo lleva una barra dorada a la izquierda
        lineas_t = ajustar(titulo, "F2", 11, interior - desplazo - 6)
        bloques: list[tuple] = []   # (texto, fuente, tam, color, espacio antes, punto, sangría)
        if inst:
            bloques += [(l, "F1", 8.5, GRIS, 3, False, 0) for l in ajustar("Se gestiona en: " + inst, "F1", 8.5, interior - 24)]
        if desc:
            bloques += [(l, "F1", 9.5, TINTA, 7 if i == 0 else 1.5, False, 0) for i, l in enumerate(ajustar(desc, "F1", 9.5, interior - 24))]
        if incluye:
            if rotulo:
                bloques.append((rotulo, "F2", 7.5, AZUL, 10, False, 0))
            for k, x in enumerate(incluye):
                for i, l in enumerate(ajustar(x, "F1", 9.5, interior - 44)):
                    bloques.append((l, "F1", 9.5, TINTA, (9 if k == 0 and (inst or desc) and not rotulo else 3.5) if i == 0 else 1, i == 0, 14))
        if tiempo:
            bloques += [(l, "F1", 9, GRIS, 9 if i == 0 else 1.5, False, 0) for i, l in enumerate(ajustar("Tiempo estimado: " + tiempo, "F1", 9, interior - 24))]
        alto = 12 + len(lineas_t) * 14 + sum(b[4] + b[2] * 1.2 for b in bloques) + 12
        return {"numero": numero, "titulo": lineas_t, "desplazo": desplazo, "bloques": bloques, "alto": alto, "regalo": regalo}

    def pintar_seccion(sec: dict, y0: float, primera: bool) -> None:
        if not primera:
            pg.linea(MARGEN + sangria, y0, MARGEN + ancho_util - sangria, y0, BORDE, 0.8)
        yy = y0 + 12 + 11
        if sec["numero"]:
            pg.rect(MARGEN + sangria, y0 + 8, 20, 20, relleno=AZUL, radio=5)
            pg.texto(MARGEN + sangria + 10, y0 + 22, str(sec["numero"]), "F2", 10.5, BLANCO, "c")
        if sec.get("regalo"):   # extra gratis: barra dorada y título en rojo (colores de la marca)
            pg.rect(MARGEN + sangria, y0 + 9, 4, sec["alto"] - 18, relleno=DORADO, radio=2)
        for i, l in enumerate(sec["titulo"]):
            pg.texto(MARGEN + sangria + sec["desplazo"], yy + i * 14, l, "F2", 11, ROJO if sec.get("regalo") else AZUL)
        yy += (len(sec["titulo"]) - 1) * 14 + 4
        for (txt, f, tam, col, antes, punto, extra) in sec["bloques"]:
            yy += antes + tam * 0.95
            if punto:
                pg.rect(MARGEN + sangria + 26, yy - tam * 0.5, 3.4, 3.4, relleno=ROJO, radio=1.7)
            pg.texto(MARGEN + sangria + 24 + extra, yy, txt, f, tam, col)
            yy += tam * 0.25

    def tarjeta(y: float, secciones: list[dict]) -> float:
        """Dibuja las secciones dentro de una tarjeta; si no caben en la página, sigue en otra tarjeta en la página siguiente."""
        i = 0
        while i < len(secciones):
            y = asegurar(secciones[i]["alto"] + 10, y)
            libre = H - 62 - y - 10
            j, usado = i, 0.0
            while j < len(secciones) and (j == i or usado + secciones[j]["alto"] <= libre):
                usado += secciones[j]["alto"]
                j += 1
            pg.rect(MARGEN, y, ancho_util, usado, relleno=BLANCO, borde=BORDE, radio=10)
            pg.rect(MARGEN, y + 14, 4, 20, relleno=ROJO)
            yy = y
            for k in range(i, j):
                pintar_seccion(secciones[k], yy, k == i)
                yy += secciones[k]["alto"]
            y += usado + 10
            i = j
            if i < len(secciones):
                y = nueva_pagina()
        return y

    items = datos["items"]
    y = asegurar(60, y)
    if len(items) == 1:
        it = items[0]
        pg.texto(MARGEN, y, "DETALLE DE LO QUE INCLUYE EL TRÁMITE", "F2", 9, AZUL)
        secs = [seccion(1, it["titulo"], it.get("inst"), it.get("desc"), incluye_con_pago(it.get("incluye"), bool(it.get("con_tasa"))), it.get("tiempo"), rotulo="QUÉ INCLUYE")]
        if it.get("destacado"):
            secs.append(seccion(None, "Extra gratis con este trámite", incluye=[it["destacado"]], regalo=True))
        y = tarjeta(y + 12, secs)
    else:
        f = fusionar_incluye([{"id": i, "lineas": it.get("incluye")} for i, it in enumerate(items)])
        if f["tasas"]:
            pago = linea_tasas(f["tasas"]) + PAGO_VARIOS
        else:
            pago = PAGO_TASA_GENERICA.replace("el trámite", "los trámites") if any(it.get("con_tasa") for it in items) else PAGO_SIN_PAGO_ESTADO
        pg.texto(MARGEN, y, "LO QUE INCLUYE TU COTIZACIÓN", "F2", 9, AZUL)
        secs = [seccion(None, "Pago de tus trámites", incluye=[pago])]
        for n, it in enumerate(items, 1):
            propias = next((g["lineas"] for g in f["grupos"] if g["ids"] == [n - 1]), [])
            secs.append(seccion(n, it["titulo"], it.get("inst"), it.get("desc"), propias, it.get("tiempo")))
        for g in f["grupos"]:
            if len(g["ids"]) > 1:   # algo que incluyen varios (no todos) de los trámites
                nums = [str(i + 1) for i in g["ids"]]
                secs.append(seccion(None, "En los trámites " + ", ".join(nums[:-1]) + " y " + nums[-1], incluye=g["lineas"]))
        if f["todos"]:
            secs.append(seccion(None, "En todos tus trámites", incluye=f["todos"]))
        extras: dict[str, list[str]] = {}   # cada extra una sola vez, con el trámite al que pertenece
        for n, it in enumerate(items, 1):
            if it.get("destacado"):
                extras.setdefault(it["destacado"], []).append(str(n))
        if len(extras) == 1:
            secs.append(seccion(None, "Extra gratis con estos trámites", incluye=list(extras), regalo=True))
        elif extras:
            secs.append(seccion(None, "Extras gratis con estos trámites",
                                incluye=[f"Trámite {' y '.join(ns)}: {d}" for d, ns in extras.items()], regalo=True))
        y = tarjeta(y + 12, secs)

    # nota breve bajo el último bloque
    y = asegurar(30, y + 4)
    for j, l in enumerate(ajustar("Montos estimados, sujetos a confirmación. Las tasas oficiales las fijan las instituciones y pueden cambiar. Válida hasta " + fecha_larga(datos["vence"]) + ", " + hora_texto(datos["vence"]), "F3", 8, ancho_util)):
        pg.texto(MARGEN, y + 8 + j * 10, l, "F3", 8, GRIS)

    # ---- pie en todas las páginas
    total = len(paginas)
    for i, p in enumerate(paginas, 1):
        p.linea(MARGEN, H - 40, W - MARGEN, H - 40)
        p.texto(MARGEN, H - 26, f"TramitaFácil RD · {c['sitio'].replace('https://', '')} · Cotización No. {datos['ref']}", "F1", 8, GRIS)
        p.texto(W - MARGEN, H - 26, f"Página {i} de {total}", "F1", 8, GRIS, "d")
    return _escribir(paginas, "Cotización TramitaFácil RD " + datos["ref"])


def referencia(fecha: datetime, clave: str) -> str:
    return "COT-" + fecha.strftime("%y%m%d") + "-" + hashlib.sha1(clave.encode()).hexdigest()[:4].upper()
