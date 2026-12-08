"""Testes da página /calculadora (Wave 48) e linhas compactas em /guias/<slug>."""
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
    assert "CS2" not in html_pt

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
