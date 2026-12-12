import os
import re
import unicodedata
from pathlib import Path

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
DATOS_DIR = BASE_DIR / "datos" / "Equipo_1_LogiAndes"

NORMATIVA_DIR = DATOS_DIR / "base_conocimiento"
FICHAS_MERCADOS_PATH = DATOS_DIR / "datos_mapa" / "fichas_mercados_quito.txt"
GRAFO_PATH = DATOS_DIR / "datos_mapa" / "grafo_logiandes_drive.graphml"
IMAGEN_SAN_ROQUE_PATH = DATOS_DIR / "imagenes" / "nota_pedido_san_roque.png"

CHROMA_DIR = BASE_DIR / "chroma_db"
COLECCION_NORMATIVA = "logiandes_normativa"
COLECCION_LUGARES = "logiandes_lugares"

SALIDAS_DIR = BASE_DIR / "salidas"            # mapas HTML y registro de despachos
MAPA_PATH = SALIDAS_DIR / "mapa_ruta.html"
REGISTRO_PATH = SALIDAS_DIR / "registro_despachos.txt"

# Modelos usados por los agentes
LLM_MODEL = "gemini-3.5-flash-lite"
EMBEDDING_MODEL = "gemini-embedding-2-preview"
TOP_K_NORMATIVA = 3
TOP_K_LUGARES = 5

# Flota de LogiAndes (Política sección 3)
FLOTA = {
    "LA-01": {"tipo": "mediano", "capacidad": 200, "placa": "PBA-1234"},
    "LA-02": {"tipo": "mediano", "capacidad": 200, "placa": "PBC-5671"},
    "LA-03": {"tipo": "liviano", "capacidad": 120, "placa": "PBD-9088"},
}
CAPACIDAD_MAX = max(c["capacidad"] for c in FLOTA.values())

# Costos y parámetros operativos (Política secciones 4-8)
COSTO_KM = 0.85
COSTO_HORA = 6.50
COSTO_VIAJE = 12.00
DESCARGA_BASE_MIN = 15
DESCARGA_MIN_POR_10 = 1
MAX_VIAJE_MIN = 4 * 60          # cadena de frío
MAX_JORNADA_MIN = 8 * 60
MAX_ESPERA_MIN = 60             # supuesto: esperar más que esto a que abra la ventana de zona A es inviable
PLANTA_NOMBRE = "Quito Sur"

# Reglamento de Circulación: zonas (sec. 3), horarios (sec. 4), pico y placa (sec. 5), velocidades (sec. 6)
ZONA_A = ["central", "san roque", "san francisco", "santa clara", "arenas"]
ZONA_B = ["inaquito", "la floresta", "america", "vicentina"]
VEL_A, VEL_B, VEL_B_PICO, VEL_C = 12, 20, 12, 35
VEL_VIA_RAPIDA = 50
A_VENTANAS = [(5 * 60, 9 * 60), (20 * 60, 22 * 60)]
A_LIVIANO_EXTRA = (14 * 60, 16 * 60)
A_LIVIANO_MAX_CAJAS = 40
B_PICO = [(7 * 60, 9 * 60), (17 * 60, 19 * 60)]
PYP_HORARIOS = [(6 * 60, 9 * 60 + 30), (16 * 60, 20 * 60)]
PYP_DIGITOS = {0: (1, 2), 1: (3, 4), 2: (5, 6), 3: (7, 8), 4: (9, 0)}
# Feriados principales acordados para el escenario de Quito, con fechas efectivas de 2026.
FERIADOS_QUITO_2026 = frozenset({
    "2026-01-01", "2026-02-16", "2026-02-17", "2026-04-03", "2026-05-01", "2026-05-25",
    "2026-08-10", "2026-10-09", "2026-11-02", "2026-11-03", "2026-12-07", "2026-12-25",
})
CIERRE_TUNEL_24_MAYO = 9 * 60
MULTA_ZONA_A = 230
MULTA_PLACA = 115


def norm(texto: str) -> str:
    """Minúsculas, sin tildes ni signos: 'Iñaquito' -> 'inaquito'."""
    t = unicodedata.normalize("NFD", str(texto))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]+", " ", t.lower()).strip()


def zona_de(nombre: str) -> str:
    n = f" {norm(nombre)} "
    for lista, zona in ((ZONA_A, "A"), (ZONA_B, "B")):
        if any(f" {k} " in n for k in lista):
            return zona
    return "C"


def hhmm(minutos: float) -> str:
    m = int(round(minutos)) % (24 * 60)
    return f"{m // 60:02d}:{m % 60:02d}"


def parse_hora(texto: str) -> int:
    m = re.match(r"^\s*(\d{1,2})\s*[:hH.]?\s*(\d{2})?\s*$", str(texto))
    if not m:
        raise ValueError(f"Hora inválida: {texto!r} (usa HH:MM)")
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    if not (0 <= h < 24 and 0 <= mi < 60):
        raise ValueError(f"Hora inválida: {texto!r}")
    return h * 60 + mi


def get_llm() -> ChatGoogleGenerativeAI:
    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise ValueError("Falta GOOGLE_API_KEY. Copia .env.example como .env y pega tu clave "
                         "(https://aistudio.google.com/apikey).")
    return ChatGoogleGenerativeAI(model=LLM_MODEL, google_api_key=api_key)


def get_embeddings() -> GoogleGenerativeAIEmbeddings:
    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise ValueError("Falta GOOGLE_API_KEY. Copia .env.example como .env y pega tu clave "
                         "(https://aistudio.google.com/apikey).")
    return GoogleGenerativeAIEmbeddings(model=EMBEDDING_MODEL, google_api_key=api_key)
