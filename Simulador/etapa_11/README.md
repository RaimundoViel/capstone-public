> **Actualización:** la retención ahora es opcional. Las referencias siguientes a ausencia de reservas describen ejecuciones de la modalidad original. No se ha realizado todavía una nueva comparación con el histórico. Véase [retención](../etapa_7/RETENCION.md).

# Etapa 11 — Validación integrada

Contrasta experimentos **ejecutados** de etapa 10 con `log/filas_buenas.csv`, usando la copia de parámetros guardada en el experimento. No cambia parámetros, políticas ni resultados anteriores.

Desde la raíz del repositorio:

```powershell
python -m Simulador.etapa_11 --experimento Simulador/etapa_10/output/20261003_154527_845231 --verificar-replicas 1
python -m unittest discover -s Simulador/etapa_11/tests -v
```

Genera una carpeta nueva en `etapa_11/output/` con un resumen `README.md`, procedencia y comprobaciones en `informe.json`, `comparacion_componentes.csv` y `comparacion_desempeno.csv`. Los CSV usan punto y coma, coma decimal y UTF-8 con BOM. `--salida` permite elegir otra carpeta nueva.

- **Integridad y operación:** valida hashes de parámetros, demanda y resultados y su correspondencia. `--verificar-replicas N` reejecuta las primeras N réplicas del manifiesto con el motor actual, verifica invariantes de etapa 8 y compara registros y cierre con lo guardado. Por defecto N=0: leer resultados no certifica la trayectoria operacional. Las diferencias de código se registran y una divergencia de reproducción produce salida CLI 1; las demás réplicas quedan explícitamente sin reverificar.
- **Componentes:** compara media y dispersión de cantidades por bloque, frecuencias de prioridades y zonas, y duración media/dispersión por prioridad y macrozona de entrega. Para duraciones usa una muestra controlada positiva de etapa 3 (`--muestras-duraciones 1000`, `--semilla 2026`); no reconstruye duraciones a partir de los KPIs. Los tiempos históricos no positivos se cuentan aparte del contraste de duraciones.
- **Desempeño:** compara KPIs 1–4 y 6 por día/réplica, filtrando el histórico a los bloques del escenario. Cada día o réplica con datos pesa igual; grupos ausentes no se reemplazan por cero. Informa tamaños, medias, desviaciones entre jornadas y diferencias, sin pruebas de aceptación. El porcentaje con retraso de despacho es un indicador auxiliar: no es el KPI 5 de espera por recurso.

El histórico y el simulador tienen políticas distintas: no exigimos reproducir sus KPIs ni atribuimos las diferencias exclusivamente a la retención. Solo Poisson tiene separación de estimación (días 1–48) y contraste (49–60); las restantes comparaciones usan datos de calibración. Los días sin ninguna fila no pueden inferirse del log. Las etiquetas históricas de bloque se preservan y sus discrepancias temporales se reportan.

Esto aporta evidencia operacional y un diagnóstico descriptivo, no una certificación de equivalencia con el sistema observado. La geometría y los viajes conservan sus pruebas deterministas de etapa 4; este módulo no estima velocidades desde el log. Los umbrales cuantitativos de aceptación deben acordarse antes de convertir las diferencias en criterios de aprobación.
