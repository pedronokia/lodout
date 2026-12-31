"""Wave 15 (04/12): vendas do dia no item, busca com nomes em português de
facas e luvas, e alvos de toque/endereço."""
from __future__ import annotations

import time
from pathlib import Path

import pytest

from tests.css_contract import css_text

from lodout import scan_store
from lodout.public_site import server
from lodout.public_site.server import create_app


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _scan(monkeypatch, itens):
    base = {"case_label": "", "pump_risk": {"level": "low"}, "breakdown": [],
            "reasons": ["Preço baixo (+10)"]}
    resultados = [{**base, **i} for i in itens]
    monkeypatch.setattr(scan_store, "load_last_scan",
                        lambda *a, **k: {"ts": time.time(), "category": "", "results": [dict(r) for r in resultados]})


# ── Bloco 85: vendas do dia ao lado da fila ──────────────────────────

def test_negociacao_nao_afirma_frescor_que_a_fonte_nao_informa():
    # 31/12 (pedido do usuário): sem "Agora", para qualquer origem do dado.
    for fonte in ("csmarket", "skinstrack", None):
        t = server._negociacao_do_dia({"volume": 0, "supply": 1, "fonte": fonte}, {"pedidos": 1})["texto"]
        assert t == "Na última leitura: 0 vendas em 24 h, 1 encomenda e 1 à venda."
    assert server._negociacao_do_dia({"volume": 5, "supply": 2}, None)["texto"] == "Na última leitura: 5 vendas em 24 h e 2 à venda."
    neg = server._negociacao_do_dia({"volume": 1, "supply": 39}, {"pedidos": 1390, "maior": 3101.96})
    assert neg["texto"] == "Na última leitura: 1 venda em 24 h, 1.390 encomendas e 39 à venda."
    assert neg["contraste"] is True


def test_negociacao_sem_contraste_quando_vende_bem():
    neg = server._negociacao_do_dia({"volume": 250, "supply": 900}, {"pedidos": 1200})
    assert neg["texto"].startswith("Na última leitura: 250 vendas em 24 h, ")
    assert neg["contraste"] is False
    # Fila pequena nunca é "fila grande", mesmo sem venda nenhuma.
    assert server._negociacao_do_dia({"volume": 0}, {"pedidos": 40})["contraste"] is False
    # Zero vendas com fila grande conta como contraste.
    assert server._negociacao_do_dia({"volume": 0}, {"pedidos": 100})["contraste"] is True


def test_negociacao_some_sem_o_numero_de_vendas():
    # Fonte sem vendas (Skinstrack) ou dado estranho: a linha não aparece.
    assert server._negociacao_do_dia({"volume": None, "supply": 10}, {"pedidos": 500}) is None
    assert server._negociacao_do_dia({"volume": True}, None) is None
    assert server._negociacao_do_dia({"volume": -1}, None) is None
    neg = server._negociacao_do_dia({"volume": 3}, None)
    assert neg["texto"] == "Na última leitura: 3 vendas em 24 h." and neg["contraste"] is False


def test_item_mostra_a_linha_de_vendas_e_o_alerta(client, monkeypatch):
    _scan(monkeypatch, [{"name": "Fila Cheia", "score": 90, "price": 3332.58,
                         "volume": 1, "supply": 39,
                         "encomenda": {"maior": 3101.96, "pedidos": 1390}}])
    html = client.get("/item/Fila%20Cheia").data.decode("utf-8")
    assert '<p class="card-coleta card-negociacao">' in html
    # Bloco 93 (Wave 16): o alerta e "encomendas" viraram links do Glossário.
    assert '<a class="negociacao-contraste" href="/glossario#termo-fila-grande">Fila grande e pouca venda.</a>' in html
    assert ("Na última leitura: 1 venda em 24 h, 1.390 "
            '<a class="negociacao-termo" href="/glossario#termo-encomenda">encomendas</a>'
            " e 39 à venda.") in html
    assert "Agora:" not in html
    client.set_cookie("pref_idioma", "en")
    en = client.get("/item/Fila%20Cheia").data.decode("utf-8")
    assert ("At the last reading: 1 sale in 24 h, 1,390 "
            '<a class="negociacao-termo" href="/glossario#termo-encomenda">buy orders</a>'
            " and 39 for sale.") in en


def test_item_sem_vendas_nao_mostra_a_linha(client, monkeypatch):
    _scan(monkeypatch, [{"name": "Sem Volume", "score": 60, "price": 5.0}])
    html = client.get("/item/Sem%20Volume").data.decode("utf-8")
    assert "card-negociacao" not in html


# ── Bloco 86: busca com nomes em português ───────────────────────────

def test_home_acha_item_com_nota_pelo_nome_em_portugues(client, monkeypatch):
    _scan(monkeypatch, [{"name": "★ Butterfly Knife | Fade (Factory New)", "score": 80, "price": 5000.0},
                        {"name": "AK-47 | Redline (Field-Tested)", "score": 70, "price": 40.0}])
    html = client.get("/catalogo?q=faca%20borboleta").data.decode("utf-8")
    assert 'data-nome="★ Butterfly Knife | Fade (Factory New)"' in html
    assert 'data-nome="AK-47 | Redline (Field-Tested)"' not in html


# ── Bloco 87: toque e /mudancas ──────────────────────────────────────

def test_mudancas_leva_para_a_pagina_de_mudancas(client):
    r = client.get("/mudancas")
    assert r.status_code == 301
    assert r.headers["Location"].endswith("/changelog")


def test_area_de_toque_das_linhas_e_dos_rotulos():
    css = css_text(Path(__file__).resolve().parents[1] / "lodout" / "public_site"
                   / "static" / "style.css")
    bloco = css[css.rindex(".movimento-linha {"):]
    assert ".movimento-linha {\n  position: relative;" in bloco
    assert ".movimento-linha-texto a.link-item::after" in bloco and "inset: 0;" in bloco
    assert ".resumo-cards-item .card-label .card-label-termo {\n  padding-block: 4px;" in bloco


def test_negociacao_sem_contraste_com_muitas_vendas_mesmo_com_fila_enorme():
    """06/12: a Caixa de Luvas (1.482 vendas, 441 mil encomendas) ganhava
    "Fila grande e pouca venda". Com 50 vendas ou mais no dia, não é pouca."""
    caixa = server._negociacao_do_dia({"volume": 1482, "supply": 22112}, {"pedidos": 441381})
    assert caixa["contraste"] is False
    assert server._negociacao_do_dia({"volume": 49}, {"pedidos": 5000})["contraste"] is True
    assert server._negociacao_do_dia({"volume": 50}, {"pedidos": 5000})["contraste"] is False



def test_item_completado_pela_reserva_diz_que_a_fila_e_a_ultima_contada(client, monkeypatch):
    # 25/12: sem nenhum outro aviso, o bloco inteiro sumia e a fila antiga
    # passava por fila de agora.
    item = {"name": "Fila Guardada", "price": 10.0, "score": 80, "volume": 30, "supply": 50}
    _scan(monkeypatch, [{**item, "fila_guardada_ts": time.time() - 2 * 86400}])
    html = client.get("/item/Fila%20Guardada").data.decode("utf-8")
    assert "Preço da última leitura. Encomendas de " in html
    assert "Na última leitura:" not in html
