"""
calculos.py — Lógica de negocio de TramitaFácil RD.

Funciones puras (sin Flask ni base de datos) para que se puedan probar
y reutilizar desde la API (app.py) y desde la consola (manage.py).
Los mismos cálculos existen en assets/js/script.js para que la página
funcione aunque se abra sin servidor.
"""
from __future__ import annotations

import json
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CATALOGO_PATH = BASE_DIR / "data" / "catalogo.json"
MONEDAS = ("DOP", "USD", "EUR")
PAISES_VALIDOS = ("rd", "us", "es", "ext", "mundo")
MODALIDADES = ("completo", "asesoria")


def cargar_catalogo(path: Path = CATALOGO_PATH) -> dict:
    """Lee data/catalogo.json (la única fuente de verdad de precios y textos)."""
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _tasas(catalogo: dict, tasas: dict | None) -> dict:
    base = {"DOP": 1.0, **catalogo["config"]["tasas_respaldo"]}
    if tasas:
        base.update({k: float(v) for k, v in tasas.items() if k in MONEDAS and v})
    return base


def normalizar_modalidad(modalidad: str | None) -> str:
    """Modalidad de contratación; cualquier valor desconocido cae en el trámite completo (compatibilidad)."""
    return "asesoria" if str(modalidad or "").strip().lower() in ("asesoria", "asesoría", "solo_asesoria") else "completo"


def precio(s: dict, cfg: dict, express: bool = False, envio: bool = False, modalidad: str = "completo") -> dict:
    """Precio en DOP. Completo: tasa + honorarios + ITBIS sobre los dos. Solo asesoría: el mismo
    honorario + ITBIS sobre ese honorario, sin tasa oficial, Express ni courier."""
    modalidad = normalizar_modalidad(modalidad)
    tax = 0 if modalidad == "asesoria" else s["tax"]
    base = tax + s["fee"]
    itbis = round(base * cfg.get("itbis", 0))
    final = base + itbis
    express = cfg.get("express_fee", 0) if express and modalidad == "completo" and not s.get("digital") else 0
    envio = cfg.get("delivery_fee", 0) if envio and modalidad == "completo" and not s.get("digital") else 0
    return {"tax": tax, "fee": s["fee"], "itbis": itbis, "final": final, "express": express, "envio": envio,
            "total": final + express + envio, "modalidad": modalidad}


def anticipo(total: float, tasas: float, honorarios: float | None = None) -> float:
    """Lo que se paga para empezar:
    - si las tasas son menores que los honorarios: todo menos los honorarios (tasas + ITBIS + extras);
      los honorarios se pagan al terminar;
    - si no: la mitad del total, o las tasas si son más (nunca se adelanta dinero propio a una institución).
    Después se ajusta a 40 %–60 % para que los dos pagos no queden muy desiguales (salvo una tasa mayor).
    Y siempre alcanza para la tasa oficial y el ITBIS completo: lo que no es nuestro se paga hoy y el resto, al recibir.
    Nunca más que el total."""
    if total is None:
        return None
    if honorarios is not None and (tasas or 0) < honorarios:
        ini = max(0, total - honorarios)
    else:
        ini = max(total / 2, tasas or 0)
    # ningún pago muy desigual: el inicial queda entre el 40 % y el 60 % del total,
    # salvo que la tasa oficial sola pase del 60 % (esa siempre se cobra al iniciar)
    ini = max(ini, total * 0.4)
    ini = min(ini, max(total * 0.6, tasas or 0))
    if honorarios is not None:
        ini = max(ini, total - honorarios)   # tasa oficial + ITBIS completo (+ Express y courier, si los hay)
    return round(min(total, ini), 2)


def pago_dividido(s: dict, cfg: dict, modalidad: str = "completo") -> dict:
    """Los dos pagos (sin Express ni courier), en pesos enteros: hoy y al recibir. En asesoría no hay tasa oficial."""
    p = precio(s, cfg, modalidad=modalidad)
    final = p["final"]
    hoy = anticipo(final, p["tax"], None if s.get("digital") else s["fee"])
    hoy = int(hoy + 0.5)   # redondeo hacia arriba en .5, igual que el navegador (Math.round)
    return {"total": final, "hoy": hoy, "resto": final - hoy}


def composicion(tramites: list, servicios: dict, cfg: dict) -> dict:
    """De qué está hecho el precio de un expediente: tasas oficiales, ITBIS y lo demás (honorarios y extras).
    El ITBIS se detecta comparando con el catálogo: los precios viejos, sin ITBIS, no lo llevan.
    Un trámite puesto a mano (sin servicio del catálogo) se toma como precio con ITBIS incluido."""
    tasas = itbis = honorarios = inicial = 0.0
    tasa_itbis = cfg.get("itbis", 0)
    for t in tramites:
        precio = t.get("precio")
        if precio is None:
            continue
        s = servicios.get(t.get("servicio_id") or "")
        if s and s.get("por_whatsapp"):   # precio acordado por WhatsApp: se toma como un trámite puesto a mano
            s = None
        if s:
            modalidad = normalizar_modalidad(t.get("modalidad") or ("asesoria" if "solo asesor" in str(t.get("titulo", "")).lower() else "completo"))
            tax = 0 if modalidad == "asesoria" else s["tax"]
            base = tax + s["fee"]
            imp = round(base * tasa_itbis)
            t_tasa = min(precio, tax)
            t_itbis = imp if precio >= base + imp - 1 else 0
            t_hon = min(s["fee"], max(0, precio - t_tasa - t_itbis))
            # pago inicial de este trámite (ver anticipo); los servicios digitales quedan fuera de la regla de honorarios
            t_ini = anticipo(precio, t_tasa, None if s.get("digital") else t_hon)
        else:
            t_tasa = 0
            t_itbis = round(precio * tasa_itbis / (1 + tasa_itbis)) if tasa_itbis else 0
            t_hon = precio - t_itbis
            t_ini = anticipo(precio, 0)          # puesto a mano: la mitad
        tasas += t_tasa
        itbis += t_itbis
        honorarios += t_hon
        inicial += t_ini
    return {"tasas": round(tasas, 2), "itbis": round(itbis, 2), "honorarios": round(honorarios, 2), "inicial": round(inicial, 2)}



def con_abogado(s: dict) -> bool:
    """Trámite «a determinar por WhatsApp» que lleva un abogado aliado (categoría «Legal con abogado»)."""
    return bool(s.get("por_whatsapp") and s.get("category") == "legal_abogado")


def aviso_por_whatsapp(servicios: list[dict]) -> str:
    """Mensaje cuando alguien intenta cotizar o pedir por la web un trámite sin precio publicado."""
    quien = "un abogado aliado revisa tu caso" if any(con_abogado(s) for s in servicios) else "te decimos el costo antes de empezar"
    return f"Ese trámite se cotiza por WhatsApp: escríbenos y {quien}."


def cotizar(catalogo: dict, servicio: str, express: bool = False, envio: bool = False,
            moneda: str = "DOP", tasas: dict | None = None, modalidad: str = "completo") -> dict:
    """Desglose de una cotización. Los montos base están en DOP."""
    servicios = catalogo["servicios"]
    if servicio not in servicios:
        raise ValueError(f"Servicio desconocido: {servicio}")
    moneda = (moneda or "DOP").upper()
    if moneda not in MONEDAS:
        raise ValueError(f"Moneda no soportada: {moneda}")

    cfg = catalogo["config"]
    s = servicios[servicio]
    if s.get("por_whatsapp"):   # sin precio publicado: se cotiza por WhatsApp
        raise ValueError(aviso_por_whatsapp([s]))
    # Un trámite digital (sin institución ni documentos físicos) no tiene Express ni courier.
    modalidad = normalizar_modalidad(modalidad)
    if s.get("digital") or modalidad == "asesoria":
        express = envio = False
    p = precio(s, cfg, express, envio, modalidad)
    extras = p["express"] + p["envio"]
    total_dop = p["total"]
    tasa = _tasas(catalogo, tasas)[moneda]
    decimales = 0 if moneda == "DOP" else 2

    def conv(v: float) -> float:
        return round(v * tasa, decimales)

    return {
        "servicio": servicio,
        "titulo": s["title"],
        "moneda": moneda,
        "tasa": tasa,
        "modalidad": modalidad,
        "tasas_oficiales": conv(p["tax"]),
        "honorarios": conv(s["fee"]),
        "itbis": conv(p["itbis"]),
        "express": conv(p["express"]),
        "envio": conv(p["envio"]),
        "extras": conv(extras),
        "total": conv(total_dop),
        "total_dop": total_dop,
    }


def calcular_ipi(valor: float, exencion: float) -> dict:
    """IPI anual estimado: 1 % sobre el excedente del umbral de exención."""
    if valor is None or valor <= 0:
        raise ValueError("El valor del inmueble debe ser mayor a 0.")
    if valor <= exencion:
        return {"exento": True, "excedente": 0.0, "ipi_anual": 0.0, "cuota_semestral": 0.0, "exencion": exencion}
    excedente = valor - exencion
    ipi = round(excedente * 0.01, 2)
    return {"exento": False, "excedente": round(excedente, 2), "ipi_anual": ipi,
            "cuota_semestral": round(ipi / 2, 2), "exencion": exencion}


def calcular_traspaso(valor: float, tasa: float = 0.02, cargos: float = 300) -> dict:
    """Traspaso vehicular estimado: 2 % del valor + cargos administrativos."""
    if valor is None or valor <= 0:
        raise ValueError("El valor del vehículo debe ser mayor a 0.")
    impuesto = round(valor * tasa, 2)
    return {"impuesto": impuesto, "cargos": cargos, "total": round(impuesto + cargos, 2)}


# Sin 0/O/1/I para que los clientes no se confundan al dictar el código.
_ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def generar_codigo(existe=lambda c: False, largo: int = 6) -> str:
    """Código de seguimiento único y difícil de adivinar, p. ej. RD-7KQ4MX."""
    for _ in range(50):
        codigo = "RD-" + "".join(secrets.choice(_ALFABETO) for _ in range(largo))
        if not existe(codigo):
            return codigo
    raise RuntimeError("No se pudo generar un código único.")


def nombre_publico(nombre: str) -> str:
    """'Juan Pérez Gómez' -> 'Juan P.' (no exponemos nombres completos en el rastreo)."""
    partes = (nombre or "").split()
    if not partes:
        return "Cliente"
    return partes[0] if len(partes) == 1 else f"{partes[0]} {partes[1][0]}."
