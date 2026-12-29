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


def test_amostra_do_guia_nao_repete_entre_guias(monkeypatch):
    from lodout.public_site import server
    monkeypatch.setattr(server, "_enriquecer_formatacao", lambda c: None)
    monkeypatch.setattr(server, "_enriquecer_com_icone", lambda c: None)
    itens = [{"name": n, "icon": "x"} for n in "ABCDEF"] + [{"name": "G", "icon": None}]
    vistos = set()
    assert [c["name"] for c in server._amostra_do_guia(itens, vistos)] == ["A", "B", "C"]
    assert [c["name"] for c in server._amostra_do_guia(itens, vistos)] == ["D", "E", "F"]
    # Sem três itens novos, volta ao começo da lista; sem imagem, fica de fora.
    assert [c["name"] for c in server._amostra_do_guia(itens, vistos)] == ["A", "B", "C"]
    assert server._amostra_do_guia([{"name": "G", "icon": None}], set()) == []


def test_cartao_diz_o_alerta_por_escrito_e_usa_a_imagem_grande():
    """29/12: o "!" sozinho não dizia nada, e o arquivo de 192 px era esticado."""
    bloco = CSS[CSS.index("/* 56. Cartão no desenho"):]
    assert ".cartao-item-alertas > *::before, & .cartao-item-alertas > *::after { content: none; }" in bloco
    html = (Path(__file__).resolve().parents[1] / "lodout" / "public_site" / "templates" / "index.html").read_text(encoding="utf-8")
    assert html.count('sizes="(max-width: 640px) 100px, 330px"') == 2
