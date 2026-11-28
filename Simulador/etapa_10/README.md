> **Actualización del 12 de noviembre de 2026:** el comando ejecuta por defecto el motor con retención y rutas HV fijas. Basta indicar `--replicas` y `--config`. `--sin-retencion` desactiva la política; `--solo-preparar` genera únicamente entradas. Las fábricas de Python conservan sus contratos. Véase [retención](../etapa_7/RETENCION.md).

Desde el 10 de noviembre de 2026, `kpis_por_replica.csv` y
`resumen_entre_replicas.csv` incluyen indicadores de retención, espera y
disponibilidad ponderada por tiempo. `distribucion_disponibilidad.csv` conserva
minutos y porcentajes de disponibilidad por réplica y jornada/bloque; el JSON de
cada réplica conserva también su distribución por bloque. La ventana de
disponibilidad es 06:00–24:00; las esperas conservan su duración completa y se
agrupan por bloque de recepción. Definiciones en [resultados de la heurística](../../Heuristica/RESULTADOS.md).

# Etapa 10 - Multiples escenarios y replicas

Esta etapa prepara realizaciones reproducibles, ejecuta una configuracion mediante
un motor de jornada y resume los seis KPIs de [etapa 9](../etapa_9/README.md).
Conserva la jornada continua acordada en [etapa 0](../etapa%200.md).

## Que se construyo

| Archivo | Responsabilidad |
|---|---|
| `modelos.py` | Escenario, plan, realizacion, resultado y estimacion estadistica. |
| `aleatoriedad.py` | Semillas estables y duraciones asociadas a cada llamado. |
| `experimento.py` | Generacion de jornadas, estado nuevo por replica y contrato del motor. |
| `motor.py` | Adaptador del motor real de etapa 7, verificación de etapa 8 y registros de etapa 9. |
| `estadisticas.py` | KPIs diarios/por bloque y variabilidad entre replicas. |
| `exportar.py` | JSON reproducibles, copia de parametros y reportes CSV. |
| `__main__.py` | Ejecución con retención/HV por defecto y selección avanzada de motor. |
| `requirements.txt` | SciPy para los cuantiles de Student. |
| `tests/test_etapa_10.py` | Reproduccion, aislamiento, contratos, agregacion e intervalos. |

## Decisiones acordadas

- Comenzar con **30 replicas**, cada una de una **jornada completa**, con intervalos
  de confianza del **95%**. La cantidad, semilla y confianza son configurables.
- Mantener flota, cola y atenciones entre los cinco bloques. Solo reiniciar entre
  replicas, con las 140 unidades disponibles en sus bases.
- No fijar todavia un margen de error objetivo ni una regla automatica de parada.
  Treinta replicas son un punto inicial, no una garantia de precision suficiente.

Un **escenario** describe las condiciones de la jornada y los bloques que interesa
reportar. Una **replica** es una realizacion aleatoria numerada de ese escenario.
La configuracion de bases y dotaciones se mantiene separada de ambos.

`EscenarioSimulacion` no contiene semilla; `RealizacionReplica` conserva las semillas
derivadas de la maestra. La clase `Escenario` de etapa 1 se usa internamente como
adaptador para sus interfaces actuales, sin cambiar sus contratos.

La primera version usa los parametros vigentes sin modificar tasas ni congestion.
La descripcion del escenario es metadato: escribir "alta demanda" no aumenta las
tasas. Nuevas condiciones requieren parametros explicitos y su propia trazabilidad.

## Jornada y bloques evaluados

Siempre se generan los cinco bloques entre 06:00 y 24:00. El motor se invoca una
sola vez por replica y debe completar todos los llamados y retornos, incluso despues
de medianoche. No se ejecuta etapa 5 repetidamente como si fuera un motor de jornada.

`--bloques 2 4` selecciona los bloques del reporte; conserva toda la demanda del dia
y el estado heredado de los bloques anteriores. No simula dos bloques aislados.
El reporte diario siempre incluye los cinco bloques. Se asigna cada llamado al
bloque de **recepcion**, aunque se atienda o complete mas tarde.

Los KPI diarios se calculan nuevamente con todos los llamados de la jornada.
No se promedian porcentajes, percentiles ni coberturas de bloques. Por ejemplo,
un bloque con 1 cumplimiento de 1 y otro con 0 de 3 dan 25% diario, no 50%.
Para KPI 6, la prioridad mas grave se determina nuevamente para cada periodo.
Una zona se considera cubierta si al menos el 80% de los llamados de esa prioridad
cumple su tiempo objetivo. Este criterio se aplica tanto a la jornada como a cada
bloque. Los CSV de ejecuciones anteriores conservan el umbral usado al generarlos;
el cambio no recalcula esos archivos.

## Uso desde terminal

Al ejecutar con motor, la terminal informa cada cierre: `1/30 replicas terminadas`,
`2/30 replicas terminadas`, etc. Al finalizar muestra el tiempo real total en segundos
y minutos, incluida la preparacion, la ejecucion de todas las replicas y la exportacion.
Sin motor tambien muestra el tiempo total de preparacion y exportacion.

Python 3.11 o posterior. Desde la raíz del repositorio, usando el entorno
virtual local preparado para esta etapa:

```powershell
.venv\Scripts\python.exe -B -m Simulador.etapa_10
```

En otra maquina se puede preparar el entorno con:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r Simulador/etapa_10/requirements.txt
```

Sin opciones, el comando ejecuta 30 réplicas con retención y rutas HV fijas,
semilla maestra 42, jornada completa y distribución observada. Produce los KPI
e intervalos al 95%. La fábrica y regla se identifican automáticamente y se
guardan los hashes del código exacto; no hace falta indicar `--version-motor`.
Cada ejecucion crea una carpeta nueva dentro de `output/` y muestra su ruta.

```powershell
.venv\Scripts\python.exe -B -m Simulador.etapa_10 --replicas 50 --semilla 2026 --bloques 2 4
.venv\Scripts\python.exe -u -m Simulador.etapa_10 --replicas 30 --config Heuristica/caso_base.json
.venv\Scripts\python.exe -m Simulador.etapa_10 --replicas 5 --solo-preparar
.venv\Scripts\python.exe -B -m unittest discover -s Simulador/etapa_10/tests -v
```

`--config` acepta un JSON con el objeto `{ "B02": 5, "B03": 6, ... }`:
una cantidad entera por base, sumando las 140 unidades y respetando mínimos y
capacidades. Usar el archivo completo `Heuristica/caso_base.json` como ejemplo
válido o un `configuracion.json` exportado por esta etapa. Si se omite, se carga
`Simulador/parametros/configuracion_observada.csv` automáticamente.

Para generar entradas sin simular, usar explícitamente `--solo-preparar`.
Para comparar sin retención, añadir `--sin-retencion`; mantiene HV. Estas opciones
y `--motor` son mutuamente excluyentes. El motor predeterminado utiliza el código
local instalado, no descarga actualizaciones de GitHub.

La generacion de realizaciones no requiere SciPy. El calculo de intervalos si lo
requiere. Instalar SciPy en `.venv` no modifica el Python global del equipo.

## Contrato con las etapas 7 y 8

Las etapas 7 y 8 ya están conectadas mediante `Simulador.etapa_10.motor:crear_motor`.
La etapa 10 recibe una fabrica
`crear_motor(contexto)` que debe devolver un motor nuevo con metodo `ejecutar()`.
`ContextoReplica` contiene:

| Campo | Uso |
|---|---|
| `realizacion.llamados` | Todos los llamados, ordenados, con sus IDs e instantes. |
| `catalogos`, `configuracion` | Datos y dotacion inicial validados. |
| `estado` | Reloj, flota, atenciones y cola exclusivos de esta replica. |
| `viajes` | Calculador de etapa 4. |
| `duraciones` | Proveedor por llamado que reutiliza los modelos de etapa 3. |

El motor debe usar `contexto.duraciones.para_llamado(llamado)` para obtener su
proveedor de escena y entrega, con las mismas firmas de etapa 3. Se consulta
entrega cuando se conoce la macrozona del destino. La agenda y cualquier cache
mutable deben crearse dentro de cada motor; la fabrica no debe devolver un singleton.
Las llegadas futuras se agendan sin usarlas anticipadamente para decidir despachos.

Al terminar, el motor deja en el mismo `contexto.estado` todas las atenciones con
sus hitos y retornos cerrados por llegada o interrupción. Debe alcanzar al menos el minuto 1080, aun si no
hubo demanda. El ejecutor verifica cola vacia, flota conservada y disponible en
sus bases, tiempos ordenados, destinos admisibles y ausencia de atenciones
clínicas superpuestas por unidad. Los retornos no cuentan como ocupación clínica;
las unidades deben finalizar físicamente en base. Las pruebas del motor siguen siendo necesarias para
verificar prioridad, ETA y comportamiento intermedio.

La etapa 10 obtiene los `RegistroAtencion` que necesita etapa 9 desde ese estado.
No sustituye el registro de seis eventos ni el historial de cola/flota del motor.

El adaptador usa las fuentes por llamado sin alterar su semilla ni depender del
orden de despacho. Ejecuta la verificación de etapa 8 y el adaptador de etapa 9.
Conserva `resultado`, `verificacion` e `informe` en la instancia del motor para
inspección o exportación operacional. Los resultados agregados de etapa 10 siguen
guardando registros de respuesta; no exportan automáticamente el log completo.

Ejemplo de integración con la fábrica real:

```python
from pathlib import Path
from Simulador.etapa_1 import cargar_catalogos, cargar_configuracion_observada
from Simulador.etapa_10 import (
    EscenarioSimulacion, PlanExperimento, preparar_experimento,
    ejecutar_experimento, resumir_resultados, exportar_experimento,
)


def evaluar(crear_motor):
    raiz = Path.cwd()
    catalogos = cargar_catalogos(raiz)
    config = cargar_configuracion_observada(raiz, catalogos)
    plan = PlanExperimento((EscenarioSimulacion("jornada_observada"),), replicas=30)
    realizaciones = preparar_experimento(raiz, plan)
    resultados = ejecutar_experimento(
        raiz, realizaciones, config, crear_motor, version_motor="version-del-motor",
    )
    resumen = resumir_resultados(resultados, catalogos, plan.confianza)
    exportar_experimento(
        raiz, raiz / "Simulador/etapa_10/output/evaluacion_001", plan, config,
        realizaciones, resultados=resultados, resumen=resumen,
    )
```

Desde terminal:

```powershell
python -B -m Simulador.etapa_10 --replicas 2 --motor Simulador.etapa_10.motor:crear_motor --version-motor identificador
```

`--motor modulo:crear_motor --version-motor identificador` permite
una integración personalizada y exige una versión explícita para motores externos.
Las dos fábricas oficiales pueden identificar su versión automáticamente.
Ese modulo debe existir y cumplir el contrato; no se incluye
un motor ficticio en el comando. Las ejecuciones fallidas propagan el motivo y no
se omiten para calcular un resumen aparentemente completo.

## Semillas y comparaciones futuras

Las semillas se derivan mediante SHA-256 de la semilla maestra, ID del escenario,
numero de replica y tipo de fuente. No dependen del orden de ejecucion, cantidad
total de replicas ni configuracion. No se usa `hash()` de Python.

Demanda y duraciones tienen fuentes separadas. Dentro de duraciones, escena y
entrega tienen semillas por llamado y modelo aplicado. Repetir una consulta
devuelve la misma realizacion. El rechazo de duraciones no positivas sigue siendo
responsabilidad del generador de etapa 3.

Para comparar dos configuraciones se pasa la **misma realizacion** a ambas.
Conservan demanda y tiempo de escena. La entrega se conserva si tambien coincide
la macrozona de destino; si cambia, se aplica el modelo correspondiente con otra
fuente reproducible. No se promete correlacion positiva ni reduccion de varianza
para destinos de macrozonas distintas. No se implementa aun el contraste pareado
entre configuraciones: sus resultados se resumen por separado.

## Variabilidad e intervalos

Cada replica aporta un valor por indicador, grupo y periodo. Se calcula:

```text
media = promedio de los KPI de las replicas con datos
s = desviacion estandar muestral entre replicas (divisor n - 1)
error_estandar = s / sqrt(n)
margen = t(1 - alfa/2, n - 1) * error_estandar
IC = [media - margen, media + margen]
```

El cuantil se obtiene de [scipy.stats.t](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.t.html).
El intervalo estima la **media del KPI entre jornadas**, no el intervalo de tiempos
de un llamado ni un intervalo de prediccion de la proxima jornada. Los intervalos
son individuales por indicador, no una garantia simultanea para todos los grupos.
Su interpretacion requiere replicas independientes; para distribuciones no normales
son aproximados, especialmente con pocas replicas o porcentajes extremos.

Cada replica pesa lo mismo, aunque tenga mas llamados. La media de los percentiles
diarios no es el percentil de todos los llamados combinados. No se mezclan versiones
de parametros, configuraciones o motores en un mismo resumen.

Sin demanda en una prioridad, zona o bloque, su KPI vale `None` y se exporta vacio.
Se informa `replicas_totales` y `replicas_con_datos`: la estimacion se refiere a las
jornadas con datos de ese grupo. El conteo de llamados si puede valer cero.
Con menos de dos observaciones no hay desviacion ni intervalo estimables. Una
variabilidad observada nula produce margen cero, pero no prueba ausencia de riesgo.
No se recortan los intervalos a 0-100 ni a tiempos positivos: se conserva el
resultado del metodo estadistico para que sus limitaciones sean visibles.

## Archivos generados

| Archivo | Contenido |
|---|---|
| `manifiesto.json` | Estado preparado/ejecutado, plan, configuracion, versiones y huellas. |
| `configuracion.json` | Dotacion usada, independiente de las realizaciones. |
| `replica_NNNN.json` | Escenario, numero, semillas, parametros identificados y llamados. |
| `demanda_por_replica.csv` | Conteos por jornada y bloque. |
| `entradas/Simulador/parametros/` | Copia de todos los parametros consumidos. |
| `resultado_NNNN.json` | Registros de respuesta por llamado y trazabilidad del motor ejecutado. |
| `kpis_por_replica.csv` | Seis KPIs diarios y por bloque, mas el conteo auxiliar. |
| `resumen_entre_replicas.csv` | Medias, desviaciones, margenes e intervalos por escenario. |

Los tres ultimos archivos solo existen si se ejecuto el motor. Los CSV usan `;`,
coma decimal y UTF-8 con BOM para Excel; los JSON conservan numeros con punto.
La exportacion rechaza carpetas existentes para evitar mezclar resultados.
`output/` y el entorno `.venv/` se excluyen de Git; los archivos siguen disponibles
localmente para compartirlos.

Para reproducir una replica se usa `cargar_realizacion(ruta)` y luego
`ejecutar_replica(...)` con la configuracion guardada. Se exige la misma version
de Python al cargar, los mismos parametros al ejecutar y el mismo codigo/motor
para esperar identidad exacta de resultados. El manifiesto conserva huellas del
codigo; no distribuye automaticamente una copia del motor. Se puede usar la carpeta
`entradas/` como raiz de parametros para conservar la version original.

## Comprobacion y alcance

Las pruebas unitarias usan un motor controlado, etiquetado como sintetico, para comprobar
reproduccion, fuentes por llamado, aislamiento de estado, cierre, persistencia,
grupos sin demanda y calculos de agregacion. Los intervalos se contrastan con un
ejemplo numerico conocido. No validan la dinamica operacional de las etapas 7 y 8.

Las pruebas de `test_motor_real.py` ejecutan también una jornada completa generada
con el motor real, verificación operacional, interrupciones de retorno y KPIs.
Comprueban las fuentes de duración por llamado, reproducción e independencia del
estado y jornada vacía. La evaluación experimental de 30 réplicas se ejecuta por
separado; no se confunde una prueba de integración con validación histórica.
