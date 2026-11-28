"""Demostración de selección y despacho; no ejecuta una jornada."""
from pathlib import Path

from Simulador.etapa_1 import (
    cargar_catalogos, cargar_configuracion_observada, crear_estado_inicial, Escenario,
)
from Simulador.etapa_1.modelos import Atencion, Llamado
from Simulador.etapa_4 import CalculadorViajes
from .flota import GestorFlota


def main():
    raiz = Path(__file__).resolve().parents[2]
    c = cargar_catalogos(raiz)
    configuracion = cargar_configuracion_observada(raiz, c)
    estado = crear_estado_inicial(c, configuracion, Escenario("ejemplo_flota", 42))
    gestor = GestorFlota(c, configuracion, CalculadorViajes(c, raiz))
    llamado = Llamado("PRUEBA-001", 0, 1, "Z001", c.zonas["Z001"].centroide, "P1_reanimacion")
    estado.atenciones[llamado.id] = Atencion(llamado)
    despacho = gestor.despachar(estado, llamado.id)
    print("Llamado sintético de prueba; selección global entre 140 unidades.")
    print(f"Ambulancia: {despacho.ambulancia_id}; ETA: {despacho.viaje.ruta.duracion_min:.6f} min.")
    print("La unidad queda ocupada. El ejemplo no procesa escena, entrega ni retorno.")


if __name__ == "__main__":
    main()
