"""Modo reserva visto por quem usa o site (20/12, pedido do usuário).

A foto de nota tirada pela reserva sai sem a fila de encomendas e sem as
vendas do dia: ela fica fora da média do Ranking de consistência e é
marcada no gráfico do item. Nada aqui muda nota gravada.
"""
from __future__ import annotations

import pytest

from lodout import scan_store
from lodout.public_site import notas_historico, reserva
from lodout.public_site.server import create_app

DIA = 86400.0
AGORA = 20_000 * DIA + 18 * 3600  # meio da tarde UTC: 1 coleta por dia de Brasília


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _salva_scan(tmp_path, monkeypatch, resultados):
    original = scan_store.load_last_scan
    p = tmp_path / "scanner_last.json"
    scan_store.save_last_scan("Facas", resultados, path=p)
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: original(path=p))


def _grava(ts, itens):
    notas_historico.gravar_snapshot(
        {"ts": ts, "items": [{"name": n, "score": s, "position": i + 1}
                             for i, (n, s) in enumerate(itens)]},
        agora=AGORA)


def _reserva_em(monkeypatch, tss):
    reserva.limpar_cache()
    monkeypatch.setattr("lodout.fonte_csmarket.tempos_de_reserva", lambda: list(tss))


def test_ranking_consistente_tira_os_dias_da_reserva(monkeypatch):
    tss = [AGORA - d * DIA for d in range(9, -1, -1)]  # 10 dias, 1 foto por dia
    reserva_ts = tss[-2:]                              # os 2 últimos pela reserva
    for ts in tss:
        na_reserva = ts in reserva_ts
        _grava(ts, [("Forte", 30 if na_reserva else 90), ("Constante", 70)])
    _reserva_em(monkeypatch, [t + 60 for t in reserva_ts])  # folga: segundos depois da foto

    res = notas_historico.ranking_consistente(30, agora=AGORA)
    por_nome = {i["name"]: i for i in res["itens"]}
    assert res["modo"] == "media"
    assert res["dias_reserva"] == 2 and res["fotos_reserva"] == 2
    assert res["coletas"] == 8
    # Sem os 2 dias da reserva a média do "Forte" é a dos 8 dias normais.
    assert por_nome["Forte"]["media"] == 90.0
    assert por_nome["Constante"]["media"] == 70.0


def test_ranking_consistente_sem_marca_de_reserva_nao_muda(monkeypatch):
    tss = [AGORA - d * DIA for d in range(9, -1, -1)]
    for ts in tss:
        _grava(ts, [("A", 60)])
    _reserva_em(monkeypatch, [])
    res = notas_historico.ranking_consistente(30, agora=AGORA)
    assert res["dias_reserva"] == 0 and res["coletas"] == 10
    assert res["itens"][0]["media"] == 60.0


def test_item_que_so_aparece_na_reserva_sai_da_lista(monkeypatch):
    tss = [AGORA - d * DIA for d in range(9, -1, -1)]
    reserva_ts = tss[-4:]
    for ts in tss:
        itens = [("Sempre", 50)]
        if ts in reserva_ts:
            itens.append(("So na reserva", 95))
        _grava(ts, itens)
    _reserva_em(monkeypatch, reserva_ts)
    res = notas_historico.ranking_consistente(30, agora=AGORA)
    nomes = [i["name"] for i in res["itens"]]
    assert "So na reserva" not in nomes and "Sempre" in nomes


def test_nada_e_apagado_do_banco(monkeypatch):
    tss = [AGORA - d * DIA for d in range(9, -1, -1)]
    for ts in tss:
        _grava(ts, [("A", 60)])
    _reserva_em(monkeypatch, tss[-3:])
    notas_historico.ranking_consistente(30, agora=AGORA)
    assert len(notas_historico.serie("A", 30, agora=AGORA)) == 10


def test_ranking_diz_quantos_dias_ficaram_fora(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "A", "score": 60, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []}])
    falso = {"modo": "media", "itens": [], "coletas": 6, "desde": AGORA - 7 * DIA,
             "dias_reserva": 2, "fotos_reserva": 2}
    monkeypatch.setattr(notas_historico, "ranking_consistente",
                        lambda *a, **k: dict(falso))
    body = client.get("/ranking").data.decode("utf-8")
    assert "2 dias de coleta sem a fila de encomendas ficaram fora da média." in body
    client.set_cookie("pref_idioma", "en")
    body = client.get("/ranking").data.decode("utf-8")
    assert "2 collection days without the buy order queue were left out of the average." in body


def test_grafico_marca_o_dia_da_reserva_sem_mudar_a_nota():
    from lodout.public_site import charts
    pontos = [
        {"day": "2026-12-17", "label": "17/12", "price": 2.0, "score": 70},
        {"day": "2026-12-18", "label": "18/12", "price": 2.1, "score": 55, "reserva": True},
        {"day": "2026-12-19", "label": "19/12", "price": 2.2, "score": 60},
    ]
    svg = charts.dual_history_chart_svg(pontos)
    assert svg.count('class="grafico-duplo-reserva"') == 1
    assert "18/12 · Preço: R$ 2,10 · Nota: 55 · Nota sem a fila de encomendas" in svg
    assert "Nota: 70</title>" in svg and "Nota: 60</title>" in svg
    sem = charts.dual_history_chart_svg([{k: v for k, v in p.items() if k != "reserva"}
                                         for p in pontos])
    assert "grafico-duplo-reserva" not in sem
    assert "style=" not in svg


def test_pagina_do_item_legenda_so_com_dia_de_reserva(client, monkeypatch, tmp_path):
    nome = "AK-47 | Teste (Field-Tested)"
    _salva_scan(tmp_path, monkeypatch, [
        {"name": nome, "score": 60, "price": 10.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []}])
    agora = notas_historico.time.time()
    tss = [agora - d * DIA for d in range(4, -1, -1)]
    for i, ts in enumerate(tss):
        notas_historico.gravar_snapshot(
            {"ts": ts, "items": [{"name": nome, "score": 50 + i, "position": 1}]},
            agora=agora)
    from urllib.parse import quote
    url = "/item/" + quote(nome)
    _reserva_em(monkeypatch, [])
    body = client.get(url).data.decode("utf-8")
    assert "Dia sem a fila de encomendas" not in body
    assert "grafico-duplo-reserva" not in body
    _reserva_em(monkeypatch, [tss[-2]])
    body = client.get(url).data.decode("utf-8")
    assert "Dia sem a fila de encomendas: nota incompleta" in body
    assert "grafico-duplo-reserva" in body
    assert "1 dia do gráfico teve nota sem a fila de encomendas" in body


def test_ranking_mostra_nome_da_nota_e_selo_do_dado(client, monkeypatch, tmp_path):
    """Polimento de 20/12: nota de hoje e média com o nome (forte/neutra/
    fraca) e o selo de dado na linha, sem mudar ordem nem número."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Completo", "score": 82, "price": 10.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "Curto", "score": 40, "price": 5.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": [],
         "data_quality": {"n": 4}}])
    agora = notas_historico.time.time()
    for d in range(10, -1, -1):
        notas_historico.gravar_snapshot(
            {"ts": agora - d * DIA, "items": [
                {"name": "Completo", "score": 82, "position": 1},
                {"name": "Curto", "score": 40, "position": 2}]}, agora=agora)
    body = client.get("/ranking?periodo=30").data.decode("utf-8")
    assert "nota-rotulo-forte" in body or ">forte<" in body
    assert "fraca" in body
    assert "ranking-selo-dado" in body
    assert "Dado limitado" in body
