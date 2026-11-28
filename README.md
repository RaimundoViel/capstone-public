# Capstone

## Preparación

Clona el repositorio y entra en su directorio:
```bash
git clone https://github.com/RaimundoViel/capstone-public.git
cd capstone-public
```

Desde la raíz, crea y activa un entorno virtual. En Linux o WSL:
```bash
python3 -m venv .venv
source .venv/bin/activate
```

En Windows PowerShell:
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Instala las dependencias:
```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Ejecutar

Todos los comandos siguientes se ejecutan desde la raíz, con el entorno virtual
activado.

### Simular una jornada

Ejecuta una réplica del simulador con la configuración del caso base:
```bash
python -B -m Simulador.etapa_10 --replicas 1 --config Heuristica/caso_base.json
```

Esto simula una jornada completa; la salida se crea en una carpeta nueva bajo
`Simulador/etapa_10/output/`. El motor usa retención y rutas HV por defecto.

### Ejecutar la heurística

Ejecuta la búsqueda con retención y su validación final:
```bash
python -u -m Heuristica.heuristica_ambulancias --retencion
```

La heurística puede tardar: por defecto realiza hasta 500 iteraciones y valida
con 100 réplicas. Para omitir la validación final:
```bash
python -u -m Heuristica.heuristica_ambulancias --retencion --sin-validacion
```

Para fijar la semilla de la búsqueda (no las semillas del simulador):
```bash
python -u -m Heuristica.heuristica_ambulancias --retencion --seed 42
```

Cada ejecución guarda sus resultados en una nueva carpeta bajo `Resultados/`.
Consulta las opciones disponibles y la documentación detallada:

```bash
python -m Heuristica.heuristica_ambulancias --help
python -m Simulador.etapa_10 --help
```

- [Documentación del simulador (etapa 10)](Simulador/etapa_10/README.md)
- [Resultados y opciones de la heurística](Heuristica/RESULTADOS.md)

Para salir del entorno virtual:
```bash
deactivate
```

Para actualizar el repositorio:
```bash
git pull
```

