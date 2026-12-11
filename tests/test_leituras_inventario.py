"""Leituras de inventário (11/12): bloqueio compartilhado, log, placar e
o cache do /avaliar que apaga as entradas aos 5 minutos."""
from __future__ import annotations

import logging

import pytest

from lodout import steam_api
from lodout.public_site import inventario, leituras_inventario as li, server

SID = "76561198000000000"


@pytest.fixture
def chamadas(monkeypatch):
    """Substitui a leitura na Steam; o teste escolhe a resposta."""
    registro = {"n": 0, "status": steam_api.INV_OK}

    def falso(steamid, timeout_s=None):
        registro["n"] += 1
        if registro["status"] == steam_api.INV_OK:
            return steam_api.INV_OK, [{"name": "AK-47 | Redline (Field-Tested)",
                                       "quantity": 1}]
        return registro["status"], []

    monkeypatch.setattr(steam_api, "fetch_inventory", falso)
    monkeypatch.setattr(steam_api, "em_cooldown", lambda familia: False)
    return registro


@pytest.fixture
def relogio(monkeypatch):
    agora = {"t": 1_765_440_000.0}
    monkeypatch.setattr(li.time, "time", lambda: agora["t"])
    return agora


def test_leitura_ok_conta_e_nao_bloqueia(chamadas, relogio):
    status, itens = li.ler(SID, "avaliar")
    assert status == steam_api.INV_OK and itens
    assert li.bloqueio() is None
    dia = li.resumo()["por_dia"][0]
    assert dia["tentativas"] == 1 and dia["ok"] == 1
    assert dia["por_origem"] == {"avaliar": {"ok": 1}}


def test_429_bloqueia_e_segura_novas_leituras_por_30_min(chamadas, relogio):
    chamadas["status"] = steam_api.INV_RATE_LIMITED
    inicio = relogio["t"]
    assert li.ler(SID, "worker")[0] == steam_api.INV_RATE_LIMITED
    assert li.bloqueio() == {"desde": inicio, "ultimo_429": inicio}
    assert chamadas["n"] == 1

    # Dentro de 30 min: responde bloqueado sem tocar na Steam.
    relogio["t"] += 29 * 60
    assert li.pode_consultar() is False
    assert li.ler(SID, "avaliar")[0] == steam_api.INV_RATE_LIMITED
    assert li.ler(SID, "login")[0] == steam_api.INV_RATE_LIMITED
    assert chamadas["n"] == 1

    # Passados 30 min do último 429: uma sonda real. Outro 429 mantém o
    # "desde" e renova o último 429.
    relogio["t"] = inicio + 31 * 60
    assert li.pode_consultar() is True
    assert li.ler(SID, "avaliar")[0] == steam_api.INV_RATE_LIMITED
    assert chamadas["n"] == 2
    assert li.bloqueio() == {"desde": inicio, "ultimo_429": relogio["t"]}

    # A Steam liberou: a sonda seguinte encerra o bloqueio.
    chamadas["status"] = steam_api.INV_OK
    relogio["t"] += 31 * 60
    assert li.ler(SID, "worker")[0] == steam_api.INV_OK
    assert li.bloqueio() is None

    dia = li.resumo()["por_dia"][0]
    assert dia["tentativas"] == 3
    assert dia["bloqueio_429"] == 2 and dia["ok"] == 1
    assert dia["sem_consulta"] == 2


def test_so_uma_sonda_por_vez(chamadas, relogio):
    chamadas["status"] = steam_api.INV_RATE_LIMITED
    li.ler(SID, "worker")
    relogio["t"] += 31 * 60
    # A sonda reserva a vez antes de consultar: uma segunda leitura logo
    # depois (outro processo) não vai à Steam mesmo se a primeira ainda
    # não respondeu.
    assert li._reservar_sonda(relogio["t"]) is True
    assert li._reservar_sonda(relogio["t"] + 1) is False


def test_privado_e_vazio_tambem_encerram_bloqueio(chamadas, relogio):
    chamadas["status"] = steam_api.INV_RATE_LIMITED
    li.ler(SID, "worker")
    relogio["t"] += 31 * 60
    chamadas["status"] = steam_api.INV_PRIVATE
    li.ler(SID, "avaliar")
    assert li.bloqueio() is None
    assert li.resumo()["por_dia"][0]["privado"] == 1


def test_timeout_nao_muda_o_bloqueio(chamadas, relogio):
    chamadas["status"] = steam_api.INV_RATE_LIMITED
    li.ler(SID, "worker")
    relogio["t"] += 31 * 60
    chamadas["status"] = steam_api.INV_TIMEOUT
    li.ler(SID, "avaliar")
    assert li.bloqueio() is not None
    assert li.resumo()["por_dia"][0]["outros"] == 1


def test_log_tem_origem_e_resultado_sem_steamid(chamadas, relogio, caplog):
    chamadas["status"] = steam_api.INV_RATE_LIMITED
    with caplog.at_level(logging.INFO, logger="lodout.inventario"):
        li.ler(SID, "avaliar")
        li.ler(SID, "login")
    linhas = [r.getMessage() for r in caplog.records]
    assert any("origem=avaliar resultado=rate_limited" in m for m in linhas)
    assert any("origem=login resultado=sem_consulta" in m for m in linhas)
    assert all(SID not in m for m in linhas)


def test_origem_desconhecida_recusa(chamadas):
    with pytest.raises(ValueError):
        li.ler(SID, "outro")


def test_placar_guarda_30_dias(chamadas, relogio):
    li.ler(SID, "avaliar")
    relogio["t"] += 31 * 86400
    li.ler(SID, "avaliar")
    assert [d["dia"] for d in li.resumo(dias=60)["por_dia"]] == [
        li._dia(relogio["t"])]


def test_worker_nao_mexe_nas_contas_com_bloqueio(monkeypatch, chamadas, relogio):
    chamadas["status"] = steam_api.INV_RATE_LIMITED
    li.ler(SID, "avaliar")
    monkeypatch.setattr(inventario.user_store, "usuarios_ativos",
                        lambda desde: pytest.fail("não deveria listar contas"))
    assert inventario.sincronizar_pendentes(relogio["t"] + 3600) == 0
    assert chamadas["n"] == 1


def test_saude_completa_traz_o_placar(chamadas, relogio):
    li.ler(SID, "avaliar")
    dados = server.saude_completa()["inventarios"]
    assert dados["bloqueada"] is False
    assert dados["por_dia"][0]["ok"] == 1


# ── /avaliar ────────────────────────────────────────────────────────────

def _cliente():
    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_avaliar_sem_bloqueio_nao_mostra_aviso():
    html = _cliente().get("/avaliar").data.decode("utf-8")
    assert "avaliar-bloqueio" not in html
    assert "avaliar-exemplo" in html


def test_avaliar_avisa_o_bloqueio_antes_do_link(chamadas, relogio):
    chamadas["status"] = steam_api.INV_RATE_LIMITED
    li.ler(SID, "worker")
    html = _cliente().get("/avaliar").data.decode("utf-8")
    assert "A Steam não está deixando o Lodout ler inventários agora." in html
    # O aviso vem antes do formulário e o exemplo continua à vista.
    assert html.index("avaliar-bloqueio") < html.index('name="steam_input"')
    assert "avaliar-exemplo" in html


def test_avaliar_com_bloqueio_responde_sem_consultar_e_mantem_exemplo(
        chamadas, relogio):
    chamadas["status"] = steam_api.INV_RATE_LIMITED
    li.ler(SID, "worker")
    server._AVALIAR_CACHE.clear()
    r = _cliente().post("/avaliar", data={"steam_input": SID})
    html = r.data.decode("utf-8")
    assert chamadas["n"] == 1
    assert "A Steam não deixou ler o inventário agora." in html
    assert "avaliar-exemplo" in html
    assert html.index("avaliar-erro") < html.index("avaliar-exemplo")


def test_avaliar_em_ingles_traduz_o_aviso(chamadas, relogio):
    chamadas["status"] = steam_api.INV_RATE_LIMITED
    li.ler(SID, "worker")
    c = _cliente()
    c.set_cookie("pref_idioma", "en")
    html = c.get("/avaliar").data.decode("utf-8")
    assert "Steam is not letting Lodout read inventories right now." in html


# ── cache do /avaliar ───────────────────────────────────────────────────

def test_cache_apaga_entradas_vencidas():
    server._AVALIAR_CACHE.clear()
    server._AVALIAR_CACHE["a"] = {"ts": 1000.0, "data": {}}
    server._AVALIAR_CACHE["b"] = {"ts": 1200.0, "data": {}}
    server._limpar_cache_avaliar(1000.0 + server._AVALIAR_CACHE_TTL_S)
    assert list(server._AVALIAR_CACHE) == ["b"]
    server._AVALIAR_CACHE.clear()


def test_timer_so_apaga_a_mesma_gravacao():
    server._AVALIAR_CACHE.clear()
    server._AVALIAR_CACHE["a"] = {"ts": 2000.0, "data": {}}
    server._expirar_avaliacao("a", 1000.0)   # timer de uma gravação antiga
    assert "a" in server._AVALIAR_CACHE
    server._expirar_avaliacao("a", 2000.0)
    assert "a" not in server._AVALIAR_CACHE


def test_cache_agenda_a_remocao_e_nao_usa_entrada_vencida(monkeypatch):
    server._AVALIAR_CACHE.clear()
    timers = []

    class TimerFalso:
        def __init__(self, intervalo, funcao, args=()):
            timers.append((intervalo, funcao, args))
            self.daemon = False

        def start(self):
            pass

    monkeypatch.setattr(server.threading, "Timer", TimerFalso)
    agora = {"t": 5000.0}
    monkeypatch.setattr(server.time, "time", lambda: agora["t"])
    chamadas = {"n": 0}

    def avaliar(steamid):
        chamadas["n"] += 1
        return {"ok": True, "steamid": steamid}

    monkeypatch.setattr(server, "_avaliar_inventario", avaliar)
    assert server._avaliar_com_cache(SID)["cached"] is False
    assert timers == [(server._AVALIAR_CACHE_TTL_S, server._expirar_avaliacao,
                       (SID, 5000.0))]
    agora["t"] += 60
    assert server._avaliar_com_cache(SID)["cached"] is True
    agora["t"] = 5000.0 + server._AVALIAR_CACHE_TTL_S
    assert server._avaliar_com_cache(SID)["cached"] is False
    assert chamadas["n"] == 2
    server._AVALIAR_CACHE.clear()


def test_configurar_log_do_web_poe_data_e_nivel():
    from lodout.public_site import wsgi

    raiz = logging.getLogger()
    antes = (list(raiz.handlers), raiz.level,
             logging.getLogger("httpx").level)
    try:
        raiz.handlers = []
        wsgi.configurar_log()
        assert raiz.level == logging.INFO
        assert len(raiz.handlers) == 1
        assert "%(asctime)s %(levelname)s" in raiz.handlers[0].formatter._fmt
        assert logging.getLogger("httpx").level == logging.WARNING
    finally:
        raiz.handlers, raiz.level = antes[0], antes[1]
        logging.getLogger("httpx").setLevel(antes[2])
