"""Exportación documental: lee fuentes guardadas, sin ejecutar notebooks ni ajustes.
Uso: python consolidar.py RAIZ_REPOSITORIO CARPETA_SALIDA
La carpeta de salida debe ser nueva para no sobrescribir parámetros vigentes.
"""
import ast
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from openpyxl import load_workbook


def exigir(condicion, mensaje):
    if not condicion:
        raise ValueError(mensaje)


def consolidar(raiz, salida):
    fuentes = {}
    def leer(rel):
        p = raiz / rel
        contenido = p.read_bytes()
        fuentes[p.relative_to(raiz).as_posix()] = sha256(contenido).hexdigest()
        return contenido.decode("utf-8-sig")

    def tabla(archivo, hoja):
        p = raiz / "info" / archivo
        fuentes[p.relative_to(raiz).as_posix()] = sha256(p.read_bytes()).hexdigest()
        w = load_workbook(p, data_only=True, read_only=True)
        try:
            filas = list(w[hoja].values)
            return [list(f) for f in filas[5:] if f[0] is not None]
        finally:
            w.close()

    datos = {}
    def guardar(nombre, columnas, filas):
        datos[nombre] = (columnas.split(","), list(filas))

    especificacion = leer("Simulador/etapa 0.md")
    infra = "01_infraestructura.xlsx"
    zonas = tabla(infra, "Zonas")
    bases = tabla(infra, "Bases")
    hospitales = tabla(infra, "Hospitales")
    guardar("zonas.csv", "zona_id,fila,columna,x_min_km,x_max_km,y_min_km,y_max_km,centroide_x_km,centroide_y_km,macrozona_id", zonas)
    guardar("bases.csv", "base_id,x_km,y_km,macrozona_id,capacidad_inicial", bases)
    guardar("hospitales.csv", "hospital_id,x_km,y_km,macrozona_id", hospitales)
    guardar("macrozonas.csv", "macrozona_id,fila,columna,x_min_km,x_max_km,y_min_km,y_max_km", tabla(infra, "Macrozonas"))
    guardar("congestion.csv", "zona_id,bloque_id,factor", (
        [f[0], f[4], f[5]] for f in tabla("03_congestion.xlsx", "Factores")
    ))

    prioridad_rel = next((raiz / "Codigo").glob("VA_Prioridad*/*.csv")).relative_to(raiz)
    recibidos = list(csv.DictReader(leer(prioridad_rel).splitlines(), delimiter=";"))
    prob_prioridad = {f["resultado"]: f["probabilidad"].replace(",", ".")
                      for f in recibidos if f["variable"] == "prioridad"}
    prioridades = tabla("02_operacion.xlsx", "Prioridades")
    guardar("prioridades.csv", "prioridad_id,rango,objetivo_respuesta_min,tipo_destino,multiplicador_velocidad,probabilidad", (
        [f[0], f[2], f[6], f[7], f[8], prob_prioridad[f[0]]] for f in prioridades
    ))
    por_zona = {z[0]: z for z in zonas}
    diferencia_geometria = 0.0
    coordenadas = [f for f in recibidos if f["variable"] in ("x_km", "y_km")]
    exigir(len(coordenadas) == 162, "Faltan intervalos originales de coordenadas.")
    exigir(len({(f["condicion"], f["variable"]) for f in coordenadas}) == 162,
            "Intervalos de coordenadas duplicados.")
    for f in coordenadas:
        exigir(f["distribucion"] == "Uniforme", "Distribución de coordenadas distinta.")
        z = por_zona[f["condicion"].removeprefix("zona=")]
        i = 3 if f["variable"] == "x_km" else 5
        for j, campo in enumerate(("parametro_a", "parametro_b")):
            diferencia_geometria = max(diferencia_geometria,
                                      abs(float(f[campo].replace(",", ".")) - z[i+j]))
    exigir(diferencia_geometria < 5e-9, "Geometría no concordante con CSV estadístico.")

    cantidad_rel = "Codigo/VA_Cantidad y Zona/VA_Cantidad/ajuste_distribucion.ipynb"
    nb = json.loads(leer(cantidad_rel))
    texto = "".join("".join(o.get("data", {}).get("text/plain", []))
                    for o in nb["cells"][21]["outputs"])
    lambdas = re.findall(r"^\d+\s+(\d)\s+Poisson\s+\{'mu': ([\d.]+)\}", texto, re.M)
    exigir(len(lambdas) == 5, "No están los cinco lambdas de precisión completa.")
    lambdas = {int(b): v for b, v in lambdas}
    bloques = []
    for b, inicio, fin, _ in tabla("02_operacion.xlsx", "Bloques"):
        minutos_inicio = inicio.hour * 60 + inicio.minute - 360
        minutos_fin = (fin.hour * 60 + fin.minute or 1440) - 360
        bloques.append([b, minutos_inicio, minutos_fin, lambdas[b]])
    guardar("bloques.csv", "bloque_id,inicio_min,fin_min,lambda_poisson", bloques)

    zona_dir = "Codigo/VA_Cantidad y Zona/VA_zona/"
    nb_zona = json.loads(leer(zona_dir + "ajuste_probabilidad.ipynb"))
    # El anexo conserva los 81 conteos enteros de tabla_probabilidades_final.
    # No se ejecuta generar_anexo.py: se inspecciona su procedencia.
    generador = leer(zona_dir + "generar_anexo.py")
    exigir("fit['tabla_probabilidades_final']" in generador, "Procedencia del anexo cambió.")
    anexo = leer(zona_dir + "anexo_zona.tex")
    pares = re.findall(r"^(Z\d{3}) & (\d+) &", anexo, re.M)
    exigir(len(pares) == 81 and len(dict(pares)) == 81, "Anexo zonal incompleto.")
    conteos = {z: int(n) for z, n in pares}
    exigir(sum(conteos.values()) == 90246, "El anexo no corresponde a 90.246 llamados.")
    # Contrastar todas las filas no truncadas guardadas en el notebook.
    n_contrastados = set()
    for indice in (16, 22):
        for o in nb_zona["cells"][indice].get("outputs", []):
            t = "".join(o.get("data", {}).get("text/plain", []))
            patron = (r"^\d+\s+(Z\d{3})\s+\d+\s+\d+\s+\w+\s+(\d+)\s+"
                      if indice == 16 else
                      r"^\d+\s+\d+\s+(Z\d{3})\s+\w+\s+\d+\s+\d+\s+(\d+)\s+")
            for z, n in re.findall(patron, t, re.M):
                exigir(conteos[z] == int(n), f"Anexo difiere del notebook: {z}.")
                n_contrastados.add(z)
    exigir(len(n_contrastados) >= 20, "No fue posible contrastar salidas zonales.")
    guardar("probabilidades_zona.csv", "zona_id,probabilidad,conteo_fuente_60_dias",
            ([z, n / 90246, n] for z, n in sorted(conteos.items())))

    dur_dir = "Codigo/VA_tiempo en escena y tiempo en base/"
    escena_txt = leer(dur_dir + "Resultados tiempo en escena")
    escena_txt = re.sub(r"np\.float64\(([^()]+)\)", r"\1", escena_txt)
    escenas = []
    for rango, familia, params, n in re.findall(
        r"P(\d) - [^\n]+\s+Mejor distribución: (\w+)\s+Parámetros: (\{[^}]+\})\s+Observaciones: (\d+)",
        escena_txt
    ):
        codigo = next(p[0] for p in prioridades if p[2] == int(rango))
        escenas.append((codigo, familia, ast.literal_eval(params), int(n)))

    entrega_txt = leer(dur_dir + "Resultados tiempo base de entrega")
    entregas = []
    for linea in entrega_txt.splitlines():
        m = re.match(r"^\s*(\w+)\s+(P\d_\w+)\s+(\d+)\s+[\d.]+\s+[\d.]+\s+[\d.]+\s+(\w+)\s+(\{[^}]+\})", linea)
        if m:
            macro, codigo, n, familia, params = m.groups()
            entregas.append((codigo, macro, familia, ast.literal_eval(params), int(n)))
    # Comparación exacta contra cada fila vigente en etapa 0 (no tolerancias).
    def parametros_markdown(t):
        return {k: float(v) for k, v in re.findall(r"(a|s|df|loc|scale)=(-?[\d.]+)", t)}
    escenas_spec = {}
    entregas_spec = {}
    for linea in especificacion.splitlines():
        if not linea.startswith("| P"):
            continue
        c = [v.strip().strip("`") for v in linea.strip("|").split("|")]
        if len(c) == 4 and c[1] in ("gamma", "norm", "lognorm"):
            escenas_spec[c[0]] = (c[1], parametros_markdown(c[2]), int(c[3]))
        if len(c) == 5 and c[3] in ("gamma", "norm", "lognorm", "chi2", "rayleigh"):
            entregas_spec[(c[0], c[1])] = (c[3], parametros_markdown(c[4]), int(c[2]))
    exigir(len(escenas) == 5 and {p: (f, d, n) for p, f, d, n in escenas} == escenas_spec,
            "Escena difiere de etapa 0.")
    exigir(len(entregas) == 42 and {(p,m): (f,d,n) for p,m,f,d,n in entregas} == entregas_spec,
            "Entrega difiere de etapa 0.")
    formas = ("a", "s", "df", "loc", "scale")
    guardar("tiempo_escena.csv", "prioridad_id,familia,a,s,df,loc,scale,n_ajuste",
            ([p, f, *(d.get(k, "") for k in formas), n] for p,f,d,n in escenas))
    guardar("tiempo_entrega.csv", "prioridad_id,macrozona_destino_id,familia,a,s,df,loc,scale,n_ajuste",
            ([p,m,f,*(d.get(k, "") for k in formas),n] for p,m,f,d,n in entregas))
    nb_entrega = json.loads(leer(dur_dir + "analisis_tiempo_base_de_entrega.ipynb"))
    salida_entrega = "".join("".join(o.get("text", o.get("data", {}).get("text/plain", [])))
                            for o in nb_entrega["cells"][25].get("outputs", []))
    for _,_,_,d,_ in entregas:
        exigir(str(d) in salida_entrega, "Un parámetro de entrega no coincide con la salida guardada.")

    flota = tabla("02_operacion.xlsx", "Ambulancias")
    exigir(len({f[0] for f in flota}) == 140, "Flota observada inválida.")
    asignacion = Counter(f[1] for f in flota)
    guardar("configuracion_observada.csv", "base_id,ambulancias",
            sorted(asignacion.items()))
    constantes = {
        "flota_total": 140,
        "minimo_ambulancias_base_activa": 4,
        "velocidad_base_kmh": 50,
        "velocidad_minima_kmh": 22,
        "velocidad_maxima_kmh": 80,
        "multiplicador_retorno": 1,
    }
    # Valores explícitos de etapa 0; contrastar los que existen en Excel.
    original = {f[1]: f[2] for f in tabla("02_operacion.xlsx", "Parámetros")}
    for nombre, valor in (("Flota total",140), ("Presencia mínima por base",4),
                           ("Velocidad base",50), ("Velocidad mínima",22), ("Velocidad máxima",80)):
        exigir(original[nombre] == valor, f"Constante Excel discordante: {nombre}.")
    salida.mkdir(parents=True, exist_ok=False)
    for nombre, (columnas, filas) in datos.items():
        with (salida / nombre).open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(columnas)
            w.writerows(filas)
    (salida / "constantes.json").write_text(json.dumps(constantes, indent=2) + "\n", encoding="utf-8")
    manifiesto = {
        "version_esquema": 1,
        "reglas": "Simulador/etapa 0.md",
        "fuentes_sha256": fuentes,
        "archivos_sha256": {p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(salida.iterdir())},
        "controles_exportacion": {
            "escena_coincide_exactamente_etapa_0": True,
            "entrega_coincide_exactamente_etapa_0": True,
            "filas_zona_contrastadas_con_salida_notebook": len(n_contrastados),
            "diferencia_maxima_geometria_csv_km": diferencia_geometria,
            "estimacion_poisson_dias": 48,
            "muestra_zona_prioridad_dias": 60,
            "reestimaciones_ejecutadas": 0
        }
    }
    (salida / "procedencia.json").write_text(json.dumps(manifiesto, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Exportados {len(datos)} CSV, constantes y procedencia en {salida}.")


if __name__ == "__main__":
    consolidar(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
