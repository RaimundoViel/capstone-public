# Etapa 1 — Catálogos, configuración y estructuras de datos

Esta etapa prepara y valida el estado inicial de una jornada. Su referencia operacional es [etapa 0](../etapa%200.md). No genera llamados, ejecuta viajes, despacha unidades ni calcula KPIs.

## Qué se construyó

| Archivo | Responsabilidad |
|---|---|
| `modelos.py` | Bases, hospitales, zonas, macrozonas, prioridades, bloques, ambulancias, llamados y estado de una jornada. |
| `catalogos.py` | Lectura de `Simulador/parametros`, comprobación de referencias y cobertura, huellas SHA-256 de los CSV usados. |
| `configuracion.py` | Entrada base → cantidad y validación de las restricciones iniciales. |
| `estado.py` | Creación de las 140 unidades y comprobación del estado inicial. |
| `__main__.py` | Ejemplo ejecutable con la configuración observada o un JSON propio. |
| `configuracion_observada.json` | Copia legible de la asignación actual, para experimentar con la entrada. |
| `tests/test_etapa_1.py` | Pruebas con los catálogos del repositorio y modificaciones controladas. |

Se usa Python 3.11 o posterior, sin dependencias externas para esta etapa. Ejecutar desde la **raíz de repositorio_capstone**:

```powershell
python -m pip install -r Simulador/etapa_1/requirements.txt
python -B -m Simulador.etapa_1
python -B -m unittest discover -s Simulador/etapa_1/tests -v
```

El archivo `requirements.txt` se mantiene por consistencia, pero esta etapa usa solo biblioteca estándar.

Resultado del ejemplo:

```text
Catalogos: 65 bases, 10 hospitales, 81 zonas, 405 factores.
Configuracion valida: 25 bases activas, 140 ambulancias.
Inicio: 06:00; todas disponibles en su base; cola vacia.
Etapa 1 completada: no se han generado llamados ni ejecutado atenciones.
```

Para proporcionar una configuración:

```powershell
python -B -m Simulador.etapa_1 --config Simulador/etapa_1/configuracion_observada.json
```

El JSON contiene directamente pares como `"B02": 5`. Una base omitida o con cero unidades está inactiva. Toda base activa debe recibir entre 4 unidades y su capacidad en infraestructura; el total debe ser exactamente 140. Se rechazan identificadores desconocidos, negativos, decimales, booleanos y claves JSON repetidas. No se exige tener 25 bases activas. La configuración observada se lee de `Simulador/parametros/configuracion_observada.csv` al ejecutar sin `--config`; el JSON es una copia de ejemplo, no una segunda fuente oficial.

## Cómo funciona este componente

1. Lee los CSV consolidados de `Simulador/parametros`.
2. Comprueba tamaños acordados, identificadores únicos, referencias a macrozonas, prioridades, horarios y cobertura de congestión de las 81 zonas por los 5 bloques. Si falta información, informa un error; no completa parámetros.
3. Lee la asignación observada o la configuración proporcionada y valida sus restricciones.
4. Crea una jornada a las 06:00, con todas las unidades disponibles en sus bases asignadas, sin llamados ni cola.
5. Permite inspeccionar ese estado. El procesamiento del día se incorporará en las siguientes etapas.

## Uso desde Python

```python
from pathlib import Path
from Simulador.etapa_1 import (
    cargar_catalogos, cargar_configuracion_observada,
    crear_estado_inicial, Escenario,
)

raiz = Path.cwd()  # Ejecutar desde repositorio_capstone.
catalogos = cargar_catalogos(raiz)
configuracion = cargar_configuracion_observada(raiz, catalogos)
estado = crear_estado_inicial(
    catalogos, configuracion, Escenario(id="dia_001", semilla=1234)
)

print(configuracion.bases_activas)
print(estado.ambulancias["A001"])
print(catalogos.bloque_en(180, recepcion=True))  # 09:00: bloque 2.
```

Crear un segundo estado con otra llamada a `crear_estado_inicial` produce una réplica independiente: no comparte unidades mutables, atenciones ni cola. Los catálogos inmutables pueden compartirse.

## Convenciones de implementación

Estas convenciones organizan el código sin cambiar las reglas de etapa 0:

- Coordenadas en kilómetros; tiempos internos en minutos transcurridos desde las 06:00. Medianoche corresponde a 1080. Las duraciones estadísticas, expresadas en segundos, se convertirán al implementar su generación.
- Los intervalos son semiabiertos: 09:00 pertenece al bloque 2. `bloque_en(t, recepcion=True)` rechaza recepciones desde medianoche; `bloque_en(t)` conserva el bloque 5 para actividades posteriores.
- La asignación inicial y los registros de catálogos son inmutables, incluyendo copias defensivas de sus diccionarios.
- Las unidades reciben identificadores estables A001…A140 recorriendo las bases por identificador. Son identificadores de la simulación: el cargador observado toma las cantidades por base, sin requerir preservar la identidad histórica de cada vehículo.
- La base inicial vive en la definición inmutable de la ambulancia; su posición y estado operacional viven en `EstadoUnidad`.
- `Llamado` guarda los datos fijos de recepción, incluido su bloque. `Atencion` reserva campos separados para destino, hitos temporales y bloque de inicio del retorno. Los hitos aún no ocurridos valen `None`, nunca cero.
- `disponible` incluye unidades en base y retornando. `EstadoUnidad.retorno` conserva el viaje vigente; `Atencion.interrupcion_retorno_min` registra su cancelación por reasignación, sin completar `fin_retorno_min` (arribo físico). Las transiciones las ejecuta el motor.
- `cola` guarda identificadores; todavía **no aplica** prioridad, FIFO ni despacho. Esas reglas pertenecen al futuro motor y gestor de cola.
- La semilla se registra para identificar la réplica; todavía no se consume aleatoriedad.
- Las huellas de los CSV de catálogo usados están en `catalogos.huellas_fuentes`. No representan todavía un manifiesto completo de ejecución: faltan los modelos estadísticos y los resultados, que se conectarán en sus etapas.
- Las constantes 140 y 4 proceden de las decisiones explícitas de etapa 0; no se importan reglas de presión, retención ni restricciones incompatibles de otras fuentes.
- La validación de capacidad se aplica a la asignación inicial. No se implementan restricciones de ocupación temporal de destinos.

## Comprobaciones realizadas

Las 12 pruebas automatizadas pasaron con los archivos actuales:

- Catálogos reales y configuración observada de 25 bases / 140 unidades.
- Otra configuración válida con 35 bases / 140 unidades.
- Bases inactivas y rechazo de configuraciones mal formadas, totales incorrectos y sobrecapacidad incluso conservando el total de 140.
- Inmutabilidad de catálogos y asignación, conservación de flota e independencia del estado entre réplicas.
- Límites de los cinco bloques, rechazo de recepciones desde medianoche y prolongación del bloque 5.
- Detección de cobertura incompleta de congestión y referencias incorrectas.
- Lectura JSON y rechazo de claves repetidas.

El ejemplo ejecutable también se comprobó con la configuración observada. Estas pruebas validan la preparación de la jornada; no validan todavía la dinámica ni el desempeño del simulador.

## Siguiente paso

Con esta base se podrá incorporar la generación de escenarios y llamados usando las distribuciones aprobadas, manteniendo separado el sorteo de la ejecución operacional. El motor de eventos, rutas, despacho, prioridades de cola, transiciones, registro de eventos, KPIs y ejecución de múltiples réplicas se implementarán y probarán en sus etapas. La ventana de utilización para KPIs sigue pendiente para cuando corresponda definir ese reporte.

No surgieron decisiones operacionales nuevas que requieran resolver con el equipo para completar esta etapa.
