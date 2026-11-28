"""Comparaciones descriptivas; no impone umbrales ni atribuye causalidad."""
import csv
from collections import Counter, defaultdict
from statistics import mean, stdev
from pathlib import Path

from Simulador.etapa_1.modelos import Escenario
from Simulador.etapa_3 import GeneradorDuraciones
from Simulador.etapa_9 import calcular_kpis


def resumen(valores):
    valores = list(valores)
    return len(valores), mean(valores) if valores else None, stdev(valores) if len(valores) > 1 else None


def metricas(registros, catalogos):
    k = calcular_kpis(registros, catalogos)
    salida = {}
    for nombre, tabla in (("respuesta_prioridad_min", k.tiempo_promedio_respuesta_por_prioridad),
                          ("respuesta_zona_min", k.tiempo_promedio_respuesta_por_zona),
                          ("cumplimiento_pct", k.cumplimiento_objetivo_por_prioridad_pct)):
        salida.update({(nombre, grupo): valor for grupo, valor in tabla.items()})
    for p, percentiles in k.percentiles_respuesta_por_prioridad.items():
        salida.update({(f"respuesta_{q}_min", p): valor for q, valor in percentiles.items()})
    if registros:
        salida["cobertura_adecuada_pct", "zonas_con_demanda"] = k.porcentaje_zonas_cobertura_adecuada
        # No es KPI 5: el log no permite separar retención de falta de recurso.
        salida["retraso_despacho_positivo_pct", "todos"] = 100 * sum(r.despacho_min > r.recepcion_min for r in registros) / len(registros)
    return salida


def comparar_desempeno(historico, replicas, catalogos):
    simulados = defaultdict(lambda: defaultdict(list))
    for realizacion, registros, _ in replicas:
        grupos = simulados[realizacion.escenario.id]
        for clave, valor in metricas(registros, catalogos).items():
            grupos[clave].append(valor)
    filas = []
    for escenario, grupos in simulados.items():
        bloques = next(r.escenario.bloques_evaluados for r, _, _ in replicas if r.escenario.id == escenario)
        seleccion = defaultdict(list)
        for h in historico:
            if h.bloque in bloques:
                seleccion[h.dia].append(h.registro)
        hist = defaultdict(list)
        for registros in seleccion.values():
            for clave, valor in metricas(registros, catalogos).items():
                hist[clave].append(valor)
        for metrica, grupo in sorted(set(hist) | set(grupos)):
            nh, mh, sh = resumen(hist[metrica, grupo])
            ns, ms, ss = resumen(grupos[metrica, grupo])
            filas.append(dict(escenario=escenario, metrica=metrica, grupo=grupo,
                dias_historicos_con_datos=nh, replicas_con_datos=ns,
                media_historica=mh, media_simulada=ms, desviacion_historica=sh, desviacion_simulada=ss,
                diferencia_sim_menos_hist=ms - mh if ms is not None and mh is not None else None,
                alcance="politicas_distintas"))
    return filas


def comparar_componentes(historico, replicas, catalogos, raiz, muestras=1000, semilla=2026):
    parametros = Path(raiz) / "Simulador" / "parametros"
    def leer(nombre):
        with (parametros / nombre).open(encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    filas = []
    dias = sorted({h.dia for h in historico})
    conteos = Counter((h.dia, h.bloque) for h in historico)
    for b in leer("bloques.csv"):
        bloque, esperado = int(b["bloque_id"]), float(b["lambda_poisson"])
        for etiqueta, seleccion in (("estimacion_1_48", [d for d in dias if d <= 48]),
                                    ("validacion_poisson_49_60", [d for d in dias if 49 <= d <= 60])):
            valores = [conteos[d, bloque] for d in seleccion]
            n, media, sd = resumen(valores)
            filas.append(dict(componente="cantidad", grupo=str(bloque), muestra=etiqueta,
                n=n, media=media, desviacion=sd, referencia=esperado))
        por_escenario = defaultdict(list)
        for r, _, _ in replicas:
            if bloque in r.escenario.bloques_evaluados:
                por_escenario[r.escenario.id].append(sum(l.bloque_recepcion == bloque for l in r.llamados))
        for escenario, valores in por_escenario.items():
            n, media, sd = resumen(valores)
            filas.append(dict(componente="cantidad", grupo=str(bloque), muestra=f"simulado:{escenario}",
                n=n, media=media, desviacion=sd, referencia=esperado))
    for nombre, atributo, clave in (("prioridades.csv", "prioridad_id", "prioridad_id"),
                                     ("probabilidades_zona.csv", "zona_id", "zona_id")):
        tabla = leer(nombre)
        total = sum(float(f["probabilidad"]) for f in tabla)
        conjuntos = {"historico_calibracion_60_dias": [h.registro for h in historico]}
        for r, registros, _ in replicas:
            conjuntos.setdefault(f"simulado:{r.escenario.id}", []).extend(registros)
        for etiqueta, registros in conjuntos.items():
            cuentas = Counter(getattr(r, atributo) for r in registros)
            for f in tabla:
                filas.append(dict(componente=atributo, grupo=f[clave], muestra=etiqueta, n=len(registros),
                    media=cuentas[f[clave]] / len(registros) if registros else None, desviacion=None,
                    referencia=float(f["probabilidad"]) / total))
    generador = GeneradorDuraciones(raiz, Escenario("contraste_duraciones", semilla))
    for tipo, modelos in (("escena", generador.modelos_escena), ("entrega", generador.modelos_entrega)):
        for clave, modelo in modelos.items():
            p, m = modelo.prioridad_id, modelo.macrozona_destino_id
            observados = [getattr(h, f"{tipo}_min") for h in historico
                          if h.registro.prioridad_id == p and (tipo == "escena" or h.macrozona_destino == m)]
            positivos = [v for v in observados if v > 0]
            # Sorteos positivos de etapa 3: incluye truncamiento por rechazo.
            simulados = [(generador.generar_escena(p) if tipo == "escena" else
                          generador.generar_entrega(p, m)).duracion_min for _ in range(muestras)]
            for etiqueta, valores in (("historico_calibracion_positivos", positivos),
                                      ("modelo_condicionado_muestra_controlada", simulados)):
                n, media, sd = resumen(valores)
                filas.append(dict(componente=f"{tipo}_min", grupo=f"{p}/{m or 'global'}",
                    muestra=etiqueta, n=n, media=media, desviacion=sd, referencia=None))
            filas.append(dict(componente=f"{tipo}_no_positivos", grupo=f"{p}/{m or 'global'}",
                muestra="historico_excluido_solo_del_contraste_duracion", n=len(observados) - len(positivos),
                media=None, desviacion=None, referencia=None))
    return filas
