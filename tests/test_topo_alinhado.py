"""Topo alinhado (30/12, pedido do usuário, medido no betterstack.com)."""
from pathlib import Path

CSS = Path("lodout/public_site/static/style.css").read_text(encoding="utf-8")


def test_logo_do_tamanho_da_letra_e_menu_ao_lado():
    bloco = CSS.split("/* 66. Topo alinhado", 1)[1]
    # 02/01/2027 (escolha do usuário): a caixa no lugar da palavra; o menu fica no cinza.
    assert "& .logo-caixa { display: block; width: 42px; height: 42px;" in CSS
    assert ':hover, :focus-visible) { color: var(--text-muted); }' in bloco
    assert "flex: none; gap: 4px; margin: 0 0 0 12px;" in bloco  # não volta ao centro
    assert "header.topo .topo-linha { column-gap: 8px; }" in bloco
    assert "height: 32px; min-height: 0;" in bloco


def test_menu_do_topo_menor_e_titulos_do_rodape_maiores():
    """31/12 (pedidos do usuário): menu do topo 1 ponto menor (12 px) e os títulos
    das colunas do rodapé 1 ponto maiores que os links, no celular e no computador."""
    from pathlib import Path

    from lodout.public_site import server
    css = (Path(server.__file__).parent / "static" / "style.css").read_text(encoding="utf-8")
    topo = css.split("/* 66. Topo alinhado (30/12", 1)[1].split("/* 67. ", 1)[0]
    assert "& header.topo .nav-principal > a { font-size: var(--fs-2xs); }" in topo
    rodape = css.rsplit("/* 76. Rodapé (31/12", 1)[1]
    assert "& .rodape-nav h2 { font-size: var(--fs-xs);" in rodape
    assert "(min-width: 641px) { & .rodape-nav h2 { font-size: var(--fs-2xs); } }" in rodape
