"""Oitava passada da auditoria (02/01/2027): endereço oficial e site sem JavaScript."""
from __future__ import annotations

import html
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from lodout.public_site import encomenda, server
from tests.test_completude_nota import _cliente, _completo

BASE = Path(server.__file__).parent


@pytest.mark.parametrize("valor", [0.03, 0.05, 0.57, 1.0, 5.2, 40.31, 86.97, 1234.56])
def test_venda_minima_e_o_menor_preco_que_devolve_o_valor(valor):
    minimo = encomenda.venda_minima(valor)
    assert encomenda.liquido(minimo) >= valor - 1e-9
    assert encomenda.liquido(round(minimo - 0.01, 2)) < valor - 1e-9


@pytest.mark.skipif(not shutil.which("node"), reason="sem node")
def test_venda_minima_igual_a_do_navegador():
    js = (BASE / "static" / "app.js").read_text(encoding="utf-8")
    funcoes = re.search(r"  function liquido\(preco\) \{.*?\n  \}\n  function vendaMinima.*?\n  \}\n", js, re.S).group(0)
    valores = [i / 100 for i in range(3, 400)] + [40.31, 1234.56]
    saida = subprocess.run(["node", "-e", f"{funcoes}console.log({valores}.map(vendaMinima).join(' '))"],
                           capture_output=True, text=True, check=True).stdout.split()
    assert [float(x) for x in saida] == [encomenda.venda_minima(v) for v in valores]


def test_simulacao_sem_oferta_ou_sem_preco_nao_inventa_numero():
    assert encomenda.simulacao(None, 10.0) is None
    assert encomenda.simulacao(5.0, None) is None
    conta = encomenda.simulacao(40.31, 54.23)
    assert conta["lucro"] == round(encomenda.liquido(54.23) - 40.31, 2)


@pytest.mark.parametrize("idioma,esperado", [("pt", ("R$ 46,36", "+R$ 6,", "% depois da taxa")),
                                             ("en", ("R$ 46.36", "+R$ 6.", "% after the fee"))])
def test_pagina_ja_sai_com_as_contas_da_oferta(tmp_path, monkeypatch, idioma, esperado):
    monkeypatch.setattr(encomenda, "precos_recentes", lambda nome, agora=None: [48.68] * 20)
    itens = [dict(_completo("AWP | Atheris (Minimal Wear)", 70), price=54.23)]
    client = _cliente(tmp_path, monkeypatch, itens)
    client.set_cookie("pref_idioma", idioma)
    pagina = html.unescape(client.get("/item/" + itens[0]["name"]).get_data(as_text=True))
    caixa = pagina.split('class="simulador-metricas-grid"')[1].split("conta-revenda-nota")[0]
    for trecho in esperado:
        assert trecho in caixa, (trecho, caixa)
    assert "texto-positivo" in caixa


def test_endereco_oficial_igual_ao_do_mapa_do_site(tmp_path, monkeypatch):
    itens = [dict(_completo("★ StatTrak™ Gut Knife | Night (Field-Tested)", 70))]
    client = _cliente(tmp_path, monkeypatch, itens)
    mapa = html.unescape(re.search(r"<loc>([^<]*/item/[^<]*)</loc>", client.get("/sitemap.xml").get_data(as_text=True)).group(1))
    pagina = client.get(mapa.replace("http://localhost", "") + "?utm_source=x").get_data(as_text=True)
    assert html.unescape(re.search(r'rel="canonical" href="([^"]+)"', pagina).group(1)) == mapa
    assert html.unescape(re.search(r'property="og:url" content="([^"]+)"', pagina).group(1)) == mapa
    assert re.fullmatch(r"[\x21-\x7e]+", mapa) and "|" not in mapa


def test_botao_filtrar_sem_js_e_neutro():
    css = (BASE / "static" / "style.css").read_text(encoding="utf-8")
    regra = re.search(r"\.form-filtros \.botao-filtrar-sem-js \{([^}]*min-height[^}]*)\}", css).group(1)
    assert "var(--toque-forte)" in regra and "var(--text-bright)" in regra
