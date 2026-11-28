"""Ejemplo sintético con cinco prioridades y verificación de cierre."""
from pathlib import Path

from Simulador.etapa_1 import cargar_catalogos, cargar_configuracion_observada, Escenario
from Simulador.etapa_1.modelos import Llamado
from Simulador.etapa_3 import GeneradorDuraciones
from Simulador.etapa_4 import CalculadorViajes
from Simulador.etapa_7 import MotorJornada
from .verificar import verificar_jornada


def main():
    raiz = Path(__file__).resolve().parents[2]
    c = cargar_catalogos(raiz)
    config = cargar_configuracion_observada(raiz, c)
    escenario = Escenario("verificacion_sintetica", 42)
    llamados = [Llamado(f"PRUEBA-{p.rango}", 1079, 5, "Z001", c.zonas["Z001"].centroide, p.id)
                for p in c.prioridades.values()]
    resultado = MotorJornada(c, config, CalculadorViajes(c, raiz),
                            GeneradorDuraciones(raiz, escenario)).ejecutar(llamados, escenario)
    print(verificar_jornada(resultado, c, config))


if __name__ == "__main__":
    main()
