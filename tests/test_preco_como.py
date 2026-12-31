"""Como este preço foi escolhido, na página do item (29/12)."""
import re
from datetime import datetime
from html import unescape

import pytest

from lodout import scan_store
from lodout.public_site import catalogo, fmt, server

NOME = "AK-47 | Redline (Field-Tested)"
URL = "/item/AK-47%20%7C%20Redline%20(Field-Tested)"
TS = datetime(2026, 12, 29, 14, 30, tzinfo=fmt.FUSO_BR).timestamp()
LOJA = [{"slug": "skinport", "nome": "Skinport", "preco_txt": "R$ 150,00", "preco_reais": 150.0,
         "preco_usd_txt": "US$ 27.00", "preco_idade": "há 2 h", "logo": None, "cupom": None}]


def _painel(html):
    # 31/12 (pedido do usuário): saiu do painel e foi para "Detalhes do preço".
    m = re.search(r'<details class="item-gaveta item-detalhes-preco".*?</details>', html, re.S)
    return unescape(m.group(0)) if m else ""


@pytest.fixture
def abrir(monkeypatch):
    def _abrir(lang="pt", lojas=(), **extra):
        item = {"name": NOME, "score": 88, "price": 175.23, "supply": 30, "coletado_em": TS, "fonte": "csmarket", **extra}
        monkeypatch.setattr(scan_store, "load_last_scan",
                            lambda *a, **k: {"ts": TS, "label": "x", "results": [dict(item)]})
        monkeypatch.setattr(server, "_parceiros_com_preco", lambda n: [dict(p) for p in lojas])
        c = server.create_app().test_client()
        c.set_cookie("pref_idioma", lang)
        return _painel(c.get(URL).get_data(as_text=True))
    return _abrir


def test_item_com_nota_diz_menor_anuncio_e_a_data(abrir):
    p = abrir()
    assert "É o menor anúncio no Mercado da Steam, e não a última venda." in p
    # A idade no lugar da data: a decisão é "está velho ou não".
    assert re.search(r"Visto (há|agora|ontem)[^.]*\. Pode ter mudado", p) and "14h30" not in p
    assert "Nas lojas" not in p


def test_linha_das_lojas_so_com_preco_de_loja(abrir):
    assert "Taxas de pagamento da loja" in abrir(lojas=LOJA)
    sem = {k: v for k, v in LOJA[0].items() if not k.startswith("preco")}
    assert "Nas lojas" not in abrir(lojas=[sem])


def test_sem_anuncio_ou_sem_data_nao_afirma(abrir):
    assert abrir(supply=0) == ""
    assert "Pode ter mudado" not in abrir(coletado_em=None)


def test_em_ingles(abrir):
    p = abrir(lang="en", lojas=LOJA)
    assert "It is the lowest listing on the Steam Market" in p and "It may have changed" in p


@pytest.mark.parametrize("fonte,certo,errado", [
    (None, "É o menor anúncio no Mercado", "É o preço das vendas"),
    ("csgotrader", "É o preço das vendas das últimas 24 horas", "É o menor anúncio no Mercado"),
])
def test_catalogo_diz_de_que_preco_se_trata(monkeypatch, fonte, certo, errado):
    monkeypatch.setattr(scan_store, "load_last_scan", lambda *a, **k: None)
    monkeypatch.setattr(catalogo, "item", lambda n, *a, **k: {
        "nome": NOME, "preco": 175.23, "a_venda": 30, "atualizado_em": TS,
        "categoria": "Rifles", "fonte_preco": fonte})
    html = server.create_app().test_client().get(URL).get_data(as_text=True)
    p = _painel(html)
    assert certo in p and errado not in p
