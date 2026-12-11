"""Regressões do avaliador público de inventário."""
from __future__ import annotations

from pathlib import Path

from lodout import steam_api
from lodout.public_site import server


def test_avaliar_inventario_timeout_tem_mensagem_amigavel(monkeypatch):
    monkeypatch.setattr(steam_api, "em_cooldown", lambda familia: False)
    monkeypatch.setattr(
        steam_api, "fetch_inventory",
        lambda steamid, timeout_s=None: (steam_api.INV_TIMEOUT, []),
    )

    resultado = server._avaliar_inventario("76561198000000000")

    assert resultado["erro"] == "steam_timeout"
    assert "não respondeu a tempo" in resultado["mensagem"]


def test_avaliar_mostra_progresso_e_carrega_js():
    app = server.create_app()
    app.config["TESTING"] = True
    html = app.test_client().get("/avaliar").data.decode("utf-8")

    assert 'data-avaliar-progresso' in html
    assert 'data-avaliar-aguarde=' in html
    assert 'static/avaliar.js' in html

    js = (Path(server.__file__).parent / "static" / "avaliar.js").read_text(
        encoding="utf-8")
    assert 'form.setAttribute("aria-busy", "true")' in js
    assert 'progresso.textContent' in js
    assert "botao.disabled = true" not in js
    assert 'form.dataset.avaliando' in js


def test_avaliar_entrada_invalida_mostra_erro_no_frontend():
    # Desde 11/12 o /id/ é aceito (tests/test_perfil_steam.py); um
    # endereço que não é de perfil continua recebendo a explicação.
    app = server.create_app()
    app.config["TESTING"] = True
    r = app.test_client().post(
        "/avaliar",
        data={"steam_input": "https://steamcommunity.com/groups/lodout"},
    )

    assert r.status_code == 200
    html = r.data.decode("utf-8")
    assert "Cole o link do inventário público da Steam" in html
    assert "data-avaliar-progresso" in html
