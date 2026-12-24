"""Nota mais estável (24/12): spread de 3 dias, histórico completado e
tendência por médias de 3 dias. Desligada por padrão."""
from __future__ import annotations

import time

import pytest

from lodout import _paths, fonte_csmarket as fc, nota_estavel, scan_engine, signals
from lodout.public_site import backtest_diario

DIA = 86400
HOJE = fc._dia_ts("2026-12-15") + 6 * 3600  # 15/12 06:00 UTC


@pytest.fixture
def dados(tmp_path, monkeypatch):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.delenv("LODOUT_NOTA_ESTAVEL", raising=False)
    fc._CONTEXTO.clear()
    fc._RECENTES.clear()
    yield tmp_path
    fc._CONTEXTO.clear()
    fc._RECENTES.clear()


def _lst(ts, bid=1.9, ask=2.0, **kw):
    return {"disponivel": True, "ask": ask, "bid": bid, "anuncios": 50, "encomendas": 60,
            "vendas_24h": 30, "mediana": 2.0, "ts": ts, "busca_ts": ts, **kw}


def _cenario(bids, ate="2026-12-10", preco=lambda d: 2.0, **kw):
    """Vendas diárias até `ate` e uma listagem por dia, a última hoje."""
    fim = fc._dia_ts(ate)
    fc.gravar_vendas("AK", [(time.strftime("%Y-%m-%d", time.gmtime(fim - i * DIA)), preco(-i), 40)
                            for i in range(60)], HOJE)
    for i, bid in enumerate(bids):
        ts = HOJE - (len(bids) - 1 - i) * DIA
        lst = _lst(ts, bid=bid, **kw)
        fc.gravar_livro_do_dia({"AK": lst}, ts)
    fc._CONTEXTO.update(ts=HOJE, cambio=5.0, listagens={"AK": lst})


def _nota():
    fc._RECENTES.clear()
    return scan_engine.scan_item("AK", fonte="csmarket", persistir_historico=False)


def _fatores(r):
    return {b["factor"]: b["delta"] for b in r["breakdown"]}


def test_desligada_nao_muda_nada(dados, monkeypatch):
    _cenario([1.9, 1.9, 1.6])
    monkeypatch.setattr(fc, "_listagens_recentes",
                        lambda ate: (_ for _ in ()).throw(AssertionError("leu o livro")))
    page, _ov = fc.pagina_e_overview("AK")
    assert "spread_pct_estavel" not in page and len(page["price_history"]) == 60
    assert _fatores(_nota())["spread"] == -12


@pytest.mark.parametrize("valor,partes", [
    ("0", set()), ("", set()), ("1", set(nota_estavel.PARTES)),
    ("spread", {"spread"}), ("spread, historico", {"spread", "historico"}), ("x", set())])
def test_chave(monkeypatch, valor, partes):
    monkeypatch.setenv("LODOUT_NOTA_ESTAVEL", valor)
    assert {p for p in nota_estavel.PARTES if nota_estavel.ligada(p)} == partes
    assert nota_estavel.ligada() is bool(partes)


def test_spread_de_um_instante_nao_derruba_a_nota(dados, monkeypatch):
    _cenario([1.9, 1.9, 1.6])  # 5%, 5% e um pico de 20% hoje
    monkeypatch.setenv("LODOUT_NOTA_ESTAVEL", "spread")
    assert "spread" not in _fatores(_nota())
    fc._CONTEXTO.clear()
    _cenario([1.6, 1.6, 1.6])  # 20% nos três dias: continua valendo
    assert _fatores(_nota())["spread"] == -12


def test_foto_repetida_conta_uma_vez_e_dado_velho_sai(dados, monkeypatch):
    monkeypatch.setenv("LODOUT_NOTA_ESTAVEL", "spread")
    _cenario([1.6])
    velha = _lst(HOJE, bid=1.6)
    fc.gravar_livro_do_dia({"AK": velha}, HOJE + DIA)  # a mesma foto no dia seguinte
    fc.gravar_livro_do_dia({"AK": _lst(HOJE - 6 * DIA, bid=1.99)}, HOJE - 6 * DIA)
    fc._RECENTES.clear()
    fc._CONTEXTO.update(ts=HOJE + DIA, listagens={"AK": velha})
    assert len(fc._listagens_recentes(HOJE + DIA)["AK"]) == 2
    page, _ = fc.pagina_e_overview("AK")
    assert page["spread_pct_estavel"] == 20.0


def test_livro_do_futuro_nao_entra(dados):
    _cenario([1.9, 1.9, 1.9])
    assert [l["ts"] for l in fc._listagens_recentes(HOJE - DIA)["AK"]] == [HOJE - 2 * DIA, HOJE - DIA]


def test_historico_completa_so_os_dias_que_faltam(dados, monkeypatch):
    monkeypatch.setenv("LODOUT_NOTA_ESTAVEL", "historico")
    _cenario([1.9] * 7, mediana=2.4)  # listagens de 09 a 15/12, vendas até 10/12
    hist = fc.pagina_e_overview("AK")[0]["price_history"]
    assert len(hist) == 65 and hist[59]["price_median"] == 10.0
    assert [h["price_median"] for h in hist[60:]] == [12.0] * 5
    assert [h["time"] for h in hist[60:]] == [fc._dia_ts(f"2026-12-{d}") for d in range(11, 16)]
    fc._RECENTES.clear()
    fc._CONTEXTO["listagens"] = {"AK": _lst(HOJE, mediana=90.0)}  # 45x: descartada
    assert fc.pagina_e_overview("AK")[0]["price_history"][-1]["price_median"] == 12.0


def _serie(precos, fim=HOJE):
    d0 = int(fim // DIA) - len(precos) + 1
    return [{"time": (d0 + i) * DIA, "price_median": p, "purchases": 5} for i, p in enumerate(precos)]


def test_tendencia_por_media_de_3_dias():
    # Um dia só fora da curva virava "caindo"; na média, estável.
    pico = _serie([10.0] * 9 + [9.5])
    assert signals.tendencia_7d(pico)["verdict"] == "falling"
    assert nota_estavel.tendencia(pico, HOJE)["verdict"] == "stable"
    assert nota_estavel.tendencia(_serie([10 + i / 5 for i in range(10)]), HOJE)["verdict"] == "rising"
    assert nota_estavel.tendencia(_serie([10.0] * 6), HOJE) is None
    # Histórico parado há mais de 4 dias não diz "últimos 7 dias".
    assert nota_estavel.tendencia(_serie([10 + i / 5 for i in range(10)], HOJE - 6 * DIA), HOJE) is None


def test_sem_tendencia_confiavel_o_fator_sai(dados, monkeypatch):
    _cenario([1.9], ate="2026-12-05", preco=lambda d: 2.0 + d * 0.03)
    assert _fatores(_nota())["trend"] == 8
    monkeypatch.setenv("LODOUT_NOTA_ESTAVEL", "tendencia")
    assert "trend" not in _fatores(_nota())


def test_regua_propria_no_para_frente(dados):
    fc.registrar_nota_estavel(1000.0)
    fc.registrar_reserva(500_000.0)  # não apaga a lista da nota estável
    fc.registrar_reserva(500_100.0, por_item=True)
    assert fc.tempos_de_nota_estavel() == [1000.0]
    assert fc.tempos_de_reserva() == [500_000.0]
    r = backtest_diario._regua_da_foto
    assert r(1060.0, "2026-12-25", [], [], [1000.0]) == "nota_estavel"
    assert r(1060.0, "2026-12-25", [1000.0], [], [1000.0]) == "reserva_sem_livro"
    assert r(9000.0, "2026-12-25", [], [], [1000.0]) == "livro_recalibrado_15dez"
