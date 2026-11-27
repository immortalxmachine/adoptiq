"""Database connection: PostgreSQL if DATABASE_URL is set, otherwise a local SQLite file.

All SQL in this project is written to run on BOTH engines (dates are stored as ISO text
'YYYY-MM-DD' so string comparison works the same everywhere).
"""
import os

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from adoptiq.config import ROOT

load_dotenv(ROOT / ".env")  # reads .env if present (gitignored)


def get_engine(url: str | None = None) -> Engine:
    """Return a SQLAlchemy engine. Priority: argument > DATABASE_URL env var > SQLite fallback."""
    url = url or os.getenv("DATABASE_URL") or ""
    if not url:
        db_path = ROOT / "data" / "adoptiq.db"
        db_path.parent.mkdir(parents=True, exist_ok=True)
        url = f"sqlite:///{db_path.as_posix()}"
    return create_engine(url)


def write_table(df: pd.DataFrame, name: str, engine: Engine) -> None:
    """Replace a table with the DataFrame contents.

    Postgres: multi-row INSERTs in chunks (far fewer round trips). SQLite: default executemany (fastest there).
    """
    method = "multi" if engine.dialect.name == "postgresql" else None
    df.to_sql(name, engine, if_exists="replace", index=False, method=method, chunksize=1000)


def read_sql(sql: str, engine: Engine, params: dict | None = None) -> pd.DataFrame:
    """Run a SELECT and return a DataFrame. Use :name placeholders for params."""
    with engine.connect() as conn:
        return pd.read_sql(text(sql), conn, params=params or {})


# Flag columns written by the pipeline. SQLite has no boolean type and returns them as 0/1.
BOOL_COLUMNS = ["renewal_in_window", "renewal_at_risk", "is_open", "sla_breached", "escalated", "adopted"]


def fix_bools(df: pd.DataFrame) -> pd.DataFrame:
    """Turn 0/1 flag columns back into real True/False (no-op on PostgreSQL)."""
    for col in BOOL_COLUMNS:
        if col in df:
            df[col] = df[col].astype(bool)
    return df
