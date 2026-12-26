"""Vitrine em cartão e botão com relevo (26/12)."""
from pathlib import Path

CSS = (Path(__file__).resolve().parents[1] / "lodout" / "public_site" / "static" / "style.css").read_text(encoding="utf-8")
CAMADA = CSS.split("/* Vitrine e botões (26/12", 1)[1]


def test_comparar_so_se_esconde_para_quem_tem_mouse():
    antes, com_mouse = CAMADA.split("(hover: hover)", 1)
    assert "opacity: 0" not in antes
    assert ":focus-within" in com_mouse and ":has(:checked)" in com_mouse


def test_cartao_vale_so_acima_do_celular():
    """No celular a vitrine segue em linhas compactas."""
    antes = CAMADA.split("@media screen and (min-width: 641px)", 1)[0]
    assert "& .cartao-item {" not in antes


def test_botao_afunda_ao_tocar():
    assert ":active { box-shadow: none; transform: translateY(1px); }" in CAMADA
