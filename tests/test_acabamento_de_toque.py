"""Acabamento de toque e alinhamento (rodada de 01/01; seção "82." do style.css)."""
import re
from pathlib import Path

CSS = (Path(__file__).parent.parent / "lodout/public_site/static/style.css").read_text(encoding="utf-8")
SECAO = CSS[CSS.index("/* 82. "):]


def test_nenhuma_transicao_de_tudo():
    """`all` anima até largura e altura quando a página carrega ou muda de tamanho."""
    assert not re.search(r"transition(-property)?:\s*all\b", CSS)


def test_botoes_respondem_ao_apertar_e_respeitam_reduzir_movimento():
    assert ":active { scale: .97; }" in SECAO
    assert "prefers-reduced-motion: reduce" in SECAO


def test_faixa_de_skins_separa_o_desgaste():
    modelo = Path(__file__).parent.parent / "lodout/public_site/templates/partials/_skins_da_coleta.html"
    assert "s.name_fmt|titulo_com_desgaste" in modelo.read_text(encoding="utf-8")
