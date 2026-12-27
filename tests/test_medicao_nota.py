"""Medição da nota dentro de cada dia (27/12): só mede, e só no /admin."""
import json

import pytest

from lodout.public_site import backtest_diario, medicao_nota as m

D = 86400
T0 = 1_796_000_000 - 1_796_000_000 % D


def _linhas(dia, deslocamento=0.0, sinal=1, n=60):
    return [{"name": f"Item {i:02d}", "score": i, "ts": T0 + dia * D,
             "dia": f"2026-12-{dia + 1:02d}", "regua": "r",
             "retorno_pct": sinal * i * 0.1 + deslocamento} for i in range(n)]


def test_queda_geral_do_mercado_nao_conta_contra_a_nota():
    # Dia 0 sobe tudo 50, dia 1 cai tudo 50: dentro do dia a ordem é perfeita.
    r = m.medir(_linhas(0, 50) + _linhas(1, -50), {}, 7)
    assert r["dias"] == 2 and r["acerto_medio"] == 1.0
    assert r["dias_acerto_positivo"] == 2
    assert r["regras"]["nota"]["vantagem_media"] == pytest.approx(2.0, abs=0.1)
    assert r["regras"]["nota"]["dias_a_frente"] == 2
    assert r["regras"]["nota"]["cobriu_taxa_pct"] == 50


def test_nota_ao_contrario_aparece_negativa():
    r = m.medir(_linhas(0, sinal=-1), {}, 7)
    assert r["acerto_medio"] == -1.0 and r["regras"]["nota"]["vantagem_media"] < 0


def test_dia_com_poucos_itens_fica_de_fora():
    assert m.medir(_linhas(0, n=39), {}, 7) == {}


def test_dias_seguidos_sao_um_periodo_so():
    linhas = [r for d in range(10) for r in _linhas(d)]
    assert m.medir(linhas, {}, 30)["janelas"] == 1
    assert m.medir(linhas, {}, 7)["janelas"] == 2


def test_pistas_nao_olham_o_futuro():
    serie = [(T0 + d * D, 100.0 + d, 5) for d in range(-40, 1)]
    futuro = serie + [(T0 + D, 9999.0, 10**6)]
    assert m._pistas(futuro, T0 + 3600) == m._pistas(serie, T0 + 3600)
    p = m._pistas(serie, T0 + 3600)
    assert p["mais_subiram_30d"] > 0 and p["mais_vendidos"] == 35
    # Série parada há mais de 5 dias não vira pista.
    assert m._pistas(serie, T0 + 10 * D) == {}


def test_preco_baixo_so_no_dia_nao_vira_queda():
    serie = [(T0 + d * D, 100.0, 5) for d in range(-40, 0)] + [(T0, 10.0, 1)]
    assert m._pistas(serie, T0 + 3600)["mais_cairam_30d"] == 0


def test_regra_simples_usa_a_serie_guardada():
    linhas = _linhas(0)
    # Quem mais vende é quem mais subiu.
    series = {r["name"]: [(T0 - D, 10.0, r["score"] + 1)] for r in linhas}
    r = m.medir(linhas, series, 7)["regras"]
    assert r["mais_vendidos"]["vantagem_media"] == r["nota"]["vantagem_media"]


def test_troca_do_top20_so_entre_dias_vizinhos_da_mesma_regua():
    a = {f"i{k}" for k in range(20)}
    b = {f"i{k}" for k in range(5, 25)}
    top = {"2026-12-01": a, "2026-12-02": b, "2026-12-04": a, "2026-12-05": b}
    regua = {"2026-12-01": "x", "2026-12-02": "x", "2026-12-04": "x", "2026-12-05": "y"}
    assert m.troca_top(top, regua) == {"pares_de_dias": 1, "media_pct": 25, "pior_pct": 25}
    assert m.troca_top({}, {}) == {}


def test_para_frente_traz_a_medicao_e_falha_nela_nao_derruba(monkeypatch, tmp_path):
    from lodout import fonte_csmarket
    monkeypatch.setattr(fonte_csmarket, "_arq_historico", lambda: tmp_path / "h.sqlite3")
    monkeypatch.setattr(fonte_csmarket, "_arq_livro_diario", lambda: tmp_path / "l.sqlite3")
    from lodout.public_site import notas_historico
    t0 = fonte_csmarket._dia_ts("2026-12-01")
    dia = lambda t: backtest_diario.time.strftime("%Y-%m-%d", backtest_diario.time.gmtime(t))
    for i in range(45):
        fonte_csmarket.gravar_vendas(f"Item {i:02d}", [
            (dia(t0 + d * D), 100 + d * i * 0.01, 5) for d in range(-40, 20)], 0.0)
    for d in range(4):
        ts = t0 + d * D + 15 * 3600
        notas_historico.gravar_snapshot({"ts": ts, "items": [
            {"name": f"Item {i:02d}", "score": i, "position": 45 - i}
            for i in range(45)]}, agora=ts)
    r = backtest_diario.teste_para_frente([], 7, agora=t0 + 19 * D)
    assert r["dia_a_dia"]["dias"] == 4 and r["dia_a_dia"]["acerto_medio"] > 0.9
    assert r["dia_a_dia"]["troca_top20"]["media_pct"] == 0
    assert "mais_subiram_30d" in r["dia_a_dia"]["regras"]
    monkeypatch.setattr(m, "medir", lambda *a: 1 / 0)
    r = backtest_diario.teste_para_frente([], 7, agora=t0 + 19 * D)
    assert r["pares"] == 180 and "dia_a_dia" not in r


def test_so_o_admin_ve(monkeypatch):
    import time

    from lodout.public_site import server
    medida = {**m.medir(_linhas(0), {}, 7),
              "troca_top20": {"pares_de_dias": 3, "media_pct": 30, "pior_pct": 45}}
    dados = {"para_frente": {"7": {"pares": 60, "dia_a_dia": medida}}}
    monkeypatch.setattr(backtest_diario, "ler", lambda: dados)
    monkeypatch.setattr(server, "_ADMIN_PASSWORD_HASH", "hash-teste-admin")
    app = server.create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    publico = c.get("/api/health").get_json()["backtest"]
    assert publico["para_frente"]["7"] == {"pares": 60}
    with c.session_transaction() as sess:
        sess["admin"] = time.time()
    html = c.get("/admin").get_data(as_text=True)
    assert "A nota separa os itens? 7 dias depois" in html
    assert "Maior nota" in html and "+2.0 pontos" in html
    assert "1 período independente" in html and "30% em média, 45% no pior dia" in html
    assert c.get("/admin/saude").get_json()["backtest"]["para_frente"]["7"]["dia_a_dia"]
