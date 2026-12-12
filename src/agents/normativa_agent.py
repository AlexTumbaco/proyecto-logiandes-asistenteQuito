"""Agente de Normativa (RAG): recupera chunks por sección y responde SOLO con ese contexto, citando la fuente."""
import threading

from langchain_chroma import Chroma
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool

from src.config import CHROMA_DIR, COLECCION_NORMATIVA, TOP_K_NORMATIVA, get_embeddings, get_llm
from src.ingest.index_normativa import indexar_normativa

_NORMATIVA_STORE: Chroma | None = None
_STORE_LOCK = threading.Lock()

PROMPT_NORMATIVA = (
    "Eres el agente de Normativa y Política de LogiAndes S.A. "
    "Responde de forma clara y breve basándote ÚNICAMENTE en el contexto recuperado. "
    "Cita siempre el documento y la sección, p. ej. (01_Reglamento_Circulacion_Carga.txt, sección 8). "
    "Conserva cifras, horarios y montos tal como aparecen. "
    "Si la respuesta no está en el contexto, responde exactamente: "
    "\"No tengo esa información en la normativa de LogiAndes.\" No uses conocimiento externo."
)


def _get_normativa_store() -> Chroma:
    """Abre la colección; si está vacía (primera ejecución en otro computador) la indexa automáticamente."""
    global _NORMATIVA_STORE
    with _STORE_LOCK:
        if _NORMATIVA_STORE is None:
            store = Chroma(collection_name=COLECCION_NORMATIVA, embedding_function=get_embeddings(),
                           persist_directory=str(CHROMA_DIR), collection_metadata={"hnsw:space": "cosine"})
            if store._collection.count() == 0:
                store = indexar_normativa()
            _NORMATIVA_STORE = store
        return _NORMATIVA_STORE


def recuperar_normativa(consulta: str, k: int = TOP_K_NORMATIVA):
    """[(Document, similitud_coseno)]. Útil para el experimento de top_k."""
    res = _get_normativa_store().similarity_search_with_score(consulta, k=k)
    return [(d, 1 - dist) for d, dist in res]


def consultar_normativa(pregunta: str, k: int = TOP_K_NORMATIVA) -> str:
    docs = recuperar_normativa(pregunta, k)
    contexto = "\n\n---\n\n".join(
        f"[Fuente: {d.metadata.get('seccion_cita', d.metadata.get('fuente'))}]\n{d.page_content}" for d, _ in docs)
    respuesta = get_llm().invoke([
        SystemMessage(content=PROMPT_NORMATIVA),
        HumanMessage(content=f"Contexto recuperado:\n{contexto}\n\nPregunta del usuario:\n{pregunta}"),
    ])
    c = respuesta.content
    return c if isinstance(c, str) else "".join(b.get("text", "") for b in c if isinstance(b, dict))


@tool
def buscar_normativa_logiandes(consulta: str) -> str:
    """Responde dudas sobre el reglamento de circulación y la política de despacho y flota de LogiAndes: zonas,
    horarios de descarga, pico y placa, velocidades, multas, camiones, capacidades, costos, tiempos y datos
    obligatorios. Úsala para CUALQUIER regla; nunca respondas reglas de memoria. Ya devuelve la respuesta con cita."""
    return consultar_normativa(consulta)
