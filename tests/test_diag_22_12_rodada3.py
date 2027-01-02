"""Diagnóstico de 22/12 (3ª rodada): textos que saíam em português no
site em inglês e o rótulo de raridade das caixas no pódio do Ranking."""
from unittest import mock

from lodout.public_site import i18n, raridade, server


def _en():
    return mock.patch.object(i18n, "ingles", return_value=True)


def test_toda_caixa_no_mesmo_formato():
    """29/12: a data de saída registrada não muda o formato, e o ano é dito
    como o de lançamento (é o que `cases.py` guarda)."""
    rotulo = "Gallery Case (aposentada em 01/10/2025)"
    with _en():
        assert server._rotulo_caixa(rotulo, "Gallery Case") == "Discontinued · released in 2024"
        assert server._rotulo_caixa_partes(rotulo, "AK-47 | X")[1] == "Discontinued · released in 2024"
        assert server._rotulo_caixa(rotulo, "AK-47 | X") == "Gallery Case (discontinued, released in 2024)"
        assert i18n.traduzir("saiu em 01/10/2025") == "left the game Oct 1, 2025"
    assert server._rotulo_caixa(rotulo, "Gallery Case") == "Descontinuada · lançada em 2024"
    assert server._rotulo_caixa("Shadow Case (descontinuada, 2015)", "Shadow Case") == "Descontinuada · lançada em 2015"
    assert server._rotulo_caixa("Fever Case (ativa)", "Fever Case") == "Ativa"
    assert i18n.traduzir("Descontinuada há 11 anos (+2)").startswith("Descontinuada, lançada há 11 anos")


def test_motivos_do_alerta_de_alta_traduzidos():
    with _en():
        assert (server._motivo_sem_pontos("Sinal de alerta: Em 78% do maior preço já registrado (-2)")
                == "Warning sign: At 78% of the all-time high")
        assert (i18n.traduzir("Alerta de subida rápida: Em 95% do maior preço já registrado, "
                              "Subiu 34% em 30 dias (-15)")
                == "Fast-rise alert: At 95% of the all-time high, "
                       # 01/01/2027: a regra, e não um 2º número para os mesmos 30 dias
                       "sale price up 20% or more in 30 days (-15)")
        assert "2.3x above normal" in i18n.traduzir(
            "Sinal de alerta: Vendas da última semana 2.3x acima do normal")


def test_descricoes_dos_guias_tem_traducao():
    from lodout.public_site import guias, i18n_en
    faltando = []
    for g in guias.GUIAS.values() if isinstance(guias.GUIAS, dict) else guias.GUIAS:
        for campo in ("titulo", "titulo_seo", "descricao", "introducao"):
            texto = getattr(g, campo, None) if not isinstance(g, dict) else g.get(campo)
            if texto and texto not in i18n_en.TEXTOS:
                faltando.append(texto[:60])
    assert not faltando, faltando


def test_caixa_cinza_e_basico_no_podio():
    assert raridade.raridade_curta("raridade-consumer", "Gamma Case") == "Básico"
    with _en():
        assert raridade.raridade_curta("raridade-consumer", "Gamma Case") == "Base Grade"


def test_podio_tem_a_mesma_acao_nos_tres_cartoes():
    """V5 (22/12): 'Encomenda R$ x' num cartão e 'Ver item' nos outros
    confundia. Copiar só quando os três têm a fila; senão Ver item nos três."""
    from pathlib import Path
    src = (Path(__file__).resolve().parent.parent / "lodout" / "public_site"
           / "templates" / "ranking.html").read_text(encoding="utf-8")
    bloco = src.split('class="ranking-podio"', 1)[1].split("</section>", 1)[0]
    assert "{% if _podio_enc %}" in bloco
    assert "selectattr('encomenda')|list|length == 3" in src


def test_queda_de_preco_nao_fica_verde_e_selo_do_cartao_e_a_raridade():
    """V5 (22/12): 'X% abaixo de hoje' e o desconto de loja ficavam verdes;
    o selo de cima do cartão alternava entre desgaste e categoria."""
    from pathlib import Path
    raiz = Path(__file__).resolve().parent.parent / "lodout" / "public_site"
    css = (raiz / "static" / "style.css").read_text(encoding="utf-8")
    fim = css[css.index("/* V5. Queda de preço não aparece em verde"):]
    assert ".encomenda-preco-hoje" in fim and ".cartao-item-desconto-loja" in fim
    idx = (raiz / "templates" / "index.html").read_text(encoding="utf-8")
    assert "{{ _desgaste or _rar }}" not in idx
    assert idx.count("{{ _rar or _desgaste }}") == 2
