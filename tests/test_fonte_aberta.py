"""Contagem de encomendas grátis e coleta sem depender de uma fonte só (01/01/2027)."""
import time

import httpx
import pytest

from lodout import _paths, fonte_aberta as fa, fonte_csmarket as fc, fonte_steamdata as fd, scan_store
from lodout.public_site import worker

DIA = 86400


@pytest.fixture(autouse=True)
def dados(tmp_path, monkeypatch):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setenv("LODOUT_RESERVA_POR_ITEM", "1")
    fc._CONTEXTO.clear()
    fc._CONTEXTO.update(cambio=5.0, listagens={})
    yield tmp_path
    fc._CONTEXTO.clear()


def _bruto(agora, horas=1, **kw):
    return {"steam": {"bid": 2.8, "ask": 3.0, "volume_24h": 12, "buy_order_count": 900, "sell_order_count": 70,
                      "currency": "USD", "updated_at": time.strftime(
                          "%Y-%m-%dT%H:%M:%SZ", time.gmtime(agora - horas * 3600)), **kw}}


def _lst(ts, **kw):
    return {"disponivel": True, "ask": 3.1, "bid": 2.9, "anuncios": 55, "encomendas": 400,
            "vendas_24h": 9, "mediana": 3.0, "ts": ts, "busca_ts": ts, **kw}


def _catalogo(agora, **kw):
    return {"cambio": 5.0, "ts": agora, "itens": {"A": {
        "usd": 3.2, "encomenda_usd": 2.9, "anuncios": 60, "atualizado": agora - 3600, **kw}}}


def test_desligada_nao_toca_na_rede(monkeypatch):
    monkeypatch.setattr(fa, "_pedir", lambda n: pytest.fail("rede"))
    assert fa.contagens(["A"]) == {}


def test_le_so_o_que_serve(monkeypatch):
    agora = time.time()
    monkeypatch.setenv("LODOUT_FONTE_ABERTA", "1")
    monkeypatch.setattr(fa, "_pedir", lambda n: {
        "A": _bruto(agora), "SemFila": _bruto(agora, buy_order_count=None), "Euro": _bruto(agora, currency="EUR"),
        "Cruzado": _bruto(agora, bid=9), "SemSteam": {"steam": None}, "Nulo": None, "Data": _bruto(agora, updated_at="x")})
    r = fa.contagens(["A", "SemFila", "Euro", "Cruzado", "SemSteam", "Nulo", "Data", "Falta"], agora)
    assert set(r) == {"A"}
    assert (r["A"]["ask"], r["A"]["encomendas"], r["A"]["anuncios"], r["A"]["vendas_24h"]) == (3.0, 900, 70, 12)


def test_falha_de_rede_nao_derruba(monkeypatch):
    monkeypatch.setenv("LODOUT_FONTE_ABERTA", "1")

    def cai(_n):
        raise httpx.ConnectError("x")
    monkeypatch.setattr(fa, "_pedir", cai)
    assert fa.contagens(["A"]) == {}


def _aberta(agora, dias, **kw):
    return {"A": {"ask": 3.0, "bid": 2.8, "ts": agora - dias * DIA, "mediana": None, "vendas_24h": 12,
                  "encomendas": 900, "encomendas_ts": agora - dias * DIA, "anuncios": 70, **kw}}


def test_contagem_guardada_com_preco_do_dia_e_dado_inteiro():
    """Principal e segunda paradas há 10 dias: o preço do catálogo e a contagem velha
    bastam, e a página do item diz de quando a contagem é."""
    agora = time.time()
    for d in (12, 11, 10):
        fc.gravar_livro_do_dia({"A": _lst(agora - d * DIA)}, agora - d * DIA)
    assert fc.completar_com_reserva(_catalogo(agora), ["A"], agora) == 1
    x = fc.inteiros(fc._CONTEXTO, ["A"], agora)["A"]
    assert (x["encomendas"], x["anuncios"], x["origem"]) == (400, 60, "catalogo")
    assert x["fila_guardada_ts"] == agora - 10 * DIA


def test_sem_vendas_ou_sem_anuncios_nao_e_inteiro():
    agora = time.time()
    fc.gravar_livro_do_dia({"A": _lst(agora - 15 * DIA)}, agora - 15 * DIA)
    fc.completar_com_reserva(_catalogo(agora), ["A"], agora)  # vendas do livro: velhas demais
    assert fc._CONTEXTO["listagens"]["A"]["vendas_24h"] is None
    assert fc.inteiros(fc._CONTEXTO, ["A"], agora) == {}
    fc._CONTEXTO["listagens"] = {"A": _lst(agora, origem="segunda", anuncios=None)}
    assert fc.inteiros(fc._CONTEXTO, ["A"], agora) == {}


def test_aberta_renova_a_contagem_e_os_anuncios():
    agora = time.time()
    fc.gravar_livro_do_dia({"A": _lst(agora - 9 * DIA)}, agora - 9 * DIA)
    sem_anuncio = _catalogo(agora, anuncios=None)
    fc.completar_com_reserva(sem_anuncio, ["A"], agora, abertas=_aberta(agora, 4))
    x = fc._CONTEXTO["listagens"]["A"]
    assert (x["ask"], x["encomendas"], x["anuncios"]) == (3.2, 900, 70)  # o preço velho dela não entra
    assert x["fila_guardada_ts"] == agora - 4 * DIA


def test_aberta_do_dia_vale_sozinha_e_a_velha_nao():
    agora = time.time()
    assert fc.completar_com_reserva({}, ["A"], agora, abertas=_aberta(agora, 2)) == 0
    assert fc.completar_com_reserva({}, ["A"], agora, abertas=_aberta(agora, 0.1)) == 1
    assert set(fc.inteiros(fc._CONTEXTO, ["A"], agora)) == {"A"}


def test_contagem_velha_regravada_no_livro_nao_rejuvenesce():
    agora = time.time()
    fc.gravar_livro_do_dia({"A": _lst(agora, encomendas_ts=agora - 20 * DIA)}, agora)
    assert fc.filas_guardadas(agora)["A"][0] == agora - 20 * DIA
    assert fc.filas_guardadas(agora + 2 * DIA) == {}


def test_cota_gratis_e_repartida_pelo_mes(monkeypatch):
    def adiantada(dia, chamadas, como="2 de 9, parou (HTTP 429)"):
        ts = time.mktime((2027, 1, dia, 15, 0, 0, 0, 0, 0))
        return fd._adiantada({"mes": "2027-01", "chamadas": chamadas, "encomendas": como}, ts)
    assert not adiantada(1, 1) and adiantada(1, 2)
    # Ritmo de 20 por mês (era 18 até 01/01/2027: a cota grátis publicada é 20).
    assert fd.LIMITE_MES == 20
    assert not adiantada(15, 10) and adiantada(15, 11) and not adiantada(31, 19)
    assert not adiantada(1, 40, "9 de 9, ok")


@pytest.mark.parametrize("frescos,pede", [(20, False), (17, True)])
def test_worker_so_pede_quando_a_principal_falta(monkeypatch, frescos, pede):
    agora, ordem = time.time(), [f"i{n}" for n in range(20)]
    monkeypatch.setenv("LODOUT_FONTE_ABERTA", "1")
    pedidos = []
    monkeypatch.setattr(fa, "contagens", lambda n: pedidos.append(n) or {"i1": {}})
    ctx = {"listagens": {n: _lst(agora) for n in ordem[:frescos]}}
    assert bool(worker._fonte_aberta(ctx, ordem)) == pede == bool(pedidos)


def test_producao_liga_e_o_publico_nao_cita_a_fonte():
    raiz = _paths.Path(__file__).resolve().parent.parent
    assert "LODOUT_FONTE_ABERTA=1" in (raiz / "docker-compose.oracle.yml").read_text(encoding="utf-8")
    site = raiz / "lodout" / "public_site"
    for arq in (*site.rglob("*.html"), site / "changelog.py", *site.glob("i18n*.py")):
        assert "openskin" not in arq.read_text(encoding="utf-8").lower(), arq.name
    assert scan_store.PARCIAL_FRACAO == 0.9  # a regra dos 90% não mudou
