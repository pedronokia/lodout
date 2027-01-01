"""Seção "81." do style.css (rodada de 31/12)."""
from pathlib import Path

SITE = Path(__file__).parents[1] / "lodout/public_site"
CSS = (SITE / "static/style.css").read_text(encoding="utf-8")


def test_nome_na_cor_da_raridade_nas_listas_que_faltavam():
    bloco = CSS[CSS.index("/* 77. Sem linha"):CSS.index("/* 78. Mesmo item")]
    cor = next(x for x in bloco.splitlines() if "color: var(--nome-rar" in x)
    for caixa, nome, modelo in (
        (".guia-item-principal", "guia-item-nome", "guia_detalhe.html"),
        (".celula-comparar-cabecalho", "comparar-nome", "comparar.html"),
        (".skins-coleta-item", "skins-coleta-nome", "partials/_skins_da_coleta.html"),
        (".conta-tile", "conta-tile-nome", "conta.html"),
    ):
        assert bloco.count(caixa + ")") + bloco.count(caixa + ",") >= 7, caixa
        assert "." + nome in cor
        html = (SITE / "templates" / modelo).read_text(encoding="utf-8")
        assert f'class="{nome}"' in html and caixa[1:] in html


def test_gaveta_do_ranking_sem_o_triangulo_do_navegador():
    secao = CSS[CSS.index("/* 81. Parte"):]
    assert ".ranking-mais-dados > .item-gaveta-titulo { display: flex;" in secao
