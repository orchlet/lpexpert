# Implementation notes

Implementation details that `arch.md` does not cover. Newest section first.

## Project setup

- Python 3.14 or newer. The virtual environment lives in `.venv` and the package is
  installed editable with pip.
- Packaging: hatchling with a src layout and a `py.typed` marker.
- `orchlet` is not on PyPI, so `pyproject.toml` declares it as a `file://` direct
  reference to its local checkout. If the checkout moves, update the path there and in
  `.pre-commit-config.yaml`.
- Pyright runs in strict mode. The configuration in `pyproject.toml` is also what Pylance
  uses once `.venv` is selected as the interpreter.
- Tests use `unittest` and live in `tests/`.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
pre-commit install

ruff check .
ruff format --check .
pyright --warnings
python -m unittest discover -s tests -v
```

- After changing orchlet, re-run the install command. pip rebuilds it from the checkout.
- Every commit runs `ruff format`, `ruff check`, and `pyright --warnings` through
  pre-commit, each in an isolated environment with pinned versions. Keep the hook
  dependencies aligned with `pyproject.toml`.
