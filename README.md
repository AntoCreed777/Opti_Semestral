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
    from src.solvers.gurobi import solve

    config = load_config(Path("configs/default.toml"))
    graph = load_graph_from_file(Path("data/mi_instancia.stp"))
    result = solve(graph, config)
    print("Estado:", result.status)
    if result.has_solution:
        print("Objetivo:", result.objective)
        print("Aristas:", result.selected_edges)
    result.save_json(Path("results/solucion.json"))

solve devuelve un SolveResult después de cerrar el modelo y su entorno.
Cada llamada escribe un log independiente en el directorio del TOML.
Los errores recuperables devuelven status="error", con mensaje y traceback
en el log cuando se puede escribir. Una interrupción explícita del usuario
se propaga.

## Resultados

SolveResult conserva estado normalizado y código original, objetivo, mejor
cota, gap relativo, aristas, tiempos y ruta del log. mip_gap_percent convierte
el gap a porcentaje. Los valores ausentes o no finitos quedan en None;
sin incumbent no se consultan los valores de las variables.
Una selección vacía es distinta de no tener solución.

Los estados principales son optimal, infeasible, infeasible_or_unbounded,
unbounded, time_limit e interrupted. Otras terminaciones se identifican como
stopped y conservan su código original en native_status.
build_time_seconds incluye preparación y restricciones adicionales;
solve_time_seconds corresponde al Runtime informado por Gurobi.

save_json crea un temporal en el directorio de destino y solo reemplaza el
archivo tras escribirlo completo. Si se reutiliza la misma ruta, se actualiza
su contenido; para conservar varias ejecuciones se deben usar rutas distintas.
Los errores de guardado se propagan y el resultado sigue disponible en memoria.

## Agregar restricciones a una resolución

La función customize se ejecuta después de construir la base y antes de
optimizar. Recibe un GurobiContext con model, x, f, data y log_file.
Ejemplo para prohibir la arista entre los nodos 1 y 2, si existe en la entrada:

    from src.model_data import canonical_edge
    from src.solvers.gurobi import GurobiContext, solve

    def forbid_edge(context: GurobiContext) -> None:
        edge = canonical_edge(1, 2)
        context.model.addConstr(context.x[edge] == 0, name="forbidden_edge")

    result = solve(graph, config, customize=forbid_edge)

x usa aristas canónicas (menor nodo, mayor nodo); f usa
(origen, destino, terminal destino). Las expresiones usan la API de Gurobi.
Cada llamada crea un modelo independiente: las modificaciones no se conservan
en la siguiente resolución. Los objetos nativos del contexto dejan de ser
válidos al cerrar el modelo.

Para acceder directamente al modelo nativo se mantienen build_model y
solve_model, usados con with; ambos admiten customize. build_model construye
sin resolver y solve_model también optimiza. Estas interfaces propagan sus
errores y liberan los recursos al salir del bloque.

CPLEX todavía no está implementado.

## Verificación local

    uv run --extra gurobi python -m unittest discover -s tests -v

Las pruebas usan datos mínimos internos. Las de Gurobi se omiten si su SDK
no está instalado; los errores de licencia hacen fallar esas pruebas.
