"""Ejemplo ejecutable: carga, valida e inicializa; no simula llamados."""
import argparse
from pathlib import Path

from . import cargar_catalogos, cargar_configuracion_observada, crear_estado_inicial, Escenario
from .configuracion import ConfiguracionInicial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raiz", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--config", type=Path, help="JSON base: cantidad; por defecto usa la flota observada.")
    parser.add_argument("--semilla", type=int, default=42)
    args = parser.parse_args()
    catalogos = cargar_catalogos(args.raiz)
    configuracion = (ConfiguracionInicial.desde_json(args.config) if args.config
                     else cargar_configuracion_observada(args.raiz, catalogos))
    estado = crear_estado_inicial(catalogos, configuracion, Escenario("ejemplo", args.semilla))
    print(f"Catalogos: {len(catalogos.bases)} bases, {len(catalogos.hospitales)} hospitales, "
          f"{len(catalogos.zonas)} zonas, {len(catalogos.congestion)} factores.")
    print(f"Configuracion valida: {len(configuracion.bases_activas)} bases activas, "
          f"{len(estado.ambulancias)} ambulancias.")
    print("Inicio: 06:00; todas disponibles en su base; cola vacia.")
    print("Etapa 1 completada: no se han generado llamados ni ejecutado atenciones.")


if __name__ == "__main__":
    main()
