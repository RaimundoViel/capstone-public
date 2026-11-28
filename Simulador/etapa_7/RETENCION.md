# Retención estratégica opcional

Implementada el 9 de noviembre de 2026. Esta especificación amplía la primera
versión descrita en etapa 0. La modalidad original sigue disponible y es el valor
por defecto para no cambiar ejecuciones existentes inadvertidamente.

## Activación

En Python:

```python
motor = MotorJornada(catalogos, configuracion, viajes, duraciones,
                     retencion_estrategica=True)
resultado = motor.ejecutar(llamados, escenario)
```

Para ejecutar réplicas con la interfaz existente:

```powershell
python -m Simulador.etapa_10 --replicas 1 --motor Simulador.etapa_10.motor:crear_motor_con_retencion --version-motor retencion-v1
```

La fábrica `Simulador.etapa_10.motor:crear_motor` conserva la modalidad sin
retención. Para comparar políticas con los mismos sorteos, mantener escenario,
semilla maestra y número de réplica, o reutilizar la misma `RealizacionReplica`.
La política no consume números aleatorios.

## Reglas acordadas

Los valores de `../parametros/retencion.json` reproducen las reglas originales y
se validan al activar la política. Los umbrales dependen del bloque actual y del
número de ambulancias disponibles, incluidas las que retornan.

| Bloque | Crítico | Alerta | Normal |
|---|---|---|---|
| 1 | ≤22 | 23–46 | >46 |
| 2 | ≤25 | 26–52 | >52 |
| 3 | ≤27 | 28–55 | >55 |
| 4 | ≤30 | 31–60 | >60 |
| 5 | ≤20 | 21–44 | >44 |

| Estado | Reserva global | Reserva local | Tope P4 | Tope P5 |
|---|---:|---:|---:|---:|
| Alerta | 30 | 2 | 3 min | 6 min |
| Crítico | 45 | 3 | 6 min | 12 min |

- P1–P3 nunca se retienen; Normal no aplica protección estratégica.
- Para P4/P5 se exige preservar ambas reservas después de despachar al candidato
  de menor ETA y no tener P1–P3 pendientes. La reserva global de 45 en Crítico
  se mantiene aunque exceda los umbrales del estado.
- La reserva local cuenta unidades a distancia Manhattan ≤7 km del paciente,
  usando la posición actual durante retornos. No se elige un candidato más lento
  para eludir la reserva, ni se restringe el radio de despacho.
- La cola conserva prioridad, antigüedad e ID como desempate. Se saltan retenidos
  para evaluar los siguientes llamados.
- Un solo episodio por llamado. El vencimiento se fija al iniciarlo y no cambia
  al pasar entre Alerta y Crítico. Termina al vencer, cesar todas las causas de
  protección (incluido pasar a Normal) o agotarse los recursos. Nunca se reinicia.
- Al terminar, el llamado queda exento de protección pero conserva su prioridad
  clínica. La demora posterior se atribuye a recurso.
- Se reevalúa después de los eventos del motor, vencimientos y cambios de bloque
  cuando hay pendientes. Primero se procesan las llegadas y liberaciones
  simultáneas. No hay eventos por cruces del radio ni consultas cada segundo.
  Un cambio local debido solo al movimiento se detecta en el siguiente evento.
- Después de medianoche se prolonga el bloque 5, como en el motor original.

## Registro y verificación

`Atencion` conserva inicio, fin, vencimiento, estado inicial y motivos de inicio
y término. `retencion_min` y `espera_recurso_min` separan ambos componentes;
su suma es despacho menos recepción. `ResultadoJornada.eventos_retencion`
registra las transiciones separadamente del log clínico, cuyo contrato se conserva.

La exportación de etapa 9 agrega `esperas_atenciones.csv`. La etapa 10 guarda la
modalidad, episodios y ambos tiempos por llamado en los resultados JSON. El KPI 5
sigue contando llamados con espera por recurso, excluyendo la retención.

Desde el 10 de noviembre, etapa 10 resume además esperas, retención y disponibilidad
ponderada por tiempo. La heurística incorpora estos indicadores automáticamente
en sus resultados y permite `--retencion` / `--sin-retencion`. Véanse las
[definiciones y salidas](../../Heuristica/RESULTADOS.md).

El verificador admite pendientes con recursos solo durante retenciones vigentes,
comprueba prioridades elegibles, topes, tiempos y registros de episodios. Las
pruebas cubren las reglas y la integración con las salidas. La comparación
operacional con el log histórico queda para un trabajo posterior.

La nueva huella de `retencion.json` forma parte de las entradas de las réplicas.
Las realizaciones guardadas antes de esta ampliación deben prepararse de nuevo:
la verificación de huellas rechazará conjuntos de parámetros antiguos.

## Validación inicial

La batería completa del simulador pasó: 128 pruebas. Incluye topes en ambos
estados, cambio de estado sin reinicio, agotamiento de recursos, cambio de bloque,
liberación anticipada, salto de retenidos, radio inclusivo, posiciones durante
retorno, exportación y el contrato de réplicas con ambas esperas separadas.

Comprobación de rendimiento local del 9 de noviembre de 2026: escenario
`rendimiento_retencion`, semilla maestra 123, réplica 1, configuración observada,
1.529 llamados. La misma realización tardó 13,904 s sin retención y 20,212 s con
retención (256 episodios), aproximadamente 45% adicional. Se midió
`ejecutar_replica`, incluida verificación y adaptación, excluyendo preparación y
exportación. Es una medición orientativa de una jornada, no una garantía de
rendimiento ni una comparación operacional con el histórico.
