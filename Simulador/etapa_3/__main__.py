"""Ejemplo ejecutable: genera tiempos de escena y entrega; no despacha."""
import argparse
from pathlib import Path

from Simulador.etapa_1 import Escenario

from .generador import GeneradorDuraciones


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raiz", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--semilla", type=int, default=42)
    parser.add_argument("--escenario", default="ejemplo")
    parser.add_argument("--prioridad", default="P3_urgencia")
    parser.add_argument("--macrozona-destino", default="Oriente")
    args = parser.parse_args()

    escenario = Escenario(args.escenario, args.semilla)
    generador = GeneradorDuraciones(args.raiz, escenario)
    escena = generador.generar_escena(args.prioridad)
    entrega = generador.generar_entrega(args.prioridad, args.macrozona_destino)

    print(f"Escenario: {escenario.id}; semilla: {escenario.semilla}.")
    print(
        "Escena: "
        f"{escena.duracion_seg:.2f} s ({escena.duracion_min:.2f} min), "
        f"modelo={escena.modelo.familia}, prioridad={escena.modelo.prioridad_id}."
    )
    print(
        "Entrega: "
        f"{entrega.duracion_seg:.2f} s ({entrega.duracion_min:.2f} min), "
        f"modelo={entrega.modelo.familia}, prioridad={entrega.modelo.prioridad_id}, "
        f"macrozona={entrega.modelo.macrozona_destino_id}."
    )
    print("Etapa 3 completada: no se han calculado viajes ni despachado ambulancias.")


if __name__ == "__main__":
    main()
