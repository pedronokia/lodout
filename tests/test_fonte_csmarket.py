"""Fonte de preços CSMarketAPI (30/11-01/12): listagem com livro e volume,
histórico diário de vendas, cotação medida contra a cópia da Steam e a nota
montada sem consultar a Steam."""
from __future__ import annotations

import io
import json
import logging

import httpx
import pytest

from lodout import _paths, fonte_csmarket as fc, fonte_skinstrack as fs, scan_engine, scan_store, signals

DIA = 86400
AGORA = 1_796_100_000.0  # 2026-12-01
NOME = "AK-47 | Teste (Field-Tested)"


class _Resp:
    def __init__(self, status, dados):
        self.status_code = status
        self._dados = dados

    def json(self):
        if isinstance(self._dados, Exception):
            raise self._dados
        return self._dados


def _listagem(ask=2.0, bid=1.9, anuncios=50, encomendas=600, vendas=300, disponivel=True):
    return {"market_hash_name": NOME, "listings": [
        {"market": "CSFLOAT", "ask_price": 1.0},
        {"market": "STEAMCOMMUNITY", "ask_price": ask, "bid_price": bid,
         "listings": anuncios, "bid_volume": encomendas, "volume_24h": vendas,
         "median_price": 1.95, "available": disponivel,
         "timestamp": "2026-12-01T10:00:00Z"}]}


def _dias(n=40, preco=2.0):
    import time as _t
    out = []
    for d in range(n):
        dia = _t.strftime("%Y-%m-%d", _t.gmtime(AGORA - (n - d) * DIA))
        out.append({"day": dia, "sales": [
            {"market": "STEAMCOMMUNITY", "median_price": preco, "volume": 100},
            {"market": "OUTRA", "median_price": 9.9, "volume": 1}]})
    return out[::-1]  # a API devolve do mais novo para o mais velho


@pytest.fixture
def dados(tmp_path, monkeypatch):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(scan_store, "_DEFAULT_PATH", tmp_path / "scanner_last.json")
    monkeypatch.setenv("LODOUT_CSMARKET_KEY", "chave-secreta")
    monkeypatch.setattr(fc.time, "sleep", lambda s: None)
    monkeypatch.setattr(fs, "cotacao_ptax", lambda agora=None: 5.0)
    fc._CONTEXTO.clear()
    yield tmp_path
    fc._CONTEXTO.clear()


def _api(monkeypatch, restante=5000, listagem=None, vendas=None, chamadas=None,
         status_listagem=200):
    def falso(url, params=None, **kw):
        if chamadas is not None:
            chamadas.append((url, dict(params or {})))
        if url.endswith("/v2/account"):
            return _Resp(200, {"plan": "free", "usage": {"remaining": restante}})
        if url.endswith("/v2/listings/latest/aggregate"):
            return _Resp(status_listagem, listagem if listagem is not None else _listagem())
        if url.endswith("/v2/sales/history/aggregate"):
            return _Resp(200, vendas if vendas is not None else _dias())
        raise AssertionError(url)
    monkeypatch.setattr(fc, "_http_get", falso)


def _copia_steam(nome=NOME, preco_brl=10.0, dias=40):
    hist = [{"time": AGORA - (dias - d) * DIA, "price_median": preco_brl, "purchases": 20}
            for d in range(dias)]
    scan_engine._guardar_pagina(nome, {"price_history": hist,
                                       "meta": {"icon_url": "abc"}}, AGORA - 3 * DIA)


def _calibravel(monkeypatch, n=30):
    """`n` itens com cópia da Steam a R$ 10 e vendas daqui a US$ 2: 5,0."""
    nomes = [NOME] + [f"Item {i}" for i in range(n - 1)]
    for nome in nomes:
        _copia_steam(nome)
    return nomes


def test_listagem_e_vendas_so_do_mercado_da_steam(dados, monkeypatch):
    _api(monkeypatch)
    status, lst = fc.buscar_listagem(NOME)
    assert status == 200
    assert lst["ask"] == 2.0 and lst["encomendas"] == 600 and lst["vendas_24h"] == 300
    assert lst["disponivel"] is True and lst["ts"] == pytest.approx(1796119200.0)
    status, dias = fc.buscar_vendas(NOME, "2013-01-01")
    assert len(dias) == 40 and all(m == 2.0 and v == 100 for _d, m, v in dias)


def test_listagem_sem_steam_e_erros(dados, monkeypatch):
    _api(monkeypatch, listagem={"listings": [{"market": "CSFLOAT"}]})
    assert fc.buscar_listagem(NOME) == (200, {})
    _api(monkeypatch, status_listagem=404, listagem={"detail": "x"})
    assert fc.buscar_listagem(NOME) == (404, None)

    def rede(url, **kw):
        raise httpx.ConnectError("x")
    monkeypatch.setattr(fc, "_http_get", rede)
    assert fc.buscar_listagem(NOME) == (0, None)
    assert fc.creditos_restantes() is None


def test_chave_vai_como_parametro_e_nao_no_log(dados, monkeypatch, caplog):
    chamadas = []
    _api(monkeypatch, chamadas=chamadas)
    with caplog.at_level(logging.DEBUG):
        fc.buscar_listagem(NOME)
    assert chamadas[0][1]["key"] == "chave-secreta"
    assert chamadas[0][1]["markets"] == "STEAMCOMMUNITY"
    assert "chave-secreta" not in caplog.text
    assert logging.getLogger("httpx").level == logging.WARNING


def test_preparar_sem_chave(dados, monkeypatch):
    monkeypatch.delenv("LODOUT_CSMARKET_KEY")
    assert fc.preparar([NOME], AGORA) is None


def test_preparar_busca_calibra_e_monta_a_pagina(dados, monkeypatch):
    nomes = _calibravel(monkeypatch)
    chamadas = []
    _api(monkeypatch, chamadas=chamadas)
    ctx = fc.preparar(nomes, AGORA)
    assert ctx["cambio"] == pytest.approx(5.0)
    estado = fc._ler_estado()
    assert estado["cambio_fonte"] == "ptax" and estado["cambio_ultimo"] == 5.0
    assert estado["ultimo_ciclo"]["listagens"] == 30 and estado["ultimo_ciclo"]["historicos"] == 30
    page, overview = fc.pagina_e_overview(NOME)
    assert overview == {"lowest": 10.0, "median": 9.75, "volume": 300}
    assert page["order_book"] == {"best_ask": 10.0, "sell_count": 50, "buy_count": 600,
                                  "best_bid": 9.5, "spread": 0.5}
    assert len(page["price_history"]) == 40
    assert page["price_history"][-1]["price_median"] == 10.0
    assert page["price_history"][-1]["purchases"] == 100
    assert page["meta"]["icon_url"] == "abc"
    # Segunda vez no mesmo dia: nada de novo a buscar.
    chamadas.clear()
    fc.preparar(nomes, AGORA + 3600)
    assert [u for u, _p in chamadas if not u.endswith("/v2/account")] == []


def test_preparar_respeita_os_creditos(dados, monkeypatch):
    nomes = _calibravel(monkeypatch)
    chamadas = []
    _api(monkeypatch, restante=fc._RESERVA + 3, chamadas=chamadas)
    fc.preparar(nomes, AGORA)
    gastas = [u for u, _p in chamadas if not u.endswith("/v2/account")]
    assert len(gastas) == 3


def test_preparar_conta_sem_resposta_usa_so_o_guardado(dados, monkeypatch):
    nomes = _calibravel(monkeypatch)
    _api(monkeypatch)
    fc.preparar(nomes, AGORA)
    chamadas = []

    def so_conta_falha(url, params=None, **kw):
        chamadas.append(url)
        return _Resp(500, {})
    monkeypatch.setattr(fc, "_http_get", so_conta_falha)
    ctx = fc.preparar(nomes, AGORA + 25 * 3600)
    assert ctx is not None and chamadas == [fc.URL_API + "/v2/account"]


def test_preparar_para_no_429(dados, monkeypatch):
    nomes = _calibravel(monkeypatch)
    chamadas = []
    _api(monkeypatch, status_listagem=429, listagem={"detail": "limite"}, chamadas=chamadas)
    assert fc.preparar(nomes, AGORA) is None
    assert len([u for u, _p in chamadas if u.endswith("aggregate")]) == 1


def test_livro_diario_grava_e_contexto_do_dia_devolve_o_mesmo_livro(dados):
    """O livro diário é a base do replay (plans/experimento-liquidez-fila.md):
    grava por dia, é idempotente e devolve o contexto no formato do scan."""
    agora = 1_800_000_000.0
    dia = fc.time.strftime("%Y-%m-%d", fc.time.gmtime(agora))
    lst = {"ask": 2.0, "bid": 1.9, "anuncios": 50, "encomendas": 600,
           "vendas_24h": 300, "mediana": 1.95, "disponivel": True,
           "busca_ts": agora}
    assert fc.gravar_livro_do_dia({NOME: lst}, agora) == 1
    # A rodada rápida reescreve no mesmo dia: fica a listagem mais recente.
    fc.gravar_livro_do_dia({NOME: {**lst, "ask": 2.2}}, agora + 3600)
    fc._gravar_json(fc._arq_estado(), {"cambio_ultimo": 5.0})
    ctx = fc.contexto_do_dia(dia)
    assert ctx["cambio"] == 5.0
    assert ctx["listagens"][NOME]["ask"] == 2.2
    assert ctx["listagens"][NOME]["encomendas"] == 600
    # busca_ts é a hora em que a API forneceu o dado, não a da gravação.
    assert ctx["listagens"][NOME]["busca_ts"] == agora
    assert fc.contexto_do_dia("1999-01-01") is None


def test_preparar_grava_o_livro_do_dia(dados, monkeypatch):
    nomes = _calibravel(monkeypatch)
    _api(monkeypatch)
    fc.preparar(nomes, AGORA)
    dia = fc.time.strftime("%Y-%m-%d", fc.time.gmtime(AGORA))
    ctx = fc.contexto_do_dia(dia)
    assert ctx is not None and len(ctx["listagens"]) == len(nomes)


def test_notas_do_dia_replay_sem_rede(dados, monkeypatch):
    """O replay recalcula a nota de um dia com os dados gravados, sem rede,
    pelo mesmo caminho do scan ao vivo (scan_engine.scan_item)."""
    from lodout import replay_liquidez
    nomes = _calibravel(monkeypatch)
    _api(monkeypatch)
    fc.preparar(nomes, AGORA)
    dia = fc.time.strftime("%Y-%m-%d", fc.time.gmtime(AGORA))

    def _sem_rede(url, **kw):
        raise AssertionError("o replay não pode fazer rede")
    monkeypatch.setattr(fc, "_http_get", _sem_rede)
    monkeypatch.setattr(fc.time, "sleep", lambda s: None)
    notas = replay_liquidez.notas_do_dia(dia, [NOME])
    assert notas[NOME]["score"] > 0
    assert replay_liquidez.notas_do_dia("1999-01-01", [NOME]) == {}


def test_preparar_rodada_top_janela_curta_sem_historico_e_gasto_a_parte(
        dados, monkeypatch):
    """Rodada rápida (01/12): a janela curta de renovação traz preço novo
    entre os ciclos diários, sem histórico e sem apagar o `ultimo_ciclo`
    que o painel de cobertura lê."""
    nomes = _calibravel(monkeypatch)
    _api(monkeypatch)
    fc.preparar(nomes, AGORA)
    antes = fc._ler_estado()["ultimo_ciclo"]

    chamadas = []
    _api(monkeypatch, chamadas=chamadas)
    # 1 h depois: o ciclo diário NÃO buscaria de novo, a rodada rápida sim.
    ctx = fc.preparar(nomes[:3], AGORA + 3600, renovar_h=0.5,
                      com_historico=False, registrar_em="ultima_rodada_top")
    assert ctx is not None
    gastas = [u for u, _p in chamadas if "aggregate" in u]
    assert len(gastas) == 3
    assert all("listings" in u for u in gastas)  # nenhum histórico
    estado = fc._ler_estado()
    assert estado["ultimo_ciclo"] == antes
    assert estado["ultima_rodada_top"]["listagens"] == 3
    assert estado["ultima_rodada_top"]["historicos"] == 0


def test_historico_semanal_busca_so_o_fim(dados, monkeypatch):
    nomes = _calibravel(monkeypatch)
    _api(monkeypatch)
    fc.preparar(nomes, AGORA)
    chamadas = []
    _api(monkeypatch, chamadas=chamadas)
    fc.preparar(nomes, AGORA + 8 * DIA)
    inicios = [p["start"] for u, p in chamadas if u.endswith("/v2/sales/history/aggregate")]
    assert inicios and all(i != fc._HIST_INICIO for i in inicios)


def test_cotacao_e_a_ptax_e_sem_ela_a_ultima(dados, monkeypatch):
    """30/11: a calibração pelo histórico dava 5,89 com a PTAX em 5,55."""
    _api(monkeypatch)
    # Estado antigo com a calibração: ignorado.
    fc._gravar_json(fc._arq_estado(), {"cambio_base": 5.89, "ptax_base": 5.54,
                                       "cambio_ultimo": 5.89})
    monkeypatch.setattr(fs, "cotacao_ptax", lambda agora=None: None)
    assert fc.preparar([NOME], AGORA) is None
    monkeypatch.setattr(fs, "cotacao_ptax", lambda agora=None: 5.55)
    assert fc.preparar([NOME], AGORA)["cambio"] == 5.55
    monkeypatch.setattr(fs, "cotacao_ptax", lambda agora=None: None)
    assert fc.preparar([NOME], AGORA + 3600)["cambio"] == 5.55


def test_item_sem_anuncio_agora_fica_de_fora(dados, monkeypatch):
    nomes = _calibravel(monkeypatch)
    _api(monkeypatch, listagem=_listagem(disponivel=False))
    fc.preparar(nomes, AGORA)
    assert fc.pagina_e_overview(NOME) == (None, None)
    assert fc.pagina_e_overview("Nunca visto") == (None, None)


def test_scan_item_com_livro_e_volume_sem_steam(dados, monkeypatch):
    nomes = _calibravel(monkeypatch)
    _api(monkeypatch, listagem=_listagem(ask=2.0, bid=1.99, anuncios=50, encomendas=600, vendas=3000))
    fc.preparar(nomes, AGORA)

    def proibido(*a, **k):
        raise AssertionError("não pode consultar a Steam")
    monkeypatch.setattr(scan_engine.steam_api, "get_market_page_data", proibido)
    monkeypatch.setattr(scan_engine.steam_api, "get_market_overview", proibido)
    r = scan_engine.scan_item(NOME, category="Rifles", fonte="csmarket")
    assert r["fonte"] == "csmarket" and r["price"] == 10.0
    assert r["volume"] == 3000 and r["supply"] == 50
    assert r["encomenda"] == {"maior": 9.95, "pedidos": 600}
    fatores = {b["factor"] for b in r["breakdown"]}
    assert {"spread", "book", "liquidity"} <= fatores
    # Oferta x vendas só em caixas e cápsulas (30/11): em skins caía em quase todas.
    assert "supply_demand" not in fatores
    assert r["coletado_em"] == pytest.approx(1796119200.0)
    assert len(scan_engine._ler_pagina_guardada(NOME)[1]["price_history"]) == 40


def test_comparar(dados, monkeypatch):
    from lodout.public_site import notas_historico
    nomes = _calibravel(monkeypatch)
    resultados = [{"name": n, "score": 40, "price": 10.0, "fonte": "skinstrack"} for n in nomes]
    scan_store.save_last_scan("Todas", resultados, now=AGORA - DIA)
    monkeypatch.setattr(notas_historico, "snapshot_ate", lambda ts: {
        "ts": AGORA - 4 * DIA, "items": [{"name": n, "score": 60, "position": i}
                                         for i, n in enumerate(nomes)]})
    _api(monkeypatch)
    # A listagem falsa é de 01/12: com o relógio real, a sondagem de 08/12
    # a veria como dado parado.
    monkeypatch.setattr(fc.time, "time", lambda: AGORA)
    gravou = []
    monkeypatch.setattr(signals, "record_item_price", lambda *a, **k: gravou.append(a))
    saida = io.StringIO()
    resumo = fc.comparar(saida=saida)
    assert resumo["itens_com_dado"] == 30
    assert resumo["contra_steam_27_11"]["itens"] == 30
    assert resumo["contra_skinstrack"]["itens"] == 30
    assert resumo["nota_media"]["steam"] == 60.0 and resumo["nota_media"]["skinstrack"] == 40.0
    assert gravou == []
    assert "chave-secreta" not in saida.getvalue()
    assert json.loads(saida.getvalue())["itens_no_scan"] == 30


def test_comparar_sem_dado(dados, monkeypatch):
    _api(monkeypatch)
    saida = io.StringIO()
    assert fc.comparar(saida=saida) == {}
    assert "Sem dado" in saida.getvalue()


def test_principal(dados, capsys):
    fc._gravar_json(fc._arq_estado(), {"cambio_base": 5.5})
    fc._principal(["estado"])
    assert "5.5" in capsys.readouterr().out
    fc._principal([])
    assert "uso:" in capsys.readouterr().out


# ── worker e site ────────────────────────────────────────────────────

def test_worker_fonte_csmarket(monkeypatch):
    from lodout.public_site import worker
    monkeypatch.setenv("LODOUT_FONTE_PRECOS", "csmarket")
    assert worker._fonte_do_ciclo([]) == ("csmarket", None)
    assert worker._fonte_externa() == "csmarket"


def test_worker_csmarket_sem_dado_nao_roda(monkeypatch):
    from lodout.public_site import worker
    monkeypatch.setenv("LODOUT_FONTE_PRECOS", "csmarket")
    monkeypatch.delenv("LODOUT_SKINSTRACK_KEY", raising=False)
    monkeypatch.setattr(worker.fonte_csmarket, "preparar", lambda nomes: None)

    def nao(*a, **k):
        raise AssertionError("não devia escanear")
    monkeypatch.setattr(worker.scan_engine, "run_full_scan", nao)
    assert worker.run_once({"Facas": ["A"]}) == []


def test_worker_csmarket_roda_e_usa_skinstrack_no_catalogo(monkeypatch, tmp_path):
    from lodout.public_site import worker
    monkeypatch.setenv("LODOUT_FONTE_PRECOS", "csmarket")
    monkeypatch.setenv("LODOUT_SKINSTRACK_KEY", "x")
    chamadas = []
    monkeypatch.setattr(worker.fonte_skinstrack, "preparar",
                        lambda: {"itens": {"A": {"usd": 1}}, "ts": 3.0})
    monkeypatch.setattr(worker.fonte_skinstrack, "atualizar_catalogo",
                        lambda itens, ts: chamadas.append(("catalogo", ts)))
    ctx_ok = {"listagens": {n: {"disponivel": True, "ask": 1.0}
                            for n in ("A", "Velho Skinstrack")}}
    monkeypatch.setattr(worker.fonte_csmarket, "preparar",
                        lambda nomes: chamadas.append(("csmarket", list(nomes))) or ctx_ok)
    anterior = {"ts": 1.0, "results": [
        {"name": "Velho Skinstrack", "score": 99, "fonte": "skinstrack",
         "coletado_em": __import__("time").time() - 3600}]}
    monkeypatch.setattr(worker.scan_store, "load_last_scan", lambda: anterior)
    recebido = {}

    def falso(categories, **kw):
        recebido.update(kw)
        return [{"name": "A", "score": 70, "fonte": "csmarket"}]
    monkeypatch.setattr(worker.scan_engine, "run_full_scan", falso)
    gravado = {}
    monkeypatch.setattr(worker.scan_store, "save_last_scan",
                        lambda cat, res: gravado.update(res=res))
    monkeypatch.setattr(worker.scan_store, "registrar_ciclo", lambda *a, **k: None)
    monkeypatch.setattr(worker.ranking, "save_snapshot", lambda res: gravado.update(top=res))
    monkeypatch.setattr(worker.notas_historico, "gravar_snapshot", lambda snap: None)
    monkeypatch.setattr(worker, "_caminho_sem_anuncio", lambda: tmp_path / "s.json")
    worker.run_once({"Rifles": ["A", "Velho Skinstrack"]})
    assert chamadas[0] == ("catalogo", 3.0)
    assert chamadas[1][0] == "csmarket" and set(chamadas[1][1]) == {"A", "Velho Skinstrack"}
    assert recebido["fonte"] == "csmarket" and recebido["tinham_historico"] is None
    velho = next(r for r in gravado["res"] if r["name"] == "Velho Skinstrack")
    assert velho["fora_da_fonte"] is True
    assert [r["name"] for r in gravado["top"]] == ["A"]


def test_site_textos_com_csmarket(monkeypatch, tmp_path):
    from lodout.public_site import server
    from lodout.public_site.server import create_app
    p = tmp_path / "scanner_last.json"
    base = {"case_label": "", "pump_risk": {"level": "low"}, "breakdown": []}
    scan_store.save_last_scan("Todas", [
        {**base, "name": "A", "score": 70, "price": 10.0, "fonte": "csmarket"},
        {**base, "name": "B", "score": 70, "price": 10.0, "fonte": "csmarket"},
        {**base, "name": "C", "score": 50, "price": 1.0, "fonte": "skinstrack",
         "mantido_do_ciclo_anterior": True, "fora_da_fonte": True}], path=p)
    original = scan_store.load_last_scan
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: original(path=p))
    assert server._fonte_precos() == "csmarket"
    assert server._fonte_skinstrack_ativa() is False
    app = create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    metodo = c.get("/metodo").data.decode("utf-8")
    # 05/12: o Método não cita mais as fontes (pedido do usuário).
    assert "CSMarketAPI" not in metodo and 'id="fonte"' not in metodo
    status = c.get("/status").data.decode("utf-8")
    # 05/12: o /status não diz mais de onde vêm os preços (fica no Método).
    assert "CSMarketAPI" not in status
    item = c.get("/item/A").data.decode("utf-8")
    assert "os fatores de procura e de negociação" not in item


def test_fonte_precos_sem_scan_ou_steam(monkeypatch):
    from lodout.public_site import server
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: None)
    assert server._fonte_precos() is None
    monkeypatch.setattr(scan_store, "load_last_scan",
                        lambda: {"results": [{"name": "A", "score": 1}]})
    assert server._fonte_precos() is None


def test_caixa_mantem_o_fator_de_oferta(dados, monkeypatch):
    nome = "Glove Case"
    _copia_steam(nome)
    _api(monkeypatch, listagem=_listagem(anuncios=100, vendas=1000))
    fc.preparar([nome], AGORA)
    r = scan_engine.scan_item(nome, category="Caixas", fonte="csmarket")
    assert "supply_demand" in {b["factor"] for b in r["breakdown"]}


def test_diagnostico_de_oferta(dados, monkeypatch):
    nomes = _calibravel(monkeypatch)
    scan_engine._guardar_pagina("Glove Case", {
        "price_history": [{"time": AGORA - 3600, "price_median": 1.0, "purchases": 50}],
        "order_book": {"sell_count": 10}}, AGORA)
    _api(monkeypatch)
    fc.preparar(nomes + ["Glove Case"], AGORA)
    d = fc._diagnostico_oferta({n: {} for n in nomes + ["Glove Case"]})
    assert d["caixas_com_oferta"] == 1 and d["skins_sem"] == 30
    assert d["volume_aqui_sobre_steam"]["itens"] >= 1


# ── Reserva quando a fonte para (08/12) ─────────────────────────────

def test_disponiveis_e_dado_mais_novo():
    ctx = {"listagens": {
        "A": {"disponivel": True, "ask": 2.0, "ts": 10.0},
        "B": {"disponivel": False, "ask": 9.59, "ts": 30.0},  # 07/12: tudo assim
        "C": {"disponivel": True, "ask": None, "ts": 20.0}}}
    assert fc.disponiveis(ctx, ["A", "B", "C", "D"]) == 1
    assert fc.dado_mais_novo(ctx) == 30.0
    assert fc.disponiveis(None, ["A"]) == 0 and fc.dado_mais_novo(None) is None


def test_registrar_reserva_guarda_e_descarta_o_muito_velho():
    assert fc.tempos_de_reserva() == []
    fc.registrar_reserva(AGORA - 500 * DIA)
    fc.registrar_reserva(AGORA)
    assert fc.tempos_de_reserva() == [AGORA]


def _worker_com_fontes(monkeypatch, tmp_path, ctx_cm, ctx_sk):
    from lodout.public_site import worker
    monkeypatch.setenv("LODOUT_FONTE_PRECOS", "csmarket")
    monkeypatch.setenv("LODOUT_SKINSTRACK_KEY", "x")
    monkeypatch.setattr(worker.fonte_skinstrack, "preparar", lambda: ctx_sk)
    monkeypatch.setattr(worker.fonte_skinstrack, "atualizar_catalogo", lambda i, t: None)
    monkeypatch.setattr(worker.fonte_csmarket, "preparar", lambda nomes: ctx_cm)
    monkeypatch.setattr(worker, "_precos_lojas", lambda ordem: None)
    monkeypatch.setattr(worker.scan_store, "load_last_scan", lambda: None)
    rec = {"ciclo": {}, "reserva": []}

    def falso(categories, **kw):
        rec["fonte"] = kw["fonte"]
        return [{"name": "A", "score": 70, "fonte": kw["fonte"]}]
    monkeypatch.setattr(worker.scan_engine, "run_full_scan", falso)
    monkeypatch.setattr(worker.scan_store, "save_last_scan", lambda cat, res: None)
    monkeypatch.setattr(worker.scan_store, "registrar_ciclo",
                        lambda *a, **k: rec["ciclo"].update(k.get("extras") or {}))
    monkeypatch.setattr(worker.ranking, "save_snapshot", lambda res: None)
    monkeypatch.setattr(worker.notas_historico, "gravar_snapshot",
                        lambda snap: rec.update(foto=snap["ts"]))
    monkeypatch.setattr(worker.fonte_csmarket, "registrar_reserva",
                        lambda ts: rec["reserva"].append(ts))
    monkeypatch.setattr(worker, "_caminho_sem_anuncio", lambda: tmp_path / "s.json")
    worker.run_once({"Rifles": ["A", "B"]})
    return rec


def test_worker_fonte_parada_usa_a_reserva(monkeypatch, tmp_path, caplog):
    # 07/12: a fonte respondia, mas com `available: false` em todo item.
    parada = {"listagens": {n: {"disponivel": False, "ask": 9.0, "ts": AGORA}
                            for n in ("A", "B")}}
    with caplog.at_level(logging.WARNING):
        rec = _worker_com_fontes(monkeypatch, tmp_path, parada,
                                 {"itens": {"A": {}}, "ts": 3.0})
    assert rec["fonte"] == "skinstrack"
    assert rec["ciclo"]["fonte"] == "skinstrack" and rec["ciclo"]["reserva"] is True
    assert rec["reserva"] == [rec["foto"]]
    assert "0 de 2 itens" in caplog.text and "reserva" in caplog.text


def test_worker_fonte_parada_sem_reserva_nao_roda(monkeypatch, tmp_path):
    from lodout.public_site import worker
    monkeypatch.setenv("LODOUT_FONTE_PRECOS", "csmarket")
    monkeypatch.setenv("LODOUT_SKINSTRACK_KEY", "x")
    monkeypatch.setattr(worker.fonte_skinstrack, "preparar", lambda: None)
    monkeypatch.setattr(worker.fonte_csmarket, "preparar", lambda nomes: None)
    monkeypatch.setattr(worker, "_precos_lojas", lambda ordem: None)

    def nao(*a, **k):
        raise AssertionError("não devia escanear")
    monkeypatch.setattr(worker.scan_engine, "run_full_scan", nao)
    assert worker.run_once({"Facas": ["A"]}) == []


def test_worker_fonte_com_metade_segue_nela(monkeypatch, tmp_path):
    meia = {"listagens": {"A": {"disponivel": True, "ask": 2.0},
                          "B": {"disponivel": False, "ask": 2.0}}}
    rec = _worker_com_fontes(monkeypatch, tmp_path, meia, {"itens": {}, "ts": 3.0})
    assert rec["fonte"] == "csmarket" and rec["ciclo"]["reserva"] is False
    assert rec["reserva"] == []


def test_aviso_de_ciclo_vazio_cita_a_fonte(monkeypatch):
    avisos = []
    monkeypatch.setattr(fc, "pagina_e_overview", lambda name: (None, None))
    nomes = [f"Item {i}" for i in range(scan_engine._ABORTA_SEM_NADA + 2)]
    scan_engine.run_full_scan({"Rifles": nomes}, on_progress=avisos.append,
                              fonte="csmarket", falhas=[])
    assert any("fonte de preços sem dado disponível. Ciclo encerrado" in a
               for a in avisos)
    assert not any("Steam fora do ar" in a for a in avisos)


# ── Sondagem (08/12): fonte congelada não gasta o ciclo inteiro ─────

def _listagem_parada():
    lst = _listagem(disponivel=False)
    lst["listings"][1]["timestamp"] = "2026-11-29T05:30:00Z"
    return lst


def test_preparar_para_depois_das_sondas_sem_dado_fresco(dados, monkeypatch, caplog):
    nomes = _calibravel(monkeypatch)
    chamadas = []
    _api(monkeypatch, listagem=_listagem_parada(), chamadas=chamadas)
    with caplog.at_level(logging.WARNING):
        ctx = fc.preparar(nomes, AGORA)
    listagens = [u for u, _p in chamadas if u.endswith("/v2/listings/latest/aggregate")]
    assert len(listagens) == fc._SONDA_N
    assert fc.disponiveis(ctx, nomes) == 0
    estado = fc._ler_estado()
    assert estado["ultimo_ciclo"]["fonte_parada"] is True
    assert estado["ultimo_ciclo"]["listagens"] == fc._SONDA_N
    parada = fc.fonte_parada()
    assert parada["detectado_em"] == AGORA
    assert parada["desde"] == pytest.approx(fc._ts_iso("2026-11-29T05:30:00Z"))
    assert "sem dado fresco" in caplog.text

    # No ciclo seguinte, ainda parada: guarda a 1ª detecção.
    fc.preparar(nomes, AGORA + 25 * 3600)
    assert fc.fonte_parada()["detectado_em"] == AGORA
    assert fc.fonte_parada()["ultima_sonda"] == AGORA + 25 * 3600

    # A fonte volta: a sondagem limpa a marca e o ciclo busca tudo.
    volta = AGORA + 50 * 3600
    lst = _listagem()
    lst["listings"][1]["timestamp"] = fc.time.strftime(
        "%Y-%m-%dT%H:%M:%SZ", fc.time.gmtime(volta - 3600))
    chamadas.clear()
    _api(monkeypatch, listagem=lst, chamadas=chamadas)
    fc.preparar(nomes, volta)
    assert fc.fonte_parada() is None
    assert len([u for u, _p in chamadas if u.endswith("/v2/listings/latest/aggregate")]) == 30


def test_listagem_fresca():
    agora = 1_800_000_000.0
    base = {"disponivel": True, "ask": 2.0, "ts": agora - 3600}
    assert fc.listagem_fresca(base, agora)
    assert fc.listagem_fresca({**base, "ts": None}, agora)
    assert not fc.listagem_fresca({**base, "ts": agora - 13 * 3600}, agora)
    assert not fc.listagem_fresca({**base, "disponivel": False}, agora)
    assert not fc.listagem_fresca({**base, "ask": None}, agora)
    assert not fc.listagem_fresca({}, agora) and not fc.listagem_fresca(None, agora)


def test_uma_sonda_fresca_basta_para_seguir(dados, monkeypatch):
    """Itens sem anúncio de verdade (ex.: luva rara) não param o ciclo:
    basta uma das sondas vir fresca."""
    nomes = _calibravel(monkeypatch)
    chamadas = []
    respostas = iter([_listagem_parada()] * 4 + [_listagem()] * 100)

    def falso(url, params=None, **kw):
        chamadas.append(url)
        if url.endswith("/v2/account"):
            return _Resp(200, {"usage": {"remaining": 5000}})
        if url.endswith("/v2/listings/latest/aggregate"):
            return _Resp(200, next(respostas))
        return _Resp(200, _dias())
    monkeypatch.setattr(fc, "_http_get", falso)
    fc.preparar(nomes, AGORA)
    assert len([u for u in chamadas if u.endswith("/v2/listings/latest/aggregate")]) == 30
    assert fc.fonte_parada() is None


def test_fonte_parada_em_parte_para_depois_de_30(dados, monkeypatch, caplog):
    """22/12: 1 das 5 sondas fresca e o resto sem anúncio. Depois de 30
    listagens com menos da metade fresca, o ciclo para de pagar e marca a
    fonte como parada (parcial); o worker cai na reserva como já caía."""
    nomes = _calibravel(monkeypatch)
    chamadas = []
    respostas = iter([_listagem()] + [_listagem_parada()] * 200)

    def falso(url, params=None, **kw):
        chamadas.append(url)
        if url.endswith("/v2/account"):
            return _Resp(200, {"usage": {"remaining": 5000}})
        if url.endswith("/v2/listings/latest/aggregate"):
            return _Resp(200, next(respostas))
        return _Resp(200, _dias())
    monkeypatch.setattr(fc, "_http_get", falso)
    with caplog.at_level(logging.WARNING):
        ctx = fc.preparar(nomes, AGORA)
    pagas = [u for u in chamadas if u.endswith("/v2/listings/latest/aggregate")]
    assert len(pagas) == fc._CORTE_N
    assert fc.disponiveis(ctx, nomes) < fc.RESERVA_FRACAO_MIN * len(nomes)
    parada = fc.fonte_parada()
    assert parada and parada["parcial"] == {"frescas": 1, "consultadas": fc._CORTE_N}
    assert fc._ler_estado()["ultimo_ciclo"]["fonte_parada"] is True
    assert "só 1 de 30 listagens com dado fresco" in caplog.text


def test_metade_fresca_segue_o_ciclo(dados, monkeypatch):
    """Com metade ou mais das 30 primeiras frescas, nada muda."""
    nomes = _calibravel(monkeypatch)
    chamadas = []
    respostas = iter(([_listagem()] + [_listagem_parada()]) * 200)

    def falso(url, params=None, **kw):
        chamadas.append(url)
        if url.endswith("/v2/account"):
            return _Resp(200, {"usage": {"remaining": 5000}})
        if url.endswith("/v2/listings/latest/aggregate"):
            return _Resp(200, next(respostas))
        return _Resp(200, _dias())
    monkeypatch.setattr(fc, "_http_get", falso)
    fc.preparar(nomes, AGORA)
    assert len([u for u in chamadas if u.endswith("/v2/listings/latest/aggregate")]) == len(nomes)
    assert fc.fonte_parada() is None
