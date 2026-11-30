"""Interfaz de consola para resolver instancias y consultar estadísticas."""

from __future__ import annotations

import argparse
import pprint
import sys
from pathlib import Path
from uuid import uuid4

from src.const import GRAPHS
from src.load_graph import load_graph_from_file
from src.runner import DEFAULT_CONFIG, PROJECT_ROOT, SOLVER_NAMES, solve_instance
from src.solvers.result import SolveResult
from src.statistics import calculate_statistics, calculate_statistics_group_graphs


def _statistics() -> None:
    statistics_group: dict[str, list[float]] = {
        "percentage_terminal_nodes": [],
        "density": [],
    }
    for graph_file in GRAPHS:
        print(f"Loading graph from file: {graph_file}")
        graph = load_graph_from_file(graph_file)

        print(f"Graph: {graph.name}")
        print(f"Description: {graph.description}")
        print(f"Number of nodes: {graph.n_nodes}")
        print(f"Number of edges: {graph.n_edges}")
        print(f"Number of terminal nodes: {graph.n_terminals}")
        print(f"Density: {graph.density:.2f}")
        print("Statistics (pretty):")
        statistics = calculate_statistics(graph)
        pprint.pprint(statistics, sort_dicts=False)
        print("\n", "-" * 40, "\n", sep="")

        statistics_group["percentage_terminal_nodes"].append(
            statistics["percentage_terminal_nodes"]
        )
        statistics_group["density"].append(graph.density)

    pprint.pprint(calculate_statistics_group_graphs(statistics_group), sort_dicts=False)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Resuelve el modelo de Steiner.")
    commands = parser.add_subparsers(dest="command")
    solve = commands.add_parser("solve", help="Resuelve una instancia STP.")
    solve.add_argument("instance", type=Path, help="Ruta de la instancia STP.")
    solve.add_argument("--solver", required=True, choices=SOLVER_NAMES)
    solve.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG,
        help="Archivo TOML; por defecto, configs/default.toml del proyecto.",
    )
    solve.add_argument(
        "--output",
        type=Path,
        help="JSON de salida; por defecto, un archivo único en results/.",
    )
    commands.add_parser("stats", help="Muestra las estadísticas existentes de data/.")
    return parser


def _display(result: SolveResult) -> None:
    values = {
        "Solver": result.solver,
        "Estado": result.status,
        "Solución factible": "sí" if result.has_solution else "no",
        "Objetivo": result.objective,
        "Mejor cota": result.best_bound,
        "MIPGap (%)": result.mip_gap_percent,
        "Tiempo de construcción (s)": result.build_time_seconds,
        "Tiempo de resolución (s)": result.solve_time_seconds,
        "Aristas seleccionadas": (
            len(result.selected_edges) if result.selected_edges is not None else None
        ),
        "Log": result.log_file,
    }
    for label, value in values.items():
        print(f"{label}: {value if value is not None else 'N/D'}")
    if result.message:
        print(
            result.message, file=sys.stderr if result.status == "error" else sys.stdout
        )


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada invocable con una lista explícita de argumentos."""
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    try:
        if args.command == "stats":
            _statistics()
            return 0
        if args.output is not None and args.output.resolve() in {
            args.instance.resolve(),
            args.config.resolve(),
        }:
            parser.error("--output no puede reemplazar la instancia ni el TOML.")
        result = solve_instance(args.instance, args.solver, args.config)
        print(f"Instancia: {args.instance.absolute()}")
        print(f"Configuración: {args.config.absolute()}")
        _display(result)
        output = args.output or (
            PROJECT_ROOT
            / "results"
            / f"{args.instance.stem}_{args.solver}_{uuid4().hex}.json"
        )
        try:
            result.save_json(output)
        except (OSError, ValueError) as exc:
            print(
                f"No se pudo guardar el resultado en {output}: {exc}", file=sys.stderr
            )
            return 1
        print(f"Resultado JSON: {output.resolve()}")
        return {"error": 1, "interrupted": 130}.get(result.status, 0)
    except KeyboardInterrupt:
        print("Ejecución interrumpida por el usuario.", file=sys.stderr)
        return 130
    except (OSError, ValueError, IndexError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
