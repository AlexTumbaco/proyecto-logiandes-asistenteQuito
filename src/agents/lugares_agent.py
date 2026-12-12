"""Agente de Lugares: una ficha = un chunk (coordenadas en la metadata). Búsqueda semántica + léxica y desambiguación."""
import threading
from difflib import SequenceMatcher
from functools import lru_cache

from langchain_chroma import Chroma
from langchain_core.tools import tool

from src.config import (CHROMA_DIR, COLECCION_LUGARES, FICHAS_MERCADOS_PATH, PLANTA_NOMBRE, TOP_K_LUGARES,
                        get_embeddings, norm, zona_de)
from src.ingest.index_lugares import indexar_lugares, parsear_fichas

_LUGARES_STORE: Chroma | None = None
_STORE_LOCK = threading.Lock()


def _get_lugares_store() -> Chroma:
    """Abre la colección; si está vacía (primera ejecución en otro computador) la indexa automáticamente."""
    global _LUGARES_STORE
    with _STORE_LOCK:
        if _LUGARES_STORE is None:
            store = Chroma(collection_name=COLECCION_LUGARES, embedding_function=get_embeddings(),
                           persist_directory=str(CHROMA_DIR), collection_metadata={"hnsw:space": "cosine"})
            if store._collection.count() == 0:
                store = indexar_lugares()
            _LUGARES_STORE = store
        return _LUGARES_STORE


@lru_cache(maxsize=1)
def _fichas() -> tuple[dict, ...]:
    """Todas las fichas con metadata normalizada (lat/lon). Se lee del .txt: no gasta API."""
    out = []
    for d in parsear_fichas(FICHAS_MERCADOS_PATH):
        m = d.metadata
        out.append({"id": m["id"], "nombre": m["nombre"], "tipo": m["tipo"], "direccion": m["direccion"],
                    "zona": m.get("zona") or zona_de(m["nombre"]), "lat": m["latitud"], "lon": m["longitud"]})
    return tuple(out)


def coordenadas_planta() -> dict:
    """La planta está junto al Mercado Quito Sur (Reglamento, sección 2)."""
    return next(f for f in _fichas() if f["nombre"] == PLANTA_NOMBRE)


# ---------------- búsqueda híbrida ----------------
PALABRAS_RUIDO = {"mercado", "feria", "plataforma", "de", "del", "la", "el", "los", "las", "en", "al", "a",
                  "entrega", "cajas", "caja", "para", "hacia"}
PESO_SEMANTICO = 0.5      # puntaje = 0.5*coseno + 0.5*léxica   (calibrar con tus pruebas)
DELTA_AMBIGUO = 0.05      # 2º candidato a menos de esto del 1º -> preguntar al usuario
UMBRAL_MIN = 0.55         # por debajo -> no encontrado


def nucleo(consulta: str) -> str:
    return " ".join(t for t in norm(consulta).split() if t not in PALABRAS_RUIDO and not t.isdigit())


def similitud_lexica(consulta: str, nombre: str) -> float:
    """1.0 mismo nombre; 0.9 la consulta es parte del nombre ('san' en 'san roque'); tolera erratas y tildes."""
    q, n = nucleo(consulta), norm(nombre)
    if not q:
        return 0.0
    if q == n:
        return 1.0
    qt, nt = q.split(), n.split()
    if all(t in nt for t in qt):
        return 0.9
    mejor = SequenceMatcher(None, q, n).ratio()
    if len(qt) == len(nt):
        mejor = max(mejor, sum(SequenceMatcher(None, a, b).ratio() for a, b in zip(qt, nt)) / len(qt))
    return mejor


def buscar_lugares(consulta: str, k: int = TOP_K_LUGARES, peso_semantico: float = PESO_SEMANTICO) -> list[dict]:
    cand = {f["id"]: {**f, "sim_semantica": 0.0} for f in _fichas()}
    if peso_semantico > 0:
        for doc, dist in _get_lugares_store().similarity_search_with_score(consulta, k=k):
            if doc.metadata["id"] in cand:
                cand[doc.metadata["id"]]["sim_semantica"] = 1 - dist       # distancia coseno = 1 - similitud
    for m in cand.values():
        m["sim_lexica"] = similitud_lexica(consulta, m["nombre"])
        m["puntaje"] = peso_semantico * m["sim_semantica"] + (1 - peso_semantico) * m["sim_lexica"]
    return sorted(cand.values(), key=lambda m: m["puntaje"], reverse=True)[:k]


def resolver_lugar(consulta: str, peso_semantico: float = PESO_SEMANTICO) -> dict:
    """ok | ambiguo (varios parecidos -> preguntar) | no_encontrado."""
    res = buscar_lugares(consulta, peso_semantico=peso_semantico)
    umbral = UMBRAL_MIN if peso_semantico > 0 else 0.7
    if not res or res[0]["puntaje"] < umbral:
        return {"estado": "no_encontrado", "consulta": consulta, "candidatos": res[:3]}
    cercanos = [m for m in res if res[0]["puntaje"] - m["puntaje"] < DELTA_AMBIGUO]
    if len(cercanos) > 1:
        return {"estado": "ambiguo", "consulta": consulta, "candidatos": cercanos[:4]}
    return {"estado": "ok", "consulta": consulta, "lugar": res[0], "candidatos": res[:3]}


def formatear_resolucion(r: dict) -> str:
    if r["estado"] == "ok":
        m = r["lugar"]
        return (f"UBICADO: {m['nombre']} ({m['id']}, {m['tipo']}), zona {m['zona']}. Dirección: {m['direccion']}. "
                f"lat={m['lat']}, lon={m['lon']}")
    if r["estado"] == "ambiguo":
        op = "; ".join(f"{i}) {m['nombre']} ({m['direccion']})" for i, m in enumerate(r["candidatos"], 1))
        return f"AMBIGUO: '{r['consulta']}' puede ser varios lugares. Pregunta al usuario cuál es: {op}"
    return f"NO ENCONTRADO: no hay un lugar parecido a '{r['consulta']}' en las fichas de mercados."


@tool
def buscar_lugar_quito(consulta: str) -> str:
    """Ubica un mercado de Quito (devuelve latitud, longitud, zona y dirección). Si el nombre es ambiguo devuelve
    AMBIGUO con las opciones: en ese caso pregúntale al usuario cuál es; no adivines."""
    return formatear_resolucion(resolver_lugar(consulta))
