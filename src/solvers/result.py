"""Resultado reutilizable después de cerrar los recursos nativos del solver."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal

from src.model_data import Edge

SolveStatus = Literal[
    "optimal",
    "infeasible",
    "infeasible_or_unbounded",
    "unbounded",
    "time_limit",
    "interrupted",
    "stopped",
    "error",
]


@dataclass(frozen=True)
class SolveResult:
    """Datos sin objetos del SDK. Un gap relativo no disponible queda en None."""

    solver: Literal["gurobi", "cplex"]
    status: SolveStatus
    native_status: int | None = None
    objective: float | None = None
    best_bound: float | None = None
    mip_gap: float | None = None
    selected_edges: tuple[Edge, ...] | None = None
    build_time_seconds: float | None = None
    solve_time_seconds: float | None = None
    log_file: Path | None = None
    message: str | None = None

    @property
    def has_solution(self) -> bool:
        """La selección vacía es válida; None indica que no hay incumbent."""
        return self.selected_edges is not None

    @property
    def mip_gap_percent(self) -> float | None:
        return self.mip_gap * 100 if self.mip_gap is not None else None

    def to_dict(self) -> dict[str, object]:
        """Devuelve datos serializables, incluyendo gap en porcentaje."""
        data = asdict(self)
        data["log_file"] = str(self.log_file) if self.log_file is not None else None
        data["has_solution"] = self.has_solution
        data["mip_gap_percent"] = self.mip_gap_percent
        return data

    def save_json(self, path: Path) -> Path:
        """Guarda completo antes de reemplazar el destino, si ya existe.

        El temporal se crea en el mismo directorio y se elimina ante errores.
        Los fallos de guardado se propagan; el resultado en memoria se conserva.
        """
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=path.parent,
                prefix=f".{path.name}.",
                suffix=".tmp",
                delete=False,
            ) as stream:
                temporary = Path(stream.name)
                json.dump(
                    self.to_dict(),
                    stream,
                    ensure_ascii=False,
                    allow_nan=False,
                    indent=2,
                )
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            assert temporary is not None
            os.replace(temporary, path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        return path
