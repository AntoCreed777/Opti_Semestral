"""Pruebas locales del modelo con DOcplex y el motor CPLEX."""

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from src.config import SolveConfig, load_config
from src.graph import Graph
from src.solvers.cplex import build_model, solve_model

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


if __name__ == "__main__":
    unittest.main()
