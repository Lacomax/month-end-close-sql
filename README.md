# Month-end close in SQL: reconciliations, journal review and a close cockpit

A small, complete example of how a controlling team can run the checks of a
monthly close as code: from raw ERP extracts to a list of open items, a status
per entity and control, a group P&L after intercompany elimination and a close
cockpit, rebuilt with one command. The checks are SQL models in
[dbt](https://www.getdbt.com/) on [DuckDB](https://duckdb.org/); Python
generates the data and writes the report.

**All data is synthetic.** It describes a fictional bicycle components group
(the same company as in [fpa-variance-forecast](https://github.com/Lacomax/fpa-variance-forecast))
with three legal entities: DE01 and AT01 in EUR, CH01 in CHF. The two demos
generate their figures independently, so the numbers do not tie out between
them. No real company data is used.

![Close cockpit](reports/figures/cockpit_top.png)

The top of the close cockpit; the [full page](reports/figures/dashboard.png) adds the open-item list and the trends.

## The idea

January to October are clean. Into the November close the generator plants
fourteen defects a close team meets in real life: an interface failure between
subledger and ledger, an intercompany charge the buyer booked at the wrong
amount, a rent invoice that never arrived, a bank fee nobody booked, a
duplicate supplier invoice, manual journals that should be looked at, and
close tasks signed off late. It writes them to a list, and the tests check
that the controls find **exactly** those: no misses, no false positives, the
right amount, for two different random draws.

The generated report for the sample data is in
[`reports/close_report.md`](reports/close_report.md). Its summary:

- 13 of 33 control checks failed, with 14 open items. No entity is ready to sign.
- **Group EBIT is overstated by 24,500 EUR**: two intercompany charges do not
  net out in the consolidation, because one buyer booked less than invoiced
  and another has not booked at all.
- 6 reconciliation differences to correct before sign-off (58,727 EUR), 1
  duplicate supplier invoice to reverse, 1 rent invoice missing, 4 journals
  to review with the preparer, 2 close tasks late or still open.

The intercompany point is the one that matters most to a CFO. Every entity
can look fine on its own while the group result is wrong.

## Controls

| Control | Question | Model |
|---|---|---|
| AR-REC, AP-REC | Does the receivables and payables subledger agree with its ledger control account at month end? | [`ctl_ar_reconciliation`](close_dbt/models/controls/ctl_ar_reconciliation.sql), [`ctl_ap_reconciliation`](close_dbt/models/controls/ctl_ap_reconciliation.sql) |
| BANK-REC | Is every bank movement booked with the same amount, and every booking on the statement? | [`ctl_bank_reconciliation`](close_dbt/models/controls/ctl_bank_reconciliation.sql) |
| IC-REC | Did seller and buyer book each intercompany document with the same amount (in document currency)? | [`ctl_intercompany`](close_dbt/models/controls/ctl_intercompany.sql) |
| ACCR | Does every scheduled recurring cost (rent, audit fee, energy) have a posting in the period? | [`ctl_recurring_costs`](close_dbt/models/controls/ctl_recurring_costs.sql) |
| AP-DUP | Was the same supplier invoice entered twice? | [`ctl_duplicate_invoices`](close_dbt/models/controls/ctl_duplicate_invoices.sql) |
| JE-WKND, JE-LIMIT, JE-ROUND, JE-LATE | Manual journals on weekends, just under the 50,000 approval limit, large and round; any entry created after the cut-off on workday 3 | [`ctl_journal_review`](close_dbt/models/controls/ctl_journal_review.sql) |
| CAL-LATE | Was every close task signed off by its due workday? | [`ctl_close_calendar`](close_dbt/models/controls/ctl_close_calendar.sql) |

Thresholds (tolerance, approval limit, cut-off workday, status date) are dbt
variables in [`dbt_project.yml`](close_dbt/dbt_project.yml), so a team can set
its own without touching the SQL.

## How it is built

```
ERP extracts (CSV)  ->  staging    ->  intermediate      ->  controls        ->  marts
gl_lines, ar_items,     typed views    balances, entries,    one model per       control_results, close_status,
ap_items, bank_lines,                  workday calendar      control, every      close_exceptions, pnl_by_entity,
fx_rates, close_tasks                                        item pass or fail   pnl_group, kpis
```

Two kinds of tests, deliberately kept apart:

- **Structural tests** are dbt tests and must pass, or the build stops: every
  journal entry balances, every trial balance nets to zero, keys are unique,
  every account and entity exists, every currency has a rate for every period.
  If these fail, the data cannot be trusted at all.
- **Control findings** are data, not test failures. A reconciliation break is
  the normal result of a close in progress, so it lands as a row in
  `mart_close_exceptions` with an amount and a reference, to be assigned and
  cleared. The build stays green; the cockpit shows red.

Every control model returns every item it checked, not only the failures, so
the status shows "86 bank movements checked at CH01, 1 open" rather than just "1 open".
Amounts are translated to EUR at the closing rate for open items and balances,
and at the monthly average rate for the P&L.

The Python tests ([`tests/test_close.py`](tests/test_close.py)) run the whole
build for seeds 42 and 7 and check that the exceptions equal the planted
defects, that the clean months have none, that the intercompany difference in
the group P&L equals the open intercompany items, and that the status counts
agree with the exception list.

## Run it

Python 3.11 or later (CI runs on 3.11, 3.12 and 3.13).

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m close_demo             # writes build/ (extracts, DuckDB file) and reports/
python -m close_demo --seed 7    # a different random draw with the same defects
pytest -q
```

To work on the SQL directly, run dbt against the generated extracts:

```bash
cd close_dbt
dbt build --profiles-dir . --vars '{"raw_dir": "../build/raw"}'
```

Outputs:

| Path | Content |
|---|---|
| `reports/close_report.md` | the close status report |
| `reports/dashboard.html` | the close cockpit (open in a browser; charts load Plotly from its CDN) |
| `reports/close_exceptions.csv` | the open items, for assignment in Excel or a ticket system |
| `reports/close_status.csv` | status per period, entity and control |
| `reports/kpis.csv`, `reports/pnl_group.csv` | KPIs per entity and group, group P&L |
| `build/close.duckdb` | every model, for queries or a BI tool |

## What this does not do

- Public holidays are not in the workday calendar; weekends are.
- Journal review rules flag entries for a conversation, they do not prove an
  error. The amount shown for them is the size of the entry, not a misstatement.
- There is no FX revaluation of open items and no currency translation
  difference in equity; CHF figures are translated, not revalued.
- Real ERP extracts need more work in staging (encodings, sign conventions,
  document types). The point here is the shape: typed staging, one model per
  control, findings as data.

## License

MIT, see [LICENSE](LICENSE).
