"""
=====================================================================================
HEURÍSTICA PARA LOCALIZACIÓN DE BASES Y ASIGNACIÓN DE AMBULANCIAS  —  Capstone G19
=====================================================================================

CONTEXTO (para quien lea esto sin haber estado en la conversación)
-------------------------------------------------------------------
- Problema: hay 65 bases candidatas; se activan como máximo 27 (parámetro n_activas)
    y se reparte la flota configurada, con mínimo 4 y capacidad inicial por base activa.
- El modelo estocástico de dos etapas (con Benders) se DESCARTÓ como método de solución
  por costo computacional. Se reemplaza por esta HEURÍSTICA, que solo busca una buena
  configuración (qué bases y cuántas ambulancias en cada una).
- La calidad de una configuración se mide con los KPI del informe (sección 2.6):
    KPI1 tiempo promedio de respuesta por prioridad   (el más importante)
    KPI2 tiempo promedio por zona (se resume con el 10% de demanda peor atendida)
    KPI3 % de llamadas dentro del tiempo objetivo por prioridad
    KPI4 percentiles 90/95/99 del tiempo de respuesta por prioridad
    KPI5 % de llamadas en espera por falta de ambulancias
    KPI6 % de zonas con cobertura territorial adecuada
- El SIMULADOR del equipo recibe una configuración {base: n_ambulancias} y devuelve los KPI.

CÓMO FUNCIONA (en palabras)
---------------------------
  1. CONSTRUIR (greedy): se activan bases de a una, siempre la que más baja la nota dado lo
     ya elegido (así no se amontonan en el centro). Luego se reparten las ambulancias
     restantes de a una donde más aportan.
  2. MEJORAR (simulated annealing): se prueban cambios pequeños ("vecinos"). Cada
     iteración sortea uno de cuatro movimientos con igual probabilidad:
       - abrir: activar una base inactiva al azar con el mínimo de ambulancias, tomadas
         de bases activas que tengan unidades sobre el mínimo
       - cerrar: desactivar una base activa y repartir sus ambulancias en las otras activas
       - swap: cerrar una base activa y abrir una de las k_cercanas inactivas más
         similares en ETA (las ambulancias se mudan completas)
       - mover: pasar 1 ambulancia de una base activa a otra
     Si el cambio mejora la nota se acepta. Si empeora, a veces igual se acepta (con
     probabilidad que va bajando en el tiempo) para no quedarse pegado en un óptimo local.
     Con temperatura 0 es búsqueda local pura (hill climbing).
    Los vecinos respetan el máximo de bases activas, el tamaño de la flota,
    el mínimo de 4 y la capacidad inicial.
  3. VALIDAR: las mejores soluciones encontradas se corren en el simulador con muchas
     réplicas (Monte Carlo, semillas fijas comunes a todas = números aleatorios comunes)
     y se reportan los KPI con intervalos de confianza.

¿CON QUÉ SE EVALÚA CADA VECINO?
-------------------------------
  - MODO "proxy": una estimación analítica rápida de los KPI (milisegundos).
    Supone que cada ambulancia está ocupada con prob. q (supuesto MEXCLP); en cada zona
    responde la más cercana libre. Sirve para explorar miles de vecinos.
  - MODO "simulador" (actualmente configurado): cada vecino se evalúa promediando N semillas fijas
    (esto es Sample Average Approximation). Más fiel, pero solo viable si el simulador es
    rápido. Ambos modos comparten la función de nota; solo el simulador incluye
    la penalización de cobertura, pendiente de estimar adecuadamente en el proxy.

CONEXIÓN CON EL SIMULADOR
-----------------------
    cargar_datos() lee los parámetros consolidados y calcula los ETAs para el proxy.
    simulador() ejecuta el motor de jornada de etapa 10 y adapta los seis KPI de etapa 9.
    Cada configuración reutiliza las mismas realizaciones por semilla.
    Las metas y penalizaciones de cumplimiento P1-P5 son provisionales acordadas.
    Los pesos operacionales de disponibilidad son iniciales y requieren validacion
    con el equipo antes de interpretarse como una escala operacional calibrada.
=====================================================================================
"""

import csv
import json
import math
import time
from pathlib import Path
import numpy as np

from Heuristica.conector_simulador import cargar_datos as cargar_datos_reales
from Heuristica.conector_simulador import evaluar_en_simulador
from Heuristica.conector_simulador import modalidad_motor

# =====================================================================================
# 0. PARÁMETROS
# =====================================================================================

MAX_BASES_REFERENCIA = 27

PARAMS = dict(
    retencion_estrategica=True,  # Selección de política para búsqueda simulada y validación.
    n_activas=MAX_BASES_REFERENCIA,
    modo_busqueda="simulador",  # "proxy" o "simulador"
    semillas_busqueda=list(range(1, 9)),        # SAA: las mismas 8 jornadas para todos los vecinos
    semillas_validacion=list(range(5001, 5101)), # 100 jornadas nuevas comunes
    validacion_final=True,  # --sin-validacion permite exportar solo el top del SA
    n_elite=5,              # cuántas mejores soluciones se exportan / validan en el simulador
    # simulated annealing
    max_iter=500,         # máximo de propuestas del SA
    max_seg=86400,        # tope de seguridad del bucle SA (24 h). No incluye greedy,
                          # calibración de temperatura ni validación final.
    paciencia=500,           # = max_iter: no corta antes por falta de mejora
    T0_factor=2.0,           # 0 => hill climbing puro; T0 se calibra con 50 vecinos
    temperatura="constante",        # None conserva la calibración histórica; ver --temperatura
    temperatura_inicial=2.2,  # T_inicio redondeada del piloto (2.19309)
    temperatura_base=0.24,    # T_c redondeada del piloto (0.23612): constante y mínimo
    enfriamiento=0.001 ** (1 / 200),  # T llega a 0.001*T0 tras 200 propuestas evaluadas
    k_cercanas=8,           # el swap abre una de las k bases inactivas más cercanas
    estrategia_vecindad="inteligente",    # "aleatoria" (original) o "inteligente"
    vecino_inteligente="con-proxy",       # "con-proxy" o "sin-proxy" (diagnostico simulado)
    inicio="greedy",                      # "greedy" o "caso-base"; este ultimo no construye greedy
    max_traslado_vecindad_simulada=2,      # solo sin-proxy: normalmente una unidad, ocasionalmente dos
    pesos_traslado_vecindad_simulada=(0.70, 0.30),  # pesos para trasladar 1 y 2 unidades
    candidatos_vecindad_inteligente=20,   # vecinos aleatorios que la inteligente filtra con el proxy
    probabilidad_exploracion=0.25,        # solo con-proxy
    probabilidad_exploracion_simulada=0.20,  # solo sin-proxy: exploración aleatoria general
    zonas_criticas_vecindad=10,           # zonas peor atendidas que orientan movimientos y swaps
    bases_objetivo_vecindad=6,            # mejores bases candidatas para esas zonas
    bases_donantes_vecindad=6,            # bases menos útiles para esas zonas que pueden donar
    seed=1,              # semilla del SA (vecinos y aceptación); independiente de las del simulador
)

# Cómo se arma la NOTA (menor = mejor) a partir de los KPI.
#   ("min", kpi, peso)          -> suma peso * valor              (tiempos, % espera)
#   ("meta", kpi, peso, meta)   -> suma peso * max(0, meta - valor) (castigo bajo la meta)
# Todo queda en puntos de nota ponderados. Los pesos operacionales son una calibracion
# inicial y penalizan cada punto porcentual observado.
# El KPI 6 se aplica solo con KPI del simulador, incluida la validación final.
CONFIG_NOTA = [
    ("min", "t_prom_P1", 3.0),                 # KPI1
    ("min", "t_prom_P2", 2.0),
    ("min", "t_prom_P3", 1.0),
    ("min", "t_prom_peor10_zonas", 0.5),       # KPI2
    ("meta", "pct_dentro_P1", 1.0, 90.0),      # KPI3: penalización por punto porcentual faltante
    ("meta", "pct_dentro_P2", 0.75, 85.0),
    ("meta", "pct_dentro_P3", 0.5, 80.0),
    ("meta", "pct_dentro_P4", 0.25, 75.0),
    ("meta", "pct_dentro_P5", 0.25, 75.0),
    ("min", "p90_P1", 0.9),                    # KPI4
    ("min", "p90_P2", 0.6),
    ("min", "p90_P3", 0.3),
    ("min", "pct_espera", 2.0),                # KPI5
    ("meta", "pct_zonas_cubiertas", 0.5, 90.0), # KPI6: solo simulador
    ("min", "sin_disponibles_pct", 0.1),
    ("min", "tiempo_alerta_pct", 0.05),
    ("min", "tiempo_critico_pct", 0.1),
]

# Nombre de KPI -> alias estándar, si se necesita.
MAPEO_KPI = {}
KPI_OPERACIONALES = {
    "sin_disponibles_pct",
    "tiempo_alerta_pct",
    "tiempo_critico_pct",
}

# =====================================================================================
# 1. DATOS
# =====================================================================================

def cargar_datos(raiz=None, *, aumento_demanda_pct=0, flota=None):
    """
    Debe devolver un dict con:
      ids_bases : lista de ids de bases (como los usa el simulador), largo n_bases
      cap_base  : array (n_bases,) ambulancias máximas por base
            tiempo    : array (81, 65) de ETA proxy para viaje zona <- base
            lam       : array (81, 5) llamados esperados/día por zona y prioridad
            umbral    : array (5,) minutos objetivo por prioridad
      t_servicio: minutos promedio de ciclo (base-incidente-hospital-base)
        Lee parámetros consolidados. El ETA proxy usa P3/bloque 3; los 75 minutos de
        ciclo solo alimentan el proxy y no se usan en la evaluación del simulador.
    """
    return cargar_datos_reales(raiz, aumento_demanda_pct=aumento_demanda_pct, flota=flota)

def preparar(D):
    configurar_vecindad()
    D.setdefault("retencion_estrategica", PARAMS["retencion_estrategica"])
    modalidad_motor(D)
    D["semillas_diagnostico_vecindad"] = (
        tuple(PARAMS["semillas_busqueda"]) if usa_vecindad_simulada() else ())
    D["n_bases"] = len(D["ids_bases"])
    D["n_zonas"] = len(D["ids_zonas"])
    D["flota"] = int(D["flota"])
    D["minimo_base"] = int(D["minimo_base"])
    if PARAMS["n_activas"] < 1:
        raise ValueError("El maximo de bases activas debe ser positivo.")
    bases_posibles = min(
        PARAMS["n_activas"],
        np.count_nonzero(D["cap_base"] >= D["minimo_base"]),
        D["flota"] // D["minimo_base"],
    )
    if bases_posibles < 1 or np.sort(D["cap_base"])[-bases_posibles:].sum() < D["flota"]:
        raise ValueError("La capacidad conjunta no permite asignar toda la flota.")
    if PARAMS["inicio"] == "greedy" or not usa_vecindad_simulada():
        D["q"] = min(0.95, D["lam"].sum() / 1080 * D["t_servicio"] / D["flota"])
        D["K"] = 8                                   # ambulancias alcanzables por zona
        D["t_espera"] = 30.0                         # min extra si las K están ocupadas
        k = np.arange(D["K"])
        D["p_k"] = np.append(D["q"] ** k * (1 - D["q"]), D["q"] ** D["K"])
    # cercanía entre bases (para elegir el swap): diferencia media de tiempos a las zonas
    T = D["tiempo"].T
    D["orden_cercania"] = np.argsort(np.abs(T[:, None, :] - T[None, :, :]).mean(axis=2), axis=1)
    return D

# =====================================================================================
# 2. KPI  ->  NOTA
# =====================================================================================

def nota_desde_kpis(kpis, *, incluir_cobertura=True, incluir_operacionales=True):
    """Calcula la nota oficial; el proxy puede omitir cobertura y KPI operacionales."""
    total = 0.0
    for termino in CONFIG_NOTA:
        tipo, nombre, peso = termino[:3]
        if nombre == "pct_zonas_cubiertas" and not incluir_cobertura:
            continue
        if nombre in KPI_OPERACIONALES and not incluir_operacionales:
            continue
        v = kpis.get(nombre)
        if v is None or not math.isfinite(v):
            raise ValueError(f"KPI {nombre} no disponible para esta evaluacion.")
        total += peso * (v if tipo == "min" else max(0.0, termino[3] - v))
    return total

def kpis_proxy(amb, D):
    """Estimación analítica de los KPI (mismos nombres que espera CONFIG_NOTA)."""
    K, p = D["K"], D["p_k"]
    idx = np.flatnonzero(amb)
    t_u = D["tiempo"][:, np.repeat(idx, amb[idx])]
    if t_u.shape[1] < K:
        t_u = np.hstack([t_u, np.full((t_u.shape[0], K - t_u.shape[1]), 90.0)])
    T = np.sort(np.partition(t_u, K - 1, axis=1)[:, :K], axis=1)
    T = np.hstack([T, T[:, :1] + D["t_espera"]])            # (zonas, K+1) tiempos posibles
    t_zona = T @ p
    lam = D["lam"]
    out = {}
    for pr in range(lam.shape[1]):
        w = lam[:, pr]
        out[f"t_prom_P{pr+1}"] = np.average(t_zona, weights=w)
        out[f"pct_dentro_P{pr+1}"] = 100 * np.average((T <= D["umbral"][pr]) @ p, weights=w)
        vals, pesos = T.ravel(), (w[:, None] * p).ravel()
        o = np.argsort(vals)
        acum = np.cumsum(pesos[o]) / pesos.sum()
        for perc in (90, 95, 99):
            out[f"p{perc}_P{pr+1}"] = vals[o][np.searchsorted(acum, perc / 100)]
    lz = lam.sum(axis=1)
    o = np.argsort(-t_zona)
    peores = o[: np.searchsorted(np.cumsum(lz[o]) / lz.sum(), 0.10) + 1]
    out["t_prom_peor10_zonas"] = np.average(t_zona[peores], weights=lz[peores])
    out["pct_espera"] = 100 * p[-1]
    return out

# =====================================================================================
# 3. SIMULADOR  (CONECTAR AQUÍ)
# =====================================================================================

def simulador(solucion, semilla, D):
    """
    Entrada : solucion = {id_base: n_ambulancias}  (solo bases activas)
              semilla  = int (para que la réplica sea reproducible)
    Salida  : dict de KPI reales calculados por Simulador.etapa_9.
    """
    return evaluar_en_simulador(solucion, semilla, D)

def kpis_simulador(amb, semilla, D):
    modalidad_motor(D)
    clave = (tuple(amb), semilla)
    cache = D.setdefault("cache_simulador", {})
    falta_detalle = False
    falta_diagnostico = False
    if semilla in D.get("semillas_diagnostico_vecindad", ()):
        from Heuristica.vecindad_simulada import clave_solucion
        falta_diagnostico = (clave_solucion(vector_a_solucion(amb, D)), semilla) not in D.get("replicas_vecindad", {})
    if D.get("capturar_detalle_validacion", False):
        clave_detalle = (tuple(sorted(vector_a_solucion(amb, D).items())), semilla)
        falta_detalle = clave_detalle not in D.get("detalle_validacion", {})
    if clave not in cache or falta_detalle or falta_diagnostico:
        inicio_replica = time.perf_counter()
        crudo = simulador(vector_a_solucion(amb, D), semilla, D)
        cache[clave] = {MAPEO_KPI.get(k, k): v for k, v in crudo.items()}
        D["replicas_ejecutadas"] = D.get("replicas_ejecutadas", 0) + 1
        if D.get("registrar_replica") is not None:
            D["registrar_replica"](amb, semilla, cache[clave], time.perf_counter() - inicio_replica)
    return cache[clave]

# =====================================================================================
# 4. EVALUADOR (lo único que ve la heurística: una nota)
# =====================================================================================

def evaluar(amb, D):
    if PARAMS["modo_busqueda"] == "proxy":
        return evaluar_proxy(amb, D)
    # SAA: promedio de los KPI sobre N semillas fijas
    lista = [kpis_simulador(amb, s, D) for s in PARAMS["semillas_busqueda"]]
    if usa_vecindad_simulada():
        from Heuristica.vecindad_simulada import diagnostico
        diagnostico(amb, D, PARAMS, CONFIG_NOTA)
    prom = {k: np.mean([d[k] for d in lista]) for k in lista[0]}
    return nota_desde_kpis(prom)


def evaluar_proxy(amb, D):
    """Evalua rápido configuraciones completas o parciales durante el greedy."""
    return nota_desde_kpis(
        kpis_proxy(amb, D),
        incluir_cobertura=False,
        incluir_operacionales=False,
    )

# =====================================================================================
# 5. UTILIDADES DE SOLUCIÓN
# =====================================================================================

def vector_a_solucion(amb, D):
    return {D["ids_bases"][j]: int(amb[j]) for j in np.flatnonzero(amb)}

def solucion_a_vector(sol, D):
    amb = np.zeros(D["n_bases"], dtype=int)
    for b, n in sol.items():
        amb[D["ids_bases"].index(b)] = n
    return amb

# Caso Base

def cargar_caso_base(D, archivo=None, *, permitir_exceder_maximo=False):
    """Carga el caso base y ajusta su flota conservando sus bases activas."""
    ruta = Path(archivo) if archivo is not None else Path(__file__).with_name("caso_base.json")
    with ruta.open(encoding="utf-8") as entrada:
        solucion = json.load(entrada)
    if not isinstance(solucion, dict):
        raise ValueError("El caso base debe ser un objeto JSON base: ambulancias.")
    if any(type(cantidad) is not int for cantidad in solucion.values()):
        raise ValueError("Las cantidades del caso base deben ser enteros.")
    desconocidas = set(solucion) - set(D["ids_bases"])
    if desconocidas:
        raise ValueError(f"Bases desconocidas en el caso base: {sorted(desconocidas)}.")
    amb = solucion_a_vector(solucion, D)
    flota_referencia = D.get("flota_referencia", D["flota"])
    if amb.sum() == flota_referencia and flota_referencia != D["flota"]:
        # Aproximar la asignación proporcional sin abrir ni cerrar bases.
        objetivo = amb * D["flota"]
        diferencia = D["flota"] - flota_referencia
        paso = 1 if diferencia > 0 else -1
        for _ in range(abs(diferencia)):
            elegibles = np.flatnonzero(
                (amb > 0) & (amb < D["cap_base"]) if paso > 0 else amb > D["minimo_base"]
            )
            if not len(elegibles):
                raise ValueError("No se puede ajustar la flota del caso base manteniendo sus bases activas.")
            distancia = paso * (objetivo[elegibles] - amb[elegibles] * flota_referencia)
            amb[elegibles[np.argmax(distancia)]] += paso
    max_bases = MAX_BASES_REFERENCIA if permitir_exceder_maximo else PARAMS["n_activas"]
    if not factible(amb, D, max_bases=max_bases):
        raise ValueError(
            f"El caso base debe cumplir el número de bases activas, sumar {D['flota']} "
            "ambulancias y respetar mínimos y capacidades."
        )
    return amb

def factible(amb, D, *, max_bases=None):
    if max_bases is None:
        max_bases = PARAMS["n_activas"]
    activas = amb > 0
    n_activas = np.count_nonzero(activas)
    return (0 < n_activas <= max_bases and amb.sum() == D["flota"]
            and np.all(amb >= 0) and np.all(amb[activas] >= D["minimo_base"])
            and np.all(amb <= D["cap_base"]))

# =====================================================================================
# 6. CONSTRUCCIÓN GREEDY (warm start)
# =====================================================================================

def construir(D, verbose=True):
    amb = np.zeros(D["n_bases"], dtype=int)
    capacidades = D["cap_base"]
    limite = PARAMS["n_activas"]
    for n_activadas in range(limite):                   # A) activar bases
        cand = np.flatnonzero((amb == 0) & (D["cap_base"] >= D["minimo_base"]))
        faltan = limite - n_activadas - 1
        capacidad_activa = capacidades[amb > 0].sum()
        # Las bases restantes deben poder alojar la flota completa.
        cand = [
            j for j in cand
            if capacidad_activa + capacidades[j]
            + np.sort(capacidades[cand[cand != j]])[::-1][:faltan].sum() >= D["flota"]
        ]
        notas = []
        for j in cand:
            amb[j] = D["minimo_base"]
            notas.append(evaluar_proxy(amb, D))
            amb[j] = 0
        amb[cand[int(np.argmin(notas))]] = D["minimo_base"]
    for _ in range(D["flota"] - amb.sum()):              # B) repartir el resto
        cand = np.flatnonzero((amb > 0) & (amb < D["cap_base"]))
        notas = []
        for j in cand:
            amb[j] += 1; notas.append(evaluar_proxy(amb, D)); amb[j] -= 1
        amb[cand[int(np.argmin(notas))]] += 1
    assert factible(amb, D), "La construcción no es factible (revisar capacidades)"
    if verbose:
        print(f"[construcción] nota = {evaluar(amb, D):.3f}")
    return amb

# =====================================================================================
# 7. VECINOS ALEATORIOS
# =====================================================================================

def _abrir_base(amb, D, rng):
    activas = np.flatnonzero(amb)
    if len(activas) >= PARAMS["n_activas"]:
        return None
    inactivas = np.flatnonzero((amb == 0) & (D["cap_base"] >= D["minimo_base"]))
    donantes = activas[amb[activas] > D["minimo_base"]]
    if not len(inactivas) or amb[donantes].sum() - len(donantes) * D["minimo_base"] < D["minimo_base"]:
        return None

    nueva = amb.copy()
    base = rng.choice(inactivas)
    por_mover = D["minimo_base"]
    for donante in rng.permutation(donantes):
        mover = min(por_mover, nueva[donante] - D["minimo_base"])
        nueva[donante] -= mover
        por_mover -= mover
        if por_mover == 0:
            break
    nueva[base] = D["minimo_base"]
    return nueva


def _cerrar_base(amb, D, rng):
    activas = np.flatnonzero(amb)
    if len(activas) <= 1:
        return None
    candidatas = []
    for base in activas:
        otras = activas[activas != base]
        espacio = D["cap_base"][otras] - amb[otras]
        if espacio.sum() >= amb[base]:
            candidatas.append(base)
    if not candidatas:
        return None

    nueva = amb.copy()
    base = rng.choice(candidatas)
    por_mover = nueva[base]
    otras = np.flatnonzero(nueva)
    otras = otras[otras != base]
    nueva[base] = 0
    for destino in rng.permutation(otras):
        mover = min(por_mover, D["cap_base"][destino] - nueva[destino])
        nueva[destino] += mover
        por_mover -= mover
        if por_mover == 0:
            break
    return nueva


def proponer_vecino_aleatorio(amb, D, rng):
    """Devuelve ``(vecino, movimiento)``; el vecino puede ser ``None``."""
    accion = rng.integers(4)
    if accion == 0:
        return _abrir_base(amb, D, rng), "abrir"
    if accion == 1:
        return _cerrar_base(amb, D, rng), "cerrar"

    activas = np.flatnonzero(amb > 0)
    if accion == 2:                                         # swap de base
        a = rng.choice(activas)
        inact = [b for b in D["orden_cercania"][a] if amb[b] == 0 and D["cap_base"][b] >= amb[a]]
        if not inact:
            return None, "swap"
        b = inact[rng.integers(min(PARAMS["k_cercanas"], len(inact)))]
        nuevo = amb.copy(); nuevo[b], nuevo[a] = amb[a], 0
    else:                                                   # mover 1 ambulancia
        origen = activas[amb[activas] > D["minimo_base"]]
        destino = activas[amb[activas] < D["cap_base"][activas]]
        if len(origen) == 0 or len(destino) == 0:
            return None, "mover"
        a, b = rng.choice(origen), rng.choice(destino)
        if a == b:
            return None, "mover"
        nuevo = amb.copy(); nuevo[a] -= 1; nuevo[b] += 1
    return nuevo, "swap" if accion == 2 else "mover"


def vecino_aleatorio(amb, D, rng):
    """Interfaz histórica: devuelve un vecino factible o ``None``."""
    return proponer_vecino_aleatorio(amb, D, rng)[0]


def diagnostico_territorial(amb, D):
    """Identifica zonas mal atendidas y las bases útiles para ellas.

    La puntuación combina el tiempo de respuesta proxy, la demanda de la zona y
    los objetivos de las prioridades presentes. Solo orienta la propuesta de
    vecinos; la aceptación continúa dependiendo de la nota de búsqueda.
    """
    K, p = D["K"], D["p_k"]
    activas = np.flatnonzero(amb)
    tiempos_unidades = D["tiempo"][:, np.repeat(activas, amb[activas])]
    if tiempos_unidades.shape[1] < K:
        tiempos_unidades = np.hstack([
            tiempos_unidades,
            np.full((D["n_zonas"], K - tiempos_unidades.shape[1]), 90.0),
        ])
    cercanos = np.sort(np.partition(tiempos_unidades, K - 1, axis=1)[:, :K], axis=1)
    opciones = np.hstack([cercanos, cercanos[:, :1] + D["t_espera"]])
    tiempo_zona = opciones @ p

    demanda = D["lam"].sum(axis=1)
    objetivo_zona = np.divide(
        D["lam"] @ D["umbral"], demanda,
        out=np.full_like(demanda, float(np.mean(D["umbral"]))), where=demanda > 0,
    )
    demanda_media = float(demanda.mean())
    demanda_relativa = demanda / demanda_media if demanda_media > 0 else np.zeros_like(demanda)
    # El factor 0,5 evita ignorar una zona mala solo porque tiene poca demanda.
    puntaje = tiempo_zona / np.maximum(objetivo_zona, 1e-9) * (0.5 + demanda_relativa)
    return {
        "tiempo_zona": tiempo_zona,
        "objetivo_zona": objetivo_zona,
        "demanda_zona": demanda,
        "puntaje_zona": puntaje,
        "orden_zonas_criticas": np.argsort(-puntaje),
    }


def generar_vecinos_territoriales(amb, D, rng, cantidad):
    """Genera movimientos y swaps orientados a las zonas con peor puntaje."""
    diagnostico = diagnostico_territorial(amb, D)
    n_zonas = min(max(1, int(PARAMS.get("zonas_criticas_vecindad", 10))), D["n_zonas"])
    n_objetivo = max(1, int(PARAMS.get("bases_objetivo_vecindad", 6)))
    n_donantes = max(1, int(PARAMS.get("bases_donantes_vecindad", 6)))
    zonas = diagnostico["orden_zonas_criticas"][:n_zonas]
    pesos = diagnostico["puntaje_zona"][zonas]
    pesos = pesos / pesos.sum() if pesos.sum() else np.full(len(zonas), 1 / len(zonas))
    # Menor utilidad significa menor ETA a las zonas críticas.
    utilidad = np.average(D["tiempo"][zonas], axis=0, weights=pesos)

    activas = np.flatnonzero(amb > 0)
    receptoras = activas[amb[activas] < D["cap_base"][activas]]
    donantes = activas[amb[activas] > D["minimo_base"]]
    receptoras = receptoras[np.argsort(utilidad[receptoras])][:n_objetivo]
    donantes = donantes[np.argsort(-utilidad[donantes])][:n_donantes]

    candidatos = {}
    pares = [(int(o), int(d)) for d in receptoras for o in donantes if o != d]
    cupo_movimientos = max(1, cantidad // 2)
    for indice in rng.permutation(len(pares)):
        origen, destino = pares[indice]
        vecino = amb.copy()
        vecino[origen] -= 1
        vecino[destino] += 1
        candidatos.setdefault(tuple(int(x) for x in vecino), "mover")
        if len(candidatos) >= cupo_movimientos:
            break

    inactivas = np.flatnonzero((amb == 0) & (D["cap_base"] >= D["minimo_base"]))
    inactivas = inactivas[np.argsort(utilidad[inactivas])][:n_objetivo]
    origenes_swap = activas[np.argsort(-utilidad[activas])][:n_donantes]
    pares_swap = [
        (int(o), int(d)) for d in inactivas for o in origenes_swap
        if D["cap_base"][d] >= amb[o]
    ]
    for indice in rng.permutation(len(pares_swap)):
        origen, destino = pares_swap[indice]
        vecino = amb.copy()
        vecino[destino], vecino[origen] = vecino[origen], 0
        candidatos.setdefault(tuple(int(x) for x in vecino), "swap")
        if len(candidatos) >= cantidad:
            break
    return candidatos


def proponer_vecino_inteligente(amb, D, rng):
    """Combina exploración aleatoria y movimientos dirigidos a zonas críticas."""
    probabilidad = float(PARAMS.get("probabilidad_exploracion", 0.25))
    cantidad = int(PARAMS.get("candidatos_vecindad_inteligente", 20))
    if not 0 <= probabilidad <= 1:
        raise ValueError("probabilidad_exploracion debe estar entre 0 y 1.")
    if cantidad < 1:
        raise ValueError("candidatos_vecindad_inteligente debe ser positivo.")
    if rng.random() < probabilidad:
        vecino, movimiento = proponer_vecino_aleatorio(amb, D, rng)
        return vecino, movimiento, "exploracion"

    candidatos = generar_vecinos_territoriales(amb, D, rng, cantidad)
    # Completar con vecinos generales mantiene disponibles abrir/cerrar y evita
    # bloquear la búsqueda si hay pocos movimientos territoriales factibles.
    for _ in range(max(cantidad * 5, 20)):
        vecino, movimiento = proponer_vecino_aleatorio(amb, D, rng)
        if vecino is None:
            continue
        candidatos.setdefault(tuple(int(x) for x in vecino), movimiento)
        if len(candidatos) >= cantidad:
            break
    if not candidatos:
        return None, "ninguno", "guiada"
    mejor_clave = min(candidatos, key=lambda clave: evaluar_proxy(np.asarray(clave), D))
    return np.asarray(mejor_clave, dtype=int), candidatos[mejor_clave], "guiada"


def usa_vecindad_simulada():
    return PARAMS.get("estrategia_vecindad") == "inteligente" and PARAMS.get("vecino_inteligente") == "sin-proxy"


def configurar_vecindad():
    if PARAMS.get("inicio") not in ("greedy", "caso-base"):
        raise ValueError("Inicio desconocido: use greedy o caso-base.")
    if PARAMS.get("vecino_inteligente") not in ("con-proxy", "sin-proxy"):
        raise ValueError("Vecino inteligente desconocido: use con-proxy o sin-proxy.")
    if PARAMS["vecino_inteligente"] == "sin-proxy":
        if PARAMS["estrategia_vecindad"] != "inteligente" or PARAMS["modo_busqueda"] != "simulador":
            raise ValueError("sin-proxy requiere estrategia inteligente y modo_busqueda simulador.")
        for nombre in ("max_traslado_vecindad_simulada", "zonas_criticas_vecindad", "bases_objetivo_vecindad", "bases_donantes_vecindad"):
            if type(PARAMS[nombre]) is not int or PARAMS[nombre] < 1:
                raise ValueError(f"{nombre} debe ser un entero positivo.")
        semillas = PARAMS["semillas_busqueda"]
        if not semillas or len(set(semillas)) != len(semillas) or any(type(s) is not int or s < 1 for s in semillas):
            raise ValueError("Las semillas de busqueda deben ser enteros positivos distintos.")
        pesos = PARAMS["pesos_traslado_vecindad_simulada"]
        if len(pesos) < PARAMS["max_traslado_vecindad_simulada"] or any(not math.isfinite(p) or p <= 0 for p in pesos):
            raise ValueError("Se requiere un peso positivo y finito por cantidad de traslado permitida.")
        if not 0 <= PARAMS["probabilidad_exploracion_simulada"] <= 1:
            raise ValueError("probabilidad_exploracion_simulada debe estar entre 0 y 1.")


def proponer_vecino(amb, D, rng, estrategia=None):
    D.pop("detalle_propuesta_vecindad", None)
    estrategia = estrategia or PARAMS.get("estrategia_vecindad", "aleatoria")
    if estrategia == "aleatoria":
        vecino, movimiento = proponer_vecino_aleatorio(amb, D, rng)
        return vecino, movimiento, "aleatoria"
    if estrategia == "inteligente":
        if PARAMS.get("vecino_inteligente") == "sin-proxy":
            from Heuristica.vecindad_simulada import proponer
            return proponer(amb, D, rng, PARAMS, proponer_vecino_aleatorio, factible, CONFIG_NOTA)
        return proponer_vecino_inteligente(amb, D, rng)
    raise ValueError("estrategia_vecindad debe ser 'aleatoria' o 'inteligente'.")

# =====================================================================================
# 8. SIMULATED ANNEALING (T0_factor = 0  =>  hill climbing)
# =====================================================================================

def configurar_temperatura():
    """Valida antes de simular. Los tres experimentos requieren valores predefinidos."""
    modo = PARAMS.get("temperatura")
    if modo not in (None, "decreciente", "constante", "con-minimo"):
        raise ValueError("Temperatura desconocida: use decreciente, constante o con-minimo.")
    inicial = PARAMS.get("temperatura_inicial")
    base = PARAMS.get("temperatura_base")
    for nombre, valor in (("temperatura_inicial", inicial), ("temperatura_base", base)):
        if valor is not None and (not math.isfinite(valor) or valor <= 0):
            raise ValueError(f"{nombre} debe ser positiva y finita.")
    if modo in ("decreciente", "con-minimo") and inicial is None:
        raise ValueError("Falta --temperatura-inicial (o PARAMS['temperatura_inicial']).")
    if modo in ("constante", "con-minimo") and base is None:
        raise ValueError("Falta --temperatura-base (o PARAMS['temperatura_base']).")
    if modo == "con-minimo" and base > inicial:
        raise ValueError("La temperatura base no puede superar la inicial en con-minimo.")
    if not math.isfinite(PARAMS["enfriamiento"]) or not 0 < PARAMS["enfriamiento"] <= 1:
        raise ValueError("enfriamiento debe estar en (0, 1].")
    # Los valores predefinidos no intervienen en la calibración histórica.
    return (modo, inicial, base) if modo is not None else (None, None, None)


def simulated_annealing(amb0, D, verbose=True, *, registrador=None, estrategia=None):
    modo_temperatura, inicial, base = configurar_temperatura()
    rng = np.random.default_rng(PARAMS["seed"])
    estrategia = estrategia or PARAMS.get("estrategia_vecindad", "aleatoria")
    inicio_sa = time.perf_counter()
    replicas_inicio = D.get("replicas_ejecutadas", 0)
    configuraciones_evaluadas = set()
    llamadas_evaluador = 0

    def evaluar_registrando(amb):
        nonlocal llamadas_evaluador
        llamadas_evaluador += 1
        nota = evaluar(amb, D)
        configuraciones_evaluadas.add(tuple(int(n) for n in amb))
        return nota

    def presupuesto():
        return {"configuraciones_evaluadas": len(configuraciones_evaluadas),
                "llamadas_evaluador": llamadas_evaluador,
                "replicas_ejecutadas": D.get("replicas_ejecutadas", 0) - replicas_inicio,
                "segundos_sa_total": time.perf_counter() - inicio_sa}

    actual, n_act = amb0.copy(), evaluar_registrando(amb0)
    mejor, n_mej = actual.copy(), n_act
    elite = {tuple(actual): n_act}                           # mejores soluciones distintas

    # Compatibilidad histórica: 50 vecinos; con factor 1 acepta el deterioro típico
    # al 50%, con factor 2 al 70,7%. Los experimentos nuevos NO recalibran T0.
    deltas = []
    if modo_temperatura is None:
        deltas = [abs(evaluar_registrando(v) - n_act) for v in
                  (proponer_vecino(actual, D, rng, estrategia)[0] for _ in range(50)) if v is not None]
        T = PARAMS["T0_factor"] * (np.mean(deltas) / math.log(2) if deltas else 0)
    else:
        T = base if modo_temperatura == "constante" else inicial
    if registrador is not None:
        registrador({"evento": "inicio", "temperatura": float(T),
                     "estilo_temperatura": modo_temperatura or "historica",
                     "temperatura_base": base, "enfriamiento": PARAMS["enfriamiento"],
                     "deltas_calibracion": [float(d) for d in deltas],
                     "nota_actual": float(n_act), "mejor_nota": float(n_mej),
                     "configuracion_actual": actual.tolist(), **presupuesto()})
    t0, sin_mejora, evaluados, aceptados = time.time(), 0, 0, 0
    motivo_detencion = "max_iter"
    it = 0
    for it in range(1, PARAMS["max_iter"] + 1):
        inicio_iteracion = time.perf_counter()
        configuracion_origen = actual.copy()
        cand, movimiento, origen_propuesta = proponer_vecino(actual, D, rng, estrategia)
        if cand is None:
            continue
        evaluados += 1
        n_cand = evaluar_registrando(cand)
        nota_anterior = n_act
        delta = n_cand - n_act
        probabilidad_aceptacion = 1.0 if delta < 0 else (math.exp(-delta / T) if T > 0 else 0.0)
        aceptada = delta < 0 or (T > 0 and rng.random() < math.exp(-delta / T))
        if aceptada:
            aceptados += 1
            actual, n_act = cand, n_cand
            elite[tuple(actual)] = n_act
            if len(elite) > 50 * PARAMS["n_elite"]:          # podar para no crecer sin fin
                elite = dict(sorted(elite.items(), key=lambda x: x[1])[: 10 * PARAMS["n_elite"]])
        if n_act < n_mej - 1e-9:
            mejor, n_mej, sin_mejora = actual.copy(), n_act, 0
            if verbose:
                print(f"[SA] it {it:6d}  T={T:8.4f}  mejor nota = {n_mej:.3f}")
        else:
            sin_mejora += 1
        if registrador is not None:
            registrador({
                "evento": "iteracion", "iteracion": it, "evaluados": evaluados,
                "movimiento": movimiento, "origen_propuesta": origen_propuesta,
                "temperatura": float(T), "nota_candidata": float(n_cand),
                "nota_anterior": float(nota_anterior),
                "probabilidad_aceptacion": float(probabilidad_aceptacion),
                "configuracion_candidata": cand.tolist(),
                "configuracion_origen": configuracion_origen.tolist(),
                "detalle_propuesta": json.dumps(D.get("detalle_propuesta_vecindad", {}), ensure_ascii=False),
                "nota_actual": float(n_act), "mejor_nota": float(n_mej),
                "delta": float(delta), "aceptada": bool(aceptada),
                "sin_mejora": sin_mejora, "segundos": time.time() - t0,
                "segundos_iteracion": time.perf_counter() - inicio_iteracion, **presupuesto(),
            })
        if modo_temperatura != "constante":
            T *= PARAMS["enfriamiento"]
            if modo_temperatura == "con-minimo":
                T = max(base, T)
        if sin_mejora >= PARAMS["paciencia"]:
            motivo_detencion = "paciencia"
            break
        if time.time() - t0 > PARAMS["max_seg"]:
            motivo_detencion = "tiempo"
            break

    if registrador is not None:
        registrador({
            "evento": "fin", "iteracion": it, "evaluados": evaluados,
            "temperatura": float(T), "nota_actual": float(n_act),
            "mejor_nota": float(n_mej), "sin_mejora": sin_mejora,
            "segundos": time.time() - t0, "aceptados": aceptados,
            "tasa_aceptacion": aceptados / evaluados if evaluados else 0.0,
            "motivo_detencion": motivo_detencion,
            **presupuesto(),
        })
    if verbose:
        print(f"[SA] terminó en it {it} ({time.time()-t0:.0f}s; {motivo_detencion}). "
              f"Mejor nota = {n_mej:.3f}")
    top = sorted(elite.items(), key=lambda x: x[1])[: PARAMS["n_elite"]]
    return mejor, [np.array(s) for s, _ in top]

# =====================================================================================
# 9. VALIDACIÓN EN EL SIMULADOR (Monte Carlo con números aleatorios comunes)
# =====================================================================================

def validar(soluciones, D, archivo="validacion_simulador.csv", etiquetas=None,
            *, nota_por_replica=False):
    soluciones = list(soluciones)
    nombres = [f"Solución {i + 1}" for i in range(len(soluciones))]
    if etiquetas:
        numero_sa = 0
        for i, (identificador, origen) in enumerate(etiquetas):
            roles = []
            for rol in origen.split("|"):
                if rol == "SA":
                    numero_sa += 1
                    roles.append(f"Candidata SA {numero_sa}")
                else:
                    roles.append({"caso_base": "Caso base", "greedy": "Greedy"}.get(rol, rol))
            nombres[i] = f"{' + '.join(roles)} ({identificador})"
    semillas = PARAMS["semillas_validacion"]
    R = len(semillas)
    total = len(soluciones) * R
    inicio = time.perf_counter()
    print(f"\n=== Iniciando validación: {len(soluciones)} soluciones x {R} réplicas "
          f"= {total} evaluaciones ===", flush=True)
    filas = []
    for i, amb in enumerate(soluciones):
        reps = []
        for replica, semilla in enumerate(semillas, 1):  # mismas semillas para todas
            inicio_replica = time.perf_counter()
            reps.append(kpis_simulador(amb, semilla, D))
            completadas = i * R + replica
            print(f"[validación] {nombres[i]} | configuración {i + 1}/{len(soluciones)} | "
                  f"réplica {replica}/{R} (semilla {semilla}) completada | "
                  f"total {completadas}/{total} ({100 * completadas / total:.1f}%) | "
                  f"réplica: {time.perf_counter() - inicio_replica:.1f}s | "
                  f"transcurrido: {(time.perf_counter() - inicio) / 60:.1f} min",
                  flush=True)
        kpis = sorted(reps[0])
        prom = {k: float(np.mean([r[k] for r in reps])) for k in kpis}
        # IC aproximado normal (1.96); el detalle exportado por salidas.py usa t de Student.
        ic = {k: float(1.96 * np.std([r[k] for r in reps], ddof=1) / math.sqrt(R)) for k in kpis}
        fila = dict(id=i, prom=prom, ic=ic, amb=amb, replicas=reps)
        if nota_por_replica:
            notas = [nota_desde_kpis(rep) for rep in reps]
            fila["nota"] = float(np.mean(notas))
            fila["notas"] = notas
            fila["tiempos_peor10_zonas"] = [rep["t_prom_peor10_zonas"] for rep in reps]
        else:
            fila["nota"] = nota_desde_kpis(prom)
        filas.append(fila)
    filas.sort(key=lambda f: f["nota"])

    print(f"\n=== Validación en simulador: {len(filas)} soluciones x {R} réplicas ===")
    for ranking, f in enumerate(filas, 1):
        print(f"\nRanking {ranking} | {nombres[f['id']]} | nota = {f['nota']:.3f}")
        for k in f["prom"]:
            print(f"   {k:22s} {f['prom'][k]:8.2f}  ± {f['ic'][k]:.2f}")

    if archivo is not None:
        with open(archivo, "w", newline="") as fh:
            w = csv.writer(fh)
            kpis = list(filas[0]["prom"])
            w.writerow(["ranking", "nota"] + [f"{k}_prom" for k in kpis] + [f"{k}_ic95" for k in kpis]
                       + ["configuracion"] + (["id_configuracion", "origen"] if etiquetas else []))
            for r, f in enumerate(filas, 1):
                w.writerow([r, round(f["nota"], 4)] + [round(f["prom"][k], 4) for k in kpis]
                           + [round(f["ic"][k], 4) for k in kpis] + [vector_a_solucion(f["amb"], D)]
                           + (list(etiquetas[f["id"]]) if etiquetas else []))
        print(f"\nResultados guardados en {archivo}")
    return filas

def guardar_solucion(amb, D, archivo="mejor_solucion.csv"):
    with open(archivo, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["base", "ambulancias"])
        for b, n in vector_a_solucion(amb, D).items():
            w.writerow([b, n])
    print(f"Mejor solución guardada en {archivo}")

# =====================================================================================
# 10. MAIN
# =====================================================================================

def main(argv=None):
    import argparse
    import sys
    from Heuristica.salidas import ejecutar_con_salidas

    parser = argparse.ArgumentParser(description="Heurística completa y validación de configuraciones.")
    modalidad = parser.add_mutually_exclusive_group()
    modalidad.add_argument("--retencion", dest="retencion", action="store_true")
    modalidad.add_argument("--sin-retencion", dest="retencion", action="store_false")
    parser.set_defaults(retencion=None)
    validacion = parser.add_mutually_exclusive_group()
    validacion.add_argument("--con-validacion", dest="validacion", action="store_true",
                            help="Valida el top del SA en el simulador al terminar.")
    validacion.add_argument("--sin-validacion", dest="validacion", action="store_false",
                            help="Solo exporta el top del SA (top_busqueda/), sin validar.")
    validacion.add_argument("--validacion-150", action="store_true",
                            help="Compatibilidad histórica: valida con 5001–5150. Las pruebas nuevas usan 100.")
    validacion.add_argument("--validacion-100", action="store_true",
                            help="Valida con 5001–5100 (predeterminado), primera candidata, más distinta, greedy y caso base.")
    parser.set_defaults(validacion=None)
    parser.add_argument("--temperatura", choices=("decreciente", "constante", "con-minimo"),
                        help="Esquema de temperatura con valores predefinidos. Sin opción conserva el esquema histórico.")
    parser.add_argument("--temperatura-inicial", type=float,
                        help="T_inicio positiva para decreciente y con-minimo; por defecto usa PARAMS (2.2).")
    parser.add_argument("--temperatura-base", type=float,
                        help="T_c positiva: temperatura constante o mínimo; por defecto usa PARAMS (0.24).")
    parser.add_argument("--seed", type=int, default=None,
                        help="Semilla del SA (vecinos y aceptación). No cambia las semillas del simulador.")
    parser.add_argument("--vecino-inteligente", "--vecino_inteligente", choices=("con-proxy", "sin-proxy"),
                        help="Seleccion guiada por proxy o por diagnosticos del simulador.")
    parser.add_argument("--inicio", choices=("greedy", "caso-base"),
                        help="Punto inicial del SA. caso-base omite por completo la construccion greedy.")
    parser.add_argument("--aumento-demanda-pct", type=int, choices=(0, 1, 2, 3, 5, 7), default=0,
                        help="Aumento porcentual de la tasa de llamados en todos los bloques.")
    parser.add_argument("--flota", type=int, choices=range(135, 143), default=None,
                        help="Cantidad total de ambulancias. Por defecto, 140.")
    parser.add_argument("--max-bases", type=int, choices=range(23, 29),
                        help="Máximo de bases activas durante la búsqueda. Por defecto, 27.")
    args = parser.parse_args(argv)
    if (args.temperatura is None and PARAMS.get("temperatura") is None
            and (args.temperatura_inicial is not None or args.temperatura_base is not None)):
        parser.error("Indique --temperatura para usar temperaturas predefinidas.")
    for nombre in ("temperatura", "temperatura_inicial", "temperatura_base", "vecino_inteligente", "inicio"):
        if getattr(args, nombre) is not None:
            PARAMS[nombre] = getattr(args, nombre)
    try:
        configurar_temperatura()
        if args.vecino_inteligente is not None:
            PARAMS["estrategia_vecindad"] = "inteligente"
        configurar_vecindad()
    except ValueError as exc:
        parser.error(str(exc))
    if args.seed is not None:
        PARAMS["seed"] = args.seed
    if args.retencion is not None:
        PARAMS["retencion_estrategica"] = args.retencion
    if args.validacion is not None:
        PARAMS["validacion_final"] = args.validacion
    if args.validacion_150:
        PARAMS["validacion_final"] = True
        PARAMS["semillas_validacion"] = list(range(5001, 5151))
    elif args.validacion_100:
        PARAMS["validacion_final"] = True
        PARAMS["semillas_validacion"] = list(range(5001, 5101))
    if args.max_bases is not None:
        PARAMS["n_activas"] = args.max_bases
    return ejecutar_con_salidas(sys.modules[__name__], aumento_demanda_pct=args.aumento_demanda_pct,
                                flota=args.flota, validacion_150=args.validacion_150,
                                validacion_pareada=not args.validacion_150)


if __name__ == "__main__":
    main()
