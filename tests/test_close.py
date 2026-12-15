"""The controls must find exactly the planted defects: no misses, no false positives."""

from __future__ import annotations

import pandas as pd
import pytest

from close_demo import data
from close_demo.pipeline import build

PERIOD = data.CLOSE_PERIOD


@pytest.fixture(scope="session", params=[42, 7])
def built(request, tmp_path_factory):
    return build(seed=request.param, build_dir=tmp_path_factory.mktemp(f"seed{request.param}"))


def _keys(df: pd.DataFrame) -> set[tuple]:
    return set(zip(df.control_id, df.entity, df.object_ref))


def test_generator_entries_balance():
    gl = data.generate(data.Scenario(seed=3))["gl_lines"]
    imbalance = (gl.debit - gl.credit).groupby(gl.entry_id).sum().abs().max()
    assert imbalance < 0.005


def test_generator_is_deterministic():
    a = data.generate(data.Scenario(seed=11))["gl_lines"]
    b = data.generate(data.Scenario(seed=11))["gl_lines"]
    pd.testing.assert_frame_equal(a, b)


def test_controls_find_exactly_the_planted_issues(built):
    exc = built.marts["mart_close_exceptions"]
    found = _keys(exc[exc.period == PERIOD])
    planted = _keys(built.planted)
    assert found - planted == set(), "false positives"
    assert planted - found == set(), "missed defects"


def test_clean_months_have_no_exceptions(built):
    exc = built.marts["mart_close_exceptions"]
    assert set(exc.period) == {PERIOD}


def test_exception_amounts_match_the_plant(built):
    exc = built.marts["mart_close_exceptions"].set_index(["control_id", "entity", "object_ref"])
    for p in built.planted.itertuples():
        got = float(exc.loc[(p.control_id, p.entity, p.object_ref), "amount_local"])
        assert got == pytest.approx(p.amount_local, abs=0.01), p.story


def test_intercompany_difference_equals_open_ic_items(built):
    pnl = built.marts["mart_pnl_group"]
    diff = pnl[(pnl.period == PERIOD) & (pnl.pnl_line == "Intercompany difference")].amount_eur.iloc[0]
    exc = built.marts["mart_close_exceptions"]
    ic = exc[(exc.period == PERIOD) & (exc.control_id == "IC-REC")].amount_eur.sum()
    assert diff == pytest.approx(ic, abs=1.0)
    clean = pnl[(pnl.period < PERIOD) & (pnl.pnl_line == "Intercompany difference")].amount_eur
    assert clean.abs().max() < 1.0  # only translation rounding in clean months


def test_status_counts_agree_with_exception_list(built):
    st = built.marts["mart_close_status"]
    exc = built.marts["mart_close_exceptions"]
    assert st.exceptions.sum() == len(exc)
    assert (st[st.period < PERIOD].status == "pass").all()
