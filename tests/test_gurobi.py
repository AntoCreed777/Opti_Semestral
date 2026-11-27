"""Pruebas locales del modelo con Gurobi; requieren el extra gurobi y licencia."""

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from src.config import SolveConfig
from src.graph import Graph
from src.solvers.gurobi import build_model, solve_model

try:
    import gurobipy as gp
except ImportError:
    gp = None


class MissingDependencyTests(unittest.TestCase):
    def test_missing_sdk_has_an_actionable_error(self) -> None:
        graph = Graph("single", "", 1, 0, 1, [], [1], [0])
        with (
            patch.dict("sys.modules", {"gurobipy": None}),
            self.assertRaisesRegex(RuntimeError, "uv sync --extra gurobi"),
            build_model(graph),
        ):
            self.fail("No debe construir sin el SDK.")


@unittest.skipIf(gp is None, "Requiere instalar el extra gurobi.")
class GurobiTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.config = SolveConfig(
            time_limit_seconds=5,
            mip_gap=0,
            threads=1,
            seed=7,
            log_directory=Path(directory.name),
        )
        self.graph = Graph(
            "test",
            "",
            4,
            3,
            3,
            [(2, 1, 1), (2, 3, 1), (4, 2, 1)],
            [4, 1, 3],
            [1, 3, 2, 1],
        )

    def test_construction_domains_dimensions_and_config(self) -> None:
        config = replace(self.config, root=3)
        with build_model(self.graph, config) as model:
            self.assertEqual(model.Status, gp.GRB.LOADED)
            self.assertEqual(model.NumBinVars, 3)
            self.assertEqual(model.NumVars, 15)
            self.assertEqual(model.NumConstrs, 24)
            self.assertEqual(model.getVarByName("f[2,1,1]").VType, gp.GRB.CONTINUOUS)
            self.assertEqual(model.getConstrByName("flow[3,1]").RHS, -1)
            self.assertEqual(model.Params.TimeLimit, 5)
            self.assertEqual(model.Params.MIPGap, 0)
            self.assertEqual(model.Params.Threads, 1)
            self.assertEqual(model.Params.Seed, 7)

    def test_commodities_share_an_edge_without_sharing_capacity(self) -> None:
        with solve_model(self.graph, self.config) as model:
            self.assertEqual(model.Status, gp.GRB.OPTIMAL)
            self.assertAlmostEqual(model.ObjVal, 3)
            for terminal in (3, 4):
                self.assertAlmostEqual(model.getVarByName(f"f[1,2,{terminal}]").X, 1)
        self.assertEqual(len(list(self.config.log_directory.glob("*.log"))), 1)

    def test_degree_limit_changes_the_optimal_connection(self) -> None:
        graph = replace(
            self.graph,
            n_edges=4,
            edges=[*self.graph.edges, (3, 4, 10)],
            maximum_degrees=[1, 2, 2, 1],
        )
        with solve_model(graph, self.config) as model:
            self.assertEqual(model.Status, gp.GRB.OPTIMAL)
            self.assertAlmostEqual(model.ObjVal, 12)
            self.assertAlmostEqual(model.getVarByName("x[3,4]").X, 1)

    def test_negative_costs_are_preserved(self) -> None:
        graph = Graph(
            "negative",
            "",
            4,
            2,
            2,
            [(1, 2, 2), (3, 4, -5)],
            [1, 2],
            [1, 1, 1, 1],
        )
        with solve_model(graph, self.config) as model:
            self.assertEqual(model.Status, gp.GRB.OPTIMAL)
            self.assertAlmostEqual(model.ObjVal, -3)

    def test_infeasibility_and_single_terminal(self) -> None:
        disconnected = Graph("disconnected", "", 2, 0, 2, [], [1, 2], [0, 0])
        with solve_model(disconnected, self.config) as model:
            self.assertEqual(model.Status, gp.GRB.INFEASIBLE)
            self.assertEqual(model.SolCount, 0)
        single = Graph("single", "", 1, 0, 1, [], [1], [0])
        with solve_model(single, self.config) as model:
            self.assertEqual(model.Status, gp.GRB.OPTIMAL)
            self.assertAlmostEqual(model.ObjVal, 0)
        self.assertEqual(len(list(self.config.log_directory.glob("*.log"))), 2)

    def test_resources_are_released_after_caller_error(self) -> None:
        with (
            self.assertRaisesRegex(ValueError, "prueba de cierre"),
            build_model(self.graph, self.config) as model,
        ):
            raise ValueError("prueba de cierre")
        with self.assertRaises(gp.GurobiError):
            model.getVars()


if __name__ == "__main__":
    unittest.main()
