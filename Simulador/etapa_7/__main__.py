"""Ejemplo pequeño de llegadas simultáneas, no una demanda estadística."""
from pathlib import Path

from Simulador.etapa_1 import cargar_catalogos, cargar_configuracion_observada, Escenario
from Simulador.etapa_1.modelos import Llamado
from Simulador.etapa_3 import GeneradorDuraciones
from Simulador.etapa_4 import CalculadorViajes
from .motor import MotorJornada


def main():
    raiz = Path(__file__).resolve().parents[2]
    c = cargar_catalogos(raiz)
    config = cargar_configuracion_observada(raiz, c)
    escenario = Escenario("ejemplo_cola", 42)
    llamados = [Llamado(f"PRUEBA-{p.rango}", 1079, 5, "Z001",
                       c.zonas["Z001"].centroide, p.id) for p in c.prioridades.values()]
    resultado = MotorJornada(c, config, CalculadorViajes(c, raiz),
                            GeneradorDuraciones(raiz, escenario)).ejecutar(llamados, escenario)
    print("Cinco llamados sintéticos simultáneos a las 23:59.")
    for r in resultado.registros:
        if r.tipo == "despacho":
            print(f"{r.llamado_id}: {r.ambulancia_id}, despacho {r.minuto:.6f} min.")
    print(f"Fin: {resultado.estado.minuto_actual:.6f}; pendientes: {len(resultado.estado.cola)}.")


if __name__ == "__main__":
    main()
