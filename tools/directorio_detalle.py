"""
Descarga el detalle público de cada trámite del Estado (gob.do) y lo guarda en data/directorio_detalle.json.

Alimenta las fichas /directorio/<trámite>: requisitos, tarifas, formas de pago, oficina y teléfono de la institución.
NO se copian las descripciones ni el paso a paso del portal (eso se consulta en gob.do, con el enlace de cada ficha):
solo datos de referencia, cortos. Para actualizar (después de tools/directorio_gobdo.py):

    python3 tools/directorio_detalle.py
    python3 manage.py build
"""
from __future__ import annotations

import concurrent.futures as cf
import html
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
LISTA = BASE / "data" / "directorio_estado.json"
SALIDA = BASE / "data" / "directorio_detalle.json"
API = "https://gob-do-api.www.gob.do/api/v1/portals/services/{slug}/slug"
RUIDO = re.compile(r"[\u200b\u200c\u200d\ufeff]")


def _limpio(texto, tope: int = 0) -> str:
    """Texto plano: sin etiquetas, sin espacios raros, con un solo espacio entre palabras (y recortado en una palabra entera)."""
    t = re.sub(r"<[^>]+>", " ", str(texto or ""))
    t = RUIDO.sub("", html.unescape(t)).replace("\xa0", " ")
    t = " ".join(t.split())
    if t.lower() in {"none", "null"}:
        return ""
    if tope and len(t) > tope:
        t = t[:tope].rsplit(" ", 1)[0].rstrip(" ,;:.") + "…"
    return t


def _hora(h) -> str:
    m = re.match(r"(\d{1,2}):(\d{2})", str(h or ""))
    return f"{int(m.group(1)):02d}:{m.group(2)}" if m else ""


def compactar(d: dict) -> dict:
    """Lo mínimo útil de la respuesta de gob.do para una ficha informativa."""
    inst = d.get("institution") or {}
    dir_ = _limpio(((inst.get("address") or {}).get("street")), 160)
    horas = [(_hora(s.get("hour_from")), _hora(s.get("hour_to"))) for s in (inst.get("schedules") or [])]
    horas = [h for h in horas if h[0] and h[1]]
    web = _limpio(inst.get("website"), 80).replace("http://", "").replace("https://", "").rstrip("/")
    reqs = sorted(d.get("requirements") or [], key=lambda r: int(((r.get("pivot") or {}).get("order")) or 0))
    requisitos, vistos = [], set()
    for r in reqs:
        t = _limpio(r.get("label") or r.get("name"), 320)
        if t and t.lower() not in vistos:
            vistos.add(t.lower())
            requisitos.append(t)
    tarifas, vistas = [], set()
    for concepto in d.get("prices") or []:
        for v in concepto.get("variations") or []:
            try:
                monto = float(v.get("price"))
            except (TypeError, ValueError):
                continue
            nombre = _limpio(v.get("description") or v.get("concept") or concepto.get("concept"), 110)
            if monto > 0 and (nombre, monto) not in vistas:
                vistas.add((nombre, monto))
                tarifas.append([nombre, monto])
    pagos = []
    for p in d.get("paymentmethods") or []:
        n = _limpio(p.get("name"))
        if n and n.upper() != "GRATIS" and n not in pagos:
            pagos.append(n)
    enlace = _limpio(d.get("link_access")).replace("\xa0", "")
    if not enlace.startswith("http"):
        enlace = ""
    objetivo = [t for t in (_limpio(x.get("name"), 90) for x in (d.get("service_targets") or [])) if t][:4]
    out = {
        "r": requisitos[:14],
        "t": [x for x in tarifas][:8],
        "p": pagos,
        "o": objetivo,
        "ti": _limpio((d.get("service_type") or {}).get("name")),
        "in": _limpio(inst.get("name"), 150),
        "ac": _limpio(inst.get("acronym"), 30),
        "di": dir_,
        "te": re.sub(r"\D", "", str(inst.get("phone") or ""))[:11],
        "we": web,
        "ho": [list(horas[0])] if horas else [],
        "en": enlace,
        "ci": int(str(d.get("allow_appointment")) == "1"),
        "fe": _limpio(d.get("updated_at"))[:10],
    }
    return {k: v for k, v in out.items() if v not in ("", [], 0)}


def _pedir(slug: str) -> dict:
    ultimo = None
    for intento in range(4):
        try:
            req = urllib.request.Request(API.format(slug=slug), headers={"User-Agent": "TramitaFacilRD-directorio/1.0 (+https://tramitafacilrd.com)"})
            with urllib.request.urlopen(req, timeout=60) as r:
                d = json.load(r)
            return d.get("data", d)
        except Exception as e:  # red o servidor del portal: se reintenta
            ultimo = e
            time.sleep(1.5 * (intento + 1))
    raise RuntimeError(f"{slug}: {ultimo}")


def construir(crudos: dict[str, dict], actualizado: str) -> dict:
    return {"fuente": "https://www.gob.do/servicios", "actualizado": actualizado,
            "tramites": {s: compactar(d) for s, d in sorted(crudos.items())}}


def main() -> None:
    lista = json.loads(LISTA.read_text(encoding="utf-8"))
    slugs = [f["slug"] for f in lista["servicios"]]
    crudos: dict[str, dict] = {}
    with cf.ThreadPoolExecutor(6) as ex:
        for slug, res in zip(slugs, ex.map(_pedir, slugs)):
            crudos[slug] = res
    datos = construir(crudos, lista.get("actualizado", ""))
    SALIDA.write_text(json.dumps(datos, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"✓ {len(datos['tramites'])} trámites → {SALIDA.relative_to(BASE)} ({SALIDA.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    sys.exit(main())
