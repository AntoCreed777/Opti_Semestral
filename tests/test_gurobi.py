"""Pruebas locales del modelo con Gurobi; requieren el extra gurobi y licencia."""

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from src.config import SolveConfig
from src.graph import Graph
from src.model_data import canonical_edge
from src.solvers.gurobi import GurobiContext, build_model, solve, solve_model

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

    def test_high_level_api_reports_missing_sdk_and_writes_traceback(self) -> None:
        graph = Graph("single", "", 1, 0, 1, [], [1], [0])
        with tempfile.TemporaryDirectory() as directory:
            config = SolveConfig(log_directory=Path(directory))
            with patch.dict("sys.modules", {"gurobipy": None}):
                result = solve(graph, config)
            self.assertEqual(result.status, "error")
            self.assertFalse(result.has_solution)
            self.assertIn("uv sync --extra gurobi", result.message)
            self.assertTrue(result.log_file.is_file())
            self.assertIn("Traceback", result.log_file.read_text(encoding="utf-8"))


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

    def test_result_survives_closed_model_with_native_metrics(self) -> None:
        result = solve(self.graph, self.config)
        self.assertEqual(result.status, "optimal")
        self.assertEqual(result.native_status, gp.GRB.OPTIMAL)
        self.assertEqual(result.objective, 3)
        self.assertEqual(result.best_bound, 3)
        self.assertEqual(result.mip_gap_percent, 0)
        self.assertEqual(result.selected_edges, ((1, 2), (2, 3), (2, 4)))
        self.assertGreaterEqual(result.build_time_seconds, 0)
        self.assertGreaterEqual(result.solve_time_seconds, 0)
        self.assertTrue(result.log_file.is_file())

    def test_extension_changes_only_its_own_model(self) -> None:
        graph = replace(self.graph, n_edges=4, edges=[*self.graph.edges, (3, 4, 10)])
        contexts = []

        def forbid_edge(context: GurobiContext) -> None:
            contexts.append(context)
            self.assertEqual(context.data.root, 1)
            self.assertIn((1, 2, 3), context.f)
            context.model.addConstr(
                context.x[canonical_edge(4, 2)] == 0, name="forbidden_edge"
            )

        variant = solve(graph, self.config, customize=forbid_edge)
        baseline = solve(graph, self.config)
        self.assertEqual(variant.status, "optimal")
        self.assertEqual(variant.objective, 12)
        self.assertNotIn((2, 4), variant.selected_edges)
        self.assertEqual(baseline.objective, 3)
        self.assertIn((2, 4), baseline.selected_edges)
        self.assertEqual(len(graph.edges), 4)
        self.assertNotEqual(variant.log_file, baseline.log_file)
        with self.assertRaises(gp.GurobiError):
            contexts[0].model.getVars()
        with build_model(graph, self.config, customize=forbid_edge) as model:
            self.assertIsNotNone(model.getConstrByName("forbidden_edge"))

    def test_result_distinguishes_infeasibility_from_empty_selection(self) -> None:
        graph = Graph("disconnected", "", 2, 0, 2, [], [1, 2], [0, 0])
        result = solve(graph, self.config)
        self.assertEqual(result.status, "infeasible")
        self.assertFalse(result.has_solution)
        self.assertIsNone(result.objective)
        self.assertIsNone(result.mip_gap)
        single = Graph("single", "", 1, 0, 1, [], [1], [0])
        result = solve(single, self.config)
        self.assertEqual(result.status, "optimal")
        self.assertTrue(result.has_solution)
        self.assertEqual(result.objective, 0)
        self.assertEqual(result.selected_edges, ())

    def test_time_limit_without_incumbent_has_no_invented_values(self) -> None:
        def stop_immediately(context: GurobiContext) -> None:
            context.model.Params.TimeLimit = 0

        result = solve(self.graph, self.config, customize=stop_immediately)
        self.assertEqual(result.status, "time_limit")
        self.assertEqual(result.native_status, gp.GRB.TIME_LIMIT)
        self.assertIsNone(result.objective)
        self.assertIsNone(result.selected_edges)
        self.assertIsNone(result.mip_gap)
        self.assertIsNone(result.best_bound)

    def test_extension_error_does_not_block_the_next_solve(self) -> None:
        contexts = []

        def fail(context: GurobiContext) -> None:
            contexts.append(context)
            raise ValueError("fallo de extensión")

        result = solve(self.graph, self.config, customize=fail)
        self.assertEqual(result.status, "error")
        self.assertIn("fallo de extensión", result.message)
        self.assertIn("Traceback", result.log_file.read_text(encoding="utf-8"))
        with self.assertRaises(gp.GurobiError):
            contexts[0].model.getVars()
        self.assertEqual(solve(self.graph, self.config).status, "optimal")

    def test_explicit_keyboard_interrupt_is_not_silenced(self) -> None:
        def interrupt(context: GurobiContext) -> None:
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            solve(self.graph, self.config, customize=interrupt)

    def test_unusable_log_directory_returns_an_error(self) -> None:
        occupied = self.config.log_directory / "occupied"
        occupied.write_text("archivo, no directorio", encoding="utf-8")
        result = solve(self.graph, replace(self.config, log_directory=occupied))
        self.assertEqual(result.status, "error")
        self.assertIsNone(result.log_file)
        self.assertIn("no se pudo guardar el log", result.message)


if __name__ == "__main__":
    unittest.main()
