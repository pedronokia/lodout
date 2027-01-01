"""Página /float e os links do pente-fino (01/01/2027)."""
import json
import re

import pytest

from lodout.public_site import catalogo, float_info, i18n_en, server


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


def test_faixa_pelos_arquivos_do_jogo():
    asiimov = next(l for l in float_info.buscar("awp asiimov") if l["nome"] == "AWP | Asiimov")
    assert (asiimov["min"], asiimov["max"]) == (0.18, 1.0)
    assert asiimov["existe"] == [False, False, True, True, True]
    assert asiimov["endereco"] == "awp-asiimov"
    assert all(not all(l["existe"]) for l in float_info.procuradas())
    assert float_info.buscar("ak-47 redline")[0]["nome"] == "AK-47 | Redline"
    assert float_info.buscar("  ") == float_info.buscar("zzzz") == []


@pytest.mark.parametrize("texto,desgaste", [
    ("0,069", "Factory New"), ("0.07", "Minimal Wear"), (",38", "Well-Worn"), ("1", "Battle-Scarred")])
def test_numero_vira_desgaste(texto, desgaste):
    assert float_info.desgaste_do_numero(texto)[1] == desgaste


@pytest.mark.parametrize("texto", ["", "1,2", "-0,1", "AK-47", "47", "nan"])
def test_numero_invalido(texto):
    assert float_info.desgaste_do_numero(texto) is None


def test_pagina(client):
    html = _html(client, "/float")
    corpo = _corpo(html)
    assert "<title>Float no CS2" in html and not re.search(r"\bCS2\b", corpo)
    assert not re.search(r"\b20(2\d)\b", corpo)
    assert 'rel="canonical" href="http://localhost/float"' in _html(client, "/float?q=awp")
    for bloco in re.findall(r'ld\+json">(.*?)</script>', html, re.S):
        json.loads(bloco)
    assert "Testada em Campo" in corpo and "Battle-Scarred (BS)" in corpo and 'href="/skin/awp-asiimov"' in corpo
    assert 'class="float-linha raridade-covert"' in corpo  # nome na cor da raridade
    assert "Float 0,18 é Testada em Campo." in _html(client, "/float?q=0,18")
    assert "Não achamos essa skin" in _html(client, "/float?q=zzzz")
    assert "<b>x" not in _html(client, "/float?q=<b>x")


def test_ingles(client):
    assert not [t for p in float_info.PERGUNTAS for t in p if t not in i18n_en.TEXTOS]
    client.set_cookie("pref_idioma", "en")
    html = _html(client, "/float?q=0.18")
    assert '<html lang="en"' in html and "Float 0.18 is Field-Tested." in html


def test_entradas(client, monkeypatch):
    assert "/float</loc>" in _html(client, "/sitemap.xml")
    for url in ("/guias", "/glossario", "/skin/awp-asiimov"):
        assert 'href="/float"' in _html(client, url), url
    monkeypatch.setattr(catalogo, "item", lambda nome: {"nome": nome, "preco": 900.0, "a_venda": 10})
    assert 'href="/skin/awp-asiimov"' in _html(client, "/item/AWP | Asiimov (Field-Tested)")
