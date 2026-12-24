"""Testes da Wave 45: guias vivos em pt-BR/EN (/guias, /guias/<slug>),
inclusão no sitemap.xml e comparador 'Outros desgastes desta skin' em /item."""
from __future__ import annotations

import time
import urllib.parse

import pytest

from lodout import _paths
from lodout.public_site import guias, notas_historico, server, visits


@pytest.fixture
def client_w45(tmp_path, monkeypatch):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(visits, "_DEFAULT_PATH", None)
    visits.limpar_cache()
    notas_historico.limpar_cache()
    now = time.time()

    scan = {
        "ts": now - 1800,
        "results": [
            {
                "name": "M4A1-S | Emphorosaur-S (Minimal Wear)",
                "price": 13.50,
                "score": 88,
                "category": "Rifles",
                "pump_risk": {"level": "low"},
                "liquidity_depth": {"band": "muito_liquido", "label": "Muito líquido"},
                "breakdown": [{"factor": "book", "delta": 20, "label": "Mais gente querendo comprar"}],
                "reasons": ["Mais gente querendo comprar"],
            },
            {
                "name": "M4A1-S | Emphorosaur-S (Field-Tested)",
                "price": 7.90,
                "score": 74,
                "category": "Rifles",
                "pump_risk": {"level": "low"},
                "liquidity_depth": {"band": "liquido", "label": "Líquido"},
                "breakdown": [],
                "reasons": [],
            },
            {
                "name": "Glove Case",
                "price": 54.00,
                "score": 85,
                "category": "Caixas",
                "case_label": "Caixa descontinuada (2018)",
                "case_retired_at": "2018-01-01",
                "pump_risk": {"level": "low"},
                "liquidity_depth": {"band": "liquido", "label": "Líquido"},
                "breakdown": [],
                "reasons": [],
            },
            {
                "name": "Kilowatt Case",
                "price": 4.20,
                "score": 60,
                "category": "Caixas",
                "case_label": "Caixa ativa",
                "pump_risk": {"level": "low"},
                "liquidity_depth": {"band": "muito_liquido", "label": "Muito líquido"},
                "breakdown": [],
                "reasons": [],
            },
        ],
    }
    monkeypatch.setattr(server.scan_store, "load_last_scan", lambda: scan)
    monkeypatch.setattr(server.signals, "load_item_history", lambda *a, **k: [])

    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_guias_index_e_detalhes_e_sitemap(client_w45):
    r_idx = client_w45.get("/guias")
    assert r_idx.status_code == 200
    html_idx = r_idx.get_data(as_text=True)
    assert "Guias do mercado" in html_idx
    for g in guias.GUIAS:
        assert f"/guias/{g.slug}" in html_idx

    # Caixas descontinuadas inclui Glove Case e exclui Kilowatt Case (ativa)
    r_cx = client_w45.get("/guias/caixas-descontinuadas")
    assert r_cx.status_code == 200
    html_cx = r_cx.get_data(as_text=True)
    assert "Glove Case" in html_cx or "Caixa das Luvas" in html_cx
    assert "Kilowatt" not in html_cx
    assert '"@type": "ItemList"' in html_cx
    assert 'style="' not in html_cx

    # Skins baratas com boa liquidez inclui Emphorosaur-S (R$ 13,50) e exclui caixas
    r_bar = client_w45.get("/guias/skins-baratas-liquidez")
    assert r_bar.status_code == 200
    html_bar = r_bar.get_data(as_text=True)
    assert "Emphorosaur-S" in html_bar
    assert "Kilowatt" not in html_bar

    # Slug desconhecido dá 404
    assert client_w45.get("/guias/nao-existe").status_code == 404

    # Sitemap inclui /guias e os 4 slugs
    r_sm = client_w45.get("/sitemap.xml")
    assert r_sm.status_code == 200
    xml = r_sm.get_data(as_text=True)
    assert "/guias</loc>" in xml
    for g in guias.GUIAS:
        assert f"/guias/{g.slug}</loc>" in xml


def test_item_mostra_outros_desgastes_da_mesma_skin(client_w45):
    nome = "M4A1-S | Emphorosaur-S (Minimal Wear)"
    r = client_w45.get(f"/item/{urllib.parse.quote(nome)}")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "Outros desgastes desta skin" in html
    assert "Pouco Usada" in html
    assert "Testada em Campo" in html
    assert 'aria-current="page"' in html


def test_guias_em_ingles(client_w45):
    client_w45.set_cookie("pref_idioma", "en")
    r = client_w45.get("/guias/caixas-descontinuadas")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "Discontinued cases to watch" in html
    assert "All guides" in html


def test_guia_mais_baratos_fora_da_steam_e_selo_vitrine(client_w45, monkeypatch):
    from lodout import precos_lojas
    from lodout.public_site import afiliados, catalogo

    now = time.time()
    precos_lojas.gravar("dmarket", {
        "M4A1-S | Emphorosaur-S (Minimal Wear)": (1.80, 12, now - 600),
    }, now - 600)
    monkeypatch.setattr(afiliados, "ativos", lambda: [{"slug": "dmarket", "nome": "DMarket"}])
    monkeypatch.setattr(catalogo, "cambio", lambda: 5.0)

    lote = precos_lojas.precos_dos_itens(
        ["M4A1-S | Emphorosaur-S (Minimal Wear)", "Inexistente"], ["dmarket"])
    assert "M4A1-S | Emphorosaur-S (Minimal Wear)" in lote
    assert lote["M4A1-S | Emphorosaur-S (Minimal Wear)"]["dmarket"]["usd"] == 1.80

    r_guia = client_w45.get("/guias/mais-baratos-fora-da-steam")
    assert r_guia.status_code == 200
    html_g = r_guia.get_data(as_text=True)
    assert "Emphorosaur-S" in html_g
    assert "Ver na DMarket" in html_g
    assert "−33%" in html_g
    assert "/ir/dmarket?" in html_g

    r_home = client_w45.get("/")
    assert r_home.status_code == 200
    html_h = r_home.get_data(as_text=True)
    # Descontos de lojas afiliadas ficam nos guias e em "Mais informações",
    # não mais nos cards enxutos da vitrine.
    assert "cartao-item-desconto-loja" not in html_h
    assert "−33% DMarket" not in html_h
