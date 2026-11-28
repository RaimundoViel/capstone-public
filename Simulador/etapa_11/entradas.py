"""Carga íntegra de experimentos guardados; no ejecuta el motor al leer."""
from hashlib import sha256
import json
from pathlib import Path
from dataclasses import asdict
from math import isfinite

from Simulador.etapa_1 import cargar_catalogos, ConfiguracionInicial
from Simulador.etapa_1.configuracion import FLOTA_TOTAL
from Simulador.etapa_9 import RegistroAtencion
from Simulador.etapa_10 import cargar_realizacion


def huella(ruta):
    with Path(ruta).open("rb") as archivo:
        digest = sha256()
        for bloque in iter(lambda: archivo.read(1024 * 1024), b""):
            digest.update(bloque)
    return digest.hexdigest()


def cargar_experimento(carpeta):
    carpeta = Path(carpeta).resolve()
    manifiesto = json.loads((carpeta / "manifiesto.json").read_text(encoding="utf-8"))
    if manifiesto.get("estado") != "ejecutado":
        raise ValueError("Se requiere un experimento ejecutado, no solo preparado.")
    raiz = carpeta / "entradas"
    for nombre, esperado in manifiesto["huellas_parametros"].items():
        ruta = (raiz / "Simulador" / "parametros" / nombre).resolve()
        if not ruta.is_relative_to((raiz / "Simulador" / "parametros").resolve()) or huella(ruta) != esperado:
            raise ValueError(f"Parámetro alterado: {nombre}.")
    catalogos = cargar_catalogos(raiz)
    configuracion = ConfiguracionInicial(
        manifiesto["configuracion"], flota_total=manifiesto.get("flota_total", FLOTA_TOTAL),
    )
    configuracion.validar(catalogos)
    replicas, claves = [], set()
    for entrada in manifiesto["replicas"]:
        archivos = []
        for campo, campo_hash in (("archivo", "sha256"), ("resultado", "sha256_resultado")):
            ruta = (carpeta / entrada[campo]).resolve()
            if not ruta.is_relative_to(carpeta) or huella(ruta) != entrada[campo_hash]:
                raise ValueError(f"Archivo de réplica alterado: {entrada[campo]}.")
            archivos.append(ruta)
        realizacion = cargar_realizacion(archivos[0])
        resultado = json.loads(archivos[1].read_text(encoding="utf-8"))
        definicion = next((e for e in manifiesto["plan"]["escenarios"] if e["id"] == realizacion.escenario.id), None)
        if definicion is not None:
            definicion = {"factor_demanda": 1.0, **definicion}
        definicion_real = asdict(realizacion.escenario)
        definicion_real["bloques_evaluados"] = list(realizacion.escenario.bloques_evaluados)
        if definicion_real != definicion or realizacion.semilla_maestra != manifiesto["plan"]["semilla_maestra"]:
            raise ValueError("La definición del escenario no coincide con el plan.")
        clave = (realizacion.escenario.id, realizacion.numero)
        if (clave in claves or clave != (entrada["escenario"], entrada["replica"])
                or clave != (resultado["escenario"], resultado["replica"])
                or resultado["configuracion"] != manifiesto["configuracion"]
                or dict(realizacion.huellas_parametros) != manifiesto["huellas_parametros"]):
            raise ValueError("Réplica duplicada o incompatible con manifiesto.")
        claves.add(clave)
        registros = tuple(RegistroAtencion(**r) for r in resultado["registros"])
        if not isfinite(resultado["fin_min"]) or resultado["fin_min"] < 1080 or any(r.llegada_escena_min > resultado["fin_min"] for r in registros):
            raise ValueError("Instante de cierre incompatible con la jornada.")
        por_id = {r.atencion_id: r for r in registros}
        if len(por_id) != len(registros) or set(por_id) != {l.id for l in realizacion.llamados}:
            raise ValueError("Resultados y llamados no coinciden.")
        for l in realizacion.llamados:
            r = por_id[l.id]
            if (r.prioridad_id, r.zona_id, r.recepcion_min) != (l.prioridad_id, l.zona_id, l.recepcion_min):
                raise ValueError("Atributos de recepción incompatibles.")
        replicas.append((realizacion, registros, resultado))
    esperadas = {(e["id"], n) for e in manifiesto["plan"]["escenarios"]
                 for n in range(1, manifiesto["plan"]["replicas"] + 1)}
    if claves != esperadas or not replicas:
        raise ValueError("El experimento no contiene todas las réplicas del plan.")
    return catalogos, configuracion, tuple(replicas), manifiesto
