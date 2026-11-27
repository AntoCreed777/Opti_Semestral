from pathlib import Path
from unittest import case
from src.schema import Grafo


def load_graph_from_file(file_path: Path) -> Grafo:
    """
    El formato que se espera para el archivo es Formato STP - TreeFam
    Para más información sobre el formato, vea data/README.md
    """

    with open(file_path, "r") as f:
        lines = f.readlines()

    name = ""
    description = ""
    n_nodes = 0
    n_edges = 0
    n_terminals = 0
    edges = []
    terminal_nodes = []
    maximum_degrees = []

    context = None
    for line in lines:
        line = line.strip()

        if line.startswith("SECTION"):
            if context is not None:
                raise ValueError("Nested sections are not allowed")

            context = line.split()[1]

        if context is None:
            continue

        if line.startswith("END"):
            if context is None:
                raise ValueError("END without a matching SECTION")

            context = None
            continue

        match context:
            case "Comment":
                if line.startswith("Name"):
                    name = line.split()[1:]
                    name = " ".join(line.split()[1:])

                elif line.startswith("Remark"):
                    description = " ".join(line.split()[1:])

            case "Graph":

                if line.startswith("Nodes"):
                    n_nodes = int(line.split()[1])

                elif line.startswith("Edges"):
                    n_edges = int(line.split()[1])

                elif line.startswith("E"):
                    parts = line.split()
                    u, v, weight = int(parts[1]), int(parts[2]), int(parts[3])
                    edges.append((u, v, weight))

            case "Terminals":
                if line.startswith("Terminals"):
                    n_terminals = int(line.split()[1])

                elif line.startswith("T"):
                    terminal_nodes.append(int(line.split()[1]))

            case "MaximumDegrees":
                if line.startswith("MD"):
                    maximum_degrees.append(int(line.split()[1]))

    return Grafo(
        name=name,
        description=description,
        n_nodes=n_nodes,
        n_edges=n_edges,
        n_terminals=n_terminals,
        edges=edges,
        terminal_nodes=terminal_nodes,
        maximum_degrees=maximum_degrees,
    )
