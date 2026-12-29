"""Versões da nota no Método (29/12, plano do usuário)."""
import re

from lodout import signals
from lodout.public_site import server, versoes_nota


def _pagina(lang=None):
    c = server.create_app().test_client()
    if lang:
        c.set_cookie("pref_idioma", lang)
    html = c.get("/metodo").get_data(as_text=True)
    bloco = html.split('id="versoes"', 1)[1].split("</section>", 1)[0]
    return html, re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", bloco))


def test_mudou_a_conta_registre_versao_nova():
    """Falhou? A conta da nota mudou: acrescente a versão nova no início de
    VERSOES (data no ar + o que mudou), sem apagar a anterior."""
    assert versoes_nota.impressao_da_conta() == versoes_nota.VERSOES[0]["impressao"]


def test_impressao_muda_com_o_peso(monkeypatch):
    antes = versoes_nota.impressao_da_conta()
    monkeypatch.setattr(signals, "_MEDIANA_PESO", 1.0)
    assert versoes_nota.impressao_da_conta() != antes


def test_versoes_em_ordem_e_a_primeira_nunca_sai():
    datas = [v["desde"] for v in versoes_nota.VERSOES]
    assert datas == sorted(datas, reverse=True) and len(set(datas)) == len(datas)
    assert datas[-1] == "2026-12-15"


def test_metodo_mostra_versao_prova_e_limites():
    html, texto = _pagina()
    assert 'href="#versoes"' in html
    assert "15 de dezembro de 2026" in texto and "em uso" in texto
    assert "Ainda não." in texto and "não separou" in texto
    assert "não prevê preço, não é recomendação de compra e não promete retorno" in texto
    for faixa in ("70 ou mais", "45 a 69", "menos de 45"):
        assert faixa in texto
    assert 'href="/status"' in html and 'href="/changelog"' in html
    assert "CS2" not in texto and "/100" not in texto


def test_metodo_versoes_em_ingles():
    _, texto = _pagina("en")
    assert "December 15, 2026" in texto and "Not yet." in texto
    assert "Entrou" not in texto and "Pesam" not in texto
