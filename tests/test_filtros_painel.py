"""Filtros da home em painel lateral, com as opções como botões (26/12)."""
import re
from pathlib import Path

import pytest

from lodout.public_site import server

_ESTATICO = Path(server.__file__).parent / "static"


@pytest.fixture
def client():
    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _radios(body, nome):
    return re.findall(r'<input type="radio" name="%s" value="([^"]*)"[^>]*?( checked)?>' % nome, body)


def test_opcoes_sao_radios_com_os_mesmos_valores(client):
    body = client.get("/catalogo").data.decode("utf-8")
    assert [v for v, _ in _radios(body, "exterior")] == ["", *server._EXTERIORES]
    assert [v for v, _ in _radios(body, "liquidez_min")] == ["", *server._LIQUIDEZ_ORDEM]
    assert [v for v, _ in _radios(body, "raridade")] == ["", *server.raridade._RARIDADE_LABELS]
    # Sem filtro, a marcada é a opção vazia ("Qualquer ...").
    assert [v for v, c in _radios(body, "exterior") if c] == [""]


def test_filtro_da_url_vem_marcado_e_preco_sem_casa_sobrando(client):
    body = client.get("/catalogo?exterior=ft&preco_max=2000&preco_min=1.5").data.decode("utf-8")
    assert [v for v, c in _radios(body, "exterior") if c] == ["ft"]
    assert re.search(r'name="preco_max"[^>]*value="2000"', body)
    assert re.search(r'name="preco_min"[^>]*value="1.5"', body)


def test_no_painel_so_o_botao_envia():
    app = (_ESTATICO / "app.js").read_text(encoding="utf-8")
    assert 'campo.closest(".filtros-mais-corpo[popover]")' in app
    topo = (_ESTATICO / "busca_topo.js").read_text(encoding="utf-8")
    assert 'setAttribute("popover", "auto")' in topo


def test_motivo_desconto_curto_sai_em_palavras_simples():
    from lodout.public_site import i18n
    assert i18n.traduzir("Desconto curto em skin líquida (+5)") == (
        "Preço bem abaixo da média de 30 dias, em skin fácil de vender (+5)")
