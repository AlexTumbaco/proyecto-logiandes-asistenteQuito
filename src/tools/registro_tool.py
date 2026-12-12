"""Registra en texto el despacho apto de la conversación."""

from datetime import datetime
from math import isfinite
from threading import Lock

from langchain_core.tools import tool

from src.config import FLOTA, REGISTRO_PATH
from src.tools.rutas_tool import CONVERSACION_DESPACHO, ULTIMO_PLAN, parse_fecha

_LOCK_REGISTRO = Lock()
_METRICAS = ("km_totales", "duracion_estimada", "costo_estimado")


def _texto_valido(valor) -> bool:
    return isinstance(valor, str) and bool(valor.strip()) and not any(c in valor for c in "\r\n|")


def _numero_positivo(valor) -> bool:
    if isinstance(valor, bool):
        return False
    try:
        numero = float(valor)
    except (TypeError, ValueError, OverflowError):
        return False
    return isfinite(numero) and numero > 0


def validar_despacho(datos: dict) -> list[str]:
    """Identifica campos obligatorios ausentes o inválidos."""
    faltan = []
    if parse_fecha(datos.get("fecha")) is None:
        faltan.append("fecha (formato AAAA-MM-DD)")
    if str(datos.get("camion_asignado", "")).strip().upper() not in FLOTA:
        faltan.append("camion_asignado (LA-01, LA-02 o LA-03)")
    if not _texto_valido(datos.get("nombre_conductor")):
        faltan.append("nombre_conductor")

    mercados = datos.get("mercados_en_orden")
    cajas = datos.get("cajas_por_mercado")
    if not isinstance(mercados, list) or not mercados or not all(map(_texto_valido, mercados)):
        faltan.append("mercados_en_orden (nombres válidos)")
    if not isinstance(cajas, list) or not cajas or any(type(n) is not int or n <= 0 for n in cajas):
        faltan.append("cajas_por_mercado (cantidades enteras mayores que cero)")
    elif isinstance(mercados, list) and len(mercados) != len(cajas):
        faltan.append("cajas_por_mercado (una cantidad por cada mercado)")

    faltan.extend(campo for campo in _METRICAS if not _numero_positivo(datos.get(campo)))
    return faltan


def _siguiente_id(ruta) -> str:
    mayor = 0
    if ruta.exists():
        with ruta.open(encoding="utf-8") as archivo:
            for linea in archivo:
                prefijo = linea.partition("|")[0].strip()
                numero = prefijo.removeprefix("DSP-")
                if prefijo.startswith("DSP-") and numero.isdecimal():
                    mayor = max(mayor, int(numero))
    return f"DSP-{mayor + 1:04d}"


def registrar_despacho_en_archivo(datos: dict, ruta=REGISTRO_PATH) -> str:
    faltan = validar_despacho(datos)
    if faltan:
        return "NO SE PUEDE REGISTRAR EL DESPACHO. Faltan o son inválidos: " + ", ".join(faltan)

    fecha = parse_fecha(datos["fecha"]).isoformat()
    camion = datos["camion_asignado"].strip().upper()
    conductor = datos["nombre_conductor"].strip()
    cajas = datos["cajas_por_mercado"]
    mercados = " > ".join(f"{m.strip()} ({c} cajas)" for m, c in zip(datos["mercados_en_orden"], cajas))
    ruta.parent.mkdir(parents=True, exist_ok=True)

    with _LOCK_REGISTRO:
        rid = _siguiente_id(ruta)
        linea = (
            f"{rid} | {datetime.now():%Y-%m-%d %H:%M:%S} | {fecha} | {camion} | {conductor} | "
            f"{mercados} | {sum(cajas)} cajas | {float(datos['km_totales']):.1f} km | "
            f"{float(datos['duracion_estimada']):.2f} h | USD {float(datos['costo_estimado']):.2f}"
        )
        with ruta.open("a", encoding="utf-8") as archivo:
            archivo.write(linea + "\n")

    return f"Despacho registrado con ID {rid}: {linea}"


@tool
def registrar_despacho(
    fecha: str = "",
    camion_asignado: str = "",
    nombre_conductor: str = "",
    mercados_en_orden: list[str] | None = None,
    cajas_por_mercado: list[int] | None = None,
    km_totales: float = 0,
    duracion_estimada: float = 0,
    costo_estimado: float = 0,
) -> str:
    """Registra el último plan apto de esta conversación.

    Pide el nombre del conductor al usuario. Si el plan es de flota, pide también
    el código del camión que quiere registrar. Las demás cifras salen del plan
    guardado, incluso cuando se envían como argumentos.
    """
    vigente = ULTIMO_PLAN.get(CONVERSACION_DESPACHO.get())
    if vigente is None:
        return "NO SE PUEDE REGISTRAR EL DESPACHO. Primero calcula la ruta en esta conversación."
    if not vigente["apto"]:
        return "NO SE PUEDE REGISTRAR EL DESPACHO. Corrige los avisos del plan y vuelve a calcular."

    camiones = vigente["camiones"]
    camion = camion_asignado.strip().upper()
    if vigente["modo"] == "individual" and not camion:
        camion = next(iter(camiones))
    if camion not in camiones:
        codigos = ", ".join(camiones)
        return f"NO SE PUEDE REGISTRAR EL DESPACHO. Elige un camión de este plan: {codigos}."

    return registrar_despacho_en_archivo({**camiones[camion], "nombre_conductor": nombre_conductor})
