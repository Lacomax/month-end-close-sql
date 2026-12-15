"""Close cockpit: one static HTML page built from the marts (Plotly loaded from its CDN)."""

from __future__ import annotations

import html
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.offline import get_plotlyjs_version

from .report import ENTITIES, PNL_ORDER, eur, headline

SERIES = {"DE01": "#257de0", "AT01": "#f47230", "CH01": "#00b894", "GROUP": "#191919"}
GOOD, CRITICAL = "#0aac23", "#dc3c3d"
PLOTLY_JS = get_plotlyjs_version()
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"

CSS = """
:root { --ink:#191919; --ink2:#666; --line:#e6e6e6; --surface:#fff; --page:#f6f6f4;
        --good:#0aac23; --critical:#dc3c3d; }
* { box-sizing: border-box; }
body { margin:0; background:var(--page); color:var(--ink);
       font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; }
main { max-width:1180px; margin:0 auto; padding:28px 24px 48px; }
header h1 { font-size:22px; margin:0 0 4px; }
header p { margin:0; color:var(--ink2); }
.grid { display:grid; gap:16px; margin-top:18px; }
.tiles { grid-template-columns:repeat(6,1fr); }
.two { grid-template-columns:1.25fr 1fr; }
.card { background:var(--surface); border:1px solid var(--line); border-radius:10px; padding:16px 18px; overflow-x:auto; min-width:0; }
.card h2 { font-size:14px; margin:0 0 10px; }
.tile .label { color:var(--ink2); font-size:12px; }
.tile .value { font-size:26px; font-weight:650; margin-top:4px; font-variant-numeric:tabular-nums; }
.tile .sub { color:var(--ink2); font-size:12px; margin-top:2px; }
table { border-collapse:collapse; width:100%; font-variant-numeric:tabular-nums; }
th, td { text-align:left; padding:6px 8px; border-bottom:1px solid var(--line); vertical-align:top; }
th { font-size:12px; color:var(--ink2); font-weight:600; }
td.num, th.num { text-align:right; }
.st { display:inline-flex; align-items:center; gap:5px; font-size:12px; white-space:nowrap; }
.st i { display:inline-block; width:16px; height:16px; border-radius:50%; color:#fff; font-style:normal;
        font-size:11px; line-height:16px; text-align:center; font-weight:700; }
.st.pass i { background:var(--good); } .st.fail i { background:var(--critical); }
.st.fail { font-weight:600; }
tr.total td { font-weight:650; border-top:2px solid var(--ink); }
tr.flag td { color:var(--critical); font-weight:600; }
.note { color:var(--ink2); font-size:12px; margin-top:8px; }
@media (max-width:900px) { .tiles { grid-template-columns:repeat(2,1fr); } .two { grid-template-columns:1fr; } }
"""


def _status_cell(n: int, amount: float) -> str:
    if n == 0:
        return '<span class="st pass"><i>&#10003;</i>pass</span>'
    amt = f", {eur(amount)} EUR" if amount else ""
    return f'<span class="st fail"><i>&#10005;</i>{n} open{amt}</span>'


def _layout(fig: go.Figure, title: str, height: int = 300) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(size=14, color=INK), x=0, xanchor="left"),
        height=height, margin=dict(l=8, r=16, t=40, b=8),
        paper_bgcolor="white", plot_bgcolor="white",
        font=dict(family="system-ui, Segoe UI, sans-serif", size=12, color=INK2),
        legend=dict(orientation="h", y=-0.15, x=0),
        hovermode="x unified",
    )
    fig.update_xaxes(showgrid=False, linecolor=GRID, ticks="")
    fig.update_yaxes(gridcolor=GRID, zeroline=False)
    return fig


def _month_label(p: str) -> str:
    return pd.Timestamp(p + "-01").strftime("%b")


def build(marts: dict[str, pd.DataFrame], period: str, as_of: str, out: Path) -> Path:
    h = headline(marts, period)
    kpi_all = marts["mart_kpis"]
    g = h["kpi"].loc["GROUP"]
    prev = kpi_all.query("period < @period and entity == 'GROUP'").sort_values("period").iloc[-1]

    def delta(cur, before, fmt, unit=""):
        d = cur - before
        return f"{'+' if d >= 0 else ''}{fmt(d)}{unit} vs {_month_label(prev.period)}"

    days = "open" if pd.isna(g.days_to_close) else f"WD {int(g.days_to_close)}"
    open_entities = [e for e in ENTITIES if pd.isna(h["kpi"].loc[e, "days_to_close"])]
    tiles = [
        ("Revenue", f"{g.revenue / 1e6:.2f}m", delta(g.revenue / 1e6, prev.revenue / 1e6, lambda x: f"{x:.2f}", "m")),
        ("Gross margin", f"{g.gross_margin_pct:.1%}",
         delta(g.gross_margin_pct * 100, prev.gross_margin_pct * 100, lambda x: f"{x:.1f}", " pt")),
        ("DSO", f"{g.dso:.0f} days", delta(g.dso, prev.dso, lambda x: f"{x:.1f}")),
        ("DPO", f"{g.dpo:.0f} days", delta(g.dpo, prev.dpo, lambda x: f"{x:.1f}")),
        ("Close finished", days, ("waiting for " + ", ".join(open_entities)) if open_entities else "all signed off"),
        ("Open items", f"{h['exceptions']}", f"{eur(h['exception_eur'])} EUR, {h['controls_failed']} checks failed"),
    ]
    tiles_html = "".join(
        f'<div class="card tile"><div class="label">{html.escape(a)}</div><div class="value">{html.escape(b)}</div>'
        f'<div class="sub">{html.escape(c)}</div></div>' for a, b, c in tiles)

    # Close cockpit matrix: control x entity
    st = marts["mart_close_status"].query("period == @period")
    controls = st.drop_duplicates("control_id")[["control_id", "control_name", "area"]]
    rows = []
    for c in controls.itertuples():
        cells = []
        for e in ENTITIES:
            r = st[(st.control_id == c.control_id) & (st.entity == e)].iloc[0]
            cells.append(f"<td>{_status_cell(int(r.exceptions), float(r.exception_amount_eur))}</td>")
        rows.append(f"<tr><td>{html.escape(c.control_name)}<div class='note' style='margin:0'>"
                    f"{html.escape(c.area)} · {c.control_id}</div></td>{''.join(cells)}</tr>")
    cockpit = (f"<table><thead><tr><th>Control</th>{''.join(f'<th>{e}</th>' for e in ENTITIES)}</tr></thead>"
               f"<tbody>{''.join(rows)}</tbody></table>")

    # Open items
    exc = (marts["mart_close_exceptions"].query("period == @period")
           .assign(a=lambda d: d.amount_eur.abs()).sort_values(["a", "entity"], ascending=[False, True]))
    exc_rows = "".join(
        f"<tr><td>{r.entity}</td><td>{html.escape(r.control_name)}</td><td>{html.escape(r.object_ref)}</td>"
        f"<td class='num'>{eur(r.amount_eur) if r.amount_eur else '-'}</td><td>{html.escape(r.detail)}</td></tr>"
        for r in exc.itertuples())
    exc_html = (f"<table><thead><tr><th>Entity</th><th>Control</th><th>Item</th><th class='num'>EUR</th>"
                f"<th>Finding</th></tr></thead><tbody>{exc_rows}</tbody></table>")

    # Group P&L
    pnl = (marts["mart_pnl_group"].query("period == @period").set_index("pnl_line")["amount_eur"]
           .reindex(PNL_ORDER).fillna(0.0))
    pnl_rows = "".join(
        f"<tr class='{'flag' if k == 'Intercompany difference' and abs(v) > 1 else ''}'>"
        f"<td>{k}</td><td class='num'>{eur(v)}</td></tr>" for k, v in pnl.items())
    pnl_rows += f"<tr class='total'><td>EBIT as booked</td><td class='num'>{eur(h['ebit_booked'])}</td></tr>"
    pnl_rows += (f"<tr><td>EBIT once buyers book their intercompany charges</td>"
                 f"<td class='num'>{eur(h['ebit_booked'] - h['ic_diff'])}</td></tr>")
    pnl_html = f"<table><thead><tr><th>Line</th><th class='num'>EUR</th></tr></thead><tbody>{pnl_rows}</tbody></table>"

    # Charts
    grp = kpi_all.query("entity == 'GROUP'").sort_values("period")
    x = [_month_label(p) for p in grp.period]
    f1 = go.Figure()
    f1.add_trace(go.Scatter(x=x, y=grp.revenue / 1e6, name="Revenue", mode="lines+markers",
                            line=dict(color=SERIES["DE01"], width=2), marker=dict(size=7),
                            hovertemplate="%{y:.2f}m EUR"))
    f1.add_trace(go.Scatter(x=x, y=grp.gross_margin / 1e6, name="Gross margin", mode="lines+markers",
                            line=dict(color=SERIES["AT01"], width=2), marker=dict(size=7),
                            hovertemplate="%{y:.2f}m EUR"))
    _layout(f1, "Group revenue and gross margin, EUR m")
    f1.update_yaxes(rangemode="tozero")

    f2 = go.Figure()
    for e in ENTITIES:
        d = kpi_all.query("entity == @e").sort_values("period")
        f2.add_trace(go.Scatter(x=[_month_label(p) for p in d.period], y=d.days_to_close, name=e,
                                mode="lines+markers", line=dict(color=SERIES[e], width=2), marker=dict(size=7),
                                hovertemplate="workday %{y}"))
    f2.add_hline(y=4, line=dict(color=INK2, width=1, dash="dot"))
    _layout(f2, "Days to close (workday of the last sign-off; dotted: target workday 4)")
    f2.update_yaxes(range=[0, 7], dtick=1)

    f3 = go.Figure()
    for e in ENTITIES:
        d = kpi_all.query("entity == @e").sort_values("period").iloc[2:]
        f3.add_trace(go.Scatter(x=[_month_label(p) for p in d.period], y=d.dso, name=e, mode="lines+markers",
                                line=dict(color=SERIES[e], width=2), marker=dict(size=7),
                                hovertemplate="%{y:.1f} days"))
    _layout(f3, "DSO by entity, days")

    charts = [fig.to_html(full_html=False, include_plotlyjs=False, div_id=f"chart-{i}",
                          config={"displayModeBar": False})
              for i, fig in enumerate((f1, f2, f3), start=1)]
    note_open = (f"<p class='note'>{', '.join(open_entities)} has no November point: a close task is still "
                 f"open.</p>" if open_entities else "")

    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Close cockpit {period}</title>
<script src="https://cdn.plot.ly/plotly-{PLOTLY_JS}.min.js" charset="utf-8"></script>
<style>{CSS}</style></head>
<body><main>
<header><h1>Month-end close {period}: close cockpit</h1>
<p>Fictional bicycle components group, three entities (DE01, AT01, CH01). Status as of {as_of}.
Synthetic data; EUR.</p></header>
<section class="grid tiles">{tiles_html}</section>
<section class="grid two">
  <div class="card"><h2>Control status by entity</h2>{cockpit}</div>
  <div class="card"><h2>Group P&amp;L after intercompany elimination</h2>{pnl_html}
    <p class="note">An intercompany difference means sellers and buyers disagree: group profit is misstated by
    that amount until the open intercompany items are cleared.</p>
    {charts[0]}</div>
</section>
<section class="grid"><div class="card"><h2>Open items, largest first</h2>{exc_html}</div></section>
<section class="grid two">
  <div class="card">{charts[1]}{note_open}</div>
  <div class="card">{charts[2]}</div>
</section>
</main></body></html>
"""
    path = out / "dashboard.html"
    path.write_text(page, encoding="utf-8")
    return path
