"""Coleta pela reserva, sem a fila de encomendas (11/12): a nota cai sem o
mercado mudar, então favoritos, resumo da semana e alerta do Discord não
contam essa diferença como mudança. Os avisos da home e do Ranking estão em
test_public_site.py."""
from __future__ import annotations

import time

import pytest

from lodout import fonte_csmarket, scan_store
from lodout.public_site import (
    alertas_favoritos as af, db, discord_notify, favoritos_novidades as fn,
    favoritos_semana as fs, reserva, user_watchlist, user_webhook,
)



@pytest.fixture(autouse=True)
def _historico_isolado(tmp_path, monkeypatch):
    monkeypatch.setattr(scan_store, "_HISTORICO_PATH", tmp_path / "historico.json")
    reserva.limpar_cache()


def test_ativa_segue_a_ultima_coleta():
    assert reserva.ativa() is False
    scan_store.registrar_ciclo(1, 1.0, extras={"reserva": True})
    reserva.limpar_cache()
    assert reserva.ativa() is True
    scan_store.registrar_ciclo(1, 1.0, extras={"reserva": False})
    reserva.limpar_cache()
    assert reserva.ativa() is False


def test_foi_reserva_e_mesma_regua():
    agora = time.time()
    fonte_csmarket.registrar_reserva(agora)
    reserva.limpar_cache()
    assert reserva.foi_reserva(agora - 60)            # foto segundos antes
    assert not reserva.foi_reserva(agora - 86400)
    assert not reserva.foi_reserva(None)
    assert reserva.mesma_regua(agora - 86400, agora - 2 * 86400)
    assert not reserva.mesma_regua(agora - 86400, agora)


def _av(score, price, alertas=()):
    return [{"name": "AK", "score": score, "price": price, "alertas": list(alertas)}]


def test_novidades_ignoram_nota_entre_reserva_e_normal():
    nota = {"rule": "score_above", "label": "Nota chegou a 80 (aviso a partir de 75)"}
    preco = {"rule": "target", "label": "Preço chegou ao alvo"}
    base = fn.foto(_av(80, 10.0, [nota]), na_reserva=False)
    atual = fn.foto(_av(40, 12.0, [preco]), na_reserva=True)
    linhas = fn.comparar(base, atual)[0]["linhas"]
    assert not any(l.startswith("Nota") for l in linhas)
    assert "Alerta disparou: Preço chegou ao alvo" in linhas
    assert any(l.startswith("Preço subiu") for l in linhas)
    # Voltou a fila: o alerta de nota que reaparece não é novidade.
    depois = fn.foto(_av(82, 12.0, [nota | {"label": "Nota chegou a 82 (aviso a partir de 75)"}, preco]),
                     na_reserva=False)
    assert fn.comparar(atual, depois) == []
    # Na mesma régua, a nota conta como antes.
    igual = fn.foto(_av(70, 10.0), na_reserva=False)
    assert fn.comparar(base, igual)[0]["linhas"] == ["Nota caiu de 80 para 70"]


def test_foto_sem_marca_usa_a_coleta_atual():
    scan_store.registrar_ciclo(1, 1.0, extras={"reserva": True})
    reserva.limpar_cache()
    assert fn.foto(_av(40, 1.0))["AK"]["r"] is True


def test_semana_nao_compara_nota_da_reserva(monkeypatch):
    agora = time.time()
    ts0 = agora - 7 * 86400
    monkeypatch.setattr("lodout.public_site.notas_historico.serie",
                        lambda nome, dias, agora=None: [{"ts": ts0, "score": 90}])
    assert fs._nota_antes("AK", agora) == 90
    fonte_csmarket.registrar_reserva(ts0)
    reserva.limpar_cache()
    assert fs._nota_antes("AK", agora) is None


def test_discord_segura_o_alerta_de_nota_na_reserva(tmp_path, monkeypatch):
    sid, url = "76561198000000001", "https://discord.com/api/webhooks/1/abc"
    monkeypatch.setattr(db, "_DB_PATH", tmp_path / "u.db")
    monkeypatch.setattr(af, "PriceCache", lambda: type("C", (), {"get": lambda s, n, now=None: None})())
    monkeypatch.setattr("lodout.signals.load_item_volume", lambda n: [])
    monkeypatch.setattr("lodout.signals.load_item_supply", lambda n: [])
    monkeypatch.setattr("lodout.public_site.catalogo.precos", lambda nomes: {})
    enviados = []
    monkeypatch.setattr(discord_notify, "enviar", lambda u, txt: enviados.append(txt) or True)
    user_webhook.set_webhook_url(sid, url)
    user_watchlist.add_item(sid, "AK-47")
    user_watchlist.update_rules(sid, "AK-47", {"score_above": 75})
    alto = [{"name": "AK-47", "price": 60.0, "score": 80}]
    af.verificar_e_enviar(alto)                     # 1ª vez: só registra
    af.verificar_e_enviar(alto)
    assert enviados == []
    # Reserva: a nota cai para 40, mas o estado do alerta fica guardado...
    af.verificar_e_enviar([{"name": "AK-47", "price": 60.0, "score": 40}], reserva=True)
    # ...e quando a fila volta com a mesma nota, não chega aviso "novo".
    af.verificar_e_enviar(alto)
    assert enviados == []
    # Sem reserva, a queda e a volta avisam como sempre.
    af.verificar_e_enviar([{"name": "AK-47", "price": 60.0, "score": 40}])
    af.verificar_e_enviar(alto)
    assert len(enviados) == 1 and "Nota chegou a 80" in enviados[0]
