"""O preço do cartão abre os preços das lojas parceiras (29/12, plano do usuário)."""
import re
import time

import pytest

from lodout import precos_lojas, scan_store
from lodout.public_site import server

NOME = "AK-47 | Redline (Field-Tested)"
OUTRO = "AWP | Asiimov (Field-Tested)"


@pytest.fixture
def client(monkeypatch):
    agora = time.time()
    itens = [{"name": NOME, "score": 88, "price": 100.0, "supply": 30, "coletado_em": agora - 7200},
             {"name": OUTRO, "score": 80, "price": 500.0, "supply": 30}]
    monkeypatch.setattr(scan_store, "load_last_scan",
                        lambda *a, **k: {"ts": agora, "label": "x", "results": [dict(i) for i in itens]})
    monkeypatch.setattr(server.catalogo, "cambio", lambda *a, **k: 5.0)
    monkeypatch.setenv("LODOUT_AFILIADO_DMARKET", "t")
    monkeypatch.setenv("LODOUT_AFILIADO_SKINPORT", "t")
    return server.create_app().test_client()


def _painel(html):
    return html.split('id="lojas-', 1)[1].split('class="selo-dado-fechar"', 1)[0]


@pytest.mark.parametrize("ver", ["", "&ver=lista"])
def test_painel_ordena_do_menor_ao_maior_com_a_steam_no_meio(client, ver):
    precos_lojas.gravar("dmarket", {NOME: (22.0, 1)}, time.time() - 3 * 3600)   # R$ 110
    precos_lojas.gravar("skinport", {NOME: (16.0, 1)}, time.time() - 5 * 3600)  # R$ 80
    html = client.get("/catalogo?q=redline" + ver).get_data(as_text=True)
    p = _painel(html)
    assert p.index("/ir/skinport") < p.index("Mercado da Steam") < p.index("/ir/dmarket")
    assert p.count("lojas-linha-menor") == 1
    assert "20% abaixo da Steam" in p and "10% acima da Steam" in p
    assert "visto há 5 h" in p and "visto há 2 h" in p
    assert "comissão" in p and "sem mudar a nota" in p
    assert p.count('rel="sponsored noopener noreferrer"') == 2
    assert "ajuda.js" in html
    # O botão não fica dentro de link, e os ids são únicos.
    assert not any("lojas-preco-botao" in a for a in re.findall(r"<a [^>]*>.*?</a>", html, re.S))
    ids = re.findall(r'id="(lojas-[^"]+)"', html)
    assert ids and len(ids) == len(set(ids))


def test_sem_preco_de_loja_o_cartao_fica_igual(client):
    precos_lojas.gravar("dmarket", {NOME: (16.0, 1)}, time.time() - 40 * 3600)  # velho
    html = client.get("/catalogo").get_data(as_text=True)
    assert "lojas-preco-botao" not in html and "R$ 100,00" in html
    precos_lojas.gravar("dmarket", {NOME: (16.0, 1)}, time.time())
    html = client.get("/catalogo").get_data(as_text=True)
    assert html.count('class="ajuda-botao ajuda-frase lojas-preco-botao"') == 1  # só o da Redline


def test_sem_anuncio_na_steam_nao_compara():
    agora = time.time()
    with pytest.MonkeyPatch.context() as m:
        m.setenv("LODOUT_AFILIADO_DMARKET", "t")
        m.setattr(server.catalogo, "cambio", lambda *a, **k: 5.0)
        precos_lojas.gravar("dmarket", {NOME: (16.0, 1)}, agora)
        item = {"name": NOME, "price": 100.0, "supply": 0}
        assert server._lojas_por_item([item], {"ts": agora}) == {}
        assert server._lojas_por_item([{**item, "supply": 3}], {"ts": agora})[NOME][0]["pct"] == -20


def test_painel_em_ingles(client):
    precos_lojas.gravar("dmarket", {NOME: (16.0, 1)}, time.time())
    client.set_cookie("pref_idioma", "en")
    p = _painel(client.get("/catalogo").get_data(as_text=True))
    assert "Steam Market" in p and "20% below Steam" in p and "Lowest to highest price" in p
