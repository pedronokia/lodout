"""Testes do trade analyzer -- lucro realizado."""
from __future__ import annotations

import pytest

from lodout import trades


def test_record_trade_pnl_pct_is_0_100(tmp_path):
    """record_trade.pnl_pct retorna 0-100, nao fracao."""
    t = trades.record_trade("AK-47 | Redline", 100.0, 150.0, 1,
                            path=tmp_path / "t.json")
    assert t["pnl_pct"] == pytest.approx(30.43, abs=0.01)


def test_record_trade_profit(tmp_path):
    p = tmp_path / "trades.json"
    t = trades.record_trade("AK-47 | Redline", 200.0, 350.0, 1, path=p)
    assert t["pnl"] == pytest.approx(104.35, abs=0.02)
    assert t["name"] == "AK-47 | Redline"


def test_record_trade_loss(tmp_path):
    p = tmp_path / "trades.json"
    t = trades.record_trade("AWP | Asiimov", 700.0, 600.0, 1, path=p)
    assert t["pnl"] < 0
    assert t["pnl"] == pytest.approx(-178.26, abs=0.02)


def test_record_trade_multiple_qty(tmp_path):
    p = tmp_path / "trades.json"
    t = trades.record_trade("Item", 100.0, 150.0, 3, path=p)
    assert t["cost_total"] == 300.0
    assert t["pnl"] == pytest.approx(91.30, abs=0.02)


def test_record_trade_buy_ts(tmp_path):
    p = tmp_path / "t.json"
    t = trades.record_trade("A", 100.0, 200.0, 1, buy_ts=1000000, path=p)
    assert t["buy_ts"] == 1000000
    assert t["sell_ts"] > 1000000
    days = (t["sell_ts"] - 1000000) / 86400
    assert days > 0


def test_record_trade_notes_tags(tmp_path):
    p = tmp_path / "t.json"
    t = trades.record_trade("Item", 100.0, 200.0, 1,
                            notes="Bom negocio", tags=["profit", "skin"],
                            path=p)
    assert t["notes"] == "Bom negocio"
    assert t["tags"] == ["profit", "skin"]


def test_load_empty(tmp_path):
    assert trades.load_trades(tmp_path / "empty.json") == []


def test_save_trades_oserror_ignored(tmp_path):
    p = tmp_path / "t.json"
    trades.save_trades([{"name": "A"}], path=p)
    p.unlink()
    p.mkdir()
    trades.save_trades([{"name": "B"}], path=p)  # nao crashou
