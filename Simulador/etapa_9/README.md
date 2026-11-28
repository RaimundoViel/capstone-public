> **Actualización:** con retención activada, la integración entrega explícitamente la espera por recurso y la retención. El KPI 5 excluye esta última; `esperas_atenciones.csv` guarda sus componentes. Las equivalencias sin retención que siguen se refieren a la modalidad original. Véase [retención](../etapa_7/RETENCION.md).

# Etapa 9 - Registro y KPIs de una ejecucion

Esta etapa consolida indicadores desde los registros finales de una ejecucion. Su referencia operacional es [etapa 0](../etapa%200.md). No ejecuta el motor, no despacha ambulancias y no decide rutas; consume atenciones ya cerradas por las etapas operacionales.

## Que se construyo

| Archivo | Responsabilidad |
|---|---|
| `modelos.py` | Registro minimo de atencion, detalle de cobertura por zona y resumen de KPIs. |
| `kpis.py` | Calculo de los seis KPIs vigentes. |
| `exportar.py` | Exportacion de KPIs a CSV. |
| `integracion.py` | Adaptación de etapa 7 y exportación de registros operacionales. |
| `__main__.py` | Ejemplo ejecutable con registros sinteticos. |
| `tests/test_etapa_9.py` | Pruebas de calculo, cobertura geografica, percentiles y errores. |

Se usa Python 3.11 o posterior, sin dependencias externas para esta etapa. Ejecutar desde la **raiz del repositorio**:

```powershell
python -B -m Simulador.etapa_9
python -B -m unittest discover -s Simulador/etapa_9/tests -v
```

## Contrato de entrada

La etapa 9 espera una tabla de atenciones cerradas. Cada registro debe contener al menos:

| Campo | Significado |
|---|---|
| `atencion_id` | Identificador unico de la atencion. |
| `prioridad_id` | Prioridad clinica del llamado. |
| `zona_id` | Zona del paciente. |
| `recepcion_min` | Minuto de recepcion desde las 06:00. |
| `despacho_min` | Minuto en que se despacho la ambulancia. |
| `llegada_escena_min` | Minuto de llegada al paciente/inicio de escena. |
| `espera_recurso_min` | Opcional; espera atribuida a falta de ambulancia disponible. |

Si `espera_recurso_min` no viene informado, se calcula como:

```text
espera_recurso_min = despacho_min - recepcion_min
```

En esta primera version sin retencion estrategica, esa espera representa la espera por recurso usada en el KPI 5.

## KPIs vigentes

1. **Tiempo promedio de respuesta por prioridad**  
   Objetivo: disminuir tiempos de respuesta.

2. **Tiempo promedio de respuesta por zona**  
   Objetivo: cobertura completa del territorio.

3. **Porcentaje de llamadas atendidas dentro de su tiempo objetivo por prioridad**  
   Objetivo: disminuir tiempos de respuesta y cumplir los estandares clinicos.

4. **Percentiles 90, 95 y 99 del tiempo de respuesta por prioridad**  
   Objetivo: robustez y equilibrio; evitar que el promedio oculte casos extremos.

5. **Porcentaje de llamadas que quedan en espera por falta de ambulancias disponibles**  
   Objetivo: robustez ante escenarios exigentes.

6. **Porcentaje de zonas con cobertura territorial adecuada**  
   Objetivo: cobertura y robustez geografica.

## Definiciones operacionales

Respuesta:

```text
T_respuesta = llegada_escena_min - recepcion_min
```

En esta version, sin retencion estrategica:

```text
T_respuesta = T_espera_recurso + T_viaje_al_paciente
```

Cumplimiento:

```text
respuesta_min <= objetivo_respuesta_min(prioridad)
```

Los objetivos se leen desde `Simulador/parametros/prioridades.csv`.

## KPI 6: cobertura territorial adecuada

Para cada zona con demanda:

1. Se identifica la prioridad mas grave registrada en esa zona. La gravedad corresponde al menor `rango` del catalogo: P1 antes que P2, etc.
2. Se filtran solo los llamados de esa prioridad critica.
3. Se calcula el porcentaje de esos llamados atendidos dentro de su objetivo.
4. La zona se considera adecuadamente cubierta si ese porcentaje es al menos 80%.

El KPI final es:

```text
zonas_cubiertas / zonas_con_demanda
```

Las zonas sin demanda no entran al denominador.

## Exportacion

`exportar_kpis_csv` genera:

```text
kpi_01_respuesta_por_prioridad.csv
kpi_02_respuesta_por_zona.csv
kpi_03_cumplimiento_por_prioridad.csv
kpi_04_percentiles_por_prioridad.csv
kpi_05_espera_recurso.csv
kpi_06_cobertura_geografica.csv
resumen_ejecucion.csv
```

## Uso desde Python

```python
from pathlib import Path
from Simulador.etapa_1 import cargar_catalogos
from Simulador.etapa_9 import RegistroAtencion, calcular_kpis

raiz = Path.cwd()
catalogos = cargar_catalogos(raiz)
registros = [
    RegistroAtencion("A1", "P1_reanimacion", "Z001", 0, 1, 8),
    RegistroAtencion("A2", "P2_emergencia", "Z002", 5, 8, 16),
]

resumen = calcular_kpis(registros, catalogos)
print(resumen.tiempo_promedio_respuesta_por_prioridad)
```

## Comprobaciones realizadas

Las pruebas automatizadas verifican:

- Promedio de respuesta por prioridad.
- Promedio de respuesta por zona.
- Cumplimiento de objetivo por prioridad.
- Percentiles 90, 95 y 99 por prioridad.
- Porcentaje de llamadas con espera por recurso.
- Cobertura geografica adecuada por zona.
- Rechazo de prioridades, zonas y atenciones duplicadas.
- Exportacion de los seis archivos CSV.

## Jornadas vacías y resumen general

Una jornada sin llamados es válida: `total_atenciones = 0`, diccionarios por
prioridad/zona vacíos y porcentajes de espera y cobertura `None`. Los CSV escriben
celdas vacías para esos porcentajes, nunca 0 % o 100 %. Los archivos de detalle
sin observaciones conservan sus encabezados. Las prioridades o zonas sin demanda
se omiten de los resultados por grupo también en jornadas no vacías.

`resumen_ejecucion.csv` contiene total de atenciones, porcentaje con espera,
zonas con demanda, zonas cubiertas y porcentaje global de cobertura adecuada.
El CSV de KPI 6 conserva exclusivamente el detalle por zona. Los porcentajes usan
escala 0–100; los tiempos de respuesta están en minutos. Los percentiles usan
interpolación lineal en la posición `(n - 1) * p / 100` de los valores ordenados.

## Integración con etapa 7

```python
from Simulador.etapa_9 import adaptar_resultado_jornada, exportar_resultado_jornada

# resultado = MotorJornada(...).ejecutar(llamados, escenario)
informe = adaptar_resultado_jornada(resultado, catalogos)  # Solo memoria.
informe = exportar_resultado_jornada(resultado, catalogos, carpeta_salida)
```

El adaptador construye `RegistroAtencion` desde las atenciones cerradas, calcula
los KPIs oficiales y verifica que los seis eventos clínicos y los dos de retorno
coincidan con sus hitos. No ejecuta decisiones, modifica resultados ni depende de
etapa 8, que sigue pendiente. Una ejecución incompleta o inconsistente se rechaza
antes de escribir archivos.

La exportación integrada añade:

- `eventos_clinicos.csv`: seis marcas por atención, con secuencia 1–6.
- `eventos_internos.csv`: inicio de retorno y llegada a base o interrupción,
  con sus estados, duración y distancia efectivamente recorridas hasta cada marca.
  Una interrupción no equivale a una llegada a base. El adaptador exige exactamente
  uno de esos dos cierres por retorno. Los seis eventos clínicos no cambian.
- `historial_cola_disponibilidad.csv`: conteos del motor, preservando filas
  simultáneas y su orden. La última fila de cada instante rige hasta el siguiente.

Estos tres archivos incluyen escenario, semilla y orden de registro. El log clínico
completa retrospectivamente ambulancia, base inicial y destino, sin alterar la
recepción original del motor. Es compatible en significado con las seis marcas
históricas; no replica exactamente todas las columnas del log original. Los tiempos
son minutos desde las 06:00, sin recortar valores posteriores a 1080 ni redondearlos
al exportar eventos. Los KPIs conservan su formato de seis decimales.

Usar una carpeta por ejecución: las funciones sobrescriben sus archivos homónimos.
Los CSV de KPIs aislados no incluyen identificadores de escenario; se conservan
asociados a la ejecución mediante esa carpeta. `InformeJornada` contiene registros
de atención, KPIs y las tablas operacionales en memoria. No se calculan métricas
auxiliares de utilización ni se define una política de agregación entre réplicas.

Las pruebas de integración incluyen jornada vacía, una atención, agotamiento de
140 unidades con 141 llamados, espera y retornos posteriores a medianoche, y rechazo
de eventos faltantes/inconsistentes. Exportan solo a carpetas temporales.
