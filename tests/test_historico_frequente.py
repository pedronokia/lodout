"""Renovação do histórico antes dos 7 dias (24/12, desligada) e o replay sem
dado do futuro."""
from __future__ import annotations

import pytest

from lodout import _paths, fonte_csmarket as fc, fonte_skinstrack as fs, precos_lojas
from lodout import replay_liquidez, scan_engine, signals

DIA = 86400
AGORA = fc._dia_ts("2026-12-24") + 12 * 3600


@pytest.fixture
def dados(tmp_path, monkeypatch):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(signals, "_VOLUME_PATH", tmp_path / "volume_history.json")
    monkeypatch.setattr(signals, "_SUPPLY_PATH", tmp_path / "supply_history.json")
    monkeypatch.setattr(signals, "_DEFAULT_PATH", tmp_path / "item_history.json")
    signals.limpar_cache_metricas()
    monkeypatch.setenv("LODOUT_CSMARKET_KEY", "x")
    monkeypatch.delenv("LODOUT_CSMARKET_HIST_DIAS", raising=False)
    monkeypatch.setattr(fc.time, "sleep", lambda s: None)
    monkeypatch.setattr(fs, "cotacao_ptax", lambda agora=None: 5.0)
    monkeypatch.setattr(fc, "creditos_restantes", lambda: 15000)
    monkeypatch.setattr(precos_lojas, "sobra_do_mes", lambda: 1000)
    fc._CONTEXTO.clear()
    yield tmp_path
    fc._CONTEXTO.clear()
    signals.limpar_cache_metricas()


def _lst(**kw):
    return {"disponivel": True, "ask": 2.0, "bid": 1.9, "anuncios": 50, "encomendas": 60,
            "vendas_24h": 30, "mediana": 2.0, "ts": AGORA - 60, **kw}


def _ciclo(monkeypatch, idades, status=200, listagem=None):
    """Itens com o histórico buscado há N dias; devolve quem renovou, em ordem."""
    pedidos = []
    for nome, dias in idades.items():
        fc.gravar_vendas(nome, [("2026-12-10", 2.0, 5)], AGORA - dias * DIA)

    def vendas(nome, inicio):
        pedidos.append(nome)
        return status, ([("2026-12-23", 2.0, 5)] if status == 200 else None)
    monkeypatch.setattr(fc, "buscar_vendas", vendas)
    monkeypatch.setattr(fc, "buscar_listagem", lambda n: (200, listagem or _lst()))
    fc.preparar(list(idades), AGORA)
    return pedidos


def test_padrao_segue_semanal(dados, monkeypatch):
    assert fc.historico_dias() == 7 and not fc.historico_frequente()
    assert _ciclo(monkeypatch, {"A": 6.9, "B": 7.1, "C": 2.0}) == ["B"]


@pytest.mark.parametrize("valor,dias", [("2", 2), ("0", 1), ("30", 7), ("x", 7), ("nan", 7), ("", 7)])
def test_limites_da_chave(monkeypatch, valor, dias):
    monkeypatch.setenv("LODOUT_CSMARKET_HIST_DIAS", valor)
    assert fc.historico_dias() == dias


def test_a_cada_2_dias_o_mais_velho_primeiro_e_so_com_a_sobra(dados, monkeypatch):
    monkeypatch.setenv("LODOUT_CSMARKET_HIST_DIAS", "2")
    idades = {"A": 1.0, "B": 1.99, "C": 5.0, "D": 8.0, "E": 3.0}
    # D pela renovação semanal; C, E e B pela sobra, sem repetir D.
    monkeypatch.setattr(precos_lojas, "sobra_do_mes", lambda: 2)
    assert _ciclo(monkeypatch, idades) == ["D", "C", "E"]
    assert fc._ler_estado()["ultimo_ciclo"]["historicos"] == 3
    monkeypatch.setattr(precos_lojas, "sobra_do_mes", lambda: 0)
    assert _ciclo(monkeypatch, {"F": 3.0}) == []


def test_fonte_parada_ou_limite_nao_gasta_com_historico_cedo(dados, monkeypatch):
    monkeypatch.setenv("LODOUT_CSMARKET_HIST_DIAS", "2")
    idades = {f"I{i}": 3.0 for i in range(8)}
    velha = _lst(ts=AGORA - 5 * DIA)
    assert _ciclo(monkeypatch, idades, listagem=velha) == []
    assert _ciclo(monkeypatch, {f"J{i}": 3.0 for i in range(8)}, status=429) == ["J0"]


def test_replay_nao_ve_o_futuro_nem_grava(dados, monkeypatch):
    dia = "2026-12-15"
    ts = fc._dia_ts(dia) + 6 * 3600
    fc.gravar_vendas("AK", [(f"2026-12-{d:02d}", 2.0 if d < 15 else 9.0, 5)
                            for d in range(1, 25)], AGORA)
    fc.gravar_livro_do_dia({"AK": _lst(ts=ts, busca_ts=ts)}, ts)
    fc._gravar_json(fc._arq_estado(), {"cambio_ultimo": 5.0})
    fc._gravar_json(signals._VOLUME_PATH, {"AK": [{"ts": ts, "value": 30}, {"ts": AGORA, "value": 999}]})
    antes = {p: p.read_bytes() for p in dados.rglob("*.json")}
    fc._CONTEXTO.update(ts=1.0)
    visto = {}
    real = scan_engine.signals.enhanced_score

    def espia(*a, **kw):
        visto.update(kw)
        return real(*a, **kw)
    monkeypatch.setattr(scan_engine.signals, "enhanced_score", espia)
    assert "AK" in replay_liquidez.notas_do_dia(dia, ["AK"])
    assert len(visto["price_history"]) == 14
    assert {p["price_median"] for p in visto["price_history"]} == {10.0}
    assert [v["value"] for v in visto["volume_history"]] == [30]
    assert {p: p.read_bytes() for p in dados.rglob("*.json")} == antes
    assert fc._CONTEXTO == {"ts": 1.0}
