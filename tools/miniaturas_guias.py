"""
Miniaturas de las guías (assets/img/guias/mini/<slug>.jpg, 720x378): la foto de cada guía, recortada igual para todas.
Se usan en «Guías que lo explican» al final de la ficha de cada trámite. El degradado azul, la línea roja y la etiqueta del
tema los pone el CSS (.g-foto), así todas tienen el mismo diseño.

    python3 tools/miniaturas_guias.py            # todas las guías que tengan foto
    python3 tools/miniaturas_guias.py <slug>     # una sola

La foto sale de la guía: el <img src="/assets/img/guias/foto-….svg"> del archivo guia-<slug>.html (un SVG que lleva la foto dentro).
"""
from __future__ import annotations

import base64
import io
import re
import sys
from pathlib import Path

from PIL import Image

BASE = Path(__file__).resolve().parent.parent
SALIDA = BASE / "assets" / "img" / "guias" / "mini"
ANCHO, ALTO = 720, 378   # misma proporción que las tarjetas para compartir (1200x630)


def foto_de(slug: str) -> Image.Image | None:
    html = (BASE / f"guia-{slug}.html").read_text(encoding="utf-8")
    m = re.search(r'src="(/assets/img/guias/foto-[^"]+\.svg)"', html)
    if not m:
        return None
    svg = (BASE / m.group(1).lstrip("/")).read_text(encoding="utf-8")
    b = re.search(r'href="data:image/\w+;base64,([^"]+)"', svg)
    return Image.open(io.BytesIO(base64.b64decode(b.group(1)))).convert("RGB") if b else None


def recortar(im: Image.Image) -> Image.Image:
    """Llena el marco (recorte centrado, un poco hacia arriba para no cortar las caras) y lo baja al tamaño final."""
    w, h = im.size
    alto = round(w * ALTO / ANCHO)
    if alto > h:   # más ancha que el marco: recorta a los lados
        ancho = round(h * ANCHO / ALTO)
        x = (w - ancho) // 2
        return im.crop((x, 0, x + ancho, h)).resize((ANCHO, ALTO), Image.LANCZOS)
    y = round((h - alto) * 0.35)
    return im.crop((0, y, w, y + alto)).resize((ANCHO, ALTO), Image.LANCZOS)


def main(slugs: list[str]) -> None:
    SALIDA.mkdir(parents=True, exist_ok=True)
    if not slugs:
        slugs = sorted(p.stem[len("guia-"):] for p in BASE.glob("guia-*.html"))
    hechas = 0
    for s in slugs:
        foto = foto_de(s)
        if foto is None:
            print("sin foto:", s)
            continue
        recortar(foto).save(SALIDA / f"{s}.jpg", "JPEG", quality=82, optimize=True, progressive=True)
        hechas += 1
    print(f"✓ {hechas} miniaturas en {SALIDA.relative_to(BASE)}")


if __name__ == "__main__":
    main(sys.argv[1:])
