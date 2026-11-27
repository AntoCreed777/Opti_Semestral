from src.graph import Graph
from collections import Counter
import statistics

def calculate_statistics(graph: Graph) -> dict:
    return {
        "degree": __statistics_degree(graph),
        "percentage_terminal_nodes": (graph.n_terminals / graph.n_nodes) * 100 if graph.n_nodes > 0 else 0,
        "maximum_degrees_distribution": dict(
            Counter(graph.maximum_degrees)
        ),
    }


def __statistics_degree(graph: Graph) -> dict:
    degrees = graph.degrees

    return {
        "max_degree": max(degrees, default=0),
        "min_degree": min(degrees, default=0),
        "average_degree": statistics.mean(degrees) if degrees else 0,
        "standard_deviation": statistics.stdev(degrees) if len(degrees) > 1 else 0,
    }
