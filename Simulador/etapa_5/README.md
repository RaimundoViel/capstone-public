# Etapa 5 — Motor de eventos y una atención completa

Implementa una agenda determinista y el ciclo recepción → despacho → escena →
traslado → entrega → retorno → disponible. Sigue [etapa 0](../etapa%200.md),
reutiliza los modelos de etapa 1, las duraciones de etapa 3 y los viajes de etapa 4.
Python 3.11+, solo biblioteca estándar.

| Archivo | Responsabilidad |
|---|---|
| `agenda.py` | Eventos ordenados y procesamiento completo de cada instante. |
| `motor.py` | Ciclo individual con ambulancia indicada explícitamente. |
| `destinos.py` | Selección de destino compartida con etapa 6. |
| `modelos.py` | Resultado y registros de transiciones. |
| `__main__.py` | Ejemplo sintético con parámetros reales. |
| `tests/test_etapa_5.py` | Ciclo, agenda, fronteras temporales y reproducibilidad. |

## Uso e integración

```python
from Simulador.etapa_5 import MotorUnaAtencion

# Objetos construidos con las interfaces de etapas 1, 3 y 4:
motor = MotorUnaAtencion(catalogos, configuracion, viajes, duraciones)
resultado = motor.ejecutar(estado, llamado, ambulancia_id="A001")
```

`ejecutar` modifica el `EstadoSistema` recibido y termina al llegar a base. Exige
una flota correspondiente a la configuración, disponible en sus bases y sin
actividades pendientes. Despacha al recibir: no inventa esperas ni selecciona
ambulancia. No debe usarse para simular una jornada ejecutando llamados uno a uno;
la concurrencia operacional y la cola corresponden a etapas 6–7.

El destino se elige al terminar escena: mínimo tiempo entre todos los hospitales
para P1–P3 o bases activas para P4/P5; empates exactos por ID. Esta selección básica
se centraliza en `destinos.py` y se reutiliza desde etapa 6, evitando una segunda
implementación.

Se fija el bloque de recepción para ambos viajes clínicos. La entrega usa la
macrozona del destino elegido. Fin de entrega completa el llamado, pero la unidad
queda disponible al terminar la entrega y puede ser despachada durante el retorno.
El arnés individual no recibe nuevos llamados; etapa 7 coordina reasignaciones.
El retorno fija su propio
bloque al comenzar, incluso después de medianoche; se admite retorno cero.

La agenda ordena por minuto, ID estable y orden de inserción para eventos de la
misma entidad. `procesar_instante(manejar)` consume también eventos de duración
cero creados en ese instante. El futuro gestor de flota debe despachar después
de incorporar todas las recepciones y disponibilidades, fuera de los manejadores
individuales. El despacho inmediato de este arnés solo aplica a su único llamado.

## Resultado y conexión con etapa 9

`ResultadoAtencion` contiene la `Atencion` con todos sus hitos, tres `Viaje`, los
sorteos de escena/entrega y ocho registros: seis eventos clínicos con secuencias
1–6 más inicio de retorno y llegada a base (secuencia `None`). Cada registro captura
minuto, IDs, posición, destino conocido y estados al registrarlo. Fin de entrega
se registra antes de cambiar a retorno. Los registros anteriores no se completan
retroactivamente al elegir destino. En recepción, el ID de unidad es metadato de
la asignación explícita del arnés; el despacho ocurre en el mismo instante.

Los registros son inmutables; `resultado.atencion` referencia el objeto mutable
guardado en el estado. Durante los viajes el estado guarda la última posición de
un hito; la posición intermedia se consulta mediante `Viaje.posicion_en`.

Esta salida aporta evidencia del ciclo, no un contrato definitivo de exportación
ni historial de cola/flota para KPIs. Coordinar ese contrato con etapa 9 antes de
integrar. El generador de duraciones se recibe desde fuera: no se crea una política
nueva de semillas ni se conecta todavía demanda. Si falla un proveedor durante la
ejecución, se propaga el error; el estado parcial debe descartarse, no reanudarse.

## Pruebas y ejemplo

Desde la raíz del repositorio:

```powershell
python -B -m unittest discover -s Simulador/etapa_5/tests -v
python -B -m Simulador.etapa_5
```

Las duraciones fijas de pruebas no son parámetros reales. Se comprueban los hitos,
destino mínimo, macrozona de entrega, retorno propio/cero y a base distinta,
continuidad entre bloques, extensión tras medianoche, rechazo de unidades ocupadas,
procesamiento simultáneo y reproducibilidad con etapa 3. El ejemplo usa un llamado
sintético a las 23:59; no exporta archivos ni ejecuta una jornada completa.
