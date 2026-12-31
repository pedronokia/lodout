"""Item sem nenhum anúncio na Steam (25/12, pedido do usuário): a página diz
isso com a data certa, não chama preço antigo de "menor anúncio" e mostra as
lojas parceiras antes do resto. Nota e ordem não mudam."""
from __future__ import annotations

import time
import urllib.parse

import pytest

from lodout import scan_store
from lodout.public_site import server

_AGORA = time.time()
_VELHO = _AGORA - 28 * 86400


def _r(nome, supply, risco="low", **extra):
    return {"name": nome, "category": "Facas", "price": 9972.14, "score": 60,
            "pump_risk": {"level": risco}, "case_label": "", "breakdown": [],
            "reasons": [], "supply": supply, "volume": 2, **extra}


_SCAN = {"ts": _AGORA, "results": [
    _r("★ Karambit | Fade (Factory New)", 0, coletado_em=_VELHO, fora_da_fonte=True),
    _r("★ Karambit | Lore (Factory New)", 0, risco="high", coletado_em=_VELHO),
    _r("★ Karambit | Night (Field-Tested)", None, risco="high"),
    _r("★ Karambit | Doppler (Factory New)", 5, coletado_em=_AGORA),
]}


@pytest.fixture
def client(monkeypatch, tmp_path):
    from lodout import _paths
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(scan_store, "load_last_scan", lambda *a, **k: _SCAN)
    monkeypatch.setattr(server.signals, "load_item_history", lambda *a, **k: [])
    monkeypatch.setattr(server, "_parceiros_com_preco", lambda *a, **k: [
        {"slug": "dmarket", "nome": "DMarket", "cupom": None, "logo": None,
         "preco_reais": 12000.0, "preco_txt": "R$ 12.000,00",
         "preco_usd_txt": "US$ 2.100,00", "preco_idade": "há 3 h"}])
    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _html(client, nome):
    r = client.get("/item/" + urllib.parse.quote(nome))
    assert r.status_code == 200
    return r.get_data(as_text=True)


@pytest.mark.parametrize("nome", ["★ Karambit | Fade (Factory New)",
                                  "★ Karambit | Lore (Factory New)"])
def test_sem_anuncio_avisa_com_a_data_e_sobe_as_lojas(client, nome):
    html = _html(client, nome)
    assert 'id="sem-anuncio"' in html and "há 28 dias" in html
    assert "Menor anúncio no Mercado da Steam, coletado" not in html
    assert "Na última leitura:" not in html
    assert html.count('id="titulo-onde-comprar"') == 1
    # Comparar a loja com um preço que ninguém mais pratica engana.
    assert "parceiro-compra-vs-steam" not in html
    assert "Simular compra" not in html


def test_item_oculto_usa_a_data_do_preco_dele_e_nao_a_da_coleta(client):
    html = _html(client, "★ Karambit | Lore (Factory New)")
    # 31/12: dito uma vez, no cartão do preço.
    assert "Último preço na Steam</span>" in html and "coletado há 28 dias" in html
    assert "subiu rápido demais" not in html
    assert '"offers"' not in html


def test_contagem_ausente_nao_vira_zero(client):
    html = _html(client, "★ Karambit | Night (Field-Tested)")
    assert 'id="sem-anuncio"' not in html
    # 31/12: o resumo do item tem um padrão só (`res-*`); só a classe mudou.
    assert '<span class="res-valor">—</span>' in html


def test_item_com_anuncio_segue_igual(client):
    html = _html(client, "★ Karambit | Doppler (Factory New)")
    assert 'id="sem-anuncio"' not in html
    assert "parceiro-compra-vs-steam" in html
