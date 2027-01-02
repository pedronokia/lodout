"""Os mesmos 7 ou 30 dias não podem ter dois números (auditoria de 01/01/2027).

/mercado dizia "subiu 56,2%" e a página da mesma skin, 15,2%; o alto da página do
item dizia 67,8% em 30 dias e o alerta, 21%."""
import pytest

from lodout.public_site import i18n, mercado, server, variacao

DIA = 86400
ULTIMO = 20_454 * DIA + 16 * 3600.0  # o preço do dia entra por volta das 13h
SERIE = [(7, 1.94), (6, 2.63), (5, 2.70), (4, 2.80), (3, 2.85), (2, 2.90), (1, 3.00), (0, 3.03)]


@pytest.mark.parametrize("horas_depois", [0, 5, 9.5, 13, 21, 40])
def test_porcentagem_nao_muda_sem_preco_novo(monkeypatch, horas_depois):
    from lodout import fonte_skinstrack
    agora = ULTIMO + horas_depois * 3600
    monkeypatch.setattr(fonte_skinstrack, "serie", lambda nome: [
        [ULTIMO - d * DIA, p, None, 60] for d, p in SERIE])
    assert server._variacao_do_catalogo("X", agora=agora) == \
        "Nos últimos 7 dias, o menor anúncio subiu 56,2%."
    hist = [{"ts": ULTIMO - d * DIA, "price": p} for d, p in SERIE]
    assert variacao.variacao_pct(hist, 7, agora=agora) == 56.2


def test_e_a_mesma_conta_da_pagina_mercado():
    bruto = [0.0] * 23 + [p for _d, p in SERIE]
    fim = len(bruto) - 1
    assert mercado._preco_no_dia(bruto, fim - 7) == 1.94
    assert round((bruto[fim] / mercado._preco_no_dia(bruto, fim - 7) - 1) * 100, 1) == 56.2


def test_preco_parado_ha_dias_nao_vira_variacao_de_agora():
    hist = [{"ts": ULTIMO - d * DIA, "price": p} for d, p in SERIE]
    assert variacao.variacao_pct(hist, 7, agora=ULTIMO + 4 * DIA) is None


@pytest.mark.parametrize("guardado,visto", [
    ("Sinal de alerta: Subiu 21% em 30 dias (-2)",
     "Sinal de alerta: preço de venda subiu 20% ou mais em 30 dias (-2)"),
    ("Alerta de subida rápida: Em 95% do maior preço já registrado, Subiu 34% em 30 dias (-15)",
     "Alerta de subida rápida: Em 95% do maior preço já registrado, "
     "preço de venda subiu 20% ou mais em 30 dias (-15)"),
    ("Subiu 27% em 30 dias", "Subiu 27% em 30 dias")])
def test_alerta_diz_a_regra_e_nao_um_segundo_numero(guardado, visto):
    assert i18n.traduzir(guardado) == visto


def test_uma_skin_no_singular():
    partes = ("Nesta lista: {c} caixas e cápsulas e {s} skin.",
              "Nesta lista: {c} caixas e cápsulas e {s} skins.")
    assert i18n.tn(*partes, 1, c=19, s=1) == "Nesta lista: 19 caixas e cápsulas e 1 skin."
    assert i18n.tn(*partes, 2, c=18, s=2).endswith("2 skins.")
