"""Generate the ERP extracts, build the dbt project on DuckDB and read the marts back."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

import duckdb
import pandas as pd

from . import data

DBT_DIR = Path(__file__).resolve().parent.parent / "close_dbt"
MARTS = ["mart_close_status", "mart_close_exceptions", "mart_control_results",
         "mart_pnl_group", "mart_pnl_by_entity", "mart_kpis"]


@dataclass
class Build:
    build_dir: Path
    db_path: Path
    marts: dict[str, pd.DataFrame]
    planted: pd.DataFrame


def run_dbt(build_dir: Path, raw_dir: Path, db_path: Path, extra_vars: dict | None = None) -> None:
    from dbt.cli.main import dbtRunner

    os.environ["CLOSE_DUCKDB"] = db_path.as_posix()
    dbt_vars = {"raw_dir": raw_dir.resolve().as_posix(), **(extra_vars or {})}
    args = [
        "build",
        "--project-dir", str(DBT_DIR),
        "--profiles-dir", str(DBT_DIR),
        "--target-path", str(build_dir / "dbt_target"),
        "--log-path", str(build_dir / "dbt_logs"),
        "--vars", json.dumps(dbt_vars),
        "--quiet",
    ]
    res = dbtRunner().invoke(args)
    if not res.success:
        raise RuntimeError(f"dbt build failed: {res.exception or 'see ' + str(build_dir / 'dbt_logs')}")


def build(seed: int = 42, build_dir: Path = Path("build")) -> Build:
    build_dir = build_dir.resolve()
    raw_dir = build_dir / "raw"
    db_path = build_dir / "close.duckdb"
    tables = data.generate(data.Scenario(seed=seed))
    data.write(tables, raw_dir)
    if db_path.exists():
        db_path.unlink()
    run_dbt(build_dir, raw_dir, db_path)
    with duckdb.connect(str(db_path)) as con:
        marts = {m: con.sql(f"select * from {m}").df() for m in MARTS}
    return Build(build_dir, db_path, marts, tables["planted_issues"])
