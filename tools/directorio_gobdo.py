"""
Descarga la lista de trámites del portal del Estado (gob.do) y la guarda en data/directorio_estado.json.

Esa lista alimenta la página /directorio. Solo se guardan datos de referencia (nombre, institución, sector,
canales y costo oficial): no se copian las descripciones. Se usa la misma API pública que carga la página
gob.do/servicios. Para actualizarla:

    python3 tools/directorio_gobdo.py
    python3 tools/directorio_detalle.py     # requisitos, tarifas y oficina de cada ficha /directorio/<trámite>
    python3 manage.py build

Se dejan fuera los trámites que TramitaFácil RD no ofrece (armas de fuego, visas diplomáticas).
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
SALIDA = BASE / "data" / "directorio_estado.json"
API = "https://gob-do-api.www.gob.do/api/v2/portals/services?web_mode=0&phone_mode=0&person_mode=0&page={p}&perPage=100"
EXCLUIR = re.compile(r"\barmas?\b|explosiv|munici[oó]n|diplom[aá]tic", re.I)
# El portal los lista con precio 0, pero en sus requisitos piden pagar una tarifa (revisado uno por uno en el detalle de cada servicio).
# Para estos no decimos «Gratis»: la página muestra «Por confirmar» y el costo se consulta por WhatsApp.
COSTO_POR_CONFIRMAR = {
    "matriculacion-de-registro-mercantil-eirl",
    "convalidacion-de-asignaturas", "homologacion-de-titulo", "revalida-de-titulo", "liberacion-liceo-experimental",
    "credenciales-de-examen-de-corredores-de-valores-licencia-nueva",
    "credencial-de-examen-de-corredores-de-valores-representante-nuevorenovacion",
    "importacion-materia-prima-para-la-elaboracion-de-productos-veterinarios",
}


def _pedir(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "TramitaFacilRD-directorio/1.0 (+https://tramitafacilrd.com)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def _costo(servicio: dict) -> tuple[float | None, float | None, int]:
    """(mínimo, máximo, varias). El portal agrupa los precios en opciones y cada opción puede traer varias tarifas
    (regular/expreso, foto, por documento…): si hay más de una, no se puede decir «cuesta X», así que se marca `varias`."""
    precios, varias = [], 0
    for concepto in servicio.get("price") or []:
        tarifas = concepto.get("variations") or []
        varias = varias or int(len(tarifas) > 1)
        for v in tarifas:
            try:
                precios.append(float(v.get("price")))
            except (TypeError, ValueError):
                pass
    return (min(precios), max(precios), varias) if precios else (None, None, 0)


def main() -> None:
    crudo, pagina, ultima = [], 1, 1
    while pagina <= ultima:
        datos = _pedir(API.format(p=pagina))
        crudo += datos["data"]
        ultima = datos["meta"]["last_page"]
        pagina += 1
        time.sleep(0.5)   # sin saturar el portal
    vistos, filas = set(), []
    for s in crudo:
        if s["slug"] in vistos or EXCLUIR.search(s["service_name"]):
            continue
        vistos.add(s["slug"])
        minimo, maximo, varias = _costo(s)
        if s["slug"] in COSTO_POR_CONFIRMAR:
            minimo, maximo, varias = None, None, 0
        filas.append({
            "n": re.sub(r"\s+", " ", s["service_name"]).strip(),
            "i": s.get("institution_acronym") or "",
            "s": (s.get("area_service") or {}).get("name") or "Otros",
            "w": int(bool(s.get("is_web_mode"))), "t": int(bool(s.get("is_phone_mode"))), "p": int(bool(s.get("is_person_mode"))),
            "min": minimo, "max": maximo, "m": varias, "v": s.get("visited") or 0, "slug": s["slug"],
        })
    filas.sort(key=lambda f: (-f["v"], f["n"]))
    SALIDA.write_text(json.dumps({"fuente": "https://www.gob.do/servicios", "actualizado": date.today().isoformat(),
                                  "servicios": filas}, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"✓ {len(filas)} trámites guardados en {SALIDA.relative_to(BASE)} (de {len(crudo)} en el portal)")


if __name__ == "__main__":
    sys.exit(main())
