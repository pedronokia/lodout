"""Testes da integração Pricempire (referência Buff163, Wave 55)."""
from __future__ import annotations

import pytest

from lodout import _paths, precos_lojas, scan_store
from lodout.public_site import catalogo, server


class _FakeResp:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


def test_ler_e_atualizar_pricempire_buff163(monkeypatch, tmp_path):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setenv("LODOUT_PRICEMPIRE_KEY", "test-key-123")

    payload = [
        {
            "market_hash_name": "Glove Case",
            "prices": [
                {"provider_key": "skins", "price": 858, "count": 69},
                {"provider_key": "buff163", "price": 869, "count": 4065},
            ],
        },
        {
            "market_hash_name": "Invalid Item",
            "prices": [{"provider_key": "buff163", "price": 0, "count": 0}],
        },
    ]
    chamadas = []

    def fake_get(url, **kw):
        chamadas.append((url, kw.get("headers", {})))
        return _FakeResp(payload)

    monkeypatch.setattr(precos_lojas, "_http_get", fake_get)
    agora = 1796760000.0
    res = precos_lojas.atualizar_pricempire(agora=agora)
    assert res == {"buff163": 1}
    assert len(chamadas) == 1
    assert chamadas[0][1].get("Authorization") == "Bearer test-key-123"

    # Respeita janela de 20 h sem repetir requisição
    assert precos_lojas.atualizar_pricempire(agora=agora + 3600) is None
    assert len(chamadas) == 1

    # Leitura devolve USD convertido de centavos + anúncios
    lido = precos_lojas.precos_do_item("Glove Case", ["buff163"], agora=agora + 60)
    assert lido["buff163"]["usd"] == pytest.approx(8.69)
    assert lido["buff163"]["anuncios"] == 4065


def test_pagina_do_item_exibe_ref_buff163_em_pt_e_en(monkeypatch, tmp_path):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(catalogo, "CAMBIO_FIXO", 5.70)
    agora = 1796760000.0
    precos_lojas.gravar("buff163", {"Glove Case": (8.69, 4065)}, agora)
    monkeypatch.setattr(
        scan_store,
        "load_last_scan",
        lambda *a, **kw: {
            "ts": agora,
            "results": [
                {
                    "name": "Glove Case",
                    "category": "Caixas",
                    "price": 55.42,
                    "score": 80,
                    "pump_risk": {"level": "low"},
                }
            ],
        },
    )
    monkeypatch.setattr(precos_lojas, "_FRESCO_H", 999999.0)

    app = server.create_app()
    app.config["TESTING"] = True
    c = app.test_client()

    r_pt = c.get("/item/Glove%20Case")
    assert r_pt.status_code == 200
    html_pt = r_pt.get_data(as_text=True)
    assert "Ref. Buff163:" in html_pt
    assert "US$ 8,69" in html_pt or "8,69" in html_pt

    c.set_cookie("pref_idioma", "en")
    r_en = c.get("/item/Glove%20Case")
    assert r_en.status_code == 200
    html_en = r_en.get_data(as_text=True)
    assert "Buff163 ref.:" in html_en
