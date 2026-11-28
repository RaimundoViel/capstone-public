"""Valida solo los CSV/JSON consolidados; biblioteca estándar, sin Excel/notebooks."""
import csv
from hashlib import sha256
import json
import math
from pathlib import Path


def exigir(condicion, mensaje):
    if not condicion:
        raise ValueError(mensaje)


def numero(valor):
    n = float(valor)
    exigir(math.isfinite(n), f"Valor no finito: {valor!r}")
    return n


def validar(carpeta=None):
    carpeta = Path(carpeta) if carpeta else Path(__file__).resolve().parent
    tablas = {}
    def leer(nombre, columnas, clave, cantidad):
        with (carpeta / nombre).open(encoding="utf-8", newline="") as f:
            lector = csv.DictReader(f)
            exigir(lector.fieldnames == columnas.split(","), f"{nombre}: columnas inesperadas")
            filas = list(lector)
        exigir(len(filas) == cantidad, f"{nombre}: se esperaban {cantidad} filas")
        exigir(all(None not in f and all(v is not None for v in f.values()) for f in filas),
                f"{nombre}: filas mal formadas")
        claves = [tuple(f[c] for c in clave.split(",")) for f in filas]
        exigir(len(set(claves)) == cantidad, f"{nombre}: claves duplicadas")
        tablas[nombre] = filas
        return filas

    z = leer("zonas.csv","zona_id,fila,columna,x_min_km,x_max_km,y_min_km,y_max_km,centroide_x_km,centroide_y_km,macrozona_id","zona_id",81)
    m = leer("macrozonas.csv","macrozona_id,fila,columna,x_min_km,x_max_km,y_min_km,y_max_km","macrozona_id",9)
    b = leer("bases.csv","base_id,x_km,y_km,macrozona_id,capacidad_inicial","base_id",65)
    h = leer("hospitales.csv","hospital_id,x_km,y_km,macrozona_id","hospital_id",10)
    c = leer("congestion.csv","zona_id,bloque_id,factor","zona_id,bloque_id",405)
    p = leer("prioridades.csv","prioridad_id,rango,objetivo_respuesta_min,tipo_destino,multiplicador_velocidad,probabilidad","prioridad_id",5)
    bloques = leer("bloques.csv","bloque_id,inicio_min,fin_min,lambda_poisson","bloque_id",5)
    pz = leer("probabilidades_zona.csv","zona_id,probabilidad,conteo_fuente_60_dias","zona_id",81)
    e = leer("tiempo_escena.csv","prioridad_id,familia,a,s,df,loc,scale,n_ajuste","prioridad_id",5)
    t = leer("tiempo_entrega.csv","prioridad_id,macrozona_destino_id,familia,a,s,df,loc,scale,n_ajuste","prioridad_id,macrozona_destino_id",42)
    observada = leer("configuracion_observada.csv","base_id,ambulancias","base_id",25)
    zonas = {f["zona_id"] for f in z}
    macros = {f["macrozona_id"]: f for f in m}
    prioridades = {f["prioridad_id"] for f in p}
    exigir(zonas == {f"Z{i:03d}" for i in range(1,82)}, "IDs zonales incorrectos")
    exigir({f["base_id"] for f in b} == {f"B{i:02d}" for i in range(1,66)}, "IDs de bases incorrectos")
    exigir({f["hospital_id"] for f in h} == {f"H{i:02d}" for i in range(1,11)}, "IDs de hospitales incorrectos")
    for registros, lado in ((z,9),(m,3)):
        exigir({(int(f["fila"]), int(f["columna"])) for f in registros}
                == {(i,j) for i in range(lado) for j in range(lado)}, "Grilla incompleta")
        for f in registros:
            for eje in ("x","y"):
                lo, hi = numero(f[eje+"_min_km"]), numero(f[eje+"_max_km"])
                exigir(0 <= lo < hi <= 35, "Rectángulo fuera de ciudad")
                if registros is z:
                    exigir(math.isclose(numero(f["centroide_"+eje+"_km"]), (lo+hi)/2, abs_tol=1e-12),
                            "Centroide incompatible")
        # Cobertura sin huecos, usando las fronteras de cada fila y columna.
        for eje, grupo, orden in (("x","fila","columna"), ("y","columna","fila")):
            for g in range(lado):
                linea = sorted((f for f in registros if int(f[grupo]) == g), key=lambda f:int(f[orden]))
                extremos = [numero(linea[0][eje+"_min_km"]), numero(linea[-1][eje+"_max_km"])]
                exigir(extremos == [0,35], "Cobertura territorial incompleta")
                for a,d in zip(linea,linea[1:]):
                    exigir(math.isclose(numero(a[eje+"_max_km"]),numero(d[eje+"_min_km"]),abs_tol=1e-12),
                            "Hueco o superposición territorial")
    for f in z+b+h:
        exigir(f["macrozona_id"] in macros, "Macrozona inexistente")
        macro = macros[f["macrozona_id"]]
        for eje in ("x","y"):
            valores = ([numero(f[eje+"_min_km"]),numero(f[eje+"_max_km"])] if f in z
                       else [numero(f[eje+"_km"])])
            exigir(all(numero(macro[eje+"_min_km"])-1e-12 <= v <= numero(macro[eje+"_max_km"])+1e-12 for v in valores),
                    "Geometría fuera de macrozona asignada")
    exigir({(f["zona_id"], f["bloque_id"]) for f in c}
            == {(zz,str(bb)) for zz in zonas for bb in range(1,6)}, "Congestión sin cobertura exacta")
    exigir(all(numero(f["factor"]) > 0 for f in c), "Congestión no positiva")
    esperado = [(1,0,180),(2,180,420),(3,420,660),(4,660,900),(5,900,1080)]
    exigir([(int(f["bloque_id"]),numero(f["inicio_min"]),numero(f["fin_min"])) for f in bloques] == esperado,
            "Bloques incompatibles con etapa 0")
    exigir(all(numero(f["lambda_poisson"]) > 0 for f in bloques), "Poisson no positivo")
    exigir({f["zona_id"] for f in pz} == zonas, "Probabilidades sin cobertura zonal")
    for f in pz+p:
        exigir(0 <= numero(f["probabilidad"]) <= 1, "Probabilidad inválida")
    suma_z = math.fsum(numero(f["probabilidad"]) for f in pz)
    suma_p = math.fsum(numero(f["probabilidad"]) for f in p)
    exigir(abs(suma_z-1) < 1e-12, "Probabilidades zonales no suman uno")
    exigir(abs(suma_p-1) <= 1.1e-9, "Probabilidades clínicas exceden redondeo aprobado")
    exigir(sum(int(f["conteo_fuente_60_dias"]) for f in pz)==90246, "Conteos fuente zonales incorrectos")
    for f in pz:
        exigir(int(f["conteo_fuente_60_dias"]) > 0 and
                numero(f["probabilidad"]) == int(f["conteo_fuente_60_dias"])/90246,
                "Probabilidad difiere de frecuencia final aprobada")
    exigir({int(f["rango"]) for f in p} == set(range(1,6)), "Rangos incorrectos")
    for f in p:
        exigir(f["prioridad_id"].startswith("P"+f["rango"]+"_"), "Rango incompatible con código")
        exigir(f["tipo_destino"] == ("hospital" if int(f["rango"])<=3 else "base"), "Destino incorrecto")
        exigir(numero(f["objetivo_respuesta_min"]) > 0 and numero(f["multiplicador_velocidad"]) > 0,
                "Objetivo o multiplicador inválido")
    exigir({f["prioridad_id"] for f in e} == prioridades, "Escena incompleta")
    cobertura = {(f["prioridad_id"], d["macrozona_id"]) for f in p
                 for d in (h if f["tipo_destino"]=="hospital" else b)}
    exigir({(f["prioridad_id"],f["macrozona_destino_id"]) for f in t} == cobertura,
            "Entrega no cubre exactamente los destinos admisibles")
    requeridos = {"norm":set(), "rayleigh":set(), "gamma":{"a"}, "lognorm":{"s"}, "chi2":{"df"}}
    for f in e+t:
        exigir(f["familia"] in requeridos, "Familia no autorizada")
        exigir({k for k in ("a","s","df") if f[k] != ""} == requeridos[f["familia"]],
                "Formas faltantes o sobrantes")
        numero(f["loc"])  # Desplazamientos negativos son válidos.
        exigir(numero(f["scale"]) > 0, "Escala no positiva")
        for k in requeridos[f["familia"]]:
            exigir(numero(f[k]) > 0, "Forma no positiva")
        exigir(int(f["n_ajuste"]) > 0, "Tamaño de ajuste inválido")
    exigir(sum(int(f["n_ajuste"]) for f in e)==90167 and
            sum(int(f["n_ajuste"]) for f in t)==90167, "Muestra de duraciones incorrecta")
    constantes = json.loads((carpeta/"constantes.json").read_text(encoding="utf-8"))
    exigir(constantes == dict(flota_total=140,minimo_ambulancias_base_activa=4,
        velocidad_base_kmh=50,velocidad_minima_kmh=22,velocidad_maxima_kmh=80,multiplicador_retorno=1),
        "Constantes distintas de etapa 0")
    capacidades = {f["base_id"]:int(f["capacidad_inicial"]) for f in b}
    exigir(all(n>=4 for n in capacidades.values()), "Capacidad inválida")
    for f in observada:
        exigir(f["base_id"] in capacidades and 4 <= int(f["ambulancias"]) <= capacidades[f["base_id"]],
                "Asignación observada inválida")
    exigir(sum(int(f["ambulancias"]) for f in observada)==140, "Flota observada incorrecta")
    manifiesto = json.loads((carpeta/"procedencia.json").read_text(encoding="utf-8"))
    exigir(set(manifiesto["archivos_sha256"]) == set(tablas)|{"constantes.json"}, "Manifiesto incompleto")
    for nombre, huella in manifiesto["archivos_sha256"].items():
        exigir(sha256((carpeta/nombre).read_bytes()).hexdigest()==huella,
                f"{nombre}: cambió respecto de la exportación documentada")
    return {"estado":"OK","filas":{k:len(v) for k,v in tablas.items()},
            "suma_probabilidades_zona":suma_z,"suma_probabilidades_prioridad":suma_p,
            "cobertura_entrega":len(cobertura),"huellas_exportacion":"OK"}


if __name__ == "__main__":
    print(json.dumps(validar(), ensure_ascii=False, indent=2))
