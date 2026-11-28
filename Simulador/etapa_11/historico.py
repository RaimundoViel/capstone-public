"""Lectura del log histórico sin modificarlo ni inferir causas de espera."""
import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from math import isfinite

from Simulador.etapa_9 import RegistroAtencion


@dataclass(frozen=True)
class AtencionHistorica:
    dia: int
    bloque: int
    registro: RegistroAtencion
    escena_min: float
    entrega_min: float
    macrozona_destino: str
    x: float
    y: float


def leer_historico(ruta, catalogos):
    grupos = {}
    with Path(ruta).open(encoding="utf-8-sig", newline="") as archivo:
        for fila in csv.DictReader(archivo, delimiter=";"):
            i, n = fila["atencion_id"], int(fila["secuencia_evento"])
            grupo = grupos.setdefault(i, {})
            if n not in range(1, 7) or n in grupo:
                raise ValueError(f"Secuencia duplicada o inválida: {i}/{n}.")
            grupo[n] = (datetime.fromisoformat(fila["fecha_hora_evento"]),
                        int(fila["dia"]), fila["prioridad"], int(fila["bloque_llegada"]),
                        fila["zona"], fila["macrozona"],
                        float(fila["x_km"].replace(",", ".")),
                        float(fila["y_km"].replace(",", ".")))
    datos, fronteras = [], []
    for i, grupo in grupos.items():
        if set(grupo) != set(range(1, 7)):
            raise ValueError(f"Atención histórica incompleta: {i}.")
        primero = grupo[1]
        fecha, dia, prioridad, bloque, zona, _, x, y = primero
        if prioridad not in catalogos.prioridades or zona not in catalogos.zonas or bloque not in catalogos.bloques:
            raise ValueError(f"Referencias históricas desconocidas: {i}.")
        if grupo[5][5] not in catalogos.macrozonas or dia < 1 or not all(isfinite(v) for v in (x, y)):
            raise ValueError(f"Día, coordenadas o macrozona de destino inválidos: {i}.")
        if any(g[1:4] != primero[1:4] for g in grupo.values()):
            raise ValueError(f"Metadatos inconsistentes: {i}.")
        inicio = fecha.replace(hour=6, minute=0, second=0, microsecond=0)
        tiempos = [(grupo[n][0] - inicio).total_seconds() / 60 for n in range(1, 7)]
        if any(a > b for a, b in zip(tiempos, tiempos[1:])):
            raise ValueError(f"Tiempos históricos desordenados: {i}.")
        if catalogos.bloque_en(tiempos[0], recepcion=True) != bloque:
            fronteras.append(i)  # Se preserva la etiqueta histórica para conteos.
        registro = RegistroAtencion(i, prioridad, zona, *tiempos[:3])
        datos.append(AtencionHistorica(dia, bloque, registro, tiempos[3] - tiempos[2],
                                     tiempos[5] - tiempos[4], grupo[5][5], x, y))
    if not datos:
        raise ValueError("El log histórico está vacío.")
    return tuple(datos), tuple(fronteras)
