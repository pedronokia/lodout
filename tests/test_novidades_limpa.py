"""/novidades limpa (verdade de rótulo, Etapa 3, 18/12): sem marcador de
imagem nem URL crua no resumo, cápsula chamada de cápsula, código interno
antigo fora da lista, data da última mudança e anúncios em inglês sem o
parágrafo em inglês na página em português."""
from __future__ import annotations

import time
from datetime import datetime, timezone

import pytest

from lodout import gamedata, steam_news
from lodout.public_site import server


@pytest.fixture(autouse=True)
def _dados_isolados(tmp_path, monkeypatch):
    from lodout import _paths
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)


def _iso(dias_atras: float) -> str:
    return datetime.fromtimestamp(time.time() - dias_atras * 86400,
                                  tz=timezone.utc).isoformat()


_EVENTOS = [
    {"type": "new_container", "name": "Singapore 2026 Sticker Capsule",
     "commit_date": _iso(31)},
    {"type": "new_container", "name": "crate_souvenirs_singapore2026_all",
     "commit_date": _iso(31)},
    {"type": "new_container", "name": "crate_sticker_pack_novo_2027",
     "commit_date": _iso(2)},
]

_NOTICIAS = [
    {"titulo": "FURIA, Champions of Singapore", "url": "https://store.steampowered.com/news/1",
     "ts": time.time() - 86400,
     "resumo": "{STEAM_CLAN_LOC_IMAGE}/3381077/12a4.jpg For the second consecutive Major"},
    {"titulo": "Counter-Strike 2 Update", "url": "https://store.steampowered.com/news/2",
     "ts": time.time() - 2 * 86400,
     "resumo": "https://clan.fastly.steamstatic.com/images/3381077/33.png Fixed a pixel gap"},
]


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(gamedata, "load_events_log", lambda *a, **k: list(_EVENTOS))
    monkeypatch.setattr(steam_news, "carregar_noticias", lambda *a, **k: list(_NOTICIAS))
    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_resumo_sem_marcador_de_imagem_nem_url():
    assert steam_news.limpar_resumo(_NOTICIAS[0]["resumo"]) == "For the second consecutive Major"
    assert steam_news.limpar_resumo(_NOTICIAS[1]["resumo"]) == "Fixed a pixel gap"


def test_capsula_e_chamada_de_capsula_e_codigo_antigo_sai(client):
    html = client.get("/novidades").data.decode("utf-8")
    assert "Cápsula nova nos arquivos do jogo" in html
    assert "Caixa nova nos arquivos do jogo" not in html
    # Código interno de 31 dias sai; o de 2 dias fica, com o tipo certo.
    assert "Pacote de lembrança ainda sem nome público" not in html
    assert "Cápsula ainda sem nome público" in html
    assert "Item ainda sem nome público" not in html
    assert "Última mudança encontrada:" in html


def test_anuncios_em_portugues_sem_o_paragrafo_em_ingles(client):
    html = client.get("/novidades").data.decode("utf-8")
    assert "STEAM_CLAN" not in html and "steamstatic.com/images" not in html
    assert "For the second consecutive Major" not in html
    assert "Atualização do Counter-Strike 2" in html
    assert "Counter-Strike 2 Update" not in html
    assert "em inglês" in html


def test_anuncios_em_ingles_mostram_o_resumo_limpo(client):
    client.set_cookie("pref_idioma", "en")
    html = client.get("/novidades").data.decode("utf-8")
    assert "For the second consecutive Major" in html
    assert "STEAM_CLAN" not in html
    assert "Counter-Strike 2 Update" in html
