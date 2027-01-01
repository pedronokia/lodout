"""O post da semana só usa número que está no site (01/01/2027)."""
from __future__ import annotations

import datetime as dt
import importlib.util
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "post_semana", Path(__file__).resolve().parents[1] / "scripts" / "post_semana.py")
post = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(post)

_HOJE = dt.date(2027, 1, 2)


def _linha(nome, pct, preco):
    sobe = pct > 0
    return (f'<a class="mercado-item" href="/item/x"><span class="mercado-item-img raridade-covert">'
            f'<img src="/icone/a.webp?v=3&amp;tam=96"></span>\n<span class="mercado-item-nome" translate="no">'
            f'{nome.replace("|", "<span>|</span>")} <span class="titulo-desgaste">(Nova de Fábrica)</span></span>\n'
            f'<span class="mercado-item-preco num">{preco}</span><span>{"Subiu" if sobe else "Caiu"} '
            f'{str(abs(pct)).replace(".", ",")}% em 7 dias</span></a>')


def _pagina(ate="01/01", quedas=5):
    return (f"<main>Variação média em 7 dias: +3,7% Como andaram os preços até {ate}."
            + "".join(_linha(f"AK-47 | Skin {n}", 50.5 - n, f"R$ {n},10") for n in range(7))
            + "".join(_linha(f"AWP | Skin {n}", -40.5 + n, f"R$ {n},20") for n in range(quedas)) + "</main>")


def test_le_nome_desgaste_preco_e_porcentagem():
    d = post.ler(_pagina())
    assert len(d["altas"]) == 5 and len(d["quedas"]) == 5 and d["ate"] == "01/01"
    assert d["altas"][0] == {"nome": "AK-47 | Skin 0", "desgaste": "Nova de Fábrica", "alta": True, "pct": "50,5",
                             "preco": "R$ 0,10", "raridade": "covert", "link": "/item/x",
                             "imagem": "/icone/a.webp?v=3"}


@pytest.mark.parametrize("ate,quedas,serve", [
    ("01/01", 5, True), ("30/12", 5, True), ("28/12", 5, False), ("01/01", 1, False)])
def test_numero_velho_ou_lista_curta_nao_vira_post(ate, quedas, serve):
    assert (post.problema(post.ler(_pagina(ate, quedas)), _HOJE) is None) is serve


def test_textos_dizem_a_data_e_que_nao_e_previsao():
    for corpo in post.textos(post.ler(_pagina())).values():
        assert "não é previsão" in corpo and "01/01" in corpo and "lodout.com/mercado" in corpo
        assert "lucro" not in corpo.lower() and "+50,5%" in corpo and "-40,5%" in corpo

