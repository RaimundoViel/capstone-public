# Etapa 4 — Geometría, viajes y posición en retorno

Componente determinista común para comparar ETA, evaluar destinos y representar
desplazamientos. Sigue [etapa 0, sección 6](../etapa%200.md) y consume los catálogos
de etapa 1 y `parametros/constantes.json`. Python 3.11+, solo biblioteca estándar.

| Archivo | Responsabilidad |
|---|---|
| `geometria.py` | Ubicar puntos y cortar tramos en fronteras zonales. |
| `viajes.py` | Calcular viajes HV y crear retornos; alternativas explícitas para diagnóstico. |
| `modelos.py` | Segmentos, rutas y viajes inmutables; posición intermedia. |
| `__main__.py` | Ejemplo de retorno, sin escribir archivos. |
| `tests/test_etapa_4.py` | Casos manuales sintéticos y conexión con catálogos reales. |

## Reglas y convenciones

- La ruta operacional es HV fija (horizontal y luego vertical), también para ETA,
  selección de destino y retornos. No se elige VH aunque tenga menor tiempo.
  La congestión es `sum(distancia × factor) / distancia_total`;
  la velocidad es `clip(50 / congestion × multiplicador, 22, 80)` y el tiempo
  `60 × distancia_total / velocidad`. Se aplica un único límite por ruta.
- Ambos viajes clínicos conservan bloque de recepción y multiplicador de prioridad.
  El retorno fija bloque al inicio (5 después de medianoche) y multiplicador 1.
- Distancia cero produce duración cero, sin segmentos; congestión y velocidad son
  `None`, porque no se necesita calcularlas.
- Se adapta la segmentación de `Codigo/Notebooks entrega 1/Trayectos.ipynb`:
  bordes internos pertenecen a la zona superior/derecha; el borde exterior pertenece
  a la última celda. Los puntos fuera del territorio se rechazan. No se redondean
  coordenadas ni se descartan distancias pequeñas con una tolerancia arbitraria.
- `calcular_ruta` permite inspeccionar HV o VH explícitamente; el motor usa HV.
- La posición recorre los segmentos en orden a la velocidad única de la ruta,
  también al cruzar zonas. No interpola en diagonal entre origen y destino.
  Al llegar o consultar después, devuelve el destino; consultar antes del inicio
  o con tiempos no finitos es un error.
- Consultar posición no cambia estados. Etapa 6 la usa para evaluar retornos
  despachables; etapa 7 cancela el arribo planificado si interrumpe el retorno.

## Interfaz para las siguientes etapas

```python
from pathlib import Path
from Simulador.etapa_1 import cargar_catalogos
from Simulador.etapa_4 import CalculadorViajes, Viaje

raiz = Path.cwd()  # Raíz del repositorio.
catalogos = cargar_catalogos(raiz)
viajes = CalculadorViajes(catalogos, raiz)
origen = catalogos.hospitales["H01"].posicion
retorno = viajes.crear_retorno(origen, "B01", inicio_min=1079)
posicion = retorno.posicion_en(1079 + retorno.ruta.duracion_min / 2)
```

- `calcular(origen, destino, bloque_id, multiplicador) -> Ruta`: HV fija.
- `calcular_ruta(..., orientacion) -> Ruta`: inspección de una alternativa.
- `calcular_atencion(origen, destino, llamado) -> Ruta`: usa los factores del llamado.
  Sirve para ETA al paciente y traslado a la instalación elegida.
- `Viaje(ruta, inicio_min)`: conserva inicio, `fin_min` y `posicion_en(minuto)`.
- `crear_retorno(origen, base_inicial_id, inicio_min) -> Viaje`: el motor debe pasar
  la base inicial de la ambulancia, no necesariamente la instalación de entrega.

`Ruta` conserva orientación, extremos, segmentos zonales, distancia, congestión,
velocidad, duración, bloque y multiplicador. Tiempos en minutos desde las 06:00,
distancias en km. `huella_constantes` registra SHA-256 del JSON consumido; las
huellas de los catálogos siguen disponibles en etapa 1.

El motor decidirá elegibilidad de ambulancias y destinos, desempates por sus IDs,
momento del despacho y eventos de arribo. Esta etapa no implementa cola, selección
operacional de destinos, cambios de estado ni una jornada completa.

## Comprobación

Desde la raíz del repositorio:

```powershell
python -B -m unittest discover -s Simulador/etapa_4/tests -v
python -B -m Simulador.etapa_4
```

Las pruebas cubren distancia cero, congestión ponderada, cruce de zonas, límites de
velocidad, diferencia respecto al clip por segmento del notebook, HV aunque VH sea más rápida,
bordes, posición antes/en/después del giro, recorrido inverso, bloque fijo, retorno
posterior a medianoche y entradas inválidas. La grilla sintética es exclusivamente
de prueba. También se comprueba la conservación de distancia Manhattan para las
65 bases y los 10 hospitales del catálogo real en ambas orientaciones.

La regla HV sustituye el mínimo HV/VH el 11 de noviembre de 2026, tras la
[auditoría histórica](../../Validacion_Simulador/resultados/pareado_60_dias/auditoria_viajes_retornos/INFORME.md).
Los parámetros y el criterio horario no cambian. Los resultados previos pertenecen
a la versión anterior; sus comprobaciones de hashes requieren esa versión.
