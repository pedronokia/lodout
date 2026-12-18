"""Replay e avaliação da nota com o livro de ofertas diário
(plans/experimento-liquidez-fila.md)."""
from __future__ import annotations

import pytest

from lodout import replay_liquidez as rp, signals


def _verdict_base():
    return {"spread_verdict": "tight", "book_verdict": "buyer_dominant"}


def _pontos(breakdown, fator):
    return next((b["delta"] for b in breakdown if b["factor"] == fator), None)


def test_regua_padrao_nao_muda_spread_book():
    """Com _REGUA_LIQUIDEZ = None (padrão de produção), nada muda.

    Valores = pesos de 15/12 (spread +14, book +10), mantidos e congelados
    por decisão do usuário em 18/12 até as leituras de ~31/12 e ~14/01."""
    signals._REGUA_LIQUIDEZ = None
    _score, breakdown = signals.enhanced_score(
        _verdict_base(), volume=10, supply=50)
    assert _pontos(breakdown, "spread") == 14
    assert _pontos(breakdown, "book") == 10


def test_regua_v1_so_da_pontos_com_5_vendas_ou_mais():
    signals._REGUA_LIQUIDEZ = rp.REGUAS["V1"]
    try:
        _s, pouco = signals.enhanced_score(_verdict_base(), volume=1, supply=50)
        assert _pontos(pouco, "spread") == 0
        assert _pontos(pouco, "book") == 0
        _s, muito = signals.enhanced_score(_verdict_base(), volume=10, supply=50)
        assert _pontos(muito, "spread") == 14
        assert _pontos(muito, "book") == 10
    finally:
        signals._REGUA_LIQUIDEZ = None


def test_regua_v3_pondera_por_volume():
    signals._REGUA_LIQUIDEZ = rp.REGUAS["V3"]
    try:
        _s, b = signals.enhanced_score(_verdict_base(), volume=5, supply=50)
        assert _pontos(b, "spread") == 7.0
        assert _pontos(b, "book") == 5.0
    finally:
        signals._REGUA_LIQUIDEZ = None


def test_regua_v4_usa_media_diaria():
    signals._REGUA_LIQUIDEZ = rp.REGUAS["V4"]
    try:
        hist = [{"purchases": 0}, {"purchases": 0}]
        _s, b = signals.enhanced_score(_verdict_base(), volume=100,
                                       supply=50, price_history=hist)
        assert _pontos(b, "spread") == 0
        hist = [{"purchases": 10}, {"purchases": 20}]
        _s, b2 = signals.enhanced_score(_verdict_base(), volume=100,
                                        supply=50, price_history=hist)
        assert _pontos(b2, "spread") == 14
    finally:
        signals._REGUA_LIQUIDEZ = None


def test_spearman_conhecido():
    assert rp._spearman([(1, 10), (2, 20), (3, 30)]) == pytest.approx(1.0)
    assert rp._spearman([(1, 30), (2, 20), (3, 10)]) == pytest.approx(-1.0)
    assert rp._spearman([(1, 1), (2, 2)]) is None
    assert rp._spearman([(1, 5), (2, 5), (3, 5)]) is None
    valor = rp._spearman([(1, 1), (1, 2), (3, 3), (4, 4)])
    assert valor is not None and valor > 0


def test_avaliar_mediana_do_top20_e_spearman(monkeypatch):
    # Retornos A=4, 3 e B=1, 2: ordenados pela nota (90, 80, 20, 10).
    series = {
        "A": [("2026-11-01", 10.0, 5), ("2026-11-02", 20.0, 5),
              ("2026-12-01", 50.0, 5), ("2026-12-02", 80.0, 5)],
        "B": [("2026-11-01", 20.0, 5), ("2026-11-02", 40.0, 5),
              ("2026-12-01", 40.0, 5), ("2026-12-02", 120.0, 5)],
    }
    monkeypatch.setattr(rp.fonte_csmarket, "vendas",
                        lambda nome: series[nome])
    notas = {
        "2026-11-01": {"A": {"score": 90, "is_container": False},
                        "B": {"score": 10, "is_container": False}},
        "2026-11-02": {"A": {"score": 80, "is_container": False},
                        "B": {"score": 20, "is_container": False}},
    }
    m = rp.avaliar(notas, horizonte_dias=30)
    assert m["itens_dias"] == 4
    # A nota mais alta tem o maior retorno nos dois dias.
    assert m["spearman"] == pytest.approx(1.0)
    # Retornos {4, 1, 3, 2}: mediana 2,5.
    assert m["top20_mediana_retorno"] == pytest.approx(2.5)
    assert m["top20_itens"] == 4


def test_avaliar_variantes_separa_calibracao_e_confirmacao(monkeypatch):
    chamadas = []

    def _notas(dia, nomes, regua=None):
        chamadas.append(regua)
        return {}
    monkeypatch.setattr(rp, "notas_do_dia", _notas)
    out = rp.avaliar_variantes(["2026-11-01"], ["A", "B"], split_seed=1)
    assert set(out) == {"calibracao", "confirmacao"}
    for grupo in out.values():
        assert set(grupo) == {"V0", "V1", "V2", "V3", "V4"}
    assert chamadas.count(None) == 2  # V0 roda nos dois grupos


def test_notas_do_dia_restaura_regua(monkeypatch):
    """O gancho nunca pode vazar para o comportamento de produção."""
    monkeypatch.setattr(rp.fonte_csmarket, "contexto_do_dia",
                        lambda dia: {"ts": 1.0, "cambio": 5.0, "listagens": {}})
    monkeypatch.setattr(rp.scan_engine, "scan_item", lambda *a, **k: None)
    rp.notas_do_dia("2026-11-01", ["A"], regua=rp.REGUAS["V1"])
    assert signals._REGUA_LIQUIDEZ is None
