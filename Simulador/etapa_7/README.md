> **Actualización:** el motor admite `retencion_estrategica=True`. La modalidad original sigue siendo el valor por defecto. Véanse las [reglas, activación y salidas](RETENCION.md).

# Etapa 7 — Cola y espera por recurso

Gestiona P1–P5 y coordina una jornada con múltiples atenciones concurrentes según
[etapa 0](../etapa%200.md). Reutiliza la agenda de etapa 5, el despacho y destinos
de etapa 6, los viajes de etapa 4 y un proveedor de duraciones de etapa 3.
Python 3.11+, biblioteca estándar.

| Archivo | Responsabilidad |
|---|---|
| `cola.py` | Recepción, precedencia y retiro de despachos exitosos. |
| `motor.py` | Coordinación de eventos, atenciones, retornos y cola. |
| `modelos.py` | Resultado, registros e historial temporal de conteos. |
| `__main__.py` | Ejemplo pequeño con las cinco prioridades. |
| `tests/test_etapa_7.py` | Agotamiento de flota, simultaneidad y espera. |

## Reglas e interfaz

La agenda contiene eventos futuros; `estado.cola` contiene solo IDs de pacientes
ya recibidos y pendientes. El orden es rango de prioridad, minuto de recepción e
ID estable. Al agotarse los recursos, los restantes permanecen en cola. Su espera
es `despacho_min - llamado.recepcion_min`; no se necesita incrementarla paso a paso.

El motor procesa todos los eventos de un instante (incluidos retornos cero) antes
de despachar sucesivamente. Una llegada urgente en el mismo instante que una
liberación participa en la selección junto a quienes ya esperaban. Ni los cambios
de bloque ni medianoche reinician la cola. La entrega termina la atención clínica;
el fin de entrega libera la unidad para despacho durante el retorno.

Al interrumpir un retorno se registra `interrupcion_retorno`, se conserva su viaje
planificado y se cancela el evento antiguo de llegada a base. El nuevo despacho usa
la posición interpolada y los factores del nuevo llamado. No se falsifica un arribo:
`fin_retorno_min` permanece `None` y `interrupcion_retorno_min` guarda el cierre.
Los conteos de disponibles incluyen retornos. El cierre de jornada exige que las
140 unidades estén físicamente en base, aunque ya estén disponibles antes.

```python
from Simulador.etapa_7 import MotorJornada

# Objetos de etapas 1–4. llamados puede ser demanda.llamados de etapa 2.
motor = MotorJornada(catalogos, configuracion, viajes, duraciones)
resultado = motor.ejecutar(llamados, escenario)
```

Crear un motor y generador de duraciones nuevos por réplica. Acepta tanto el
generador secuencial de etapa 3 como un proveedor `para_llamado(llamado)` de etapa 10;
en este último caso ambos sorteos usan la fuente asociada a esa atención.
El estado inicial se
crea internamente con etapa 1. No se modifica el generador de demanda ni se define
una política nueva de semillas: esa coordinación deberá acordarse con etapa 10.
Se validan todos los llamados antes de ejecutar, sin revelar recepciones futuras
al despacho. No se permiten ingresos desde minuto 1080. El reloj final alcanza al
menos 1080, incluyendo el intervalo ocioso final; si hay pendientes, continúa hasta
completar todos los retornos. No se calcula utilización ni se decide su denominador.

## Salida y límites

`ResultadoJornada` contiene el estado final, registros clínicos 1–6 y registros
adicionales de retorno, viajes por `(llamado_id, "paciente"/"destino"/"retorno")`,
duraciones por `(llamado_id, "escena"/"entrega")` e historial de cola/disponibilidad.
En recepción la ambulancia y su estado son `None`: todavía no hay asignación.
Las posiciones durante viajes se consultan en `Viaje.posicion_en`; el estado de
unidad conserva la última posición de un hito hasta el siguiente arribo.

El historial captura conteos después de cambios operacionales; puede contener
varias filas al mismo minuto, de duración cero. La última fila de cada instante
describe el estado hasta el próximo cambio. Los despachos de un lote se reflejan
conjuntamente en esos conteos. El estado y diccionarios del resultado son mutables;
los registros individuales son inmutables. Coordinar su adaptación/exportación con
etapa 9: no constituye un contrato acordado de KPIs ni modifica su implementación.

Etapa 5 conserva su arnés individual como referencia de comprobación. Este motor
coordina el ciclo concurrente y se contrasta con aquel para una atención. No usar
el arnés individual para ejecutar una jornada llamado por llamado. Si falla un
proveedor, la ejecución aborta y se debe descartar el motor, no reanudarlo.

## Comprobación

Desde la raíz del repositorio:

```powershell
python -B -m unittest discover -s Simulador/etapa_7/tests -v
python -B -m Simulador.etapa_7
```

Las pruebas sintéticas agotan 140 unidades, liberan una antes que las demás y
comprueban prioridad, antigüedad, desempates, acumulación de espera, recepciones
simultáneas con retornos, viajes cero y continuidad entre bloques/medianoche.
También se comprueban jornada vacía, entradas inválidas y equivalencia del ciclo
con etapa 5 usando catálogos y duraciones reales. Las instalaciones coincidentes
y duraciones fijas existen únicamente en pruebas; no alteran parámetros oficiales.
