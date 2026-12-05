"""Topo do site (05/12): menu da conta, atalho no Mac e sombra ao rolar."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from lodout.public_site import user_store
from lodout.public_site.server import create_app

_STATIC = Path(__file__).resolve().parents[1] / "lodout" / "public_site" / "static"


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _logar(client, monkeypatch):
    monkeypatch.setattr(
        user_store, "get_user",
        lambda steamid, path=None: {"steamid": steamid, "persona_name": "Fulano"})
    with client.session_transaction() as sess:
        sess["steamid"] = "123"


def _menu(html: str) -> str:
    inicio = html.index('<details class="menu-conta">')
    return html[inicio:html.index("</details>", inicio)]


def test_menu_da_conta_tem_as_paginas_e_o_sair_por_ultimo(client, monkeypatch):
    _logar(client, monkeypatch)
    html = client.get("/ranking").data.decode("utf-8")
    menu = _menu(html)
    assert '<summary class="conta-pill"' in menu
    assert "Menu da conta: </span>" in menu
    assert "Fulano" in menu
    rotulos = re.findall(r"<span>([^<]+)</span></a>", menu)
    assert rotulos == ["Inventário", "Favoritos", "Histórico", "Recompensas", "Sair"]
    assert 'class="menu-conta-sair" href="/logout"' in menu
    # O "Sair" não fica mais solto ao lado da pílula.
    assert 'class="conta-sair"' not in html
    # Fora das páginas da conta, nada marcado como atual dentro do menu.
    assert 'aria-current="page"' not in menu


def test_menu_da_conta_marca_a_pagina_atual(client, monkeypatch):
    _logar(client, monkeypatch)
    html = client.get("/conta").data.decode("utf-8")
    menu = _menu(html)
    assert '<summary class="conta-pill ativo"' in menu
    assert re.search(r'href="/conta" aria-current="page">.*?<span>Inventário</span>', menu, re.S)


def test_visitante_continua_com_entrar_e_sem_menu(client):
    html = client.get("/").data.decode("utf-8")
    assert "Entrar com Steam" in html
    assert "menu-conta" not in html


def test_menu_fecha_por_script_e_atalho_do_mac():
    js = (_STATIC / "busca_topo.js").read_text(encoding="utf-8")
    assert "function fecharMenusConta" in js
    assert 'e.key !== "Escape"' in js
    assert "fecharMenusConta();" in js  # ao abrir a busca
    # No Mac o botão mostra ⌘ K; o atalho já aceita Command.
    assert "\\u2318 K" in js
    assert "e.ctrlKey || e.metaKey" in js


def test_topo_com_fundo_solido_e_sombra_so_ao_rolar():
    css = (_STATIC / "style.css").read_text(encoding="utf-8")
    bloco = css[css.index("=== SOMBRA DO TOPO AO ROLAR (05/12) ==="):]
    assert "header.topo { background: var(--chrome-fundo); }" in bloco
    assert "@supports (animation-timeline: scroll())" in bloco
    assert "animation-range: 0 48px;" in bloco
    # Parado no alto, sem sombra: o quadro inicial é transparente.
    assert "from { box-shadow: 0 0 0 rgba(0, 0, 0, 0); }" in bloco
