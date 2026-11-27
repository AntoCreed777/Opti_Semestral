# Opti Semestral

Modelo de Steiner con flujo multicommodity y cotas de grado.
La integración Gurobi permite construir y resolver la formulación de
[Modelo_Matematico.md](docs/Modelo_Matematico.md).

## Instalación

Requiere Python 3.14 o superior y uv. Desde la raíz del repositorio:

    uv sync --extra gurobi

Gurobi es opcional: cargar grafos o configuración no requiere este extra.
Resolver requiere una licencia válida para el tamaño del modelo.

## Resolver una instancia STP existente

Ejecutar desde la raíz del repositorio, reemplazando la ruta del archivo:

    from pathlib import Path
    from src.config import load_config
    from src.load_graph import load_graph_from_file
    from src.solvers.gurobi import solve_model

    config = load_config(Path("configs/default.toml"))
    graph = load_graph_from_file(Path("data/mi_instancia.stp"))
    with solve_model(graph, config) as model:
        print("Estado Gurobi:", model.Status)
        if model.SolCount > 0:
            print("Objetivo:", model.ObjVal)

build_model(graph, config) ofrece el mismo uso con with y construye sin resolver.
Ambas funciones entregan el modelo nativo únicamente dentro del bloque;
al salir liberan el modelo y su entorno, incluso ante excepciones.
Cada llamada escribe un log independiente en el directorio del TOML.
Los errores de instalación, licencia o resolución se propagan al llamador.

La extracción y exportación de resultados y la API de extensiones quedan
para el siguiente conjunto de cambios. CPLEX todavía no está implementado.

## Verificación local

    uv run --extra gurobi python -m unittest discover -s tests -v

Las pruebas usan datos mínimos internos. Las de Gurobi se omiten si su SDK
no está instalado; los errores de licencia hacen fallar esas pruebas.
