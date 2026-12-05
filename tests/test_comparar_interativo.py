"""Comparador direto em /comparar (Wave 29): adicionar item, limite e Top 3."""
from __future__ import annotations

import time
import pytest

from lodout import scan_store
from lodout.public_site.server import create_app


def _item_scan(nome: str, score: int, preco: float) -> dict:
    return {
        "name": nome,
        "score": score,
        "price": preco,
        "case_label": "",
        "pump_risk": {"level": "low"},
        "breakdown": [],
    }


@pytest.fixture
def cliente_scan(monkeypatch):
    scan_fake = {
        "category": "all",
        "ts": time.time(),
        "results": [
            _item_scan("AK-47 | Redline (Field-Tested)", 88, 150.0),
            _item_scan("AWP | Redline (Field-Tested)", 84, 210.0),
            _item_scan("M4A4 | Asiimov (Field-Tested)", 82, 480.0),
            _item_scan("Glock-18 | Candy Apple (Factory New)", 75, 42.0),
        ],
    }
    monkeypatch.setattr(scan_store, "load_last_scan", lambda *a, **kw: scan_fake)
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_comparar_vazio_mostra_campo_adicionar_e_top3(cliente_scan):
    r = cliente_scan.get("/comparar")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "Nenhum item selecionado" in html
    assert 'name="adicionar"' in html
    assert 'id="comparar-itens-hoje"' in html
    assert "Comparar Top 3 de hoje" in html


def test_comparar_adicionar_redireciona_para_url_canonica_e_limita_em_3(cliente_scan):
    r1 = cliente_scan.get("/comparar?adicionar=AK-47+%7C+Redline+(Field-Tested)")
    assert r1.status_code == 302
    assert "AK-47" in r1.headers["Location"]

    r2 = cliente_scan.get(
        "/comparar?nomes=AK-47+%7C+Redline+(Field-Tested)&adicionar=AWP+%7C+Redline+(Field-Tested)"
    )
    assert r2.status_code == 302
    loc2 = r2.headers["Location"]
    assert "AK-47" in loc2 and "AWP" in loc2

    r3 = cliente_scan.get(
        "/comparar?nomes=AK-47+%7C+Redline+(Field-Tested),AWP+%7C+Redline+(Field-Tested),M4A4+%7C+Asiimov+(Field-Tested)"
    )
    assert r3.status_code == 200
    html3 = r3.get_data(as_text=True)
    # Com 3 itens já selecionados, o formulário de adicionar não aparece.
    assert 'name="adicionar"' not in html3


def test_comparar_adicionar_item_inexistente_mostra_aviso(cliente_scan):
    r = cliente_scan.get("/comparar?adicionar=ItemQueNaoExiste123")
    assert r.status_code == 200
    assert "Item não encontrado" in r.get_data(as_text=True)
