"""Verdade de rótulo, Etapa 1 (18/12): caixa e coleção de cada item vêm dos
arquivos do jogo (`tradeup_base.json` / `tradeup_raros.json`), nunca de
trecho do nome. A coleta deduzia a caixa por trecho (`cases.case_status`:
"Sport Gloves" -> Glove Case), e a página mostrava a Caixa de Luvas em
luvas de outras caixas. Só exibição: a nota não muda."""
from __future__ import annotations

import re
import time
import urllib.parse

import pytest

from lodout import scan_store
from lodout.public_site import server

# A coleta antiga dava a TODOS a Caixa de Luvas (o rótulo errado de 16/12).
_ERRADO = "Glove Case (descontinuada, 2016)"


def _r(nome, preco, nota, caixa=_ERRADO, categoria="Rifles"):
    return {"name": nome, "category": categoria, "price": preco, "score": nota,
            "pump_risk": {"level": "low"}, "case_label": caixa,
            "case": "Glove Case", "breakdown": [], "reasons": []}


_SCAN = {"ts": time.time(), "results": [
    _r("AWP | Hyper Beast (Field-Tested)", 300.0, 70),
    _r("M4A4 | Evil Daimyo (Field-Tested)", 30.0, 60),
    _r("★ Sport Gloves | Vice (Field-Tested)", 9000.0, 65, categoria="Luvas"),
    _r("★ Sport Gloves | Violet Beadwork (Field-Tested)", 3000.0, 62, categoria="Luvas"),
    _r("AK-47 | Inventada (Field-Tested)", 10.0, 55),
    _r("Falchion Case", 5.0, 50, caixa="Falchion Case (descontinuada, 2015)",
       categoria="Caixas"),
    _r("Glove Case", 55.0, 80, categoria="Caixas"),
]}


@pytest.fixture(autouse=True)
def _dados_isolados(tmp_path, monkeypatch):
    from lodout import _paths
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(scan_store, "load_last_scan", lambda *a, **k: _SCAN)
    monkeypatch.setattr(server.signals, "load_item_history", lambda *a, **k: [])
    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _pagina(client, nome):
    return client.get("/item/" + urllib.parse.quote(nome)).data.decode("utf-8")


def _origem(html):
    ini = html.index('id="origem-do-item"')
    return html[ini:html.index("</div>", ini)]


def _card_caixa(html):
    # 31/12: o resumo do item tem um padrão só (`res-*`); só a classe mudou.
    ini = html.index('class="card res-caixa"')
    return html[ini:html.index("</div>", ini)]


def test_item_da_caixa_mostra_a_caixa_com_link_e_a_colecao(client):
    html = _pagina(client, "AWP | Hyper Beast (Field-Tested)")
    origem = _origem(html)
    assert "Coleção Falchion" in origem
    assert re.search(r'<a href="/item/Falchion%20Case">Caixa Falchion</a>', origem)
    # O cartão "Caixa/Cápsula" segue a mesma origem, nunca a da coleta.
    assert "Caixa Falchion" in _card_caixa(html)
    principal = html.split('<main id="conteudo"', 1)[1].split("</main>", 1)[0]
    principal = re.sub(r'<template id="spotlight-ensina">.*?</template>', "", principal, flags=re.S)
    assert "Caixa das Luvas" not in principal


def test_luva_fora_da_caixa_de_luvas_nunca_aparece_como_dela(client):
    html = _pagina(client, "★ Sport Gloves | Vice (Field-Tested)")
    origem = _origem(html)
    assert "Caixa do Aperto" in origem and "Caixa da Revolução" in origem
    assert "Caixa das Luvas" not in origem
    # Duas caixas: o cartão aponta para a lista, sem escolher uma.
    card = _card_caixa(html)
    assert "2 caixas" in card and "Caixa das Luvas" not in card
    assert "da mais antiga para a mais nova" in origem
    # Luva não é de coleção nenhuma.
    assert "Coleção" not in origem.split("Caixas", 1)[0].replace("item-origem", "")


def test_luva_do_terminal_lacrado(client):
    origem = _origem(_pagina(client, "★ Sport Gloves | Violet Beadwork (Field-Tested)"))
    assert "Terminal da Mão Morta" in origem
    assert "Caixa das Luvas" not in origem


def test_item_fora_dos_arquivos_do_jogo_mostra_traco_sem_palpite(client):
    html = _pagina(client, "AK-47 | Inventada (Field-Tested)")
    assert 'id="origem-do-item"' not in html
    card = _card_caixa(html)
    assert "—" in card and "Luvas" not in card


def test_veja_tambem_diz_o_nome_da_colecao(client):
    html = _pagina(client, "AWP | Hyper Beast (Field-Tested)")
    ini = html.index('aria-labelledby="titulo-itens-parecidos"')
    sec = html[ini:html.index("</section>", ini)]
    # M4A4 | Evil Daimyo também é da coleção Falchion.
    assert "Mesma coleção · Coleção Falchion" in sec
    assert "Evil Daimyo" in sec


def test_lista_tambem_usa_a_origem_do_jogo():
    c = {"name": "★ Sport Gloves | Vice (Field-Tested)", "case_label": _ERRADO,
         "case": "Glove Case"}
    server._corrigir_caixa_pela_origem(c)
    assert c["case_label"] == "" and c["case"] is None
    c = {"name": "AWP | Hyper Beast (Field-Tested)", "case_label": _ERRADO}
    server._corrigir_caixa_pela_origem(c)
    assert c["case_label"].startswith("Falchion Case")
    c = {"name": "Glove Case", "case_label": _ERRADO}
    server._corrigir_caixa_pela_origem(c)
    assert c["case_label"] == _ERRADO


def test_ingles_mostra_o_nome_oficial(client):
    client.set_cookie("pref_idioma", "en")
    origem = _origem(_pagina(client, "AWP | Hyper Beast (Field-Tested)"))
    assert "The Falchion Collection" in origem and "Collection:" in origem
