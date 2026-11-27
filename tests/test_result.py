import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from src.solvers.result import SolveResult


class SolveResultTests(unittest.TestCase):
    def test_missing_solution_differs_from_empty_selection(self) -> None:
        self.assertFalse(SolveResult("gurobi", "time_limit").has_solution)
        result = SolveResult("gurobi", "optimal", objective=0, selected_edges=())
        self.assertTrue(result.has_solution)
        self.assertIsNone(result.mip_gap_percent)
        self.assertEqual(replace(result, mip_gap=0.025).mip_gap_percent, 2.5)

    def test_json_preserves_values_and_replaces_only_complete_output(self) -> None:
        result = SolveResult(
            "gurobi",
            "optimal",
            objective=3,
            mip_gap=0,
            selected_edges=((1, 2),),
            message="restricción de prueba",
            log_file=Path("test.log"),
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "result.json"
            result.save_json(path)
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["selected_edges"], [[1, 2]])
            self.assertEqual(data["log_file"], "test.log")
            self.assertTrue(data["has_solution"])
            self.assertEqual(data["mip_gap_percent"], 0)
            original = path.read_bytes()
            with self.assertRaises(ValueError):
                replace(result, objective=float("nan")).save_json(path)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(path.parent.iterdir()), [path])
            replace(result, objective=4).save_json(path)
            self.assertEqual(json.loads(path.read_text())["objective"], 4)


if __name__ == "__main__":
    unittest.main()
