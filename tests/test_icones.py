"""Ícones do site (05/12): Framework7 Icons (estilo SF Symbols), com versão
cheia na página atual e no favorito."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from lodout.public_site.server import create_app

_SITE = Path(__file__).resolve().parents[1] / "lodout" / "public_site"
_CSS = (_SITE / "static" / "style.css").read_text(encoding="utf-8")


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _icone(app, nome: str) -> str:
    with app.app_context():
        tpl = app.jinja_env.from_string(
            '{% from "partials/_icons.html" import icone %}{{ icone(nome) }}')
        return tpl.render(nome=nome)


def test_icones_de_interface_estilo_apple_e_os_proprios_ficam():
    app = create_app()
    lupa = _icone(app, "lupa")
    assert 'class="icone-ui icone-ph icone-ui-lupa"' in lupa
    assert 'viewBox="0 0 56 56"' in lupa
    assert "<path" in lupa
    # Armas, faca, luva e Steam continuam com o desenho próprio, no quadro de 24.
    for nome in ("rifle", "pistola", "smg", "faca", "luva", "dado-limitado", "steam"):
        svg = _icone(app, nome)
        assert 'viewBox="0 0 24 24"' in svg and "icone-ph" not in svg, nome
        assert "<path" in svg or "<rect" in svg, nome
    # "Dados limitados": 3 barras, a primeira cheia (não um sinal de celular).
    dado = _icone(app, "dado-limitado")
    assert dado.count("<rect") == 3 and 'fill="currentColor"' in dado


def test_icones_com_versao_cheia_trazem_as_duas():
    app = create_app()
    for nome in ("favorito", "inicio", "ranking", "metodo", "ajuda", "grafico", "caixa", "recompensa"):
        svg = _icone(app, nome)
        assert '<g class="ic-l">' in svg and '<g class="ic-c">' in svg, nome


def test_todo_icone_usado_nas_paginas_tem_desenho():
    app = create_app()
    usados = set()
    for arq in (_SITE / "templates").rglob("*.html"):
        usados |= set(re.findall(r'icone\("([a-z-]+)"\)', arq.read_text(encoding="utf-8")))
    assert usados
    for nome in sorted(usados):
        svg = _icone(app, nome)
        assert "<path" in svg or "<rect" in svg or "<circle" in svg, nome


def test_css_mostra_a_versao_cheia_so_quando_marcado():
    assert re.search(r"\.icone-ph \{\s*fill: currentColor;\s*stroke: none;", _CSS)
    assert ".icone-ph .ic-c { display: none; }" in _CSS
    assert '[aria-current="page"] > .icone-ph .ic-c { display: inline; }' in _CSS
    assert ".botao-favorito.favoritado .icone-ui-favorito .ic-c," in _CSS
    # Regra antiga que apagava o desenho cheio do ícone no Compartilhar.
    assert not re.search(r"\.botao-compartilhar \.icone-ui \{[^}]*fill: none", _CSS)


def test_barra_do_celular_marca_a_pagina_atual(client):
    html = client.get("/ranking").data.decode("utf-8")
    nav = html[html.index('<nav class="nav-inferior"'):]
    nav = nav[:nav.index("</nav>")]
    atual = re.search(r'<a [^>]*aria-current="page">(.*?)</a>', nav, re.S).group(1)
    assert "icone-ui-ranking" in atual and 'class="ic-c"' in atual
