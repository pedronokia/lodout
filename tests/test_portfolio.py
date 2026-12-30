"""Testes do portfolio fee-aware -- a matematica honesta da taxa do Steam."""
from __future__ import annotations

import pytest

from lodout import portfolio


def test_net_proceeds_and_break_even():
    # taxa 15%: listo a 115 -> recebo 100; pra receber 100 de volta, listo a 115
    assert portfolio.net_proceeds(115.0) == pytest.approx(100.0)
    assert portfolio.break_even_price(100.0) == pytest.approx(115.0)


def test_position_pnl_pct_is_0_100():
    """pnl_pct retorna 0-100, nao fracao."""
    d = portfolio.position_pnl(cost=100.0, current_price=150.0)
    assert d["pnl_pct"] == pytest.approx(30.44, abs=0.001)


def test_evaluate_portfolio_pnl_pct_is_0_100():
    """totals.pnl_pct retorna 0-100, nao fracao."""
    positions = [{"name": "AK", "cost": 100.0, "quantity": 1}]
    res = portfolio.evaluate_portfolio(positions, lambda n: 150.0)
    assert res["totals"]["pnl_pct"] == pytest.approx(30.44, abs=0.001)


def test_position_que_PARECE_lucro_mas_e_prejuizo():
    # paguei 100, "vale" 110 -> parece +10. Mas recebo 110/1.15 = 95.65 -> -4.35
    d = portfolio.position_pnl(cost=100.0, current_price=110.0)
    assert d["market"] == pytest.approx(110.0)
    assert d["net_if_sold"] == pytest.approx(95.65, abs=0.01)
    assert d["pnl"] == pytest.approx(-4.35, abs=0.01)
    assert d["status"] == "loss"                      # a verdade
    assert d["break_even"] == pytest.approx(115.0)    # precisa vender a 115+


def test_position_lucro_real():
    # paguei 100, vale 150 -> recebo 130.44 (a Steam arredonda cada taxa para baixo) -> +30.44 de fato
    d = portfolio.position_pnl(cost=100.0, current_price=150.0)
    assert d["pnl"] == pytest.approx(30.44, abs=0.001)
    assert d["status"] == "profit"


def test_position_com_quantidade():
    d = portfolio.position_pnl(cost=10.0, current_price=11.5, quantity=4)
    assert d["cost_total"] == pytest.approx(40.0)
    assert d["net_if_sold"] == pytest.approx(40.0, abs=0.01)  # 11.5/1.15*4 = 40
    assert d["status"] == "even"


def test_evaluate_portfolio_totais_e_sem_preco():
    positions = [
        {"name": "AK", "cost": 100.0, "quantity": 1},
        {"name": "AWP", "cost": 700.0, "quantity": 1},
        {"name": "SemPreco", "cost": 5.0, "quantity": 1},
    ]
    prices = {"AK": 150.0, "AWP": 805.0, "SemPreco": None}
    res = portfolio.evaluate_portfolio(positions, lambda n: prices[n])
    by = {r["name"]: r for r in res["rows"]}
    assert by["SemPreco"]["pnl"] is None
    # totais ignoram o item sem preco
    assert res["totals"]["cost"] == pytest.approx(800.0)
    # AK: net 130.44 (+30.44) ; AWP: net 700.0 (even)
    assert res["totals"]["net_if_sold"] == pytest.approx(130.44 + 700.0, abs=0.001)
    assert res["totals"]["pnl"] == pytest.approx(30.44, abs=0.001)


@pytest.mark.parametrize("preco,vendedor", [
    (0.02, 0.0), (0.03, 0.01), (0.05, 0.03), (0.10, 0.08), (0.22, 0.19), (1.47, 1.29),
    (10.0, 8.70), (11.5, 10.0), (21.34, 18.57), (22.67, 19.72)])
def test_recebe_segue_o_arredondamento_da_steam(preco, vendedor):
    """Exemplos publicados por virtwave.com, steamstat.io e csrated.com (30/12)."""
    assert portfolio.recebe(preco) == vendedor


def test_recebe_e_o_maior_valor_que_cabe_no_preco():
    def comprador(r):
        return r + max(1, r // 20) + max(1, r // 10)
    for total in list(range(3, 3000)) + [99_999, 1_234_567]:
        r = round(portfolio.recebe(total / 100) * 100)
        assert comprador(r) <= total < comprador(r + 1), total
