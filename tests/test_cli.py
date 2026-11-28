"""Pruebas de entrada STP/TOML, consola y ejecución real con cada solver."""

import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from src.main import main
from src.runner import DEFAULT_CONFIG, PROJECT_ROOT, solve_instance
from src.solvers.result import SolveResult

STP = """33d32945 STP File, STP Format Version 1.00
SECTION Graph
Nodes 4
Edges 3
E 2 1 1
E 2 3 1
E 4 2 1
END
SECTION Terminals
Terminals 3
T 4
T 1
T 3
END
SECTION MaximumDegrees
MD 1
MD 3
MD 2
MD 1
END
EOF
"""


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.instance = self.directory / "entrada con espacios.stp"
        self.instance.write_text(STP, encoding="utf-8")
        self.config = self.directory / "settings.toml"
        self.config.write_text(
            "time_limit_seconds = 5\nmip_gap = 0\nthreads = 1\nseed = 7\n"
            'root = 3\nlog_directory = "logs"\n',
            encoding="utf-8",
        )

    def _arguments(self, *extra: str) -> list[str]:
        return [
            "solve",
            str(self.instance),
            "--solver",
            "gurobi",
            "--config",
            str(self.config),
            *extra,
        ]

    def _invoke(self, arguments: list[str]) -> tuple[int, str, str]:
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(arguments)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_runner_loads_files_and_dispatches_only_the_selected_solver(self) -> None:
        for solver in ("gurobi", "cplex"):
            with (
                self.subTest(solver=solver),
                patch("src.solvers.gurobi.solve") as gurobi,
                patch("src.solvers.cplex.solve") as cplex,
            ):
                chosen, other = (
                    (gurobi, cplex) if solver == "gurobi" else (cplex, gurobi)
                )
                expected = SolveResult(solver, "optimal", objective=3)
                chosen.return_value = expected
                self.assertIs(
                    solve_instance(self.instance, solver, self.config), expected
                )
                chosen.assert_called_once()
                other.assert_not_called()
                graph, config = chosen.call_args.args
                self.assertEqual(graph.n_nodes, 4)
                self.assertEqual(graph.n_terminals, 3)
                self.assertEqual(config.root, 3)
                self.assertEqual(config.time_limit_seconds, 5)
                self.assertEqual(config.log_directory, self.directory / "logs")

    def test_runner_returns_input_errors_without_starting_a_solver(self) -> None:
        with patch("src.solvers.gurobi.solve") as backend:
            missing = solve_instance(
                self.directory / "missing.stp", "gurobi", self.config
            )
            self.assertEqual(missing.status, "error")
            self.assertIn("FileNotFoundError", missing.message)
            self.config.write_text("threads = [")
            self.assertEqual(
                solve_instance(self.instance, "gurobi", self.config).status, "error"
            )
            self.config.write_text("threads = 0")
            self.assertEqual(
                solve_instance(self.instance, "gurobi", self.config).status, "error"
            )
            self.config.write_text("threads = 1")
            self.instance.write_text("SECTION Graph\nE 1\nEND\n")
            malformed = solve_instance(self.instance, "gurobi", self.config)
            self.assertEqual(malformed.status, "error")
            self.assertIn("IndexError", malformed.message)
            backend.assert_not_called()

    def test_runner_default_config_is_located_in_the_project(self) -> None:
        with patch("src.solvers.gurobi.solve") as backend:
            solve_instance(self.instance, "gurobi")
            _, config = backend.call_args.args
        self.assertTrue(DEFAULT_CONFIG.is_absolute())
        self.assertEqual(config.log_directory, PROJECT_ROOT / "logs")

    def test_help_and_no_arguments_do_not_require_a_solver_sdk(self) -> None:
        with (
            patch.dict("sys.modules", {"gurobipy": None, "cplex": None}),
            patch("src.main.solve_instance") as run,
        ):
            code, stdout, _ = self._invoke([])
            self.assertEqual(code, 0)
            self.assertIn("stats", stdout)
            with self.assertRaises(SystemExit) as exit_status:
                self._invoke(["solve", "--help"])
            self.assertEqual(exit_status.exception.code, 0)
            run.assert_not_called()

    def test_cli_rejects_unknown_solvers(self) -> None:
        with self.assertRaises(SystemExit) as exit_status:
            self._invoke(["solve", str(self.instance), "--solver", "unknown"])
        self.assertEqual(exit_status.exception.code, 2)
        with self.assertRaises(ValueError):
            solve_instance(self.instance, "unknown", self.config)

    def test_default_json_files_are_unique_and_show_unavailable_metrics(self) -> None:
        result = SolveResult("gurobi", "optimal", objective=3, selected_edges=((1, 2),))
        with (
            patch("src.main.PROJECT_ROOT", self.directory),
            patch("src.main.solve_instance", return_value=result),
        ):
            for _ in range(2):
                code, stdout, _ = self._invoke(self._arguments())
                self.assertEqual(code, 0)
                self.assertIn("Estado: optimal", stdout)
                self.assertIn("Mejor cota: N/D", stdout)
        outputs = list((self.directory / "results").glob("*.json"))
        self.assertEqual(len(outputs), 2)
        self.assertEqual(json.loads(outputs[0].read_text())["objective"], 3)

    def test_input_error_is_saved_as_a_result(self) -> None:
        self.instance.unlink()
        output = self.directory / "error.json"
        code, stdout, stderr = self._invoke(self._arguments("--output", str(output)))
        self.assertEqual(code, 1)
        self.assertIn("Estado: error", stdout)
        self.assertIn("FileNotFoundError", stderr)
        self.assertEqual(json.loads(output.read_text())["status"], "error")

    def test_save_failure_preserves_the_console_result(self) -> None:
        result = SolveResult("gurobi", "optimal", objective=3, selected_edges=((1, 2),))
        with (
            patch("src.main.solve_instance", return_value=result),
            patch.object(
                SolveResult, "save_json", side_effect=PermissionError("sin permiso")
            ),
        ):
            code, stdout, stderr = self._invoke(
                self._arguments("--output", str(self.directory / "result.json"))
            )
        self.assertEqual(code, 1)
        self.assertIn("Objetivo: 3", stdout)
        self.assertIn("No se pudo guardar", stderr)

    def test_mathematical_states_and_interruption_have_documented_exit_codes(
        self,
    ) -> None:
        output = self.directory / "result.json"
        for status, expected_code in (
            ("infeasible", 0),
            ("time_limit", 0),
            ("stopped", 0),
            ("error", 1),
            ("interrupted", 130),
        ):
            with (
                self.subTest(status=status),
                patch(
                    "src.main.solve_instance",
                    return_value=SolveResult("gurobi", status),
                ),
            ):
                code, _, _ = self._invoke(self._arguments("--output", str(output)))
                self.assertEqual(code, expected_code)
                self.assertEqual(json.loads(output.read_text())["status"], status)
        with patch("src.main.solve_instance", side_effect=KeyboardInterrupt):
            code, _, stderr = self._invoke(self._arguments())
        self.assertEqual(code, 130)
        self.assertIn("interrumpida", stderr)

    def test_output_cannot_replace_the_input_or_configuration(self) -> None:
        for path in (self.instance, self.config):
            original = path.read_bytes()
            with (
                self.subTest(path=path),
                patch("src.main.solve_instance") as run,
                self.assertRaises(SystemExit) as exit_status,
            ):
                self._invoke(self._arguments("--output", str(path)))
            self.assertEqual(exit_status.exception.code, 2)
            self.assertEqual(path.read_bytes(), original)
            run.assert_not_called()

    def _end_to_end(self, solver: str) -> None:
        output = self.directory / f"{solver}.json"
        completed = subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "src.main",
                "solve",
                str(self.instance),
                "--solver",
                solver,
                "--config",
                str(self.config),
                "--output",
                str(output),
            ],
            cwd=PROJECT_ROOT,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr + completed.stdout)
        result = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(result["solver"], solver)
        self.assertEqual(result["status"], "optimal")
        self.assertEqual(result["objective"], 3)
        self.assertEqual(result["selected_edges"], [[1, 2], [2, 3], [2, 4]])
        self.assertEqual(Path(result["log_file"]).parent, self.directory / "logs")

    @unittest.skipUnless(
        importlib.util.find_spec("gurobipy"), "Requiere el extra gurobi."
    )
    def test_console_with_real_gurobi(self) -> None:
        self._end_to_end("gurobi")

    @unittest.skipUnless(
        importlib.util.find_spec("cplex") and importlib.util.find_spec("docplex"),
        "Requiere el extra cplex.",
    )
    def test_console_with_real_cplex(self) -> None:
        self._end_to_end("cplex")


if __name__ == "__main__":
    unittest.main()
