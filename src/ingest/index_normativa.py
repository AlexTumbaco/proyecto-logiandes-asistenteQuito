import re
from pathlib import Path
from langchain_core.documents import Document
from langchain_chroma import Chroma
from src.config import (
    NORMATIVA_DIR,
    CHROMA_DIR,
    COLECCION_NORMATIVA,
    get_embeddings,
)


def partir_por_secciones(texto: str, archivo_nombre: str) -> list[Document]:
    """Divide un documento de normativa en chunks por sección numerada (1., 2., ...)."""
    lineas = texto.splitlines()
    titulo_doc = lineas[0].strip() if lineas else archivo_nombre

    patron_seccion = re.compile(r"^\s*(\d+)\.\s+([A-ZÁÉÍÓÚÜÑ0-9 ,()/.-]+)\s*$")

    secciones = []
    seccion_actual = None
    buffer = []

    for linea in lineas[1:]:
        match = patron_seccion.match(linea)
        if match:
            if seccion_actual is not None:
                secciones.append((seccion_actual[0], seccion_actual[1], "\n".join(buffer).strip()))
            seccion_actual = (match.group(1), match.group(2).strip())
            buffer = [linea]
        else:
            if seccion_actual is not None:
                buffer.append(linea)

    if seccion_actual is not None:
        secciones.append((seccion_actual[0], seccion_actual[1], "\n".join(buffer).strip()))

    docs = []
    for num_sec, nombre_sec, contenido in secciones:
        docs.append(
            Document(
                page_content=f"Documento: {archivo_nombre} ({titulo_doc})\nSección {num_sec}: {nombre_sec}\n\n{contenido}",
                metadata={
                    "fuente": archivo_nombre,
                    "documento": titulo_doc,
                    "seccion_num": int(num_sec),
                    "seccion_titulo": nombre_sec,
                    "seccion_cita": f"{archivo_nombre} - Sección {num_sec} ({nombre_sec})",
                },
            )
        )
    return docs


def indexar_normativa() -> Chroma:
    todos_docs: list[Document] = []
    for ruta_txt in sorted(NORMATIVA_DIR.glob("*.txt")):
        texto = ruta_txt.read_text(encoding="utf-8")
        todos_docs.extend(partir_por_secciones(texto, ruta_txt.name))

    # ids estables: si se vuelve a indexar, se ACTUALIZAN los chunks en vez de duplicarlos
    ids = [f"{d.metadata['fuente']}#{d.metadata['seccion_num']}" for d in todos_docs]
    vectorstore = Chroma.from_documents(
        documents=todos_docs,
        ids=ids,
        embedding=get_embeddings(),
        collection_name=COLECCION_NORMATIVA,
        persist_directory=str(CHROMA_DIR),
        collection_metadata={"hnsw:space": "cosine"},
    )
    print(f"[OK] Normativa indexada: {len(todos_docs)} secciones en '{COLECCION_NORMATIVA}'.")
    return vectorstore


if __name__ == "__main__":
    indexar_normativa()