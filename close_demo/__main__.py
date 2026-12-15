"""Run the whole close: generate ERP extracts, build the dbt project, write report and cockpit.

    python -m close_demo [--seed 42] [--out reports] [--build build]
"""

from __future__ import annotations

import argparse
from pathlib import Path

from . import dashboard, report
from .data import CLOSE_PERIOD
from .pipeline import build

AS_OF = "2026-12-10"


def main(argv: list[str] | None = None) -> Path:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, default=Path("reports"))
    parser.add_argument("--build", type=Path, default=Path("build"),
                        help="working folder for raw extracts, the DuckDB file and dbt artefacts")
    args = parser.parse_args(argv)

    b = build(seed=args.seed, build_dir=args.build)
    args.out.mkdir(parents=True, exist_ok=True)
    for name in ("mart_close_status", "mart_close_exceptions", "mart_kpis", "mart_pnl_group"):
        df = b.marts[name].sort_values([c for c in ("period", "entity", "control_id", "pnl_line") if c in b.marts[name]])
        df.to_csv(args.out / f"{name.removeprefix('mart_')}.csv", index=False, float_format="%.2f")

    path = report.write(b.marts, CLOSE_PERIOD, AS_OF, args.out)
    dash = dashboard.build(b.marts, CLOSE_PERIOD, AS_OF, args.out)
    print(f"Report written to {path.as_posix()}")
    print(f"Cockpit written to {dash.as_posix()}")
    return path


if __name__ == "__main__":
    main()
