"""A busca leva à página única da skin (01/01/2027)."""
from __future__ import annotations

import pytest

from lodout import scan_store
from lodout.public_site import server

_NOMES = ["Snakebite Case", "StatTrak™ M4A1-S | Night Terror (Field-Tested)",
          "StatTrak™ AK-47 | Redline (Field-Tested)", "AK-47 | Redline (Field-Tested)",
          "AWP | Asiimov (Field-Tested)", "Sticker | Dragon Lore (Foil)"]


@pytest.fixture
def cliente(monkeypatch, tmp_path):
    monkeypatch.setattr(scan_store, "_DEFAULT_PATH", tmp_path / "scan.json")
    scan_store.save_last_scan("all", [
        {"name": n, "score": 60, "price": 10.0, "case_label": "", "category": "Rifles",
         "pump_risk": {"level": "low"}, "breakdown": []} for n in _NOMES])
    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _rapida(cliente, q, **extra):
    return cliente.get("/api/sugestoes", query_string={"q": q, **extra}).get_json()


@pytest.mark.parametrize("busca,endereco", [
    ("dragon lore", "awp-dragon-lore"), ("awp dragão", "awp-dragon-lore"),
    ("m4a4 howl", "m4a4-howl"), ("butterfly fade", "butterfly-knife-fade"),
])
def test_busca_mostra_primeiro_a_pagina_da_skin(cliente, busca, endereco):
    primeiro = _rapida(cliente, busca, paginas="1")[0]
    assert primeiro["pagina"] and primeiro["url"] == f"/skin/{endereco}"
    corpo = cliente.get("/catalogo", query_string={"q": busca}).get_data(as_text=True)
    assert f'class="skin-busca" href="/skin/{endereco}"' in corpo
    assert 'aria-labelledby="titulo-busca-vazia"' not in corpo


def test_formulario_da_conta_so_recebe_item_do_mercado(cliente):
    assert not any(i.get("pagina") for i in _rapida(cliente, "dragon lore"))


def test_busca_ampla_nao_mostra_pagina_de_skin(cliente):
    assert not any(i.get("pagina") for i in _rapida(cliente, "awp", paginas="1"))
    assert 'class="skins-da-busca"' not in cliente.get("/catalogo?q=awp").get_data(as_text=True)
    assert 'class="skins-da-busca"' not in cliente.get("/catalogo").get_data(as_text=True)


def test_ak_e_a_arma_e_nao_um_pedaco_de_outra_palavra(cliente):
    assert {i["nome"] for i in _rapida(cliente, "ak")} == {
        "AK-47 | Redline (Field-Tested)", "StatTrak™ AK-47 | Redline (Field-Tested)"}
    assert [i["nome"] for i in _rapida(cliente, "stattrak ak")] == [
        "StatTrak™ AK-47 | Redline (Field-Tested)"]
    assert _rapida(cliente, "ak 47 redline") and _rapida(cliente, "ak-47 redline")


def test_azimov_acha_a_asiimov(cliente):
    assert "AWP | Asiimov (Field-Tested)" in [i["nome"] for i in _rapida(cliente, "awp azimov")]
