"""Resúmenes posteriores a la jornada: esperas y disponibilidad ponderada por tiempo."""
from collections import defaultdict
from statistics import mean

from Simulador.etapa_7.retencion import PoliticaRetencion
from Simulador.etapa_9.kpis import _percentil


def filas_disponibilidad(distribucion):
    tiempos = defaultdict(float)
    for bloque, n, minutos in distribucion:
        tiempos[f"bloque_{bloque}", n] += minutos
        tiempos["jornada", n] += minutos
    totales = defaultdict(float)
    for (ambito, _), minutos in tiempos.items():
        totales[ambito] += minutos
    return [(ambito, n, minutos, 100 * minutos / totales[ambito])
            for (ambito, n), minutos in sorted(tiempos.items())]


def resumir_disponibilidad(historial, catalogos):
    """Intervalos [t, siguiente t), usando la última instantánea de cada instante.

    Solo ventana de admisión (06:00–24:00). No mezcla el vaciado posterior.
    Devuelve (bloque, disponibles, minutos); bins ausentes equivalen a cero.
    """
    if not historial:
        return ()
    estables = {}
    for h in historial:
        estables[h.minuto] = h.disponibles
    if min(estables) != 0:
        raise ValueError("El historial debe comenzar en minuto cero.")
    limite = max(b.fin_min for b in catalogos.bloques.values())
    if max(estables) < limite:
        raise ValueError("El historial no cubre la jornada completa.")
    puntos = sorted(estables.items())
    tiempos = defaultdict(float)
    for (inicio, disponibles), (fin, _) in zip(puntos, puntos[1:]):
        if inicio >= limite:
            break
        for b in catalogos.bloques.values():
            duracion = min(fin, b.fin_min) - max(inicio, b.inicio_min)
            if duracion > 0:
                tiempos[b.id, disponibles] += duracion
    return tuple((b, n, t) for (b, n), t in sorted(tiempos.items()))


def indicadores_espera(registros, retenciones, catalogos):
    """Claves (indicador, grupo, unidad), denominadores explícitos por grupo."""
    valores = {}
    ids = {r.atencion_id for r in registros}
    episodios = [e for e in retenciones if e["atencion_id"] in ids]
    retenidos = {e["atencion_id"] for e in episodios}
    grupos = {"todos": registros}
    grupos.update({p: [r for r in registros if r.prioridad_id == p] for p in catalogos.prioridades})
    for grupo, filas in grupos.items():
        recurso = [r.espera_recurso for r in filas if r.espera_recurso > 0]
        total = [r.despacho_min - r.recepcion_min for r in filas]
        for nombre, datos in (("espera_recurso", recurso), ("espera_total", total)):
            valores[nombre + "_media", grupo, "minutos"] = mean(datos) if datos else None
            valores[nombre + "_p95", grupo, "minutos"] = _percentil(datos, 95) if datos else None
        valores["llamados_espera_recurso", grupo, "llamados"] = len(recurso)
        if grupo != "todos" and catalogos.prioridades[grupo].rango in (4, 5):
            tiempos = [r.retencion_min for r in filas if r.atencion_id in retenidos]
            valores["llamados_retenidos", grupo, "llamados"] = len(tiempos)
            valores["retencion_pct", grupo, "porcentaje"] = 100 * len(tiempos) / len(filas) if filas else None
            valores["retencion_media", grupo, "minutos"] = mean(tiempos) if tiempos else None
            for p in (90, 95):
                valores[f"retencion_p{p}", grupo, "minutos"] = _percentil(tiempos, p) if tiempos else None
    for campo, motivos in (("motivo", ("reserva_global", "reserva_local", "cola_urgente")),
                           ("motivo_fin", ("tope", "sin_recurso", "cesa_proteccion"))):
        for motivo in motivos:
            valores["retenciones_" + campo, motivo, "episodios"] = sum(e[campo] == motivo for e in episodios)
    return valores


def indicadores_disponibilidad(distribucion, catalogos, bloques):
    if not distribucion:
        return {}  # Un motor externo sin historial no implica disponibilidad cero.
    politica = PoliticaRetencion()
    filas = [(b, n, t) for b, n, t in distribucion if b in bloques]
    total = sum(t for _, _, t in filas)
    if total <= 0:
        return {}
    valores = {
        ("disponibles_media", "flota", "ambulancias"): sum(n * t for _, n, t in filas) / total,
        ("sin_disponibles_pct", "flota", "porcentaje"): 100 * sum(t for _, n, t in filas if n == 0) / total,
    }
    for estado in ("Normal", "Alerta", "Crítico"):
        valores["tiempo_estado_pct", estado, "porcentaje"] = 100 * sum(
            t for b, n, t in filas if politica.clasificar(b, n) == estado) / total
    return valores
