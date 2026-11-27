"""Construcción y resolución del modelo base con Gurobi."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING
from uuid import uuid4

from src.config import SolveConfig
from src.graph import Graph
from src.model_data import canonical_edge, prepare_model_data

if TYPE_CHECKING:
    import gurobipy as gp


@contextmanager
def build_model(graph: Graph, config: SolveConfig | None = None) -> Iterator[gp.Model]:
    """Entrega el modelo construido, sin resolver, dentro de un bloque with.

    Aplica la formulación base sin restricciones adicionales. El modelo y su
    entorno se liberan al salir del bloque. Los errores se propagan al llamador.
    Cada construcción escribe su propio log en config.log_directory.
    """
    config = config if config is not None else SolveConfig()
    data = prepare_model_data(graph, root=config.root)
    try:
        import gurobipy as gp
    except ImportError as exc:
        raise RuntimeError(
            "No se pudo importar gurobipy. Ejecuta: uv sync --extra gurobi"
        ) from exc

    config.log_directory.mkdir(parents=True, exist_ok=True)
    log_file = config.log_directory / f"gurobi_{uuid4().hex}.log"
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
            yield model


@contextmanager
def solve_model(graph: Graph, config: SolveConfig | None = None) -> Iterator[gp.Model]:
    """Construye y resuelve; entrega el modelo nativo hasta salir del with.

    El estado puede ser óptimo, infactible o una terminación por límite.
    Consultar atributos de solución requiere comprobar primero SolCount.
    No convierte ni exporta resultados.
    """
    with build_model(graph, config) as model:
        model.optimize()
        yield model
