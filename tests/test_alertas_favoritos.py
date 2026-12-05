"""Wave 19, Lote 3 (05/12): o worker manda o alerta dos favoritos no Discord."""
from __future__ import annotations

from lodout.public_site import (
    alertas_favoritos as af, db, discord_notify, user_store, user_watchlist, user_webhook,
)

SID = "76561198000000001"
URL = "https://discord.com/api/webhooks/1/abc"


def _prep(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "_DB_PATH", tmp_path / "u.db")
    monkeypatch.setattr(af, "PriceCache", lambda: type("C", (), {"get": lambda s, n, now=None: None})())
    monkeypatch.setattr("lodout.signals.load_item_volume", lambda n: [])
    monkeypatch.setattr("lodout.signals.load_item_supply", lambda n: [])
    monkeypatch.setattr("lodout.public_site.catalogo.precos", lambda nomes: {})
    enviados = []
    monkeypatch.setattr(discord_notify, "enviar", lambda url, txt: enviados.append((url, txt)) or True)
    user_webhook.set_webhook_url(SID, URL)
    user_watchlist.add_item(SID, "AK-47", target=50.0)
    return enviados


def test_avisa_so_quando_o_alerta_passa_a_disparar(tmp_path, monkeypatch):
    enviados = _prep(tmp_path, monkeypatch)
    caro = [{"name": "AK-47", "price": 60.0, "score": 40}]
    barato = [{"name": "AK-47", "price": 45.0, "score": 40}]
    r = af.verificar_e_enviar(caro)
    assert r["primeira_vez"] == 1 and enviados == []
    af.verificar_e_enviar(caro)
    assert enviados == []
    r = af.verificar_e_enviar(barato)
    assert r["enviadas"] == 1 and len(enviados) == 1
    assert enviados[0][0] == URL and "AK-47" in enviados[0][1]
    af.verificar_e_enviar(barato)                 # continua disparado: não repete
    assert len(enviados) == 1
    af.verificar_e_enviar(caro)                   # saiu e voltou: avisa de novo
    af.verificar_e_enviar(barato)
    assert len(enviados) == 2


def test_falha_no_discord_tenta_de_novo(tmp_path, monkeypatch):
    enviados = _prep(tmp_path, monkeypatch)
    af.verificar_e_enviar([{"name": "AK-47", "price": 60.0}])
    monkeypatch.setattr(discord_notify, "enviar", lambda url, txt: False)
    r = af.verificar_e_enviar([{"name": "AK-47", "price": 45.0}])
    assert r["falhas"] == 1
    monkeypatch.setattr(discord_notify, "enviar", lambda url, txt: enviados.append(txt) or True)
    r = af.verificar_e_enviar([{"name": "AK-47", "price": 45.0}])
    assert r["enviadas"] == 1


def test_sem_webhook_nao_avalia(tmp_path, monkeypatch):
    _prep(tmp_path, monkeypatch)
    user_webhook.set_webhook_url(SID, "")
    assert af.verificar_e_enviar([{"name": "AK-47", "price": 45.0}])["contas"] == 0
    assert user_store.steamids_com_dado("webhook") == [SID]
