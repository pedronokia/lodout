"""Exemplo da taxa da Steam em reais (29/12)."""
import json
import re
from html import unescape

import pytest

from lodout import portfolio, scan_store
from lodout.public_site import encomenda, fmt, server

NOME = "AK-47 | Redline (Field-Tested)"
FRASE = "Vendeu por R$ 100? Sobram cerca de R$\u00a087, em saldo da Steam, que não dá para sacar."


@pytest.fixture
def client():
    return server.create_app().test_client()


def test_exemplo_sai_da_mesma_taxa_das_contas(monkeypatch):
    # 15% por cima do que o vendedor recebe: 100 / 1,15, e não R$ 85.
    assert server._sobra_de_100() == "R$\u00a087"
    assert round(encomenda.liquido(100)) == 87
    monkeypatch.setattr(portfolio.net_proceeds, "__defaults__", (0.25,))
    assert server._sobra_de_100() == "R$\u00a080"


def test_glossario_e_calculadora_trazem_o_exemplo(client):
    for rota in ("/glossario", "/calculadora"):
        html = unescape(client.get(rota).get_data(as_text=True))
        assert FRASE in html, rota
    html = client.get("/glossario").get_data(as_text=True)
    dados = [json.loads(b) for b in re.findall(
        r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]
    assert FRASE in json.dumps(dados, ensure_ascii=False)


def _empate(monkeypatch, client, **extra):
    item = {"name": NOME, "score": 88, "price": 175.23, "supply": 30, **extra}
    monkeypatch.setattr(scan_store, "load_last_scan",
                        lambda *a, **k: {"ts": 1.0, "label": "x", "results": [dict(item)]})
    html = client.get("/item/AK-47%20%7C%20Redline%20(Field-Tested)").get_data(as_text=True)
    # 31/12: a conta fica só na pergunta "Quanto sobra se eu vender na Steam?".
    return unescape(re.search(r'<section class="item-perguntas".*?</section>', html, re.S).group(0))


def test_item_diz_quanto_sobra_pelo_preco_dele(monkeypatch, client):
    painel = _empate(monkeypatch, client)
    assert f"sobram cerca de {fmt.reais(encomenda.liquido(175.23)).replace(chr(160), ' ')}, já sem a taxa" in painel.replace("\u00a0", " ")
    # Sem anúncio na Steam, o preço é antigo: não faz a conta.
    assert "sobram cerca" not in _empate(monkeypatch, client, supply=0)


def test_em_ingles(client):
    client.set_cookie("pref_idioma", "en")
    for rota in ("/glossario", "/calculadora"):
        assert "You keep about R$\u00a087, as Steam balance, which cannot be withdrawn." in client.get(rota).get_data(as_text=True)
