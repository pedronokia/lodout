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
    r_ad = c.get("/catalogo?categoria=Adesivos")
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


def test_ph_usa_chave_time_e_spread_respeita_unidade():
    agora = 1_765_000_000.0
    pts_sk = [
        (agora - (10 - i) * 86400.0, 100.0, 70.0, 40)
        for i in range(11)
    ]
    ph_sk = notas_catalogo._ph_de_skinstrack(pts_sk)
    assert all("time" in p and "ts" not in p for p in ph_sk)

    # Spread de 30% (100 vs 70) DEVE ser penalizado como "wide" (-15),
    # jamais tratado como "tight" (+25) por erro de unidade.
    nota_wide, _risco, _motivo, bd_json, enc = notas_catalogo._avaliar_item_catalogo(
        "AK-47 | Slate (Field-Tested)", "Rifles", 100.0, 40, pts_sk, None, 5.5, agora,
    )
    assert enc == 70.0
    assert nota_wide < 50
    assert any(b.get("factor") == "spread" and b.get("delta", 0) < 0 for b in json.loads(bd_json))

    # Spread de 1% (100 vs 99) deve ser reconhecido como "tight" (+14).
    pts_tight = [(agora - (10 - i) * 86400.0, 100.0, 99.0, 40) for i in range(11)]
    nota_tight, _r2, _m2, bd2, _e2 = notas_catalogo._avaliar_item_catalogo(
        "AK-47 | Slate (Field-Tested)", "Rifles", 100.0, 40, pts_tight, None, 5.5, agora,
    )
    assert nota_tight > 55
    assert any(b.get("factor") == "spread" and b.get("delta", 0) > 0 for b in json.loads(bd2))


def test_csgotrader_adesivo_usa_tendencia_real_7d():
    agora = 1_765_000_000.0
    ph_ct = notas_catalogo._ph_de_csgotrader([1.20, 1.00, 0.95, 0.90], 6.60, 5.5, agora)
    assert all("time" in p and "ts" not in p for p in ph_ct)

    nota_up, _r1, motivo_up, bd_up, _e1 = notas_catalogo._avaliar_item_catalogo(
        "Sticker | Rising | Test", "Adesivos", 6.60, 500, None, [1.20, 1.00, 0.95, 0.90], 5.5, agora,
    )
    assert nota_up == 58
    assert "7 dias" in motivo_up
    assert any(b.get("factor") == "trend" and b.get("delta") == 8 for b in json.loads(bd_up))

    nota_down, _r2, _m2, bd_down, _e2 = notas_catalogo._avaliar_item_catalogo(
        "Sticker | Falling | Test", "Adesivos", 4.40, 500, None, [0.80, 1.00, 1.05, 1.10], 5.5, agora,
    )
    assert nota_down == 42
    assert any(b.get("factor") == "trend" and b.get("delta") == -8 for b in json.loads(bd_down))


def test_indices_sqlite_usados_em_catalogo_e_precos_lojas(tmp_path, monkeypatch):
    import sqlite3
    import time
    from lodout import precos_lojas

    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    agora = time.time()

    # 1. precos_lojas cria índice por nome e evita full table scan
    precos_lojas.gravar("buff163", {"AK-47 | Slate (Field-Tested)": (5.0, 120)}, agora)
    precos_lojas.gravar("csfloat", {"AK-47 | Slate (Field-Tested)": (5.2, 40)}, agora)
    conn_pl = sqlite3.connect(str(precos_lojas._arq_banco()))
    try:
        plan_pl = " ".join(
            r[3] for r in conn_pl.execute(
                "EXPLAIN QUERY PLAN SELECT loja, usd, anuncios, ts FROM preco WHERE nome = ? AND ts >= ?",
                ("AK-47 | Slate (Field-Tested)", agora - 3600),
            ).fetchall()
        )
    finally:
        conn_pl.close()
    assert "idx_preco_nome" in plan_pl
    assert "buff163" in precos_lojas.precos_do_item("AK-47 | Slate (Field-Tested)", agora=agora)

    # 2. catalogo.consultar(ordenar="nota") usa idx_itens_cat_nota e mantém NULL por último
    conn_cat = catalogo.conectar()
    try:
        catalogo.gravar(
            conn_cat,
            "Adesivos",
            [
                {"hash_name": "Sticker | A", "price": 1.0, "listings": 500},
                {"hash_name": "Sticker | B", "price": 1.0, "listings": 100},
                {"hash_name": "Sticker | C", "price": 1.0, "listings": 999},
            ],
            agora=agora,
        )
    finally:
        conn_cat.close()
    catalogo.gravar_notas(
        [
            (65, "low", "Subindo", "[]", None, "Sticker | B"),
            (50, "low", "", "[]", None, "Sticker | A"),
        ],
        agora=agora,
    )
    conn_check = catalogo.conectar()
    try:
        plan_cat = " ".join(
            r[3] for r in conn_check.execute(
                "EXPLAIN QUERY PLAN SELECT * FROM itens WHERE preco IS NOT NULL AND categoria = 'Adesivos' ORDER BY nota DESC, a_venda DESC, nome LIMIT 12"
            ).fetchall()
        )
    finally:
        conn_check.close()
    assert "idx_itens_cat_nota" in plan_cat
    assert "USE TEMP B-TREE FOR ORDER BY" not in plan_cat

    _tot, linhas = catalogo.consultar({"categoria": "Adesivos"}, ordenar="nota", limite=10, contar=False)
    assert [r["nome"] for r in linhas] == ["Sticker | B", "Sticker | A", "Sticker | C"]
