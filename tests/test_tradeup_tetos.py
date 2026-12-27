"""Float máximo dos itens do trade-up (27/12): a conta ao contrário tem de
bater com o próprio `calcular`, dos dois lados do limite."""
from __future__ import annotations

import pytest

from lodout.public_site import tradeup
from tests.test_tradeup_calc import ATOMIC, REDLINE, _catalogo_limpo, _entradas  # noqa: F401
from tests.test_tradeup_calc import _semear, client  # noqa: F401

ASIIMOV = "AWP | Asiimov (Field-Tested)"


def _SEM_PRECO(_nomes):
    return {}


def _aceitos(*pares):
    aceitos, recusados = tradeup.montar(_entradas(*pares), lambda _n: True)
    assert not recusados
    return aceitos


def _saida(aceitos, nome, fase=None):
    r = tradeup.calcular(aceitos, lambda _n: True, _SEM_PRECO)
    return next(s for s in r["saidas"]
                if s["nome_base"] == nome and s.get("fase") == fase)


def test_exemplo_publicado_por_outra_calculadora():
    """Entrada 0,06-0,80 e saída 0,00-0,50: abaixo de 0,1636 sai Nova de
    Fábrica (exemplo do cs2-tradeup-calculator, lido em 27/12)."""
    t = tradeup.tetos_de_float(
        [{"nome_base": "A", "faixa_skin": (0.06, 0.80)}],
        {"float_min": 0.0, "float_max": 0.5, "desgaste": "Minimal Wear"})
    assert [(x["desgaste"], x["melhora"], x["itens"][0]["teto"]) for x in t] == [
        ("Factory New", True, 0.1636), ("Minimal Wear", False, 0.282)]


@pytest.mark.parametrize("itens", [
    [(REDLINE, None, 1.0)] * 10,
    [(REDLINE, None, 1.0)] * 7 + [(ATOMIC, None, 1.0)] * 3,
    [(ASIIMOV, None, 1.0)] * 5,
])
def test_o_limite_bate_com_a_conta_da_saida(itens):
    aceitos = _aceitos(*itens)
    conferidos = 0
    for s in tradeup.calcular(aceitos, lambda _n: True, _SEM_PRECO)["saidas"]:
        for t in s["tetos"]:
            tetos = {x["nome_base"]: x["teto"] for x in t["itens"]}
            assert set(tetos) == {a["nome_base"] for a in aceitos}
            ordem = [d for d, _a, _b in tradeup.DESGASTES]
            abaixo = [{**a, "float": tetos[a["nome_base"]] - 1e-5} for a in aceitos]
            acima = [{**a, "float": tetos[a["nome_base"]] + 2e-4} for a in aceitos]
            assert _saida(abaixo, s["nome_base"], s.get("fase"))["desgaste"] == t["desgaste"]
            assert (ordem.index(_saida(acima, s["nome_base"], s.get("fase"))["desgaste"])
                    == ordem.index(t["desgaste"]) + 1)
            conferidos += 1
    assert conferidos


def test_sem_limite_quando_nao_existe_ou_nao_faz_diferenca():
    itens = [{"nome_base": "A", "faixa_skin": (0.0, 1.0)}]

    def t(lo, hi, d):
        return [(x["desgaste"], x["melhora"]) for x in tradeup.tetos_de_float(
            itens, {"float_min": lo, "float_max": hi, "desgaste": d})]
    assert t(None, None, None) == []                       # faca sem desgaste
    assert t(0.0, 0.05, "Factory New") == []               # só existe nesse
    assert t(0.18, 1.0, "Field-Tested") == [("Field-Tested", False)]
    assert t(0.0, 1.0, "Battle-Scarred") == [("Well-Worn", True)]


def test_pagina_mostra_o_float_maximo(client):  # noqa: F811
    _semear({REDLINE: 10.0, ATOMIC: 5.0})
    um = client.get("/trade-up", query_string=[("n", REDLINE)] * 10).get_data(as_text=True)
    assert "Float máximo dos itens" in um and "float médio abaixo de" in um
    assert "Para sair" in um and "Vale se todos ficarem abaixo" not in um
    dois = [("n", REDLINE)] * 7 + [("n", ATOMIC)] * 3
    misto = client.get("/trade-up", query_string=dois).get_data(as_text=True)
    assert "Vale se todos ficarem abaixo" in misto
    client.set_cookie("pref_idioma", "en")
    en = client.get("/trade-up", query_string=dois).get_data(as_text=True)
    assert "Maximum float of your items" in en and "To get " in en
    assert "Float máximo" not in en
