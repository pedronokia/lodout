"""Perguntas na página do item (29/12): só com dado, e com os números da página."""
import re
import time
from datetime import datetime
from html import unescape

import pytest

from lodout import portfolio, scan_store
from lodout.public_site import encomenda, fmt, server

NOME = "AK-47 | Redline (Field-Tested)"
PIOR = "AK-47 | Redline (Battle-Scarred)"


@pytest.fixture
def perguntas(monkeypatch):
    agora = time.time()
    client = server.create_app().test_client()

    def abrir(idioma="pt", precos=None, periodo=30, dias=45, lojas=(), pior=50.0, **extra):
        serie = precos or (lambda d: 195.0 if d == 5 else 145.0 if d == 12 else 175.0)
        hist = [{"ts": agora - d * 86400, "price": serie(d)} for d in range(dias, -1, -1)]
        monkeypatch.setattr(server, "_historico_do_item", lambda n: hist)
        monkeypatch.setattr(server, "_parceiros_com_preco", lambda n: list(lojas))
        item = {"name": NOME, "score": 60, "price": 175.0, "supply": 30, "coletado_em": agora, "fonte": "csmarket",
                "breakdown": [{"factor": "a", "label": "Muita procura (+14)", "delta": 14.0},
                              {"factor": "b", "label": "Pouca venda (-4)", "delta": -4.0}], **extra}
        res = [item] + ([{"name": PIOR, "score": 40, "price": pior, "supply": 9}] if pior else [])
        monkeypatch.setattr(scan_store, "load_last_scan",
                            lambda *a, **k: {"ts": agora, "label": "x", "results": [dict(r) for r in res]})
        client.set_cookie("pref_idioma", idioma)
        html = unescape(client.get("/item/AK-47%20%7C%20Redline%20(Field-Tested)",
                                   query_string={"periodo": periodo}).get_data(as_text=True))
        bloco = re.search(r'<section class="item-perguntas".*?</section>', html, re.S).group(0)
        pares = re.findall(r"<summary[^>]*>(.*?)</summary>(.*?)</details>", bloco, re.S)
        limpo = lambda x: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", x)).strip()
        return {limpo(q): limpo(r) for q, r in pares}, html
    return abrir


def test_perguntas_com_os_numeros_da_pagina(perguntas):
    r, html = perguntas(lojas=[{"slug": "x", "nome": "Loja X", "preco_txt": "R$ 150,00",
                                "preco_reais": 150.0, "preco_idade": "há 2 h"}])
    # 31/12 (pedido do usuário): saíram as três que repetiam o alto da página.
    assert list(r) == ["Quanto sobra se eu vender na Steam?", "Posso revender logo depois de comprar?",
                       "Quanto o desgaste muda o preço?"]
    sobra = r["Quanto sobra se eu vender na Steam?"].replace("\xa0", " ")
    assert fmt.reais(encomenda.liquido(175.0)).replace("\xa0", " ") in sobra
    assert "3,5 vezes" in r["Quanto o desgaste muda o preço?"]
    # O empate segue à vista, nas contas do preço.
    assert f"<dt>Empate com a taxa</dt><dd>{fmt.brl(portfolio.break_even_price(175.0))}</dd>" in html
    # O Google deixou de mostrar o destaque de perguntas em maio de 2026.
    assert "FAQPage" not in html


def test_preco_de_dias_atras_diz_a_idade_e_nunca_hoje(perguntas):
    visto = time.time() - 2 * 86400
    r, html = perguntas(coletado_em=visto, precos=lambda d: 175.0 if d <= 2 else 150.0)
    dia = f"{datetime.fromtimestamp(visto, tz=fmt.FUSO_BR):%d/%m}"
    assert "coletado há 2 dias" in html and f"o maior foi {fmt.brl(175)}, em {dia}" in html
    assert not re.search(r"\bhoje\b", " ".join([*r, *r.values()]), re.I)


def test_sem_dado_a_pergunta_some(perguntas):
    r, _ = perguntas(supply=0, breakdown=[], pior=None, dias=0)
    assert list(r) == ["Posso revender logo depois de comprar?"]


def test_em_ingles(perguntas):
    r, _ = perguntas("en")
    assert len(r) == 3
    assert "3.5 times" in r["How much does wear change the price?"]
    assert not re.search(r"\b(não|preço|sobra|desgaste|vezes)\b", " ".join([*r, *r.values()]))


def test_desgastes_extremos():
    f = server._desgastes_extremos
    a = [{"desgaste": "A", "preco": 10.0}, {"desgaste": "B", "preco": 125.0}, {"desgaste": "C", "preco": None}]
    assert f(a)["vezes_txt"] == "12" and f(a)["menor"]["desgaste"] == "A"
    assert f(a[:1]) is None and f(None) is None
    assert f([{"preco": 10.0}, {"preco": 10.2}]) is None
