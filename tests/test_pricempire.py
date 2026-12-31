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
    # 31/12 (pedido do usuário: "verdade curta na superfície, prova atrás de um
    # toque"): o número com o rótulo curto; a explicação abre num bloco.
    assert "<dt>Ref. global</dt>" in html_pt and "<strong>Ref. global</strong>:" in html_pt
    assert "US$ 8,69" in html_pt or "8,69" in html_pt

    c.set_cookie("pref_idioma", "en")
    r_en = c.get("/item/Glove%20Case")
    assert r_en.status_code == 200
    html_en = r_en.get_data(as_text=True)
    assert "<dt>Global ref.</dt>" in html_en


def test_guia_perto_da_buff163_filtra_teto_steam_e_ordena(monkeypatch, tmp_path):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(catalogo, "CAMBIO_FIXO", 5.70)
    monkeypatch.setattr(precos_lojas, "_FRESCO_H", 999999.0)
    agora = 1796760000.0
    precos_lojas.gravar(
        "buff163",
        {
            "Glove Case": (8.69, 4065),               # ~R$ 49,53 vs Steam R$ 55,42 -> +12%
            "AK-47 | Slate (Field-Tested)": (3.68, 5672),  # ~R$ 20,98 vs Steam R$ 22,00 -> +5%
            "M4A4 | Howl (Field-Tested)": (3750.0, 12),    # acima do teto Steam -> excluído
        },
        agora,
    )
    monkeypatch.setattr(
        scan_store,
        "load_last_scan",
        lambda *a, **kw: {
            "ts": agora,
            "results": [
                {"name": "Glove Case", "category": "Caixas", "price": 55.42, "score": 80, "pump_risk": {"level": "low"}},
                {"name": "AK-47 | Slate (Field-Tested)", "category": "Rifles", "price": 22.00, "score": 78, "pump_risk": {"level": "low"}},
                {"name": "M4A4 | Howl (Field-Tested)", "category": "Rifles", "price": 11132.00, "score": 40, "pump_risk": {"level": "low"}},
            ],
        },
    )

    app = server.create_app()
    app.config["TESTING"] = True
    c = app.test_client()

    r = c.get("/guias/perto-da-buff163")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "AK-47 | Slate" in html
    assert "Caixa das Luvas" in html or "Glove Case" in html
    assert "Howl" not in html
    assert "Steam +5%" in html
    assert 'data-ordenar="premio"' in html
    assert 'style="' not in html

    r_sm = c.get("/sitemap.xml")
    assert "/guias/perto-da-buff163</loc>" in r_sm.get_data(as_text=True)


def test_comparar_exibe_buff163_e_menor_preco_externo_pt_e_en(tmp_path, monkeypatch):
    import time
    from lodout.public_site import afiliados

    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(catalogo, "cambio", lambda *a, **kw: 5.0)
    monkeypatch.setattr(precos_lojas, "_FRESCO_H", 999999.0)
    monkeypatch.setattr(
        afiliados,
        "ativos",
        lambda: [{"slug": "dmarket", "nome": "DMarket", "url": "https://dmarket.com/?q={item}"}],
    )
    agora = time.time()
    precos_lojas.gravar(
        "buff163",
        {
            "Glove Case": (10.0, 200),
            "AK-47 | Slate (Field-Tested)": (3.0, 450),
        },
        agora,
    )
    precos_lojas.gravar(
        "dmarket",
        {
            "Glove Case": (10.2, 12),
            "AK-47 | Slate (Field-Tested)": (2.8, 20),
        },
        agora,
    )
    scan_fake = {
        "ts": agora,
        "category": "all",
        "results": [
            {
                "name": "Glove Case",
                "price": 60.0,
                "score": 82,
                "volume": 500,
                "pump_risk": {"level": "low"},
                "liquidity_depth": {"band": "high", "label": "Alta"},
            },
            {
                "name": "AK-47 | Slate (Field-Tested)",
                "price": 25.0,
                "score": 76,
                "volume": 400,
                "pump_risk": {"level": "low"},
                "liquidity_depth": {"band": "high", "label": "Alta"},
            },
        ],
    }
    monkeypatch.setattr(scan_store, "load_last_scan", lambda *a, **kw: scan_fake)

    app = server.create_app()
    app.config["TESTING"] = True
    client = app.test_client()

    url = "/comparar?nomes=Glove%20Case,AK-47%20%7C%20Slate%20(Field-Tested)"
    r_pt = client.get(url)
    assert r_pt.status_code == 200
    html_pt = r_pt.get_data(as_text=True)
    assert "Ref. global" in html_pt
    assert "Steam +20%" in html_pt
    assert "Steam +67%" in html_pt
    assert "menor diferença nesta linha" in html_pt
    assert "Menor preço externo" in html_pt
    assert "DMarket" in html_pt
    assert "maior desconto nesta linha" in html_pt
    assert "/calculadora?" in html_pt
    assert 'style="' not in html_pt

    client.set_cookie("pref_idioma", "en")
    r_en = client.get(url)
    assert r_en.status_code == 200
    html_en = r_en.get_data(as_text=True)
    assert "Global ref." in html_en
    assert "smallest gap in this row" in html_en
    assert "Lowest external price" in html_en
    assert "biggest discount in this row" in html_en
    assert 'style="' not in html_en


def test_conta_exibe_buff163_no_resumo_e_nas_linhas(tmp_path, monkeypatch):
    import time
    from lodout.public_site import account, user_portfolio, user_store

    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(catalogo, "cambio", lambda *a, **kw: 5.0)
    monkeypatch.setattr(precos_lojas, "_FRESCO_H", 999999.0)
    agora = time.time()
    precos_lojas.gravar(
        "buff163",
        {
            "Glove Case": (10.0, 200),
            "AK-47 | Slate (Field-Tested)": (3.0, 450),
        },
        agora,
    )
    monkeypatch.setattr(
        scan_store,
        "load_last_scan",
        lambda *a, **kw: {
            "ts": agora,
            "results": [
                {"name": "Glove Case", "price": 60.0, "score": 82, "pump_risk": {"level": "low"}},
                {"name": "AK-47 | Slate (Field-Tested)", "price": 20.0, "score": 78, "pump_risk": {"level": "low"}},
            ],
        },
    )
    steamid = "76561198000000099"
    user_store.upsert_user(steamid, "Tester", "")
    monkeypatch.setattr(
        user_portfolio,
        "load_positions",
        lambda _sid: [
            {"name": "Glove Case", "quantity": 2, "cost": 40.0},
            {"name": "AK-47 | Slate (Field-Tested)", "quantity": 1, "cost": 15.0},
        ],
    )

    app = server.create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    with c.session_transaction() as sess:
        sess["steamid"] = steamid

    r = c.get("/conta")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    # 2 * 50 + 1 * 15 = R$ 115,00 vs Steam 2 * 60 + 1 * 20 = R$ 140,00 -> Steam +22%
    assert "Ref. global:" in html
    assert "115,00" in html
    assert "Steam +22%" in html
    assert "Ref. global: R$&nbsp;100,00" in html or "Ref. global: R$ 100,00" in html
    assert 'style="' not in html


def test_item_links_comparar_desgastes_e_similares(tmp_path, monkeypatch):
    import time

    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    agora = time.time()
    monkeypatch.setattr(
        scan_store,
        "load_last_scan",
        lambda *a, **kw: {
            "ts": agora,
            "results": [
                {"name": "AK-47 | Slate (Factory New)", "category": "Rifles", "price": 65.0, "score": 80, "pump_risk": {"level": "low"}},
                {"name": "AK-47 | Slate (Field-Tested)", "category": "Rifles", "price": 25.0, "score": 82, "pump_risk": {"level": "low"}},
                {"name": "Glove Case", "category": "Caixas", "price": 55.0, "score": 80, "pump_risk": {"level": "low"}},
                {"name": "Clutch Case", "category": "Caixas", "price": 45.0, "score": 78, "pump_risk": {"level": "low"}},
                {"name": "Prisma Case", "category": "Caixas", "price": 50.0, "score": 76, "pump_risk": {"level": "low"}},
            ],
        },
    )

    app = server.create_app()
    app.config["TESTING"] = True
    c = app.test_client()

    r_skin = c.get("/item/AK-47%20%7C%20Slate%20(Field-Tested)")
    assert r_skin.status_code == 200
    html_skin = r_skin.get_data(as_text=True)
    assert "Comparar desgastes" in html_skin
    assert "/comparar?nomes=" in html_skin
    assert 'style="' not in html_skin

    r_case = c.get("/item/Glove%20Case")
    assert r_case.status_code == 200
    html_case = r_case.get_data(as_text=True)
    assert "Comparar na mesma faixa" in html_case
    assert "/comparar?nomes=" in html_case
    assert 'style="' not in html_case


def test_ranking_exibe_buff163_e_atalho_comparar_top3(tmp_path, monkeypatch):
    import time
    from lodout.public_site import notas_historico

    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(catalogo, "cambio", lambda *a, **kw: 5.0)
    monkeypatch.setattr(precos_lojas, "_FRESCO_H", 999999.0)
    agora = time.time()
    precos_lojas.gravar(
        "buff163",
        {
            "Glove Case": (10.0, 200),
            "AK-47 | Slate (Field-Tested)": (4.0, 300),
        },
        agora,
    )
    monkeypatch.setattr(
        scan_store,
        "load_last_scan",
        lambda *a, **kw: {
            "ts": agora,
            "results": [
                {"name": "Glove Case", "price": 56.0, "score": 84, "pump_risk": {"level": "low"}},
                {"name": "AK-47 | Slate (Field-Tested)", "price": 24.0, "score": 80, "pump_risk": {"level": "low"}},
            ],
        },
    )
    monkeypatch.setattr(
        notas_historico,
        "ranking_consistente",
        lambda dias: {
            "modo": "media",
            "coletas": 10,
            "desde": agora - 86400 * 7,
            "itens": [
                {"name": "Glove Case", "media": 84.0, "presenca_pct": 100, "dias_no_top": 7},
                {"name": "AK-47 | Slate (Field-Tested)", "media": 80.0, "presenca_pct": 90, "dias_no_top": 6},
            ],
        },
    )

    app = server.create_app()
    app.config["TESTING"] = True
    c = app.test_client()

    r = c.get("/ranking")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "Comparar Top 3" in html
    assert "/comparar?nomes=" in html
    assert "/guias/perto-da-buff163" in html
    assert 'style="' not in html


def test_caixas_e_capsulas_exibem_buff163_ordenacao_e_comparar_top3(tmp_path, monkeypatch):
    import time

    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(catalogo, "cambio", lambda *a, **kw: 5.0)
    monkeypatch.setattr(precos_lojas, "_FRESCO_H", 999999.0)
    agora = time.time()
    precos_lojas.gravar(
        "buff163",
        {
            "Glove Case": (10.0, 200),
            "Clutch Case": (4.0, 300),
            "Boston 2018 Legends (Holo-Foil)": (100.0, 40),
            "Paris 2023 Legends Sticker Capsule": (0.20, 5000),
        },
        agora,
    )
    monkeypatch.setattr(
        scan_store,
        "load_last_scan",
        lambda *a, **kw: {
            "ts": agora,
            "results": [
                {"name": "Glove Case", "category": "Caixas", "price": 56.0, "score": 84, "pump_risk": {"level": "low"}},
                {"name": "Clutch Case", "category": "Caixas", "price": 25.0, "score": 78, "pump_risk": {"level": "low"}},
                {"name": "Boston 2018 Legends (Holo-Foil)", "category": "Cápsulas", "price": 520.0, "score": 70, "pump_risk": {"level": "low"}},
                {"name": "Paris 2023 Legends Sticker Capsule", "category": "Cápsulas", "price": 1.30, "score": 68, "pump_risk": {"level": "low"}},
            ],
        },
    )

    app = server.create_app()
    app.config["TESTING"] = True
    c = app.test_client()

    for rota, expected_gap in (("/caixas", "Steam +12%"), ("/capsulas", "Steam +4%")):
        r = c.get(rota)
        assert r.status_code == 200
        html = r.get_data(as_text=True)
        assert "Perto da ref. global" in html
        assert 'data-ordenar="premio"' in html
        assert expected_gap in html
        assert "Comparar Top 3" in html
        assert "/comparar?nomes=" in html
        assert 'style="' not in html


def test_home_categoria_e_catalogo_completo_trazem_itens_e_buff163(tmp_path, monkeypatch):
    import time

    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(catalogo, "cambio", lambda *a, **kw: 5.0)
    monkeypatch.setattr(precos_lojas, "_FRESCO_H", 999999.0)
    agora = time.time()
    conn = catalogo.conectar()
    try:
        catalogo.gravar(
            conn,
            "Facas",
            [
                {"hash_name": "★ Karambit | Doppler (Factory New)", "name": "★ Karambit | Doppler (Factory New)", "price": 1000.0, "listings": 15, "name_color": "eb4b4b", "icon": ""},
            ],
            agora=agora,
        )
        catalogo.gravar(
            conn,
            "Escopetas",
            [
                {"hash_name": "Nova | Hyper Beast (Field-Tested)", "name": "Nova | Hyper Beast (Field-Tested)", "price": 60.0, "listings": 90, "name_color": "d32ce6", "icon": ""},
            ],
            agora=agora,
        )
    finally:
        conn.close()
    precos_lojas.gravar(
        "buff163",
        {
            "★ Karambit | Doppler (Factory New)": (900.0, 42),
            "Nova | Hyper Beast (Field-Tested)": (10.0, 120),
        },
        agora,
    )
    monkeypatch.setattr(
        scan_store,
        "load_last_scan",
        lambda *a, **kw: {
            "ts": agora,
            "results": [
                {"name": "Glove Case", "category": "Caixas", "price": 56.0, "score": 84, "pump_risk": {"level": "low"}},
            ],
        },
    )

    app = server.create_app()
    app.config["TESTING"] = True
    c = app.test_client()

    # Home sem filtro mantém vitrine limpa mas mostra Escopetas nas abas extras + link catalogo=1
    r_home = c.get("/catalogo")
    assert r_home.status_code == 200
    html_home = r_home.get_data(as_text=True)
    assert "Incluir itens sem nota" in html_home
    assert "Escopetas" in html_home
    assert "Karambit | Doppler" not in html_home

    # Clicar em Facas já traz o catálogo completo da categoria; Buff163 aparece no modo lista
    r_facas = c.get("/catalogo?categoria=Facas")
    assert r_facas.status_code == 200
    html_facas = r_facas.get_data(as_text=True)
    assert "Karambit | Doppler" in html_facas
    assert 'style="' not in html_facas

    r_facas_lista = c.get("/catalogo?categoria=Facas&ver=lista")
    assert r_facas_lista.status_code == 200
    html_facas_lista = r_facas_lista.get_data(as_text=True)
    assert "Karambit | Doppler" in html_facas_lista
    assert "Ref. global" in html_facas_lista
    assert "Steam +11%" in html_facas_lista
    assert 'style="' not in html_facas_lista

    # ?catalogo=1 lista tudo (itens com nota + catálogo completo)
    r_all = c.get("/catalogo?catalogo=1")
    assert r_all.status_code == 200
    html_all = r_all.get_data(as_text=True)
    assert "Voltar só aos itens com nota" in html_all
    assert "Karambit | Doppler" in html_all
    assert "Nova | Hyper Beast" in html_all
