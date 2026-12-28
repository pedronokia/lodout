"""Menos rolagem no celular (28/12): faixas que não cabem correm de lado."""
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1] / "lodout" / "public_site"
CSS = (RAIZ / "static" / "style.css").read_text(encoding="utf-8")
CAMADA = CSS[CSS.index("/* 45. Menos rolagem no celular"):]


def test_faixas_rolam_de_lado_so_no_celular():
    bloco = CAMADA[CAMADA.index("@media screen and (max-width: 640px)"):]
    for classe in (".guia-meta-barra", ".caixas-abas", ".caixas-ordenar",
                   ".caixas-anos-barra", ".indice-glossario"):
        assert classe in bloco
    assert "overflow-x: auto" in bloco
    assert "mask-image" in bloco  # mostra que a faixa continua


def test_legenda_das_cores_segue_com_nome_para_leitor_de_tela():
    """No celular o botão mostra só as cores; o texto continua no HTML."""
    modelo = (RAIZ / "templates" / "partials" / "_legenda_raridade.html").read_text(encoding="utf-8")
    assert "{{ t('Cores da borda') }}" in modelo
    assert ".popover-legenda-toggle { position: relative; width: 44px;" in CAMADA


def test_guias_enchem_as_duas_fileiras_no_computador():
    assert ".guias-grade { grid-template-columns: repeat(4," in CAMADA


def test_status_nao_repete_a_coleta():
    html = (RAIZ / "templates" / "status.html").read_text(encoding="utf-8")
    assert "inclusive quando falha" not in html
