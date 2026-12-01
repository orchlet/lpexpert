# Lessons

- `Import "orchlet" could not be resolved` from the Pyright CLI although `.venv` is
  correct: the CLI resolves imports through `python3` on `PATH`, not through the
  interpreter that launched it. Activate the venv first, or pass `--pythonpath`.
