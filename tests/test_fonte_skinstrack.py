"""Fonte de preços Skinstrack (30/11/2026): download, cotação, histórico e
a nota montada sem nenhuma consulta à Steam."""
from __future__ import annotations

import io
import time
import json

import httpx
import pytest

from lodout import _paths, fonte_skinstrack as fs, scan_engine, scan_store, signals

DIA = 86400
AGORA = 1_796_000_000.0  # 2026-11-30


class _Resp:
    def __init__(self, status, dados):
        self.status_code = status
        self._dados = dados

    def json(self):
        if isinstance(self._dados, Exception):
            raise self._dados
        return self._dados


def _item(nome, usd, bo=None, count=100, upd="2026-11-30T12:00:00Z"):
    meta = {"buy_order": bo} if bo is not None else {}
    return {"market_hash_name": nome, "slug": "x", "icon_url": "i", "type": "t",
            "liquidity": 70,
            "prices": [{"price": usd, "count": count, "volume": 0, "meta": meta,
                        "provider": "steam", "updated_at": upd}]}


def _resposta(extra=()):
    itens = [_item(f"Enchimento {i}", 1.0 + i / 100) for i in range(1000)]
    itens += list(extra)
    return {"currency": "USD", "items": itens}


@pytest.fixture
def dados(tmp_path, monkeypatch):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(scan_store, "_DEFAULT_PATH", tmp_path / "scanner_last.json")
    monkeypatch.setenv("LODOUT_SKINSTRACK_KEY", "chave-de-teste")
    fs._CONTEXTO.clear()
    yield tmp_path
    fs._CONTEXTO.clear()


def _rede(monkeypatch, resposta, ptax=5.0, chamadas=None):
    def falso(url, **kw):
        if chamadas is not None:
            chamadas.append((url, kw))
        if url == fs.URL_PTAX:
            if ptax is None:
                raise httpx.ConnectError("sem rede")
            return _Resp(200, {"value": [
                {"cotacaoVenda": ptax - 0.1, "dataHoraCotacao": "2026-11-27 13:00"},
                {"cotacaoVenda": ptax, "dataHoraCotacao": "2026-11-28 13:00"}]})
        return resposta() if callable(resposta) else resposta
    monkeypatch.setattr(fs, "_http_get", falso)


def test_resumir_resposta_so_steam_com_preco():
    dados = {"items": [
        _item("A", 2.0, bo=1.9, count=7),
        _item("Sem preço", 0),
        {"market_hash_name": "Outra loja", "prices": [{"price": 1, "provider": "x"}]},
        "lixo",
    ]}
    r = fs.resumir_resposta(dados)
    assert list(r) == ["A"]
    assert r["A"]["usd"] == 2.0 and r["A"]["encomenda_usd"] == 1.9
    assert r["A"]["anuncios"] == 7 and r["A"]["liquidez"] == 70
    assert r["A"]["atualizado"] == pytest.approx(1796040000.0)


def test_baixar_sem_chave_nao_chama(dados, monkeypatch):
    monkeypatch.delenv("LODOUT_SKINSTRACK_KEY")
    chamadas = []
    _rede(monkeypatch, _Resp(200, _resposta()), chamadas=chamadas)
    assert fs.baixar(AGORA) == {"ok": False, "erro": "sem chave (LODOUT_SKINSTRACK_KEY)"}
    assert chamadas == []


def test_baixar_ok_conta_a_chamada_e_pede_dolar(dados, monkeypatch):
    chamadas = []
    _rede(monkeypatch, _Resp(200, _resposta()), chamadas=chamadas)
    r = fs.baixar(AGORA)
    assert r == {"ok": True, "itens": 1000}
    url, kw = chamadas[0]
    assert url == fs.URL and kw["params"] == {"currency": "USD"}
    assert kw["headers"]["X-API-KEY"] == "chave-de-teste"
    estado = fs._ler_estado()
    assert fs.chamadas_no_mes(estado, AGORA) == 1
    assert "chave-de-teste" not in json.dumps(estado)
    assert fs.carregar_ultimo()["ts"] == AGORA


@pytest.mark.parametrize("resposta, erro", [
    (_Resp(500, {}), "HTTP 500"),
    (_Resp(200, ValueError("não é json")), "resposta inesperada"),
    (_Resp(200, {"currency": "BRL", "items": []}), "resposta inesperada"),
    (_Resp(200, {"currency": "USD", "items": [_item("A", 1)]}), "só 1 itens"),
])
def test_baixar_falha_gasta_cota_e_nao_grava(dados, monkeypatch, resposta, erro):
    _rede(monkeypatch, resposta)
    assert fs.baixar(AGORA) == {"ok": False, "erro": erro}
    assert fs.chamadas_no_mes(fs._ler_estado(), AGORA) == 1
    assert fs.carregar_ultimo() is None


def test_baixar_erro_de_rede(dados, monkeypatch):
    def falha(url, **kw):
        raise httpx.ConnectTimeout("lento")
    monkeypatch.setattr(fs, "_http_get", falha)
    assert fs.baixar(AGORA)["erro"] == "rede: ConnectTimeout"


def test_baixar_respeita_a_cota_do_mes(dados, monkeypatch):
    fs._gravar_estado({"chamadas": {fs._mes(AGORA): fs.LIMITE_MES - fs._RESERVA_MES}})
    chamadas = []
    _rede(monkeypatch, _Resp(200, _resposta()), chamadas=chamadas)
    assert fs.baixar(AGORA)["ok"] is False
    assert chamadas == []


def test_cotacao_ptax(dados, monkeypatch):
    _rede(monkeypatch, None, ptax=5.4)
    assert fs.cotacao_ptax(AGORA) == 5.4
    _rede(monkeypatch, None, ptax=None)
    assert fs.cotacao_ptax(AGORA) is None
    _rede(monkeypatch, None, ptax=50.0)
    assert fs.cotacao_ptax(AGORA) is None


def test_calibrar_usa_so_coleta_da_steam():
    itens = {f"I{i}": {"usd": 2.0} for i in range(40)}
    scan = {"results": [
        {"name": f"I{i}", "price": 10.0 + (i % 3) * 0.1, "median": 9.5}
        for i in range(40)] + [
        {"name": "I0", "price": 99.0, "fonte": "skinstrack"},
        {"name": "Velho", "price": 1.0, "median": 0.1}]}
    cal = fs.calibrar(itens, scan)
    assert cal["pares"] == 40
    assert cal["cambio"] == pytest.approx(5.05)
    assert cal["ajustes"]["I0"] == 0.95
    assert cal["ajustes"]["Velho"] == fs._AJUSTE_FAIXA[0]
    assert "cambio" not in fs.calibrar(itens, {"results": scan["results"][:5]})


def test_cambio_do_dia_segue_a_ptax():
    estado = {"cambio_base": 5.3, "ptax_base": 5.0}
    assert fs.cambio_do_dia(estado, 5.5) == pytest.approx(5.83)
    assert fs.cambio_do_dia({**estado, "cambio_ultimo": 5.6}, None) == 5.6
    assert fs.cambio_do_dia({"cambio_base": 5.3}, 5.5) == 5.3
    assert fs.cambio_do_dia({}, 5.5) is None


def test_historico_um_ponto_por_dia(dados):
    itens = {"A": {"usd": 2.0, "encomenda_usd": 1.5, "anuncios": 3, "atualizado": AGORA}}
    fs.atualizar_historico(itens, 5.0, AGORA)
    fs.atualizar_historico({"A": {**itens["A"], "usd": 3.0, "atualizado": AGORA + 60}}, 5.0, AGORA + 60)
    fs.atualizar_historico({"A": {**itens["A"], "atualizado": AGORA + DIA}}, 5.0, AGORA + DIA)
    serie = fs.serie("A")
    assert [p[1] for p in serie] == [15.0, 10.0]
    assert serie[0][2] == 7.5 and serie[0][3] == 3


def _preparar_cenario(dados, monkeypatch, nome="AK-47 | Teste (Field-Tested)"):
    """Última coleta da Steam (preço 10 em reais, mediana 9.5), cópia da
    listing page com 40 dias de histórico, e o Skinstrack trazendo o item a
    2 dólares com encomenda de 1.9."""
    hist = [{"time": AGORA - (40 - d) * DIA, "price_median": 9.0 + d * 0.01,
             "purchases": 20} for d in range(40)]
    scan_engine._guardar_pagina(nome, {"price_history": hist,
                                       "meta": {"icon_url": "abc", "rarity_id": "x"}},
                                AGORA - 3 * DIA)
    resultados = [{"name": nome, "price": 10.0, "median": 9.5, "score": 60,
                   "category": "Rifles"}]
    resultados += [{"name": f"Enchimento {i}", "price": 5.0 * (1.0 + i / 100),
                    "median": 5.0, "score": 50} for i in range(40)]
    scan_store.save_last_scan("Todas", resultados, now=AGORA - 3 * DIA)
    _rede(monkeypatch, _Resp(200, _resposta([_item(nome, 2.0, bo=1.9, count=50)])))
    return nome, hist


def test_preparar_calibra_e_monta_a_pagina(dados, monkeypatch):
    nome, hist = _preparar_cenario(dados, monkeypatch)
    ctx = fs.preparar(AGORA)
    assert ctx["novo"] is True and ctx["cambio"] == pytest.approx(5.0)
    estado = fs._ler_estado()
    assert estado["cambio_base"] == pytest.approx(5.0) and estado["ptax_base"] == 5.0
    page, overview = fs.pagina_e_overview(nome)
    assert overview == {"lowest": 10.0, "median": None, "volume": None}
    assert page["price_history"][:40] == hist
    novo = page["price_history"][-1]
    assert novo["price_median"] == pytest.approx(10.0 * 0.95)
    assert page["order_book"] == {"best_ask": 10.0, "sell_count": 50, "buy_count": None,
                                  "best_bid": 9.5, "spread": 0.5}
    assert page["meta"]["icon_url"] == "abc"
    assert fs.pagina_e_overview("Não existe") == (None, None)


def test_preparar_reaproveita_download_recente(dados, monkeypatch):
    _preparar_cenario(dados, monkeypatch)
    fs.preparar(AGORA)
    chamadas = []
    _rede(monkeypatch, _Resp(500, {}), chamadas=chamadas)
    ctx = fs.preparar(AGORA + 3600)
    assert ctx["novo"] is False
    assert [u for u, _k in chamadas if u == fs.URL] == []


def test_preparar_sem_dado_valido(dados, monkeypatch):
    _rede(monkeypatch, _Resp(500, {}))
    assert fs.preparar(AGORA) is None
    assert fs.pagina_e_overview("x") == (None, None)


def test_preparar_sem_calibracao_possivel(dados, monkeypatch):
    _rede(monkeypatch, _Resp(200, _resposta()))
    assert fs.preparar(AGORA) is None


def test_preparar_dado_velho_demais(dados, monkeypatch):
    _preparar_cenario(dados, monkeypatch)
    fs.preparar(AGORA)
    _rede(monkeypatch, _Resp(500, {}))
    assert fs.preparar(AGORA + 40 * 3600) is None


def test_scan_item_com_skinstrack_sem_volume_nem_steam(dados, monkeypatch):
    nome, _ = _preparar_cenario(dados, monkeypatch)
    fs.preparar(AGORA)

    def proibido(*a, **k):
        raise AssertionError("não pode consultar a Steam")
    monkeypatch.setattr(scan_engine.steam_api, "get_market_page_data", proibido)
    monkeypatch.setattr(scan_engine.steam_api, "get_market_overview", proibido)
    r = scan_engine.scan_item(nome, category="Rifles", fonte="skinstrack")
    assert r["price"] == 10.0 and r["fonte"] == "skinstrack"
    assert r["volume"] is None and r["supply"] == 50
    assert r["encomenda"] == {"maior": 9.5, "pedidos": None}
    fatores = {b["factor"] for b in r["breakdown"]}
    assert not fatores & {"supply_demand", "liquidity", "book"}
    assert r["coletado_em"] == pytest.approx(1796040000.0)
    assert r["_sombra"] is None
    # A cópia da Steam não é sobrescrita com o histórico emendado.
    assert len(scan_engine._ler_pagina_guardada(nome)[1]["price_history"]) == 40
    assert scan_engine.scan_item("Não existe", fonte="skinstrack") is None


def test_run_full_scan_skinstrack_sem_pausa(dados, monkeypatch):
    nome, _ = _preparar_cenario(dados, monkeypatch)
    fs.preparar(AGORA)

    def sem_dormir(_s):
        raise AssertionError("não precisa esperar entre itens")
    monkeypatch.setattr(scan_engine.time, "sleep", sem_dormir)
    falhas = []
    out = scan_engine.run_full_scan({"Rifles": [nome, "Faca rara"]},
                                    fonte="skinstrack", falhas=falhas)
    assert [r["name"] for r in out] == [nome]
    assert falhas == ["Faca rara"]


def test_comparar_mostra_antes_e_agora_sem_gravar(dados, monkeypatch):
    nome, _ = _preparar_cenario(dados, monkeypatch)
    antes = scan_store.load_last_scan()
    gravou = []
    monkeypatch.setattr(signals, "record_item_price", lambda *a, **k: gravou.append(a))
    saida = io.StringIO()
    resumo = fs.comparar(saida=saida)
    assert resumo["itens_com_dado"] == 41 and resumo["cambio"] == pytest.approx(5.0)
    assert len(resumo["top20_agora"]) == 20 and resumo["dif_nota"]["mediana"] is not None
    assert resumo["preco_novo_sobre_antigo"]["mediana"] == pytest.approx(1.0)
    assert gravou == []
    assert scan_store.load_last_scan() == antes
    assert json.loads(saida.getvalue())["itens_antes"] == 41
    assert (dados / "skinstrack" / "comparacao.json").exists()


def test_comparar_sem_dado(dados, monkeypatch):
    _rede(monkeypatch, _Resp(500, {}))
    saida = io.StringIO()
    assert fs.comparar(saida=saida) == {}
    assert "Sem dado" in saida.getvalue()


def test_ligado_pela_variavel(monkeypatch):
    monkeypatch.delenv("LODOUT_FONTE_PRECOS", raising=False)
    assert fs.ligado() is False
    monkeypatch.setenv("LODOUT_FONTE_PRECOS", "Skinstrack")
    assert fs.ligado() is True


# ── worker no modo Skinstrack ────────────────────────────────────────

def test_worker_fonte_skinstrack_quando_ligado(monkeypatch):
    from lodout.public_site import worker
    monkeypatch.setenv("LODOUT_FONTE_PRECOS", "skinstrack")
    assert worker._fonte_do_ciclo([]) == ("skinstrack", None)


def test_worker_sem_dado_do_skinstrack_nao_roda_o_ciclo(monkeypatch):
    from lodout.public_site import worker
    monkeypatch.setenv("LODOUT_FONTE_PRECOS", "skinstrack")
    monkeypatch.setattr(worker.fonte_skinstrack, "preparar", lambda: None)

    def nao_roda(*a, **k):
        raise AssertionError("não devia escanear")
    monkeypatch.setattr(worker.scan_engine, "run_full_scan", nao_roda)
    monkeypatch.setattr(worker.scan_store, "save_last_scan", nao_roda)
    assert worker.run_once({"Facas": ["A"]}) == []


def test_worker_skinstrack_roda_sem_throttle_nem_sem_anuncio(monkeypatch, tmp_path):
    from lodout.public_site import worker
    monkeypatch.setenv("LODOUT_FONTE_PRECOS", "skinstrack")
    monkeypatch.setattr(worker.fonte_skinstrack, "preparar", lambda: {"ok": 1})
    recebido = {}

    def falso(categories, relatorio=None, **kw):
        recebido.update(kw)
        relatorio["sem_preco"] = ["B"]
        return [{"name": "A", "score": 70}]
    monkeypatch.setattr(worker.scan_engine, "run_full_scan", falso)
    monkeypatch.setattr(worker.scan_store, "save_last_scan", lambda *a, **k: None)
    monkeypatch.setattr(worker.scan_store, "registrar_ciclo", lambda *a, **k: None)
    monkeypatch.setattr(worker.ranking, "save_snapshot", lambda *a, **k: None)
    monkeypatch.setattr(worker, "_caminho_sem_anuncio", lambda: tmp_path / "sem.json")
    worker.run_once({"Facas": ["A", "B"]})
    assert recebido["fonte"] == "skinstrack"
    assert recebido["tinham_historico"] is None
    assert json.loads((tmp_path / "sem.json").read_text()) == {}


def test_worker_skinstrack_sem_rodada_rapida(monkeypatch):
    from lodout.public_site import worker
    monkeypatch.setenv("LODOUT_FONTE_PRECOS", "skinstrack")
    monkeypatch.setenv("LODOUT_TOP_RAPIDO_HORAS", "2")
    monkeypatch.setattr(worker.time, "sleep", lambda s: None)
    chamou = []
    monkeypatch.setattr(worker, "rodada_top", lambda: chamou.append(1))
    worker._dormir_com_rodadas_top(6 * 3600)
    assert chamou == []


@pytest.mark.filterwarnings("ignore::RuntimeWarning")
def test_rodar_como_modulo_usa_a_copia_do_scan_engine(dados, monkeypatch):
    """`python -m lodout.fonte_skinstrack comparar` (30/11): o arquivo roda
    como __main__, mas o contexto tem de ficar na cópia que o scan_engine
    importa -- senão a comparação sai com 0 itens."""
    import runpy
    import sys
    _preparar_cenario(dados, monkeypatch)
    vistos = []
    monkeypatch.setattr(fs, "comparar", lambda: vistos.append(fs._CONTEXTO))
    monkeypatch.setattr(sys, "argv", ["x", "comparar"])
    runpy.run_module("lodout.fonte_skinstrack", run_name="__main__")
    assert vistos == [fs._CONTEXTO]


def test_principal_estado_e_uso(dados, capsys):
    fs._gravar_estado({"cambio_base": 5.5, "ajustes": {"A": 1.0}})
    fs._principal(["estado"])
    saida = capsys.readouterr().out
    assert "5.5" in saida and "ajustes" not in saida
    fs._principal([])
    assert "uso:" in capsys.readouterr().out


# ── ligar no ar (30/11): encomenda, itens fora da fonte, avisos ─────

def test_calibrar_encomenda_mede_a_razao():
    itens = {f"I{i}": {"usd": 2.0, "encomenda_usd": 1.0} for i in range(20)}
    scan = {"results": [{"name": f"I{i}", "price": 10.0, "encomenda": {"maior": 5.25}}
                        for i in range(20)]}
    assert fs.calibrar_encomenda(itens, scan, 5.0) == {"pares": 20, "fator": 1.05}
    assert fs.calibrar_encomenda(itens, {"results": scan["results"][:3]}, 5.0)["fator"] is None
    longe = {"results": [{**r, "encomenda": {"maior": 50.0}} for r in scan["results"]]}
    assert fs.calibrar_encomenda(itens, longe, 5.0)["fator"] == fs._ENCOMENDA_FAIXA[1]


def test_preparar_aplica_o_fator_da_encomenda(dados, monkeypatch):
    nome, _ = _preparar_cenario(dados, monkeypatch)
    scan = scan_store.load_last_scan()
    for r in scan["results"]:
        r["encomenda"] = {"maior": 9.975}
    scan_store.save_last_scan("Todas", scan["results"], now=scan["ts"])
    _rede(monkeypatch, _Resp(200, _resposta(
        [_item(nome, 2.0, bo=1.9, count=50)] + [])))
    # Enchimentos sem encomenda: só o item conta, abaixo do mínimo de pares.
    fs.preparar(AGORA)
    assert fs._ler_estado()["fator_encomenda"] == 1.0
    estado = fs._ler_estado()
    estado.pop("fator_encomenda")
    fs._gravar_estado(estado)
    monkeypatch.setattr(fs, "_ENCOMENDA_MIN_PARES", 1)
    fs.preparar(AGORA)
    assert fs._ler_estado()["fator_encomenda"] == 1.05
    page, _ = fs.pagina_e_overview(nome)
    assert page["order_book"]["best_bid"] == pytest.approx(9.98, abs=0.01)


def test_worker_mantem_item_fora_da_fonte_por_30_dias():
    from lodout.public_site import worker
    agora = AGORA
    anterior = {"ts": agora - 4 * DIA, "results": [
        {"name": "Cápsula", "score": 70, "coletado_em": agora - 4 * DIA},
        {"name": "Faltou hoje", "score": 60, "fonte": "skinstrack",
         "coletado_em": agora - 3 * DIA},
        {"name": "Velha demais", "score": 60, "coletado_em": agora - 31 * DIA}]}
    alvos = {"Cápsula", "Faltou hoje", "Velha demais"}
    sem = worker._manter_do_ciclo_anterior([], anterior, alvos, agora=agora)
    assert sem == []
    com = worker._manter_do_ciclo_anterior([], anterior, alvos, agora=agora,
                                           fora_da_fonte=True)
    assert [(r["name"], r.get("fora_da_fonte")) for r in com] == [("Cápsula", True)]


def test_worker_top20_sem_itens_fora_da_fonte(monkeypatch, tmp_path):
    from lodout.public_site import worker
    monkeypatch.setenv("LODOUT_FONTE_PRECOS", "skinstrack")
    monkeypatch.setattr(worker.fonte_skinstrack, "preparar", lambda: {"ok": 1})
    anterior = {"ts": time.time() - 3600, "results": [
        {"name": "Cápsula", "score": 99, "coletado_em": time.time() - 3600}]}
    monkeypatch.setattr(worker.scan_store, "load_last_scan", lambda: anterior)
    monkeypatch.setattr(worker.scan_engine, "run_full_scan",
                        lambda categories, **kw: [{"name": "A", "score": 50,
                                                   "fonte": "skinstrack"}])
    gravado = {}
    monkeypatch.setattr(worker.scan_store, "save_last_scan",
                        lambda cat, res: gravado.update(res=res))
    monkeypatch.setattr(worker.scan_store, "registrar_ciclo", lambda *a, **k: None)
    monkeypatch.setattr(worker.ranking, "save_snapshot",
                        lambda res: gravado.update(top=res))
    monkeypatch.setattr(worker.notas_historico, "gravar_snapshot",
                        lambda snap: gravado.update(hist=snap))
    monkeypatch.setattr(worker, "_caminho_sem_anuncio", lambda: tmp_path / "s.json")
    worker.run_once({"Caixas": ["A", "Cápsula"]})
    assert [r["name"] for r in gravado["res"]] == ["A", "Cápsula"]
    assert gravado["res"][1]["fora_da_fonte"] is True
    assert [r["name"] for r in gravado["top"]] == ["A"]
    assert [r["name"] for r in gravado["hist"]["items"]] == ["A"]


def test_worker_ciclo_na_hora_quando_liga_o_skinstrack(monkeypatch):
    from lodout.public_site import worker
    agora = AGORA
    monkeypatch.setattr(worker.scan_store, "load_last_scan",
                        lambda: {"ts": agora - 3 * DIA, "results": []})
    monkeypatch.delenv("LODOUT_FONTE_PRECOS", raising=False)
    assert worker._scan_velho_com_skinstrack(24, now=agora) is False
    monkeypatch.setenv("LODOUT_FONTE_PRECOS", "skinstrack")
    assert worker._scan_velho_com_skinstrack(24, now=agora) is True
    monkeypatch.setattr(worker.scan_store, "load_last_scan",
                        lambda: {"ts": agora - 3600, "results": []})
    assert worker._scan_velho_com_skinstrack(24, now=agora) is False
    monkeypatch.setattr(worker.scan_store, "load_last_scan", lambda: None)
    assert worker._scan_velho_com_skinstrack(24, now=agora) is True


# ── histórico do mercado inteiro e catálogo (pedido de 30/11) ───────

def test_historico_migra_o_json_do_primeiro_dia(dados):
    fs._gravar_gz(fs._arq_historico_gz(), {"A": [[int(AGORA), 10.0, 9.0, 3]]})
    assert fs.serie("A") == [[int(AGORA), 10.0, 9.0, 3]]
    assert not fs._arq_historico_gz().exists()
    assert (dados / "skinstrack" / "historico.json.gz.importado").exists()


def test_historico_apaga_o_que_passou_do_limite(dados):
    item = {"A": {"usd": 1.0, "atualizado": None}}
    fs.atualizar_historico(item, 5.0, AGORA - (fs._HIST_DIAS + 2) * DIA)
    fs.atualizar_historico(item, 5.0, AGORA)
    assert len(fs.serie("A")) == 1
    assert fs.dias_por_item(1) == {"A": 1} and fs.dias_por_item(2) == {}
    assert fs.serie("Não existe") == []


def test_sem_banco_de_historico(dados):
    assert fs.serie("A") == [] and fs.dias_por_item() == {}


def test_atualizar_catalogo_so_itens_que_ja_existem_e_uma_vez(dados):
    from lodout.public_site import catalogo
    conn = catalogo.conectar()
    catalogo.gravar(conn, "Rifles", [{"hash_name": "AK-47 | Teste (Field-Tested)",
                                      "price": 9.0, "listings": 4}], agora=AGORA - DIA)
    conn.close()
    itens = {"AK-47 | Teste (Field-Tested)": {"usd": 2.5, "anuncios": 40},
             "Novo Item": {"usd": 1.0, "anuncios": 1}}
    assert fs.atualizar_catalogo(itens, AGORA) == 1
    linha = catalogo.item("AK-47 | Teste (Field-Tested)")
    assert linha["a_venda"] == 40 and linha["atualizado_em"] == AGORA
    assert catalogo._precos_usd(["AK-47 | Teste (Field-Tested)"]) == {
        "AK-47 | Teste (Field-Tested)": 2.5}
    assert fs.atualizar_catalogo(itens, AGORA) == 0
    assert fs._ler_estado()["catalogo_itens"] == 1


def test_catalogo_guarda_a_hora_de_cada_preco(dados):
    """30/11: a página do item do catálogo dizia "coletado há 52 min" com o
    preço da fonte de horas antes. Cada item guarda a hora do próprio dado."""
    from lodout.public_site import catalogo
    conn = catalogo.conectar()
    catalogo.gravar(conn, "Rifles", [{"hash_name": "A", "price": 9.0, "listings": 4},
                                     {"hash_name": "B", "price": 9.0, "listings": 4}],
                    agora=AGORA - DIA)
    conn.close()
    # Estado da 1ª versão (só `catalogo_ts`): refaz com a hora de cada item.
    fs._gravar_estado({"catalogo_ts": AGORA})
    fs.atualizar_catalogo({"A": {"usd": 2.0, "anuncios": 1, "atualizado": AGORA - 6 * 3600},
                           "B": {"usd": 2.0, "anuncios": 1, "atualizado": None}}, AGORA)
    assert catalogo.item("A")["atualizado_em"] == AGORA - 6 * 3600
    assert catalogo.item("B")["atualizado_em"] == AGORA


def test_itens_novos_so_com_30_dias(dados, monkeypatch):
    from lodout.public_site import itens_extras
    monkeypatch.setattr(itens_extras, "_candidatos", lambda ja, limite: [
        ("Pronto", "Rifles"), ("Recente", "Rifles"), ("Outro Pronto", "Pistolas")])
    for d in range(fs._DIAS_PARA_NOTA):
        fs.atualizar_historico({"Pronto": {"usd": 1.0}, "Outro Pronto": {"usd": 2.0}},
                               5.0, AGORA - d * DIA)
    fs.atualizar_historico({"Recente": {"usd": 1.0}}, 5.0, AGORA)
    assert fs.alvos_com_historico(set()) == {"Rifles": ["Pronto"], "Pistolas": ["Outro Pronto"]}
    monkeypatch.setenv("LODOUT_SKINSTRACK_NOVOS", "1")
    assert fs.alvos_com_historico(set()) == {"Rifles": ["Pronto"]}
    monkeypatch.setenv("LODOUT_SKINSTRACK_NOVOS", "0")
    assert fs.alvos_com_historico(set()) == {}
    monkeypatch.setenv("LODOUT_SKINSTRACK_NOVOS", "x")
    assert fs.quantidade_novos() == fs._NOVOS_PADRAO


def test_item_novo_sem_copia_da_steam_usa_so_o_historico_daqui(dados, monkeypatch):
    nome, _ = _preparar_cenario(dados, monkeypatch)
    fs.preparar(AGORA)
    for d in range(1, 12):
        fs.atualizar_historico({"Enchimento 3": {"usd": 1.0 + d / 100}}, 5.0, AGORA - d * DIA)
    page, overview = fs.pagina_e_overview("Enchimento 3")
    assert len(page["price_history"]) == 12 and page["meta"] == {}
    r = scan_engine.scan_item("Enchimento 3", fonte="skinstrack")
    assert r["price"] == overview["lowest"] and r["fonte"] == "skinstrack"


def test_worker_skinstrack_atualiza_catalogo_e_soma_itens_novos(monkeypatch, tmp_path):
    from lodout.public_site import worker
    monkeypatch.setenv("LODOUT_FONTE_PRECOS", "skinstrack")
    monkeypatch.setattr(worker.fonte_skinstrack, "preparar",
                        lambda: {"itens": {"X": {"usd": 1}}, "ts": 5.0})
    catalogo_chamado = []
    monkeypatch.setattr(worker.fonte_skinstrack, "atualizar_catalogo",
                        lambda itens, ts: catalogo_chamado.append(ts))
    monkeypatch.setattr(worker.fonte_skinstrack, "alvos_com_historico",
                        lambda ja: {"Rifles": ["Novo"]})
    recebido = {}

    def falso(categories, **kw):
        recebido["cats"] = categories
        return [{"name": "A", "score": 70, "fonte": "skinstrack"}]
    monkeypatch.setattr(worker.scan_engine, "run_full_scan", falso)
    for alvo in ("save_last_scan", "registrar_ciclo"):
        monkeypatch.setattr(worker.scan_store, alvo, lambda *a, **k: None)
    monkeypatch.setattr(worker.ranking, "save_snapshot", lambda *a, **k: None)
    monkeypatch.setattr(worker, "_caminho_sem_anuncio", lambda: tmp_path / "s.json")
    worker.run_once({"Rifles": ["A"]})
    assert catalogo_chamado == [5.0]
    assert recebido["cats"]["Rifles"] == ["A", "Novo"]


def test_worker_skinstrack_falha_do_catalogo_nao_para_o_ciclo(monkeypatch, tmp_path):
    from lodout.public_site import worker
    monkeypatch.setenv("LODOUT_FONTE_PRECOS", "skinstrack")
    monkeypatch.setattr(worker.fonte_skinstrack, "preparar", lambda: {"itens": {}, "ts": 1.0})

    def quebra(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(worker.fonte_skinstrack, "atualizar_catalogo", quebra)
    monkeypatch.setattr(worker.fonte_skinstrack, "alvos_com_historico", quebra)
    monkeypatch.setattr(worker.scan_engine, "run_full_scan",
                        lambda categories, **kw: [{"name": "A", "score": 70}])
    for alvo in ("save_last_scan", "registrar_ciclo"):
        monkeypatch.setattr(worker.scan_store, alvo, lambda *a, **k: None)
    monkeypatch.setattr(worker.ranking, "save_snapshot", lambda *a, **k: None)
    monkeypatch.setattr(worker, "_caminho_sem_anuncio", lambda: tmp_path / "s.json")
    assert worker.run_once({"Rifles": ["A"]}) == [{"name": "A", "score": 70}]


def test_worker_ao_subir_usa_o_download_guardado(monkeypatch):
    from lodout.public_site import worker
    chamadas = []
    monkeypatch.setattr(worker.fonte_skinstrack, "preparar",
                        lambda baixar_se_preciso=True: chamadas.append(baixar_se_preciso)
                        or {"itens": {}, "ts": 7.0})
    monkeypatch.setattr(worker.fonte_skinstrack, "atualizar_catalogo",
                        lambda itens, ts: chamadas.append(ts))
    monkeypatch.delenv("LODOUT_FONTE_PRECOS", raising=False)
    worker._skinstrack_ao_subir()
    assert chamadas == []
    monkeypatch.setenv("LODOUT_FONTE_PRECOS", "skinstrack")
    worker._skinstrack_ao_subir()
    assert chamadas == [False, 7.0]

    def quebra(**k):
        raise RuntimeError("x")
    monkeypatch.setattr(worker.fonte_skinstrack, "preparar", quebra)
    worker._skinstrack_ao_subir()  # só avisa no log


def test_baixar_recusa_com_estado_sem_permissao(dados, monkeypatch):
    """30/11: estado.json do root ficou ilegível para o worker, que leu {}
    e zerou a contagem do mês. Arquivo existe e não dá para ler: não baixa."""
    fs._gravar_estado({"chamadas": {fs._mes(AGORA): 3}})
    chamadas = []
    _rede(monkeypatch, _Resp(200, _resposta()), chamadas=chamadas)
    monkeypatch.setattr(fs.os, "access", lambda p, modo: False)
    assert fs.baixar(AGORA) == {"ok": False, "erro": "estado sem permissão"}
    assert chamadas == []
