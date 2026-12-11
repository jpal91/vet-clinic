"""Paths to the repository's data/ and sql/ folders, used by the generator and ETL."""

from pathlib import Path

# src/vet_clinic/data.py -> the repository root.
_base_path = Path(__file__).resolve().parents[2]
DATA_PATH = _base_path / "data"
SQL_PATH = _base_path / "sql"
