"""Vecinos dirigidos por jornadas simuladas, sin evaluar la nota proxy.

El diagnostico sugiere movimientos, no estima su mejora marginal. La aceptacion
sigue usando la misma funcion objetivo y temperatura del SA.
"""
import numpy as np


def clave_solucion(solucion):
    return tuple(sorted((b, int(n)) for b, n in solucion.items() if n > 0))


def resumir_replica(resultado, estado, datos):
    """Resumen compacto; conserva solo estadisticas, nunca el estado del motor.

Ocupacion clinica: despacho a fin de entrega, recortada a [0,1080]. El retorno
no cuenta como ocupado porque el motor permite despachar unidades retornando.
"""
    iz = {z: i for i, z in enumerate(datos["ids_zonas"])}
    ib = {b: i for i, b in enumerate(datos["ids_bases"])}
    # zona x prioridad x [llamadas, respuesta, incumplimientos, espera, viaje, llamadas con espera]
    zonas = np.zeros((len(iz), 5, 6))
    problemas = np.zeros(len(iz))
    bases = np.zeros((len(ib), 2))  # minutos clinicos ocupados y llamadas atendidas
    atenciones_base_zona = np.zeros((len(ib), len(iz)))
    respuestas = [[] for _ in range(5)]
    for r in resultado.registros:
        prioridad = datos["catalogos"].prioridades[r.prioridad_id]
        i, p = iz[r.zona_id], prioridad.rango - 1
        incumple = r.respuesta_min > prioridad.objetivo_min
        zonas[i, p] += [1, r.respuesta_min, int(incumple), r.espera_recurso,
                        r.llegada_escena_min - r.despacho_min, int(r.espera_recurso > 0)]
        respuestas[p].append((i, r.respuesta_min))
        problemas[i] = max(problemas[i], float(incumple or r.espera_recurso > 0))
        atencion = estado.atenciones[r.atencion_id]
        base = estado.ambulancias[atencion.ambulancia_id].ambulancia.base_inicial
        minutos = max(0., min(1080., atencion.fin_entrega_min) - max(0., atencion.despacho_min))
        bases[ib[base]] += [minutos, 1]
        atenciones_base_zona[ib[base], i] += 1
    return {"zonas": zonas, "problemas": problemas, "bases": bases,
            "atenciones_base_zona": atenciones_base_zona,
            "componentes": componentes_replica(zonas, respuestas)}


def componentes_replica(zonas, respuestas):
    """Distribuye KPI territoriales por zona antes de promediar jornadas.

    Para metas almacena porcentajes de incumplimiento. Para P90 reparte su valor
    entre llamadas >= P90, proporcionalmente a su respuesta: es una atribucion
    diagnostica de la cola, no una derivada ni una prediccion de mejora.
    No conserva registros individuales ni usa el proxy.
    """
    n_zonas = len(zonas)
    componentes = {}
    for p in range(5):
        cantidad = zonas[:, p, 0].sum()
        if not cantidad:
            for nombre in (f"t_prom_P{p+1}", f"pct_dentro_P{p+1}", f"p90_P{p+1}"):
                componentes[nombre] = np.zeros(n_zonas)
            continue
        componentes[f"t_prom_P{p+1}"] = zonas[:, p, 1] / cantidad
        componentes[f"pct_dentro_P{p+1}"] = 100 * zonas[:, p, 2] / cantidad
        observaciones = respuestas[p]
        q90 = float(np.percentile([t for _, t in observaciones], 90))
        cola = np.zeros(n_zonas)
        for z, tiempo in observaciones:
            if tiempo >= q90:
                cola[z] += tiempo
        componentes[f"p90_P{p+1}"] = q90 * cola / cola.sum() if cola.sum() else cola

    n = zonas[:, :, 0].sum(axis=1)
    total = n.sum()
    componentes["pct_espera"] = 100 * zonas[:, :, 5].sum(axis=1) / total if total else np.zeros(n_zonas)
    medias = np.divide(zonas[:, :, 1].sum(axis=1), n, out=np.zeros(n_zonas), where=n > 0)
    peor = np.zeros(n_zonas)
    faltan = total * .10
    # Igual que kpis_a_estandar: zonas ordenadas por media; 10 % de llamadas,
    # con peso fraccionario en la ultima zona. Desempate por orden de catalogo.
    for z in np.argsort(-medias, kind="stable"):
        if faltan <= 0:
            break
        peso = min(n[z], faltan)
        peor[z] = medias[z] * peso / (total * .10)
        faltan -= peso
    componentes["t_prom_peor10_zonas"] = peor
    sin_cobertura = np.zeros(n_zonas)
    observadas = np.flatnonzero(n > 0)
    for z in observadas:
        p = np.flatnonzero(zonas[z, :, 0] > 0)[0]
        cumplimiento = (zonas[z, p, 0] - zonas[z, p, 2]) / zonas[z, p, 0]
        if cumplimiento < .8:  # mismo umbral que calcular_kpis
            sin_cobertura[z] = 100 / len(observadas)
    componentes["pct_zonas_cubiertas"] = sin_cobertura
    return componentes


def diagnostico(amb, datos, params, config_nota):
    """Solo usa semillas de busqueda de esta configuracion; falla si falta alguna."""
    solucion = {b: int(n) for b, n in zip(datos["ids_bases"], amb) if n > 0}
    semillas = tuple(params["semillas_busqueda"])
    clave = (clave_solucion(solucion), semillas, tuple(tuple(t) for t in config_nota))
    cache = datos.setdefault("cache_diagnostico_vecindad", {})
    if clave in cache:
        return cache[clave]
    replicas = datos.get("replicas_vecindad", {})
    faltan = [s for s in semillas if (clave[0], s) not in replicas]
    if faltan:
        raise ValueError(f"Falta diagnostico simulado de la solucion actual para semillas {faltan}.")
    reps = [replicas[clave[0], s] for s in semillas]
    total = np.sum([r["zonas"] for r in reps], axis=0)
    n = total[:, :, 0]
    dias_observados = np.sum([r["zonas"][:, :, 0].sum(axis=1) > 0 for r in reps], axis=0)
    recurrencia = np.divide(np.sum([r["problemas"] for r in reps], axis=0), dias_observados,
                           out=np.zeros(len(n)), where=dias_observados > 0)
    componentes = {}
    omitidos = []
    for termino in config_nota:
        tipo, nombre, peso = termino[:3]
        if nombre in {"sin_disponibles_pct", "tiempo_alerta_pct", "tiempo_critico_pct"}:
            omitidos.append(nombre)  # globales: sin atribucion territorial demostrada
            continue
        if any(nombre not in r["componentes"] for r in reps):
            raise ValueError(f"Falta componente territorial {nombre} en las replicas de busqueda.")
        aporte = np.mean([r["componentes"][nombre] for r in reps], axis=0)
        if tipo == "meta":
            # El evaluador penaliza la meta sobre el KPI promedio. Repartir solo
            # ese deficit, no todos los fallos si la meta ya se cumple.
            fallos = aporte.sum()
            deficit = max(0., fallos - (100 - termino[3]))
            aporte = aporte * (deficit / fallos) if fallos else np.zeros(len(n))
        componentes[nombre] = peso * aporte
    presion = sum(componentes.values(), np.zeros(len(n)))
    carga = np.sum([r["bases"] for r in reps], axis=0) / len(reps)
    ocupacion = np.divide(carga[:, 0], np.asarray(amb) * 1080.,
                         out=np.zeros(len(amb)), where=np.asarray(amb) > 0)
    atenciones = np.sum([r["atenciones_base_zona"] for r in reps], axis=0)
    proteccion, exposicion = proteccion_donantes(amb, datos["tiempo"], atenciones, presion)
    actividad = carga[:, 1] / np.maximum(amb, 1)
    peso_donante = ((.05 + 1 - np.clip(ocupacion, 0, 1)) / (1 + actividad)
                    * np.maximum(.05, 1 - proteccion) / (1 + exposicion))
    salida = {"version": "componentes_nota_v2", "semillas": list(semillas),
              "config_nota": [list(t) for t in config_nota], "kpis_sin_atribucion": omitidos,
              "total_presion": float(presion.sum()), "zonas": [], "bases": []}
    for i, z in enumerate(datos["ids_zonas"]):
        llamadas = n[i].sum()
        prioridades = []
        for p in range(5):
            cantidad = n[i, p]
            prioridades.append({"prioridad": p+1, "llamadas": int(cantidad),
                                "respuesta_media": float(total[i, p, 1]/cantidad) if cantidad else None,
                                "incumplimientos": int(total[i, p, 2]),
                                "espera_media": float(total[i, p, 3]/cantidad) if cantidad else None,
                                "llamadas_con_espera": int(total[i, p, 5])})
        salida["zonas"].append({"zona": z, "llamadas": int(llamadas),
            "respuesta_media": float(total[i, :, 1].sum()/llamadas) if llamadas else None,
            "espera_media": float(total[i, :, 3].sum()/llamadas) if llamadas else None,
            "viaje_media": float(total[i, :, 4].sum()/llamadas) if llamadas else None,
            "recurrencia_problemas": float(recurrencia[i]), "presion": float(presion[i]),
            "componentes_presion": {k: float(v[i]) for k, v in componentes.items()},
            "por_prioridad": prioridades})
    for i, b in enumerate(datos["ids_bases"]):
        salida["bases"].append({"base": b, "ocupacion_clinica": float(np.clip(ocupacion[i], 0, 1)),
            "llamadas_por_replica": float(carga[i, 1]), "ambulancias": int(amb[i]),
            "riesgo_sin_alternativa": float(proteccion[i]),
            "presion_zonas_atendidas": float(exposicion[i]), "peso_donante": float(peso_donante[i]),
            "llamadas_por_zona": {z: int(atenciones[i, j]) for j, z in enumerate(datos["ids_zonas"])
                                  if atenciones[i, j] > 0}})
    cache[clave] = salida
    if datos.get("registrar_diagnostico_vecindad"):
        datos["registrar_diagnostico_vecindad"](amb, salida)
    return salida


def proteccion_donantes(amb, tiempos, atenciones, presion):
    """Proteccion suave de bases con zonas dependientes y alternativas lejanas.

    Dependencia: mayor entre fraccion de atenciones y participacion entre bases
    mas cercanas (tambien protege zonas sin llamadas observadas). Brecha:
    max(0, ETA_alternativa - ETA_base)/(1 + ETA_alternativa). La alternativa es
    otra base activa; no se supone que este disponible. No evalua candidatos.
    """
    activas = np.flatnonzero(np.asarray(amb) > 0)
    riesgo, exposicion = np.zeros(len(amb)), np.zeros(len(amb))
    if not len(activas):
        return riesgo, exposicion
    n_zona = atenciones.sum(axis=0)
    fracciones = np.divide(atenciones, n_zona, out=np.zeros_like(atenciones, dtype=float), where=n_zona > 0)
    cercanas = np.isclose(tiempos[:, activas], tiempos[:, activas].min(axis=1)[:, None])
    participacion = cercanas / cercanas.sum(axis=1)[:, None]
    relativa = presion / presion.max() if presion.max() > 0 else np.zeros(len(presion))
    for j, b in enumerate(activas):
        otras = activas[activas != b]
        dependencia = np.maximum(fracciones[b], participacion[:, j])
        if len(otras):
            alternativa = tiempos[:, otras].min(axis=1)
            brecha = np.maximum(0., alternativa - tiempos[:, b]) / (1 + alternativa)
            riesgo[b] = np.max(dependencia * brecha)
        else:
            riesgo[b] = 1.
        atendidas = atenciones[b].sum()
        exposicion[b] = atenciones[b] @ relativa / atendidas if atendidas else 0.
    return riesgo, exposicion


def _sortear(rng, valores, pesos):
    pesos = np.asarray(pesos, dtype=float)
    return valores[int(rng.choice(len(valores), p=pesos/pesos.sum()))]


def proponer(amb, datos, rng, params, aleatorio, factible, config_nota):
    """Sortea zona, tipo de cambio y bases. No puntua candidatos con un proxy."""
    diag = diagnostico(amb, datos, params, config_nota)
    if rng.random() < params["probabilidad_exploracion_simulada"]:
        vecino, movimiento = aleatorio(amb, datos, rng)
        datos["detalle_propuesta_vecindad"] = {"metodo": "sin-proxy", "ruta": "exploracion"}
        return vecino, movimiento, "exploracion_simulada"
    presion = np.array([r["presion"] for r in diag["zonas"]])
    zonas = np.argsort(-presion, kind="stable")[:params["zonas_criticas_vecindad"]]
    zonas = [int(z) for z in zonas if presion[z] > 0]
    if not zonas:
        datos["detalle_propuesta_vecindad"] = {"metodo": "sin-proxy", "ruta": "sin_presion_observada"}
        return None, "sin_movimiento", "guiada_simulada"
    z = _sortear(rng, zonas, presion[zonas])
    tiempos = datos["tiempo"][z]  # Geografia de viajes, no nota ni disponibilidad proxy.
    ocupacion = np.array([r["ocupacion_clinica"] for r in diag["bases"]])
    # Menor carga, protegiendo zonas atendidas y bases sin alternativas cercanas.
    # Estar lejos de la zona receptora ya no es motivo para donar.
    peso_donante = np.array([r["peso_donante"] for r in diag["bases"]])
    peso_receptor = (1 + ocupacion) / (1 + tiempos)**2
    activas = np.flatnonzero(amb > 0)
    libres = np.flatnonzero((amb == 0) & (datos["cap_base"] >= datos["minimo_base"]))
    libres = sorted(libres, key=lambda b: (tiempos[b], b))[:params["bases_objetivo_vecindad"]]
    donantes = sorted((b for b in activas if amb[b] > datos["minimo_base"]),
                      key=lambda b: (-peso_donante[b], b))[:params["bases_donantes_vecindad"]]
    receptoras = sorted((b for b in activas if amb[b] < datos["cap_base"][b]),
                        key=lambda b: (tiempos[b], b))[:params["bases_objetivo_vecindad"]]
    pares = [(o, d) for o in donantes for d in receptoras if o != d]
    origenes = sorted(activas, key=lambda b: (-peso_donante[b], b))[:params["bases_donantes_vecindad"]]
    swaps = [(o, d) for o in origenes for d in libres if datos["cap_base"][d] >= amb[o]]
    puede_abrir = (len(activas) < params["n_activas"] and libres
                   and sum(int(amb[b])-datos["minimo_base"] for b in activas) >= datos["minimo_base"])
    opciones = [("mover", .60)] if pares else []
    if swaps:
        opciones.append(("swap", .25))
    if puede_abrir:
        opciones.append(("abrir", .15))
    if not opciones:
        datos["detalle_propuesta_vecindad"] = {"metodo": "sin-proxy", "ruta": "sin_movimiento_dirigido", "zona": datos["ids_zonas"][z]}
        return None, "sin_movimiento", "guiada_simulada"
    movimiento = _sortear(rng, [a for a, _ in opciones], [w for _, w in opciones])
    vecino = amb.copy()
    if movimiento in ("mover", "swap"):
        candidatos = pares if movimiento == "mover" else swaps
        o, d = _sortear(rng, candidatos, [peso_donante[o]*peso_receptor[d] for o, d in candidatos])
        if movimiento == "mover":
            limite = min(params["max_traslado_vecindad_simulada"], int(amb[o])-datos["minimo_base"], int(datos["cap_base"][d]-amb[d]))
            cantidad = _sortear(rng, list(range(1, limite+1)), params["pesos_traslado_vecindad_simulada"][:limite])
            vecino[o] -= cantidad
            vecino[d] += cantidad
        else:
            vecino[d], vecino[o] = vecino[o], 0
    else:
        d = _sortear(rng, libres, peso_receptor[libres])
        faltan = datos["minimo_base"]
        # Pueden contribuir mas de seis donantes si hace falta para abrir una base.
        disponibles = [int(b) for b in activas if vecino[b] > datos["minimo_base"]]
        while faltan:
            o = _sortear(rng, disponibles, peso_donante[disponibles])
            cantidad = min(faltan, int(vecino[o])-datos["minimo_base"])
            vecino[o] -= cantidad
            faltan -= cantidad
            disponibles.remove(o)
        vecino[d] = datos["minimo_base"]
    if not factible(vecino, datos):
        raise RuntimeError("La propuesta dirigida por simulacion no es factible.")
    cambios = {b: int(n-a) for b, a, n in zip(datos["ids_bases"], amb, vecino) if n != a}
    datos["detalle_propuesta_vecindad"] = {"metodo": "sin-proxy", "ruta": "guiada", "zona": datos["ids_zonas"][z],
                                           "presion": float(presion[z]), "cambios": cambios}
    return vecino, movimiento, "guiada_simulada"
