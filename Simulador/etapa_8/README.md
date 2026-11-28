> **Actualización:** la verificación admite retención opcional y comprueba los episodios y la precedencia entre llamados elegibles. Véase [retención](../etapa_7/RETENCION.md).

# Etapa 8 — Verificación de estados y consistencia operacional

Comprueba la implementación de [etapa 0](../etapa%200.md), incluidos retornos
despachables. No clasifica Normal/Alerta/Crítico ni incorpora reservas o retención.
Python 3.11+, biblioteca estándar. No modifica estados, parámetros ni decisiones.

| Archivo | Responsabilidad |
|---|---|
| `verificar.py` | Comprobaciones de estado y reconstrucción de jornada. |
| `modelos.py` | Error contextual e informe de comprobación. |
| `__main__.py` | Ejemplo con cinco llamados sintéticos, sin exportar archivos. |
| `tests/test_etapa_8.py` | Jornadas válidas y corrupción deliberada de resultados. |

## Uso

```python
from Simulador.etapa_8 import verificar_estado, verificar_jornada

verificar_estado(estado, catalogos, configuracion)  # Instantánea estable.
informe = verificar_jornada(resultado, catalogos, configuracion)
```

`verificar_estado` comprueba flota y asignación inicial, vínculos unidad/atención,
fases compatibles y correspondencia de cola con pacientes pendientes. Con
`cerrado=True` exige jornada terminada y unidades físicamente en base. No llamar
en medio de una transición parcial del motor.

`verificar_jornada` recibe `ResultadoJornada` de etapa 7. Contrasta:

- Hitos y secuencias clínicas, estados registrados, destinos elegibles y registros
  de retorno con llegada o interrupción exclusivamente.
- Viajes con orientación HV en las tres fases, posiciones de inicio/fin, bloques y multiplicadores; duraciones de escena
  y entrega frente a sus sorteos.
- Transiciones reconstruidas por unidad, ausencia de asignaciones simultáneas,
  precedencia por prioridad/antigüedad/ID y recepción de disponibilidades antes de
  despachar en el mismo instante.
- Continuidad espacial al reasignar un retorno, sin falsas llegadas a base.
- Conteos de pendientes/disponibles al final de cada instante y cierre de jornada.

El historial del motor puede registrar lotes de despachos con conteos conjuntos;
por eso se compara su última fila por instante, no cada fila de duración cero.
Retornando cuenta como disponible para despacho, pero no como llegada física.
Una tolerancia de 1e-9 min/km y relativa de 1e-12 se usa solo para contrastes
aritméticos; no cambia el orden de eventos, la precedencia ni los empates exactos.

Devuelve `InformeVerificacion` si pasan los controles; ante la primera inconsistencia
lanza `ErrorConsistencia` con contexto. Las entradas deben ser los modelos del
simulador, no objetos arbitrarios. No reestima distribuciones ni recalcula el mínimo
ETA: esas pruebas corresponden a etapas 3–6. No sustituye la validación histórica
de etapa 11 ni comprueba la agenda privada una vez concluida; verifica la evidencia
operacional registrada. La llamada es explícita y no agrega coste a cada réplica
salvo que quien la ejecute solicite esta comprobación.

## Pruebas

Desde la raíz del repositorio:

```powershell
python -B -m unittest discover -s Simulador/etapa_8/tests -v
python -B -m Simulador.etapa_8
```

Incluyen jornada vacía, ciclo individual, interrupción de retorno, 141 llamados
con 140 unidades y extensión posterior a medianoche. Se alteran copias de hitos,
eventos, viajes, conteos y flota para comprobar que los errores se detecten.
