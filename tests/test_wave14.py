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
