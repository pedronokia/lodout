"""Sexta passada do pente-fino (01/01/2027): idioma que não fica preso na
página, ordem do Catálogo com filtro, links dos guias e conta da calculadora."""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from lodout import portfolio
from lodout.public_site import guias
from tests.test_completude_nota import _cliente, _completo, _expansao

JS = Path("lodout/public_site/static/calculadora.js")


def _notas(html):
    return [int(n) for n in re.findall(r'data-nota="(\d+)"', html)]


def test_quem_abre_primeiro_nao_escolhe_o_idioma_dos_outros(tmp_path, monkeypatch):
    c = _cliente(tmp_path, monkeypatch, [])
    c.set_cookie("pref_idioma", "en")
    assert "R$ 131.50" in c.get("/trade-up").get_data(as_text=True)
    c.delete_cookie("pref_idioma")
    pt = c.get("/trade-up").get_data(as_text=True)
    assert "R$ 131,50" in pt and "R$ 131.50" not in pt


def _scan(skins_completas):
    """Caixas completas ocupam quase todas as 20 vagas da lista inteira."""
    return ([_completo(f"Caixa {i} Case", 99 - i, category="Caixas", is_container=True)
             for i in range(18)]
            + [_completo(f"AK-47 | Inteira {i} (Field-Tested)", 80 - i)
               for i in range(skins_completas)]
            + [_expansao(f"M4A4 | Parcial {i} (Field-Tested)", 82 - i, category="Rifles")
               for i in range(6)])


@pytest.mark.parametrize("filtro", ["so_skins=1", "categoria=Rifles"])
def test_poucas_completas_seguem_a_ordem_da_nota(tmp_path, monkeypatch, filtro):
    c = _cliente(tmp_path, monkeypatch, _scan(5))
    notas = _notas(c.get(f"/catalogo?ver=lista&{filtro}").get_data(as_text=True))
    assert len(notas) == 11 and notas == sorted(notas, reverse=True)


def test_com_20_completas_as_primeiras_vagas_sao_delas(tmp_path, monkeypatch):
    c = _cliente(tmp_path, monkeypatch, _scan(25))
    html = c.get("/catalogo?ver=lista&so_skins=1").get_data(as_text=True)
    assert "Parcial" not in html.split("<tbody", 1)[1].split("</tbody>", 1)[0]
    notas = _notas(html)
    assert notas and notas == sorted(notas, reverse=True)


def test_opcao_abaixo_da_media_some_quando_nao_ha_nenhum(tmp_path, monkeypatch):
    c = _cliente(tmp_path, monkeypatch, _scan(5))
    assert 'name="desconto"' not in c.get("/catalogo").get_data(as_text=True)
    # Quem chega por um link com o filtro consegue desligá-lo.
    assert 'name="desconto"' in c.get("/catalogo?desconto=1").get_data(as_text=True)


def test_opcao_abaixo_da_media_aparece_quando_ha(tmp_path, monkeypatch):
    item = _completo("AK-47 | Curta (Field-Tested)", 70, breakdown=[
        {"factor": "desconto_curto", "delta": 5, "label": "Desconto curto em skin líquida (+5)"}])
    c = _cliente(tmp_path, monkeypatch, [item])
    assert 'name="desconto"' in c.get("/catalogo").get_data(as_text=True)


def test_guia_so_promete_catalogo_filtrado_quando_ha_filtro(tmp_path, monkeypatch):
    c = _cliente(tmp_path, monkeypatch, _scan(5))
    for g in guias.GUIAS:
        html = c.get(f"/guias/{g.slug}").get_data(as_text=True)
        assert ("Abrir no catálogo filtrado" in html) == bool(g.link_filtro), g.slug
    assert "so_skins=1" in c.get("/guias/skins-baratas-liquidez").get_data(as_text=True)


@pytest.mark.skipif(shutil.which("node") is None, reason="sem node")
def test_calculadora_no_centavo_igual_ao_servidor():
    js = JS.read_text(encoding="utf-8")
    funcoes = js[js.index("  function pagaPara("):js.index("  // O preço copiado vai")]
    saida = subprocess.run(
        ["node", "-e", funcoes + "for (var c = 1; c < 5000; c++) console.log(pagaPara(c / 100) + ' ' + recebeDe(c / 100));"],
        capture_output=True, text=True, check=True).stdout.split("\n")
    for c, linha in enumerate(saida[:-1], start=1):
        paga, recebe = map(float, linha.split())
        assert recebe == portfolio.recebe(c / 100), c
        # O preço de empate devolve o que foi pago; 1 centavo a menos, não.
        assert portfolio.recebe(paga) >= c / 100 > portfolio.recebe(paga - 0.01), c


def test_calculadora_abre_com_a_mesma_conta(tmp_path, monkeypatch):
    c = _cliente(tmp_path, monkeypatch, [])
    pt = c.get("/calculadora").get_data(as_text=True)
    assert ">R$ 86,97<" in pt and ">R$ 13,03<" in pt and "+R$ 11,97 (+16,0%)" in pt
    c.set_cookie("pref_idioma", "en")
    en = c.get("/calculadora").get_data(as_text=True)
    assert ">R$ 86.97<" in en and ">R$ 120.75<" in en and "86,97" not in en
