"""Wave 14 (04/12): um só h1 na home, oferta só com preço fresco, gráfico
de preço no item do catálogo e ícones no tamanho certo."""
from __future__ import annotations

import json
import re
import time

import pytest

from lodout import scan_store
from lodout.public_site.server import create_app


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _scan(monkeypatch, itens):
    base = {"case_label": "", "pump_risk": {"level": "low"}, "breakdown": [],
            "reasons": ["Preço baixo (+10)"]}
    resultados = [{**base, **i} for i in itens]
    monkeypatch.setattr(scan_store, "load_last_scan",
                        lambda *a, **k: {"ts": time.time(), "category": "", "results": [dict(r) for r in resultados]})


# ── Bloco 79 ─────────────────────────────────────────────────────────

def test_home_tem_um_so_h1_com_ou_sem_destaque(client, monkeypatch):
    _scan(monkeypatch, [{"name": "Item Alto", "score": 95, "price": 2.0}])
    html = client.get("/").data.decode("utf-8")
    assert len(re.findall(r"<h1[\s>]", html)) == 1
    assert '<h2 class="hero-title"' in html
    monkeypatch.setattr(scan_store, "load_last_scan", lambda *a, **k: None)
    assert len(re.findall(r"<h1[\s>]", client.get("/").data.decode("utf-8"))) == 1


# ── Bloco 80 ─────────────────────────────────────────────────────────

def _oferta(html: str):
    for bloco in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, flags=re.S):
        dado = json.loads(bloco)
        if dado.get("@type") == "Product":
            return dado.get("offers")
    raise AssertionError("sem Product")


def test_item_com_preco_do_dia_tem_oferta(client, monkeypatch):
    _scan(monkeypatch, [{"name": "Fresco", "score": 70, "price": 10.0,
                         "fonte": "csmarket", "coletado_em": time.time() - 6 * 3600}])
    html = client.get("/item/Fresco").data.decode("utf-8")
    assert _oferta(html)["price"] == "10.00"
    # Hora do dado na fonte (CSMarketAPI), não a da gravação.
    assert "coletado há 6 h" in html


def test_item_mantido_de_outra_fonte_nao_tem_oferta(client, monkeypatch):
    _scan(monkeypatch, [{"name": "Capsula", "score": 60, "price": 0.52,
                         "mantido_do_ciclo_anterior": True, "fora_da_fonte": True,
                         "coletado_em": time.time() - 3600}])
    assert _oferta(client.get("/item/Capsula").data.decode("utf-8")) is None


def test_item_com_preco_velho_nao_tem_oferta(client, monkeypatch):
    _scan(monkeypatch, [{"name": "Velho", "score": 60, "price": 5.0,
                         "coletado_em": time.time() - 3 * 86400}])
    assert _oferta(client.get("/item/Velho").data.decode("utf-8")) is None


def test_preco_fresco_sem_hora_do_item_usa_a_da_coleta():
    from lodout.public_site import server
    agora = 1_000_000.0
    assert server._preco_fresco({}, {"ts": agora - 3600}, agora=agora) is True
    assert server._preco_fresco({}, {"ts": agora - 40 * 3600}, agora=agora) is False
    assert server._preco_fresco({}, None, agora=agora) is False
