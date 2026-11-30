"""Ejecuta los experimentos: cada instancia STP con cada solver elegido.

Uso, desde la raíz del repositorio:

    uv run --extra gurobi --extra cplex python scripts/run_experiments.py \\
        data/instancia_1.stp data/instancia_2.stp data/instancia_3.stp

Sin argumentos posicionales se usan las rutas de DEFAULT_INSTANCES.
Por cada combinación instancia/solver se guarda un JSON (el mismo formato de
SolveResult.save_json) y, al terminar, un resumen en summary.csv dentro de
la carpeta de salida. Una corrida con error no detiene a las siguientes.

Códigos de salida: 0 si todas las corridas terminaron (incluso infactibles o
detenidas por límite de tiempo); 1 si alguna tuvo error o no se pudo guardar;
2 para argumentos inválidos; 130 si el usuario interrumpe.
"""

from __future__ import annotations

import argparse
import csv
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from time import perf_counter
from typing import cast

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.runner import (  # noqa: E402
    DEFAULT_CONFIG,
    SOLVER_NAMES,
    SolverName,
    solve_instance,
)
from src.solvers.result import SolveResult  # noqa: E402

# Edita estas rutas para fijar las 3 instancias por defecto (archivos .stp distintos).
DEFAULT_INSTANCES = (
    Path("data/instancia_1.stp"),
    Path("data/instancia_2.stp"),
    Path("data/instancia_3.stp"),
)

CSV_COLUMNS = (
    "instance",
    "solver",
    "status",
    "has_solution",
    "objective",
    "best_bound",
    "mip_gap_percent",
    "build_time_seconds",
    "solve_time_seconds",
    "wall_time_seconds",
    "selected_edges",
    "result_json",
    "log_file",
    "message",
)


@dataclass(frozen=True)
class Row:
    """Una corrida: el resultado del solver más el tiempo total medido aquí."""

    instance: str
    solver: str
    result: SolveResult
    wall_time_seconds: float
    result_json: Path | None


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Ejecuta cada instancia STP con cada solver y resume resultados."
    )
    parser.add_argument(
        "instances",
        nargs="*",
        type=Path,
        help="Rutas de las instancias STP; por defecto, DEFAULT_INSTANCES del script.",
    )
    parser.add_argument(
        "--solvers",
        nargs="+",
        choices=SOLVER_NAMES,
        default=list(SOLVER_NAMES),
        help="Solvers a usar; por defecto, todos.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG,
        help="Archivo TOML; por defecto, configs/default.toml del proyecto.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="Carpeta de salida; por defecto, results/experimentos_<fecha>/.",
    )
    return parser


def _validate(instances: list[Path], config: Path) -> None:
    """Falla con ValueError si hay archivos faltantes o nombres repetidos."""
    missing = [str(path) for path in instances if not path.is_file()]
    if missing:
        raise ValueError(
            "No existen estas instancias: "
            + ", ".join(missing)
            + ". Indícalas como argumentos o edita DEFAULT_INSTANCES."
        )
    if len({path.resolve() for path in instances}) != len(instances):
        raise ValueError("Hay instancias repetidas; deben ser archivos distintos.")
    if len({path.stem for path in instances}) != len(instances):
        raise ValueError(
            "Dos instancias comparten nombre de archivo; los resultados "
            "se sobrescribirían. Renombra una de ellas."
        )
    if not config.is_file():
        raise ValueError(f"No existe el archivo de configuración: {config}.")


def _fmt(value: float | None, digits: int = 2) -> str:
    return f"{value:.{digits}f}" if value is not None else "N/D"


def _run_one(
    instance: Path, solver: SolverName, config: Path, output_dir: Path
) -> Row:
    start = perf_counter()
    try:
        result = solve_instance(instance, solver, config)
    except Exception as exc:  # Un fallo del solver no debe detener el lote.
        result = SolveResult(
            solver=solver,
            status="error",
            message=f"{type(exc).__name__}: {exc}",
        )
    wall_time = perf_counter() - start

    json_path: Path | None = output_dir / f"{instance.stem}_{solver}.json"
    try:
        assert json_path is not None
        result.save_json(json_path)
    except (OSError, ValueError) as exc:
        print(f"  No se pudo guardar {json_path}: {exc}", file=sys.stderr)
        json_path = None
    return Row(instance.name, solver, result, wall_time, json_path)


def _write_csv(rows: list[Row], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for row in rows:
            result = row.result
            values: dict[str, object] = {
                "instance": row.instance,
                "solver": row.solver,
                "status": result.status,
                "has_solution": result.has_solution,
                "objective": result.objective,
                "best_bound": result.best_bound,
                "mip_gap_percent": result.mip_gap_percent,
                "build_time_seconds": result.build_time_seconds,
                "solve_time_seconds": result.solve_time_seconds,
                "wall_time_seconds": round(row.wall_time_seconds, 3),
                "selected_edges": (
                    len(result.selected_edges)
                    if result.selected_edges is not None
                    else None
                ),
                "result_json": row.result_json,
                "log_file": result.log_file,
                "message": result.message,
            }
            writer.writerow({key: "" if v is None else v for key, v in values.items()})


def _print_table(rows: list[Row]) -> None:
    headers = (
        "Instancia",
        "Solver",
        "Estado",
        "Objetivo",
        "Cota",
        "Gap (%)",
        "Resol. (s)",
        "Total (s)",
    )
    table = [
        (
            row.instance,
            row.solver,
            row.result.status,
            _fmt(row.result.objective),
            _fmt(row.result.best_bound),
            _fmt(row.result.mip_gap_percent, 4),
            _fmt(row.result.solve_time_seconds),
            _fmt(row.wall_time_seconds),
        )
        for row in rows
    ]
    lines = [headers, *table]
    widths = [max(len(line[i]) for line in lines) for i in range(len(headers))]
    for line in lines:
        print("  ".join(cell.ljust(width) for cell, width in zip(line, widths)))


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    instances: list[Path] = list(args.instances) or list(DEFAULT_INSTANCES)
    solvers = [cast(SolverName, name) for name in dict.fromkeys(args.solvers)]
    config: Path = args.config
    try:
        _validate(instances, config)
    except ValueError as exc:
        parser.error(str(exc))

    output_dir: Path = args.output_dir or (
        PROJECT_ROOT / "results" / f"experimentos_{datetime.now():%Y%m%d_%H%M%S}"
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    total = len(instances) * len(solvers)
    print(f"Configuración: {config.resolve()}")
    print(f"Salida: {output_dir.resolve()}")
    print(f"{len(instances)} instancias x {len(solvers)} solvers = {total} corridas\n")

    rows: list[Row] = []
    interrupted = False
    try:
        for instance in instances:
            for solver in solvers:
                print(
                    f"[{len(rows) + 1}/{total}] {instance.name} con {solver}...",
                    flush=True,
                )
                row = _run_one(instance, solver, config, output_dir)
                rows.append(row)
                result = row.result
                print(
                    f"  estado={result.status} objetivo={_fmt(result.objective)} "
                    f"gap={_fmt(result.mip_gap_percent, 4)}% "
                    f"tiempo={_fmt(row.wall_time_seconds)}s"
                )
                if result.status == "error" and result.message:
                    print(f"  {result.message}", file=sys.stderr)
    except KeyboardInterrupt:
        interrupted = True
        print("\nEjecución interrumpida por el usuario.", file=sys.stderr)

    if rows:
        summary = output_dir / "summary.csv"
        _write_csv(rows, summary)
        print("\nResumen:")
        _print_table(rows)
        print(f"\nResumen CSV: {summary.resolve()}")

    if interrupted:
        return 130
    failed = any(
        row.result.status == "error" or row.result_json is None for row in rows
    )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
