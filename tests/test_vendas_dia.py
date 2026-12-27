"""Preço de venda de cada dia (27/12): 1 ponto por item com nota por dia,
do arquivo que o catálogo já baixa, e o aviso de preço a conferir no /admin."""
from __future__ import annotations

import time

import pytest

from lodout import _paths, fonte_csgotrader, vendas_dia
from lodout.public_site import server

DIA = 86400
AGORA = 20_000 * DIA + 3600.0


@pytest.fixture(autouse=True)
def _isolado(tmp_path, monkeypatch):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)


def _scan(monkeypatch, precos):
    monkeypatch.setattr(vendas_dia.scan_store, "load_last_scan", lambda: {
        "ts": AGORA, "results": [{"name": n, "price": p} for n, p in precos.items()]})


def test_guarda_um_ponto_por_dia_so_dos_itens_com_nota(monkeypatch):
    _scan(monkeypatch, {"A": 5.0, "B": 5.0, "Sem venda": 5.0})
    arquivo = {"A": [1.0, 1.1, None, None], "B": [2.0, None, None, None],
               "Sem venda": [None, 3.0, None, None], "Sem nota": [9.0, 9.0, 9.0, 9.0]}
    assert vendas_dia.registrar(arquivo, AGORA) == {"gravados": 2, "repetido": False}
    # Outro download no mesmo dia substitui; no dia seguinte, ponto novo.
    vendas_dia.registrar({"A": [1.2, 1.1, None, None]}, AGORA + 7200)
    vendas_dia.registrar({"A": [1.3, 1.1, None, None]}, AGORA + DIA)
    assert [p for _t, p in vendas_dia.serie("A")] == [1.2, 1.3]
    assert vendas_dia.serie("Sem nota") == [] and vendas_dia.serie("Sem venda") == []


def test_item_que_saiu_da_coleta_continua_e_o_velho_sai(monkeypatch):
    _scan(monkeypatch, {"A": 5.0})
    vendas_dia.registrar({"A": [1.0, 1.0, None, None]}, AGORA)
    _scan(monkeypatch, {})
    vendas_dia.registrar({"A": [1.5, 1.0, None, None]}, AGORA + DIA)
    assert len(vendas_dia.serie("A")) == 2
    vendas_dia.registrar({"A": [2.0, 1.0, None, None]},
                         AGORA + (vendas_dia._GUARDA_DIAS + 1) * DIA)
    assert [p for _t, p in vendas_dia.serie("A")] == [1.5, 2.0]


def test_arquivo_parado_nao_inventa_dia_de_venda(monkeypatch):
    nomes = {f"I{i}": 10.0 for i in range(60)}
    _scan(monkeypatch, nomes)
    hoje = {n: [1.0 + i, 1.0 + i, None, None] for i, n in enumerate(nomes)}
    vendas_dia.registrar(hoje, AGORA)
    assert vendas_dia.registrar(hoje, AGORA + DIA) == {"gravados": 0, "repetido": True}
    assert len(vendas_dia.serie("I3")) == 1
    novo = {n: [v[0] * 1.01, v[1], None, None] for n, v in hoje.items()}
    assert vendas_dia.registrar(novo, AGORA + 2 * DIA)["gravados"] == 60


def test_preco_a_conferir(monkeypatch):
    precos = {f"I{i}": 5.5 * (1 + i) for i in range(60)}
    precos["I7"] *= 2                                # nosso preço destoa
    _scan(monkeypatch, precos)
    arquivo = {f"I{i}": [1.0 + i, 1.0 + i, None, None] for i in range(60)}
    arquivo["I9"] = [10.0, 5.0, None, None]          # venda dobrou na semana
    vendas_dia.registrar(arquivo, AGORA)
    s = vendas_dia.suspeitos(agora=AGORA + 3600)
    assert {(x["nome"], x["tipo"], x["desvio_pct"]) for x in s} == {
        ("I7", "anuncio", 100.0), ("I9", "venda", 100.0)}
    # Dado de dias atrás não acusa ninguém.
    assert vendas_dia.suspeitos(agora=AGORA + 3 * DIA) == []


def test_sem_banco_a_leitura_nao_cria_arquivo():
    assert vendas_dia.resumo() == {"dias": 0, "itens_no_ultimo_dia": 0, "suspeitos": []}
    assert not vendas_dia._arq().exists()


def test_o_download_grava_e_a_falha_nao_derruba_a_coleta(monkeypatch):
    _scan(monkeypatch, {"A": 5.0})

    class R:
        def raise_for_status(self): pass
        def json(self): return {"A": {"last_24h": 1.5, "last_7d": 1.4}}

    monkeypatch.setattr(fonte_csgotrader, "_http_get", lambda url, **kw: R())
    assert fonte_csgotrader.baixar() == {"A": 1.5}
    assert [p for _t, p in vendas_dia.serie("A")] == [1.5]

    def quebra(*a):
        raise RuntimeError("banco")
    monkeypatch.setattr(vendas_dia, "registrar", quebra)
    assert fonte_csgotrader.baixar() == {"A": 1.5}


def test_aparece_so_no_admin(monkeypatch):
    precos = {f"I{i}": 5.5 * (1 + i) for i in range(60)}
    _scan(monkeypatch, precos)
    arquivo = {f"I{i}": [1.0 + i, 1.0 + i, None, None] for i in range(60)}
    arquivo["I9"] = [10.0, 5.0, None, None]
    vendas_dia.registrar(arquivo, time.time())
    monkeypatch.setattr(server, "_ADMIN_PASSWORD_HASH", "hash-teste-admin")
    app = server.create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    assert "vendas_dia" not in c.get("/api/health").get_json()
    with c.session_transaction() as sess:
        sess["admin"] = time.time()
    html = c.get("/admin").get_data(as_text=True)
    assert "Preços a conferir (1)" in html and "+100%" in html
    assert c.get("/admin/saude").get_json()["vendas_dia"]["itens_no_ultimo_dia"] == 60
