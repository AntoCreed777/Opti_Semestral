"""Construcción y resolución del modelo base con Gurobi."""

from __future__ import annotations

import math
import traceback
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import TYPE_CHECKING
from uuid import uuid4

from src.config import SolveConfig
from src.graph import Graph
from src.model_data import Edge, ModelData, canonical_edge, prepare_model_data
from src.solvers.result import SolveResult, SolveStatus

if TYPE_CHECKING:
    import gurobipy as gp


@dataclass(frozen=True)
class GurobiContext:
    """Acceso a una construcción viva; usar únicamente dentro de su contexto."""

    model: gp.Model
    x: gp.tupledict[Edge, gp.Var]
    f: gp.tupledict[tuple[int, int, int], gp.Var]
    data: ModelData
    log_file: Path


type ModelExtension = Callable[[GurobiContext], None]


@contextmanager
def _build_model(
    data: ModelData,
    config: SolveConfig,
    log_file: Path,
    customize: ModelExtension | None,
) -> Iterator[GurobiContext]:
    try:
        import gurobipy as gp
    except ImportError as exc:
        raise RuntimeError(
            "No se pudo importar gurobipy. Ejecuta: uv sync --extra gurobi"
        ) from exc

    config.log_directory.mkdir(parents=True, exist_ok=True)
    with gp.Env(empty=True) as env:
        env.setParam("LogToConsole", 0)
        env.setParam("LogFile", str(log_file))
        env.start()
        with gp.Model("steiner_multicommodity", env=env) as model:
            model.Params.TimeLimit = config.time_limit_seconds
            model.Params.MIPGap = config.mip_gap
            model.Params.Threads = config.threads
            model.Params.Seed = config.seed

            x = model.addVars(data.edges, vtype=gp.GRB.BINARY, name="x")
            f = model.addVars(
                ((i, j, t) for i, j in data.arcs for t in data.commodities),
                lb=0.0,
                vtype=gp.GRB.CONTINUOUS,
                name="f",
            )
            model.setObjective(
                gp.quicksum(data.costs[e] * x[e] for e in data.edges),
                gp.GRB.MINIMIZE,
            )
            for t in data.commodities:
                for i in data.nodes:
                    model.addConstr(
                        gp.quicksum(f[u, v, t] for u, v in data.incoming[i])
                        - gp.quicksum(f[u, v, t] for u, v in data.outgoing[i])
                        == data.balance(i, t),
                        name=f"flow[{i},{t}]",
                    )
                for i, j in data.arcs:
                    model.addConstr(
                        f[i, j, t] <= x[canonical_edge(i, j)],
                        name=f"link[{i},{j},{t}]",
                    )
            for i in data.nodes:
                model.addConstr(
                    gp.quicksum(x[e] for e in data.incident_edges[i])
                    <= data.maximum_degrees[i],
                    name=f"degree[{i}]",
                )
            model.update()
            built = GurobiContext(model, x, f, data, log_file)
            if customize is not None:
                customize(built)
                model.update()
            yield built


@contextmanager
def build_model(
    graph: Graph,
    config: SolveConfig | None = None,
    *,
    customize: ModelExtension | None = None,
) -> Iterator[gp.Model]:
    """Construye sin resolver; libera modelo y entorno al salir del with.

    customize recibe modelo, variables e índices después de construir la base.
    Las modificaciones solo afectan esta llamada. Los errores se propagan.
    """
    config = config if config is not None else SolveConfig()
    data = prepare_model_data(graph, root=config.root)
    log_file = config.log_directory / f"gurobi_{uuid4().hex}.log"
    with _build_model(data, config, log_file, customize) as built:
        yield built.model


@contextmanager
def solve_model(
    graph: Graph,
    config: SolveConfig | None = None,
    *,
    customize: ModelExtension | None = None,
) -> Iterator[gp.Model]:
    """Construye y resuelve; entrega el modelo nativo hasta salir del with.

    El estado puede ser óptimo, infactible o una terminación por límite.
    Consultar atributos de solución requiere comprobar primero SolCount.
    Para obtener un resultado fuera del contexto se puede usar solve.
    """
    with build_model(graph, config, customize=customize) as model:
        model.optimize()
        yield model


def _metric(model: gp.Model, name: str) -> float | None:
    """Consulta atributos opcionales sin publicar infinitos como métricas."""
    import gurobipy as gp

    try:
        value = float(model.getAttr(name))
    except AttributeError, gp.GurobiError:
        return None
    return value if math.isfinite(value) and abs(value) < gp.GRB.INFINITY else None


def _result(built: GurobiContext, build_seconds: float) -> SolveResult:
    import gurobipy as gp

    model = built.model
    statuses: dict[int, SolveStatus] = {
        gp.GRB.OPTIMAL: "optimal",
        gp.GRB.INFEASIBLE: "infeasible",
        gp.GRB.INF_OR_UNBD: "infeasible_or_unbounded",
        gp.GRB.UNBOUNDED: "unbounded",
        gp.GRB.TIME_LIMIT: "time_limit",
        gp.GRB.INTERRUPTED: "interrupted",
    }
    has_solution = model.SolCount > 0
    return SolveResult(
        solver="gurobi",
        status=statuses.get(model.Status, "stopped"),
        native_status=model.Status,
        objective=_metric(model, "ObjVal") if has_solution else None,
        best_bound=_metric(model, "ObjBound"),
        mip_gap=_metric(model, "MIPGap") if has_solution else None,
        selected_edges=(
            tuple(edge for edge, variable in built.x.items() if variable.X > 0.5)
            if has_solution
            else None
        ),
        build_time_seconds=build_seconds,
        solve_time_seconds=_metric(model, "Runtime"),
        log_file=built.log_file,
    )


def solve(
    graph: Graph,
    config: SolveConfig | None = None,
    *,
    customize: ModelExtension | None = None,
) -> SolveResult:
    """Resuelve y cierra recursos antes de devolver un resultado independiente.

    Los errores recuperables se devuelven como status="error" y se registran
    con su traceback cuando es posible. KeyboardInterrupt y SystemExit se
    propagan. build_time_seconds incluye preparación y personalización;
    solve_time_seconds es Runtime del solver, si está disponible.
    """
    config = config if config is not None else SolveConfig()
    log_file = config.log_directory / f"gurobi_{uuid4().hex}.log"
    started = perf_counter()
    build_seconds = None
    try:
        data = prepare_model_data(graph, root=config.root)
        with _build_model(data, config, log_file, customize) as built:
            build_seconds = perf_counter() - started
            built.model.optimize()
            return _result(built, build_seconds)
    except Exception as exc:  # noqa: BLE001 - Frontera pública; conserva el traceback.
        message = f"{type(exc).__name__}: {exc}"
        try:
            config.log_directory.mkdir(parents=True, exist_ok=True)
            with log_file.open("a", encoding="utf-8") as stream:
                traceback.print_exc(file=stream)
        except OSError as log_error:
            message += f"; no se pudo guardar el log: {log_error}"
        return SolveResult(
            solver="gurobi",
            status="error",
            build_time_seconds=(
                build_seconds if build_seconds is not None else perf_counter() - started
            ),
            log_file=log_file if log_file.is_file() else None,
            message=message,
        )
