from src.load_graph import load_graph_from_file
from src.const import GRAPHS

def main():
    for graph_file in GRAPHS:
        print(f"Loading graph from file: {graph_file}")
        graph = load_graph_from_file(graph_file)
        print(f"Graph: {graph.name}")
        print(f"Description: {graph.description}")
        print(f"Number of nodes: {graph.n_nodes}")
        print(f"Number of edges: {graph.n_edges}")
        print(f"Number of terminal nodes: {graph.n_terminals}")
        print("-" * 40)
        break  # Remove this break if you want to load all graphs

if __name__ == "__main__":
    main()