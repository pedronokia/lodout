"""Auditoria de 01/01/2027: a escolha de idioma e moeda nunca leva para outro
site, e as páginas de ajuda têm título e descrição próprios no Google."""
import re

import pytest

from lodout.public_site import server


@pytest.fixture()
def client():
    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client()


@pytest.mark.parametrize("destino", [
    "/%09/evil.example",      # o navegador apaga o TAB: vira //evil.example
    "/%09%09//evil.example",
    "/%0a/evil.example",
    "/%0d%0a/evil.example",
    "/%7f/evil.example",
    "%09//evil.example",
    "//evil.example",
    "/%5Cevil.example",
    "https://evil.example",
])
@pytest.mark.parametrize("rota", ["/preferencias?idioma=pt", "/preferencias/moeda?moeda=USD"])
def test_preferencias_nunca_levam_para_outro_site(client, rota, destino):
    resp = client.get(f"{rota}&voltar={destino}")
    assert resp.status_code == 303
    assert resp.headers["Location"] == "/"


@pytest.mark.parametrize("url", ["/faq", "/metodo", "/status", "/sobre", "/como-usar"])
def test_titulo_e_descricao_dizem_do_que_a_pagina_trata(client, url):
    corpo = client.get(url).get_data(as_text=True)
    titulo = re.search(r"<title>([^<]+)</title>", corpo)[1]
    descricao = re.search(r'name="description" content="([^"]+)"', corpo)[1]
    assert "skins de CS2" in titulo and len(titulo) <= 65
    assert "CS2" in corpo.split("</head>")[0] and 70 <= len(descricao) <= 160
    client.set_cookie("pref_idioma", "en")
    ingles = client.get(url).get_data(as_text=True)
    assert "CS2 skin" in re.search(r"<title>([^<]+)</title>", ingles)[1]


def test_botao_de_copiar_do_ranking_comeca_pelo_valor_que_se_ve():
    """Quem usa comando de voz fala o que está escrito no botão (WCAG 2.5.3)."""
    from pathlib import Path
    html = (Path(server.__file__).parent / "templates" / "ranking.html").read_text(encoding="utf-8")
    assert "t('{valor}, copiar encomenda sugerida para {nome}'" in html
