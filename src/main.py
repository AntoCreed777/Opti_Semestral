import pprint

from src.const import GRAPHS
from src.load_graph import load_graph_from_file
from src.statistics import calculate_statistics, calculate_statistics_group_graphs


def main():
    statistics_group = {
        "percentage_terminal_nodes": [],
        "density": [],
    }
    for graph_file in GRAPHS:
        print(f"Loading graph from file: {graph_file}")
        graph = load_graph_from_file(graph_file)

        print(f"Graph: {graph.name}")
        print(f"Description: {graph.description}")
        print(f"Number of nodes: {graph.n_nodes}")
        print(f"Number of edges: {graph.n_edges}")
        print(f"Number of terminal nodes: {graph.n_terminals}")
        print(f"Density: {graph.density:.2f}")
        print("Statistics (pretty):")
        statistics = calculate_statistics(graph)
        pprint.pprint(statistics, sort_dicts=False)
        print("\n", "-" * 40, "\n", sep="")

        statistics_group["percentage_terminal_nodes"].append(
            statistics["percentage_terminal_nodes"]
        )
        statistics_group["density"].append(graph.density)

    pprint.pprint(calculate_statistics_group_graphs(statistics_group), sort_dicts=False)


if __name__ == "__main__":
    main()
