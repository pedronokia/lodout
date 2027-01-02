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
        monkeypatch.setattr(mercado, "resumo", lambda: {"dia": 20814, "periodos": {"7": {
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
    # 30/12 (pedido do usuário): a lista completa saiu daqui para o Catálogo.
    assert "grade-cards" not in home and "abas-categoria" not in home
    assert 'href="/catalogo"' in home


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


def test_so_a_porcentagem_sem_grafico(abrir):
    """28/12: o dono viu o gráfico do mercado e a linha de preço de cada
    item e não gostou de nenhum dos dois: fica só a porcentagem."""
    home = abrir()
    bloco = home[home.index('class="home-mov"'):home.index('class="home-mov-ranking"')]
    assert "mercado-grafico" not in bloco and "sparkline" not in bloco


def test_foco_no_mercado_no_topo_e_lista_com_titulo(abrir):
    """28/12 (pedido do dono): "apenas um botão, o de login".
    Mercado e Ranking estão no menu; inventário e calculadora ficam só no rodapé."""
    home = abrir()
    # 02/01/2027: a faixa da caixa do dia, pedida por ele, vem entre as duas partes.
    topo = home[home.index("home-acoes-topo"):home.index('class="home-caixa')]
    assert topo.count('class="botao-') == 1 and 'class="botao-primario" href="/entrar"' in topo
    antes_do_rodape, rodape = home.split("<footer", 1)
    for href in ('href="/avaliar"', 'href="/trade-up"'):
        assert href not in antes_do_rodape and href in rodape
    assert "home-ferramentas" not in home  # uma vez só na página
    assert "so_skins=1" not in home  # o atalho "Só skins" é do Catálogo


def test_tablet_poe_a_skin_ao_lado_do_titulo():
    """No tablet a skin em destaque descia e deixava um vazio à esquerda."""
    from pathlib import Path
    css = (Path(__file__).parents[1] / "lodout/public_site/static/style.css").read_text(encoding="utf-8")
    bloco = css.split("/* Tablet (28/12)")[1][:700]
    assert "(min-width: 641px) and (max-width: 1099px)" in bloco
    assert "grid-template-columns: minmax(0, 1.1fr) minmax(0, 0.9fr)" in bloco
