"""Construcción y resolución del modelo base con DOcplex y CPLEX local."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from importlib import import_module
from typing import TYPE_CHECKING
from uuid import uuid4

from src.config import SolveConfig
from src.graph import Graph
from src.model_data import canonical_edge, prepare_model_data

if TYPE_CHECKING:
    from docplex.mp.model import Model  # type: ignore[import-untyped]


@contextmanager
def build_model(graph: Graph, config: SolveConfig | None = None) -> Iterator[Model]:
    """Construye sin resolver y libera el modelo al salir del bloque with.

    Los parámetros provienen de SolveConfig y no modifican la formulación.
    Cada construcción escribe un log propio. Los errores se propagan.
    """
    config = config if config is not None else SolveConfig()
    data = prepare_model_data(graph, root=config.root)
    try:
        import_module("cplex")
        from docplex.mp.model import Model
    except ImportError as exc:
        raise RuntimeError(
            "No se pudo cargar DOcplex o el motor CPLEX. Ejecuta: uv sync --extra cplex"
        ) from exc

    config.log_directory.mkdir(parents=True, exist_ok=True)
    log_file = config.log_directory / f"cplex_{uuid4().hex}.log"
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
        yield model


@contextmanager
def solve_model(graph: Graph, config: SolveConfig | None = None) -> Iterator[Model]:
    """Construye y resuelve; el modelo nativo vive hasta salir del with.

    Consultar model.solution requiere comprobar que no sea None. El estado de
    terminación está en model.solve_details, incluso si no hay incumbent.
    """
    with build_model(graph, config) as model:
        model.solve()
        yield model
