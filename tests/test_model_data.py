"""Verificaciones de los índices que compartirán ambos solvers."""

import unittest

from src.graph import Graph
from src.model_data import canonical_edge, prepare_model_data


class ModelDataTests(unittest.TestCase):
    def setUp(self) -> None:
        self.graph = Graph(
            name="test",
            description="Datos internos de prueba",
            n_nodes=4,
            n_edges=3,
            n_terminals=3,
            edges=[(3, 2, -4), (2, 1, 5), (4, 2, 0)],
            terminal_nodes=[4, 1, 3],
            maximum_degrees=[1, 3, 1, 1],
        )

    def test_edge_orientation_costs_and_degree_indices(self) -> None:
        data = prepare_model_data(self.graph)
        self.assertEqual(data.edges, ((1, 2), (2, 3), (2, 4)))
        self.assertEqual(data.costs, {(1, 2): 5, (2, 3): -4, (2, 4): 0})
        self.assertEqual(data.maximum_degrees, {1: 1, 2: 3, 3: 1, 4: 1})
        self.assertEqual(data.incident_edges[2], data.edges)
        self.assertEqual(data.incoming[3], ((2, 3),))
        self.assertEqual(data.outgoing[3], ((3, 2),))
        self.assertEqual(canonical_edge(3, 2), canonical_edge(2, 3))
        self.assertEqual(len(data.arcs), 2 * len(data.edges))

    def test_flow_balance_and_root_selection(self) -> None:
        data = prepare_model_data(self.graph)
        self.assertEqual(data.root, 1)
        self.assertEqual(data.commodities, (3, 4))
        self.assertEqual([data.balance(i, 3) for i in data.nodes], [-1, 0, 1, 0])
        self.assertEqual([data.balance(i, 4) for i in data.nodes], [-1, 0, 0, 1])
        data = prepare_model_data(self.graph, root=3)
        self.assertEqual(data.commodities, (1, 4))
        self.assertEqual([data.balance(i, 1) for i in data.nodes], [1, 0, -1, 0])
        with self.assertRaises(ValueError):
            prepare_model_data(self.graph, root=2)

    def test_preparation_does_not_modify_or_alias_graph_lists(self) -> None:
        data = prepare_model_data(self.graph)
        self.assertEqual(self.graph.edges[0], (3, 2, -4))
        self.assertEqual(self.graph.terminal_nodes, [4, 1, 3])
        self.graph.edges.clear()
        self.graph.terminal_nodes.clear()
        self.graph.maximum_degrees[1] = 0
        self.assertEqual(len(data.edges), 3)
        self.assertEqual(data.commodities, (3, 4))
        self.assertEqual(data.maximum_degrees[2], 3)

    def test_single_terminal_and_disconnected_graph(self) -> None:
        single = Graph("single", "", 1, 0, 1, [], [1], [0])
        self.assertEqual(prepare_model_data(single).commodities, ())
        disconnected = Graph("disconnected", "", 2, 0, 2, [], [1, 2], [0, 0])
        data = prepare_model_data(disconnected)
        self.assertEqual(data.arcs, ())
        self.assertEqual(data.incoming, {1: (), 2: ()})
        without_terminals = Graph("empty", "", 1, 0, 0, [], [], [0])
        with self.assertRaises(ValueError):
            prepare_model_data(without_terminals)


if __name__ == "__main__":
    unittest.main()
