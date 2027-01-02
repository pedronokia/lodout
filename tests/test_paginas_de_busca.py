"""Onde comprar, "é confiável?" e página única da skin (01/01/2027, pedido do usuário)."""
import json
import re
import time

import pytest

from lodout import precos_lojas, scan_store, tradeup_base
from lodout.public_site import (catalogo, i18n_en, lojas_info, server,
                                skins_paginas as sp)


@pytest.fixture()
def client():
    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _html(client, url):
    r = client.get(url)
    assert r.status_code == 200, url
    return r.get_data(as_text=True)


def _corpo(html):
    return re.sub(r"<script.*?</script>", "", html.split("<main")[1].split("</main>")[0], flags=re.S)


def _coleta(monkeypatch, itens):
    scan = {"ts": time.time(), "results": itens}
    monkeypatch.setattr(scan_store, "load_last_scan", lambda *a, **k: scan)


def _item(nome, preco, nota=70, risco="low", **mais):
    return {"name": nome, "price": preco, "score": nota, "supply": 50, "breakdown": [],
            "pump_risk": {"level": risco}, "coletado_em": time.time(), **mais}


def test_toda_skin_da_lista_existe_no_jogo():
    conhecidas = set(tradeup_base.carregar()["skins"])
    assert len(sp.POR_ENDERECO) == len(sp.SKINS) >= 100
    # A Howl saiu de toda coleção nos arquivos do jogo (AGENTS.md).
    fora = [n for n in sp.SKINS if n not in conhecidas and not n.startswith("★")]
    assert fora == ["M4A4 | Howl"]
    assert all(server._origem_bruta(n) for n in sp.SKINS if n.startswith("★"))
    assert sp.endereco("★ Karambit | Doppler") == "karambit-doppler"


def test_skin_junta_desgastes_e_versoes(client, monkeypatch):
    _coleta(monkeypatch, [
        _item("AK-47 | Redline (Field-Tested)", 200.0, 81),
        _item("AK-47 | Redline (Minimal Wear)", 900.0, 64),
        _item("StatTrak™ AK-47 | Redline (Field-Tested)", 650.0, 55)])
    html = _html(client, "/skin/ak-47-redline")
    corpo = _corpo(html)
    assert "200,00" in corpo and "900,00" in corpo and "650,00" in corpo and "StatTrak™" in corpo
    assert corpo.count("tabela-desgastes-celula") == 3
    produto = next(d for d in map(json.loads, re.findall(r'ld\+json">(.*?)</script>', html, re.S))
                   if d["@type"] == "Product")
    assert produto["offers"]["lowPrice"] == "200.00" and produto["offers"]["offerCount"] == 3


def test_alerta_de_alta_sem_nota_e_sem_anuncio_sem_preco(client, monkeypatch):
    _coleta(monkeypatch, [
        _item("AK-47 | Redline (Field-Tested)", 200.0, 97, risco="high"),
        _item("AK-47 | Redline (Minimal Wear)", 912.0, 64, supply=0)])
    html = _html(client, "/skin/ak-47-redline")
    corpo = _corpo(html)
    assert "200,00" in corpo and ">97<" not in corpo
    assert "sem anúncio" in corpo and "912,00" not in html


def test_preco_velho_diz_a_idade_e_nao_vira_oferta(client, monkeypatch):
    velho = time.time() - 9 * 86400
    _coleta(monkeypatch, [_item("AK-47 | Redline (Field-Tested)", 200.0, coletado_em=velho)])
    html = _html(client, "/skin/ak-47-redline")
    assert "há 9 dias" in _corpo(html) and "AggregateOffer" not in html


def test_loja_mais_barata_e_declarada(client, monkeypatch):
    nome = "AK-47 | Redline (Field-Tested)"
    _coleta(monkeypatch, [_item(nome, 200.0)])
    monkeypatch.setenv("LODOUT_AFILIADO_SKINPORT", "teste")
    monkeypatch.setenv("LODOUT_AFILIADO_DMARKET", "teste")
    monkeypatch.setattr(catalogo, "cambio", lambda: 5.0)
    monkeypatch.setattr(precos_lojas, "precos_dos_itens", lambda nomes, lojas, **k: {
        nome: {"dmarket": {"usd": 36.0, "ts": time.time()}, "skinport": {"usd": 30.0, "ts": time.time()}}})
    corpo = _corpo(_html(client, "/skin/ak-47-redline"))
    assert "/ir/skinport" in corpo and "/ir/dmarket" not in corpo
    assert "150,00" in corpo and "25% abaixo da Steam" in corpo and "Links de afiliado" not in corpo  # 02/01/2027: sem a etiqueta, a pedido do usuário


def test_paginas_sem_data_sem_sigla_e_com_json_valido(client):
    for url in ("/onde-comprar-skins", "/skins", "/skin/awp-dragon-lore",
                *(f"/lojas/{e}" for e in lojas_info.POR_ENDERECO)):
        html = _html(client, url)
        corpo = _corpo(html)
        assert not re.search(r"(?<![\w:])CS2\b", corpo), url
        assert not re.search(r"\b\d{2}/\d{2}/|20(2\d)\b", re.sub(r'(href|src|srcset)="[^"]*"', "", corpo)), url
        assert f'rel="canonical" href="http://localhost{url}"' in html
        for bloco in re.findall(r'ld\+json">(.*?)</script>', html, re.S):
            json.loads(bloco)
    assert client.get("/lojas/nada").status_code == client.get("/skin/nada").status_code == 404


def test_lojas_em_ordem_alfabetica_e_com_fonte_propria():
    for brasil in (True, False):
        nomes = [l.nome.lower() for l in lojas_info.LOJAS if l.brasil is brasil]
        assert nomes == sorted(nomes)
    for l in lojas_info.LOJAS:
        base = l.endereco.replace("-", "")
        assert l.fontes and all(base in u.split("/")[2] for _n, u in l.fontes), l.nome
        assert bool(l.cnpj) or "CNPJ" in l.empresa + " ".join(l.atencao), l.nome


def test_afiliado_declarado_so_com_codigo(client, monkeypatch):
    monkeypatch.delenv("LODOUT_AFILIADO_DMARKET", raising=False)
    assert "/ir/" not in _html(client, "/lojas/dmarket")
    monkeypatch.setenv("LODOUT_AFILIADO_DMARKET", "teste")
    html = _html(client, "/lojas/dmarket")
    assert 'href="/ir/dmarket"' in html and "link de afiliado" not in html  # 02/01/2027 (pedido do usuário)


def test_ingles_completo(client):
    textos = {t for l in lojas_info.LOJAS for t in (
        l.empresa, l.pagamento, l.taxa, l.entrega, l.reembolso, *l.atencao, *(n for n, _u in l.fontes)) if t}
    textos |= {t for p in lojas_info.PERGUNTAS for t in p}
    assert not [t for t in textos if t not in i18n_en.TEXTOS]
    client.set_cookie("pref_idioma", "en")
    for url, frase in (("/onde-comprar-skins", "Where to buy"), ("/lojas/csfloat", "trustworthy"),
                       ("/skins", "Most searched"), ("/skin/awp-asiimov", "Price at every wear")):
        html = _html(client, url)
        assert '<html lang="en"' in html and frase in html


def test_entradas(client, monkeypatch):
    mapa = _html(client, "/sitemap.xml")
    for url in ("/onde-comprar-skins", "/skins", "/skin/awp-dragon-lore", "/lojas/dashskins"):
        assert f"{url}</loc>" in mapa
    guias = _html(client, "/guias")
    assert 'href="/skins"' in guias and 'href="/onde-comprar-skins"' in guias
    _coleta(monkeypatch, [_item("AK-47 | Redline (Field-Tested)", 200.0), _item("AK-47 | Redline (Minimal Wear)", 900.0)])
    assert 'href="/skin/ak-47-redline"' in _html(client, "/item/AK-47 | Redline (Field-Tested)")


def test_skin_acima_do_teto_da_steam_tem_imagem_e_explica(client):
    assert set(sp.ICONES) <= set(sp.SKINS)
    corpo = _corpo(_html(client, "/skin/awp-dragon-lore"))
    assert "/icone/" in corpo and "valor máximo que a Steam aceita" in corpo
    assert client.get("/skins").get_data(as_text=True).count("/icone/") >= 9
