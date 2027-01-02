"""A palavra da marca (02/01/2027, pedidos do usuário)."""
from pathlib import Path

CSS = Path("lodout/public_site/static/style.css").read_text(encoding="utf-8")
NOME = Path("lodout/public_site/templates/partials/_logo_svg.html").read_text(encoding="utf-8")


def test_amarelo_so_no_infinito():
    """"O pontinho dourado rouba a cena": o amarelo é do "do" ligado, e o "t" é simples."""
    partes = NOME.split("<path ")[1:]
    assert [("#F0B90B" in p) for p in partes] == [False, False, True, True]


def test_nome_do_rodape_e_nokia_no_amarelo_da_caixa():
    assert "& footer.rodape .rodape-nome svg { display: block; width: auto; height: 36px; }" in CSS
    assert "a.rodape-autor-nome { color: var(--caixa); }" in CSS
