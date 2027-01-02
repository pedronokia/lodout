"""Página Onde vender skins e títulos do Google (01/01/2027, ok do usuário)."""
import json
import re

import pytest

from lodout import portfolio
from lodout.public_site import i18n_en, onde_vender as ov, server


@pytest.fixture()
def client(tmp_path, monkeypatch):
    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _html(client, url="/onde-vender-skins", **kw):
    r = client.get(url, **kw)
    assert r.status_code == 200
    return r.get_data(as_text=True)


def _loja(grupo, nome):
    return next(l for l in grupo if l.nome == nome)


def test_sobra_desconta_a_venda_e_depois_o_saque():
    dash = _loja(ov.ANUNCIAR, "DashSkins.gg")
    assert ov.sobra(100, dash.pior) == 94.05
    br = _loja(ov.ANUNCIAR, "BRSKINS")
    assert (ov.sobra(100, br.pior), ov.sobra(100, br.melhor)) == (78.40, 90.17)
    assert ov.sobra_na_steam(100) == portfolio.recebe(100)


@pytest.mark.parametrize("grupo", [ov.ANUNCIAR, ov.DE_FORA])
def test_a_conta_bate_com_a_taxa_escrita(grupo):
    """Mudou o número e esqueceu o texto (ou o contrário)? Falha aqui."""
    for l in grupo:
        for taxa in {*l.pior, *l.melhor} - {0.0}:
            assert f"{taxa * 100:.2f}".rstrip("0").rstrip(".").replace(".", ",") + "%" in l.taxas, l.nome
        assert ov.sobra(100, l.pior) <= ov.sobra(100, l.melhor)
        assert l.fonte.startswith("https://")


def test_ordem_e_pelo_que_sobra():
    """No pior caso, como a própria página diz. Nunca por comissão."""
    for grupo in (ov.ANUNCIAR, ov.DE_FORA):
        sobras = [ov.sobra(100, l.pior) for l in grupo]
        assert sobras == sorted(sobras, reverse=True)


@pytest.mark.parametrize("bruto,valor", [
    ("50", 50), ("1.234,56", 1234.56), ("1,234.56", 1234.56), ("1.234", 1234),
    ("12.5", 12.5), ("R$ 80,00", 80), (None, 100), ("", 100), ("abc", 100),
    ("-5", 100), ("nan", 100), ("1e9", 100), ("99999999", 100), ("²", 100), ("1,2,3", 100),
])
def test_ler_valor(bruto, valor):
    assert ov.ler_valor(bruto) == valor


def test_pagina_calcula_e_nao_mostra_data(client):
    html = _html(client, "/onde-vender-skins?valor=200")
    assert "188,10" in html and 'value="200,00"' in html
    corpo = re.sub(r"<script.*?</script>", "", html.split("<main")[1].split("</main>")[0], flags=re.S)
    assert "CS2" not in corpo and not re.search(r"\d{2}/\d{2}|20\d\d", corpo)
    assert 'rel="canonical" href="http://localhost/onde-vender-skins"' in html
    for bloco in re.findall(r'ld\+json">(.*?)</script>', html, re.S):
        json.loads(bloco)


def test_valor_digitado_nao_vira_html(client):
    assert "<b>x" not in _html(client, "/onde-vender-skins?valor=<b>x")


def test_afiliado_so_com_codigo(client, monkeypatch):
    monkeypatch.delenv("LODOUT_AFILIADO_NESHASTORE", raising=False)
    assert "/ir/" not in _html(client)
    monkeypatch.setenv("LODOUT_AFILIADO_NESHASTORE", "teste")
    html = _html(client)
    assert 'href="/ir/neshastore"' in html and "link de afiliado" not in html  # 02/01/2027: sem a etiqueta, a pedido do usuário


def test_ingles_completo(client):
    textos = {t for g in (ov.ANUNCIAR, ov.VENDER_DIRETO, ov.DE_FORA) for l in g
              for t in (l.taxas, l.prazo, l.observacao) if t}
    textos |= {t for p in ov.PERGUNTAS for t in p}
    assert not [t for t in textos if t not in i18n_en.TEXTOS]
    client.set_cookie("pref_idioma", "en")
    html = _html(client)
    assert '<html lang="en"' in html and "Where to sell" in html and "Sobram" not in html


def test_entradas_para_a_pagina(client):
    for url in ("/guias", "/calculadora", "/sitemap.xml"):
        assert "/onde-vender-skins" in client.get(url).get_data(as_text=True), url


def test_titulos_do_google_dizem_cs2(client):
    titulos = []
    for url in ("/", "/catalogo", "/ranking", "/mercado", "/caixas", "/capsulas", "/guias",
                "/calculadora", "/trade-up", "/novidades", "/glossario", "/onde-vender-skins",
                "/onde-comprar-skins", "/lojas/dashskins", "/lojas/csfloat", "/skins",
                "/skin/awp-dragon-lore", "/skin/karambit-doppler"):
        t = re.search(r"<title>(.*?)</title>", _html(client, url)).group(1)
        assert "CS2" in t and t.endswith("— Lodout"), (url, t)
        titulos.append(t)
    assert len(set(titulos)) == len(titulos)
