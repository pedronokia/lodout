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


def test_menu_diz_quem_esta_conectado(client, monkeypatch):
    _logar(client, monkeypatch)
    menu = _menu(client.get("/").data.decode("utf-8"))
    assert '<p class="menu-conta-quem">Conectado como <strong>Fulano</strong></p>' in menu


def test_topo_do_tablet_numa_linha_e_menu_sem_movimento_se_pedido():
    css = (_STATIC / "style.css").read_text(encoding="utf-8")
    bloco = css[css.index("=== TOPO DO TABLET NUMA LINHA SÓ (05/12) ==="):]
    assert "@media (min-width: 641px) and (max-width: 880px) {" in bloco
    assert "flex-wrap: nowrap;" in bloco
    # Os nomes da busca e dos filtros só somem da tela: o botão segue
    # com aria-label (leitor de tela) e title (mouse). "Buscar" volta a
    # aparecer a partir de 760 px, onde cabe.
    assert "header.topo .filtro-topo-txt," in bloco
    assert "@media (min-width: 641px) and (max-width: 759px) {\n  header.topo .spotlight-gatilho-txt { display: none; }" in bloco
    assert ".menu-conta[open] .menu-conta-lista { animation: none; }" in css


def test_botoes_da_busca_tem_nome_sem_o_texto_visivel(client):
    html = client.get("/").data.decode("utf-8")
    assert 'id="gatilho-spotlight" title="Buscar skin ou caixa (Ctrl+K)" aria-label="Buscar skin ou caixa"' in html
    assert 'title="Filtros do catálogo" aria-label="Filtros"' in html


def test_nome_longo_nao_derruba_a_conta_para_outra_linha(client, monkeypatch):
    # Nome da Steam vai até 32 caracteres: no computador a pílula corta o
    # nome com reticências e o nome inteiro fica no title e no menu.
    css = (_STATIC / "style.css").read_text(encoding="utf-8")
    bloco = css[css.index("Nome longo na pílula da conta (05/12)"):]
    assert "@media (min-width: 881px) {\n  header.topo .conta-pill .conta-nome { max-width: 140px; }" in bloco
    assert "@media (min-width: 881px) and (max-width: 1023px) {\n  header.topo .conta-pill .conta-nome { max-width: 112px; }" in bloco
    _logar(client, monkeypatch)
    html = client.get("/").data.decode("utf-8")
    assert 'title="Menu da conta: Fulano"' in html


def test_menu_mostra_o_nome_inteiro_em_ate_duas_linhas():
    # Na pílula o nome é cortado; no menu ele quebra em até 2 linhas, em
    # vez de ser cortado de novo com reticências.
    css = (_STATIC / "style.css").read_text(encoding="utf-8")
    regra = css[css.index(".menu-conta-lista .menu-conta-quem strong {"):]
    regra = regra[:regra.index("}")]
    assert "-webkit-line-clamp: 2;" in regra
    assert "overflow-wrap: anywhere;" in regra
    quem = css[css.index(".menu-conta-lista .menu-conta-quem {"):]
    assert "text-overflow: ellipsis" not in quem[:quem.index("}")]


def test_topo_fica_no_alto_no_celular_e_some_ao_descer():
    # Até 05/12 o topo era static até 760 px: depois de rolar, a busca e a
    # conta sumiam. Agora é sticky em toda largura; no celular o script o
    # recolhe ao descer e o traz de volta ao subir.
    css = (_STATIC / "style.css").read_text(encoding="utf-8")
    assert "header.topo { position: static; }" not in css
    bloco = css[css.index("=== TOPO DO CELULAR SOME AO DESCER (05/12) ==="):]
    assert "position: sticky;" in bloco[:900]
    assert "header.topo.topo-recolhido { top: calc(-1 * var(--altura-topo) - 32px); }" in bloco
    # O bloco fica dentro do último @media (max-width: 640px) do arquivo.
    ultimo_640 = css.rindex("@media (max-width: 640px) {")
    assert ultimo_640 < css.index("=== TOPO DO CELULAR SOME AO DESCER")
    assert "header.topo { transition: none; }" in css
    js = (_STATIC / "busca_topo.js").read_text(encoding="utf-8")
    assert 'matchMedia("(max-width: 640px)")' in js
    assert 'classList.add("topo-recolhido")' in js
    assert '.menu-conta[open]' in js
