"""Ejemplo ejecutable con registros sinteticos; no ejecuta el motor operacional."""
from pathlib import Path

from Simulador.etapa_1 import cargar_catalogos

from .exportar import exportar_kpis_csv
from .kpis import calcular_kpis
from .modelos import RegistroAtencion


def main():
    raiz = Path(__file__).resolve().parents[2]
    catalogos = cargar_catalogos(raiz)
    registros = [
        RegistroAtencion("A1", "P1_reanimacion", "Z001", 0, 1, 8),
        RegistroAtencion("A2", "P1_reanimacion", "Z001", 10, 14, 23),
        RegistroAtencion("A3", "P2_emergencia", "Z002", 20, 20, 29),
        RegistroAtencion("A4", "P4_moderada", "Z002", 30, 44, 60),
        RegistroAtencion("A5", "P5_baja", "Z003", 40, 40, 55),
    ]
    resumen = calcular_kpis(registros, catalogos)
    salida = Path(__file__).resolve().parent / "output"
    exportar_kpis_csv(resumen, salida)
    print(f"Atenciones usadas: {resumen.total_atenciones}.")
    print("KPI 1 - respuesta promedio por prioridad:")
    for prioridad, valor in resumen.tiempo_promedio_respuesta_por_prioridad.items():
        print(f"  {prioridad}: {valor:.2f} min")
    print(
        "KPI 5 - llamadas con espera por recurso: "
        f"{resumen.porcentaje_llamadas_con_espera_recurso:.2f}%"
    )
    print(
        "KPI 6 - zonas con cobertura territorial adecuada: "
        f"{resumen.porcentaje_zonas_cobertura_adecuada:.2f}%"
    )
    print(f"Resultados exportados en: {salida}")


if __name__ == "__main__":
    main()
