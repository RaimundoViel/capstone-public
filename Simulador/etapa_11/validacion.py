"""Contraste reproducible con el histórico y reverificación opcional del motor."""
import csv
import json
from dataclasses import asdict
from pathlib import Path

from Simulador.etapa_10.experimento import ejecutar_replica, huellas_codigo
from Simulador.etapa_10.motor import crear_motor
from .comparar import comparar_componentes, comparar_desempeno
from .entradas import cargar_experimento, huella
from .historico import leer_historico


LIMITACIONES = (
    "Contraste descriptivo sin umbral automático de aceptación ni atribución causal.",
    "Política configurable: comprobar si la ejecución activa retención estratégica; el simulador permite despacho durante retorno.",
    "El KPI 5 histórico no es identificable: recepción a despacho mezcla posibles causas. Se informa retraso positivo, no espera por recurso.",
    "Los días 49–60 son contraste fuera de estimación solo para Poisson; las otras comparaciones son de calibración.",
    "KPIs: cada día o réplica con datos pesa igual; no son percentiles del conjunto agregado. Diferencias porcentuales en puntos porcentuales.",
    "Duraciones: muestra controlada del generador positivo de etapa 3; no son las duraciones ejecutadas en las réplicas guardadas.",
    "La coincidencia de resultados guardados no certifica por sí sola toda la trayectoria: se verifican invariantes solo en las réplicas reejecutadas.",
)


def _csv(ruta, filas):
    if not filas:
        return
    with ruta.open("w", encoding="utf-8-sig", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=list(filas[0]), delimiter=";")
        escritor.writeheader()
        for fila in filas:
            escritor.writerow({k: str(v).replace(".", ",") if isinstance(v, float) else v
                               for k, v in fila.items()})


def validar_experimento(experimento, log, salida, *, verificar_replicas=0,
                       muestras_duraciones=1000, semilla=2026):
    experimento, log, salida = map(lambda p: Path(p).resolve(), (experimento, log, salida))
    if salida.exists():
        raise ValueError("La carpeta de salida ya existe; elegir una nueva.")
    if type(muestras_duraciones) is not int or muestras_duraciones < 2:
        raise ValueError("Usar al menos dos muestras por modelo de duración.")
    if type(semilla) is not int or semilla < 0:
        raise ValueError("La semilla debe ser un entero no negativo.")
    catalogos, configuracion, replicas, manifiesto = cargar_experimento(experimento)
    if type(verificar_replicas) is not int or not 0 <= verificar_replicas <= len(replicas):
        raise ValueError("Cantidad de réplicas a verificar fuera de rango.")
    huella_log = huella(log)
    historico, fronteras = leer_historico(log, catalogos)
    desempeno = comparar_desempeno(historico, replicas, catalogos)
    componentes = comparar_componentes(historico, replicas, catalogos, experimento / "entradas",
                                      muestras_duraciones, semilla)
    verificaciones = []
    for indice, (realizacion, registros, guardado) in enumerate(replicas):
        fila = dict(escenario=realizacion.escenario.id, replica=realizacion.numero,
                    estado="no_reverificada", coincide_resultado_guardado=None, informe=None)
        if indice < verificar_replicas:
            motores = []
            def fabrica(contexto):
                motor = crear_motor(contexto)
                motores.append(motor)
                return motor
            nuevo = ejecutar_replica(experimento / "entradas", realizacion, configuracion,
                                     fabrica, version_motor="etapa_11_reverificacion")
            fila.update(estado="invariantes_verificadas",
                        coincide_resultado_guardado=(nuevo.registros == registros and nuevo.fin_min == guardado["fin_min"]),
                        informe=asdict(motores[0].verificacion))
        verificaciones.append(fila)
    if huella(log) != huella_log:
        raise ValueError("El log cambió durante la validación.")
    actuales, anteriores = dict(huellas_codigo()), manifiesto["huellas_codigo"]
    informe = dict(formato=1, experimento=str(experimento), log=str(log),
        sha256_log=huella_log, sha256_manifiesto=huella(experimento / "manifiesto.json"),
        huellas_parametros=manifiesto["huellas_parametros"],
        huellas_codigo_actual=actuales,
        archivos_codigo_distintos=sorted(k for k in set(actuales) | set(anteriores) if actuales.get(k) != anteriores.get(k)),
        atenciones_historicas=len(historico), dias_historicos=sorted({h.dia for h in historico}),
        replicas=len(replicas), muestras_por_modelo=muestras_duraciones, semilla_duraciones=semilla,
        discrepancias_etiqueta_bloque=list(fronteras), verificaciones=verificaciones,
        limitaciones=LIMITACIONES)
    salida.mkdir(parents=True, exist_ok=False)
    _csv(salida / "comparacion_desempeno.csv", desempeno)
    _csv(salida / "comparacion_componentes.csv", componentes)
    (salida / "informe.json").write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
    lineas = ["# Validación de etapa 11", "",
        f"Histórico: {len(historico)} atenciones en {len(informe['dias_historicos'])} días. Réplicas: {len(replicas)}.",
        f"Invariantes reejecutadas: {verificar_replicas}/{len(replicas)}. Discrepancias de etiqueta de bloque: {len(fronteras)} (se preservan etiquetas originales).", "",
        "Ver informe.json para integridad, procedencia y coincidencia de cada réplica reejecutada.", "",
        "| Escenario | Prioridad | Respuesta histórica (min) | Simulada (min) | Diferencia (min) |",
        "|---|---|---:|---:|---:|"]
    for f in desempeno:
        if f["metrica"] == "respuesta_prioridad_min":
            numeros = ["sin datos" if f[k] is None else f"{f[k]:.3f}" for k in
                       ("media_historica", "media_simulada", "diferencia_sim_menos_hist")]
            lineas.append(f"| {f['escenario']} | {f['grupo']} | " + " | ".join(numeros) + " |")
    lineas += ["", "## Alcance", ""] + [f"- {texto}" for texto in LIMITACIONES]
    (salida / "README.md").write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return informe
