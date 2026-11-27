from dataclasses import dataclass


@dataclass
class Graph:
    name: str
    description: str

    n_nodes: int  # Index 1
    n_edges: int
    n_terminals: int

    edges: list[
        tuple[int, int, int]  # (node1, node2, weight)
    ]
    terminal_nodes: list[int]
    maximum_degrees: list[int]

    def __post_init__(self):
        self._validate_dimensions()
        self._validate_edges()
        self._validate_terminal_nodes()
        self._validate_maximum_degrees()

    def _validate_dimensions(self):
        if self.n_nodes <= 0:
            raise ValueError("n_nodes must be greater than 0")

        if self.n_edges < 0:
            raise ValueError("n_edges must be non-negative")

        if self.n_terminals < 0:
            raise ValueError("n_terminals must be non-negative")

        if len(self.edges) != self.n_edges:
            raise ValueError("edges length must equal n_edges")

        if len(self.maximum_degrees) != self.n_nodes:
            raise ValueError("maximum_degrees length must equal n_nodes")

        if len(self.terminal_nodes) != self.n_terminals:
            raise ValueError("terminal_nodes length must equal n_terminals")

    def _validate_edges(self):
        seen = set()

        for u, v, weight in self.edges:
            if not (0 < u <= self.n_nodes):
                raise ValueError(f"Invalid node index: {u}")

            if not (0 < v <= self.n_nodes):
                raise ValueError(f"Invalid node index: {v}")

            if u == v:
                raise ValueError("Self-loops are not allowed")

            edge = (min(u, v), max(u, v))

            if edge in seen:
                raise ValueError(f"Duplicate edge: {edge}")

            seen.add(edge)

    def _validate_terminal_nodes(self):
        if len(set(self.terminal_nodes)) != len(self.terminal_nodes):
            print(len(set(self.terminal_nodes)), len(self.terminal_nodes))
            # print(f"Terminal nodes: {self.terminal_nodes}")
            # print(f"Unique terminal nodes: {set(self.terminal_nodes)}")
            print(
                f"Diference: {[node for node in self.terminal_nodes if self.terminal_nodes.count(node) > 1]}"
            )
            raise ValueError("terminal_nodes cannot contain duplicates")

        for node in self.terminal_nodes:
            if not 0 < node <= self.n_nodes:
                raise ValueError(f"Invalid terminal node index: {node}")

    def _validate_maximum_degrees(self):
        for degree in self.maximum_degrees:
            if degree < 0:
                raise ValueError(
                    f"maximum_degrees must be non-negative. degree: {degree}"
                )

            if degree > self.n_nodes - 1:
                raise ValueError(
                    f"maximum_degrees cannot exceed n_nodes - 1. degree: {degree}, n_nodes: {self.n_nodes}"
                )

    @property
    def density(self) -> float:
        return (
            self.n_edges / (self.n_nodes * (self.n_nodes - 1) / 2)
            if self.n_nodes > 1
            else 0
        )

    @property
    def degrees(self) -> list[int]:
        degree_count = [0] * self.n_nodes

        for u, v, _ in self.edges:
            degree_count[u - 1] += 1
            degree_count[v - 1] += 1

        return degree_count
