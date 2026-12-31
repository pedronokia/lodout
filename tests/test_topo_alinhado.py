"""Topo alinhado (30/12, pedido do usuário, medido no betterstack.com)."""
from pathlib import Path

CSS = Path("lodout/public_site/static/style.css").read_text(encoding="utf-8")


def test_logo_do_tamanho_da_letra_e_menu_ao_lado():
    bloco = CSS.split("/* 66. Topo alinhado", 1)[1]
    assert "header.topo .logo-relevo { height: 16px; }" in bloco
    assert "flex: none; gap: 4px; margin: 0 0 0 12px;" in bloco  # não volta ao centro
    assert "header.topo .topo-linha { column-gap: 8px; }" in bloco
    assert "height: 32px; min-height: 0;" in bloco
