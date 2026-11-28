"""Simula jornadas con retención y rutas HV por defecto, y exporta sus KPIs."""
import argparse
from datetime import datetime
from importlib import import_module
from pathlib import Path
from time import perf_counter

from Simulador.etapa_1 import cargar_catalogos, cargar_configuracion_observada, ConfiguracionInicial
from Simulador.etapa_4 import CalculadorViajes
from . import (
    EscenarioSimulacion, PlanExperimento, preparar_experimento, ejecutar_experimento,
    resumir_resultados, exportar_experimento,
)


MOTOR_RETENCION = "Simulador.etapa_10.motor:crear_motor_con_retencion"
MOTOR_SIN_RETENCION = "Simulador.etapa_10.motor:crear_motor"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replicas", type=int, default=30)
    parser.add_argument("--semilla", type=int, default=42)
    parser.add_argument("--confianza", type=float, default=0.95)
    parser.add_argument("--escenario", default="jornada_observada")
    parser.add_argument("--bloques", type=int, nargs="+", default=[1, 2, 3, 4, 5],
                        help="Bloques a reportar; siempre se simula toda la jornada.")
    parser.add_argument("--config", type=Path,
                        help="JSON {base: ambulancias}; por defecto, distribución observada.")
    parser.add_argument("--salida", type=Path)
    modalidad = parser.add_mutually_exclusive_group()
    modalidad.add_argument("--motor", help="Motor alternativo: modulo:funcion (opción avanzada).")
    modalidad.add_argument("--sin-retencion", action="store_true",
                           help="Desactiva retención; conserva rutas HV.")
    modalidad.add_argument("--solo-preparar", action="store_true",
                           help="Genera entradas sin ejecutar el simulador ni calcular KPIs.")
    parser.add_argument("--version-motor", help="Version identificable, por ejemplo un commit Git.")
    args = parser.parse_args(argv)
    inicio = perf_counter()
    raiz = Path(__file__).resolve().parents[2]
    try:
        plan = PlanExperimento((EscenarioSimulacion(args.escenario, tuple(args.bloques)),),
                              args.replicas, args.semilla, args.confianza)
        catalogos = cargar_catalogos(raiz)
        config = (ConfiguracionInicial.desde_json(args.config) if args.config
                  else cargar_configuracion_observada(raiz, catalogos))
        config.validar(catalogos)
        fabrica = None
        version_motor = args.version_motor
        if not args.solo_preparar:
            motor = args.motor or (MOTOR_SIN_RETENCION if args.sin_retencion else MOTOR_RETENCION)
            if not version_motor:
                if motor not in (MOTOR_RETENCION, MOTOR_SIN_RETENCION):
                    parser.error("Un --motor personalizado requiere --version-motor.")
                # Los hashes del código exacto se guardan también en los resultados.
                version_motor = f"{motor}|rutas={CalculadorViajes.regla_rutas}"
            modulo, nombre = motor.split(":", 1)
            fabrica = getattr(import_module(modulo), nombre)
            if not callable(fabrica):
                parser.error("La fabrica de motor debe ser invocable.")
        elif args.version_motor:
            parser.error("--version-motor no se aplica con --solo-preparar.")
        salida = args.salida or Path(__file__).resolve().parent / "output" / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        if salida.exists():
            parser.error("La carpeta de salida ya existe. Elegir otra para no mezclar ejecuciones.")
        realizaciones = preparar_experimento(raiz, plan)
        resultados = resumen = None
        if fabrica is not None:
            print(f"Ejecutando {plan.replicas} jornadas. Motor: {version_motor}", flush=True)
            resultados = ejecutar_experimento(raiz, realizaciones, config, fabrica,
                                               version_motor=version_motor,
                                               al_completar_replica=lambda completadas, total:
                                               print(f"{completadas}/{total} replicas terminadas", flush=True))
            resumen = resumir_resultados(resultados, catalogos, plan.confianza)
        exportar_experimento(raiz, salida, plan, config, realizaciones,
                            resultados=resultados, resumen=resumen)
    except (ValueError, OSError, ImportError, AttributeError, RuntimeError) as exc:
        parser.exit(1, f"Error: {exc}\n")
    print(f"Replicas: {len(realizaciones)}. Bloques continuos: 1 a 5.")
    print(f"Llamados generados: {sum(len(r.llamados) for r in realizaciones)}.")
    if resultados is None:
        print("Estado: PREPARADO SIN MOTOR. No se han simulado atenciones ni calculado KPIs.")
        print("Para simular atenciones, ejecutar sin --solo-preparar.")
    else:
        print(f"Estado: EJECUTADO. Intervalos entre replicas al {100 * plan.confianza:g}%.")
    print(f"Archivos: {salida.resolve()}")
    transcurrido = perf_counter() - inicio
    print(f"Tiempo total (preparacion, ejecucion y exportacion): {transcurrido:.2f} s ({transcurrido / 60:.2f} min).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
