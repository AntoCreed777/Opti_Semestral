"""Entrada común para resolver una instancia STP con el solver elegido."""

from pathlib import Path
from typing import Literal

from src.config import load_config
from src.load_graph import load_graph_from_file
from src.solvers.result import SolveResult

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = PROJECT_ROOT / "configs" / "default.toml"
SOLVER_NAMES = ("gurobi", "cplex")
type SolverName = Literal["gurobi", "cplex"]


def solve_instance(
    instance_path: Path,
    solver: SolverName,
    config_path: Path = DEFAULT_CONFIG,
) -> SolveResult:
    """Carga TOML y STP y delega en una única integración.

    Las rutas explícitas son relativas al directorio actual. El TOML por
    defecto se busca en el proyecto. Los errores de lectura o formato se
    devuelven como resultados; un nombre de solver inválido lanza ValueError.
    """
    if solver not in SOLVER_NAMES:
        raise ValueError(f"Solver desconocido: {solver}. Opciones: gurobi, cplex.")
    instance_path = Path(instance_path)
    config_path = Path(config_path)
    try:
        instance_path = instance_path.resolve()
        config_path = config_path.resolve()
        config = load_config(config_path)
        graph = load_graph_from_file(instance_path)
    except (OSError, ValueError, IndexError) as exc:
        return SolveResult(
            solver=solver,
            status="error",
            message=(
                f"No se pudo preparar {instance_path} con {config_path}: "
                f"{type(exc).__name__}: {exc}"
            ),
        )

    if solver == "gurobi":
        from src.solvers.gurobi import solve as solve_gurobi

        return solve_gurobi(graph, config)
    from src.solvers.cplex import solve as solve_cplex

    return solve_cplex(graph, config)
