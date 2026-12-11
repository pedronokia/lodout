"""Pacote de identidade e confiança (11/12): Sobre, Termos, Transparência e rodapé."""
import re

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
    assert "Lodout — feito por" in rodape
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
    assert "11 de dezembro de 2026" in texto
    assert "Nenhum dos dois é previsão de lucro nem recomendação de investimento" in texto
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


@pytest.mark.parametrize("rota", ("/sobre", "/termos", "/transparencia"))
def test_paginas_em_ingles(client, rota):
    client.set_cookie("pref_idioma", "en")
    html = client.get(rota).data.decode("utf-8")
    assert '<html lang="en"' in html
    assert "This page is only in Portuguese" not in html
    assert "made by" in html
    assert "CS2" not in _visivel(html)


def test_paginas_novas_marcadas_como_traduzidas():
    assert {"termos", "transparencia"} <= i18n.PAGINAS_TRADUZIDAS
