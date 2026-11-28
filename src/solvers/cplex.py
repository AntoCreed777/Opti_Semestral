"""Construcción y resolución del modelo base con DOcplex y CPLEX local."""

from __future__ import annotations

import math
import traceback
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from time import perf_counter
from typing import TYPE_CHECKING
from uuid import uuid4

from src.config import SolveConfig
from src.graph import Graph
from src.model_data import Edge, ModelData, canonical_edge, prepare_model_data
from src.solvers.result import SolveResult, SolveStatus

if TYPE_CHECKING:
    from docplex.mp.dvar import Var  # type: ignore[import-untyped]
    from docplex.mp.model import Model  # type: ignore[import-untyped]


@dataclass(frozen=True)
class CplexContext:
    """Acceso a una construcción viva; usar únicamente dentro de su contexto."""

    model: Model
    x: dict[Edge, Var]
    f: dict[tuple[int, int, int], Var]
    data: ModelData
    log_file: Path


type ModelExtension = Callable[[CplexContext], None]


@contextmanager
def _build_model(
    data: ModelData,
    config: SolveConfig,
    log_file: Path,
    customize: ModelExtension | None,
) -> Iterator[CplexContext]:
    try:
        import_module("cplex")
        from docplex.mp.model import Model
    except ImportError as exc:
        raise RuntimeError(
            "No se pudo cargar DOcplex o el motor CPLEX. Ejecuta: uv sync --extra cplex"
        ) from exc

    config.log_directory.mkdir(parents=True, exist_ok=True)
    with (
        log_file.open("w", encoding="utf-8") as stream,
        Model(
            "steiner_multicommodity",
            log_output=stream,
            checker="full",
            cts_by_name=True,
        ) as model,
    ):
        model.parameters.timelimit = config.time_limit_seconds
        model.parameters.mip.tolerances.mipgap = config.mip_gap
        model.parameters.threads = config.threads
        model.parameters.randomseed = config.seed

        x = model.binary_var_dict(data.edges, name="x")
        f = model.continuous_var_dict(
            ((i, j, t) for i, j in data.arcs for t in data.commodities),
            lb=0,
            name="f",
        )
        model.minimize(model.sum(data.costs[e] * x[e] for e in data.edges))
        for t in data.commodities:
            for i in data.nodes:
                model.add_constraint(
                    model.sum(f[u, v, t] for u, v in data.incoming[i])
                    - model.sum(f[u, v, t] for u, v in data.outgoing[i])
                    == data.balance(i, t),
                    ctname=f"flow[{i},{t}]",
                )
            for i, j in data.arcs:
                model.add_constraint(
                    f[i, j, t] <= x[canonical_edge(i, j)],
                    ctname=f"link[{i},{j},{t}]",
                )
        for i in data.nodes:
            model.add_constraint(
                model.sum(x[e] for e in data.incident_edges[i])
                <= data.maximum_degrees[i],
                ctname=f"degree[{i}]",
            )
        built = CplexContext(model, x, f, data, log_file)
        if customize is not None:
            customize(built)
        yield built


@contextmanager
def build_model(
    graph: Graph,
    config: SolveConfig | None = None,
    *,
    customize: ModelExtension | None = None,
) -> Iterator[Model]:
    """Construye sin resolver; libera el modelo y el log al salir del with.

    customize recibe el modelo, variables e índices después de construir la
    base. Las modificaciones solo afectan esta llamada. Los errores se propagan.
    """
    config = config if config is not None else SolveConfig()
    data = prepare_model_data(graph, root=config.root)
    log_file = config.log_directory / f"cplex_{uuid4().hex}.log"
    with _build_model(data, config, log_file, customize) as built:
        yield built.model


@contextmanager
def solve_model(
    graph: Graph,
    config: SolveConfig | None = None,
    *,
    customize: ModelExtension | None = None,
) -> Iterator[Model]:
    """Construye y resuelve; el modelo nativo vive hasta salir del with.

    Consultar model.solution requiere comprobar que no sea None. El estado de
    terminación está en model.solve_details, incluso si no hay incumbent.
    Para obtener un resultado fuera del contexto se puede usar solve.
    """
    with build_model(graph, config, customize=customize) as model:
        model.solve()
        yield model


def _finite(value: float | None, infinity: float) -> float | None:
    """Representa métricas ausentes, NaN o centinelas de infinito con None."""
    if value is None:
        return None
    value = float(value)
    return value if math.isfinite(value) and abs(value) < infinity else None


def _result(built: CplexContext, build_seconds: float) -> SolveResult:
    model = built.model
    details = model.solve_details
    codes = model.get_cplex().solution.status
    statuses: dict[int, SolveStatus] = {
        codes.optimal: "optimal",
        codes.MIP_optimal: "optimal",
        codes.optimal_tolerance: "optimal",
        codes.infeasible: "infeasible",
        codes.MIP_infeasible: "infeasible",
        codes.infeasible_or_unbounded: "infeasible_or_unbounded",
        codes.MIP_infeasible_or_unbounded: "infeasible_or_unbounded",
        codes.unbounded: "unbounded",
        codes.MIP_unbounded: "unbounded",
        codes.abort_time_limit: "time_limit",
        codes.MIP_time_limit_feasible: "time_limit",
        codes.MIP_time_limit_infeasible: "time_limit",
        codes.abort_user: "interrupted",
        codes.MIP_abort_feasible: "interrupted",
        codes.MIP_abort_infeasible: "interrupted",
    }
    infinity = model.infinity
    # DOcplex también puede comunicar errores del motor mediante SolveDetails.
    status: SolveStatus = (
        "error"
        if details.status_code >= 1000
        else statuses.get(details.status_code, "stopped")
    )
    solution = model.solution if status != "error" else None
    return SolveResult(
        solver="cplex",
        status=status,
        native_status=details.status_code,
        objective=(
            _finite(solution.objective_value, infinity)
            if solution is not None
            else None
        ),
        best_bound=_finite(details.best_bound, infinity) if status != "error" else None,
        mip_gap=(
            _finite(details.mip_relative_gap, infinity)
            if solution is not None
            else None
        ),
        selected_edges=(
            tuple(
                edge
                for edge, variable in built.x.items()
                if solution.get_value(variable) > 0.5
            )
            if solution is not None
            else None
        ),
        build_time_seconds=build_seconds,
        solve_time_seconds=_finite(details.time, infinity),
        log_file=built.log_file,
        message=details.status,
    )


def solve(
    graph: Graph,
    config: SolveConfig | None = None,
    *,
    customize: ModelExtension | None = None,
) -> SolveResult:
    """Resuelve y devuelve SolveResult después de liberar los recursos.

    Los errores recuperables se registran con su traceback cuando es posible.
    KeyboardInterrupt y SystemExit se propagan. El tiempo de construcción
    incluye preparación y personalización; el de resolución es SolveDetails.time.
    """
    config = config if config is not None else SolveConfig()
    log_file = config.log_directory / f"cplex_{uuid4().hex}.log"
    started = perf_counter()
    build_seconds = None
    try:
        data = prepare_model_data(graph, root=config.root)
        with _build_model(data, config, log_file, customize) as built:
            build_seconds = perf_counter() - started
            built.model.solve()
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
            solver="cplex",
            status="error",
            build_time_seconds=(
                build_seconds if build_seconds is not None else perf_counter() - started
            ),
            log_file=log_file if log_file.is_file() else None,
            message=message,
        )
