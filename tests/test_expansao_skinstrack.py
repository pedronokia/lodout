"""Testes da expansão gratuita de notas pelo histórico local do Skinstrack (Wave 62)."""
from __future__ import annotations

from lodout import _paths, expansao_skinstrack, fonte_skinstrack, scan_store, signals
from lodout.public_site import catalogo, server


def _seed_skinstrack_e_catalogo(tmp_path, monkeypatch, itens_cat):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(signals, "_DEFAULT_PATH", tmp_path / "item_history.json")
    monkeypatch.setattr(signals, "_VOLUME_PATH", tmp_path / "volume_history.json")
    monkeypatch.setattr(signals, "_SUPPLY_PATH", tmp_path / "supply_history.json")
    monkeypatch.setattr(catalogo, "cambio", lambda *a, **kw: 5.0)
    agora = 1796800000.0

    conn = catalogo.conectar()
    try:
        for cat, lista in itens_cat.items():
            catalogo.gravar(conn, cat, lista, agora=agora)
    finally:
        conn.close()

    mapa_ctx = {}
    for dia_i in range(8):
        ts = agora - (7 - dia_i) * 86400
        lote_dia = {}
        for lista in itens_cat.values():
            for it in lista:
                nm = it["name"]
                usd_base = float(it["price"])
                usd_dia = round(usd_base * (0.95 + 0.01 * dia_i), 4)
                lote_dia[nm] = {
                    "usd": usd_dia,
                    "encomenda_usd": round(usd_dia * 0.92, 4),
                    "anuncios": int(it["listings"]),
                }
        fonte_skinstrack.atualizar_historico(lote_dia, cambio=5.0, ts=ts)
        if dia_i == 7:
            mapa_ctx = lote_dia

    fonte_skinstrack._CONTEXTO.clear()
    fonte_skinstrack._CONTEXTO.update({
        "ts": agora,
        "cambio": 5.0,
        "encomenda_fator": 1.0,
        "itens": mapa_ctx,
    })
    return agora


def test_selecionar_alvos_exclui_adesivos_respeita_ja_e_equilibra_categorias(tmp_path, monkeypatch):
    _seed_skinstrack_e_catalogo(
        tmp_path,
        monkeypatch,
        {
            "Rifles": [
                {"hash_name": "AK-47 | Core (Field-Tested)", "name": "AK-47 | Core (Field-Tested)", "price": 10.0, "listings": 500, "name_color": "d32ce6", "icon": "ic1"},
                {"hash_name": "M4A1-S | Nitro (Field-Tested)", "name": "M4A1-S | Nitro (Field-Tested)", "price": 2.0, "listings": 300, "name_color": "8847ff", "icon": "ic2"},
            ],
            "Facas": [
                {"hash_name": "★ Kukri Knife | Fade (Factory New)", "name": "★ Kukri Knife | Fade (Factory New)", "price": 180.0, "listings": 20, "name_color": "eb4b4b", "icon": "ic3"},
            ],
            "Escopetas": [
                {"hash_name": "Nova | Hyper Beast (Field-Tested)", "name": "Nova | Hyper Beast (Field-Tested)", "price": 12.0, "listings": 40, "name_color": "d32ce6", "icon": "ic4"},
            ],
            "Adesivos": [
                {"hash_name": "Sticker | Natus Vincere | Paris 2023", "name": "Sticker | Natus Vincere | Paris 2023", "price": 1.0, "listings": 5000, "name_color": "4b69ff", "icon": "ic5"},
            ],
        },
    )

    alvos = expansao_skinstrack.selecionar_alvos(ja={"AK-47 | Core (Field-Tested)"}, limite=10)
    nomes = [n for n, _ in alvos]
    assert "AK-47 | Core (Field-Tested)" not in nomes
    assert "Sticker | Natus Vincere | Paris 2023" not in nomes
    assert "M4A1-S | Nitro (Field-Tested)" in nomes
    assert "★ Kukri Knife | Fade (Factory New)" in nomes
    assert "Nova | Hyper Beast (Field-Tested)" in nomes


def test_avaliar_expansao_gera_notas_sem_inflar_item_history_e_renderiza_grafico(tmp_path, monkeypatch):
    agora = _seed_skinstrack_e_catalogo(
        tmp_path,
        monkeypatch,
        {
            "Facas": [
                {"hash_name": "★ Kukri Knife | Fade (Factory New)", "name": "★ Kukri Knife | Fade (Factory New)", "price": 180.0, "listings": 25, "name_color": "eb4b4b", "icon": "hash_kukri"},
            ],
            "Escopetas": [
                {"hash_name": "Nova | Hyper Beast (Field-Tested)", "name": "Nova | Hyper Beast (Field-Tested)", "price": 12.0, "listings": 45, "name_color": "d32ce6", "icon": "hash_nova"},
            ],
        },
    )

    extras = expansao_skinstrack.avaliar_expansao(ja=set(), limite=10, preparar_se_preciso=False)
    assert len(extras) == 2
    assert all(r.get("expansao_skinstrack") is True for r in extras)
    assert all(isinstance(r.get("score"), int) for r in extras)
    assert all(r.get("encomenda") for r in extras)
    assert all(r.get("icon") and not r["icon"].startswith("http") for r in extras)
    assert not (tmp_path / "item_history.json").exists()
    assert not (tmp_path / "supply_history.json").exists()

    scan_store.save_last_scan("Todas", extras)
    app = server.create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    r = c.get("/item/Nova%20%7C%20Hyper%20Beast%20(Field-Tested)")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "Nova" in html
    assert "Hyper Beast" in html
    assert "<svg" in html
    assert 'style="' not in html
