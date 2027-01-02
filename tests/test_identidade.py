"""Pacote de identidade e confiança (11/12): Sobre, Termos, Transparência e rodapé."""
import re
from pathlib import Path

import pytest

from lodout.public_site import i18n
from lodout.public_site.server import create_app
from tests.test_wave13_seo import _validar_jsonld

@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


_STEAM = "https://steamcommunity.com/profiles/76561199685192075"
_CONTATO = "contato@lodout.com"
_PAGINAS_NOVAS = ("/termos", "/transparencia")
_TODAS = ("/", "/ranking", "/metodo", "/sobre", "/faq", "/glossario", "/como-usar",
          "/privacidade", "/status", "/changelog", "/api", "/novidades", "/comparar",
          "/avaliar", "/guias", "/caixas", "/capsulas", "/calculadora", *_PAGINAS_NOVAS)


def _visivel(html: str) -> str:
    html = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S)
    return re.sub(r"<[^>]+>", " ", html)


@pytest.mark.parametrize("rota", _TODAS)
def test_rodape_completo_em_todas_as_paginas(client, rota):
    resp = client.get(rota)
    assert resp.status_code == 200, rota
    html = resp.data.decode("utf-8")
    rodape = html[html.index('class="rodape-base"') - 2000:]
    assert "Feito por <a" in rodape  # sem "Lodout —" desde 30/12 (pedido do usuário)
    assert f'href="{_STEAM}"' in rodape
    assert f'href="mailto:{_CONTATO}"' in rodape
    for destino in ("/sobre", "/metodo", "/faq", "/privacidade", "/termos", "/transparencia"):
        assert f'href="{destino}"' in html, (rota, destino)
    assert "Não é afiliado à Valve" in html


@pytest.mark.parametrize("rota", _PAGINAS_NOVAS)
def test_paginas_novas_no_ar_com_jsonld_e_sitemap(client, rota):
    html = client.get(rota).data.decode("utf-8")
    assert _validar_jsonld(html, rota) >= 1
    assert f'mailto:{_CONTATO}' in html
    assert "CS2" not in _visivel(html)
    assert rota in client.get("/sitemap.xml").data.decode("utf-8")


def test_termos_datado_e_sem_promessa(client):
    texto = _visivel(client.get("/termos").data.decode("utf-8"))
    assert "25 de dezembro de 2026" in texto
    assert "não são previsão de lucro nem recomendação de investimento" in texto
    assert "fontes públicas" in texto
    assert "CNPJ" not in texto


def test_transparencia_tem_antifraude(client):
    texto = _visivel(client.get("/transparencia").data.decode("utf-8"))
    assert "nunca" in texto and "Steam Guard" in texto and "chave de API" in texto
    assert "lodout.com" in texto
    assert "comissão" in texto


def test_sobre_sem_expressoes_vagas_e_com_quem_faz(client):
    texto = _visivel(client.get("/sobre").data.decode("utf-8"))
    assert "uma pessoa" not in texto
    assert "servidor gratuito" not in texto
    assert "Sou o nokia, jogo" in texto
    assert "Não vende skins" in texto and "Não guarda seus itens" in texto
    assert "comissão" in texto and _CONTATO in texto
    faq = client.get("/faq").data.decode("utf-8")
    assert "uma pessoa" not in faq


def test_sobre_diz_o_que_nunca_faz(client):
    """29/12: cinco promessas curtas, a não-afiliação e o caminho do antifraude."""
    html = client.get("/sobre").data.decode("utf-8")
    bloco = html.split('id="nunca-faz"', 1)[1].split("<h2", 1)[0]
    texto = _visivel(bloco)
    assert bloco.count("<li>") == 5
    for frase in ("Não vende skins", "nem seu dinheiro", "Não pede senha", "nem chave de API",
                  "nem a entrega das lojas", "Não promete lucro", "não é afiliado à Valve", "lodout.com"):
        assert frase in texto
    assert 'href="/transparencia#golpes"' in bloco
    assert 'id="golpes"' in client.get("/transparencia").data.decode("utf-8")


@pytest.mark.parametrize("rota", ("/sobre", "/termos", "/transparencia"))
def test_paginas_em_ingles(client, rota):
    client.set_cookie("pref_idioma", "en")
    html = client.get(rota).data.decode("utf-8")
    assert '<html lang="en"' in html
    assert "This page is only in Portuguese" not in html
    assert "Made by <a" in html
    assert "CS2" not in _visivel(html.split("</head>", 1)[1])  # 01/01/2027: "CS2" vale só no <head> (título do Google); no corpo, não.


def test_paginas_novas_marcadas_como_traduzidas():
    assert {"termos", "transparencia"} <= i18n.PAGINAS_TRADUZIDAS


def test_rodape_compacto(client):
    """11/12, pedido do usuário: Explorar enxuta (sem Início e Status, que
    estão no topo e na linha de frescor; Novidades e Mudanças num link
    só, com as duas páginas ligadas), Entenda igual e os links legais na
    barra de baixo, em letra menor. 01/01/2027, ok do usuário: entraram Skins
    mais procuradas, Onde comprar e Onde vender."""
    html = client.get("/").data.decode("utf-8")
    rodape = html[html.index('<footer class="rodape"'):]
    nav = rodape.split('class="rodape-nav"', 1)[1].split("</nav>", 1)[0]
    explorar_e_ferr, entenda = nav.split('<div class="rodape-nav-grupo">', 1)
    explorar, ferramentas = explorar_e_ferr.split('<div class="rodape-nav-grupo rodape-nav-ferramentas">', 1)
    hrefs = lambda t: re.findall(r'href="([^"]+)"', t)
    assert hrefs(explorar) == ["/ranking", "/skins", "/caixas", "/capsulas", "/guias", "/novidades"]
    assert "Novidades e mudanças" in explorar
    assert hrefs(ferramentas) == ["/onde-comprar-skins", "/onde-vender-skins", "/avaliar", "/calculadora", "/trade-up", "/conta"]
    assert hrefs(entenda) == ["/como-usar", "/metodo", "/faq", "/glossario", "/sobre"]
    base = rodape.split('class="rodape-base"', 1)[1]
    legal = base.split('class="rodape-legal"', 1)[1].split("</nav>", 1)[0]
    assert hrefs(legal) == ["/privacidade", "/termos", "/transparencia", "/api", "/feed.xml"]
    assert "rodape-donate" in base and "contato@lodout.com" in base
    # 14/12: contador de visitas saiu do rodapé público e fica só no /admin.
    coluna_marca = rodape.split('class="rodape-marca"', 1)[1].split('class="rodape-nav"', 1)[0]
    assert "visita" not in coluna_marca and "visita" not in base
    assert "rodape-marca-detalhe" in coluna_marca
    marca = rodape.split('class="rodape-marca-texto"', 1)[1].split("</p>", 1)[0]
    assert marca.count("<span>") == 2 and "Não é afiliado à Valve" in marca
    assert "CS2" not in _visivel(rodape)
    # Mudanças continua a um clique: as duas páginas se ligam.
    assert 'href="/changelog"' in client.get("/novidades").data.decode("utf-8")
    assert 'href="/novidades"' in client.get("/changelog").data.decode("utf-8")
    css = (Path(__file__).resolve().parents[1] / "lodout/public_site/static/style.css").read_text(encoding="utf-8")
    assert ".rodape-legal {" in css and "font-size: var(--fs-2xs);" in css.split(".rodape-legal {", 1)[1].split("}", 1)[0]


def test_instagram_no_rodape_abre_em_outra_aba(client):
    """02/01/2027 (pedido do usuário): "lodout com 2T no final", clicável."""
    html = client.get("/sobre").get_data(as_text=True)
    redes = html.split('class="rodape-redes"', 1)[1].split("</ul>", 1)[0]
    assert 'href="https://www.instagram.com/lodoutt/" target="_blank" rel="noopener"' in redes
    assert "Instagram do Lodout (abre em outra aba)" in redes
