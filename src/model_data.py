"""Preparación compartida de los datos del modelo multicommodity."""

from __future__ import annotations

from dataclasses import dataclass

from src.graph import Graph

Edge = tuple[int, int]


def canonical_edge(u: int, v: int) -> Edge:
    """Devuelve la misma clave para ambos sentidos de una arista."""
    return min(u, v), max(u, v)


@dataclass(frozen=True)
class ModelData:
    """Índices independientes del solver, con copias de los datos del grafo.

    Los diccionarios deben tratarse como solo lectura. Las aristas usan
    claves canónicas y los arcos conservan su orientación.
    """

    nodes: tuple[int, ...]
    edges: tuple[Edge, ...]
    arcs: tuple[Edge, ...]
    root: int
    commodities: tuple[int, ...]
    costs: dict[Edge, int]
    maximum_degrees: dict[int, int]
    incoming: dict[int, tuple[Edge, ...]]
    outgoing: dict[int, tuple[Edge, ...]]
    incident_edges: dict[int, tuple[Edge, ...]]

    def balance(self, node: int, terminal: int) -> int:
        """Balance entrada menos salida: -1 en raíz y +1 en destino."""
        return int(node == terminal) - int(node == self.root)


def prepare_model_data(graph: Graph, root: int | None = None) -> ModelData:
    """Prepara un Graph validado sin modificarlo ni construir un solver.

    La raíz predeterminada es el terminal de menor identificador. Se requiere
    al menos un terminal para definirla. No se restringe el signo de los costos
    ni se descartan grafos cuya topología pueda resultar infactible.
    """
    if not graph.terminal_nodes:
        raise ValueError("Se requiere al menos un terminal para definir la raíz.")
    if root is None:
        root = min(graph.terminal_nodes)
    if type(root) is not int or root not in graph.terminal_nodes:
        raise ValueError("La raíz debe ser un terminal del grafo.")

    nodes = tuple(range(1, graph.n_nodes + 1))
    costs = {canonical_edge(u, v): cost for u, v, cost in graph.edges}
    edges = tuple(sorted(costs))
    arcs = tuple(arc for u, v in edges for arc in ((u, v), (v, u)))
    incoming: dict[int, list[Edge]] = {node: [] for node in nodes}
    outgoing: dict[int, list[Edge]] = {node: [] for node in nodes}
    incident: dict[int, list[Edge]] = {node: [] for node in nodes}
    for u, v in edges:
        incident[u].append((u, v))
        incident[v].append((u, v))
    for u, v in arcs:
        incoming[v].append((u, v))
        outgoing[u].append((u, v))

    return ModelData(
        nodes=nodes,
        edges=edges,
        arcs=arcs,
        root=root,
        commodities=tuple(sorted(t for t in graph.terminal_nodes if t != root)),
        costs=costs,
        maximum_degrees=dict(zip(nodes, graph.maximum_degrees)),
        incoming={node: tuple(items) for node, items in incoming.items()},
        outgoing={node: tuple(items) for node, items in outgoing.items()},
        incident_edges={node: tuple(items) for node, items in incident.items()},
    )
