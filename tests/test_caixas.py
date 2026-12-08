"""Testes da página /caixas (Wave 50) e responsividade mobile-first de guias."""
from __future__ import annotations

import pytest

from lodout.public_site import estaticos_minificados, server


@pytest.fixture()
def cliente():
    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_caixas_responde_200_em_pt_e_en(cliente):
    r_pt = cliente.get("/caixas")
    assert r_pt.status_code == 200
    html_pt = r_pt.get_data(as_text=True)
    assert "Caixas de Counter-Strike 2" in html_pt
    assert "caixas.js" in html_pt
    assert 'style="' not in html_pt
    assert "CS2" not in html_pt
    assert "0 a 100" not in html_pt

    cliente.set_cookie("pref_idioma", "en")
    r_en = cliente.get("/caixas")
    assert r_en.status_code == 200
    html_en = r_en.get_data(as_text=True)
    assert "Counter-Strike 2 cases" in html_en
    assert "This page is only in Portuguese" not in html_en
    assert 'style="' not in html_en


def test_caixas_esta_no_sitemap_rodape_e_guias(cliente):
    r_sm = cliente.get("/sitemap.xml")
    assert r_sm.status_code == 200
    assert "/caixas</loc>" in r_sm.get_data(as_text=True)

    r_home = cliente.get("/")
    assert r_home.status_code == 200
    assert 'href="/caixas"' in r_home.get_data(as_text=True)

    r_guias = cliente.get("/guias")
    assert r_guias.status_code == 200
    assert 'href="/caixas"' in r_guias.get_data(as_text=True)


def test_caixas_js_registrado_e_csp_safe(cliente):
    assert "caixas.js" in estaticos_minificados.ARQUIVOS
    r_js = cliente.get("/static/caixas.js")
    assert r_js.status_code == 200
    js = r_js.get_data(as_text=True)
    assert "data-filtro-status" in js
    assert ".style." not in js


def test_capsulas_responde_200_em_pt_e_en(cliente):
    r_pt = cliente.get("/capsulas")
    assert r_pt.status_code == 200
    html_pt = r_pt.get_data(as_text=True)
    assert "Cápsulas de Counter-Strike 2" in html_pt
    assert "caixas.js" in html_pt
    assert 'style="' not in html_pt
    assert "CS2" not in html_pt
    assert "0 a 100" not in html_pt

    cliente.set_cookie("pref_idioma", "en")
    r_en = cliente.get("/capsulas")
    assert r_en.status_code == 200
    html_en = r_en.get_data(as_text=True)
    assert "Counter-Strike 2 capsules" in html_en
    assert "This page is only in Portuguese" not in html_en
    assert 'style="' not in html_en


def test_capsulas_esta_no_sitemap_rodape_e_guias(cliente):
    r_sm = cliente.get("/sitemap.xml")
    assert r_sm.status_code == 200
    assert "/capsulas</loc>" in r_sm.get_data(as_text=True)

    r_home = cliente.get("/")
    assert r_home.status_code == 200
    assert 'href="/capsulas"' in r_home.get_data(as_text=True)

    r_guias = cliente.get("/guias")
    assert r_guias.status_code == 200
    assert 'href="/capsulas"' in r_guias.get_data(as_text=True)


def test_capsulas_tem_chips_de_major_e_js_com_desconto(cliente):
    r = cliente.get("/capsulas")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert 'data-filtro-ano="2025"' in html
    assert 'data-filtro-ano="legacy"' in html
    assert "Total hoje" in html

    r_js = cliente.get("/static/caixas.js")
    assert r_js.status_code == 200
    js = r_js.get_data(as_text=True)
    assert "data-filtro-ano" in js
    assert "data-caixa-desconto" in js
    assert ".style." not in js
