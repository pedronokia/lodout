"""Diagnóstico de 22/12 (3ª rodada): textos que saíam em português no
site em inglês e o rótulo de raridade das caixas no pódio do Ranking."""
from unittest import mock

from lodout.public_site import i18n, raridade, server


def _en():
    return mock.patch.object(i18n, "ingles", return_value=True)


def test_caixa_aposentada_com_data_traduzida():
    rotulo = "Gallery Case (aposentada em 01/10/2025)"
    with _en():
        assert server._rotulo_caixa(rotulo, "Gallery Case") == "Retired Oct 1, 2025"
        assert server._rotulo_caixa_partes(rotulo, "AK-47 | X")[1] == "Retired Oct 1, 2025"
        assert server._rotulo_caixa(rotulo, "AK-47 | X") == "Gallery Case (retired Oct 1, 2025)"
    # Em português não muda.
    assert server._rotulo_caixa(rotulo, "Gallery Case") == "Aposentada em 01/10/2025"


def test_motivos_do_alerta_de_alta_traduzidos():
    with _en():
        assert (server._motivo_sem_pontos("Sinal de alerta: Em 78% do maior preço já registrado (-2)")
                == "Warning sign: At 78% of the all-time high")
        assert (i18n.traduzir("Alerta de subida rápida: Em 95% do maior preço já registrado, "
                              "Subiu 34% em 30 dias (-15)")
                == "Fast-rise alert: At 95% of the all-time high, Up 34% in 30 days (-15)")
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
