"""Segunda fonte da reserva por item (29/12), DESLIGADA: lodout/fonte_steamdata.py."""
import contextlib
import json
import time

import httpx
import pytest

from lodout import _paths, fonte_csmarket as fc, fonte_steamdata as fd, scan_engine
from lodout.public_site import server, worker

DIA = 86400


@pytest.fixture(autouse=True)
def dados(tmp_path, monkeypatch):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    fc._CONTEXTO.clear()
    yield tmp_path
    fc._CONTEXTO.clear()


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


def test_fila_de_mais_de_3_dias_nao_e_inventada():
    agora = time.time()
    fc.gravar_livro_do_dia({"A": _lst(agora - 4 * DIA)}, agora - 4 * DIA)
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


def _plano(monkeypatch, agora, nome, cota=2):
    """Falso do `_pedir` nos três planos; devolve a lista de consultas."""
    vezes = []

    def pedir(metodo, caminho, **kw):
        vezes.append((metodo, caminho))
        if caminho == "/buy-orders":
            if nome != "scale":
                return 403, {}
            return 200, {"data": [
                {"marketHashName": n, "found": True, "buyOrders": [
                    {"market": "buff163", "price": 1, "demand": None},
                    {"market": "steam", "price": 280, "demand": 1000, "capturedAt": _iso(agora - 600)}]}
                for n in kw["json"]["names"]] + [{"marketHashName": "X", "found": False}]}
        if nome == "gratis" and sum(m == "GET" for m, _ in vezes) > cota:
            return 429, {}
        return 200, {"priceUpdatedAt": _iso(agora - 600),
                     "volume": {"sold24h": 5, "offerVolume": 77, "buyorderVolume": 2000}}
    monkeypatch.setattr(fd, "_pedir", pedir)
    monkeypatch.setattr(fd.time, "sleep", lambda s: None)
    return vezes


def test_encomendas_por_plano(ligada, monkeypatch):
    agora, nomes = time.time(), [f"★ I{i} | B" for i in range(4)]
    _rede(monkeypatch, [_obj(n, agora) for n in nomes])
    vezes = _plano(monkeypatch, agora, "scale")
    r = fd.precos(nomes, agora)
    assert [r[n]["encomendas"] for n in nomes] == [1000] * 4 and len(vezes) == 1
    vezes = _plano(monkeypatch, agora, "dev")
    fd._arq_precos().unlink(), fd._arq_estado().unlink()
    r = fd.precos(nomes, agora)
    assert (r[nomes[0]]["encomendas"], r[nomes[0]]["anuncios"]) == (2000, 77)
    assert len(vezes) == 5  # o lote recusado e um por item
    assert all("%E2%98%85%20I" in c for m, c in vezes if m == "GET")


def test_gratis_para_na_cota_e_herda_a_contagem_anterior(ligada, monkeypatch):
    agora, nomes = time.time(), ["A", "B", "C", "D", "E"]
    _rede(monkeypatch, [_obj(n, agora) for n in nomes])
    fd._gravar(fd._arq_precos(), {"ts": agora - DIA, "itens": {
        "D": {"encomendas": 700, "encomendas_ts": agora - DIA},
        "E": {"encomendas": 700, "encomendas_ts": agora - 4 * DIA}}})
    vezes = _plano(monkeypatch, agora, "gratis")
    r = fd.precos(nomes, agora)
    assert len(vezes) == 4 and set(r) == set(nomes)  # lote, 2 itens e o 429
    assert r["A"]["encomendas"] == 2000 and "encomendas" not in r["C"]
    assert (r["D"]["encomendas"], r["D"]["encomendas_ts"]) == (700, agora - DIA)
    assert "encomendas" not in r["E"] and "HTTP 429" in fd.painel(agora)["encomendas"]


def test_falha_das_encomendas_nao_perde_o_preco(ligada, monkeypatch):
    agora = time.time()
    _rede(monkeypatch, [_obj("A", agora)])
    vezes = []
    monkeypatch.setattr(fd, "_pedir", lambda *a, **k: vezes.append(a) or (503, {}))
    assert fd.precos(["A"], agora)["A"]["ask"] == 3.0 and len(vezes) == 1

    def quebra(nomes):
        raise KeyError("x")
    monkeypatch.setattr(fd, "_encomendas", quebra)
    fd._arq_precos().unlink(), fd._arq_estado().unlink()
    assert fd.precos(["A"], agora)["A"]["ask"] == 3.0


def test_pedir_nao_vaza_a_chave(ligada, monkeypatch, caplog):
    def cai(*a, **kw):
        raise httpx.ConnectError("sdk_segredo")
    monkeypatch.setattr(fd.httpx, "request", cai)
    assert fd._pedir("GET", "/x") == (0, {}) and "sdk_segredo" not in caplog.text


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
    assert a["encomendas"] == 900 and a["anuncios"] is None  # anúncios de 5 dias atrás não valem
