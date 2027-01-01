"""Segunda fonte da reserva por item (29/12), DESLIGADA: lodout/fonte_steamdata.py."""
import contextlib
import json
import time

import httpx
import pytest

from lodout import _paths, fonte_csmarket as fc, fonte_steamdata as fd, scan_engine, scan_store
from lodout.public_site import reserva, server, worker

DIA = 86400


@pytest.fixture(autouse=True)
def dados(tmp_path, monkeypatch):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(scan_store, "_DEFAULT_PATH", tmp_path / "scanner_last.json")
    monkeypatch.setattr(scan_store, "_HISTORICO_PATH", tmp_path / "scan_historico.json")
    fc._CONTEXTO.clear()
    yield tmp_path
    fc._CONTEXTO.clear()
    reserva.limpar_cache()  # o estado da coleta daqui não vaza para outro teste


@pytest.fixture
def ligada(monkeypatch):
    monkeypatch.setenv("LODOUT_RESERVA_STEAMDATA", "1")
    monkeypatch.setenv("LODOUT_STEAMDATA_KEY", "sdk_segredo")
    monkeypatch.setenv("LODOUT_RESERVA_POR_ITEM", "1")


def _obj(nome, agora, horas=1, latest=300, buyorder=280, sold=12):
    iso = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(agora - horas * 3600))
    return {"marketHashName": nome, "prices": {"latest": latest, "buyorder": buyorder},
            "sold24h": sold, "priceUpdatedAt": iso}


def _rede(monkeypatch, objetos, status=200, corpo=None):
    pedidos = []
    dados = corpo if corpo is not None else json.dumps(
        {"currency": "USD", "count": len(objetos), "data": objetos}, ensure_ascii=False).encode()

    class Resp:
        status_code = status

        def iter_bytes(self, n):
            for i in range(0, len(dados), 7):  # corta no meio de letras e objetos
                yield dados[i:i + 7]

    @contextlib.contextmanager
    def falso(url, **kw):
        pedidos.append((url, kw))
        yield Resp()
    monkeypatch.setattr(fd, "_stream", falso)
    return pedidos


def _lst(ts, **kw):
    return {"disponivel": True, "ask": 3.1, "bid": 2.9, "anuncios": 55, "encomendas": 400,
            "vendas_24h": 9, "mediana": 3.0, "ts": ts, "busca_ts": ts, **kw}


def test_desligada_por_padrao_nao_toca_na_rede(monkeypatch):
    monkeypatch.delenv("LODOUT_RESERVA_STEAMDATA", raising=False)
    monkeypatch.setenv("LODOUT_STEAMDATA_KEY", "x")
    pedidos = _rede(monkeypatch, [])
    assert not fd.ligado() and fd.precos(["A"]) == {} and not pedidos
    monkeypatch.setenv("LODOUT_RESERVA_STEAMDATA", "1")
    monkeypatch.setenv("LODOUT_STEAMDATA_KEY", "")
    assert not fd.ligado()


def test_le_so_o_pedido_e_so_o_dado_do_dia(ligada, monkeypatch, dados):
    agora = time.time()
    pedidos = _rede(monkeypatch, [
        _obj("★ Faca | Ção", agora), _obj("Velho", agora, horas=30), _obj("Outro", agora),
        _obj("Cruzado", agora, latest=100, buyorder=120), _obj("Sem", agora, latest=None)])
    r = fd.precos(["★ Faca | Ção", "Velho", "Cruzado", "Sem"], agora)
    assert set(r) == {"★ Faca | Ção"}
    assert r["★ Faca | Ção"]["ask"] == 3.0 and r["★ Faca | Ção"]["vendas_24h"] == 12
    # Os termos proíbem guardar e redistribuir a base: só o que foi pedido.
    assert "Outro" not in (dados / "steamdata" / "precos.json").read_text(encoding="utf-8")
    assert "sdk_segredo" not in "".join(p.read_text() for p in (dados / "steamdata").iterdir())
    assert "sdk_segredo" not in pedidos[0][0]
    fd.precos(["★ Faca | Ção"], agora + 3600)  # nova tentativa do ciclo: não gasta
    assert len(pedidos) == 1


@pytest.mark.parametrize("kw", [{"status": 429}, {"corpo": b'{"data": [{"marketHashName": "A"'},
                                {"corpo": b"<html>" * 3000}, {"corpo": b'{"data": []}'}])
def test_falha_conta_a_consulta_e_espera(ligada, monkeypatch, kw):
    agora = 1798575364.0
    pedidos = _rede(monkeypatch, [], **kw)
    assert fd.precos(["A"], agora) == {} and fd.precos(["A"], agora + 3600) == {}
    assert len(pedidos) == 1 and fd.painel(agora)["chamadas_no_mes"] == 1
    assert fd.painel(agora)["motivo"]
    fd.precos(["A"], agora + 7 * 3600)
    assert len(pedidos) == 2


def test_erro_de_rede_nao_derruba_nem_vaza(ligada, monkeypatch, caplog):
    def cai(url, **kw):
        raise httpx.ConnectError("sdk_segredo")
    monkeypatch.setattr(fd, "_stream", cai)
    assert fd.precos(["A"]) == {} and "sdk_segredo" not in caplog.text


def test_teto_do_mes_e_virada(ligada, monkeypatch):
    agora = 1798575364.0  # 29/12/2026
    pedidos = _rede(monkeypatch, [_obj("A", agora)])
    fd._gravar(fd._arq_estado(), {"mes": "2026-12", "chamadas": fd.LIMITE_MES})
    assert fd.precos(["A"], agora) == {} and not pedidos
    fd.precos(["A"], agora + 5 * DIA)
    assert len(pedidos) == 1 and fd.painel(agora + 5 * DIA)["chamadas_no_mes"] == 1


def _seg(ts, **kw):
    return {"ask": 3.0, "bid": 2.8, "vendas_24h": 12, "ts": ts, **kw}


def test_completa_com_a_venda_do_dia_e_a_fila_guardada():
    agora = time.time()
    fc.gravar_livro_do_dia({n: _lst(agora - DIA) for n in ("Ela", "Salto", "SemSk")}, agora - DIA)
    fresca = _lst(agora)
    fc._CONTEXTO.update(ts=agora, cambio=5.0, listagens={"Fresco": fresca})
    sk = {"ts": agora, "cambio": 6.0, "itens": {n: {"usd": 2.5, "anuncios": 77, "atualizado": agora}
                                               for n in ("Ela", "Salto", "SemFila")}}
    segunda = {"Ela": _seg(agora), "SemSk": _seg(agora, vendas_24h=0), "Fresco": _seg(agora),
               "SemFila": _seg(agora), "Salto": _seg(agora, ask=31.0, bid=30.0)}
    assert fc.completar_com_reserva(sk, list(segunda), agora, segunda=segunda) == 3
    lst = fc._CONTEXTO["listagens"]
    assert lst["Fresco"] == fresca and "SemFila" not in lst
    assert (lst["Ela"]["vendas_24h"], lst["Ela"]["encomendas"], lst["Ela"]["anuncios"]) == (12, 400, 77)
    # Fora da fonte do catálogo (cápsula, faca rara): anúncios do livro.
    assert lst["SemSk"]["anuncios"] == 55 and lst["SemSk"]["vendas_24h"] == 0
    # Preço 10x fora do guardado: vale a fonte do catálogo.
    assert lst["Salto"]["ask"] == 2.5 * 6 / 5 and "vendas_do_dia" not in lst["Salto"]
    r = scan_engine.scan_item("Ela", category="Rifles", fonte="csmarket")
    assert r["price"] == 15.0 and r["volume"] == 12 and r["vendas_do_dia"] and r["fila_guardada_ts"]
    assert not {"vendas_do_dia", "fila_guardada_ts"} & set(server._item_para_api(r))
    assert "vendas_do_dia" not in scan_engine.scan_item("Salto", category="Rifles", fonte="csmarket")


def test_sem_a_fonte_do_catalogo_usa_a_ptax_guardada():
    agora = time.time()
    fc.gravar_livro_do_dia({"A": _lst(agora - DIA)}, agora - DIA)
    assert fc.completar_com_reserva({}, ["A"], agora, segunda={"A": _seg(agora)}) == 0  # sem câmbio
    fc._gravar_json(fc._arq_estado(), {"cambio_ultimo": 5.5})
    assert fc.completar_com_reserva({}, ["A"], agora, segunda={"A": _seg(agora)}) == 1
    assert fc.pagina_e_overview("A")[1]["lowest"] == 16.5


def test_fila_velha_demais_nao_e_inventada():
    """01/01/2027: a contagem vale 21 dias (antes, 3); depois disso, nada."""
    agora = time.time()
    fc.gravar_livro_do_dia({"A": _lst(agora - 22 * DIA)}, agora - 22 * DIA)
    fc._CONTEXTO.update(ts=agora, cambio=5.0, listagens={})
    assert fc.completar_com_reserva({}, ["A"], agora, segunda={"A": _seg(agora)}) == 0


@pytest.mark.parametrize("frescos,gasta", [(20, False), (19, False), (17, True), (0, True)])
def test_worker_so_consulta_quando_falta_bastante(ligada, monkeypatch, frescos, gasta):
    agora = time.time()
    pedidos = []
    monkeypatch.setattr(fd, "precos", lambda nomes: pedidos.append(1) or {"X": 1})
    ordem = [f"I{i}" for i in range(20)]
    ctx = {"listagens": {n: _lst(agora) for n in ordem[:frescos]}}
    assert worker._segunda_fonte(ctx, ordem) == ({"X": 1} if gasta else {})
    assert len(pedidos) == int(gasta)
    monkeypatch.setenv("LODOUT_RESERVA_STEAMDATA", "0")
    assert worker._segunda_fonte(None, ordem) == {} and len(pedidos) == int(gasta)


def test_o_nome_da_fonte_nao_sai_no_publico():
    assert "steam" not in json.dumps(server._sem_nome_de_fonte(
        {"motivo": "falha (Steam Data API)"})).lower()


# ── Número de encomendas (30/12) ─────────────────────────────────────


def _iso(ts):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(ts))


def _plano(monkeypatch, agora, cota=10**6):
    """Falso do `_pedir`; `cota` = consultas por item até o 429."""
    vezes = []

    def pedir(caminho, params):
        vezes.append(caminho)
        if len(vezes) > cota:
            return 429, {}
        return 200, {"priceUpdatedAt": _iso(agora - 600),
                     "volume": {"sold24h": 5, "offerVolume": 77, "buyorderVolume": 2000}}
    monkeypatch.setattr(fd, "_pedir", pedir)
    monkeypatch.setattr(fd.time, "sleep", lambda s: None)
    return vezes


def test_encomendas_e_anuncios_item_a_item(ligada, monkeypatch):
    agora, nomes = time.time(), [f"★ I{i} | B" for i in range(4)]
    _rede(monkeypatch, [_obj(n, agora) for n in nomes])
    vezes = _plano(monkeypatch, agora)
    r = fd.precos(nomes + ["Fora"], agora)
    assert [(r[n]["encomendas"], r[n]["anuncios"]) for n in nomes] == [(2000, 77)] * 4
    assert vezes[0] == "/items/%E2%98%85%20I0%20%7C%20B" and len(vezes) == 4
    fd.precos(nomes, agora + 3600)  # nova tentativa do ciclo: usa o guardado
    assert len(vezes) == 4


def test_gratis_para_na_cota_e_herda_a_contagem_anterior(ligada, monkeypatch):
    agora, nomes = time.time(), ["A", "B", "C", "D", "E"]
    _rede(monkeypatch, [_obj(n, agora) for n in nomes])
    fd._gravar(fd._arq_precos(), {"ts": agora - DIA, "itens": {
        "D": {"encomendas": 700, "encomendas_ts": agora - DIA},
        "E": {"encomendas": 700, "encomendas_ts": agora - 22 * DIA}}})
    vezes = _plano(monkeypatch, agora, cota=2)
    r = fd.precos(nomes, agora)
    assert len(vezes) == 3 and set(r) == set(nomes)
    assert r["A"]["encomendas"] == 2000 and "encomendas" not in r["C"]
    assert (r["D"]["encomendas"], r["D"]["encomendas_ts"]) == (700, agora - DIA)
    assert "encomendas" not in r["E"] and "HTTP 429" in fd.painel(agora)["encomendas"]


def test_falha_das_encomendas_nao_perde_o_preco(ligada, monkeypatch):
    agora = time.time()
    _rede(monkeypatch, [_obj("A", agora)])
    vezes = []
    monkeypatch.setattr(fd, "_pedir", lambda *a, **k: vezes.append(a) or (503, {}))
    monkeypatch.setattr(fd.time, "sleep", lambda s: None)
    assert fd.precos(["A"], agora)["A"]["ask"] == 3.0 and len(vezes) == 1

    def quebra(nomes):
        raise KeyError("x")
    monkeypatch.setattr(fd, "_encomendas", quebra)
    fd._arq_precos().unlink(), fd._arq_estado().unlink()
    assert fd.precos(["A"], agora)["A"]["ask"] == 3.0


def test_pedir_nao_vaza_a_chave(ligada, monkeypatch, caplog):
    def cai(*a, **kw):
        raise httpx.ConnectError("sdk_segredo")
    monkeypatch.setattr(fd.httpx, "get", cai)
    assert fd._pedir("/x", {}) == (0, {}) and "sdk_segredo" not in caplog.text


def test_quatro_dados_de_hoje_nao_levam_aviso_de_fila_guardada():
    agora = time.time()
    fc.gravar_livro_do_dia({"A": _lst(agora - DIA), "B": _lst(agora - DIA)}, agora - DIA)
    fc._CONTEXTO.update(ts=agora, cambio=5.0, listagens={})
    segunda = {"A": _seg(agora, encomendas=900, encomendas_ts=agora - 600),
               "B": _seg(agora, encomendas=900, encomendas_ts=agora - 2 * DIA)}
    assert fc.completar_com_reserva({}, ["A", "B"], agora, segunda=segunda) == 2
    a, b = (scan_engine.scan_item(n, category="Rifles", fonte="csmarket") for n in "AB")
    assert fc._CONTEXTO["listagens"]["A"]["encomendas"] == 900 and "fila_guardada_ts" not in a
    # A contagem mais nova vale: a do livro, de ontem, contra a de 2 dias daqui.
    assert fc._CONTEXTO["listagens"]["B"]["encomendas"] == 400 and b["fila_guardada_ts"]


def test_parada_longa_usa_a_contagem_de_hoje_e_confere_o_preco():
    agora = time.time()
    velha = {n: _lst(agora - 5 * DIA) for n in ("A", "Salto")} | {"Antiga": _lst(agora - 40 * DIA)}
    fc._gravar_json(fc._arq_listagens(), velha)
    fc._CONTEXTO.update(ts=agora, cambio=5.0, listagens={})
    hoje = {"encomendas": 900, "encomendas_ts": agora - 600}
    segunda = {"A": _seg(agora, **hoje), "Antiga": _seg(agora, **hoje), "Nunca": _seg(agora, **hoje),
               "Salto": _seg(agora, ask=31.0, bid=30.0, **hoje)}
    assert fc.completar_com_reserva({}, list(segunda), agora, segunda=segunda) == 1
    a = fc._CONTEXTO["listagens"]["A"]
    assert a["encomendas"] == 900 and a["anuncios"] is None  # da última listagem só vale o preço, para conferir


# ── Fonte principal (01/01/2027) ─────────────────────────────────────


def _inteiro(agora, **kw):
    return _seg(agora, **{"encomendas": 900, "encomendas_ts": agora - 600, "anuncios": 70,
                          "mediana": 3.3, **kw})


@pytest.mark.parametrize("principal,contagem_de_hoje,esperado", [
    (True, True, "ok"), (False, True, "parcial"), (True, False, "ok")])
def test_coleta_com_os_quatro_dados_do_dia_e_completa(
        ligada, monkeypatch, principal, contagem_de_hoje, esperado):
    """01/01/2027 (pedido do usuário: sem conserto todo dia): preço do dia e tudo o que
    a nota usa. A contagem guardada de até 21 dias conta; sem nenhuma, não."""
    agora = time.time()
    monkeypatch.setenv("LODOUT_STEAMDATA_PRINCIPAL", "1" if principal else "0")
    fc.gravar_livro_do_dia({n: _lst(agora - DIA) for n in "AB"}, agora - DIA)

    def preparar(nomes, *a, **k):
        fc._CONTEXTO.update(ts=agora, cambio=5.0, listagens={})
        return dict(fc._CONTEXTO)
    velha = {} if contagem_de_hoje else {"encomendas": None, "encomendas_ts": None}
    monkeypatch.setattr(worker, "_fonte_do_ciclo", lambda h: ("csmarket", None))
    monkeypatch.setattr(worker.fonte_skinstrack, "_chave", lambda: "")
    monkeypatch.setattr(fc, "preparar", preparar)
    monkeypatch.setattr(fd, "precos", lambda nomes: {n: _inteiro(agora, **velha) for n in nomes})
    for nada in ("_cotacoes", "_catalogo_csgotrader", "_verificar_arquivos_do_jogo"):
        monkeypatch.setattr(worker, nada, lambda *a: None)
    monkeypatch.setattr(worker, "_precos_lojas", lambda o: None)
    monkeypatch.setattr(worker.ranking, "save_snapshot", lambda res: None)
    monkeypatch.setattr(worker.notas_historico, "gravar_snapshot", lambda snap: None)
    monkeypatch.setattr(worker.expansao_skinstrack, "avaliar_expansao", lambda ja: [])
    monkeypatch.setattr(worker, "_com_containers_novos", lambda c: c)
    monkeypatch.setattr(worker.steam_news, "atualizar_noticias", lambda: "")
    monkeypatch.setattr(worker.scan_engine, "run_full_scan", lambda c, **k: [
        {"name": n, "score": 70, "fonte": k["fonte"]} for n in "AB"])
    worker.run_once({"Rifles": ["A", "B"]})
    ciclo = scan_store.load_historico_ciclos()[-1]
    assert scan_store.resultado_do_ciclo(ciclo) == esperado
    contas = scan_store.contas_do_ciclo(ciclo)
    completa = esperado == "ok"
    assert (contas["novos"], contas["completados"]) == ((2, 0) if completa else (0, 2))
    # Ranking: só a coleta completada pela reserva sai da média.
    assert len(fc.tempos_de_reserva(por_item=True)) == (0 if completa else 1)
    hoje = {n: l for n, (ts, l) in fc._livro_guardado(agora).items() if agora - ts < 3600}
    # A contagem de ontem não vira "de hoje" por ter sido regravada no livro.
    assert set(hoje) == (set("AB") if completa and contagem_de_hoje else set())
    if completa and contagem_de_hoje:  # o preço de venda do dia entra na série do teste para a frente
        assert hoje["A"]["encomendas"] == 900
        assert fc.series_diarias("2026-01-01")["A"][-1]["price_median"] == 3.3


def test_amostra_da_sonda_ignora_o_que_veio_da_outra_fonte():
    agora = time.time()
    fc.gravar_livro_do_dia({"Dela": _lst(agora), "Outra": _lst(agora, origem="segunda", anuncios=9999)}, agora)
    assert fc._amostra_da_sonda(agora) == ["Dela"]


def test_teto_do_mes_acompanha_o_plano(ligada):
    agora = time.time()
    estado = {"mes": fd._mes(agora), "chamadas": 20}
    fd._gravar(fd._arq_estado(), {**estado, "encomendas": "276 de 276, ok"})
    assert fd.painel(agora)["teto_do_mes"] == fd.LIMITE_MES_PAGO
    fd._gravar(fd._arq_estado(), {**estado, "encomendas": "2 de 276, parou (HTTP 429)"})
    assert fd.painel(agora)["teto_do_mes"] == fd.LIMITE_MES and fd.precos(["A"], agora) == {}


@pytest.mark.parametrize("plano,cota,atualiza", [(True, 99, True), (True, 1, False), (False, 99, False)])
def test_top20_atualiza_pela_outra_fonte(ligada, monkeypatch, plano, cota, atualiza):
    agora, nomes = time.time(), ["A", "B", "C"]
    monkeypatch.setenv("LODOUT_STEAMDATA_PRINCIPAL", "1")
    monkeypatch.setenv("LODOUT_FONTE_PRECOS", "csmarket")
    monkeypatch.setenv("LODOUT_CSMARKET_KEY", "x")
    fd._gravar(fd._arq_estado(), {"encomendas": "3 de 3, ok" if plano else "2 de 3, parou (HTTP 429)"})
    fc._gravar_json(fc._arq_estado(), {"fonte_parada": {"desde": 1.0}})
    fc.gravar_livro_do_dia({n: _lst(agora - DIA) for n in nomes}, agora - DIA)
    # O dado da manhã ainda é fresco e precisa ser trocado pelo de agora.
    fc._CONTEXTO.update(ts=agora, cambio=5.0, listagens={n: _lst(agora - 6 * 3600) for n in nomes})
    vezes = []

    def pedir(caminho, params):
        vezes.append(caminho)
        if len(vezes) > cota:
            return 429, {}
        return 200, {"prices": {"latest": 400, "buyorder": 380, "median": 390},
                     "priceUpdatedAt": _iso(agora - 600),
                     "volume": {"sold24h": 5, "offerVolume": 77, "buyorderVolume": 2000}}
    monkeypatch.setattr(fd, "_pedir", pedir)
    monkeypatch.setattr(fd.time, "sleep", lambda s: None)
    monkeypatch.setattr(worker.ranking, "load_snapshots", lambda: [{"items": [{"name": n} for n in nomes]}])
    scan_store.save_last_scan("x", [{"name": n, "score": 1, "price": 15.0, "category": "Rifles"} for n in nomes])
    novos = worker.rodada_top()
    assert bool(novos) == atualiza and bool(vezes) == plano
    if atualiza:
        assert {r["price"] for r in novos} == {20.0}  # 4 dólares x 5
        assert {r["price"] for r in scan_store.load_last_scan()["results"]} == {20.0}


def test_dado_de_20_a_24_h_cede_ao_do_dia_inteiro(ligada):
    """01/01/2027: 60 de 279 itens tinham dado da principal de 20 a 24 h e a
    segunda trouxe todos completos; nenhum foi trocado e a coleta fechou parcial."""
    agora = time.time()
    velho = agora - 22 * 3600
    nomes = ["Troca", "SemVenda", "Destoa", "Novo"]
    lst = {n: _lst(velho) for n in nomes[:3]} | {"Novo": _lst(agora - 3600)}
    fc.gravar_livro_do_dia(lst, agora)
    fc._CONTEXTO.clear()
    fc._CONTEXTO.update(cambio=5.0, listagens=dict(lst))
    dia = {"encomendas": 950, "encomendas_ts": agora - 3600, "anuncios": 80}
    segunda = {n: {**_seg(agora - 3600), **dia} for n in nomes}
    segunda["SemVenda"]["vendas_24h"] = None
    segunda["Destoa"]["ask"] = 900.0
    sk = {"cambio": 5.0, "ts": agora, "itens": {n: {"usd": 3.0, "anuncios": 9} for n in nomes}}
    assert fc.completar_com_reserva(sk, nomes, agora, segunda=segunda) == 1
    novas = fc._CONTEXTO["listagens"]
    assert (novas["Troca"]["origem"], novas["Troca"]["encomendas"]) == ("segunda", 950)
    assert all(novas[n] == lst[n] for n in nomes[1:])
    fc._CONTEXTO.clear()
