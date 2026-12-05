"""Testes do sistema de bordas do avatar e recompensas (`/conta/recompensas`)."""
from __future__ import annotations

import pytest

from lodout.public_site import (
    user_portfolio,
    user_rewards,
    user_store,
    user_vendidos,
    user_watchlist,
)
from lodout.public_site.server import create_app


@pytest.fixture
def cliente(tmp_path, monkeypatch):
    monkeypatch.setenv("LODOUT_DB_PATH", str(tmp_path / "lodout.db"))
    monkeypatch.setenv("LODOUT_DATA_DIR", str(tmp_path))
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _logar(cliente, steamid="76561198000000123", nome="tester"):
    user_store.upsert_user(steamid, persona_name=nome)
    with cliente.session_transaction() as s:
        s["steamid"] = steamid
        s["csrf_token"] = "tok-recompensas"
    return steamid


def test_recompensas_exige_login(cliente):
    r = cliente.get("/conta/recompensas")
    assert r.status_code == 302
    assert "/login" in r.headers["Location"]


def test_recompensas_desbloqueia_cobalto_e_equipa_com_csrf(cliente):
    sid = _logar(cliente)
    r = cliente.get("/conta/recompensas")
    assert r.status_code == 200
    assert "private, no-store" in r.headers.get("Cache-Control", "")
    html = r.get_data(as_text=True)
    assert "Cobalto Lodout" in html
    assert "Ouro Contrabando" in html

    # Equipar borda desbloqueada (cobalto) funciona.
    r2 = cliente.post(
        "/conta/recompensas/equipar",
        data={"csrf_token": "tok-recompensas", "borda": "cobalto"},
        follow_redirects=True,
    )
    assert r2.status_code == 200
    assert user_rewards.load_equipped(sid) == "cobalto"
    assert user_rewards.classe_borda_ativa(sid) == "avatar-borda-cobalto"
    assert "Cobalto Lodout" in r2.get_data(as_text=True)

    # Tentar equipar borda bloqueada (dourada) é recusado e mantém cobalto.
    r3 = cliente.post(
        "/conta/recompensas/equipar",
        data={"csrf_token": "tok-recompensas", "borda": "dourada"},
        follow_redirects=True,
    )
    assert r3.status_code == 200
    assert user_rewards.load_equipped(sid) == "cobalto"

    # Remover borda limpa o estado.
    r4 = cliente.post(
        "/conta/recompensas/equipar",
        data={"csrf_token": "tok-recompensas", "borda": ""},
        follow_redirects=True,
    )
    assert r4.status_code == 200
    assert user_rewards.load_equipped(sid) is None
    assert user_rewards.classe_borda_ativa(sid) == ""


def test_recompensas_progressao_completa_desbloqueia_todas_as_bordas(cliente):
    sid = _logar(cliente, steamid="76561198000000999")
    # 3 itens com custo -> libera militar + oculto
    user_portfolio.add_position(sid, "AK-47 | Redline (Field-Tested)", 100.0, 1)
    user_portfolio.add_position(sid, "AWP | Redline (Field-Tested)", 180.0, 1)
    user_portfolio.add_position(sid, "Glove Case", 50.0, 1)
    # 1 favorito -> libera restrito
    user_watchlist.add_item(sid, "AK-47 | Slate (Field-Tested)", target=20.0)
    # 1 venda -> libera secreto (e 5/5 base -> libera dourada!)
    user_vendidos.adicionar(sid, "M4A4 | Evil Daimyo (Minimal Wear)", 20.0, 35.0, 1)

    estado = user_rewards.avaliar_recompensas(sid)
    assert estado["desbloqueadas_n"] == 6
    assert estado["total_n"] == 6

    ok, _ = user_rewards.set_equipped(sid, "dourada")
    assert ok is True
    assert user_rewards.classe_borda_ativa(sid) == "avatar-borda-dourada"

    # Excluir conta apaga também a preferência de recompensa.
    user_store.delete_user(sid)
    assert user_rewards.load_equipped(sid) is None
