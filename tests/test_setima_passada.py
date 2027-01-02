"""Sétima passada da auditoria (02/01/2027): os textos citam só o que existe."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from lodout import signals
from lodout.public_site import server

BASE = Path(server.__file__).parent


@pytest.fixture
def client():
    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _principal(client, rota, idioma="pt"):
    client.set_cookie("pref_idioma", idioma)
    html = client.get(rota).get_data(as_text=True)
    return re.sub(r"<[^>]+>", "", html.split("<main")[1].split("</main>")[0])


def test_lista_do_catalogo_nao_guarda_a_largura_antiga():
    """A coluna automática ficava com 1160 px numa janela encolhida para 390."""
    css = (BASE / "static" / "style.css").read_text(encoding="utf-8")
    regra = re.search(r"\.pagina-inicial table\.tabela-itens tbody \{(.*?)\}", css, re.S)
    assert "grid-template-columns: minmax(0, 1fr)" in regra.group(1)


@pytest.mark.parametrize("rota", ["/faq", "/privacidade"])
def test_textos_nao_citam_botao_que_a_conta_nao_mostra(client, rota):
    """Com o inventário lido, a conta não tem "Atualizar agora" (30/12)."""
    assert "Atualizar agora" not in client.get(rota).get_data(as_text=True)
    assert "ao pedir uma nova busca" in _principal(client, rota)
    assert "when you ask for a new check" in _principal(client, rota, "en")


def test_faq_usa_o_nome_do_botao_da_conta(client):
    conta = (BASE / "templates" / "conta.html").read_text(encoding="utf-8")
    for botao in ("Já anunciei", "Vendi"):
        assert f"{{{{ t('{botao}') }}}}" in conta
        assert f"{botao}:" in _principal(client, "/faq")


def test_metodo_so_diz_que_a_idade_conta_se_ela_contar(client):
    assert ("há quanto tempo foram lançadas" in _principal(client, "/metodo")) == signals._VINTAGE_BONUS_ENABLED


def test_glossario_sem_data_sem_ano(client):
    """"Desde 22/11" virou ambíguo na virada do ano."""
    assert not re.search(r"\b\d{1,2}/\d{1,2}\b", _principal(client, "/glossario"))
