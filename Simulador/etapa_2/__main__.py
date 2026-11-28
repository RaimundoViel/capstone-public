"""Ejemplo ejecutable: genera demanda; no despacha ambulancias."""
import argparse
from pathlib import Path

from Simulador.etapa_1 import Escenario, cargar_catalogos

from .exportar import exportar_demanda_csv
from .generador import GeneradorDemanda


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raiz", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--dia", type=int, default=1)
    parser.add_argument("--semilla", type=int, default=42)
    parser.add_argument("--escenario", default="ejemplo")
    parser.add_argument(
        "--salida",
        type=Path,
        default=Path(__file__).resolve().parent / "output" / "demanda_generada.csv",
    )
    args = parser.parse_args()

    catalogos = cargar_catalogos(args.raiz)
    escenario = Escenario(args.escenario, args.semilla)
    generador = GeneradorDemanda(catalogos, args.raiz, escenario)
    demanda = generador.generar_jornada(args.dia)
    exportar_demanda_csv(demanda, args.salida, catalogos)

    print(f"Escenario: {escenario.id}; semilla: {escenario.semilla}; dia: {demanda.dia}.")
    print(f"Llamados generados: {len(demanda.llamados)}.")
    for bloque, cantidad in demanda.por_bloque().items():
        print(f"  Bloque {bloque}: {cantidad}")
    print(f"Demanda exportada en: {args.salida}")
    print("Etapa 2 completada: no se han despachado ambulancias ni ejecutado atenciones.")


if __name__ == "__main__":
    main()
