from attr import dataclass


@dataclass
class Grafo:
    name: str
    description: str

    n_nodes: int
    n_edges: int

    edges: list[
        tuple[int, int, int]    # (node1, node2, weight)
    ]
    terminal_nodes: list[int]
    maximum_degrees: list[int]
