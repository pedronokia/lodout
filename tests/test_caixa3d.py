"""A caixa 3D da assinatura do rodapé (30/12/2026, pedido do usuário)."""
import re
from pathlib import Path

import pytest

from lodout.public_site.server import create_app

BASE = Path(__file__).resolve().parents[1] / "lodout" / "public_site"
JS = (BASE / "static" / "caixa3d.js").read_text(encoding="utf-8")
CSS = (BASE / "static" / "style.css").read_text(encoding="utf-8")


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_caixa_no_alto_do_rodape_em_toda_pagina(client):
    for rota in ("/", "/faq", "/ranking"):
        body = client.get(rota).data.decode("utf-8")
        rodape = body[body.index("<footer"):]
        assert rodape.count("data-caixa3d") == 1
        # 30/12 (pedido do usuário): a caixa no lugar da palavra "lodout".
        assert rodape.index('class="rodape-marca"') < rodape.index("data-caixa3d") < rodape.index("rodape-marca-texto")
        assert "logo-relevo" not in rodape and "coracao-relevo" in rodape
        assert "Feito por <a class=\"rodape-autor-nome\"" in rodape and "Lodout — feito por" not in rodape
        marca = re.search(r"<span class=\"caixa3d\"[^>]*>", rodape).group(0)
        assert 'aria-hidden="true"' in marca and "caixa3d-simbolo.png" in marca
        assert "caixa3d.js?v=" in body


def test_arquivos_da_caixa_sao_servidos(client):
    assert client.get("/static/caixa3d-simbolo.png").mimetype == "image/png"
    js = client.get("/static/caixa3d.js")
    assert js.status_code == 200 and b"gl_FragColor" in js.data


def test_so_trabalha_na_tela_e_respeita_reduzir_movimento():
    assert "IntersectionObserver" in JS and "prefers-reduced-motion" in JS
    assert "!pronto || !visivel" in JS            # para fora da tela
    assert "visivel && !parado.matches" in JS     # sem movimento: só ao segurar
    assert "webglcontextlost" in JS               # volta para a imagem


def test_segurar_gira_nos_dois_eixos_com_mouse_e_dedo():
    for evento in ("pointerdown", "pointermove", "pointerup", "pointercancel"):
        assert f'"{evento}"' in JS
    assert "eixo(0, 1, 0, dx), eixo(1, 0, 0, dy)" in JS
    camada = CSS[CSS.index("63. A caixa viva"):]
    assert "touch-action: none" in camada and "cursor: grab" in camada


def test_nokia_no_amarelo_da_caixa():
    camada = CSS[CSS.index("63. A caixa viva"):]
    assert re.search(r"rodape-autor-nome \{\s*color: var\(--caixa\)", camada)


def test_medidas_do_simbolo_batem_com_a_marca(client):
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "m", BASE.parents[1] / "scripts" / "gerar_marca_svg.py")
    marca = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(marca)
    body = client.get("/faq").data.decode("utf-8")
    assert f'data-larg="{100 + marca.D:.0f}"' in body
    assert f'data-alt="{100 - marca.ASC:.0f}"' in body
