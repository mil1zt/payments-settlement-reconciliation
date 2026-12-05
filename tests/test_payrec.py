import os
import sys
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from payrec.__main__ import run  # noqa: E402
from payrec.sql_checks import run_sql  # noqa: E402

EXPECTED = {
    "Marked paid in store, payment never captured": 4,
    "Customer charged more than once": 3,
    "Refund in gateway, not recorded in store": 5,
    "Refund recorded in store, never processed": 2,
    "Captured amount differs from order value": 2,
    "Chargeback deducted, not known to store": 3,
}


@pytest.fixture(scope="module")
def res(tmp_path_factory):
    return run(os.path.join(ROOT, "data"), os.path.join(ROOT, "config.json"), str(tmp_path_factory.mktemp("out")))


@pytest.fixture(scope="module")
def sql():
    return run_sql()


def test_every_planted_order_issue_found(res):
    counts = res["exc"].issue.value_counts().to_dict()
    assert counts == EXPECTED


def test_settlement_report_is_internally_consistent(res):
    assert res["scheck"].difference.abs().sum() < 0.01


def test_fee_overcharge_only_on_cards_16_to_20_nov(res):
    over = res["fees"][res["fees"].excess_fee > 0.005]
    assert set(over.method) == {"Card"}
    assert over.created_at.dt.day.between(16, 20).all()


def test_bank_statuses(res):
    s = res["brec"].status.value_counts().to_dict()
    assert s["Short credit - claim from gateway"] == 1
    assert "Not received - chase gateway" not in s


def test_receivable_fully_explained(res):
    assert abs(res["pos"]["difference"]) < 0.01


def test_journal_entries_balance(res):
    for _, _, lines in res["J"]:
        assert round(sum(d for _, d, _ in lines), 2) == round(sum(c for _, _, c in lines), 2)


def test_sql_agrees_with_python(res, sql):
    assert sql["01_order_exceptions"].issue.value_counts().to_dict() == EXPECTED
    assert sql["02_settlement_recompute"].difference.abs().sum() < 0.01
    assert len(sql["03_fee_overcharges"]) == int((res["fees"].excess_fee > 0.005).sum())
    py = res["brec"].status.value_counts().to_dict()
    assert sql["04_settlement_vs_bank"].status.value_counts().to_dict() == py
