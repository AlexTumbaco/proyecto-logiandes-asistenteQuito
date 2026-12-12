"""Chat de consola de LogiAndes.

  python main.py                -> conversación (el asistente RECUERDA los mensajes anteriores)
  python main.py "pregunta"     -> una sola consulta
  python main.py --demo         -> escenario de prueba del enunciado
"""
import sys

from src.orchestrator import ejecutar_consulta, nuevo_thread

ESCENARIO = [
    "Lee la nota de pedido imagenes/nota_pedido_san_roque.png. Para el martes 15 de diciembre de 2026, además de este pedido "
    "tengo 120 cajas para el Mercado Central, 60 para Santa Clara y 90 para Iñaquito. Salgo a las 05:15 con el camión LA-02.",
    "Regístralo.",
    "El conductor es Carlos Mena.",
]


def main() -> None:
    thread = nuevo_thread()
    args = [a for a in sys.argv[1:] if a != "--demo"]
    if "--demo" in sys.argv:
        for t in ESCENARIO:
            print(f"\nTú: {t}\n\nLogiAndes: {ejecutar_consulta(t, thread)}")
        return
    if args:
        print(ejecutar_consulta(" ".join(args), thread))
        return

    print("=== LogiAndes Asistente (escribe 'salir' para terminar) ===")
    while True:
        try:
            entrada = input("\nTú: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n¡Hasta luego!")
            break
        if not entrada:
            continue
        if entrada.lower() in {"salir", "exit", "quit"}:
            print("¡Hasta luego!")
            break
        print(f"\nLogiAndes: {ejecutar_consulta(entrada, thread)}")


if __name__ == "__main__":
    main()
