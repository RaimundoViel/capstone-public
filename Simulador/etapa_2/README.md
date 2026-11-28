# Etapa 2 - Generacion de escenarios y demanda

Esta etapa genera los llamados exogenos de una jornada. Su referencia operacional es [etapa 0](../etapa%200.md). No despacha ambulancias, no calcula viajes, no aplica cola ni modifica el estado operacional construido en etapa 1.

## Que se construyo

| Archivo | Responsabilidad |
|---|---|
| `modelos.py` | Contenedor `DemandaGenerada`, con escenario, dia y llamados. |
| `generador.py` | Generacion de cantidad, instantes, zona, coordenadas y prioridad. |
| `exportar.py` | Escritura de la demanda generada a CSV. |
| `__main__.py` | Ejemplo ejecutable de una jornada completa. |
| `tests/test_etapa_2.py` | Pruebas de reproducibilidad, rangos y compatibilidad estadistica. |

Se usa Python 3.11 o posterior, sin dependencias externas para esta etapa. Ejecutar desde la **raiz del repositorio**:

```powershell
python -B -m Simulador.etapa_2
python -B -m unittest discover -s Simulador/etapa_2/tests -v
```

Resultado esperado del ejemplo:

```text
Escenario: ejemplo; semilla: 42; dia: 1.
Llamados generados: ...
  Bloque 1: ...
  Bloque 2: ...
  Bloque 3: ...
  Bloque 4: ...
  Bloque 5: ...
Demanda exportada en: Simulador/etapa_2/output/demanda_generada.csv
Etapa 2 completada: no se han despachado ambulancias ni ejecutado atenciones.
```

Para controlar la semilla, dia o salida:

```powershell
python -B -m Simulador.etapa_2 --dia 7 --semilla 2026 --escenario prueba --salida Simulador/etapa_2/output/demanda_dia_007.csv
```

## Como funciona este componente

1. Lee los catalogos de etapa 1 desde `Simulador/parametros`.
2. Lee `lambda_poisson` desde `bloques.csv`.
3. Lee probabilidades de zona desde `probabilidades_zona.csv`.
4. Lee probabilidades de prioridad desde `prioridades.csv`.
5. Para cada bloque, genera `N_b ~ Poisson(lambda_b)`.
6. Condicionado a `N_b`, genera `N_b` instantes uniformes dentro del bloque y los ordena.
7. Para cada llamado, sortea zona, prioridad y coordenadas uniformes dentro de la zona.
8. Devuelve una `DemandaGenerada` y opcionalmente la exporta a CSV.

## Supuestos de modelacion

- Los cinco conteos por bloque se generan de forma independiente.
- Los instantes son uniformes dentro de cada bloque.
- La zona se genera con una distribucion categorica global.
- La prioridad se genera con una distribucion categorica global.
- Las coordenadas son uniformes dentro del rectangulo de la zona sorteada.
- En esta primera version, cantidad, instante, zona, coordenadas y prioridad se generan separados del despacho.
- Las lambdas Poisson provienen de los primeros 48 dias de estimacion.
- Las probabilidades de zona y prioridad provienen de los 60 dias limpios disponibles.

## Uso desde Python

```python
from pathlib import Path
from Simulador.etapa_1 import Escenario, cargar_catalogos
from Simulador.etapa_2 import GeneradorDemanda, exportar_demanda_csv

raiz = Path.cwd()
catalogos = cargar_catalogos(raiz)
escenario = Escenario(id="dia_001", semilla=1234)
generador = GeneradorDemanda(catalogos, raiz, escenario)
demanda = generador.generar_jornada(dia=1)

print(len(demanda.llamados))
print(demanda.por_bloque())
exportar_demanda_csv(demanda, "Simulador/etapa_2/output/demanda.csv", catalogos)
```

Tambien se puede generar un solo bloque:

```python
llamados_bloque_3 = generador.generar_bloque(dia=1, bloque_id=3)
```

## Convenciones de implementacion

- Los tiempos internos son minutos transcurridos desde las 06:00.
- Los bloques son semiabiertos: el inicio pertenece al bloque y el fin no.
- Los identificadores generados usan el formato `SIM-D001-A00001`.
- En una jornada, los identificadores son correlativos a traves de los cinco bloques.
- La salida queda ordenada temporalmente porque los bloques se recorren en orden y los instantes se ordenan dentro de cada bloque.
- El generador recibe un `Escenario`; la semilla vive ahi y controla toda la realizacion.
- Misma semilla, mismo dia y mismos parametros producen exactamente la misma demanda.
- El generador no crea atenciones ni modifica ambulancias; solo crea objetos `Llamado`.

## Comprobaciones realizadas

Las pruebas automatizadas verifican:

- Misma semilla produce la misma demanda.
- Semillas distintas producen realizaciones distintas.
- Todos los instantes quedan dentro del bloque correspondiente.
- Todas las coordenadas quedan dentro de los limites de la zona sorteada.
- Todas las zonas y prioridades existen en los catalogos.
- Los identificadores son unicos y siguen el formato esperado.
- La demanda se puede exportar a CSV.
- Al repetir muchas jornadas, los conteos promedio son compatibles con las lambdas.
- Al repetir muchas jornadas, las frecuencias de zona y prioridad son compatibles con sus probabilidades.

## Siguiente paso

Con esta demanda generada se puede avanzar hacia el motor operacional: crear atenciones, mantener cola, seleccionar ambulancia por ETA, calcular viajes, destinos, tiempos de escena y entrega, y registrar los seis eventos de cada atencion.
