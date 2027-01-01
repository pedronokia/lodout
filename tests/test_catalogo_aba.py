"""A lista de itens saiu da página inicial para a aba Catálogo (30/12)."""
from __future__ import annotations

import pytest

from tests.test_completude_nota import _cliente, _completo


@pytest.fixture
def cliente(tmp_path, monkeypatch):
    return _cliente(tmp_path, monkeypatch, [
        _completo(f"Glock-18 | Skin {i} (Field-Tested)", 90 - i) for i in range(25)])


@pytest.mark.parametrize("consulta", [
    "q=glock", "categoria=Pistolas", "pagina=2", "ordenar=preco", "ver=lista",
    "nota_min=70", "so_skins=1", "abrir_filtros=1", "q=ak&utm_source=x"])
def test_endereco_antigo_da_lista_leva_ao_catalogo(cliente, consulta):
    r = cliente.get(f"/?{consulta}")
    assert r.status_code == 302 and r.headers["Location"] == f"/catalogo?{consulta}"


def test_link_de_campanha_abre_a_pagina_inicial(cliente):
    assert cliente.get("/?utm_source=x").status_code == 200


def test_aba_no_topo_e_na_barra_do_celular(cliente):
    body = cliente.get("/catalogo").get_data(as_text=True)
    for nav in ("nav-principal", "nav-inferior"):
        trecho = body.split(f'class="{nav}"', 1)[1].split("</nav>", 1)[0]
        assert 'href="/catalogo" aria-current="page"' in trecho
        assert trecho.count("aria-current") == 1
    assert body.count("<h1") == 1 and '/catalogo">' in body.split('rel="canonical"', 1)[1][:80]


def test_catalogo_nao_repete_a_abertura(cliente):
    body = cliente.get("/catalogo").get_data(as_text=True)
    for marca in ("home-abertura", "home-mov", "home-top-hoje"):
        assert marca not in body
    assert "/catalogo</loc>" in cliente.get("/sitemap.xml").get_data(as_text=True)


def test_sem_coleta_as_duas_paginas_abrem(tmp_path, monkeypatch):
    c = _cliente(tmp_path, monkeypatch, [])
    assert c.get("/").status_code == 200 and c.get("/catalogo").status_code == 200


def test_alto_do_catalogo_em_linhas_unicas(cliente):
    """31/12 (pedido do usuário): estado, categorias e ordem, uma linha cada."""
    from pathlib import Path

    from lodout.public_site import server
    body = cliente.get("/catalogo").get_data(as_text=True)
    assert body.count('class="catalogo-estado"') == 1 and body.count('class="catalogo-abas"') == 1
    assert body.index('class="catalogo-estado"') < body.index('class="catalogo-abas"') < body.index('class="barra-visao"')
    assert 'class="catalogo-estado"' not in cliente.get("/").get_data(as_text=True)
    modelo = (Path(server.__file__).parent / "templates" / "index.html").read_text(encoding="utf-8")
    barra = modelo.split('<nav class="barra-visao"', 1)[1].split("</nav>", 1)[0]
    assert "catalogo-periodo" in barra
