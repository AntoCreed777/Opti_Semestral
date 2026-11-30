# Opti Semestral

Modelo de Steiner con flujo multicommodity y cotas de grado.
Las integraciones Gurobi y CPLEX permiten construir y resolver la formulación de
[Modelo_Matematico.md](docs/Modelo_Matematico.md).

## Instalación

Requiere Python 3.9 a 3.12 (CPLEX 22.1.2.0 no tiene paquetes para 3.13 o superior) y uv. Desde la raíz del repositorio:

    uv sync --extra gurobi

Para CPLEX, que utiliza DOcplex y el motor local:

    uv sync --extra cplex

Para instalar ambos:

    uv sync --extra gurobi --extra cplex

Los solvers son opcionales: cargar grafos o configuración no requiere sus extras.
Resolver requiere una licencia válida para el tamaño del modelo.

## Interfaz común por consola

Desde la raíz del repositorio, con una instancia STP existente:

    uv run --extra gurobi python -m src.main solve "data/mi_instancia.stp" --solver gurobi
    uv run --extra cplex python -m src.main solve "data/mi_instancia.stp" --solver cplex

Se utiliza configs/default.toml del proyecto si no se indica otro archivo.
Para elegir configuración y destino JSON:

    uv run --extra cplex python -m src.main solve "data/mi_instancia.stp" --solver cplex --config "configs/default.toml" --output "results/mi_resultado.json"

La consola muestra estado, disponibilidad de solución, objetivo, cota, gap en
porcentaje, tiempos y ruta del log. Los valores ausentes se muestran como N/D.
La salida JSON reutiliza SolveResult.save_json, incluyendo las aristas.
Sin --output se genera un nombre único en results/ del proyecto. Una ruta
explícita actualiza ese archivo mediante el guardado atómico existente;
no puede coincidir con la instancia ni con el TOML.

Las rutas explícitas de instancia, TOML y salida son relativas al directorio
actual. Las rutas internas del TOML conservan su resolución respecto del TOML.
Los errores de lectura también se guardan como resultados. Si falla el guardado,
el resultado sigue visible en consola y el comando informa el error.

Códigos de salida: 0 para una resolución completada, incluso infactible o
detenida por un límite; 1 para errores de entrada, solver o guardado; 2 para
argumentos inválidos; 130 para interrupción del usuario. El estado matemático
concreto se conserva en el JSON.

Ayuda y estadísticas existentes:

    uv run python -m src.main --help
    uv run python -m src.main solve --help
    uv run python -m src.main stats

Para integrar una resolución desde otro módulo sin depender de la consola:

    from src.runner import solve_instance

    result = solve_instance(
        Path("data/mi_instancia.stp"), "cplex", Path("configs/default.toml")
    )

solve_instance devuelve SolveResult y carga únicamente el solver elegido.
La personalización de restricciones sigue disponible mediante las APIs
de cada integración descritas más abajo.

## Experimentos

scripts/run_experiments.py resuelve cada instancia con cada solver y reúne los
resultados. Con las 3 instancias (archivos .stp distintos):

    uv run --extra gurobi --extra cplex python scripts/run_experiments.py \
        data/instancia_1.stp data/instancia_2.stp data/instancia_3.stp

Sin rutas usa DEFAULT_INSTANCES, que se edita al inicio del script. Equivale a
make experiments INSTANCES="data/instancia_1.stp data/instancia_2.stp data/instancia_3.stp".
Opciones: --solvers gurobi (o cplex) para usar uno solo, --config con otro TOML
y --output-dir para elegir la carpeta; por defecto results/experimentos_<fecha>/.

Cada corrida guarda <instancia>_<solver>.json y al final se escribe summary.csv
con estado, objetivo, cota, gap en porcentaje y tiempos. Una corrida con error
no detiene a las demás. Salida 0 si todas terminaron, 1 si alguna tuvo error o
no se pudo guardar, 2 para argumentos inválidos y 130 si se interrumpe.

## Resolver una instancia STP existente con Gurobi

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

## Resultados compartidos

SolveResult conserva estado normalizado y código original, objetivo, mejor
cota, gap relativo, aristas, tiempos y ruta del log. mip_gap_percent convierte
el gap a porcentaje. Los valores ausentes o no finitos quedan en None;
sin incumbent no se consultan los valores de las variables.
Una selección vacía es distinta de no tener solución.

Los estados principales son optimal, infeasible, infeasible_or_unbounded,
unbounded, time_limit e interrupted. Otras terminaciones se identifican como
stopped y conservan su código original en native_status.
build_time_seconds incluye preparación y restricciones adicionales;
solve_time_seconds corresponde al Runtime informado por Gurobi o al tiempo
de SolveDetails informado por CPLEX. El gap se conserva como lo reporta cada
solver; no se recalcula con una fórmula común.

save_json crea un temporal en el directorio de destino y solo reemplaza el
archivo tras escribirlo completo. Si se reutiliza la misma ruta, se actualiza
su contenido; para conservar varias ejecuciones se deben usar rutas distintas.
Los errores de guardado se propagan y el resultado sigue disponible en memoria.

## Agregar restricciones a una resolución de Gurobi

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

## Resolver una instancia STP existente con CPLEX

Utiliza el mismo TOML: aplica tiempo límite, gap relativo, hilos, semilla,
raíz y directorio de logs. Ejemplo con una instancia STP existente:

    from pathlib import Path
    from src.config import load_config
    from src.load_graph import load_graph_from_file
    from src.solvers.cplex import solve

    config = load_config(Path("configs/default.toml"))
    graph = load_graph_from_file(Path("data/mi_instancia.stp"))
    result = solve(graph, config)
    print("Estado:", result.status)
    if result.has_solution:
        print("Objetivo:", result.objective)
        print("Aristas:", result.selected_edges)
    result.save_json(Path("results/solucion_cplex.json"))

El resultado usa el mismo SolveResult y guardado JSON que Gurobi y permanece
disponible después de cerrar el modelo. La cota y el gap de CPLEX quedan en
None cuando SolveDetails no los proporciona, por ejemplo en un modelo LP
sin variables binarias. Se conserva el código nativo en native_status.
Los fallos recuperables producen status="error" y un traceback en el log
cuando es posible; una interrupción explícita del usuario se propaga.

## Agregar restricciones a una resolución de CPLEX

customize recibe un CplexContext con model, x, f, data y log_file, después de
construir la base y antes de optimizar. Usa las mismas claves de aristas y
flujos que Gurobi, con expresiones nativas de DOcplex. Por ejemplo, si existe
la arista entre los nodos 1 y 2:

    from src.model_data import canonical_edge
    from src.solvers.cplex import CplexContext, solve

    def forbid_edge(context: CplexContext) -> None:
        edge = canonical_edge(1, 2)
        context.model.add_constraint(context.x[edge] == 0, ctname="forbidden_edge")

    result = solve(graph, config, customize=forbid_edge)

Cada llamada crea un modelo independiente. Las modificaciones no afectan
resoluciones posteriores ni cambian la formulación base.
build_model y solve_model siguen disponibles con with y admiten customize.
Estas interfaces nativas propagan sus errores; al salir liberan el modelo
DOcplex y su log, incluso ante excepciones.

## Verificación local

    uv run --extra gurobi --extra cplex python -m unittest discover -s tests -v

Las pruebas usan datos mínimos internos. Las de cada solver se omiten si su
extra no está instalado; los errores de licencia hacen fallar esas pruebas.
