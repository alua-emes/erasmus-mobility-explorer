# Legacy exploration scripts

These pandas scripts come from the initial exploratory phase (5 November 2026).
They are **not part of the Docker pipeline** and are not used by the notebook,
the SQL analysis or the benchmarks. They are kept for the development history.

- `inspect_data.py`, `profile_data.py`: first look at the raw CSV (writes `docs/data_inventory.csv`).
- `prepare_data.py`: writes `data/processed/mobility_clean.csv` and intermediate tables.
- `validate_data.py`, `build_analysis_tables.py`: read `mobility_clean.csv`; run `prepare_data.py` first.
- `annual_validation.csv`: annual totals **including domestic flows**
  (e.g. 164,241 in 2014). The project's annual figures (164,107 in 2014) are
  international only, so the two tables intentionally differ.

Run from the repository root, e.g. `uv run python legacy/prepare_data.py`.
