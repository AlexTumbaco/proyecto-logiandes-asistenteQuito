"""Mapa folium de la ruta: un color por viaje, paradas numeradas en orden de visita y planta marcada."""
from pathlib import Path
from tempfile import TemporaryDirectory
import webbrowser

import folium
import networkx as nx
from langchain_core.tools import tool

from src.config import MAPA_PATH, hhmm
from src.tools.dashboard_tool import agregar_dashboard

COLORES = ["#1d4ed8", "#dc2626", "#16a34a", "#9333ea", "#ea580c"]


def texto_tramo_pico(tramo):
    inicio, fin = hhmm(tramo["ini"]), hhmm(tramo["fin"])
    horario = inicio if inicio == fin else f"{inicio}–{fin}"
    return f"{tramo['avenida']} ({horario})"


def dibujar_mapa(G, plan: dict, nodos: list[int], planta: dict, ruta=MAPA_PATH):
    """Mapa folium: un color por viaje, paradas numeradas en orden de visita y la planta marcada."""
    # tiles=None + capas propias: los servidores de OpenStreetMap BLOQUEAN los HTML abiertos como archivo local
    # ("Access blocked"). Esri (el mismo que usabas) carga bien desde un archivo.
    m = folium.Map(location=[planta["lat"], planta["lon"]], zoom_start=12, tiles=None)
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
        attr="Esri", name="Esri WorldStreetMap").add_to(m)
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        attr="Esri", name="Esri Satélite", show=False).add_to(m)
    folium.LayerControl(collapsed=True).add_to(m)
    folium.Marker([planta["lat"], planta["lon"]], tooltip="Planta LogiAndes (Quito Sur)",
                  icon=folium.Icon(color="black", icon="home")).add_to(m)
    capas = {camion: folium.FeatureGroup(name=camion, control=False).add_to(m)
             for camion in plan.get("camiones", {})}
    colores = COLORES
    if capas and len(plan["viajes"]) > len(COLORES):
        colores = [*COLORES, *(f"hsl({i * 137.508 % 360:.2f}, 70%, 38%)"
                               for i in range(len(COLORES), len(plan["viajes"])))]
    todos, n = [(planta["lat"], planta["lon"])], 0
    caminos = plan.get("caminos", {})
    for v in plan["viajes"]:
        camion = v.get("camion")
        capa = capas.get(camion, m)
        etiqueta = f"{camion} · Viaje {v['nro_camion']}" if camion else f"Viaje {v['nro']}"
        color = colores[(v["nro"] - 1) % len(colores)]
        seq = [0] + v["ruta"] + [0]
        for a, b in zip(seq, seq[1:]):
            desvio = (a, b) in v.get("desvios", ())
            clave = (a, b, True) if desvio else (a, b)
            camino = caminos.get(clave)
            if camino is None:
                camino = nx.shortest_path(G, nodos[a], nodos[b], weight="length")
            coords = [(G.nodes[x]["y"], G.nodes[x]["x"]) for x in camino]
            tooltip = f"{etiqueta} · Desvío por túnel de la Av. 24 de Mayo" if desvio else etiqueta
            folium.PolyLine(coords, weight=5, color=color, opacity=0.8, tooltip=tooltip).add_to(capa)
        for s in v["paradas"]:
            n += 1
            todos.append((s["lat"], s["lon"]))
            html = (f"<div style='background:{color};color:white;border-radius:50%;width:26px;height:26px;"
                    f"text-align:center;line-height:26px;font-weight:bold;border:2px solid white'>{n}</div>")
            folium.Marker([s["lat"], s["lon"]], icon=folium.DivIcon(html=html, icon_size=(26, 26), icon_anchor=(13, 13)),
                          tooltip=f"{etiqueta} · #{n} {s['mercado']} — {s['cajas']} cajas (llega {hhmm(s['llegada'])})",
                          popup=f"{s['mercado']}<br>{s['cajas']} cajas · Zona {s['zona']}<br>"
                                f"<a href='https://www.google.com/maps?q={s['lat']},{s['lon']}' target='_blank'>Abrir en Google Maps</a>"
                          ).add_to(capa)
    for alerta in plan.get("violaciones", ()):
        capa = capas.get(alerta.get("camion"), m)
        for tramo in alerta.get("tramos", ()):
            coords = [(G.nodes[x]["y"], G.nodes[x]["x"]) for x in tramo["nodos"]]
            todos.extend(coords)
            etiqueta = f"Pico y placa · {alerta['camion']} · {texto_tramo_pico(tramo)}"
            folium.PolyLine(coords, weight=9, color="#ffffff", opacity=1).add_to(capa)
            folium.PolyLine(coords, weight=6, color="#9d174d", opacity=1, tooltip=etiqueta).add_to(capa)
    m.fit_bounds(todos)
    agregar_dashboard(m, plan, planta, colores, capas)
    destino = Path(ruta)
    destino.parent.mkdir(parents=True, exist_ok=True)
    # Publica el HTML completo mediante un reemplazo en el mismo sistema de archivos.
    with TemporaryDirectory(prefix=".mapa-", dir=destino.parent) as directorio:
        temporal = Path(directorio) / destino.name
        m.save(str(temporal))
        temporal.replace(destino)
    return ruta


@tool
def mostrar_mapa() -> str:
    """ABRE en el navegador el ÚLTIMO mapa de ruta generado (HTML de folium) sin recalcular nada.
    Úsala SOLO cuando el usuario pida ver o abrir el mapa; nunca de forma automática.
    Si aún no hay mapa, dile que primero se calcula la ruta."""
    if not MAPA_PATH.exists():
        return "Todavía no hay un mapa: primero calcula una ruta con calcular_ruta_despacho."
    try:
        abierto = webbrowser.open(MAPA_PATH.resolve().as_uri())
    except Exception:
        abierto = False
    estado = "Lo abrí en tu navegador." if abierto else "No pude abrirlo automáticamente: ábrelo con doble clic."
    return f"{estado} Archivo: {MAPA_PATH}. Paradas numeradas y un color por viaje."
