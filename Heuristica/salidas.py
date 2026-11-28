"""Salidas por corrida; no altera decisiones de búsqueda ni la función de nota."""
import csv
import json
import platform
import time
from dataclasses import asdict
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

from Heuristica.conector_simulador import ESCENARIO_HEURISTICA, version_motor
from Simulador.etapa_4 import CalculadorViajes
from Simulador.etapa_10.estadisticas import estimar
from Simulador.etapa_10.experimento import ARCHIVOS_PARAMETROS, huellas_codigo
from Simulador.etapa_10.diagnostico import filas_disponibilidad


def escribir_json(ruta, contenido):
    temporal = ruta.with_suffix(".tmp")
    temporal.write_text(json.dumps(contenido, ensure_ascii=False, indent=2,
                                    allow_nan=False), encoding="utf-8")
    temporal.replace(ruta)


def escribir_csv(ruta, columnas, filas):
    with ruta.open("w", encoding="utf-8-sig", newline="") as archivo:
        escritor = csv.writer(archivo)
        escritor.writerow(columnas)
        escritor.writerows(filas)


class RegistroBusqueda:
    """Persistencia incremental; no sortea números ni cambia la evaluación del SA."""

    columnas = ["evento", "iteracion", "evaluados", "temperatura", "nota_anterior",
                "nota_candidata", "nota_actual", "mejor_nota", "delta",
                "probabilidad_aceptacion", "aceptada", "movimiento", "origen_propuesta",
                "id_candidata", "sin_mejora", "segundos", "segundos_iteracion",
                "segundos_sa_total", "configuraciones_evaluadas", "llamadas_evaluador",
                "replicas_ejecutadas", "aceptados", "tasa_aceptacion", "motivo_detencion"]
    columnas = columnas + ["id_origen_propuesta", "detalle_propuesta"]

    def __init__(self, h, datos, carpeta, meta):
        self.h, self.datos, self.carpeta, self.meta = h, datos, carpeta, meta
        self.fase = "busqueda"
        self.vistas = set()
        self.traza = self.replicas = self.configuraciones = None
        self.diagnosticos = None

    def __enter__(self):
        try:
            self.traza = (self.carpeta / "traza_sa.csv").open("w", encoding="utf-8-sig", newline="")
            self.writer = csv.DictWriter(self.traza, fieldnames=self.columnas, extrasaction="ignore")
            self.writer.writeheader()
            self.traza.flush()
            self.replicas = (self.carpeta / "evaluaciones_por_replica.csv").open("w", encoding="utf-8-sig", newline="")
            self.writer_replicas = None  # El primer resultado define todos los KPI disponibles.
            self.configuraciones = (self.carpeta / "configuraciones_evaluadas.jsonl").open("w", encoding="utf-8")
            if self.h.usa_vecindad_simulada():
                self.diagnosticos = (self.carpeta / "diagnosticos_vecindad.jsonl").open("w", encoding="utf-8")
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *args):
        for archivo in (self.traza, self.replicas, self.configuraciones, self.diagnosticos):
            if archivo is not None:
                archivo.close()

    def identificar(self, amb):
        distribucion = self.h.vector_a_solucion(amb, self.datos)
        contenido = json.dumps(distribucion, sort_keys=True, separators=(",", ":"))
        identificador = sha256(contenido.encode("utf-8")).hexdigest()
        if identificador not in self.vistas:
            self.configuraciones.write(json.dumps({"id_configuracion": identificador,
                                                   "distribucion": distribucion}) + "\n")
            self.configuraciones.flush()
            self.vistas.add(identificador)
        return identificador

    def registrar_replica(self, amb, semilla, kpis, segundos):
        if self.writer_replicas is None:
            columnas = ["fase", "id_configuracion", "semilla", "nota_replica", "segundos"] + sorted(kpis)
            self.writer_replicas = csv.DictWriter(self.replicas, fieldnames=columnas)
            self.writer_replicas.writeheader()
        self.writer_replicas.writerow({"fase": self.fase, "id_configuracion": self.identificar(amb),
                                       "semilla": semilla, "nota_replica": self.h.nota_desde_kpis(kpis),
                                       "segundos": segundos, **kpis})
        self.replicas.flush()

    def registrar_diagnostico(self, amb, diagnostico):
        if self.diagnosticos is not None:
            self.diagnosticos.write(json.dumps({"id_configuracion": self.identificar(amb),
                                                **diagnostico}, ensure_ascii=False, allow_nan=False) + "\n")
            self.diagnosticos.flush()

    def registrar(self, evento):
        fila = dict(evento)
        if "configuracion_candidata" in fila:
            fila["id_candidata"] = self.identificar(fila.pop("configuracion_candidata"))
        if "configuracion_origen" in fila:
            fila["id_origen_propuesta"] = self.identificar(fila.pop("configuracion_origen"))
        if evento["evento"] == "inicio":
            self.meta["temperatura_efectiva"] = {
                k: evento[k] for k in ("estilo_temperatura", "temperatura", "temperatura_base",
                                      "enfriamiento", "deltas_calibracion")}
            self.meta["id_inicial"] = self.identificar(evento["configuracion_actual"])
            if self.h.PARAMS.get("inicio", "greedy") == "greedy":
                self.meta["id_greedy"] = self.meta["id_inicial"]
            escribir_json(self.carpeta / "temperatura.json", self.meta["temperatura_efectiva"])
            escribir_json(self.carpeta / "configuracion_simulador.json", self.meta)
        self.writer.writerow(fila)
        self.traza.flush()
        if evento["evento"] == "fin":
            self.meta["resumen_busqueda"] = dict(evento)
            escribir_json(self.carpeta / "resumen_busqueda.json", evento)


def iniciar_corrida(h, datos, *, solo_final=False):
    ahora = datetime.now(timezone.utc)
    ahora_local = ahora.astimezone(ZoneInfo("America/Santiago"))
    identificador = ahora_local.strftime("%Y%m%d_%H%M%S_%f") + "_" + uuid4().hex[:8]
    identificador = f"{h.PARAMS.get('temperatura') or 'historica'}_seed_{h.PARAMS['seed']}_{identificador}"
    if h.PARAMS.get("inicio", "greedy") != "greedy" or h.PARAMS.get("vecino_inteligente", "con-proxy") != "con-proxy":
        identificador = f"inicio_{h.PARAMS['inicio']}_vecino_{h.PARAMS['vecino_inteligente']}_{identificador}"
    aumento_demanda_pct = datos.get("aumento_demanda_pct", 0)
    flota = datos["flota"]
    flota_referencia = datos.get("flota_referencia", flota)
    max_bases = h.PARAMS["n_activas"]
    if max_bases != h.MAX_BASES_REFERENCIA:
        identificador = f"max_bases_{h.MAX_BASES_REFERENCIA}_a_{max_bases}_{identificador}"
    if flota != flota_referencia:
        identificador = f"flota_{flota_referencia}_a_{flota}_{identificador}"
    if aumento_demanda_pct:
        identificador = f"demanda_mas_{aumento_demanda_pct}pct_{identificador}"
    raiz = Path(datos["raiz"])
    carpeta = raiz / "Resultados" / f"solucion_{identificador}"
    carpeta.mkdir(parents=True, exist_ok=False)
    if solo_final:
        return carpeta, {}
    entradas = {}
    for nombre in ARCHIVOS_PARAMETROS:
        contenido = (raiz / "Simulador" / "parametros" / nombre).read_bytes()
        entradas[nombre] = {"sha256": sha256(contenido).hexdigest(),
                            "contenido": contenido.decode("utf-8-sig")}
    meta = {
        "formato": 1, "id_corrida": identificador, "estado": "en_curso",
        "inicio_utc": ahora.isoformat(), "PARAMS": dict(h.PARAMS),
        "inicio_local": ahora_local.isoformat(), "zona_horaria": "America/Santiago",
        "CONFIG_NOTA": list(h.CONFIG_NOTA), "MAPEO_KPI": dict(h.MAPEO_KPI),
        "semilla_maestra": datos.get("semilla_maestra", 42),
        "escenario": asdict(datos.get("escenario", ESCENARIO_HEURISTICA)),
        "aumento_demanda_pct": aumento_demanda_pct, "version_motor": version_motor(datos),
        "flota": flota, "flota_referencia": flota_referencia,
        "max_bases": max_bases, "max_bases_referencia": h.MAX_BASES_REFERENCIA,
        "retencion_estrategica": datos.get("retencion_estrategica", False),
        "regla_rutas": CalculadorViajes.regla_rutas,
        "ventana_disponibilidad_min": [0, 1080],
        "python": platform.python_version(),
        "dependencias": {n: version(n) for n in ("numpy", "scipy")},
        "parametros_simulador": entradas,
        "huellas_codigo_simulador": dict(huellas_codigo()),
        "huellas_codigo_heuristica": {
            p.name: sha256(p.read_bytes()).hexdigest()
            for p in sorted((raiz / "Heuristica").glob("*.py"))},
        "proxy": {k: datos[k] for k in ("K", "q", "t_espera", "t_servicio") if k in datos},
        "inicio_sa": h.PARAMS.get("inicio", "greedy"),
        "vecino_inteligente": h.PARAMS.get("vecino_inteligente", "con-proxy"),
        "metodo_ic_resumen": "normal, factor 1.96 (sin cambios)",
        "metodo_ic_detalle": "t de Student, confianza 0.95, omite grupos sin datos",
        "criterio_ganadora": "Menor nota de validacion entre candidatas elite del SA",
        "duraciones_segundos": {},
    }
    escribir_json(carpeta / "configuracion_simulador.json", meta)
    return carpeta, meta


def exportar_detalle(carpeta, sufijo, identificador, solucion, datos, semillas,
                     *, por_replica=True, tiempos_peor10_zonas=None):
    clave = tuple(sorted(solucion.items()))
    replicas = [datos["detalle_validacion"][clave, s] for s in semillas]
    columnas = ["id_configuracion", "escenario", "ambito", "indicador", "grupo", "unidad"]
    escenario = datos.get("escenario", ESCENARIO_HEURISTICA).id
    filas = []
    detalle = []
    for indicador in sorted(replicas[0]):
        valores = [rep[indicador] for rep in replicas]
        estimacion = asdict(estimar(valores))
        filas.append([identificador, escenario, *indicador, *estimacion.values()])
        if por_replica:
            for semilla, valor in zip(semillas, valores):
                detalle.append([identificador, escenario, *indicador, semilla, valor])
    if tiempos_peor10_zonas is not None:
        filas.append([identificador, escenario, "jornada", "t_prom_peor10_zonas",
                      "todos", "minutos", *asdict(estimar(tiempos_peor10_zonas)).values()])
    escribir_csv(carpeta / f"kpis_{sufijo}.csv", columnas + list(estimacion), filas)
    if por_replica:
        escribir_csv(carpeta / f"kpis_por_replica_{sufijo}.csv",
                     columnas + ["replica", "valor"], detalle)


def exportar_replicas_solucion(h, datos, carpeta, ganadora, identificador):
    """Conserva las réplicas ya calculadas, sin llamadas nuevas al simulador."""
    semillas = h.PARAMS["semillas_validacion"]
    replicas = ganadora["replicas"]
    if len(semillas) != len(replicas):
        raise ValueError("El número de réplicas no coincide con las semillas de validación.")
    destino = carpeta / f"resultados_{len(semillas)}_validaciones"
    destino.mkdir(exist_ok=False)
    columnas = sorted(ganadora["prom"])
    notas = [h.nota_desde_kpis(rep) for rep in replicas]
    escribir_csv(destino / "validaciones.csv", ["semilla", "nota"] + columnas,
                 ([semilla, nota] + [rep[k] for k in columnas]
                  for semilla, nota, rep in zip(semillas, notas, replicas, strict=True)))
    escribir_json(destino / "intervalos.json", {
        "id_configuracion": identificador,
        "semillas": list(semillas),
        "confianza": 0.95,
        "nota_final_guardada": ganadora["nota"],
        "nota_por_replica": asdict(estimar(notas)),
        "kpis": {k: asdict(estimar(rep[k] for rep in replicas)) for k in columnas},
        "metodo": "IC individual t de Student; no ajustado por comparaciones múltiples",
        "aclaracion": "El IC describe la media de las notas por réplica. La nota final conserva el criterio de la corrida; aplicar la nota a KPI promediados puede dar un valor distinto.",
    })
    escribir_json(destino / "distribucion_validada.json", h.vector_a_solucion(ganadora["amb"], datos))
    exportar_detalle(destino, "mejor_solucion", identificador,
                     h.vector_a_solucion(ganadora["amb"], datos), datos, semillas)


def exportar_validacion(h, datos, carpeta, meta, caso_base, greedy, elite, *,
                       validacion_150=False, validacion_pareada=False):
    comparar_dos = validacion_150 or validacion_pareada
    if comparar_dos:
        lider = elite[0]
        # La mitad de esta distancia cuenta las unidades que se deben reubicar.
        distinta = max(elite, key=lambda amb: abs(amb - lider).sum())
        elite = [lider, distinta]
    # Una configuración puede ser simultáneamente referencia y candidata del SA.
    candidatos = []
    indices = {}
    origenes = []
    for origen, amb in [("caso_base", caso_base), ("greedy", greedy)] + [("SA", a) for a in elite]:
        if amb is None:
            continue
        clave = tuple(int(n) for n in amb)
        if clave not in indices:
            indices[clave] = len(candidatos)
            candidatos.append(amb)
            origenes.append([])
        roles = origenes[indices[clave]]
        if origen not in roles:
            roles.append(origen)
    etiquetas = [(f"config_{i + 1:03d}", "|".join(roles)) for i, roles in enumerate(origenes)]
    datos["capturar_detalle_validacion"] = True
    try:
        archivo = None if validacion_150 else carpeta / "validacion_simulador.csv"
        filas = h.validar(candidatos, datos, archivo, etiquetas=etiquetas,
                          nota_por_replica=comparar_dos)
    finally:
        datos["capturar_detalle_validacion"] = False
    if comparar_dos:
        por_id = {f["id"]: f for f in filas}
        primera = por_id[indices[tuple(int(n) for n in lider)]]
        alternativa = por_id[indices[tuple(int(n) for n in distinta)]]
        comparacion = estimar([
            a - b for a, b in zip(alternativa["notas"], primera["notas"], strict=True)
        ])
        ganadora = alternativa if comparacion.ic_superior is not None and comparacion.ic_superior < 0 else primera
        if validacion_pareada:
            meta["criterio_ganadora"] = "Primera candidata salvo IC95 pareado alternativa menos primera completamente negativo"
            seleccion = {"primera": etiquetas[primera["id"]][0],
                         "mas_distinta": etiquetas[alternativa["id"]][0],
                         "seleccionada": etiquetas[ganadora["id"]][0],
                         "diferencia_alternativa_menos_primera": asdict(comparacion)}
            meta["seleccion_validacion"] = seleccion
            escribir_json(carpeta / "comparacion_candidatas.json", seleccion)
    else:
        ganadora = next(f for f in filas if "SA" in origenes[f["id"]])
    id_mejor = etiquetas[ganadora["id"]][0]
    print(f"\nCandidata del SA seleccionada: {id_mejor} "
          f"({etiquetas[ganadora['id']][1]}) | nota = {ganadora['nota']:.3f}", flush=True)
    escribir_csv(carpeta / "distribucion_mejor_solucion.csv",
                 ["id_configuracion", "base", "ambulancias", "activa"],
                 ([id_mejor, b, int(n), int(n > 0)] for b, n in zip(datos["ids_bases"], ganadora["amb"])))
    exportar_replicas_solucion(h, datos, carpeta, ganadora, id_mejor)
    if validacion_150:
        exportar_detalle(carpeta, "mejor_solucion", id_mejor,
                         h.vector_a_solucion(ganadora["amb"], datos), datos,
                         h.PARAMS["semillas_validacion"], por_replica=False,
                         tiempos_peor10_zonas=ganadora["tiempos_peor10_zonas"])
        datos.pop("detalle_validacion", None)
        datos.pop("disponibilidad_validacion", None)
        escribir_json(carpeta / "nota_final.json", {"nota_final": ganadora["nota"]})
        return ganadora
    meta["mejor_validacion_sa"] = id_mejor
    meta["configuraciones"] = [
        {"id_configuracion": etiquetas[f["id"]][0], "origen": origenes[f["id"]],
         "ranking": r, "nota_validacion": f["nota"],
         "distribucion": h.vector_a_solucion(f["amb"], datos)}
        for r, f in enumerate(filas, 1)]
    if validacion_pareada:
        columnas_kpi = sorted(filas[0]["prom"])
        escribir_csv(carpeta / "validacion_por_replica.csv",
                     ["id_configuracion", "origen", "semilla", "nota"] + columnas_kpi,
                     ([*etiquetas[f["id"]], semilla, h.nota_desde_kpis(rep)] + [rep[k] for k in columnas_kpi]
                      for f in filas for semilla, rep in zip(h.PARAMS["semillas_validacion"], f["replicas"], strict=True)))
        escribir_json(carpeta / "resumen_validacion.json", [
            {"id_configuracion": etiquetas[f["id"]][0], "origen": etiquetas[f["id"]][1],
             "nota": asdict(estimar(f["notas"])), "distribucion": h.vector_a_solucion(f["amb"], datos)}
            for f in filas])
        escribir_json(carpeta / "nota_final.json", {"nota_final": ganadora["nota"]})
    for sufijo, amb in (("mejor_solucion", ganadora["amb"]), ("caso_base", caso_base), ("greedy", greedy)):
        if amb is None:
            continue
        identificador = etiquetas[indices[tuple(int(n) for n in amb)]][0]
        exportar_detalle(carpeta, sufijo, identificador, h.vector_a_solucion(amb, datos),
                         datos, h.PARAMS["semillas_validacion"])
    exportar_diagnosticos(carpeta, candidatos, etiquetas, datos, h.PARAMS["semillas_validacion"], h)
    desglose = []
    for f in filas:
        for termino in h.CONFIG_NOTA:
            tipo, kpi, peso = termino[:3]
            valor = f["prom"][kpi]
            penalizacion = max(0.0, termino[3] - valor) if tipo == "meta" else None
            aporte = peso * (valor if tipo == "min" else penalizacion)
            desglose.append([etiquetas[f["id"]][0], tipo, kpi, valor, peso,
                             termino[3] if tipo == "meta" else None, penalizacion, aporte])
    escribir_csv(carpeta / "desglose_nota.csv",
                 ["id_configuracion", "tipo", "kpi", "valor_promedio", "peso", "meta",
                  "deficit_meta", "aporte_nota"], desglose)
    datos.pop("detalle_validacion", None)
    datos.pop("disponibilidad_validacion", None)
    return ganadora


def exportar_top_busqueda(h, datos, carpeta, meta, elite):
    """Guarda el top del SA con su nota de búsqueda (sale del caché: no vuelve a simular).

    Escribe un resumen y un CSV por solución con el mismo formato que
    ``Simulador/parametros/configuracion_observada.csv`` (base_id,ambulancias).
    """
    destino = carpeta / "top_busqueda"
    destino.mkdir(exist_ok=True)
    resumen, filas_largas = [], []
    for ranking, amb in enumerate(elite, 1):
        identificador = f"top_{ranking}"
        distribucion = h.vector_a_solucion(amb, datos)
        nota = float(h.evaluar(amb, datos))
        resumen.append({"id": identificador, "ranking": ranking, "nota_busqueda": nota,
                        "n_bases": len(distribucion), "ambulancias": int(sum(distribucion.values())),
                        "distribucion": distribucion})
        escribir_csv(destino / f"{identificador}.csv", ["base_id", "ambulancias"],
                     sorted(distribucion.items()))
        filas_largas.extend([identificador, ranking, nota, b, n] for b, n in sorted(distribucion.items()))
    escribir_csv(destino / "top_busqueda.csv",
                 ["id", "ranking", "nota_busqueda", "base_id", "ambulancias"], filas_largas)
    escribir_json(destino / "top_busqueda.json", {
        "semillas_busqueda": list(h.PARAMS["semillas_busqueda"]),
        "nota": "nota de búsqueda (optimista); validar con semillas nuevas",
        "soluciones": resumen,
    })
    meta["top_busqueda"] = resumen
    for fila in resumen:
        print(f"[top] {fila['id']}: nota búsqueda = {fila['nota_busqueda']:.3f} | "
              f"{fila['n_bases']} bases", flush=True)


def exportar_diagnosticos(carpeta, candidatos, etiquetas, datos, semillas, h):
    """Solo configuraciones validadas. Reutiliza resúmenes; no vuelve a simular."""
    resumen, detalle, distribuciones = [], [], []
    columnas = ["id_configuracion", "origen", "retencion_estrategica", "ambito", "indicador", "grupo", "unidad"]
    for amb, (identificador, origen) in zip(candidatos, etiquetas):
        clave = tuple(sorted(h.vector_a_solucion(amb, datos).items()))
        replicas = [datos["detalle_validacion"][clave, s] for s in semillas]
        prefijo = [identificador, origen, datos.get("retencion_estrategica", False)]
        for indicador in sorted(replicas[0]):
            if indicador[1].startswith("kpi_") or indicador[1] == "llamados":
                continue
            valores = [rep[indicador] for rep in replicas]
            resumen.append([*prefijo, *indicador, *asdict(estimar(valores)).values()])
            detalle.extend([*prefijo, *indicador, s, v] for s, v in zip(semillas, valores))
        for semilla in semillas:
            distribucion = datos.get("disponibilidad_validacion", {}).get((clave, semilla), ())
            for ambito, n, minutos, porcentaje in filas_disponibilidad(distribucion):
                distribuciones.append([*prefijo, semilla, ambito, n, minutos, porcentaje])
    estadisticas = list(asdict(estimar([])))
    escribir_csv(carpeta / "diagnostico_configuraciones.csv", columnas + estadisticas, resumen)
    escribir_csv(carpeta / "diagnostico_por_replica.csv", columnas + ["replica", "valor"], detalle)
    escribir_csv(carpeta / "distribucion_disponibilidad.csv",
                 columnas[:3] + ["replica", "ambito", "disponibles", "minutos", "porcentaje_tiempo"], distribuciones)


def ejecutar_con_salidas(h, *, aumento_demanda_pct=0, flota=None, validacion_150=False,
                        validacion_pareada=False):
    h.configurar_temperatura()  # Fallar antes de generar jornadas si faltan valores del piloto.
    h.configurar_vecindad()
    inicio = time.perf_counter()
    datos = h.preparar(h.cargar_datos(aumento_demanda_pct=aumento_demanda_pct, flota=flota))
    carpeta, meta = iniciar_corrida(h, datos, solo_final=validacion_150)
    print(f"Resultados de esta corrida: {carpeta}", flush=True)
    if validacion_150:
        caso_base = h.cargar_caso_base(
            datos, permitir_exceder_maximo=h.PARAMS["n_activas"] < h.MAX_BASES_REFERENCIA,
        )
        greedy, inicial = preparar_inicio(h, datos, caso_base)
        _, elite = h.simulated_annealing(inicial, datos)
        exportar_validacion(h, datos, carpeta, meta, caso_base, greedy, elite, validacion_150=True)
        return carpeta
    try:
        caso_base = h.cargar_caso_base(
            datos, permitir_exceder_maximo=meta["max_bases"] < meta["max_bases_referencia"],
        )
        meta["caso_base"] = h.vector_a_solucion(caso_base, datos)
        meta["caso_base_cumple_max_bases"] = len(meta["caso_base"]) <= meta["max_bases"]
        escribir_json(carpeta / "configuracion_simulador.json", meta)
        t0 = time.perf_counter()
        greedy, inicial = preparar_inicio(h, datos, caso_base)
        meta["duraciones_segundos"]["preparacion_inicial"] = time.perf_counter() - t0
        meta["duraciones_segundos"]["greedy"] = meta["duraciones_segundos"]["preparacion_inicial"] if greedy is not None else 0.
        t0 = time.perf_counter()
        meta["greedy"] = h.vector_a_solucion(greedy, datos) if greedy is not None else None
        meta["solucion_inicial"] = h.vector_a_solucion(inicial, datos)
        with RegistroBusqueda(h, datos, carpeta, meta) as registro:
            datos["registrar_replica"] = registro.registrar_replica
            datos["registrar_diagnostico_vecindad"] = registro.registrar_diagnostico
            try:
                # El greedy puede haber sido evaluado antes de abrir estos registros.
                if h.usa_vecindad_simulada() and greedy is not None:
                    from Heuristica.vecindad_simulada import diagnostico
                    registro.registrar_diagnostico(greedy, diagnostico(greedy, datos, h.PARAMS, h.CONFIG_NOTA))
                mejor, elite = h.simulated_annealing(inicial, datos, registrador=registro.registrar)
                meta["duraciones_segundos"]["sa"] = time.perf_counter() - t0
                meta["mejor_busqueda"] = {"distribucion": h.vector_a_solucion(mejor, datos),
                                          "nota": h.evaluar(mejor, datos)}
                meta["nota_inicial_busqueda"] = h.evaluar(inicial, datos)
                if greedy is not None:
                    meta["nota_greedy_busqueda"] = meta["nota_inicial_busqueda"]
                exportar_top_busqueda(h, datos, carpeta, meta, elite)
                escribir_json(carpeta / "configuracion_simulador.json", meta)
                if h.PARAMS.get("validacion_final", True):
                    t0 = time.perf_counter()
                    registro.fase = "validacion"
                    exportar_validacion(h, datos, carpeta, meta, caso_base, greedy, elite,
                                        validacion_pareada=validacion_pareada)
                    meta["duraciones_segundos"]["validacion_y_exportacion"] = time.perf_counter() - t0
                else:
                    print(f"\nValidación final omitida (validacion_final=False). "
                          f"Top {len(elite)} del SA guardado en {carpeta / 'top_busqueda'}", flush=True)
            finally:
                datos.pop("registrar_replica", None)
                datos.pop("registrar_diagnostico_vecindad", None)
        meta["estado"] = "completada"
    except BaseException as exc:
        meta["estado"] = "interrumpida" if isinstance(exc, KeyboardInterrupt) else "fallida"
        meta["error"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        meta["fin_utc"] = datetime.now(timezone.utc).isoformat()
        meta["duraciones_segundos"]["total"] = time.perf_counter() - inicio
        meta["replicas_simulador_ejecutadas_total"] = datos.get("replicas_ejecutadas", 0)
        escribir_json(carpeta / "configuracion_simulador.json", meta)
    return carpeta


def preparar_inicio(h, datos, caso_base):
    """Caso base evita construir y validar un greedy no solicitado."""
    if h.PARAMS.get("inicio", "greedy") == "caso-base":
        if not h.factible(caso_base, datos):
            raise ValueError("El caso base no cumple las restricciones del SA; revise flota y maximo de bases.")
        return None, caso_base.copy()
    greedy = h.construir(datos)
    return greedy, greedy
