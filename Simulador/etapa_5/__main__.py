"""Ejemplo individual con parámetros reales y llamado sintético identificado."""
from pathlib import Path

from Simulador.etapa_1 import (
    Escenario, cargar_catalogos, cargar_configuracion_observada, crear_estado_inicial,
)
from Simulador.etapa_1.modelos import Llamado
from Simulador.etapa_3 import GeneradorDuraciones
from Simulador.etapa_4 import CalculadorViajes
from .motor import MotorUnaAtencion


def main():
    raiz = Path(__file__).resolve().parents[2]
    catalogos = cargar_catalogos(raiz)
    configuracion = cargar_configuracion_observada(raiz, catalogos)
    escenario = Escenario("ejemplo_individual", 42)
    estado = crear_estado_inicial(catalogos, configuracion, escenario)
    llamado = Llamado("PRUEBA-001", 1079, 5, "Z001", catalogos.zonas["Z001"].centroide,
                      "P1_reanimacion")
    motor = MotorUnaAtencion(catalogos, configuracion, CalculadorViajes(catalogos, raiz),
                            GeneradorDuraciones(raiz, escenario))
    resultado = motor.ejecutar(estado, llamado, "A001")
    print("Llamado sintético de prueba recibido a las 23:59; unidad explícita A001.")
    for registro in resultado.registros:
        print(f"{registro.minuto:.6f} min: {registro.tipo} ({registro.estado_unidad.value})")
    print(f"Destino: {resultado.atencion.destino_id}; flota final disponible: "
          f"{sum(u.disponible for u in estado.ambulancias.values())}.")


if __name__ == "__main__":
    main()
