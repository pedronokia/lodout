"""Testes do motor em lote de notas indexadas para todo o catálogo (Wave 63)."""
from __future__ import annotations

import json

from lodout import _paths, fonte_csgotrader, fonte_skinstrack, notas_catalogo, scan_store
from lodout.public_site import catalogo


def test_atualizar_notas_catalogo_cobre_scan_skinstrack_e_csgotrader(tmp_path, monkeypatch):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(catalogo, "cambio", lambda *a, **kw: 5.0)
    agora = 1796800000.0

    conn = catalogo.conectar()
    try:
        catalogo.gravar(
            conn,
            "Caixas",
            [{"hash_name": "Glove Case", "name": "Glove Case", "price": 10.0, "listings": 500, "name_color": "4b69ff", "icon": "ic_gc"}],
            agora=agora,
        )
        catalogo.gravar(
            conn,
            "Facas",
            [{"hash_name": "★ Kukri Knife | Fade (Factory New)", "name": "★ Kukri Knife | Fade (Factory New)", "price": 180.0, "listings": 25, "name_color": "eb4b4b", "icon": "ic_kk"}],
            agora=agora,
        )
        catalogo.gravar(
            conn,
            "Adesivos",
            [{"hash_name": "Sticker | Natus Vincere | Paris 2023", "name": "Sticker | Natus Vincere | Paris 2023", "price": 0.50, "listings": 2000, "name_color": "4b69ff", "icon": "ic_st"}],
            agora=agora,
        )
    finally:
        conn.close()

    scan_store.save_last_scan(
        "Todas",
        [{
            "name": "Glove Case",
            "category": "Caixas",
            "price": 50.0,
            "score": 88,
            "pump_risk": {"level": "low"},
            "breakdown": [{"factor": "case", "points": 10, "label": "Caixa descontinuada"}],
            "encomenda": {"maior": 48.0},
        }],
    )

    for i in range(8):
        ts = agora - (7 - i) * 86400
        fonte_skinstrack.atualizar_historico(
            {"★ Kukri Knife | Fade (Factory New)": {"usd": 170.0 + i * 2.0, "encomenda_usd": 160.0 + i * 2.0, "anuncios": 25}},
            cambio=5.0,
            ts=ts,
        )

    fonte_csgotrader._gravar_tendencias(
        {"Sticker | Natus Vincere | Paris 2023": [0.50, 0.45, 0.42, 0.40]},
        agora,
    )

    res = notas_catalogo.atualizar_notas_catalogo(agora=agora, forcar=True, baixar_csgotrader=False)
    assert res["ok"] is True
    assert res["gravados"] == 3
    assert res["do_scan"] == 1
    assert res["do_skinstrack"] == 1
    assert res["do_csgotrader"] == 1

    total, linhas = catalogo.consultar({}, ordenar="nota", limite=10)
    assert total == 3
    por_nome = {r["nome"]: r for r in linhas}
    assert por_nome["Glove Case"]["nota"] == 88
    assert por_nome["Glove Case"]["encomenda_brl"] == 48.0
    assert isinstance(por_nome["★ Kukri Knife | Fade (Factory New)"]["nota"], int)
    assert por_nome["★ Kukri Knife | Fade (Factory New)"]["encomenda_brl"] is not None
    assert isinstance(por_nome["Sticker | Natus Vincere | Paris 2023"]["nota"], int)
    bd_st = json.loads(por_nome["Sticker | Natus Vincere | Paris 2023"]["breakdown_json"])
    assert isinstance(bd_st, list)
    notas = [r["nota"] for r in linhas]
    assert notas == sorted(notas, reverse=True)


def test_home_e_pagina_item_exibem_nota_e_breakdown_do_catalogo(tmp_path, monkeypatch):
    from lodout.public_site import server

    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(catalogo, "cambio", lambda *a, **kw: 5.0)
    agora = 1796800000.0

    conn = catalogo.conectar()
    try:
        catalogo.gravar(
            conn,
            "Adesivos",
            [{"hash_name": "Sticker | Natus Vincere | Paris 2023", "name": "Sticker | Natus Vincere | Paris 2023", "price": 0.50, "listings": 2000, "name_color": "4b69ff", "icon": "ic_st"}],
            agora=agora,
        )
    finally:
        conn.close()

    scan_store.save_last_scan(
        "Todas",
        [{"name": "Glove Case", "category": "Caixas", "price": 50.0, "score": 82, "pump_risk": {"level": "low"}}],
    )
    fonte_csgotrader._gravar_tendencias(
        {"Sticker | Natus Vincere | Paris 2023": [0.50, 0.45, 0.42, 0.40]},
        agora,
    )
    res = notas_catalogo.atualizar_notas_catalogo(agora=agora, forcar=True, baixar_csgotrader=False)
    assert res["ok"] is True

    app = server.create_app()
    app.config["TESTING"] = True
    c = app.test_client()

    # Aba Adesivos na Home mostra o card COM NOTA (sem 'sem nota ainda')
    r_ad = c.get("/?categoria=Adesivos")
    assert r_ad.status_code == 200
    html_ad = r_ad.get_data(as_text=True)
    assert "Natus Vincere" in html_ad
    assert "sem nota ainda" not in html_ad
    assert "nota-numero" in html_ad
    assert 'style="' not in html_ad

    # Página /item/<adesivo> mostra Nota, Risco e Por quê (breakdown)
    r_it = c.get("/item/Sticker%20%7C%20Natus%20Vincere%20%7C%20Paris%202023")
    assert r_it.status_code == 200
    html_it = r_it.get_data(as_text=True)
    assert "Sem nota ainda" not in html_it
    assert "Por quê" in html_it
    assert "Ponto de partida: todo item começa aqui" in html_it
    assert "Nota de hoje" in html_it
    assert 'style="' not in html_it
