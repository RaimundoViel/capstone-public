"""Ejemplo determinista, sin ejecutar una jornada ni modificar archivos."""
from pathlib import Path

from Simulador.etapa_1 import cargar_catalogos
from .viajes import CalculadorViajes


def main():
    raiz = Path(__file__).resolve().parents[2]
    catalogos = cargar_catalogos(raiz)
    calculador = CalculadorViajes(catalogos, raiz)
    hospital = catalogos.hospitales["H01"]
    retorno = calculador.crear_retorno(hospital.posicion, "B01", 1079)
    ruta = retorno.ruta
    print("Ejemplo de retorno H01 -> B01 iniciado a las 23:59.")
    print(f"Ruta: {ruta.orientacion}; bloque: {ruta.bloque_id}.")
    print(f"Distancia: {ruta.distancia_km:.6f} km; duración: {ruta.duracion_min:.6f} min.")
    print(f"Posición a mitad del viaje: {retorno.posicion_en(1079 + ruta.duracion_min / 2)}")
    print(f"Arribo: minuto {retorno.fin_min:.6f} desde las 06:00.")
    print("No se han despachado ambulancias ni modificado estados operacionales.")


if __name__ == "__main__":
    main()
