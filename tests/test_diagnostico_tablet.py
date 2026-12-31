"""Conta, tablet e inglês (31/12): o que não pode voltar."""
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1] / "lodout" / "public_site"
CSS = (RAIZ / "static" / "style.css").read_text(encoding="utf-8").split("/* 72. Diagnóstico da conta", 1)[1]


def _bloco(condicao: str) -> str:
    """Todas as regras dentro de `@media screen and <condicao>` da seção 72."""
    return "".join(re.findall(
        r"@media screen and " + re.escape(condicao) + r" \{\n(.*?)\n  \}", CSS, re.S))


def test_lojas_do_item_nao_se_cobrem_no_tablet():
    # A linha única só cabe a partir de 1100 px (medido em 31/12).
    regras = _bloco("(min-width: 641px) and (max-width: 1099px)")
    assert ".parceiro-compra-corpo { flex: 1 1 0; flex-direction: column;" in regras
    assert ".parceiro-compra-preco { flex-direction: column-reverse;" in regras
    assert "ul.lista-parceiros-compra { display: grid; grid-template-columns: minmax(0, 1fr); }" in _bloco("(max-width: 640px)")


def test_acoes_dos_favoritos_valem_nos_dois_idiomas():
    assert "tr.linha-watchlist > td:is(:first-child, :last-child) { grid-column: 1 / -1; }" in _bloco("(max-width: 640px)")
    assert "[data-label=" not in CSS


def test_dourado_fora_do_preco_de_loja_e_do_resumo():
    assert "a.valor-total.loja-barata-linha { color: var(--text); }" in CSS
    assert ".card-falta:not(.card-pronto) .card-valor { color: var(--text-bright); }" in CSS


def test_loja_so_com_simbolo_diz_o_nome():
    html = (RAIZ / "templates" / "conta_watchlist.html").read_text(encoding="utf-8")
    chip = html.split('class="parceiro-chip"', 1)[1].split("</a>", 1)[0]
    assert 'title="{{ p.nome }}"' in chip and "aria-label=" in chip and "parceiro-chip-nome" in chip


def test_alerta_com_virgula_salva_o_mesmo_valor():
    from lodout.public_site import fmt
    html = (RAIZ / "templates" / "conta_watchlist.html").read_text(encoding="utf-8")
    for campo in ("price_below", "baseline_price"):
        entrada = next(li for li in html.splitlines() if f'name="{campo}"' in li)
        assert 'type="text"' in entrada and "replace('.', ',')" in entrada
    assert fmt.ler_reais("1500,00") == 1500.0


def test_ref_global_diz_a_cobertura():
    from lodout.public_site import i18n_en
    html = (RAIZ / "templates" / "conta.html").read_text(encoding="utf-8")
    assert "buff163_resumo.cobertos < buff163_resumo.total_itens" in html
    assert i18n_en.TEXTOS["em {n} de {total} itens"] == "on {n} of {total} items"
