"""Validación del TOML y de sus rutas sin importar SDK comerciales."""

import sys
import tempfile
import unittest
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

from src.config import SolveConfig, load_config


class ConfigTests(unittest.TestCase):
    def test_repository_config(self) -> None:
        project = Path(__file__).resolve().parents[1]
        config = load_config(project / "configs" / "default.toml")
        self.assertEqual(config.time_limit_seconds, 60)
        self.assertEqual(config.mip_gap, 0.0001)
        self.assertEqual(config.log_directory, project / "logs")
        self.assertIsNone(config.root)

    def test_partial_config_and_paths_without_creating_directories(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.toml"
            path.write_text('root = 3\nlog_directory = "artifacts/logs"\n')
            config = load_config(path)
            self.assertEqual(config.root, 3)
            self.assertEqual(config.threads, 1)
            self.assertEqual(config.log_directory, path.parent / "artifacts/logs")
            self.assertFalse(config.log_directory.exists())
            path.write_text("")
            self.assertEqual(load_config(path).log_directory, path.parent / "logs")

    def test_invalid_parameters(self) -> None:
        for values in (
            {"time_limit_seconds": 0},
            {"time_limit_seconds": float("inf")},
            {"time_limit_seconds": True},
            {"mip_gap": -1},
            {"mip_gap": float("nan")},
            {"threads": True},
            {"threads": 1.5},
            {"threads": 0},
            {"seed": -1},
            {"seed": 2_000_000_001},
            {"root": 0},
            {"root": True},
            {"log_directory": "logs"},
        ):
            with self.subTest(values=values), self.assertRaises(ValueError):
                SolveConfig(**values)

    def test_explicit_values_and_absolute_log_path(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.toml"
            logs = path.parent / "output"
            path.write_text(
                "time_limit_seconds = 2.5\nmip_gap = 0.02\nthreads = 2\nseed = 7\n"
                f'log_directory = "{logs.as_posix()}"\n'
            )
            config = load_config(path)
            self.assertEqual(
                (config.time_limit_seconds, config.mip_gap, config.threads, config.seed),
                (2.5, 0.02, 2, 7),
            )
            self.assertEqual(config.log_directory, logs)

    def test_toml_errors_and_unknown_keys(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.toml"
            for text in ("thread = 2", 'log_directory = ""', "threads = true"):
                with self.subTest(text=text), self.assertRaises(ValueError):
                    path.write_text(text)
                    load_config(path)
            path.write_text("threads = [")
            with self.assertRaises(tomllib.TOMLDecodeError):
                load_config(path)
            path.unlink()
            with self.assertRaises(FileNotFoundError):
                load_config(path)


if __name__ == "__main__":
    unittest.main()
