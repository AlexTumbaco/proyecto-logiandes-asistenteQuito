from pathlib import Path
from langchain_core.documents import Document
from langchain_chroma import Chroma
from src.config import (
    FICHAS_MERCADOS_PATH,
    zona_de,
    CHROMA_DIR,
    COLECCION_LUGARES,
    get_embeddings,
)


def parsear_fichas(ruta_fichas: Path) -> list[Document]:
    """Genera un Document (chunk) por ficha separada por '---', guardando lat/lon en metadata."""
    contenido = ruta_fichas.read_text(encoding="utf-8")
    bloques = contenido.split("\n---\n")

    documentos: list[Document] = []
    for idx, bloque in enumerate(bloques):
        bloque_limpio = bloque.strip()
        if not bloque_limpio:
            continue

        campos: dict[str, str] = {}
        for linea in bloque_limpio.splitlines():
            if ": " in linea:
                clave, valor = linea.split(": ", 1)
                campos[clave.strip()] = valor.strip()

        if "LATITUD" not in campos or "LONGITUD" not in campos:
            continue

        try:
            lat = float(campos["LATITUD"])
            lon = float(campos["LONGITUD"])
        except ValueError:
            continue

        nombre = campos.get("Nombre", campos.get("NOMBRE", f"Lugar_{idx}"))
        metadata = {
            "id": campos.get("ID", f"LUG-{idx}"),
            "nombre": nombre,
            "zona": zona_de(nombre),
            "parroquia": campos.get("Parroquia", ""),
            "latitud": lat,
            "longitud": lon,
            "direccion": campos.get("Dirección", campos.get("Direccion", "")),
            "tipo": campos.get("Tipo", campos.get("Categoría", "")),
            "fuente": ruta_fichas.name,
        }

        # Texto que se EMBEBE: sin LATITUD/LONGITUD (un embedding no entiende coordenadas; van en la metadata)
        texto = "\n".join(l for l in bloque_limpio.splitlines() if not l.startswith(("LATITUD", "LONGITUD")))
        documentos.append(
            Document(
                page_content=texto,
                metadata=metadata,
            )
        )

    return documentos


def indexar_lugares() -> Chroma:
    docs = parsear_fichas(FICHAS_MERCADOS_PATH)
    vectorstore = Chroma.from_documents(
        documents=docs,
        ids=[d.metadata["id"] for d in docs],
        embedding=get_embeddings(),
        collection_name=COLECCION_LUGARES,
        persist_directory=str(CHROMA_DIR),
        collection_metadata={"hnsw:space": "cosine"},
    )
    print(f"[OK] Lugares indexados: {len(docs)} fichas en '{COLECCION_LUGARES}'.")
    return vectorstore


if __name__ == "__main__":
    indexar_lugares()