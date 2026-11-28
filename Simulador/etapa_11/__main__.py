import argparse
from datetime import datetime
from pathlib import Path

from . import validar_experimento


def main():
    raiz = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Contraste histórico descriptivo, sin recalibrar parámetros.")
    parser.add_argument("--experimento", required=True, type=Path)
    parser.add_argument("--log", type=Path, default=raiz / "log" / "filas_buenas.csv")
    parser.add_argument("--salida", type=Path)
    parser.add_argument("--verificar-replicas", type=int, default=0,
                        help="Reejecutar las primeras N réplicas del manifiesto y verificar invariantes.")
    parser.add_argument("--muestras-duraciones", type=int, default=1000)
    parser.add_argument("--semilla", type=int, default=2026)
    args = parser.parse_args()
    salida = args.salida or Path(__file__).parent / "output" / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    informe = validar_experimento(args.experimento, args.log, salida,
        verificar_replicas=args.verificar_replicas, muestras_duraciones=args.muestras_duraciones,
        semilla=args.semilla)
    print(f"Informe: {salida.resolve()}")
    print(f"Histórico: {informe['atenciones_historicas']} atenciones; {informe['replicas']} réplicas contrastadas.")
    divergencias = [v for v in informe["verificaciones"] if v["coincide_resultado_guardado"] is False]
    if divergencias:
        print(f"ATENCIÓN: {len(divergencias)} réplicas reejecutadas difieren del resultado guardado.")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
