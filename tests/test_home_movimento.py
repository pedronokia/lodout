"""Altas e quedas na abertura da home, no lugar do Top 20 (28/12)."""
from __future__ import annotations

import re

import pytest

from lodout.public_site import mercado, server
from tests.test_completude_nota import _cliente, _completo


def _itens(n, sinal):
    return [{"name": f"AWP | {'Alta' if sinal > 0 else 'Queda'} {i} (Field-Tested)",
             "preco": 20.0 + i, "pct": sinal * (50.0 - i)} for i in range(n)]


@pytest.fixture
def abrir(tmp_path, monkeypatch):
    c = _cliente(tmp_path, monkeypatch, [
        _completo(f"Glock-18 | Skin {i} (Field-Tested)", 90 - i) for i in range(25)])

    def _abrir(altas=8, quedas=8, recente=True, url="/"):
        monkeypatch.setattr(mercado, "resumo", lambda: {"dia": 20814, "indice": [
            [20800, 100.0], [20807, 101.0], [20814, 105.5]], "periodos": {"7": {
            "pct": 4.5, "n": 1000, "subiram": 600, "cairam": 300, "estaveis": 100,
            "altas": _itens(altas, 1), "quedas": _itens(quedas, -1)}}})
        monkeypatch.setattr(mercado, "recente", lambda *a, **k: recente)
        return c.get(url).get_data(as_text=True)
    _abrir.cliente = c
    return _abrir


def test_home_abre_com_altas_e_quedas_e_leva_ao_ranking(abrir):
    home = abrir()
    bloco = re.search(r'<section class="home-mov".*?</a>\s*</section>', home, re.S).group(0)
    assert bloco.count('class="home-mov-item') == 2 * server._MOV_N
    assert "Subiu 50,0% em 7 dias" in bloco and "Caiu 50,0% em 7 dias" in bloco
    assert "600 subiram" in bloco and "300 caíram" in bloco
    assert "Não é previsão." in bloco
    assert 'class="home-mov-ranking" href="/ranking"' in bloco
    assert 'href="/mercado"' in bloco
    assert "Top 20 de hoje" not in home and "home-top-hoje" not in home
    # A lista completa, com abas e filtros, continua logo abaixo.
    assert "Glock-18" in home.split("home-mov-ranking")[-1]


@pytest.mark.parametrize("caso", [{"recente": False}, {"altas": 2}, {"quedas": 0}])
def test_sem_dado_bom_volta_o_top_20(abrir, caso):
    home = abrir(**caso)
    assert 'class="home-mov"' not in home
    assert "Top 20 de hoje" in home


def test_busca_e_filtro_nao_mostram_o_bloco(abrir):
    for url in ("/?q=glock", "/?categoria=Rifles", "/?pagina=2"):
        assert 'class="home-mov"' not in abrir(url=url)


def test_em_ingles(abrir):
    abrir.cliente.set_cookie("pref_idioma", "en")
    home = abrir()
    for frase in ("Biggest gains", "Biggest drops", "It is not a forecast."):
        assert frase in home


def test_graficos_do_mercado_e_de_cada_item(abrir, monkeypatch):
    """28/12: o caminho do mercado e a linha de 7 dias de cada item saem do
    que já está guardado; sem histórico, a linha some e o resto fica."""
    from lodout import fonte_skinstrack
    monkeypatch.setattr(server, "_MOV_LINHAS", {"dia": None, "linhas": {}})
    lidos = []

    def serie(nome):
        if nome.startswith("AWP"):
            lidos.append(nome)
        return [] if "Queda" in nome else [[1e9 + d * 86400, 10.0 + d, 0, 0] for d in range(12)]
    monkeypatch.setattr(fonte_skinstrack, "serie", serie)
    for _ in range(2):
        home = abrir()
    assert len(lidos) == 2 * server._MOV_N  # a 2ª visita não relê
    altas, quedas = home.split('id="mov-quedas"')
    assert altas.count('class="home-mov-linha"') == server._MOV_N
    assert 'class="home-mov-linha"' not in quedas
    assert 'class="mercado-linha"' in altas and "+5,9%" in altas


def test_ferramentas_no_topo_e_lista_com_titulo(abrir):
    home = abrir()
    topo = home[home.index("home-acoes-topo"):home.index('class="home-mov"')]
    assert 'class="botao-primario" href="/avaliar"' in topo and 'href="/trade-up"' in topo
    assert "home-ferramentas" not in home  # uma vez só na página
    assert home.count('id="todos-os-itens"') == 1
    assert 'href="/?so_skins=1"' in home[home.index('id="todos-os-itens"'):]
