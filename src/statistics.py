import statistics
from collections import Counter

from src.graph import Graph


def calculate_statistics(graph: Graph) -> dict:
    return {
        "degree": __statistics_degree(graph),
        "percentage_terminal_nodes": (graph.n_terminals / graph.n_nodes) * 100
        if graph.n_nodes > 0
        else 0,
        "maximum_degrees_distribution": dict(Counter(graph.maximum_degrees)),
    }


def calculate_statistics_group_graphs(statistics_group: dict) -> dict:
    percentage_terminal_nodes = statistics_group["percentage_terminal_nodes"]
    densities = statistics_group["density"]

    return {
        # Percentage Terminal Nodes
        "average_terminal_nodes_percentage": statistics.mean(percentage_terminal_nodes)
        if percentage_terminal_nodes
        else 0,
        "standard_deviation_terminal_nodes_percentage": statistics.stdev(
            percentage_terminal_nodes
        )
        if len(percentage_terminal_nodes) > 1
        else 0,
        # Density
        "average_density": statistics.mean(densities) if densities else 0,
        "standard_deviation_density": statistics.stdev(densities)
        if len(densities) > 1
        else 0,
    }


def __statistics_degree(graph: Graph) -> dict:
    degrees = graph.degrees

    return {
        "max": max(degrees, default=0),
        "min": min(degrees, default=0),
        "average": statistics.mean(degrees) if degrees else 0,
        "standard_deviation": statistics.stdev(degrees) if len(degrees) > 1 else 0,
    }
