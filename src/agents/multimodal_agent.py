"""Agente Multimodal: Gemini con visión lee la nota de pedido y devuelve JSON validado."""
import base64
import json
import re
from io import BytesIO
from pathlib import Path

from langchain_core.messages import HumanMessage
from PIL import Image

from src.config import DATOS_DIR, get_llm

# Few Shot: un ejemplo del JSON esperado ayuda al modelo a respetar el formato
PROMPT_NOTA = """Eres el agente de lectura de notas de pedido de LogiAndes S.A. (lácteos).
Lee la imagen (puede estar escrita a mano) y devuelve SOLO un JSON, sin texto adicional ni ```.

Campos: mercado, comerciante, producto, cajas (número entero), urgente (true/false), hora_limite (HH:MM o null), fecha (AAAA-MM-DD o null).
Si un dato no se ve o no existe, usa null. NO inventes datos.

Ejemplo de salida:
{"mercado": "Cotocollao", "comerciante": "Luis Pérez - puesto 7", "producto": "Yogurt 1 L (caja x 12)",
 "cajas": 40, "urgente": false, "hora_limite": null, "fecha": "2026-03-02"}"""


def _resolver_ruta(ruta: str | Path) -> Path:
    for c in (Path(ruta), DATOS_DIR / ruta, DATOS_DIR / "imagenes" / Path(ruta).name):
        if c.exists():
            return c
    raise FileNotFoundError(f"No se encontró la imagen '{ruta}'.")


def _a_json(texto: str) -> dict:
    texto = re.sub(r"^```(?:json)?|```$", "", texto.strip(), flags=re.MULTILINE).strip()
    m = re.search(r"\{.*\}", texto, flags=re.DOTALL)
    return json.loads(m.group(0)) if m else {}


def validar_nota(d: dict) -> list[str]:
    """Política sección 11: sin nombre de mercado o sin número de cajas, la nota no se acepta."""
    faltan = []
    if not str(d.get("mercado") or "").strip():
        faltan.append("nombre del mercado")
    try:
        if int(d.get("cajas") or 0) <= 0:
            raise ValueError
    except (TypeError, ValueError):
        faltan.append("número de cajas")
    return faltan


def formatear_nota(r: dict) -> str:
    if not r["aceptada"]:
        return ("NOTA RECHAZADA (política sección 11): falta " + " y ".join(r["faltan"]) +
                ". Pídele al mercado que envíe una nota completa.")
    return ("NOTA ACEPTADA. " + json.dumps(r["datos"], ensure_ascii=False) +
            "\nSiguiente paso: ubica el mercado con buscar_lugar_quito antes de calcular la ruta.")


def leer_nota_pedido_imagen(ruta_imagen: str | Path) -> str:
    """Analiza la imagen y devuelve el texto listo para el orquestador (ACEPTADA con JSON o RECHAZADA)."""
    try:
        ruta = _resolver_ruta(ruta_imagen)
    except FileNotFoundError as e:
        return f"Error: {e}"
    with Image.open(ruta) as img:
        buffer = BytesIO()
        img.convert("RGB").save(buffer, format="PNG")
    b64 = base64.b64encode(buffer.getvalue()).decode("utf-8")
    msg = HumanMessage(content=[{"type": "text", "text": PROMPT_NOTA},
                                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}}])
    resp = get_llm().invoke([msg]).content
    texto = resp if isinstance(resp, str) else "".join(b.get("text", "") for b in resp if isinstance(b, dict))
    try:
        datos = _a_json(texto)
    except json.JSONDecodeError:
        return "No se pudo interpretar la imagen como nota de pedido. Pide una imagen más clara."
    faltan = validar_nota(datos)
    return formatear_nota({"aceptada": not faltan, "faltan": faltan, "datos": datos})
