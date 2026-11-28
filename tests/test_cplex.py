"""Pruebas locales del modelo con DOcplex y el motor CPLEX."""

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import PropertyMock, patch

from src.config import SolveConfig, load_config
from src.graph import Graph
from src.model_data import canonical_edge
from src.solvers.cplex import CplexContext, build_model, solve, solve_model
from src.solvers.result import SolveResult

try:
    import cplex
    from docplex.mp.model import Model
except ImportError:
    cplex = None


class MissingCplexDependencyTests(unittest.TestCase):
    def test_missing_sdk_or_engine_has_an_actionable_error(self) -> None:
        graph = Graph("single", "", 1, 0, 1, [], [1], [0])
        for module in ("cplex", "docplex.mp.model"):
            with (
                self.subTest(module=module),
                patch.dict("sys.modules", {module: None}),
                self.assertRaisesRegex(RuntimeError, "uv sync --extra cplex"),
                build_model(graph),
            ):
                self.fail("No debe construir sin el SDK y el motor.")

    def test_high_level_api_reports_missing_sdk_and_writes_traceback(self) -> None:
        graph = Graph("single", "", 1, 0, 1, [], [1], [0])
        with tempfile.TemporaryDirectory() as directory:
            config = SolveConfig(log_directory=Path(directory))
            with patch.dict("sys.modules", {"cplex": None}):
                result = solve(graph, config)
            self.assertIsInstance(result, SolveResult)
            self.assertEqual(result.status, "error")
            self.assertFalse(result.has_solution)
            self.assertIn("uv sync --extra cplex", result.message)
            self.assertIn("Traceback", result.log_file.read_text(encoding="utf-8"))


@unittest.skipIf(cplex is None, "Requiere instalar el extra cplex.")
class CplexTests(unittest.TestCase):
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

    def test_construction_uses_existing_toml_and_root(self) -> None:
        project = Path(__file__).resolve().parents[1]
        config = replace(
            load_config(project / "configs/default.toml"),
            root=3,
            log_directory=self.config.log_directory,
        )
        with build_model(self.graph, config) as model:
            self.assertIsNone(model.solution)
            self.assertEqual(model.number_of_binary_variables, 3)
            self.assertEqual(model.number_of_continuous_variables, 12)
            self.assertEqual(model.number_of_constraints, 24)
            self.assertTrue(model.get_var_by_name("f_2_1_1").is_continuous())
            self.assertEqual(model.get_var_by_name("f_2_1_1").lb, 0)
            self.assertEqual(model.get_constraint_by_name("flow[3,1]").rhs.constant, -1)
            self.assertEqual(
                model.parameters.timelimit.get(), config.time_limit_seconds
            )
            self.assertEqual(
                model.parameters.mip.tolerances.mipgap.get(), config.mip_gap
            )
            self.assertEqual(model.parameters.threads.get(), config.threads)
            self.assertEqual(model.parameters.randomseed.get(), config.seed)
        with (
            self.assertRaises(ValueError),
            build_model(self.graph, replace(config, root=2)),
        ):
            self.fail("La raíz debe pertenecer a los terminales.")

    def test_commodities_share_an_edge_without_sharing_capacity(self) -> None:
        with solve_model(self.graph, self.config) as model:
            self.assertIsNotNone(model.solution)
            self.assertEqual(
                model.solve_details.status_code,
                model.get_cplex().solution.status.MIP_optimal,
            )
            self.assertAlmostEqual(model.solution.objective_value, 3)
            for terminal in (3, 4):
                flow = model.get_var_by_name(f"f_1_2_{terminal}")
                self.assertAlmostEqual(flow.solution_value, 1)
        self.assertEqual(len(list(self.config.log_directory.glob("cplex_*.log"))), 1)

    def test_degree_limit_changes_the_optimal_connection(self) -> None:
        graph = replace(
            self.graph,
            n_edges=4,
            edges=[*self.graph.edges, (3, 4, 10)],
            maximum_degrees=[1, 2, 2, 1],
        )
        with solve_model(graph, self.config) as model:
            self.assertIsNotNone(model.solution)
            self.assertAlmostEqual(model.solution.objective_value, 12)
            self.assertAlmostEqual(model.get_var_by_name("x_3_4").solution_value, 1)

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
            self.assertIsNotNone(model.solution)
            self.assertAlmostEqual(model.solution.objective_value, -3)

    def test_infeasibility_without_edges(self) -> None:
        graph = Graph("disconnected", "", 2, 0, 2, [], [1, 2], [0, 0])
        with solve_model(graph, self.config) as model:
            self.assertIsNone(model.solution)
            self.assertEqual(
                model.solve_details.status_code,
                model.get_cplex().solution.status.infeasible,
            )

    def test_single_terminal_has_an_empty_optimal_solution(self) -> None:
        graph = Graph("single", "", 1, 0, 1, [], [1], [0])
        with solve_model(graph, self.config) as model:
            self.assertIsNotNone(model.solution)
            self.assertAlmostEqual(model.solution.objective_value, 0)
            self.assertEqual(model.number_of_variables, 0)

    def test_caller_error_releases_resources_and_allows_next_solve(self) -> None:
        original_end = Model.end
        with (
            patch.object(Model, "end", autospec=True, side_effect=original_end) as end,
            self.assertRaisesRegex(ValueError, "prueba de cierre"),
            build_model(self.graph, self.config),
        ):
            raise ValueError("prueba de cierre")
        end.assert_called_once()
        with solve_model(self.graph, self.config) as model:
            self.assertAlmostEqual(model.solution.objective_value, 3)
        self.assertEqual(len(list(self.config.log_directory.glob("cplex_*.log"))), 2)

    def test_result_survives_closed_model_and_reuses_json_export(self) -> None:
        result = solve(self.graph, self.config)
        self.assertIsInstance(result, SolveResult)
        self.assertEqual(result.solver, "cplex")
        self.assertEqual(result.status, "optimal")
        self.assertEqual(result.native_status, 101)
        self.assertEqual(result.objective, 3)
        self.assertEqual(result.best_bound, 3)
        self.assertEqual(result.mip_gap_percent, 0)
        self.assertEqual(result.selected_edges, ((1, 2), (2, 3), (2, 4)))
        self.assertGreaterEqual(result.build_time_seconds, 0)
        self.assertGreaterEqual(result.solve_time_seconds, 0)
        self.assertTrue(result.log_file.is_file())
        path = self.config.log_directory / "result.json"
        result.save_json(path)
        saved = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(saved["solver"], "cplex")
        self.assertEqual(saved["selected_edges"], [[1, 2], [2, 3], [2, 4]])

    def test_extension_changes_only_its_own_model(self) -> None:
        graph = replace(self.graph, n_edges=4, edges=[*self.graph.edges, (3, 4, 10)])

        def forbid_edge(context: CplexContext) -> None:
            self.assertEqual(context.data.root, 1)
            self.assertIn((1, 2, 3), context.f)
            context.model.add_constraint(
                context.x[canonical_edge(4, 2)] == 0, ctname="forbidden_edge"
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
        with build_model(graph, self.config, customize=forbid_edge) as model:
            self.assertIsNotNone(model.get_constraint_by_name("forbidden_edge"))
        with solve_model(graph, self.config, customize=forbid_edge) as model:
            self.assertEqual(model.solution.objective_value, 12)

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
        self.assertIsNone(result.mip_gap)
        self.assertIsNone(result.best_bound)

    def test_time_limit_without_incumbent_has_no_invented_values(self) -> None:
        # Reproduce el reporte del SDK sin depender de la velocidad del equipo.
        details = SimpleNamespace(
            status_code=108,
            status="MIP_time_limit_infeasible",
            best_bound=-cplex.infinity,
            mip_relative_gap=float("nan"),
            time=0.01,
        )
        with (
            patch.object(Model, "solve", return_value=None),
            patch.object(Model, "solve_details", new_callable=PropertyMock) as metadata,
        ):
            metadata.return_value = details
            result = solve(self.graph, self.config)
        self.assertEqual(result.status, "time_limit")
        self.assertEqual(result.native_status, 108)
        self.assertIsNone(result.objective)
        self.assertIsNone(result.selected_edges)
        self.assertIsNone(result.mip_gap)
        self.assertIsNone(result.best_bound)

    def test_extension_failure_releases_resources_and_next_solve_works(self) -> None:
        def fail(context: CplexContext) -> None:
            raise ValueError("fallo de extensión")

        original_end = Model.end
        with patch.object(Model, "end", autospec=True, side_effect=original_end) as end:
            result = solve(self.graph, self.config, customize=fail)
        end.assert_called_once()
        self.assertEqual(result.status, "error")
        self.assertIn("fallo de extensión", result.message)
        self.assertIn("Traceback", result.log_file.read_text(encoding="utf-8"))
        self.assertEqual(solve(self.graph, self.config).status, "optimal")

    def test_explicit_keyboard_interrupt_is_not_silenced(self) -> None:
        def interrupt(context: CplexContext) -> None:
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

    def test_engine_error_reported_in_details_is_not_a_normal_stop(self) -> None:
        details = SimpleNamespace(
            status_code=1016,
            status="Límite de licencia, CPLEX code=1016",
            best_bound=0.0,
            mip_relative_gap=float("nan"),
            time=0,
        )
        with (
            patch.object(Model, "solve", return_value=None),
            patch.object(Model, "solve_details", new_callable=PropertyMock) as metadata,
        ):
            metadata.return_value = details
            result = solve(self.graph, self.config)
        self.assertEqual(result.status, "error")
        self.assertEqual(result.native_status, 1016)
        self.assertFalse(result.has_solution)
        self.assertIsNone(result.best_bound)
        self.assertIn("1016", result.message)


if __name__ == "__main__":
    unittest.main()
