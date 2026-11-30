"""Configuración común de una resolución, sin dependencias de los solvers."""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass, fields
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib


@dataclass(frozen=True)
class SolveConfig:
    """Parámetros compartidos; mip_gap es una razón, no un porcentaje.

    La pertenencia de root a los terminales se valida al preparar el modelo.
    Construir o cargar la configuración no crea archivos ni directorios.
    """

    time_limit_seconds: float = 60.0
    mip_gap: float = 0.0001
    threads: int = 1
    seed: int = 0
    root: int | None = None
    log_directory: Path = Path("logs")

    def __post_init__(self) -> None:
        for name in ("time_limit_seconds", "mip_gap"):
            value = getattr(self, name)
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError(f"{name} debe ser un número finito.")
        if self.time_limit_seconds <= 0:
            raise ValueError("time_limit_seconds debe ser positivo.")
        if self.mip_gap < 0:
            raise ValueError("mip_gap no puede ser negativo.")
        if type(self.threads) is not int or self.threads < 1:
            raise ValueError("threads debe ser un entero positivo.")
        if type(self.seed) is not int or not 0 <= self.seed <= 2_000_000_000:
            raise ValueError("seed debe ser un entero entre 0 y 2000000000.")
        if self.root is not None and (type(self.root) is not int or self.root < 1):
            raise ValueError("root debe ser un identificador entero positivo.")
        if not isinstance(self.log_directory, Path):
            raise ValueError("log_directory debe ser un pathlib.Path.")
        object.__setattr__(self, "log_directory", self.log_directory.resolve())


def load_config(path: Path) -> SolveConfig:
    """Lee TOML y resuelve log_directory respecto del archivo recibido.

    Las claves omitidas usan los valores predeterminados de SolveConfig.
    Los errores de lectura, sintaxis y validación se propagan al llamador.
    """
    path = Path(path).resolve()
    with path.open("rb") as stream:
        values = tomllib.load(stream)
    unknown = set(values) - {field.name for field in fields(SolveConfig)}
    if unknown:
        raise ValueError(f"Parámetros desconocidos: {', '.join(sorted(unknown))}.")
    directory = values.get("log_directory", "logs")
    if not isinstance(directory, str) or not directory.strip():
        raise ValueError("log_directory debe ser una ruta de texto no vacía.")
    values["log_directory"] = path.parent / directory
    return SolveConfig(**values)
