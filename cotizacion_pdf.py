"""
cotizacion_pdf.py — Cotización formal en PDF, sin librerías externas (solo Python estándar).

Escribe un PDF A4 con las fuentes básicas (Helvetica) y colores de la marca. Se usa desde
GET /cotizacion.pdf (app.py). Los anchos de letra están en ANCHOS (milésimas de punto) para
poder ajustar las líneas sin necesitar ninguna librería.
"""
from __future__ import annotations

import hashlib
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


def fecha_larga(d: datetime) -> str:
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def generar(datos: dict) -> bytes:
    """datos:
        nombre, fecha (datetime), ref, moneda, fmt (callable DOP->texto en la moneda), otras (callable DOP->texto de las otras monedas),
        items: [{titulo, personas, inst, desc, incluye, tiempo, total}],
        tasas, honorarios, itbis, express, envio, total, hoy, fin, pasos: [(titulo, detalle)], contacto: {whatsapp, email, sitio}, url
    """
    paginas: list[Pagina] = []
    pg = Pagina()
    paginas.append(pg)
    ancho_util = W - 2 * MARGEN

    # ---- encabezado
    pg.rect(0, 0, W, 104, relleno=AZUL)
    pg.rect(0, 100, W * 0.62, 4, relleno=ROJO)
    pg.rect(MARGEN, 28, 46, 46, relleno=BLANCO, radio=10)
    pg.rect(MARGEN, 68, 46, 6, relleno=ROJO)
    pg.texto(MARGEN + 23, 59, "TF", "F2", 22, AZUL, "c")
    pg.texto(MARGEN + 58, 50, "TramitaFácil", "F2", 21, BLANCO)
    pg.texto(MARGEN + 58 + ancho("TramitaFácil", "F2", 21), 50, " RD", "F2", 21, (1, 0.3, 0.37))
    pg.texto(MARGEN + 58, 66, "GESTORÍA DIGITAL DOMINICANA", "F1", 7.5, (0.78, 0.84, 0.92))
    pg.texto(W - MARGEN, 46, "COTIZACIÓN", "F2", 19, BLANCO, "d")
    pg.texto(W - MARGEN, 62, "Ref. " + datos["ref"], "F1", 9, (0.82, 0.88, 0.95), "d")
    pg.texto(W - MARGEN, 75, fecha_larga(datos["fecha"]), "F1", 9, (0.82, 0.88, 0.95), "d")
    pg.texto(W - MARGEN, 88, "Válida por 48 horas", "F2", 9, DORADO, "d")

    y = 128.0
    if datos.get("nombre"):
        pg.texto(MARGEN, y, "PREPARADA PARA", "F2", 7.5, GRIS)
        pg.texto(MARGEN, y + 15, datos["nombre"], "F2", 14, TINTA)
        y += 34
    pg.texto(MARGEN, y, "Todo en un solo lugar: te mostramos qué incluye cada trámite y cuánto cuesta, antes de empezar.", "F3", 9.5, GRIS)
    y += 22

    def nueva_pagina() -> float:
        nonlocal pg
        pg = Pagina(); paginas.append(pg)
        pg.rect(0, 0, W, 6, relleno=AZUL)
        pg.texto(MARGEN, 32, "TramitaFácil RD · Cotización " + datos["ref"], "F2", 9, GRIS)
        pg.linea(MARGEN, 40, W - MARGEN, 40)
        return 62.0

    def asegurar(alto: float, y_actual: float) -> float:
        return nueva_pagina() if y_actual + alto > H - 62 else y_actual

    # ---- trámites
    for n, it in enumerate(datos["items"], 1):
        sangria = 16.0
        interior = ancho_util - 2 * sangria
        precio_txt = datos["fmt"](it["total"])
        lineas_t = ajustar(it["titulo"] + (f"  ×{it['personas']} personas" if it["personas"] > 1 else ""), "F2", 12.5, interior - ancho(precio_txt, "F2", 12) - 34)
        bloques: list[tuple] = []   # (texto, fuente, tam, color, espacio antes, punto, sangría)
        if it.get("inst"):
            bloques += [(l, "F1", 8.5, GRIS, 3, False, 0) for l in ajustar("Se gestiona en: " + it["inst"], "F1", 8.5, interior - 24)]
        if it.get("desc"):
            bloques += [(l, "F1", 9.5, TINTA, 7 if i == 0 else 1.5, False, 0) for i, l in enumerate(ajustar(it["desc"], "F1", 9.5, interior - 24))]
        if it.get("incluye"):
            bloques.append(("QUÉ INCLUYE", "F2", 7.5, AZUL, 10, False, 0))
            for x in it["incluye"]:
                for i, l in enumerate(ajustar(x, "F1", 9.5, interior - 44)):
                    bloques.append((l, "F1", 9.5, TINTA, 3.5 if i == 0 else 1, i == 0, 14))
        if it.get("tiempo"):
            bloques += [(l, "F1", 9, GRIS, 9 if i == 0 else 1.5, False, 0) for i, l in enumerate(ajustar("Tiempo estimado: " + it["tiempo"], "F1", 9, interior - 24))]
        alto = 16 + len(lineas_t) * 15 + sum(b[4] + b[2] * 1.2 for b in bloques) + 14
        y = asegurar(alto + 10, y)
        pg.rect(MARGEN, y, ancho_util, alto, relleno=BLANCO, borde=BORDE, radio=10)
        pg.rect(MARGEN, y + 14, 4, 20, relleno=ROJO)
        yy = y + 16 + 11
        pg.rect(MARGEN + sangria, y + 12, 20, 20, relleno=AZUL, radio=5)
        pg.texto(MARGEN + sangria + 10, y + 26, str(n), "F2", 10.5, BLANCO, "c")
        for i, l in enumerate(lineas_t):
            pg.texto(MARGEN + sangria + 30, yy + i * 15, l, "F2", 12.5, AZUL)
        pg.texto(W - MARGEN - sangria, yy, precio_txt, "F2", 12, TINTA, "d")
        yy += (len(lineas_t) - 1) * 15 + 4
        for (txt, f, tam, col, antes, punto, extra) in bloques:
            yy += antes + tam * 0.95
            if punto:
                pg.rect(MARGEN + sangria + 26, yy - tam * 0.5, 3.4, 3.4, relleno=ROJO, radio=1.7)
            pg.texto(MARGEN + sangria + 24 + extra, yy, txt, f, tam, col)
            yy += tam * 0.25
        y += alto + 10

    # ---- resumen de precio
    filas = [("Tasas oficiales", datos["tasas"]), ("Honorarios de gestoría", datos["honorarios"]), (datos["itbis_rotulo"], datos["itbis"])]
    if datos.get("express"):
        filas.append(("Servicio Express", datos["express"]))
    if datos.get("envio"):
        filas.append(("Envío por mensajería (courier)", datos["envio"]))
    alto_res = 22 + len(filas) * 19 + 74 + 58
    y = asegurar(alto_res + 20, y + 6)
    pg.texto(MARGEN, y + 4, "RESUMEN DE PRECIO", "F2", 9, AZUL)
    y += 14
    pg.rect(MARGEN, y, ancho_util, alto_res, relleno=GRIS_CLARO, radio=10)
    yy = y + 24
    for rot, val in filas:
        pg.texto(MARGEN + 16, yy, rot, "F1", 10.5, GRIS)
        pg.texto(W - MARGEN - 16, yy, datos["fmt"](val), "F2", 10.5, TINTA, "d")
        yy += 19
    pg.linea(MARGEN + 16, yy - 6, W - MARGEN - 16, yy - 6, BORDE, 1)
    pg.texto(MARGEN + 16, yy + 22, "TOTAL ESTIMADO", "F2", 10.5, AZUL)
    pg.texto(W - MARGEN - 16, yy + 24, datos["fmt"](datos["total"]), "F2", 22, ROJO, "d")
    pg.texto(W - MARGEN - 16, yy + 41, "Equivalente aprox.: " + datos["otras"](datos["total"]), "F1", 8.5, GRIS, "d")
    yy += 56
    mitad = (ancho_util - 32 - 12) / 2
    for k, (rot, val) in enumerate((("Pago inicial (hoy, al empezar)", datos["hoy"]), ("Pago final (al entregar)", datos["fin"]))):
        bx = MARGEN + 16 + k * (mitad + 12)
        pg.rect(bx, yy, mitad, 44, relleno=BLANCO, borde=BORDE, radio=8)
        pg.texto(bx + 12, yy + 16, rot, "F1", 8.5, GRIS)
        pg.texto(bx + 12, yy + 35, datos["fmt"](val), "F2", 13, AZUL)
    y += alto_res + 22

    # ---- cómo avanza
    if datos.get("pasos"):
        alto_p = 20 + sum(len(ajustar(d, "F1", 9, ancho_util - 54)) * 11.5 + 20 for _, d in datos["pasos"]) + 6
        y = asegurar(alto_p + 16, y)
        pg.texto(MARGEN, y + 4, "CÓMO PAGAS Y QUÉ PASA DESPUÉS", "F2", 9, AZUL)
        y += 18
        for i, (t, d) in enumerate(datos["pasos"], 1):
            lineas = ajustar(d, "F1", 9, ancho_util - 54)
            pg.rect(MARGEN, y, 20, 20, relleno=(ROJO if i == len(datos["pasos"]) else AZUL), radio=10)
            pg.texto(MARGEN + 10, y + 14, str(i), "F2", 10, BLANCO, "c")
            pg.texto(MARGEN + 32, y + 9, t, "F2", 10, TINTA)
            for j, l in enumerate(lineas):
                pg.texto(MARGEN + 32, y + 22 + j * 11.5, l, "F1", 9, GRIS)
            y += len(lineas) * 11.5 + 20
        y += 6

    # ---- notas y contacto
    notas = ["Montos estimados, sujetos a confirmación. Las tasas oficiales las fijan las instituciones y pueden cambiar.",
             "Esta cotización está disponible durante 48 horas desde su fecha. Los precios en otras monedas son una referencia con la tasa del día.",
             "TramitaFácil RD es una empresa privada de gestoría. No somos una oficina del gobierno ni tenemos vínculo con ninguna institución pública; hacemos el trámite por ti, con tu autorización."]
    lin_notas = [ajustar(n, "F1", 8.5, ancho_util - 28) for n in notas]
    alto_n = 18 + sum(len(l) * 10.5 + 5 for l in lin_notas) + 60
    y = asegurar(alto_n + 10, y)
    pg.rect(MARGEN, y, ancho_util, alto_n, relleno=BLANCO, borde=BORDE, radio=10)
    yy = y + 18
    pg.texto(MARGEN + 14, yy, "IMPORTANTE", "F2", 8, AZUL)
    yy += 5
    for ls in lin_notas:
        for j, l in enumerate(ls):
            yy += 10.5
            pg.texto(MARGEN + 14, yy, l, "F1", 8.5, GRIS)
        yy += 5
    yy += 14
    c = datos["contacto"]
    pg.texto(MARGEN + 14, yy, "Para continuar:", "F2", 9.5, TINTA)
    pg.texto(MARGEN + 14 + ancho("Para continuar:  ", "F2", 9.5), yy, f"WhatsApp {c['whatsapp']}  ·  {c['email']}", "F1", 9.5, TINTA)
    yy += 14
    if datos.get("url"):
        pg.texto(MARGEN + 14, yy, "Confirma tu solicitud aquí: ", "F1", 9.5, GRIS)
        pg.texto(MARGEN + 14 + ancho("Confirma tu solicitud aquí: ", "F1", 9.5), yy, datos["url"].replace("https://", ""), "F2", 9.5, ROJO, enlace=datos["url"])

    # ---- pie en todas las páginas
    total = len(paginas)
    for i, p in enumerate(paginas, 1):
        p.linea(MARGEN, H - 40, W - MARGEN, H - 40)
        p.texto(MARGEN, H - 26, f"TramitaFácil RD · {c['sitio'].replace('https://', '')} · Todos tus trámites en un solo lugar", "F1", 8, GRIS)
        p.texto(W - MARGEN, H - 26, f"Página {i} de {total}", "F1", 8, GRIS, "d")
    return _escribir(paginas, "Cotización TramitaFácil RD " + datos["ref"])


def referencia(fecha: datetime, clave: str) -> str:
    return "COT-" + fecha.strftime("%y%m%d") + "-" + hashlib.sha1(clave.encode()).hexdigest()[:4].upper()
