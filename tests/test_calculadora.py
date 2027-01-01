"""Testes da página /calculadora (Wave 48) e linhas compactas em /guias/<slug>."""
# 01/01/2027 (ok do usuário): "CS2" vale só no <head>, que é o que o Google mostra;
# por isso as conferências da sigla olham do </head> em diante.
from __future__ import annotations

import re

import pytest

from lodout.public_site import estaticos_minificados, server


@pytest.fixture()
def cliente(tmp_path, monkeypatch):
    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_calculadora_responde_200_em_pt_e_en(cliente):
    r_pt = cliente.get("/calculadora")
    assert r_pt.status_code == 200
    html_pt = r_pt.get_data(as_text=True)
    assert "Calculadora de taxa da Steam" in html_pt
    assert "calculadora.js" in html_pt
    assert '"@type": "WebApplication"' in html_pt
    assert 'style="' not in html_pt
    assert "0 a 100" not in html_pt
    assert "CS2" not in html_pt.split("</head>")[1]

    cliente.set_cookie("pref_idioma", "en")
    r_en = cliente.get("/calculadora")
    assert r_en.status_code == 200
    html_en = r_en.get_data(as_text=True)
    assert "Steam Market fee calculator" in html_en
    assert "This page is only in Portuguese" not in html_en
    assert 'style="' not in html_en


def test_calculadora_esta_no_sitemap_e_rodape(cliente):
    r_sm = cliente.get("/sitemap.xml")
    assert r_sm.status_code == 200
    assert "/calculadora</loc>" in r_sm.get_data(as_text=True)

    r_home = cliente.get("/")
    assert r_home.status_code == 200
    html = r_home.get_data(as_text=True)
    assert 'href="/calculadora"' in html


def test_calculadora_js_registrado_e_servido(cliente):
    assert "calculadora.js" in estaticos_minificados.ARQUIVOS
    r_js = cliente.get("/static/calculadora.js")
    assert r_js.status_code == 200
    js = r_js.get_data(as_text=True)
    assert "recalcularSteam" in js
    assert ".style." not in js


def test_guia_item_linha_tem_flex_compacto():
    from pathlib import Path
    css = Path("lodout/public_site/static/style.css").read_text(encoding="utf-8")
    assert re.search(
        r"li\.card\.guia-item-linha\s*\{[^}]*flex:\s*0\s+0\s+auto",
        css,
        re.DOTALL,
    )


def test_calculadora_preenche_via_query_string_e_escapa_item(cliente):
    r = cliente.get("/calculadora?steam=1382.19&loja=769.77&item=Boston+2018+Legends+%3Cscript%3E")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert 'value="1382,19"' in html
    assert 'value="769,77"' in html
    assert "Simulando:" in html
    assert "<script>" not in html.split("</head>", 1)[1]
    assert "&lt;script&gt;" in html

    # Valores inválidos caem para o padrão sem erro
    r_bad = cliente.get("/calculadora?steam=-5&loja=abc")
    assert r_bad.status_code == 200
    html_bad = r_bad.get_data(as_text=True)
    assert 'value="100,00"' in html_bad
    assert 'value="75,00"' in html_bad


def test_novos_guias_abaixo_da_media_e_em_alta(cliente):
    for slug in ("abaixo-da-media", "em-alta-recente"):
        r = cliente.get(f"/guias/{slug}")
        assert r.status_code == 200
        html = r.get_data(as_text=True)
        assert 'style="' not in html
        assert "CS2" not in html.split("</head>")[1]

    r_sm = cliente.get("/sitemap.xml")
    sm = r_sm.get_data(as_text=True)
    assert "/guias/abaixo-da-media</loc>" in sm
    assert "/guias/em-alta-recente</loc>" in sm
