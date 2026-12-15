"""Synthetic ERP extracts for a fictional group of three legal entities.

The group makes bicycle components (the same fictional company as the FP&A demo)
and closes its books monthly. The generator writes what a close team would pull
from the ERP: general ledger lines, the receivables and payables subledgers, bank
statements, FX rates, the schedule of recurring costs and the close calendar.

January to October are clean. Into the November close the generator plants a
known set of defects (an interface failure, an intercompany mismatch, a missing
rent invoice, suspicious manual journals, ...) and writes them to
``planted_issues.csv``, so the tests can check that the controls find exactly
those, nothing more and nothing less.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

YEAR = 2026
PERIODS = [f"{YEAR}-{m:02d}" for m in range(1, 12)]
CLOSE_PERIOD = PERIODS[-1]  # the close under review

ENTITIES = pd.DataFrame(
    [
        ("DE01", "Germany", "EUR", 1.00),
        ("AT01", "Austria", "EUR", 0.45),
        ("CH01", "Switzerland", "CHF", 0.30),
    ],
    columns=["entity", "country", "currency", "scale"],
)

ACCOUNTS = pd.DataFrame(
    [
        ("0800", "Fixed assets", "balance", "", ""),
        ("0890", "Accumulated depreciation", "balance", "", ""),
        ("1000", "Bank", "balance", "BANK", ""),
        ("1200", "Trade receivables", "balance", "AR", ""),
        ("1250", "Intercompany receivables", "balance", "IC", ""),
        ("1300", "Inventory", "balance", "", ""),
        ("2000", "Trade payables", "balance", "AP", ""),
        ("2050", "Intercompany payables", "balance", "IC", ""),
        ("2100", "Accrued liabilities", "balance", "", ""),
        ("3000", "Equity", "balance", "", ""),
        ("4000", "Revenue", "pnl", "", "Revenue"),
        ("4100", "Intercompany revenue", "pnl", "IC", "Intercompany revenue"),
        ("5000", "Cost of goods sold", "pnl", "", "Cost of goods sold"),
        ("6000", "Personnel expenses", "pnl", "", "Personnel"),
        ("6100", "Rent", "pnl", "", "Rent"),
        ("6200", "External services", "pnl", "", "External services"),
        ("6300", "Utilities", "pnl", "", "Utilities"),
        ("6500", "Depreciation", "pnl", "", "Depreciation"),
        ("6900", "Intercompany expenses", "pnl", "IC", "Intercompany expenses"),
    ],
    columns=["account", "account_name", "statement", "subledger", "pnl_line"],
)

# Close tasks: (task number, task, due workday after period end)
CLOSE_TASKS = [
    ("T01", "Cut-off of supplier invoices", 1),
    ("T02", "Customer invoicing complete", 1),
    ("T03", "Bank reconciliation", 2),
    ("T04", "Intercompany confirmation", 2),
    ("T05", "Accruals and recurring costs", 3),
    ("T06", "Depreciation run", 3),
    ("T07", "Subledger reconciliations", 3),
    ("T08", "Reporting package", 4),
]

APPROVAL_LIMIT = 50_000  # manual journals at or above need a second approval


@dataclass
class Scenario:
    seed: int = 42
    year: int = YEAR


@dataclass
class _Books:
    rng: np.random.Generator
    gl: list[dict] = field(default_factory=list)
    ar: list[dict] = field(default_factory=list)
    ap: list[dict] = field(default_factory=list)
    bank: list[dict] = field(default_factory=list)
    planted: list[dict] = field(default_factory=list)
    _n: int = 0

    def next_id(self, prefix: str) -> str:
        self._n += 1
        return f"{prefix}{self._n:06d}"

    def post(self, entity, posting_date, source, user, ref, description, lines,
             created_at=None, currency="EUR"):
        """Post one balanced journal entry.

        lines: (account, amount, partner, doc_currency, doc_amount) with amount
        signed debit-positive in local currency. doc_* default to local values.
        """
        total = round(sum(round(l[1], 2) for l in lines), 2)
        if abs(total) > 0.004:
            raise ValueError(f"unbalanced entry {ref}: {total}")
        entry_id = self.next_id("JE")
        if created_at is None:
            created_at = datetime.combine(posting_date, time(9)) + timedelta(
                minutes=int(self.rng.integers(0, 8 * 60)))
        for i, (account, amount, partner, doc_cur, doc_amt) in enumerate(lines, start=1):
            amount = round(amount, 2)
            self.gl.append({
                "entry_id": entry_id,
                "line_no": i,
                "entity": entity,
                "period": posting_date.strftime("%Y-%m"),
                "posting_date": posting_date.isoformat(),
                "created_at": created_at.isoformat(sep=" "),
                "source": source,
                "account": account,
                "partner_id": partner or "",
                "document_ref": ref,
                "doc_currency": doc_cur or currency,
                "doc_amount": round(doc_amt if doc_amt is not None else amount, 2),
                "debit": amount if amount > 0 else 0.0,
                "credit": -amount if amount < 0 else 0.0,
                "user_id": user,
                "description": description,
            })
        return entry_id

    def bank_line(self, entity, booking_date, amount, ref):
        self.bank.append({
            "statement_line_id": self.next_id("BS"),
            "entity": entity,
            "booking_date": booking_date.isoformat(),
            "amount": round(amount, 2),
            "reference": ref,
        })


def _workdays(year: int, month: int) -> list[date]:
    days = calendar.monthrange(year, month)[1]
    return [d for d in (date(year, month, i) for i in range(1, days + 1)) if d.weekday() < 5]


def _workdays_after(d: date, n: int) -> list[date]:
    out, cur = [], d
    while len(out) < n:
        cur += timedelta(days=1)
        if cur.weekday() < 5:
            out.append(cur)
    return out


def _next_workday(d: date) -> date:
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def _non_round(rng, low, high) -> float:
    """An amount with cents that is never a multiple of 1,000."""
    while True:
        a = round(float(rng.uniform(low, high)), 2)
        if a % 1000:
            return a


def fx_rates(rng: np.random.Generator) -> pd.DataFrame:
    """EUR per unit of currency, monthly average and closing rate."""
    rows, rate = [], 1.06
    for p in PERIODS:
        avg = round(rate, 4)
        rate *= 1 + rng.normal(0, 0.006)
        rows += [(p, "EUR", 1.0, 1.0), (p, "CHF", avg, round(rate, 4))]
    return pd.DataFrame(rows, columns=["period", "currency", "avg_rate", "closing_rate"])


def recurring_costs() -> pd.DataFrame:
    rows = []
    for e, cur_scale in [("DE01", 1.0), ("AT01", 0.45), ("CH01", 0.30)]:
        rows += [
            (e, "6100", f"LANDLORD-{e}", "Office and warehouse rent", round(42_800 * cur_scale, 2)),
            (e, "6200", f"AUDITOR-{e}", "Audit fee accrual", round(6_150 * cur_scale, 2)),
            (e, "6300", f"UTILITY-{e}", "Energy and water accrual", round(9_340 * cur_scale, 2)),
        ]
    return pd.DataFrame(rows, columns=["entity", "account", "partner_id", "description", "monthly_amount"])


def generate(s: Scenario | None = None) -> dict[str, pd.DataFrame]:
    s = s or Scenario()
    rng = np.random.default_rng(s.seed)
    b = _Books(rng)
    fx = fx_rates(rng)
    rec = recurring_costs()
    avg = {(r.period, r.currency): r.avg_rate for r in fx.itertuples()}

    planted_month = int(CLOSE_PERIOD[-2:])
    cust_counter, inv_counter = 0, 0

    for e in ENTITIES.itertuples():
        cur, k = e.currency, e.scale
        jan1 = date(s.year, 1, 1)
        b.post(e.entity, jan1, "OPENING", "SYS-MIG", f"OB-{e.entity}", "Opening balance", [
            ("1000", 900_000 * k, None, None, None),
            ("1300", 1_400_000 * k, None, None, None),
            ("0800", 2_600_000 * k, None, None, None),
            ("3000", -4_900_000 * k, None, None, None),
        ], created_at=datetime(s.year - 1, 12, 31, 18), currency=cur)

        for m in range(1, planted_month + 1):
            wd = _workdays(s.year, m)
            last_wd, first_wd = wd[-1], wd[0]
            pick = lambda: wd[int(rng.integers(0, len(wd)))]  # noqa: E731

            # Sales: invoice, cost of goods sold, receipt 30 to 65 days later
            for _ in range(int(160 * k)):
                cust_counter += 1
                cust = f"C-{e.entity[:2]}{int(rng.integers(1, 120)):03d}"
                amt = round(float(rng.lognormal(np.log(7_000), 0.6)), 2)
                cogs = round(amt * float(rng.uniform(0.55, 0.66)), 2)
                d = pick()
                ref = f"AR-{e.entity}-{cust_counter:06d}"
                b.post(e.entity, d, "AR", "SYS-AR", ref, "Customer invoice", [
                    ("1200", amt, cust, None, None), ("4000", -amt, cust, None, None),
                    ("5000", cogs, None, None, None), ("1300", -cogs, None, None, None),
                ], currency=cur)
                b.ar.append({"entity": e.entity, "customer_id": cust, "document_ref": ref,
                             "doc_type": "invoice", "doc_date": d.isoformat(),
                             "due_date": (d + timedelta(days=30)).isoformat(), "amount": amt})
                pay = _next_workday(d + timedelta(days=int(rng.integers(30, 66))))
                if pay <= date(s.year, planted_month, 30) and pay.month <= planted_month:
                    rref = f"RC-{ref[3:]}"
                    b.post(e.entity, pay, "BANK", "SYS-BANK", rref, "Customer receipt", [
                        ("1000", amt, cust, None, None), ("1200", -amt, cust, None, None),
                    ], currency=cur)
                    b.ar.append({"entity": e.entity, "customer_id": cust, "document_ref": rref,
                                 "doc_type": "receipt", "doc_date": pay.isoformat(),
                                 "due_date": "", "amount": -amt})
                    b.bank_line(e.entity, pay, amt, rref)

            # Purchases of material and services: invoice, payment after 30 days
            def purchase(vendor, account, amt, d, description):
                nonlocal inv_counter
                inv_counter += 1
                ref = f"AP-{e.entity}-{inv_counter:06d}"
                vinv = f"{vendor}-{inv_counter:05d}"
                b.post(e.entity, d, "AP", "SYS-AP", ref, description, [
                    (account, amt, vendor, None, None), ("2000", -amt, vendor, None, None),
                ], currency=cur)
                b.ap.append({"entity": e.entity, "vendor_id": vendor, "document_ref": ref,
                             "vendor_invoice_no": vinv, "doc_type": "invoice",
                             "doc_date": d.isoformat(), "amount": amt})
                pay = _next_workday(d + timedelta(days=30))
                if pay.month <= planted_month and pay.year == s.year:
                    pref = f"PY-{ref[3:]}"
                    b.post(e.entity, pay, "BANK", "SYS-BANK", pref, "Supplier payment", [
                        ("2000", amt, vendor, None, None), ("1000", -amt, vendor, None, None),
                    ], currency=cur)
                    b.ap.append({"entity": e.entity, "vendor_id": vendor, "document_ref": pref,
                                 "vendor_invoice_no": vinv, "doc_type": "payment",
                                 "doc_date": pay.isoformat(), "amount": -amt})
                    b.bank_line(e.entity, pay, -amt, pref)
                return ref

            for _ in range(int(110 * k)):
                v = f"V-{int(rng.integers(1001, 1060))}"
                purchase(v, "1300", round(float(rng.lognormal(np.log(6_500), 0.5)), 2), pick(),
                         "Material purchase")
            for _ in range(int(6 * k) + 1):
                v = f"V-{int(rng.integers(2001, 2030))}"
                purchase(v, "6200", _non_round(rng, 800, 14_000), pick(), "External services")

            # Recurring costs: rent by invoice, audit and energy by accrual
            for r in rec[rec.entity == e.entity].itertuples():
                if r.account == "6100":
                    if e.entity == "CH01" and m == planted_month:
                        b.planted.append(dict(control_id="ACCR", entity="CH01",
                                              object_ref=r.partner_id, amount_local=r.monthly_amount,
                                              story="November rent invoice from the landlord never posted"))
                        continue
                    purchase(r.partner_id, r.account, r.monthly_amount, first_wd, r.description)
                else:
                    b.post(e.entity, last_wd, "ACCRUAL", f"ACC-{e.entity}", f"ACR-{e.entity}-{m:02d}-{r.account}",
                           r.description, [
                               (r.account, r.monthly_amount, r.partner_id, None, None),
                               ("2100", -r.monthly_amount, r.partner_id, None, None),
                           ], currency=cur)

            # Payroll and depreciation
            pay_amt = round(260_000 * k * float(rng.uniform(0.98, 1.03)), 2)
            pref = f"PAY-{e.entity}-{m:02d}"
            b.post(e.entity, last_wd, "PAYROLL", "SYS-PAY", pref, "Payroll", [
                ("6000", pay_amt, None, None, None), ("1000", -pay_amt, None, None, None),
            ], currency=cur)
            b.bank_line(e.entity, last_wd, -pay_amt, pref)
            dep = round(2_600_000 * k / 96, 2)
            b.post(e.entity, last_wd, "DEPRECIATION", "SYS-FA", f"DEP-{e.entity}-{m:02d}", "Depreciation run", [
                ("6500", dep, None, None, None), ("0890", -dep, None, None, None),
            ], currency=cur)

            # Manual reclassifications: weekdays, non-round, well below the approval limit
            for j in range(int(rng.integers(2, 5))):
                a = _non_round(rng, 400, 18_000)
                src, dst = ("6200", "6300") if rng.random() < 0.5 else ("6300", "6200")
                b.post(e.entity, pick(), "MANUAL", f"GL-{e.entity}-{1 + j % 2}",
                       f"MJ-{e.entity}-{m:02d}-{j + 1}", "Cost reclassification", [
                           (src, a, None, None, None), (dst, -a, None, None, None),
                       ], currency=cur)

    # Intercompany charges, documented in EUR, booked by seller and buyer
    for m in range(1, planted_month + 1):
        wd = _workdays(s.year, m)
        period = f"{s.year}-{m:02d}"
        charges = [
            ("DE01", "AT01", f"IC-DE01-AT01-{m:02d}", 48_000.00, "Group management fee", wd[-3]),
            ("DE01", "CH01", f"IC-DE01-CH01-{m:02d}", 21_500.00, "Group management fee", wd[-3]),
            ("AT01", "CH01", f"IC-AT01-CH01-{m:02d}", _non_round(rng, 30_000, 60_000), "Wheel sets delivered", wd[-6]),
        ]
        for seller, buyer, ref, eur, desc, d in charges:
            b.post(seller, d, "IC", f"IC-{seller}", ref, desc, [
                ("1250", eur, buyer, "EUR", eur), ("4100", -eur, buyer, "EUR", -eur),
            ])
            booked = eur
            if m == planted_month and ref == f"IC-DE01-AT01-{m:02d}":
                booked = 45_000.00
                b.planted.append(dict(control_id="IC-REC", entity=seller, object_ref=ref,
                                      amount_local=round(eur - booked, 2),
                                      story="AT01 booked the management fee at last year's rate"))
            if m == planted_month and ref == f"IC-DE01-CH01-{m:02d}":
                b.planted.append(dict(control_id="IC-REC", entity=seller, object_ref=ref,
                                      amount_local=eur,
                                      story="CH01 has not booked the November management fee"))
                continue
            buyer_cur = ENTITIES.set_index("entity").loc[buyer, "currency"]
            local = round(booked / avg[(period, buyer_cur)], 2)
            b.post(buyer, d, "IC", f"IC-{buyer}", ref, desc, [
                ("6900", local, seller, "EUR", booked), ("2050", -local, seller, "EUR", -booked),
            ], currency=buyer_cur)

    _plant_november(b, s, planted_month)

    gl = pd.DataFrame(b.gl)
    ar = pd.DataFrame(b.ar)
    ap = pd.DataFrame(b.ap)
    bank = pd.DataFrame(b.bank)
    tasks = close_calendar(rng, s.year, planted_month, b)
    planted = pd.DataFrame(b.planted).assign(period=CLOSE_PERIOD)
    return {
        "entities": ENTITIES.drop(columns="scale"),
        "accounts": ACCOUNTS,
        "gl_lines": gl,
        "ar_items": ar,
        "ap_items": ap,
        "bank_lines": bank,
        "fx_rates": fx,
        "recurring_costs": rec,
        "close_tasks": tasks,
        "planted_issues": planted[["period", "control_id", "entity", "object_ref", "amount_local", "story"]],
    }


def _plant_november(b: _Books, s: Scenario, m: int) -> None:
    wd = _workdays(s.year, m)

    # AR interface failure: invoice in the subledger, never posted to the GL (AT01)
    amt = 18_734.20
    b.ar.append({"entity": "AT01", "customer_id": "C-AT017", "document_ref": "AR-AT01-INTFAIL",
                 "doc_type": "invoice", "doc_date": wd[-2].isoformat(),
                 "due_date": (wd[-2] + timedelta(days=30)).isoformat(), "amount": amt})
    b.planted.append(dict(control_id="AR-REC", entity="AT01", object_ref="1200", amount_local=-amt,
                          story="Invoice in the receivables subledger never reached the ledger"))

    # Manual posting straight to the payables control account (DE01)
    amt = 15_312.40
    b.post("DE01", wd[-4], "MANUAL", "GL-DE01-1", "MJ-DE01-AP-FIX", "Correction supplier balance", [
        ("6200", amt, None, None, None), ("2000", -amt, None, None, None)])
    b.planted.append(dict(control_id="AP-REC", entity="DE01", object_ref="2000", amount_local=amt,
                          story="Manual journal on the payables control account, no subledger document"))

    # Bank: fee on the statement never booked (CH01); receipt keyed with a typo (DE01)
    b.bank_line("CH01", wd[-1], -86.40, "FEE-CH01-2611")
    b.planted.append(dict(control_id="BANK-REC", entity="CH01", object_ref="FEE-CH01-2611",
                          amount_local=86.40, story="Bank fee on the statement, not booked"))
    gl_amt, bank_amt = 12_430.50, 12_340.50
    ref = "RC-DE01-TYPO"
    b.post("DE01", wd[-5], "BANK", "SYS-BANK", ref, "Customer receipt", [
        ("1000", gl_amt, "C-DE044", None, None), ("1200", -gl_amt, "C-DE044", None, None)])
    b.ar.append({"entity": "DE01", "customer_id": "C-DE044", "document_ref": ref, "doc_type": "receipt",
                 "doc_date": wd[-5].isoformat(), "due_date": "", "amount": -gl_amt})
    b.bank_line("DE01", wd[-5], bank_amt, ref)
    b.planted.append(dict(control_id="BANK-REC", entity="DE01", object_ref=ref,
                          amount_local=round(gl_amt - bank_amt, 2),
                          story="Customer receipt keyed as 12,430.50, the bank shows 12,340.50"))

    # Duplicate supplier invoice, posted twice under two document numbers (DE01)
    for i in (1, 2):
        dref = f"AP-DE01-DUP{i}"
        d = wd[3 + 5 * i]
        b.post("DE01", d, "AP", "SYS-AP", dref, "Material purchase", [
            ("1300", 23_418.75, "V-1007", None, None), ("2000", -23_418.75, "V-1007", None, None)])
        b.ap.append({"entity": "DE01", "vendor_id": "V-1007", "document_ref": dref,
                     "vendor_invoice_no": "V-1007-88412", "doc_type": "invoice",
                     "doc_date": d.isoformat(), "amount": 23_418.75})
    b.planted.append(dict(control_id="AP-DUP", entity="DE01", object_ref="V-1007-88412",
                          amount_local=23_418.75, story="Same supplier invoice entered twice"))

    # Suspicious manual journals
    sunday = next(d for d in (date(s.year, m, i) for i in range(15, 29)) if d.weekday() == 6)
    jid = b.post("AT01", sunday, "MANUAL", "GL-AT01-2", "MJ-AT01-WKND", "Cost reclassification", [
        ("6200", 3_412.17, None, None, None), ("6300", -3_412.17, None, None, None)])
    b.planted.append(dict(control_id="JE-WKND", entity="AT01", object_ref=jid, amount_local=3_412.17,
                          story="Manual journal posted on a Sunday"))
    jid = b.post("DE01", wd[-3], "MANUAL", "GL-DE01-2", "MJ-DE01-LIMIT", "Marketing services", [
        ("6200", 49_850.00, None, None, None), ("2100", -49_850.00, None, None, None)])
    b.planted.append(dict(control_id="JE-LIMIT", entity="DE01", object_ref=jid, amount_local=49_850.00,
                          story="Manual journal just under the 50,000 approval limit"))
    jid = b.post("CH01", wd[-2], "MANUAL", "GL-CH01-1", "MJ-CH01-ROUND", "Provision consulting", [
        ("6200", 30_000.00, None, None, None), ("2100", -30_000.00, None, None, None)], currency="CHF")
    b.planted.append(dict(control_id="JE-ROUND", entity="CH01", object_ref=jid, amount_local=30_000.00,
                          story="Large round-amount manual provision"))
    late = _workdays_after(date(s.year, m, 30), 5)[-1]
    jid = b.post("DE01", wd[-1], "ACCRUAL", "ACC-DE01", "ACR-DE01-LATE", "Freight accrual", [
        ("6200", 7_425.60, None, None, None), ("2100", -7_425.60, None, None, None)],
        created_at=datetime.combine(late, time(11, 20)))
    b.planted.append(dict(control_id="JE-LATE", entity="DE01", object_ref=jid, amount_local=7_425.60,
                          story="November accrual created after the ledger cut-off (workday 3)"))


def close_calendar(rng, year: int, last_month: int, b: _Books) -> pd.DataFrame:
    rows = []
    for m in range(1, last_month + 1):
        month_end = date(year, m, calendar.monthrange(year, m)[1])
        wds = _workdays_after(month_end, 10)
        for e in ENTITIES.entity:
            for no, task, due in CLOSE_TASKS:
                task_id = f"{year}-{m:02d}-{e}-{no}"
                done_wd = due - int(rng.random() < 0.3) if due > 1 else due
                done = datetime.combine(wds[done_wd - 1], time(int(rng.integers(8, 17)), int(rng.integers(0, 60))))
                if m == last_month and (e, no) == ("CH01", "T03"):
                    done = datetime.combine(wds[5], time(15, 40))  # workday 6, due workday 2
                    b.planted.append(dict(control_id="CAL-LATE", entity=e, object_ref=task_id,
                                          amount_local=0.0, story="Bank reconciliation signed off on workday 6"))
                if m == last_month and (e, no) == ("AT01", "T04"):
                    done = None
                    b.planted.append(dict(control_id="CAL-LATE", entity=e, object_ref=task_id,
                                          amount_local=0.0, story="Intercompany confirmation still open"))
                rows.append({"task_id": task_id, "period": f"{year}-{m:02d}", "entity": e, "task_no": no,
                             "task": task, "due_workday": due,
                             "completed_at": done.isoformat(sep=" ") if done else ""})
    return pd.DataFrame(rows)


def write(tables: dict[str, pd.DataFrame], raw_dir: Path) -> None:
    raw_dir.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_csv(raw_dir / f"{name}.csv", index=False)
