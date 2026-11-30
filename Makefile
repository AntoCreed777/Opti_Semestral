.DEFAULT_GOAL := help
.PHONY: help format lint typecheck test check run experiments

help: ## Muestra esta ayuda
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

format: ## Formatea el código con ruff
	uv run ruff format .

lint: ## Revisa el código con ruff
	uv run ruff check .

typecheck: ## Verifica tipos con mypy
	uv run mypy src/

test: ## Corre los tests
	uv run pytest -v

check: format lint typecheck test ## Corre todo: format, lint, typecheck y tests

run: ## Ejecuta la aplicación
	uv run python -m src.main

experiments: ## Corre los experimentos: make experiments INSTANCES="a.stp b.stp c.stp"
	uv run --extra gurobi --extra cplex python scripts/run_experiments.py $(INSTANCES)
