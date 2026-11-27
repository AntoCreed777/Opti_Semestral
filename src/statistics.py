from src.schema import Grafo
from collections import Counter


def calculate_statistics(graph: Grafo) -> dict:
    return {
        "general": __statistics_general(graph),
        "degree": __statistics_degree(graph),
        "terminal_nodes": __statistics_terminal_nodes(graph),
        "maximum_degrees": __statistics_maximum_degrees(graph),
    }

def __statistics_general(graph: Grafo) -> dict:
    density = graph.n_edges / (graph.n_nodes * (graph.n_nodes - 1) / 2) if graph.n_nodes > 1 else 0
    return {
        "density": density,
    }


def __statistics_degree(graph: Grafo) -> dict:
    degree_count = {node: 0 for node in range(1, graph.n_nodes + 1)}

    for u, v, w in graph.edges:
        degree_count[u] += 1
        degree_count[v] += 1

    degrees = list(degree_count.values())

    average_degree = sum(degrees) / len(degrees) if degrees else 0

    standard_deviation = (
        sum((degree - average_degree) ** 2 for degree in degrees) / len(degrees)
    ) ** 0.5 if degrees else 0

    return {
        "max_degree": max(degrees, default=0),
        "min_degree": min(degrees, default=0),
        "average_degree": average_degree,
        "standard_deviation": standard_deviation,
    }


def __statistics_terminal_nodes(graph: Grafo) -> dict:
    percentage_terminal_nodes = (graph.n_terminals / graph.n_nodes) * 100 if graph.n_nodes > 0 else 0
    return {
        "percentage_terminal_nodes": percentage_terminal_nodes,
    }


def __statistics_maximum_degrees(graph: Grafo) -> dict:
    return {
        "maximum_degrees_distribution": dict(
            Counter(graph.maximum_degrees)
        )
    }