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


def test_dourado_fora_do_resumo_da_conta():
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


def test_motivo_do_alerta_so_ao_clicar():
    # 31/12 (pedido do usuário): sem frase à vista, sem `title` e sem abrir com o mouse.
    html = (RAIZ / "templates" / "conta_watchlist.html").read_text(encoding="utf-8")
    botao = html.split("alerta-botao", 1)[1].split("</button>", 1)[0]
    assert "data-so-clique" in botao and "popovertarget=" in botao and "title=" not in botao
    assert 'class="alerta-motivo"' not in html
    js = (RAIZ / "static" / "ajuda.js").read_text(encoding="utf-8")
    assert '!botao.hasAttribute("data-so-clique")' in js


def test_resumo_do_item_tem_um_padrao_so():
    html = (RAIZ / "templates" / "item.html").read_text(encoding="utf-8")
    quadro = html.split('class="resumo-cards resumo-cards-item"', 1)[1].split("</section>", 1)[0]
    # Nota, preço, loja, caixa (2 formas), risco e liquidez: rótulo antes do valor.
    assert quadro.count('class="res-rotulo"') == quadro.count('class="res-valor') == 7
    assert quadro.index("res-rotulo") < quadro.index("res-valor")
    assert "card-valor" not in quadro and "item-rl-" not in quadro


def test_mais_barato_abre_a_loja():
    html = (RAIZ / "templates" / "item.html").read_text(encoding="utf-8")
    bloco = html.split('class="card res-loja"', 1)[1].split("</a>", 1)[0]
    assert "url_for('ir_parceiro', slug=loja_barata.slug, item=item.name)" in bloco
    assert 'rel="sponsored noopener noreferrer"' in bloco
    assert "t('Ver na {loja}'" in bloco
    # 02/01/2027 (pedido do usuário): nenhum link de loja leva a etiqueta; a
    # explicação de como o site se paga continua na Transparência.
    for modelo in (RAIZ / "templates").rglob("*.html"):
        assert "t('link de afiliado')" not in modelo.read_text(encoding="utf-8"), modelo.name
    assert "pode pagar uma comissão ao Lodout" in (RAIZ / "templates" / "transparencia.html").read_text(encoding="utf-8")
