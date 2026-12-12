"""Tool de rutas (CVRP): Dijkstra sobre el grafo de calles + Clarke-Wright + 2-opt + búsqueda local con restricciones.
El LLM NUNCA calcula distancias: este módulo es la única fuente de km, minutos y costos."""
import itertools
import time
from contextvars import ContextVar
from datetime import date, datetime
from functools import lru_cache
from math import isfinite

import networkx as nx
import osmnx as ox
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from src.config import (A_LIVIANO_EXTRA, A_LIVIANO_MAX_CAJAS, A_VENTANAS, B_PICO, CAPACIDAD_MAX, CIERRE_TUNEL_24_MAYO,
                        COSTO_HORA, COSTO_KM, COSTO_VIAJE, DESCARGA_BASE_MIN, DESCARGA_MIN_POR_10, FERIADOS_QUITO_2026,
                        FLOTA, GRAFO_PATH, MAPA_PATH,
                        MAX_ESPERA_MIN, MAX_JORNADA_MIN, MAX_VIAJE_MIN, MULTA_PLACA, MULTA_ZONA_A, PYP_DIGITOS,
                        PYP_HORARIOS, VEL_A, VEL_B, VEL_B_PICO, VEL_C, VEL_VIA_RAPIDA, hhmm, norm, parse_hora, zona_de)
from src.agents.lugares_agent import coordenadas_planta, formatear_resolucion, resolver_lugar
from src.tools.mapa_tool import dibujar_mapa, texto_tramo_pico

# --- grafo
_G = None


def cargar_grafo(ruta=GRAFO_PATH):
    """Carga el .graphml (sin internet) y se queda con la componente fuertemente conexa:
    así siempre existe camino entre cualquier par de nodos."""
    global _G
    if _G is None:
        _G = ox.truncate.largest_component(ox.load_graphml(ruta), strongly=True)
    return _G


def nodos_mas_cercanos(G, puntos: list[tuple[float, float]]) -> list[int]:
    """puntos = [(lat, lon)]. Une cada mercado con su intersección más cercana."""
    return list(ox.distance.nearest_nodes(G, X=[p[1] for p in puntos], Y=[p[0] for p in puntos]))


def matriz_distancias(G, nodos: list[int]) -> list[list[float]]:
    """Matriz D[i][j] en METROS con Dijkstra (peso = longitud de la calle)."""
    D = []
    for src in nodos:
        dist = nx.single_source_dijkstra_path_length(G, src, weight="length")
        D.append([dist[dst] for dst in nodos])
    return D


# --- heuristica
def costo_ruta(D, ruta: list[int]) -> float:
    """Distancia de planta(0) -> ruta -> planta."""
    pts = [0] + ruta + [0]
    return sum(D[a][b] for a, b in zip(pts, pts[1:]))


def clarke_wright(D, demanda: dict[int, int], capacidad: int) -> list[list[int]]:
    """Ahorros de Clarke-Wright: empieza con un viaje por mercado y los une cuando ahorra km y cabe en el camión."""
    rutas = {i: [i] for i in demanda}
    donde = {i: i for i in demanda}
    ahorros = sorted(((D[i][0] + D[0][j] - D[i][j], i, j) for i in demanda for j in demanda if i != j), reverse=True)
    for s, i, j in ahorros:
        if s <= 0:
            break
        ri, rj = donde[i], donde[j]
        if ri == rj or rutas[ri][-1] != i or rutas[rj][0] != j:
            continue
        if sum(demanda[x] for x in rutas[ri] + rutas[rj]) > capacidad:
            continue
        rutas[ri] = rutas[ri] + rutas[rj]
        for x in rutas[rj]:
            donde[x] = ri
        del rutas[rj]
    return list(rutas.values())


def dos_opt(D, ruta: list[int]) -> list[int]:
    """Mejora un viaje invirtiendo tramos mientras acorte la distancia (TSP local)."""
    mejor, mejora = ruta[:], True
    while mejora:
        mejora = False
        for i in range(len(mejor) - 1):
            for j in range(i + 1, len(mejor)):
                nueva = mejor[:i] + mejor[i:j + 1][::-1] + mejor[j + 1:]
                if costo_ruta(D, nueva) < costo_ruta(D, mejor) - 1e-6:
                    mejor, mejora = nueva, True
    return mejor


def heuristica_distancia(D, demanda, capacidad) -> list[list[int]]:
    """Clarke-Wright + 2-opt, pensando SOLO en distancia (sirve para comparar con fuerza bruta)."""
    return [dos_opt(D, r) for r in clarke_wright(D, demanda, capacidad)]


def exacto_fuerza_bruta(D, demanda: dict[int, int], capacidad: int) -> tuple[float, list[list[int]]]:
    """Solución ÓPTIMA: prueba todas las particiones de mercados en viajes y todos los órdenes (solo ≤ 7 mercados)."""
    ids = list(demanda)
    if len(ids) > 7:
        raise ValueError("Fuerza bruta solo con 7 mercados o menos.")
    cache = {}

    def mejor_orden(grupo):
        g = tuple(sorted(grupo))
        if g not in cache:
            cache[g] = min(((costo_ruta(D, list(p)), list(p)) for p in itertools.permutations(g)))
        return cache[g]

    def particiones(lst):
        if not lst:
            yield []
            return
        primero, resto = lst[0], lst[1:]
        for p in particiones(resto):
            yield [[primero]] + p
            for i in range(len(p)):
                yield p[:i] + [[primero] + p[i]] + p[i + 1:]

    mejor = (float("inf"), [])
    for part in particiones(ids):
        if any(sum(demanda[x] for x in g) > capacidad for g in part):
            continue
        sol = [mejor_orden(g) for g in part]
        total = sum(c for c, _ in sol)
        if total < mejor[0]:
            mejor = (total, [r for _, r in sol])
    return mejor


# --- restricciones
def _en_pico_b(t):
    return any(a <= t % 1440 < b for a, b in B_PICO)


def _vel_zona(z, t):
    return VEL_A if z == "A" else (VEL_B_PICO if _en_pico_b(t) else VEL_B) if z == "B" else VEL_C


def vel_tramo(z_origen, z_destino, t):
    """km/h del tramo: el más lento de las dos zonas (criterio conservador, sección 6 del reglamento)."""
    return min(_vel_zona(z_origen, t), _vel_zona(z_destino, t))


def duracion_descarga(cajas: int) -> float:
    return DESCARGA_BASE_MIN + DESCARGA_MIN_POR_10 * cajas / 10


def inicio_descarga(zona, tipo, cajas, t_llegada, dur):
    """Devuelve el minuto en que puede empezar a descargar (espera un poco si llegó antes de la ventana) o None si no se puede."""
    if zona == "A":
        ventanas = list(A_VENTANAS) + ([A_LIVIANO_EXTRA] if tipo == "liviano" and cajas <= A_LIVIANO_MAX_CAJAS else [])
        for ini, fin in sorted(ventanas):
            inicio = max(t_llegada, ini)
            if inicio + dur <= fin and inicio - t_llegada <= MAX_ESPERA_MIN:
                return inicio
        return None
    if zona == "B":
        inicio, cambio = t_llegada, True
        while cambio:
            cambio = False
            for a, b in B_PICO:
                if inicio < b and inicio + dur > a:     # se solaparía con la hora pico
                    inicio, cambio = b, True
        return inicio
    return t_llegada


def parse_fecha(texto: str) -> date | None:
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(str(texto).strip(), fmt).date()
        except ValueError:
            continue
    return None


def restriccion_placa(placa: str, fecha: date | None, ini: float, fin: float) -> bool:
    """True si ese camión no puede circular en zonas A/B entre ini y fin (pico y placa de carga, sección 5)."""
    if fecha is None or not placa or fecha.weekday() > 4 or fecha.isoformat() in FERIADOS_QUITO_2026:
        return False
    ultimo = int([c for c in placa if c.isdigit()][-1])
    if ultimo not in PYP_DIGITOS[fecha.weekday()]:
        return False
    return any(ini < b and fin > a for a, b in PYP_HORARIOS)


# Las únicas avenidas identificadas por nombre en el reglamento son de Zona B.
_AVENIDAS_ZONA_B = {
    "amazonas": "Avenida Amazonas", "rio amazonas": "Avenida Amazonas",
    "10 de agosto": "Avenida 10 de Agosto", "6 de diciembre": "Avenida 6 de Diciembre",
    "patria": "Avenida Patria",
}
_VIAS_RAPIDAS = {
    "avenida simon bolivar", "av simon bolivar", "autopista general ruminahui",
    "avenida maldonado", "av maldonado", "avenida pedro vicente maldonado", "av pedro vicente maldonado",
}


def _nombres_via(nombres):
    if isinstance(nombres, str):
        nombres = [nombres]
    return tuple(" ".join(norm(nombre).split()) for nombre in nombres or ())


def _avenida_restringida(nombres):
    for clave in nombres:
        for prefijo in ("paso elevado ", "viaducto ", "avenida ", "av "):
            clave = clave.removeprefix(prefijo)
        if clave in _AVENIDAS_ZONA_B:
            return _AVENIDAS_ZONA_B[clave]
    return None


def _es_tunel_24_de_mayo(arista):
    return arista.get("tunnel") == "yes" and "avenida 24 de mayo" in _nombres_via(arista.get("name"))


def _perfil_por_trayecto(G, nodos, caminos):
    @lru_cache(maxsize=None)
    def habilitada(u, v, clave):
        return not _es_tunel_24_de_mayo(G[u][v][clave])

    sin_tunel = nx.subgraph_view(G, filter_edge=habilitada)

    @lru_cache(maxsize=None)
    def perfil(origen, destino, evitar_tunel=False):
        red = sin_tunel if evitar_tunel else G
        try:
            camino = nx.shortest_path(red, nodos[origen], nodos[destino], weight="length")
        except nx.NetworkXNoPath:
            return None
        clave = (origen, destino, True) if evitar_tunel else (origen, destino)
        caminos[clave] = camino
        aristas = []
        metros_rapidos = 0.0
        for u, v in zip(camino, camino[1:]):
            arista = min(red[u][v].values(), key=lambda a: a["length"])
            nombres = _nombres_via(arista.get("name"))
            rapida = any(nombre in _VIAS_RAPIDAS for nombre in nombres)
            metros = arista["length"]
            if rapida:
                metros_rapidos += metros
            aristas.append((u, v, metros, rapida, _avenida_restringida(nombres), _es_tunel_24_de_mayo(arista)))
        return aristas, metros_rapidos

    return perfil


def _minutos_trayecto(ctx, origen, destino, inicio):
    zonas = ctx["zonas"]
    velocidad = vel_tramo(zonas[origen], zonas[destino], inicio)
    _, rapidos = ctx["perfil_vial"](origen, destino)
    regulares = max(0, ctx["D"][origen][destino] - rapidos)
    return (regulares / 1000 / velocidad + rapidos / 1000 / VEL_VIA_RAPIDA) * 60


def _trayecto(ctx, origen, destino, inicio):
    """Devuelve distancia, minutos, uso de desvío y un posible aviso vial."""
    metros = ctx["D"][origen][destino]
    minutos = _minutos_trayecto(ctx, origen, destino, inicio)
    if ctx["tipo"] != "mediano" or inicio + minutos <= CIERRE_TUNEL_24_MAYO:
        return metros, minutos, False, None
    aristas, _ = ctx["perfil_vial"](origen, destino)
    velocidad = vel_tramo(ctx["zonas"][origen], ctx["zonas"][destino], inicio)
    paso = inicio
    for _, _, longitud, rapida, _, tunel in aristas:
        paso += longitud / 1000 / (VEL_VIA_RAPIDA if rapida else velocidad) * 60
        if not tunel or paso <= CIERRE_TUNEL_24_MAYO:
            continue
        alternativo = ctx["perfil_vial"](origen, destino, True)
        if alternativo is None:
            return metros, minutos, False, (
                "El camión mediano alcanzaría el túnel de la Av. 24 de Mayo después de las 09:00 "
                "y el grafo no ofrece un desvío sin ese túnel."
            )
        tramos, rapidos = alternativo
        metros = sum(a[2] for a in tramos)
        minutos = ((metros - rapidos) / velocidad + rapidos / VEL_VIA_RAPIDA) * 60 / 1000
        return metros, minutos, True, None
    return metros, minutos, False, None


def _tramos_con_pico_placa(aristas, placa, fecha, inicio, velocidad):
    """Estima los horarios sucesivos con la misma velocidad que usa el viaje."""
    salida = inicio
    tramos = []
    for u, v, metros, rapida, avenida, _ in aristas:
        entrada = salida
        salida += metros / 1000 / (VEL_VIA_RAPIDA if rapida else velocidad) * 60
        if not avenida or salida <= entrada or not restriccion_placa(placa, fecha, entrada, salida):
            continue
        if (tramos and tramos[-1]["avenida"] == avenida and tramos[-1]["fin"] == entrada
                and tramos[-1]["nodos"][-1] == u):
            tramos[-1]["fin"] = salida
            tramos[-1]["nodos"].append(v)
        else:
            tramos.append({"avenida": avenida, "ini": entrada, "fin": salida, "nodos": [u, v]})
    return tramos


def _advertir_pico_por_tramo(plan, camion, ctx):
    placa = FLOTA[camion]["placa"]
    fecha, zonas = ctx["fecha"], ctx["zonas"]
    por_viaje = {a["viaje"]: a for a in plan["violaciones"] if a["tipo"] == "pico_y_placa"}
    for viaje in plan["viajes"]:
        if not restriccion_placa(placa, fecha, viaje["salida"], viaje["regreso"]):
            continue
        origen, salida = 0, viaje["salida"]
        retorno = {"idx": 0, "llegada": viaje["regreso"], "salida": viaje["regreso"]}
        tramos = []
        for parada in [*viaje["paradas"], retorno]:
            destino, llegada = parada["idx"], parada["llegada"]
            if restriccion_placa(placa, fecha, salida, llegada):
                if (origen, destino) in viaje.get("desvios", ()):
                    aristas, _ = ctx["perfil_vial"](origen, destino, True)
                else:
                    aristas, _ = ctx["perfil_vial"](origen, destino)
                velocidad = vel_tramo(zonas[origen], zonas[destino], salida)
                tramos.extend(_tramos_con_pico_placa(aristas, placa, fecha, salida, velocidad))
            origen, salida = destino, parada["salida"]
        if not tramos:
            continue
        nro = viaje["nro"]
        pases = ", ".join(texto_tramo_pico(t) for t in tramos)
        detalle = (f"Viaje {nro}: la placa {placa} no puede circular por estos tramos de Zona B el "
                   f"{fecha.isoformat()}. Paso estimado: {pases}. Multa USD {MULTA_PLACA}.")
        if nro in por_viaje:
            alerta = por_viaje[nro]
            alerta["detalle"] += f" También circularía por estos tramos de Zona B el {fecha.isoformat()}: {pases}."
        else:
            alerta = {"tipo": "pico_y_placa", "viaje": nro, "detalle": detalle, "multa": MULTA_PLACA}
            plan["violaciones"].append(alerta)
        alerta.update(camion=camion, tramos=tramos)


def _sugerencia_pico(plan, fecha, camion, ocupados=()):
    """Sugiere un camión para la carga del viaje más cargado y la franja completa."""
    if not any(a["tipo"] == "pico_y_placa" for a in plan["violaciones"]):
        return None
    capacidad = max(v["cajas"] for v in plan["viajes"])
    inicio = plan["viajes"][0]["salida"]
    return [codigo for codigo, info in FLOTA.items()
            if codigo != camion and codigo not in ocupados and info["capacidad"] >= capacidad
            and not restriccion_placa(info["placa"], fecha, inicio, plan["regreso"])]


def _texto_alternativas(codigos):
    if not codigos:
        return "Puedes cambiar la hora o el día. Entre los camiones sin asignación no se encontró otro compatible por carga y placa."
    lista = ", ".join(f"{c} ({FLOTA[c]['capacidad']} cajas)" for c in codigos)
    return (f"Por placa y capacidad puedes considerar {lista}, si está disponible, o cambiar la hora o el día. "
            "Confirma el cambio para recalcular.")


# --- simulacion
def simular(viajes: list[list[int]], ctx: dict) -> dict:
    """Recorre los viajes EN ORDEN CRONOLÓGICO y calcula horas, km, minutos, costo y violaciones del reglamento."""
    P, zonas = ctx["paradas"], ctx["zonas"]
    t = ctx["t_salida"]
    plan = {"viajes": [], "violaciones": [], "km": 0.0, "costo": 0.0, "min": 0.0}
    for nro, ruta in enumerate(viajes, start=1):
        t_ini, pos, dist, detalle = t, 0, 0.0, []
        desvios = set()
        for idx in [*ruta, 0]:
            if idx == 0:
                t_ultima_entrega = t
            d, minutos, desvio, aviso = _trayecto(ctx, pos, idx, t)
            if desvio:
                desvios.add((pos, idx))
            if aviso:
                plan["violaciones"].append({"tipo": "via_prohibida", "viaje": nro,
                                            "detalle": f"Viaje {nro}: {aviso}"})
            t += minutos
            dist += d
            pos = idx
            if idx == 0:
                break
            t_llegada, p = t, P[idx - 1]
            dur = duracion_descarga(p["cajas"])
            ini = inicio_descarga(zonas[idx], ctx["tipo"], p["cajas"], t_llegada, dur)
            if ini is None:
                ini = t_llegada
                plan["violaciones"].append({"tipo": "horario_zona_A", "viaje": nro, "mercado": p["mercado"],
                    "detalle": f"Descarga en {p['mercado']} (Zona A) fuera de horario ({hhmm(t_llegada)}); "
                               f"multa USD {MULTA_ZONA_A} y retención del vehículo.", "multa": MULTA_ZONA_A})
            t = ini + dur
            if p.get("limite") is not None and t > p["limite"]:
                plan["violaciones"].append({"tipo": "urgente_tarde", "viaje": nro, "mercado": p["mercado"],
                    "detalle": f"{p['mercado']} es urgente (antes de {hhmm(p['limite'])}) y se termina de entregar a las {hhmm(t)}."})
            detalle.append({"mercado": p["mercado"], "cajas": p["cajas"], "zona": zonas[idx], "urgente": p.get("urgente", False),
                            "llegada": t_llegada, "inicio_descarga": ini, "espera_min": ini - t_llegada,
                            "salida": t, "lat": p["lat"], "lon": p["lon"], "idx": idx})
        t_fin = t
        km = dist / 1000
        dur_viaje, hasta_entrega = t_fin - t_ini, t_ultima_entrega - t_ini
        costo = km * COSTO_KM + dur_viaje / 60 * COSTO_HORA + COSTO_VIAJE
        if hasta_entrega > MAX_VIAJE_MIN:
            plan["violaciones"].append({"tipo": "cadena_frio", "viaje": nro,
                "detalle": f"Viaje {nro}: {hasta_entrega:.0f} min hasta la última entrega (máximo {MAX_VIAJE_MIN} por cadena de frío)."})
        zonas_ab = [x for x in detalle if x["zona"] in "AB"]
        if zonas_ab and restriccion_placa(ctx.get("placa", ""), ctx.get("fecha"), zonas_ab[0]["llegada"], zonas_ab[-1]["salida"]):
            plan["violaciones"].append({"tipo": "pico_y_placa", "viaje": nro,
                "detalle": f"Viaje {nro}: la placa {ctx['placa']} tiene pico y placa en zonas A/B entre "
                           f"{hhmm(zonas_ab[0]['llegada'])} y {hhmm(zonas_ab[-1]['salida'])} (multa USD {MULTA_PLACA}).", "multa": MULTA_PLACA})
        plan["viajes"].append({"nro": nro, "ruta": ruta, "paradas": detalle, "cajas": sum(x["cajas"] for x in detalle),
                               "km": km, "min": dur_viaje, "min_hasta_ultima_entrega": hasta_entrega,
                               "salida": t_ini, "regreso": t_fin, "costo": costo,
                               **({"desvios": desvios} if desvios else {})})
        plan["km"] += km
        plan["costo"] += costo
    plan["min"] = t - ctx["t_salida"]
    plan["regreso"] = t
    if plan["min"] > MAX_JORNADA_MIN:
        plan["violaciones"].append({"tipo": "jornada", "detalle": f"Jornada de {plan['min'] / 60:.1f} h (máximo {MAX_JORNADA_MIN // 60} h): "
                                    "debe repartirse entre dos camiones."})
    if ctx.get("misma_fecha") and t >= 24 * 60:
        plan["violaciones"].append({"tipo": "fecha", "detalle":
                                    "El regreso cae al día siguiente. Ajusta la salida o el reparto."})
    return plan


def _puntaje(plan, ctx):
    """Menor es mejor (política de despacho, sección 9): 1º sin violaciones, 2º urgentes en el primer viaje,
    3º urgentes lo antes posible (en bloques de 15 min), 4º menor costo."""
    urg = [(v["nro"], s["llegada"]) for v in plan["viajes"] for s in v["paradas"] if s["urgente"]]
    return (len(plan["violaciones"]), max((n for n, _ in urg), default=0), round(sum(l for _, l in urg) / 15),
            round(plan["costo"], 2))


def mejor_programacion(rutas: list[list[int]], ctx: dict) -> tuple[tuple, dict]:
    """Elige el ORDEN de los viajes y el SENTIDO de cada uno (ida o vuelta) que mejor cumple las restricciones."""
    k = len(rutas)
    mejor = None
    ordenes = itertools.permutations(range(k)) if k <= 4 else [tuple(sorted(range(k), key=lambda i: (
        -sum(ctx["paradas"][x - 1].get("urgente", False) for x in rutas[i]), -sum(ctx["zonas"][x] == "A" for x in rutas[i])))) ]
    for orden in ordenes:
        for sentidos in itertools.product([0, 1], repeat=k):
            viajes = [rutas[o][::-1] if s else rutas[o] for o, s in zip(orden, sentidos)]
            plan = simular(viajes, ctx)
            pt = _puntaje(plan, ctx)
            if mejor is None or pt < mejor[0]:
                mejor = (pt, plan)
    return mejor


def _vecinos(rutas, demanda, capacidad):
    """Movimientos de búsqueda local: mover un mercado a otro viaje (o a uno nuevo) e intercambiar dos mercados."""
    for a, ra in enumerate(rutas):
        for x in ra:
            for b in range(len(rutas) + 1):
                if b == a:
                    continue
                nuevas = [r[:] for r in rutas]
                destino = nuevas[b] if b < len(nuevas) else []
                if b < len(nuevas) and sum(demanda[y] for y in destino) + demanda[x] > capacidad:
                    continue
                nuevas[a].remove(x)
                if b < len(nuevas):
                    nuevas[b].append(x)
                else:
                    nuevas.append([x])
                yield [r for r in nuevas if r]
    for (a, ra), (b, rb) in itertools.combinations(enumerate(rutas), 2):
        for x, y in itertools.product(ra, rb):
            if sum(demanda[z] for z in ra) - demanda[x] + demanda[y] > capacidad or \
               sum(demanda[z] for z in rb) - demanda[y] + demanda[x] > capacidad:
                continue
            nuevas = [r[:] for r in rutas]
            nuevas[a][nuevas[a].index(x)], nuevas[b][nuevas[b].index(y)] = y, x
            yield nuevas


def optimizar(D, ctx, demanda, capacidad, max_iter=15):
    """Clarke-Wright -> 2-opt -> búsqueda local que acepta cambios solo si mejoran el puntaje (restricciones primero)."""
    rutas = heuristica_distancia(D, demanda, capacidad)
    mejor = mejor_programacion(rutas, ctx)
    for _ in range(max_iter):
        mejoro = False
        for vec in _vecinos(rutas, demanda, capacidad):
            vec = [dos_opt(D, r) for r in vec]
            cand = mejor_programacion(vec, ctx)
            if cand[0] < mejor[0]:
                rutas, mejor, mejoro = vec, cand, True
                break
        if not mejoro:
            break
    return rutas, mejor[1]


# %% sistema de control
def validar_entrada(paradas: list[dict], capacidad_cajas: int, hora_salida: str,
                    *, verificar_ubicacion: bool = True) -> list[str]:
    """Sistema de control de la tool de rutas: devuelve la lista de problemas (vacía = se puede calcular)."""
    problemas = []
    if not paradas:
        problemas.append("No hay paradas: indica al menos un mercado con su número de cajas.")
    try:
        parse_hora(hora_salida)
    except (ValueError, TypeError):
        problemas.append("Falta la hora de salida (formato HH:MM).")
    for p in paradas:
        nombre = p.get("mercado") or "(sin nombre)"
        if not p.get("mercado"):
            problemas.append("Una parada no tiene nombre de mercado.")
        if verificar_ubicacion and (p.get("lat") is None or p.get("lon") is None):
            problemas.append(f"Falta la ubicación (lat/lon) de {nombre}: búscala primero con buscar_lugar.")
        if not p.get("cajas") or p["cajas"] <= 0:
            problemas.append(f"Las cajas de {nombre} deben ser mayores que 0.")
        elif p["cajas"] > CAPACIDAD_MAX:
            problemas.append(f"El pedido de {nombre} ({p['cajas']} cajas) supera el camión más grande ({CAPACIDAD_MAX}).")
        elif capacidad_cajas and p["cajas"] > capacidad_cajas:
            problemas.append(f"El pedido de {nombre} ({p['cajas']} cajas) no cabe en este camión ({capacidad_cajas}): usa uno de {CAPACIDAD_MAX}.")
    return problemas


def _leer_hora_limite(parada: dict) -> int | None:
    hora = parada.get("hora_limite")
    return parse_hora(hora) if hora is not None and str(hora).strip() else None


def _validar_programacion(paradas: list[dict], camion: str, fecha: str) -> list[str]:
    problemas = []
    codigo = (camion or "").strip().upper()
    if not codigo:
        problemas.append("Indica el camión asignado: LA-01, LA-02 o LA-03.")
    elif codigo not in FLOTA:
        problemas.append(f"El camión {codigo} no pertenece a la flota. Usa LA-01, LA-02 o LA-03.")
    return problemas + _validar_fecha_y_limites(paradas, fecha)


def _validar_fecha_y_limites(paradas: list[dict], fecha: str) -> list[str]:
    problemas = []
    if parse_fecha(fecha) is None:
        problemas.append("Indica una fecha de despacho válida (AAAA-MM-DD, por ejemplo 2026-12-15).")
    for parada in paradas:
        try:
            _leer_hora_limite(parada)
        except ValueError:
            mercado = parada.get("mercado") or "(sin nombre)"
            problemas.append(f"La hora límite de {mercado} es inválida. Usa HH:MM (por ejemplo 08:00).")
    return problemas


def _preparar_rutas(paradas, fecha, hora_salida):
    G = cargar_grafo()
    planta = coordenadas_planta()
    puntos = [(planta["lat"], planta["lon"])] + [(p["lat"], p["lon"]) for p in paradas]
    nodos = nodos_mas_cercanos(G, puntos)
    P = [{**p, "limite": _leer_hora_limite(p)} for p in paradas]
    caminos = {}
    ctx = {"D": matriz_distancias(G, nodos), "paradas": P,
           "zonas": ["C"] + [zona_de(p["mercado"]) for p in P],
           "perfil_vial": _perfil_por_trayecto(G, nodos, caminos), "caminos": caminos,
           "fecha": parse_fecha(fecha), "t_salida": parse_hora(hora_salida)}
    return G, planta, nodos, ctx


def _orden_prioridad(ctx, demanda):
    return sorted(demanda, key=lambda i: (
        not ctx["paradas"][i - 1].get("urgente"), ctx["zonas"][i] != "A", -demanda[i], i,
    ))


def _ajustar_jornada(ctx, demanda, planes, programar, minimo=1):
    """Conserva el plan completo salvo que exceda la jornada o se pase de fecha."""
    if not any(a["tipo"] in {"jornada", "fecha"} for p in planes.values() for a in p["violaciones"]):
        return planes, []

    orden = _orden_prioridad(ctx, demanda)

    def viable(indices):
        if len(indices) < minimo:
            return None
        candidato = programar({i: demanda[i] for i in indices})
        if candidato and all(not p["violaciones"] for p in candidato.values()):
            return candidato
        return None

    elegidos = ()
    seleccionado = None
    if len(orden) <= 7:
        # Se prueba incluir cada pedido antes de omitirlo, en el orden de la política.
        opciones = itertools.islice(itertools.product((True, False), repeat=len(orden)), 1, None)
        for incluir in opciones:
            indices = tuple(i for i, activo in zip(orden, incluir) if activo)
            candidato = viable(indices)
            if candidato:
                elegidos, seleccionado = indices, candidato
                break
    else:
        # Para listas largas, busca un prefijo viable y vuelve a intentar los pedidos aplazados.
        for n in range(len(orden) - 1, minimo - 1, -1):
            indices = tuple(orden[:n])
            candidato = viable(indices)
            if candidato:
                elegidos, seleccionado = indices, candidato
                break
        if seleccionado is None:
            opciones = itertools.islice(itertools.combinations(orden, minimo), 32)
            for indices in opciones:
                candidato = viable(indices)
                if candidato:
                    elegidos, seleccionado = indices, candidato
                    break
        if seleccionado:
            for i in orden:
                if i in elegidos:
                    continue
                indices = (*elegidos, i)
                candidato = viable(indices)
                if candidato:
                    elegidos, seleccionado = indices, candidato

    if seleccionado is None:
        # El plan original queda como diagnóstico cuando no se encuentra un despacho apto.
        return planes, []
    incluidos = set(elegidos)
    pendientes = [{**ctx["paradas"][i - 1], "idx": i, "zona": ctx["zonas"][i]}
                  for i in orden if i not in incluidos]
    return seleccionado, pendientes


# --- planificador
def planificar_despacho(paradas: list[dict], capacidad_cajas: int = 0, hora_salida: str = "", camion: str = "",
                        fecha: str = "", generar_mapa: bool = True, ruta_mapa=MAPA_PATH, comparar: bool = True) -> dict:
    """Función pura (sin LLM): devuelve {'ok': bool, 'problemas': [...], 'plan': {...}, 'comparacion': {...}}."""
    camion = (camion or "").strip().upper()
    info = FLOTA.get(camion)
    if info:
        capacidad_cajas = info["capacidad"]
    problemas = validar_entrada(paradas, capacidad_cajas, hora_salida)
    problemas.extend(_validar_programacion(paradas, camion, fecha))
    if problemas:
        return {"ok": False, "problemas": problemas}

    tipo, placa = info["tipo"], info["placa"]
    G, planta, nodos, ctx = _preparar_rutas(paradas, fecha, hora_salida)
    ctx.update(tipo=tipo, placa=placa, misma_fecha=True)
    D = ctx["D"]
    demanda = {i: p["cajas"] for i, p in enumerate(ctx["paradas"], start=1)}

    t0 = time.perf_counter()

    def programar(pedidos):
        return {camion: optimizar(D, ctx, pedidos, capacidad_cajas)[1]}

    planes, pendientes = _ajustar_jornada(ctx, demanda, programar(demanda), programar)
    plan = planes[camion]
    if pendientes:
        plan["pendientes"] = pendientes
        demanda = {p["idx"]: p["cajas"] for v in plan["viajes"] for p in v["paradas"]}
    t_heur = time.perf_counter() - t0
    _advertir_pico_por_tramo(plan, camion, ctx)
    plan["caminos"] = ctx["caminos"]
    res = {"ok": True, "plan": plan, "camion": camion, "tipo": tipo, "capacidad": capacidad_cajas,
           "hora_salida": hora_salida, "fecha": fecha, "placa": placa, "nodos": nodos, "alertas": []}

    alternativas = _sugerencia_pico(plan, ctx["fecha"], camion)
    if alternativas is not None:
        res["alternativas_camion"] = alternativas
    if comparar and len(demanda) <= 7:
        t0 = time.perf_counter()
        opt_m, opt_rutas = exacto_fuerza_bruta(D, demanda, capacidad_cajas)
        t_exacto = time.perf_counter() - t0
        heur_m = sum(costo_ruta(D, r) for r in heuristica_distancia(D, demanda, capacidad_cajas))
        res["comparacion"] = {"heuristica_km": heur_m / 1000, "exacto_km": opt_m / 1000,
                              "brecha_pct": (heur_m - opt_m) / opt_m * 100 if opt_m else 0.0,
                              "viajes_heuristica": len(heuristica_distancia(D, demanda, capacidad_cajas)),
                              "viajes_exacto": len(opt_rutas), "t_heuristica_s": t_heur, "t_exacto_s": t_exacto}
    if generar_mapa:
        res["mapa"] = str(dibujar_mapa(G, plan, nodos, planta, ruta_mapa))
    return res



def _resumir_pendientes(plan):
    pendientes = plan.get("pendientes", ())
    if not pendientes:
        return []
    return ["\nPEDIDOS APLAZADOS — quedaron fuera del reparto viable para esta jornada:",
            *(f"- {p['mercado']}: {p['cajas']} cajas · Zona {p['zona']}"
              + (" · urgente" if p.get("urgente") else "") for p in pendientes)]


def formatear_plan(res: dict) -> str:
    """Texto legible para el LLM (y para el usuario). Todas las cifras salen de aquí."""
    if not res["ok"]:
        return "NO SE CALCULÓ LA RUTA. Faltan o fallan estos datos:\n- " + "\n- ".join(res["problemas"])
    pl = res["plan"]
    cam = f"{res['camion']} ({res['tipo']}, {res['capacidad']} cajas)" if res["camion"] else f"camión {res['tipo']} de {res['capacidad']} cajas"
    L = [f"PLAN DE DESPACHO — {cam}, salida {res['hora_salida']}" + (f", fecha {res['fecha']}" if res["fecha"] else "")]
    for v in pl["viajes"]:
        ruta = " → ".join(["Planta"] + [f"{s['mercado']} ({s['cajas']})" for s in v["paradas"]] + ["Planta"])
        L.append(f"\nViaje {v['nro']}: {ruta}")
        for s in v["paradas"]:
            esp = f", espera {s['espera_min']:.0f} min" if s["espera_min"] > 0.5 else ""
            urg = " [URGENTE]" if s["urgente"] else ""
            L.append(f"   · {s['mercado']} (Zona {s['zona']}){urg}: llega {hhmm(s['llegada'])}{esp}, descarga {s['cajas']} cajas "
                     f"hasta {hhmm(s['salida'])}")
        L.append(f"   Cajas: {v['cajas']}/{res['capacidad']} | {v['km']:.1f} km | {v['min']:.0f} min "
                 f"({hhmm(v['salida'])}–{hhmm(v['regreso'])}) | USD {v['costo']:.2f}")
    L.append(f"\nTOTAL: {pl['km']:.1f} km, {pl['min']:.0f} min ({pl['min'] / 60:.1f} h), USD {pl['costo']:.2f}. Regreso a planta a las {hhmm(pl['regreso'])}.")
    if pl["violaciones"]:
        L.append("\nALERTAS (el plan NO cumple el reglamento):")
        L += [f"- {v['detalle']}" for v in pl["violaciones"]]
        if "alternativas_camion" in res:
            L.append(f"- {_texto_alternativas(res['alternativas_camion'])}")
    else:
        L.append("\nSin alertas en las paradas y avenidas comprobadas. Pico y placa por tramo tiene cobertura parcial.")
    L.extend(_resumir_pendientes(pl))
    c = res.get("comparacion")
    if c:
        alcance = "solo distancia de los pedidos programados" if pl.get("pendientes") else "solo distancia"
        L.append(f"\nCOMPARACIÓN ({alcance}): heurística Clarke-Wright+2-opt = {c['heuristica_km']:.2f} km "
                 f"vs fuerza bruta óptima = {c['exacto_km']:.2f} km (brecha {c['brecha_pct']:.1f} %).")
    if res.get("mapa"):
        L.append(f"Mapa: {res['mapa']}")
    return "\n".join(L)


# %% tool para el orquestador
class Parada(BaseModel):
    """Un pedido: mercado de destino y cajas. lat/lon salen de buscar_lugar_quito."""
    mercado: str = Field(description="Nombre del mercado, p. ej. 'San Roque'")
    cajas: int = Field(description="Cajas a entregar (> 0)")
    lat: float | None = Field(default=None, description="Latitud devuelta por buscar_lugar_quito")
    lon: float | None = Field(default=None, description="Longitud devuelta por buscar_lugar_quito")
    urgente: bool = False
    hora_limite: str = Field(default="", description="HH:MM si es urgente 'antes de las 8:00' -> '08:00'")


CONVERSACION_DESPACHO = ContextVar("conversacion_despacho", default="sesion")
ULTIMO_PLAN: dict[str, dict] = {}


def _datos_registro(camion, fecha, plan):
    paradas = [s for v in plan["viajes"] for s in v["paradas"]]
    return {"fecha": fecha, "camion_asignado": camion,
            "mercados_en_orden": [s["mercado"] for s in paradas],
            "cajas_por_mercado": [s["cajas"] for s in paradas],
            "km_totales": round(plan["km"], 1), "duracion_estimada": round(plan["min"] / 60, 2),
            "costo_estimado": round(plan["costo"], 2)}


def _resolver_paradas(paradas):
    for parada in paradas:
        if parada.get("lat") is not None and parada.get("lon") is not None:
            continue
        resultado = resolver_lugar(parada["mercado"])
        if resultado["estado"] != "ok":
            return formatear_resolucion(resultado)
        parada["lat"], parada["lon"] = resultado["lugar"]["lat"], resultado["lugar"]["lon"]
    return None


@tool
def calcular_ruta_despacho(paradas: list[Parada], capacidad_cajas: int = 0, hora_salida: str = "",
                           camion: str = "", fecha: str = "") -> str:
    """Calcula los viajes de despacho (CVRP) sobre el grafo real de calles de Quito: orden de mercados, cajas, km,
    minutos y costo por viaje, validando capacidad, horarios de Zona A/B, pico y placa, cadena de frío y jornada.
    Genera el mapa HTML. Obligatorios: camion (LA-01, LA-02 o LA-03), fecha (AAAA-MM-DD) y hora_salida (HH:MM).
    NUNCA estimes distancias tú mismo: usa siempre esta tool."""
    lista = [p if isinstance(p, dict) else p.model_dump() for p in paradas]
    sin_ubicacion = [p for p in lista if p.get("lat") is None or p.get("lon") is None]
    if sin_ubicacion:
        problemas = _validar_programacion(lista, camion, fecha)
        if problemas:
            return formatear_plan({"ok": False, "problemas": problemas})
        problema = _resolver_paradas(lista)
        if problema:
            return problema
    res = planificar_despacho(lista, capacidad_cajas, hora_salida, camion, fecha)
    if res["ok"]:
        ULTIMO_PLAN[CONVERSACION_DESPACHO.get()] = {
            "modo": "individual", "camiones": {res["camion"]: _datos_registro(res["camion"], fecha, res["plan"])},
            "apto": not res["plan"]["violaciones"],
        }
    return formatear_plan(res)


def _validar_flota(paradas, camiones, fecha, hora_salida, usar_todos, *, verificar_ubicacion=True):
    problemas = validar_entrada(paradas, 0, hora_salida, verificar_ubicacion=verificar_ubicacion)
    problemas.extend(_validar_fecha_y_limites(paradas, fecha))
    if len(camiones) < 2:
        problemas.append("Indica al menos dos camiones para planificar en flota.")
    if len(set(camiones)) != len(camiones):
        problemas.append("Cada camión debe aparecer una sola vez en la flota.")
    desconocidos = [c or "(sin código)" for c in camiones if c not in FLOTA]
    if desconocidos:
        problemas.append(f"No pertenecen a la flota: {', '.join(desconocidos)}.")
    else:
        capacidad_maxima = max((FLOTA[c]["capacidad"] for c in camiones), default=0)
        for p in paradas:
            if capacidad_maxima < (p.get("cajas") or 0) <= CAPACIDAD_MAX:
                problemas.append(f"El pedido de {p['mercado']} no cabe en ninguno de los camiones seleccionados.")
    if usar_todos and len(paradas) < len(camiones):
        problemas.append("Se necesita al menos un pedido por camión para usar todos sin dividir pedidos.")
    for p in paradas:
        lat, lon = p.get("lat"), p.get("lon")
        if ((lat is not None and not (isfinite(lat) and -90 <= lat <= 90))
                or (lon is not None and not (isfinite(lon) and -180 <= lon <= 180))):
            problemas.append(f"La ubicación de {p['mercado']} tiene coordenadas inválidas.")
    return problemas


def _asignaciones_flota(ctx, demanda, camiones, usar_todos):
    orden = _orden_prioridad(ctx, demanda)
    capacidades = [FLOTA[c]["capacidad"] for c in camiones]
    grupos = [tuple(() for _ in camiones)]
    D = ctx["D"]
    for paso, idx in enumerate(orden, start=1):
        candidatos = []
        for asignacion in grupos:
            for i, capacidad in enumerate(capacidades):
                if demanda[idx] > capacidad:
                    continue
                nueva = asignacion[:i] + (asignacion[i] + (idx,),) + asignacion[i + 1:]
                if usar_todos and nueva.count(()) > len(orden) - paso:
                    continue
                candidatos.append(nueva)
        if len(orden) > 6:
            # Para pedidos grandes se conservan 32 repartos parciales según viajes estimados y cercanía.
            def estimacion(asignacion):
                viajes = sum((sum(demanda[i] for i in g) + c - 1) // c
                             for g, c in zip(asignacion, capacidades))
                return viajes, sum(costo_ruta(D, g) for g in asignacion if g), asignacion
            candidatos = sorted(candidatos, key=estimacion)[:32]
        grupos = candidatos
    return grupos


def _programar_vehiculo(ctx, demanda, camion):
    info = FLOTA[camion]
    contexto = {**ctx, "tipo": info["tipo"], "placa": info["placa"], "misma_fecha": True}
    D, capacidad = ctx["D"], info["capacidad"]
    if len(demanda) <= 6:
        return optimizar(D, contexto, demanda, capacidad)[1]
    viajes = heuristica_distancia(D, demanda, capacidad)
    if len(viajes) <= 5:
        return mejor_programacion(viajes, contexto)[1]
    # Mantiene acotada la programación cuando hay muchos viajes del mismo camión.
    viajes.sort(key=lambda grupo: min((not ctx["paradas"][i - 1].get("urgente"),
                                      ctx["zonas"][i] != "A", -demanda[i]) for i in grupo))
    return simular(viajes, contexto)


def _repartir_flota(ctx, camiones, usar_todos, demanda):
    @lru_cache(maxsize=None)
    def programar(camion, grupo):
        return _programar_vehiculo(ctx, {i: demanda[i] for i in grupo}, camion)

    mejor = None
    for grupos in _asignaciones_flota(ctx, demanda, camiones, usar_todos):
        planes = {c: programar(c, g) for c, g in zip(camiones, grupos) if g}
        puntajes = [_puntaje(p, ctx) for p in planes.values()]
        puntaje = (sum(p[0] for p in puntajes), max(p[1] for p in puntajes), sum(p[2] for p in puntajes),
                   round(sum(p["costo"] for p in planes.values()), 2), max(p["regreso"] for p in planes.values()))
        if mejor is None or puntaje < mejor[0]:
            mejor = puntaje, planes
    return mejor[1] if mejor else {}


def _combinar_flota(planes, ctx):
    viajes, alertas, resumen = [], [], {}
    for camion, plan in planes.items():
        numeros = {}
        for viaje in plan["viajes"]:
            nro = len(viajes) + 1
            numeros[viaje["nro"]] = nro
            viajes.append({**viaje, "nro": nro, "nro_camion": viaje["nro"], "camion": camion})
        for alerta in plan["violaciones"]:
            detalle = f'{camion} · {alerta["detalle"]}'
            registro = {**alerta, "camion": camion, "detalle": detalle}
            if "viaje" in alerta:
                registro["viaje"] = numeros[alerta["viaje"]]
            alertas.append(registro)
        resumen[camion] = {k: plan[k] for k in ("km", "min", "costo", "regreso")}
    regreso = max(p["regreso"] for p in planes.values())
    return {"fecha": ctx["fecha"].isoformat(), "viajes": viajes, "violaciones": alertas, "camiones": resumen,
            "km": sum(p["km"] for p in planes.values()), "costo": sum(p["costo"] for p in planes.values()),
            "regreso": regreso, "min": regreso - ctx["t_salida"]}


def planificar_flota(paradas, fecha, hora_salida, camiones=None, usar_todos=True, *,
                     generar_mapa=True, ruta_mapa=MAPA_PATH):
    """Planifica los vehículos en paralelo con una sola matriz de distancias y un solo HTML."""
    codigos = [c.strip().upper() for c in (FLOTA if camiones is None else camiones)]
    problemas = _validar_flota(paradas, codigos, fecha, hora_salida, usar_todos)
    if problemas:
        return {"ok": False, "problemas": problemas}
    G, planta, nodos, ctx = _preparar_rutas(paradas, fecha, hora_salida)
    demanda = {i: p["cajas"] for i, p in enumerate(paradas, start=1)}

    def programar(pedidos):
        return _repartir_flota(ctx, codigos, usar_todos, pedidos)

    planes, pendientes = _ajustar_jornada(
        ctx, demanda, programar(demanda), programar, minimo=len(codigos) if usar_todos else 1,
    )
    if not planes:
        return {"ok": False, "problemas": [
            "La búsqueda no encontró un reparto con los camiones solicitados sin dividir pedidos.",
        ]}
    alternativas = {}
    for camion, despacho in planes.items():
        _advertir_pico_por_tramo(despacho, camion, ctx)
        sugeridos = _sugerencia_pico(despacho, ctx["fecha"], camion, ocupados=planes)
        if sugeridos is not None:
            alternativas[camion] = sugeridos
    plan = _combinar_flota(planes, ctx)
    plan["caminos"] = ctx["caminos"]
    if pendientes:
        plan["pendientes"] = pendientes
    indices = sorted(p["idx"] for v in plan["viajes"] for p in v["paradas"])
    esperados = sorted(set(demanda).difference(p["idx"] for p in pendientes))
    if indices != esperados or any(
            v["cajas"] > FLOTA[v["camion"]]["capacidad"]
            or any(not isfinite(v[k]) or v[k] < 0 for k in ("km", "min", "costo"))
            for v in plan["viajes"]):
        return {"ok": False, "problemas": ["El reparto generado no pasó la comprobación de pedidos o métricas."]}
    res = {"ok": True, "plan": plan, "alternativas_camion": alternativas,
           "registro": {c: _datos_registro(c, plan["fecha"], p) for c, p in planes.items()}}
    if generar_mapa:
        res["mapa"] = str(dibujar_mapa(G, plan, nodos, planta, ruta_mapa))
    return res


def _formatear_flota(res):
    if not res["ok"]:
        return formatear_plan(res)
    plan = res["plan"]
    lineas = [f"DESPACHO EN FLOTA · {plan['fecha']}"]
    if plan["violaciones"]:
        lineas.extend(["PLAN NO APTO PARA DESPACHAR. Revisa estas alertas:",
                       *(f"- {a['detalle']}" for a in plan["violaciones"])])
        lineas.extend(f"- {c}: {_texto_alternativas(codigos)}"
                      for c, codigos in res.get("alternativas_camion", {}).items())
    for camion, resumen in plan["camiones"].items():
        lineas.append(f"\n{camion}: {resumen['km']:.1f} km, {resumen['min']:.0f} min, USD {resumen['costo']:.2f}.")
        for viaje in plan["viajes"]:
            if viaje["camion"] != camion:
                continue
            paradas = [f"{s['mercado']} ({s['cajas']} cajas, llegada {hhmm(s['llegada'])})"
                       for s in viaje["paradas"]]
            ruta = " → ".join(["Planta", *paradas, "Planta"])
            lineas.append(f"- Viaje {viaje['nro_camion']} · {hhmm(viaje['salida'])}–{hhmm(viaje['regreso'])}: "
                          f"{ruta}. {viaje['cajas']}/{FLOTA[camion]['capacidad']} cajas.")
    cajas = sum(v["cajas"] for v in plan["viajes"])
    lineas.append(f"\nTOTAL: {cajas} cajas, {plan['km']:.1f} km, USD {plan['costo']:.2f}. "
                  f"Último regreso: {hhmm(plan['regreso'])}.")
    lineas.extend(_resumir_pendientes(plan))
    if res.get("mapa"):
        lineas.append(f"Mapa: {res['mapa']}")
    return "\n".join(lineas)


@tool
def calcular_ruta_flota(paradas: list[Parada], fecha: str, hora_salida: str,
                        camiones: list[str] | None = None, usar_todos: bool = True) -> str:
    """Calcula un único despacho en paralelo y un mapa conjunto. Usa la misma fecha y hora de salida inicial.
    camiones por defecto: LA-01, LA-02 y LA-03. usar_todos=True exige que cada camión indicado haga al menos un viaje.
    Usa False si son vehículos disponibles y el usuario permite usar solo los necesarios."""
    lista = [dict(p) if isinstance(p, dict) else p.model_dump() for p in paradas]
    codigos = [c.strip().upper() for c in (FLOTA if camiones is None else camiones)]
    problemas = _validar_flota(lista, codigos, fecha, hora_salida, usar_todos, verificar_ubicacion=False)
    if problemas:
        return _formatear_flota({"ok": False, "problemas": problemas})
    problema = _resolver_paradas(lista)
    if problema:
        return problema
    res = planificar_flota(lista, fecha, hora_salida, codigos, usar_todos)
    if res["ok"]:
        ULTIMO_PLAN[CONVERSACION_DESPACHO.get()] = {
            "modo": "flota", "camiones": res["registro"], "apto": not res["plan"]["violaciones"],
        }
    return _formatear_flota(res)
