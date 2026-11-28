# Etapa 3 - Tiempos aleatorios de escena y entrega

Esta etapa genera duraciones aleatorias para dos componentes del ciclo de atencion: tiempo en escena y tiempo de entrega. Su referencia operacional es [etapa 0](../etapa%200.md). No calcula viajes, no selecciona destinos, no despacha ambulancias ni modifica el estado del sistema.

## Que se construyo

| Archivo | Responsabilidad |
|---|---|
| `modelos.py` | Modelo estadistico aplicado y duracion generada. |
| `generador.py` | Lectura de parametros y sorteo de duraciones positivas. |
| `__main__.py` | Ejemplo ejecutable para una prioridad y macrozona de destino. |
| `tests/test_etapa_3.py` | Pruebas de reproducibilidad, unidades, soporte y correspondencia con parametros. |

Se usa Python 3.11 o posterior, sin dependencias externas para esta etapa. Ejecutar desde la **raiz del repositorio**:

```powershell
python -B -m Simulador.etapa_3
python -B -m unittest discover -s Simulador/etapa_3/tests -v
```

Ejemplo con argumentos:

```powershell
python -B -m Simulador.etapa_3 --semilla 2026 --prioridad P2_emergencia --macrozona-destino Oriente
```

## Como funciona este componente

1. Lee `tiempo_escena.csv` desde `Simulador/parametros`.
2. Lee `tiempo_entrega.csv` desde `Simulador/parametros`.
3. Para escena, selecciona el modelo segun `prioridad_id`.
4. Para entrega, selecciona el modelo segun `prioridad_id` y `macrozona_destino_id`.
5. Sortea una duracion en segundos usando la familia y parametros ajustados.
6. Si la duracion sorteada es menor o igual a cero, vuelve a sortear.
7. Devuelve la duracion en segundos y minutos, junto con el modelo aplicado.

## Familias soportadas

| Familia | Parametros usados |
|---|---|
| `norm` | `loc`, `scale` |
| `gamma` | `a`, `loc`, `scale` |
| `lognorm` | `s`, `loc`, `scale` |
| `rayleigh` | `loc`, `scale` |
| `chi2` | `df`, `loc`, `scale` |

Los parametros siguen la convencion de los ajustes consolidados. Las duraciones estadisticas estan en segundos. El simulador operacional trabaja internamente en minutos, por lo que cada salida incluye:

```text
duracion_seg
duracion_min = duracion_seg / 60
```

## Supuestos de modelacion

- El tiempo en escena depende solo de la prioridad.
- El tiempo de entrega depende de prioridad y macrozona de destino.
- Escena y entrega se generan de forma independiente dado su contexto.
- No se inventan modelos para combinaciones sin estimacion.
- Si falta una combinacion, se entrega un error explicito.
- Las duraciones no positivas se rechazan por remuestreo.

## Uso desde Python

```python
from pathlib import Path
from Simulador.etapa_1 import Escenario
from Simulador.etapa_3 import GeneradorDuraciones

raiz = Path.cwd()
generador = GeneradorDuraciones(raiz, Escenario("dia_001", 1234))

escena = generador.generar_escena("P2_emergencia")
entrega = generador.generar_entrega("P2_emergencia", "Oriente")

print(escena.duracion_min, escena.modelo.familia)
print(entrega.duracion_min, entrega.modelo.familia)
```

## Comprobaciones realizadas

Las pruebas automatizadas verifican:

- Misma semilla produce las mismas duraciones.
- Todas las duraciones generadas son positivas.
- La conversion de segundos a minutos es correcta.
- Cada prioridad de escena usa su modelo correspondiente.
- Cada combinacion prioridad-macrozona estimada para entrega usa su modelo correspondiente.
- Las combinaciones inexistentes fallan con error claro.
- Todas las combinaciones estimadas pueden generar al menos una duracion valida.
- Al repetir muchas muestras, las medias simuladas son compatibles con la media del modelo.

## Siguiente paso

Con esta etapa se puede conectar el motor operacional: cuando una ambulancia llegue a escena se sorteara el tiempo de escena, y cuando llegue al destino se sorteara el tiempo de entrega usando la macrozona del destino elegido.
