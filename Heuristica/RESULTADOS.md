# Resultados de la metodología

Para los experimentos de temperatura, ver
[comandos y registros completos](experimentos/README_temperaturas.md).
La ejecución principal usa ahora 20 réplicas de búsqueda y validación automática
de 100 réplicas, conservando además traza por iteración y KPI por réplica.

Actualización del 10 de noviembre de 2026: métricas de retención, espera y
disponibilidad integradas en las salidas de cada corrida. No se requiere un
análisis manual adicional para generarlas.

## Rutas HV en la búsqueda y validación

Desde el cambio validado el 11 de noviembre de 2026, el motor usa HV fija
(horizontal y luego vertical). La heurística la recibe automáticamente a través
del simulador; no requiere una opción adicional. El ETA del proxy/greedy se
calcula de base a zona: con HV fija el tiempo del recorrido inverso puede diferir.
El prototipo experimental de cobertura también usa HV; sigue desactivado en la
heurística principal. `configuracion_simulador.json` registra `regla_rutas: HV_fija`
además de las huellas del código.

Para usar la misma política de retención del piloto validado, ejecutar desde la
raíz `python -u -m Heuristica.heuristica_ambulancias --retencion`. HV se usa también
con `--sin-retencion`, pero esa modalidad es distinta de la validada en el piloto.
Iniciar una ejecución nueva para regenerar los ETA y las cachés en memoria; los
resultados antiguos no se recalculan automáticamente. Al comparar configuraciones
antiguas con nuevas, evaluarlas ambas con el motor actual y las mismas réplicas.

## Elegir política

```powershell
python -m Heuristica.heuristica_ambulancias --retencion
python -m Heuristica.heuristica_ambulancias --sin-retencion
```

La opción se aplica a la búsqueda cuando usa el simulador y a toda la validación.
El greedy y la búsqueda con proxy siguen siendo aproximaciones analíticas.
Sin opción se usa `PARAMS["retencion_estrategica"]` (actualmente `True`). La
modalidad y la fábrica efectiva quedan en `configuracion_simulador.json`; las
cachés se invalidan al cambiar de política. Las semillas no dependen de ella.

La ejecución `python -m Heuristica.heuristica_ambulancias` crea una carpeta nueva
`Resultados/solucion_<fecha_hora_Santiago>_<id>/` en la raíz del repositorio.
El nombre usa `America/Santiago`, con ajuste de horario de verano. El JSON
conserva `inicio_utc` y `fin_utc`, y registra también `inicio_local` y `zona_horaria`.
No sobrescribe las salidas de corridas anteriores ni los CSV antiguos de la raíz.

## Archivos

- `distribucion_mejor_solucion.csv`: todas las bases, ambulancias y estado activa.
- `kpis_mejor_solucion.csv`: estadísticas entre réplicas, por jornada/bloque y
  prioridad/zona según el KPI, con el formato estadístico de etapa 10.
- `kpis_por_replica_mejor_solucion.csv`: indicadores individuales de cada réplica.
- `configuracion_simulador.json`: PARAMS, CONFIG_NOTA, semillas, escenario,
  contenido de los parámetros de entrada, huellas del código, versiones,
  tiempos, estado de la corrida y distribuciones de todas las configuraciones.
- `validacion_simulador.csv`: resumen habitual, con identificador y origen.
- `desglose_nota.csv`: valor, peso, meta, déficit y aporte de cada término para
  todas las configuraciones validadas, sin redondear los aportes.
- `kpis_caso_base.csv`, `kpis_por_replica_caso_base.csv`, `kpis_greedy.csv` y
  `kpis_por_replica_greedy.csv`: detalle equivalente para las referencias.
- `diagnostico_configuraciones.csv`: medias e intervalos de los nuevos indicadores
  para **todas** las configuraciones validadas, identificadas por ID y origen.
- `diagnostico_por_replica.csv`: los mismos indicadores por réplica.
- `distribucion_disponibilidad.csv`: minutos y porcentaje del tiempo con cada
  cantidad de ambulancias disponibles, por configuración, réplica y jornada/bloque.
  Solo contiene cantidades observadas; las ausentes tienen duración cero.

## Nuevos indicadores

Se agregan a `kpis_mejor_solucion.csv`, `kpis_por_replica_mejor_solucion.csv` y
los equivalentes del caso base y greedy. No cambian los seis KPI operacionales
originales; los nuevos diagnósticos de disponibilidad indicados abajo también
se usan como términos de la nota.

| Indicador | Denominador o población |
|---|---|
| `retencion_pct` | Episodios / llamados recibidos, separado para P4 y P5. |
| `retencion_media`, `retencion_p90`, `retencion_p95` | Solo llamados retenidos de cada prioridad. |
| `llamados_retenidos` | Cantidad de llamados con episodio, incluso si duró cero minutos. |
| `espera_recurso_media`, `espera_recurso_p95` | Solo llamados con espera por recurso positiva. |
| `llamados_espera_recurso` | Cantidad con espera por recurso positiva. |
| `espera_total_media`, `espera_total_p95` | Todos los llamados: despacho menos recepción. |
| `retenciones_motivo`, `retenciones_motivo_fin` | Cantidad de episodios por motivo inicial o final. |
| `disponibles_media` | Promedio de unidades disponibles ponderado por tiempo. |
| `sin_disponibles_pct` | Porcentaje del tiempo sin unidades disponibles. |
| `tiempo_estado_pct` | Porcentaje del tiempo en Normal, Alerta y Crítico. |

Las esperas por recurso y total se informan para todas las prioridades y el total.
Esperas y episodios se asignan al bloque de **recepción**, con duración completa
aunque el despacho sea posterior a medianoche. Con demanda pero sin retenidos,
el porcentaje es cero y las duraciones quedan vacías. Sin demanda, los porcentajes
y duraciones quedan vacíos; los conteos son cero.

La disponibilidad cubre **06:00–24:00 (minutos 0–1080)**, excluyendo el vaciado
posterior. Se toma la última instantánea de cada instante, se pondera por la
duración hasta el siguiente y se divide en los límites de bloque. Los retornos
cuentan como disponibles. Normal/Alerta/Crítico se clasifican con los mismos
umbrales en ambas modalidades para poder compararlas; en la modalidad sin
retención esa clasificación es diagnóstica y no controla despachos.

Desde el 10 de noviembre de 2026 la nota oficial también penaliza la
indisponibilidad y los estados de protección:

| Término oficial | Peso por punto porcentual |
|---|---:|
| `sin_disponibles_pct` | 0.10 |
| `tiempo_alerta_pct` | 0.05 |
| `tiempo_critico_pct` | 0.10 |

El tiempo en estado Normal no se suma: Alerta y Crítico son sus estados
complementarios. Estos pesos son valores iniciales solicitados para incluir los
indicadores en la nota; no son una calibración validada con datos operacionales.
La nota de búsqueda proxy los excluye porque el proxy no estima disponibilidad
ni estados. La nota de simulador y la validación final sí los incluyen.

Cada réplica aporta una observación al resumen entre réplicas. Las medias de
duraciones condicionales omiten réplicas sin casos (`replicas_con_datos`); los
percentiles resumidos son medias de percentiles por réplica, no percentiles de
todos los pacientes mezclados. La jornada pondera por tiempo, no promedia los
porcentajes de bloques de distinta duración.

La ganadora es la candidata élite del SA con menor nota en validación, aunque
el caso base obtenga una nota mejor. Los empates conservan el orden de entrada.
Si dos roles comparten distribución, se valida una sola vez y se conservan
ambos roles. El JSON identifica también la ganadora durante la búsqueda.

Los identificadores `config_001`, etc. son locales a la corrida y no dependen
del ranking. Para unir corridas, usar también `id_corrida` del JSON.
Las configuraciones se guardan en el JSON y en el resumen, incluidas las referencias.

## Interpretación

El detalle reutiliza `indicadores_replica` y `estimar` de etapa 10. Los bloques
corresponden al bloque de recepción del llamado. KPI 2 conserva cada zona;
KPI 6 conserva el porcentaje de zonas cubiertas. No se añaden cruces
zona-prioridad que etapa 10 no calculaba. Los grupos sin demanda quedan vacíos;
`replicas_con_datos` permite distinguirlos de un valor cero.

El resumen habitual mantiene el IC normal con factor 1,96 y su nota original.
El detalle usa t de Student al 95 %, como etapa 10. No deben esperarse márgenes
idénticos. Los percentiles son promedios de percentiles por réplica.

Se recoge el detalle solo durante validación; no se guardan llamadas ni vecinos
del SA. Se valida explícitamente el greedy, lo que puede añadir sus réplicas
si no estaba en la élite. Si una semilla de validación ya se usó en búsqueda,
se vuelve a ejecutar esa combinación para obtener el detalle no retenido.
Los indicadores adicionales no alteran la nota. La política del motor depende de
la opción elegida; no se guardan reportes de cada vecino explorado.

El JSON se crea al inicio y se actualiza al finalizar. Solo `estado: completada`
indica que todos los archivos se terminaron. Una interrupción forzada del proceso
puede dejar `en_curso`; no es un checkpoint para reanudar la búsqueda.
