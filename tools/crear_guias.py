"""
Crea guías con el mismo formato que las que ya existen (guia-<slug>.html) a partir de un archivo de contenido.

    python3 tools/crear_guias.py                 # genera/actualiza todas las de tools/guias_contenido/
    python3 tools/crear_guias.py <slug> [...]    # solo esas
    python3 tools/crear_guias.py --registrar     # además: línea en GUIAS (app.py), tarjeta en guias.html e imagen para compartir
    python3 tools/crear_guias.py <slug> --actualizar   # guía ya publicada: rehace el texto y el tiempo de lectura de su tarjeta

Cada guía es un archivo tools/guias_contenido/<slug>.py con un diccionario G (ver las que ya están como modelo).
El esqueleto (cabeza, estilos, scripts) se copia de guia-licencia-de-conducir-desde-el-exterior.html, así que si ese
esqueleto cambia, al volver a ejecutar esto las guías generadas lo siguen. Regla del sitio: solo se escribe una cifra
si se puede verificar en una fuente citada en la propia guía.
"""
from __future__ import annotations

import html as _html
import importlib.util
import re
import sys
from pathlib import Path
from urllib.parse import quote

BASE = Path(__file__).resolve().parent.parent
CONTENIDO = BASE / "tools" / "guias_contenido"
PLANTILLA = BASE / "guia-licencia-de-conducir-desde-el-exterior.html"

ORDINALES = ["Primera", "Segunda", "Tercera", "Cuarta", "Quinta", "Sexta", "Séptima", "Octava", "Novena", "Décima",
             "Undécima", "Duodécima", "Decimotercera"]
_SV = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{}</svg>'
ICONOS = {
    "pin": _SV.format('<path d="M12 21s-7-5.5-7-11a7 7 0 0 1 14 0c0 5.5-7 11-7 11z"/><circle cx="12" cy="10" r="2.6"/>'),
    "buscar": _SV.format('<circle cx="11" cy="11" r="7"/><path d="m20 20-3.8-3.8"/>'),
    "duda": _SV.format('<circle cx="12" cy="12" r="9"/><path d="M9.5 9.3A2.6 2.6 0 1 1 12 12.5V14"/><path d="M12 17.5v.01"/>'),
    "gente": _SV.format('<circle cx="9" cy="8" r="3.5"/><path d="M3 20c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5"/><path d="M16 5.2a3.5 3.5 0 0 1 0 5.6M18 14.8c1.7.7 3 2.3 3 5.2"/>'),
    "dinero": _SV.format('<path d="M3 7a2 2 0 0 1 2-2h13v3"/><path d="M3 7v10a2 2 0 0 0 2 2h16v-9H5a2 2 0 0 1-2-2z"/><path d="M17 14.5h.01"/>'),
    "ruta": _SV.format('<circle cx="6" cy="19" r="2.5"/><circle cx="18" cy="5" r="2.5"/><path d="M8.5 19H15a3.5 3.5 0 0 0 0-7H9a3.5 3.5 0 0 1 0-7h6.5"/>'),
    "alerta": _SV.format('<path d="M12 3 2.5 20h19z"/><path d="M12 10v4M12 17.5v.01"/>'),
    "casa": _SV.format('<path d="M3 21h18"/><path d="M5 21V8l7-5 7 5v13"/><path d="M9 21v-6h6v6"/>'),
    "doc": _SV.format('<path d="M6 2h8l5 5v15H6z"/><path d="M14 2v5h5"/><path d="M9 13h6M9 17h6"/>'),
    "enviar": _SV.format('<path d="M22 2 11 13"/><path d="M22 2 15 22l-4-9-9-4z"/>'),
    "idea": _SV.format('<path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 1 3.5 10.9c-.7.5-1 1.2-1.1 2.1H9.6c-.1-.9-.4-1.6-1.1-2.1A6 6 0 0 1 12 3z"/>'),
    "repetir": _SV.format('<path d="M21 12a9 9 0 1 1-2.6-6.4"/><path d="M21 3v6h-6"/>'),
    "libro": _SV.format('<path d="M7 3h11a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H7"/><path d="M7 3a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2"/><path d="M10 8h6"/>'),
    "reloj": _SV.format('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>'),
    "avion": _SV.format('<path d="M17.8 19.2 16 11l3.5-3.5a2.1 2.1 0 0 0-3-3L13 8 4.8 6.2 3.5 7.5l6.3 3.2-3.3 3.3-3-.5L2.5 14.9l3.6 1.5 1.5 3.6 1.4-1 -.5-3 3.3-3.3 3.2 6.3z"/>'),
    "empresa": _SV.format('<path d="M3 21h18"/><path d="M5 21V4h9v17"/><path d="M14 9h5v12"/><path d="M8 8h3M8 12h3M8 16h3"/>'),
    "coche": _SV.format('<path d="M5 16h14l-1.5-6.5A2 2 0 0 0 15.6 8H8.4a2 2 0 0 0-1.9 1.5z"/><path d="M3 16v3h3v-3M18 16v3h3v-3"/><path d="M7 12.5h.01M17 12.5h.01"/>'),
    "escudo": _SV.format('<path d="M12 3 4 6v6c0 4.5 3.2 7.8 8 9 4.8-1.2 8-4.5 8-9V6z"/><path d="m9 12 2.2 2.2L15.5 10"/>'),
}
RG_OK = _SV.format('<circle cx="12" cy="12" r="9"/><path d="m8.5 12.5 2.5 2.5 4.5-5.5"/>')
RG_USER = _SV.format('<circle cx="10" cy="8" r="3.5"/><path d="M4 20c0-3.3 2.7-5.5 6-5.5 1.5 0 2.9.5 4 1.3"/><path d="m15.5 18 2 2 3.5-4"/>')
RG_RELOJ = _SV.format('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>')
RG_RECIBO = _SV.format('<path d="M5 3h14v18l-2-1.5L15 21l-3-1.5L9 21l-2-1.5L5 21z"/><path d="M9 8h6M9 12h6"/>')
RG_EQUIPO = _SV.format('<circle cx="9" cy="8" r="3.5"/><path d="M3 20c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5"/><path d="m16 11 2 2 4-4"/>')
RG_AVISO = _SV.format('<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8v.01"/>')
RG_ICONOS = {"ok": RG_OK, "persona": RG_USER, "reloj": RG_RELOJ, "recibo": RG_RECIBO}
WA_SVG = re.search(r'<a class="cierre-wa-btn"[^>]*>(<svg.*?</svg>)', PLANTILLA.read_text(encoding="utf-8"), re.S).group(1)

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre",
         "diciembre"]


def esc(t: str) -> str:
    return _html.escape(t, quote=False)


def inline(t: str) -> str:
    """Texto con **negrita** y [enlaces](/ruta); todo lo demás se escapa."""
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", esc(t))
    return re.sub(r"\[([^\]]+)\]\((/[^)\s]*|https?://[^)\s]+)\)", r'<a href="\2">\1</a>', t)


def bloques(texto: str) -> str:
    """Párrafos, listas con «- », pasos con «1. » y subtítulos con «## » (líneas en blanco separan bloques)."""
    out = []
    for bloque in re.split(r"\n\s*\n", texto.strip()):
        lineas = [l.strip() for l in bloque.strip().split("\n") if l.strip()]
        if not lineas:
            continue
        if lineas[0].startswith("## "):
            out.append(f"<h3>{inline(lineas[0][3:])}</h3>")
            lineas = lineas[1:]
            if not lineas:
                continue
        if all(l.startswith("- ") for l in lineas):
            out.append("<ul>\n" + "\n".join(f"                <li>{inline(l[2:])}</li>" for l in lineas) + "\n            </ul>")
        elif all(re.match(r"\d+\. ", l) for l in lineas):
            out.append("<ol>\n" + "\n".join(f"                <li>{inline(re.sub(r'^\d+\. ', '', l))}</li>" for l in lineas) + "\n            </ol>")
        else:
            out.append(f"<p>{inline(' '.join(lineas))}</p>")
    return "\n            ".join(out)


def cabecera(n: int, titulo: str, sub: str, icono: str) -> str:
    return (f'<header class="legal-head"><span class="legal-dot" aria-hidden="true"></span><span class="legal-ord">{ORDINALES[n]}</span>'
            f'<span class="legal-sep" aria-hidden="true">·</span><span class="guia-ico" style="background:#002D62;color:#fff" aria-hidden="true">'
            f'{ICONOS[icono]}</span><span class="guia-txt"><h2>{esc(titulo)}</h2><span class="guia-sub">{esc(sub)}</span></span></header>')


def articulo(n: int, titulo: str, sub: str, icono: str, cuerpo: str) -> str:
    return (f'\n            <article id="s{n + 1}" class="legal-card texto-legal">\n                {cabecera(n, titulo, sub, icono)}\n'
            f'            {cuerpo}\n        \n            </article>')


def cargar(slug: str) -> dict:
    ruta = CONTENIDO / f"{slug}.py"
    spec = importlib.util.spec_from_file_location(f"guia_{slug.replace('-', '_')}", ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.G


def fecha_larga(iso: str) -> str:
    a, m, d = iso.split("-")
    return f"{int(d)} de {MESES[int(m) - 1]} de {a}"


def validar(slug: str, g: dict) -> list[str]:
    errores = []
    if len(g["desc"]) > 160:
        errores.append(f"desc de {len(g['desc'])} caracteres (máx. 160)")
    if len(g["title"]) > 70:
        errores.append(f"title de {len(g['title'])} caracteres (máx. 70)")
    if len(g["faq"]) < 5:
        errores.append("menos de 5 preguntas frecuentes")
    if not 4 <= len(g["secciones"]) <= 9:
        errores.append("secciones entre 4 y 9")
    if not g["fuentes"]:
        errores.append("sin fuentes")
    for s in g["secciones"]:
        if s["i"] not in ICONOS:
            errores.append(f"icono desconocido {s['i']}")
    import json
    cat = json.loads((BASE / "data" / "catalogo.json").read_text(encoding="utf-8"))["servicios"]
    for sid in g["servicios"]:
        if sid not in cat:
            errores.append(f"servicio inexistente {sid}")
    return errores


def render(slug: str, g: dict) -> str:
    plantilla = PLANTILLA.read_text(encoding="utf-8")
    p = plantilla
    # cabeza
    p = re.sub(r"<title>.*?</title>", f"<title>{esc(g['title'])}</title>", p, count=1, flags=re.S)
    p = re.sub(r'<meta name="description" content="[^"]*">', f'<meta name="description" content="{_html.escape(g["desc"])}">', p, count=1)
    p = re.sub(r'data-page="guia-[^"]*"', f'data-page="guia-{slug}"', p, count=1)
    # hero
    intro = "".join(f'<p class="text-slate-300 text-base sm:text-lg mt-4 max-w-3xl">{inline(t)}</p>' for t in g["intro"])
    hero = (f'<nav class="breadcrumb" aria-label="breadcrumb"><a href="/">Inicio</a><span>›</span><a href="/guias">Guías</a><span>›</span>'
            f'<span>{esc(g["bc"])}</span></nav>\n            <p class="legal-eyebrow-hero"><span></span>GUÍA · 2026</p>\n'
            f'            <h1 class="font-display text-3xl sm:text-5xl font-extrabold tracking-tight mt-3">{esc(g["h1"])}</h1>\n            {intro}\n        ')
    p = re.sub(r'<nav class="breadcrumb".*?(?=</div>\n    </section>)', lambda m: hero, p, count=1, flags=re.S)
    # cuerpo
    arts = []
    n = 0
    def _li(t: str) -> str:
        if "|" in t:
            k, v = t.split("|", 1)
            return f'<li><span class="guia-k">{esc(k)}</span>{inline(v)}</li>'
        return f"<li>{inline(t)}</li>"
    esencial = "".join(_li(t) for t in g["esencial"])
    arts.append(articulo(n, "Lo que necesitas saber antes de empezar", "Lo esencial, claro y sin rodeos.", "pin",
                         f'<div class="guia-dos">\n                <div>\n                    \n                    <ul>\n                        {esencial}\n                    </ul>\n                </div>\n                \n            </div>'))
    n += 1
    for s in g["secciones"]:
        arts.append(articulo(n, s["t"], s["s"], s["i"], bloques(s["c"])))
        n += 1
    faq = "\n".join(f'<details class="serv-faq"><summary>{esc(q)}</summary><p>{inline(a)}</p></details>' for q, a in g["faq"])
    arts.append(articulo(n, "Las dudas que todos nos preguntan", "Respuestas claras, sin letra pequeña.", "duda", faq))
    n += 1
    cierre = "\n".join(f"<p>{inline(t)}</p>" for t in g["cierre"])
    arts.append(articulo(n, g.get("cierre_t", "Llega con todo listo y sal sin contratiempos"), g.get("cierre_s", "Te preparamos antes de empezar."),
                         "gente", cierre + "\n"))
    n += 1
    arts.append('<div id="gOferta"></div>')   # la oferta (servicio básico + 10 %) la escribe app.py desde OFERTAS_GUIA
    fuentes = "\n".join(f'<li><a href="{_html.escape(u)}" target="_blank" rel="noopener nofollow">{esc(t)}</a> — {esc(d)}</li>' for t, u, d in g["fuentes"])
    fuentes_html = (f'<p>{inline(g["fuentes_intro"])} Última revisión: {fecha_larga(g["fecha"])}.</p>\n<ul>\n{fuentes}\n</ul>\n'
                    f'<p class="aviso-legal">{inline(g["aviso"])}</p>')
    arts.append(articulo(n, "Datos verificados, no inventados", "Las fuentes oficiales detrás de esta guía.", "libro", fuentes_html))
    # resumen + WhatsApp (se toma el de la plantilla y se cambian las filas)
    fin_plantilla = re.search(r'<article class="legal-card texto-legal"><style>.*?</article>', plantilla, re.S).group(0)
    estilo = re.search(r"<style>.*?</style>", fin_plantilla, re.S).group(0)
    filas = []
    for k, (dt, dd) in enumerate(g["resumen"]):
        ico = RG_ICONOS.get(g.get("resumen_iconos", ["ok", "persona", "reloj", "recibo"])[k] if k < 4 else "ok", RG_OK)
        filas.append(f'<div class="rg-row"><span class="rg-ico" aria-hidden="true">{ico}</span><div><dt>{esc(dt)}</dt><dd>{inline(dd)}</dd></div></div>')
    filas.append(f'<div class="rg-row rg-destacada"><span class="rg-ico" aria-hidden="true">{RG_EQUIPO}</span><div><dt>Con nosotros</dt><dd>{inline(g["con_nosotros"])}</dd></div></div>')
    wa = "https://api.whatsapp.com/send?phone=18492431206&text=" + quote(g["wa"], safe="")
    foto = ""
    if g.get("foto"):   # foto alusiva (SVG con fotografía) que llevan las guías del formato final
        src, alt = g["foto"]
        foto = (f'<img src="{_html.escape(src)}" alt="{_html.escape(alt)}" width="960" height="540" loading="lazy" decoding="async" '
                f'class="w-full rounded-xl border border-slate-200">')
    resumen = (f'<article class="legal-card texto-legal">{estilo}{foto}<div class="resumen-guia"><div class="rg-head"><h2>En resumen</h2></div><dl>{"".join(filas)}</dl>'
               f'<p class="rg-aviso">{RG_AVISO}<span>{esc(g["aviso_gestoria"])} con WhatsApp 24 horas en el +1 (849) 243-1206.</span></p></div>'
               f'<div class="cierre-wa"><div><h2>¿Pregunta, dudas o sugerencias?</h2><p>Escríbenos por WhatsApp. Atendemos las 24 horas.</p></div>'
               f'<a class="cierre-wa-btn" href="{wa}" target="_blank" rel="noopener">{WA_SVG}Escribir por WhatsApp</a></div></article>')
    arts.append(resumen)
    cuerpo = "".join(arts)
    p = re.sub(r'(<div class="legal-list">\n            ).*?(\n        </div>\n    </div></section>)', lambda m: m.group(1) + cuerpo + m.group(2), p, count=1, flags=re.S)
    p = re.sub(r'var t="[^"]*"', 'var t=' + '"' + g["chat"].replace('"', "'") + '"', p, count=1)
    return p


def minutos(texto_html: str) -> int:
    t = re.sub(r"<(style|script)[^>]*>.*?</(style|script)>", "", texto_html, flags=re.S)
    palabras = len(re.sub(r"<[^>]+>", " ", t).split())
    return max(3, round(palabras / 260))


def actualizar_tarjeta(slug: str, html: str) -> None:
    """Guía ya publicada con texto nuevo: la tarjeta de /guias conserva su título y su descripción; solo cambia el tiempo de lectura."""
    gh = (BASE / "guias.html").read_text(encoding="utf-8")
    m = re.search(r'<article class="cat-card gd-item"[^>]*>(?:(?!</article>).)*?href="/guias/%s".*?</article>' % re.escape(slug), gh, re.S)
    if not m:
        print("  (sin tarjeta en guias.html)")
        return
    nueva = re.sub(r"\d+ min de lectura", f"{minutos(html)} min de lectura", m.group(0), count=1)
    (BASE / "guias.html").write_text(gh.replace(m.group(0), nueva, 1), encoding="utf-8")


def registrar(slug: str, g: dict, html: str) -> None:
    # 1) GUIAS en app.py
    app = (BASE / "app.py").read_text(encoding="utf-8")
    if f'"{slug}": {{"fecha"' not in app:
        servicios = ", ".join(f'"{s}"' for s in g["servicios"])
        linea = f'    "{slug}": {{"fecha": "{g["fecha"]}",\n{" " * (len(slug) + 8)}"servicios": [{servicios}]}},\n'
        marca = "\n}\n\n\n# Páginas de servicio por país (P2)"
        assert marca in app, "no encuentro el final de GUIAS"
        app = app.replace(marca, "\n" + linea.rstrip("\n") + marca, 1)
        (BASE / "app.py").write_text(app, encoding="utf-8")
    # 2) tarjeta en guias.html
    gh = (BASE / "guias.html").read_text(encoding="utf-8")
    if f'href="/guias/{slug}"' not in gh:
        tema = g["tema"]
        etiqueta, icono = {"viajes": ("Viajes", "fa-passport"), "documentos": ("Documentos", "fa-file-lines"), "legal": ("Legal", "fa-scale-balanced"),
                           "vehiculos": ("Vehículos", "fa-car"), "propiedad": ("Propiedad", "fa-house-lock"),
                           "empresas": ("Empresas", "fa-briefcase")}[tema]
        d = g["fecha"].split("-")
        corta = f"{int(d[2])} {MESES[int(d[1]) - 1][:3]} {d[0]}"
        buscar = f'{g["h1"]} {g["resumen_tarjeta"]} {tema}'.lower()
        tarjeta = f'''            <article class="cat-card gd-item" data-tema="{tema}" data-buscar="{_html.escape(buscar)}">
                <div class="cat-top gd-top">
                    <span class="gd-tema"><i class="fa-solid {icono}" aria-hidden="true"></i>{etiqueta}</span>
                </div>
                <h3><a href="/guias/{slug}" class="hover:text-domBlue">{esc(g["h1"])}</a></h3>
                <p>{esc(g["resumen_tarjeta"])}</p>
                <div class="tiempo-chip"><i class="fa-regular fa-clock" aria-hidden="true"></i>{minutos(html)} min de lectura</div>
                <div class="cat-bottom gd-bottom">
                    <div class="cat-precio">Revisada el<strong>{corta}</strong></div>
                    <a class="cat-btn cat-btn-primary" href="/guias/{slug}">Leer guía</a>
                </div>
            </article>
'''
        k = gh.rindex("</article>\n") + len("</article>\n")
        gh = gh[:k] + tarjeta + gh[k:]
        if tema == "empresas" and 'data-f="empresas"' not in gh:
            gh = gh.replace('<button type="button" class="chip" data-f="propiedad">🏠 Propiedad</button>',
                            '<button type="button" class="chip" data-f="propiedad">🏠 Propiedad</button>\n                    <button type="button" class="chip" data-f="empresas">🏢 Empresas</button>', 1)
        (BASE / "guias.html").write_text(gh, encoding="utf-8")
    # 3) imagen para compartir
    jpg = BASE / "assets" / "img" / "guias" / f"{slug}.jpg"
    if not jpg.exists():
        import asyncio
        sys.path.insert(0, str(BASE / "tools"))
        from imagenes_guias import generar
        asyncio.run(generar(slug, g["og"][0], g["og"][1:]))


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    reg = "--registrar" in sys.argv
    actualizar = "--actualizar" in sys.argv   # guía ya publicada: solo cambia el texto y el tiempo de lectura en su tarjeta
    slugs = args or sorted(p.stem for p in CONTENIDO.glob("*.py") if not p.stem.startswith("_"))
    for slug in slugs:
        g = cargar(slug)
        err = validar(slug, g)
        if err:
            print("✗", slug, "→", "; ".join(err))
            continue
        h = render(slug, g)
        (BASE / f"guia-{slug}.html").write_text(h, encoding="utf-8")
        print("✓", f"guia-{slug}.html", f"({minutos(h)} min)")
        if actualizar:
            actualizar_tarjeta(slug, h)
        elif reg:
            registrar(slug, g, h)


if __name__ == "__main__":
    main()
