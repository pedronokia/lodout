"""Política de cookies (28/12): a página lista todo cookie que o código grava,
o aviso aparece antes da contagem e recusar é tão fácil quanto aceitar."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from lodout.public_site import rate_limit, visits
from lodout.public_site.server import create_app

BASE = Path(visits.__file__).parent


@pytest.fixture
def client():
    rate_limit.reset()
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_todo_cookie_do_codigo_esta_na_politica(client):
    html = client.get("/cookies").get_data(as_text=True)
    codigo = "\n".join(a.read_text(encoding="utf-8") for a in BASE.glob("*.py"))
    nomes = set(re.findall(r'set_cookie\(\s*"([^"]+)"', codigo))
    assert {"pref_moeda", "pref_idioma", "pref_ordenar", "pref_ver"} <= nomes
    # Cookie gravado por constante: hoje só o da contagem.
    assert set(re.findall(r"set_cookie\(\s*([a-zA-Z_.]+)", codigo)) == {"visits.COOKIE_VISITA"}
    for nome in nomes | {visits.COOKIE_VISITA, "session"}:
        assert f"<code>{nome}</code>" in html, nome
    # Nenhum script grava cookie por conta própria.
    for js in (BASE / "static").glob("*.js"):
        assert "document.cookie" not in js.read_text(encoding="utf-8"), js.name


def test_politica_tem_data_e_e_achada(client):
    html = client.get("/cookies").get_data(as_text=True)
    assert "Atualizada em 28 de dezembro de 2026." in html
    assert "nenhum é de anúncio nem de outra empresa" in html
    assert 'href="/cookies"' in client.get("/privacidade").get_data(as_text=True).split("<main")[1].split("</main>")[0]
    assert "/cookies</loc>" in client.get("/sitemap.xml").get_data(as_text=True)


def test_aviso_vem_antes_da_contagem_e_espera_resposta(client):
    js = (BASE / "static" / "contagem.js").read_text(encoding="utf-8")
    assert js.index("insertBefore(modelo") < js.index("enviar({})")
    assert "sessionStorage" not in js
    html = client.get("/").get_data(as_text=True)
    aviso = html.split('<template id="aviso-contagem">')[1].split("</template>")[0]
    # Os dois botões com o mesmo peso; recusar primeiro.
    assert aviso.count('class="botao-contorno"') == 2
    assert aviso.index('data-contar="nao"') < aviso.index('data-contar="ok"')
