"""Relato do usuário (30/12): "não consigo anunciar alguns itens". A opção
só aparecia depois de a leitura diária ver o item sair do inventário."""
import re
import time

from lodout.public_site import inventario, user_portfolio, user_store
from tests.test_inventario import _logado, client  # noqa: F401

SID = "76561198000009301"


def _inv(**qtd):
    return [{"name": n.replace("_", " "), "quantity": q, "icon": None} for n, q in qtd.items()]


def _salvar(*pos):
    user_store.save_user_json(SID, "portfolio", [dict(p) for p in pos])


def _resumo(pos):
    return sorted((p["quantity"], bool(p.get("anunciado"))) for p in pos)


CAIXA = {"name": "Caixa A", "cost": 10.0, "quantity": 5, "source": "steam"}


def test_marca_parte_das_unidades_pela_pagina(client):  # noqa: F811
    _salvar(CAIXA)
    _logado(client, SID)
    pagina = client.get("/conta").data.decode("utf-8")
    assert "Já anunciei" in pagina and 'name="dentro" value="1"' in pagina
    token = re.search(r'name="csrf_token" value="([^"]+)"', pagina).group(1)
    url = "/conta/posicoes/Caixa A/anunciado"
    base = {"csrf_token": token, "anunciado": "1", "dentro": "1", "anuncio_preco": "14,50"}
    for ruim in ("0", "6", "x"):
        client.post(url, data={**base, "quantidade": ruim})
        assert _resumo(user_portfolio.load_positions(SID)) == [(5, False)]
    client.post(url, data={**base, "quantidade": "2"})
    pos = user_portfolio.load_positions(SID)
    assert _resumo(pos) == [(2, True), (3, False)]
    marcado = next(p for p in pos if p.get("anunciado"))
    assert marcado["anuncio_preco"] == 14.5 and marcado["cost"] == 10.0
    pagina = client.get("/conta").data.decode("utf-8")
    assert "Você marcou como anunciado" in pagina
    # Desmarcar devolve as unidades para o mesmo lugar.
    client.post(url, data={"csrf_token": token, "lote": marcado["lote"]})
    [p] = user_portfolio.load_positions(SID)
    assert p["quantity"] == 5 and not set(p) & set(user_portfolio.MARCAS_FORA)


def test_leitura_confirma_o_anuncio():
    _salvar(CAIXA)
    assert user_portfolio.anunciar_do_inventario(SID, "Caixa A", 2, preco=14.5)
    pos = user_portfolio.load_positions(SID)
    depois, _ = inventario.mesclar(pos, _inv(Caixa_A=3), agora=time.time() + 7200)
    assert _resumo(depois) == [(2, True), (3, False)]
    assert not any(p.get("marcado_em") for p in depois)


def test_leitura_logo_depois_nao_desfaz_a_marca():
    """Marcou durante a leitura, ou antes de confirmar no celular."""
    for n in (2, 5):
        _salvar(CAIXA)
        user_portfolio.anunciar_do_inventario(SID, "Caixa A", n)
        antes = user_portfolio.load_positions(SID)
        depois, _ = inventario.mesclar(antes, _inv(Caixa_A=5), agora=time.time())
        assert _resumo(depois) == _resumo(antes)
        # A leitura que já não vê as unidades também não conta duas vezes.
        depois, _ = inventario.mesclar(antes, _inv(**({"Caixa_A": 5 - n} if n < 5 else {})),
                                       agora=time.time())
        assert _resumo(depois) == _resumo(antes)


def test_ainda_no_inventario_horas_depois_volta_ao_normal():
    for n in (2, 5):
        _salvar(CAIXA)
        user_portfolio.anunciar_do_inventario(SID, "Caixa A", n)
        [p], _ = inventario.mesclar(user_portfolio.load_positions(SID), _inv(Caixa_A=5),
                                    agora=time.time() + 7200)
        assert p["quantity"] == 5 and p["cost"] == 10.0
        assert not set(p) & set(user_portfolio.MARCAS_FORA)


def test_sem_valor_pago_marcado_nao_some():
    for quantidade, n in ((1, 1), (5, 2)):
        _salvar({**CAIXA, "cost": None, "quantity": quantidade})
        user_portfolio.anunciar_do_inventario(SID, "Caixa A", n)
        depois, _ = inventario.mesclar(user_portfolio.load_positions(SID), [],
                                       agora=time.time() + 7200)
        assert _resumo(depois) == [(n, True)]


def test_item_adicionado_a_mao():
    _salvar({**CAIXA, "source": "manual", "quantity": 1})
    user_portfolio.anunciar_do_inventario(SID, "Caixa A", 1)
    pos = user_portfolio.load_positions(SID)
    depois, _ = inventario.mesclar(pos, _inv(Caixa_A=1), agora=time.time())
    assert _resumo(depois) == [(1, True)]
    [p], _ = inventario.mesclar(pos, _inv(Caixa_A=1), agora=time.time() + 7200)
    assert p["source"] == "steam" and not p.get("fora_desde")
