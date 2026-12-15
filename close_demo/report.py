"""Close memo in Markdown: status per entity, open items, group P&L, KPIs."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ENTITIES = ["DE01", "AT01", "CH01"]
PNL_ORDER = ["Revenue", "Cost of goods sold", "Personnel", "Rent", "External services", "Utilities",
             "Depreciation", "Intercompany difference"]


def eur(x: float) -> str:
    return f"{x:,.0f}"


def _table(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for row in df.itertuples(index=False):
        lines.append("| " + " | ".join(str(v) for v in row) + " |")
    return "\n".join(lines)


def headline(marts: dict[str, pd.DataFrame], period: str) -> dict:
    status = marts["mart_close_status"].query("period == @period")
    exc = marts["mart_close_exceptions"].query("period == @period")
    pnl = marts["mart_pnl_group"].query("period == @period").set_index("pnl_line")["amount_eur"]
    kpi = marts["mart_kpis"].query("period == @period").set_index("entity")
    ebit_booked = float(pnl.sum())
    ic_diff = float(pnl.get("Intercompany difference", 0.0))
    return {
        "controls_failed": int((status.status == "fail").sum()),
        "controls_total": len(status),
        "exceptions": len(exc),
        "exception_eur": float(exc.amount_eur.abs().sum()),
        "ebit_booked": ebit_booked,
        "ic_diff": ic_diff,
        "kpi": kpi,
    }


def write(marts: dict[str, pd.DataFrame], period: str, as_of: str, out: Path) -> Path:
    h = headline(marts, period)
    status = marts["mart_close_status"].query("period == @period")
    exc = (marts["mart_close_exceptions"].query("period == @period")
           .assign(abs_eur=lambda d: d.amount_eur.abs())
           .sort_values(["abs_eur", "entity"], ascending=[False, True]))
    pnl = (marts["mart_pnl_group"].query("period == @period").set_index("pnl_line")["amount_eur"]
           .reindex(PNL_ORDER).fillna(0.0))
    kpi = h["kpi"]

    by_entity = (status.groupby("entity")
                 .agg(controls_failed=("status", lambda s: int((s == "fail").sum())),
                      exceptions=("exceptions", "sum"),
                      exception_eur=("exception_amount_eur", "sum"))
                 .reindex(ENTITIES))
    by_entity["days_to_close"] = kpi.reindex(ENTITIES)["days_to_close"].map(
        lambda v: "open" if pd.isna(v) else f"workday {int(v)}")
    by_entity["verdict"] = by_entity.controls_failed.map(lambda n: "ready to sign" if n == 0 else "not ready")

    ent_tbl = pd.DataFrame({
        "Entity": by_entity.index,
        "Controls failed": by_entity.controls_failed.values,
        "Open items": by_entity.exceptions.values,
        "Open amount EUR": [eur(v) for v in by_entity.exception_eur],
        "Close finished": by_entity.days_to_close.values,
        "Verdict": by_entity.verdict.values,
    })
    exc_tbl = pd.DataFrame({
        "Entity": exc.entity,
        "Control": exc.control_name,
        "Item": exc.object_ref,
        "Amount EUR": [eur(v) if v else "-" for v in exc.amount_eur],
        "Finding": exc.detail,
    })
    pnl_tbl = pd.DataFrame({"Line": pnl.index, "EUR": [eur(v) for v in pnl.values]})
    pnl_tbl.loc[len(pnl_tbl)] = ["**EBIT as booked**", f"**{eur(h['ebit_booked'])}**"]
    pnl_tbl.loc[len(pnl_tbl)] = ["EBIT without the intercompany difference", eur(h["ebit_booked"] - h["ic_diff"])]

    g = kpi.loc["GROUP"]
    prev = marts["mart_kpis"].query("period < @period and entity == 'GROUP'").sort_values("period").iloc[-1]
    kpi_tbl = pd.DataFrame({
        "KPI": ["Revenue EUR", "Gross margin", "DSO (days)", "DPO (days)"],
        period: [eur(g.revenue), f"{g.gross_margin_pct:.1%}", f"{g.dso:.1f}", f"{g.dpo:.1f}"],
        prev.period: [eur(prev.revenue), f"{prev.gross_margin_pct:.1%}", f"{prev.dso:.1f}", f"{prev.dpo:.1f}"],
    })

    summary = [
        f"- **{h['controls_failed']} of {h['controls_total']} control checks failed** "
        f"({h['exceptions']} open items, {eur(h['exception_eur'])} EUR in absolute terms). "
        + ("No entity is ready to sign." if (by_entity.controls_failed > 0).all()
           else "Entities with no failed check are ready to sign."),
    ]
    if abs(h["ic_diff"]) > 1:
        summary.append(
            f"- **Group EBIT is {'overstated' if h['ic_diff'] > 0 else 'understated'} by {eur(abs(h['ic_diff']))} EUR**: "
            f"intercompany revenue and expenses do not net out because buyers booked "
            f"{'less' if h['ic_diff'] > 0 else 'more'} than sellers invoiced. Booked EBIT is "
            f"{eur(h['ebit_booked'])} EUR; after the buyers catch up it is {eur(h['ebit_booked'] - h['ic_diff'])} EUR.")
    by_area = exc.groupby("area").agg(n=("abs_eur", "size"), eur=("abs_eur", "sum"))
    parts = {
        "Reconciliation": "reconciliation difference(s) to correct before sign-off",
        "Accuracy": "duplicate supplier invoice(s) to reverse",
        "Completeness": "recurring cost(s) missing, to accrue",
        "Journal review": "journal(s) to review with the preparer (amount = entry size, not an error)",
        "Close calendar": "close task(s) late or still open",
    }
    for area, label in parts.items():
        if area in by_area.index:
            r = by_area.loc[area]
            amount = f", {eur(r.eur)} EUR" if r.eur else ""
            summary.append(f"- {int(r.n)} {label}{amount}.")
    summary.append("- Every item has a named control, an amount and a reference, so the list can be "
                   "assigned and cleared, and the build re-run to show it is clean.")

    text = f"""# Month-end close {period}: status report

Status as of {as_of}. Generated by `python -m close_demo` from synthetic ERP extracts; all figures in EUR
(CHF at the monthly average rate for P&L, closing rate for balances and open items).

## Summary

{chr(10).join(summary)}

## Status by entity

{_table(ent_tbl)}

## Open items, largest first

{_table(exc_tbl)}

## Group P&L {period} after intercompany elimination

{_table(pnl_tbl)}

## KPIs (group)

{_table(kpi_tbl)}

DSO and DPO use the last three months of revenue and purchases. Days to close is the workday on which the
last close task was signed off; it stays open while any task is open.
"""
    path = out / "close_report.md"
    path.write_text(text, encoding="utf-8")
    return path
