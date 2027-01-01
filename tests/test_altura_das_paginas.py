"""Seção "80." do style.css (rodada de 31/12)."""
import re
from pathlib import Path

CSS = (Path(__file__).parents[1] / "lodout/public_site/static/style.css").read_text(encoding="utf-8")
SECAO = CSS[CSS.index("/* 80. Mesma altura"):]


def test_titulo_na_mesma_altura():
    alturas = re.findall(r"& main:is\(:has\(> \.cabecalho-pagina\)[^{]+\{[^}]*padding-top: (\d+)px", SECAO)
    assert alturas == ["40", "28"]


def test_botoes_da_lista_ficam_na_coluna_caixa():
    """Cobriam o nome da skin: começam onde a coluna "Caixa" começa."""
    def largura(coluna):
        return int(re.search(r"\.col-%s \{ width: (\d+)%%; \}" % coluna, CSS).group(1))
    antes = sum(largura(c) for c in ("item", "preco", "historico", "nota"))
    regra = re.search(r"\.tabela-candidatos \.celula-item-acoes \{([^}]+)\}", SECAO).group(1)
    assert f"left: {antes}%" in regra and f"width: {largura('caixa')}%" in regra
