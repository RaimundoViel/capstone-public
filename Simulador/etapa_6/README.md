# Etapa 6 — Flota, despacho y destinos

Selección global por ETA según [etapa 0](../etapa%200.md). Compiten unidades en base
y en retorno, usando la posición actual de su viaje vigente.
Python 3.11+, solo biblioteca estándar.

| Archivo | Responsabilidad |
|---|---|
| `flota.py` | Consulta global, asignación y selección de destinos. |
| `modelos.py` | Candidato, despacho y destino con su ruta. |
| `__main__.py` | Ejemplo sintético de despacho con los catálogos reales. |
| `tests/test_etapa_6.py` | ETA, elegibilidad, asignaciones y destinos. |

## Interfaz

```python
from Simulador.etapa_6 import GestorFlota

gestor = GestorFlota(catalogos, configuracion, viajes)
# estado.atenciones ya contiene el llamado recibido como Atencion EN_COLA.
despacho = gestor.despachar(estado, llamado_id)
if despacho is not None:
    llegada_escena = despacho.viaje.fin_min
    # El futuro motor programa aquí el evento de llegada.
```

- `evaluar_disponibles(estado, llamado)`: candidatos ordenados por ETA y luego ID.
- `seleccionar_ambulancia(estado, llamado)`: primer candidato o `None`, sin mutar.
- `despachar(estado, llamado_id)`: vuelve a evaluar, asigna llamado/unidad y marca
  inmediatamente `VIAJE_PACIENTE`; devuelve `Despacho` con el viaje. Si no hay
  recurso, devuelve `None` sin modificar la atención. Rechaza redespachos.
- `seleccionar_destino(llamado)`: consulta pura que el motor debe invocar al terminar
  escena. Devuelve instalación y ruta; no modifica hitos ni programa eventos.

Todos los ETA usan etapa 4 y el bloque de **recepción**, incluso con despacho
posterior a medianoche. No se usa distancia para preseleccionar unidades ni radio
máximo. Los empates exactos se resuelven por ID estable. P1–P3 comparan todos los
hospitales; P4/P5 solo bases activas, sin restricciones de ocupación temporal.

La selección de destino se extrajo de etapa 5 a `etapa_5/destinos.py`, conservando
su comportamiento. Ambos componentes la reutilizan; no hay reglas duplicadas.

## Integración pendiente

El motor de jornada deberá incorporar todas las recepciones y disponibilidades
del instante antes de invocar el despacho. Etapa 7 elegirá el llamado por prioridad,
antigüedad e ID, retirará los despachos exitosos de la cola y repetirá mientras haya
recursos. Este gestor no ordena ni modifica `estado.cola`, no avanza el reloj y no
agenda eventos. Las asignaciones son secuenciales en el motor, no una API para
llamadas concurrentes desde varios hilos.

La disponibilidad comienza al terminar la entrega. Al reasignar un retorno,
`despachar` registra `interrupcion_retorno_min`, actualiza la posición y devuelve
`retorno_interrumpido_id`; el motor debe cancelar la llegada antigua de esa atención.
`fin_retorno_min` queda reservado para llegadas físicas. Detecta unidades marcadas
disponibles que aún conservan una atención clínica pendiente. Los catálogos, configuración
y estado deben provenir de etapa 1; las pruebas con estados parciales son sintéticas.
El arnés de etapa 5 conserva su uso individual con ambulancia explícita.

## Comprobación

Desde la raíz del repositorio:

```powershell
python -B -m unittest discover -s Simulador/etapa_6/tests -v
python -B -m unittest discover -s Simulador/etapa_5/tests -v
python -B -m Simulador.etapa_6
```

Pruebas: unidad más distante que gana por ETA, desempates, exclusión de ocupadas,
ausencia de recursos, doble asignación, bloque de recepción, bases inactivas y
destinos de las cinco prioridades. Las posiciones/congestión alteradas se usan solo
en pruebas. El ejemplo realiza un despacho, no una jornada completa ni exportaciones.
