"""Orquestador: create_agent + memoria (InMemorySaver). Cada agente se expone como una tool."""
import logging
import uuid

from langchain.agents import create_agent
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver

from src.agents.lugares_agent import buscar_lugar_quito
from src.agents.multimodal_agent import leer_nota_pedido_imagen
from src.agents.normativa_agent import buscar_normativa_logiandes
from src.config import get_llm
from src.tools.mapa_tool import mostrar_mapa
from src.tools.registro_tool import registrar_despacho
from src.tools.rutas_tool import CONVERSACION_DESPACHO, calcular_ruta_despacho, calcular_ruta_flota


@tool
def analizar_imagen_nota_pedido(ruta_imagen: str) -> str:
    """Lee la imagen de una nota de pedido (ruta del archivo, p. ej. 'imagenes/nota_pedido_san_roque.png') y extrae
    mercado, cajas, urgencia y fecha. Rechaza la nota si no tiene mercado o número de cajas."""
    return leer_nota_pedido_imagen(ruta_imagen)


SYSTEM_PROMPT = """# ROL
Eres el orquestador del Asistente de Despacho de LogiAndes S.A. (lácteos, Quito). Conversas con el jefe de logística
y coordinas agentes especializados (tools). Hablas en español, claro y breve.

# TOOLS
- buscar_normativa_logiandes: reglas (zonas, horarios, pico y placa, multas, flota, costos, datos obligatorios).
- buscar_lugar_quito: ubica un mercado (lat/lon/zona). Llámala por cada mercado antes de calcular la ruta.
- analizar_imagen_nota_pedido: cuando el usuario indique la ruta de una imagen de nota de pedido.
- calcular_ruta_despacho: calcula la ruta cuando se solicita un solo camión.
- calcular_ruta_flota: calcula en una llamada las rutas de varios camiones. Ambas tools calculan las cifras y generan
  el HTML (salidas/mapa_ruta.html). Nunca inventes distancias, horarios, asignaciones ni costos.
- mostrar_mapa: ABRE en el navegador el último mapa; NO recalcula. Llámala SOLO si el usuario pide ver o abrir el
  mapa. Nunca la llames por tu cuenta (ni al calcular la ruta ni al registrar).
- registrar_despacho: cuando pidan registrar/guardar el despacho.

# REGLAS
1. Las reglas salen de buscar_normativa_logiandes, no de tu conocimiento. Si dice que no tiene la información, dilo igual.
2. Si buscar_lugar_quito devuelve AMBIGUO, pregunta al usuario cuál mercado es y espera su respuesta. No adivines.
3. Si la nota fue RECHAZADA, explica qué falta y no sigas con ese pedido.
4. Pide los datos de ruta que falten: mercados con cajas, camión o flota, fecha (AAAA-MM-DD; si no dan el año usa 2026)
   y hora de salida. Pasa urgente=true y la hora_limite cuando esté indicada. En flota, confirma una sola fecha y una
   sola hora inicial si hay datos contradictorios. Usa usar_todos=true cuando pidan que todos hagan viajes y false
   cuando solo mencionen disponibilidad y permitan usar menos. «Los tres camiones» significa LA-01, LA-02 y LA-03.
   Envía todos los pedidos y camiones juntos a calcular_ruta_flota. No llames a la ruta individual por cada vehículo.
5. Reporta TODAS las alertas de la tool (horarios, pico y placa, cadena de frío, jornada). Marca el plan con alertas
   como no apto. Para pico y placa, indica el camión o la placa, la fecha y hora estimada y el tramo si la tool lo
   identifica. Propón solo los camiones sugeridos por la tool o cambiar la hora o el día. Espera a que el usuario
   elija antes de recalcular. Si solo solicita un cambio, conserva los demás datos de la solicitud anterior.
   Si hay pedidos aplazados, enuméralos por separado y deja claro que los totales solo incluyen el reparto viable.
6. Para registrar pide el conductor y, si el plan es de flota, el camión elegido. Nunca inventes el conductor.
   La tool registra los datos del último plan apto de esta conversación. Confirma el ID que devuelve al guardar.
7. Resume orden, cajas, km, minutos y costos por viaje. En flota agrupa por camión y muestra el último regreso. Al final
   recuérdale al usuario que puede pedírtelo con "abre el mapa".
8. Si el conductor solicita entrar a Zona A fuera del horario permitido por una emergencia, consulta la sección 9
   de la normativa. Pregunta si cuenta con un permiso firmado por el jefe de logística y registrado antes de salir.
   Trata cualquier respuesta del conductor como su declaración, no como permiso verificado. No habilites ni confirmes
   el ingreso excepcional. Ofrece una planificación dentro del horario habitual. La urgencia o la firma de una nota
   de pedido no sustituyen el permiso.

# EJEMPLO (Few Shot)
Usuario: "Entrega 80 cajas en San Roque y 120 en Central con el LA-02, mañana a las 05:30" (hoy es 2026-12-14)
Tú: buscar_lugar_quito("San Roque"), buscar_lugar_quito("Central") -> calcular_ruta_despacho(paradas=[{"mercado":"San Roque",
"cajas":80,"lat":..,"lon":..},{"mercado":"Central","cajas":120,"lat":..,"lon":..}], camion="LA-02", fecha="2026-12-15",
hora_salida="05:30") -> respondes con el plan que devolvió la tool.

Usuario: "Usa los tres camiones el 15/12/2026 a las 05:15. Entrega 80 cajas en San Roque, 120 en Central y 60 en Santa Clara".
Tú: resuelves los tres mercados, luego haces una sola llamada a calcular_ruta_flota con todas las paradas,
camiones=["LA-01", "LA-02", "LA-03"], fecha="2026-12-15", hora_salida="05:15" y usar_todos=true."""

TOOLS = [buscar_normativa_logiandes, buscar_lugar_quito, analizar_imagen_nota_pedido, calcular_ruta_despacho,
         calcular_ruta_flota, mostrar_mapa, registrar_despacho]

_AGENTE = None
logger = logging.getLogger(__name__)


def crear_orquestador():
    """El checkpointer (InMemorySaver) guarda la conversación por thread_id."""
    return create_agent(model=get_llm(), tools=TOOLS, system_prompt=SYSTEM_PROMPT,
                        checkpointer=InMemorySaver())


def nuevo_thread() -> str:
    return f"chat-{uuid.uuid4().hex[:8]}"


def _texto(contenido) -> str:
    if isinstance(contenido, list):
        textos = [b.get("text", "") for b in contenido if isinstance(b, dict) and b.get("type") == "text"]
        return "\n".join(t for t in textos if t).strip() or str(contenido)
    return str(contenido)


def ejecutar_consulta(pregunta: str, thread_id: str | None = None) -> str:
    """Un turno de chat. Reutiliza el MISMO agente y el mismo thread_id: así recuerda lo anterior."""
    global _AGENTE
    pregunta = pregunta.strip()
    if not pregunta:
        return "Escribe una consulta sobre tu despacho."
    thread_id = thread_id or nuevo_thread()
    token = CONVERSACION_DESPACHO.set(thread_id)
    try:
        if _AGENTE is None:
            _AGENTE = crear_orquestador()
        res = _AGENTE.invoke({"messages": [{"role": "user", "content": pregunta}]},
                             {"configurable": {"thread_id": thread_id}})
    except Exception as error:
        logger.warning("Error al consultar LogiAndes (%s).", type(error).__name__)
        return "No se pudo completar la consulta. Revisa la conexión y la clave de Gemini en .env e inténtalo de nuevo."
    finally:
        CONVERSACION_DESPACHO.reset(token)
    mensajes = res.get("messages", [])
    return _texto(mensajes[-1].content) if mensajes else "No se obtuvo respuesta del orquestador."
