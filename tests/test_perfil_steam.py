"""Endereço com nome (/id/seu-nome) no /avaliar (11/12): resolução pelo
ResolveVanityURL, erros amigáveis, bloqueio e privacidade."""
from __future__ import annotations

import logging

import httpx
import pytest

from lodout import steam_api
from lodout.public_site import leituras_inventario as li, perfil_steam, server

SID = "76561198000000000"
CHAVE = "chave-de-teste-0123456789abcdef"


class _Resp:
    def __init__(self, status, dados):
        self.status_code = status
        self._dados = dados

    def json(self):
        return self._dados


@pytest.fixture
def api(monkeypatch):
    """Substitui a chamada à API oficial; o teste escolhe a resposta."""
    registro = {"n": 0, "params": None,
                "resp": _Resp(200, {"response": {"success": 1,
                                                 "steamid": SID}})}

    def falso(url, params=None, timeout=None):
        registro["n"] += 1
        registro["params"] = params
        if isinstance(registro["resp"], Exception):
            raise registro["resp"]
        return registro["resp"]

    monkeypatch.setattr(perfil_steam.httpx, "get", falso)
    monkeypatch.setenv("LODOUT_STEAM_WEB_API_KEY", CHAVE)
    return registro


@pytest.fixture
def leitura(monkeypatch):
    registro = {"n": 0, "status": steam_api.INV_OK, "sid": None}

    def falso(steamid, timeout_s=None):
        registro["n"] += 1
        registro["sid"] = steamid
        if registro["status"] == steam_api.INV_OK:
            return steam_api.INV_OK, [{"name": "AK-47 | Redline (Field-Tested)",
                                       "quantity": 1}]
        return registro["status"], []

    monkeypatch.setattr(steam_api, "fetch_inventory", falso)
    monkeypatch.setattr(steam_api, "em_cooldown", lambda familia: False)
    server._AVALIAR_CACHE.clear()
    yield registro
    server._AVALIAR_CACHE.clear()


def _post(valor, idioma=None):
    app = server.create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    if idioma:
        c.set_cookie("pref_idioma", idioma)
    return c.post("/avaliar", data={"steam_input": valor}).data.decode("utf-8")


# ── interpretação da entrada ────────────────────────────────────────────

@pytest.mark.parametrize("entrada,esperado", [
    (SID, ("steamid", SID)),
    (f"https://steamcommunity.com/profiles/{SID}/inventory/#730", ("steamid", SID)),
    (f"steamcommunity.com/profiles/{SID}", ("steamid", SID)),
    ("https://steamcommunity.com/id/EGOnokia", ("nome", "EGOnokia")),
    ("https://steamcommunity.com/id/EGOnokia/", ("nome", "EGOnokia")),
    ("https://steamcommunity.com/id/EGOnokia/inventory", ("nome", "EGOnokia")),
    ("https://steamcommunity.com/id/EGOnokia/inventory/#730", ("nome", "EGOnokia")),
    ("http://www.steamcommunity.com/id/meu_nome-2?l=pt", ("nome", "meu_nome-2")),
    ("  steamcommunity.com/ID/EGOnokia  ", ("nome", "EGOnokia")),
    ("https://steamcommunity.com/profiles/123", (None, None)),
    ("https://steamcommunity.com/groups/lodout", (None, None)),
    ("https://example.com/id/EGOnokia", (None, None)),
    ("", (None, None)),
])
def test_interpretar_entrada(entrada, esperado):
    assert server._interpretar_entrada(entrada) == esperado


# ── resolução ───────────────────────────────────────────────────────────

def test_resolver_ok_manda_chave_e_nome(api):
    assert perfil_steam.resolver("EGOnokia") == (perfil_steam.OK, SID)
    assert api["params"] == {"key": CHAVE, "vanityurl": "EGOnokia",
                             "url_type": 1}


def test_resolver_sem_match(api):
    api["resp"] = _Resp(200, {"response": {"success": 42,
                                           "message": "No match"}})
    assert perfil_steam.resolver("nao-existe") == (
        perfil_steam.NAO_ENCONTRADO, None)


@pytest.mark.parametrize("nome", ["a", "x" * 33, "nome com espaço", "ç<>"])
def test_nome_fora_do_formato_nao_gasta_chamada(api, nome):
    assert perfil_steam.resolver(nome) == (perfil_steam.NAO_ENCONTRADO, None)
    assert api["n"] == 0


def test_sem_chave_nao_chama(api, monkeypatch):
    monkeypatch.delenv("LODOUT_STEAM_WEB_API_KEY")
    assert perfil_steam.resolver("EGOnokia") == (perfil_steam.SEM_CHAVE, None)
    assert api["n"] == 0


@pytest.mark.parametrize("resp", [
    _Resp(403, {}),
    _Resp(200, {"response": {"success": 1, "steamid": "123"}}),
    _Resp(200, ["lista"]),
    httpx.ConnectTimeout("demorou"),
])
def test_resolver_erro(api, resp):
    api["resp"] = resp
    assert perfil_steam.resolver("EGOnokia") == (perfil_steam.ERRO, None)


def test_log_nao_tem_chave_nome_nem_steamid(api, caplog):
    caplog.set_level(logging.INFO, logger=perfil_steam.__name__)
    perfil_steam.resolver("EGOnokia")
    api["resp"] = httpx.ConnectError(
        f"falhou em https://api.steampowered.com/?key={CHAVE}")
    perfil_steam.resolver("EGOnokia")
    texto = caplog.text
    assert "resultado=ok" in texto and "resultado=erro" in texto
    for segredo in (CHAVE, "EGOnokia", SID):
        assert segredo not in texto


# ── /avaliar ────────────────────────────────────────────────────────────

def test_avaliar_com_id_resolve_e_avalia(api, leitura):
    html = _post("https://steamcommunity.com/id/EGOnokia/inventory")
    assert api["n"] == 1
    assert leitura["n"] == 1 and leitura["sid"] == SID
    assert "Resumo do inventário" in html
    # O SteamID64 resolvido não volta para a página nem fica na resposta.
    assert SID not in html
    # Nada além do cache de 5 min (o mesmo do link com número).
    assert set(server._AVALIAR_CACHE) == {SID}


def test_avaliar_id_inexistente_diz_que_nao_achou(api, leitura):
    api["resp"] = _Resp(200, {"response": {"success": 42}})
    html = _post("https://steamcommunity.com/id/nao-existe")
    assert "Não achamos esse perfil na Steam." in html
    assert leitura["n"] == 0


def test_avaliar_id_sem_chave_explica_o_link_com_numero(api, leitura,
                                                         monkeypatch):
    monkeypatch.delenv("LODOUT_STEAM_WEB_API_KEY")
    html = _post("https://steamcommunity.com/id/EGOnokia")
    assert "Não deu para converter o endereço com nome agora." in html
    assert leitura["n"] == 0


def test_link_com_numero_nao_usa_a_api(api, leitura):
    _post(f"https://steamcommunity.com/profiles/{SID}/inventory")
    assert api["n"] == 0 and leitura["n"] == 1


def _bloquear(leitura, monkeypatch):
    agora = {"t": 1_765_440_000.0}
    monkeypatch.setattr(li.time, "time", lambda: agora["t"])
    leitura["status"] = steam_api.INV_RATE_LIMITED
    li.ler(SID, "worker")
    leitura["n"] = 0
    server._AVALIAR_CACHE.clear()


def test_bloqueio_id_inexistente_recebe_nao_achou(api, leitura, monkeypatch):
    _bloquear(leitura, monkeypatch)
    api["resp"] = _Resp(200, {"response": {"success": 42}})
    html = _post("https://steamcommunity.com/id/nao-existe")
    assert "Não achamos esse perfil na Steam." in html
    assert "A Steam não deixou ler o inventário agora." not in html
    assert leitura["n"] == 0
    # O aviso do bloqueio continua no topo e a sonda não foi gasta.
    assert "avaliar-bloqueio" in html
    assert li.pode_consultar() is False


def test_bloqueio_nome_fora_do_formato_responde_sem_chamada(api, leitura,
                                                           monkeypatch):
    _bloquear(leitura, monkeypatch)
    html = _post("https://steamcommunity.com/id/x")
    assert "Não achamos esse perfil na Steam." in html
    assert api["n"] == 0 and leitura["n"] == 0


def test_bloqueio_id_valido_recebe_o_aviso_sem_ler(api, leitura, monkeypatch):
    _bloquear(leitura, monkeypatch)
    html = _post("https://steamcommunity.com/id/EGOnokia")
    assert api["n"] == 1
    assert leitura["n"] == 0
    assert "A Steam não deixou ler o inventário agora." in html
    assert "avaliar-exemplo" in html


def test_ajuda_e_erros_em_ingles(api, leitura):
    app = server.create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    c.set_cookie("pref_idioma", "en")
    html = c.get("/avaliar").data.decode("utf-8")
    assert "Examples: steamcommunity.com/id/your-name" in html
    assert "/id/your-name" in html
    assert "Ainda não aceita" not in html
    api["resp"] = _Resp(200, {"response": {"success": 42}})
    assert "We couldn&#39;t find this profile on Steam." in _post(
        "https://steamcommunity.com/id/nao-existe", idioma="en")


def test_ajuda_em_portugues():
    app = server.create_app()
    app.config["TESTING"] = True
    html = app.test_client().get("/avaliar").data.decode("utf-8")
    assert "com nome (/id/seu-nome)" in html
    assert "Ainda não aceita" not in html
