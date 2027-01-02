"""Item que sumiu do Mercado sai da coleta sozinho (01/01/2027)."""
import calendar

import pytest

from lodout import fonte_csmarket, fonte_steamdata
from lodout.public_site import catalogo, worker

SABADO = calendar.timegm((2027, 1, 2, 16, 0, 0))
DOMINGO = SABADO + 86400
FADE = "★ Karambit | Fade (Factory New)"
CAPSULA = "Singapore 2026 Sticker Capsule"
VIVOS = {f"Item {i}" for i in range(30)}


@pytest.fixture
def guardado(monkeypatch):
    g = {"um": {n: {"ts": SABADO - 3600} for n in VIVOS}, "dois": {}, "catalogo": set()}
    monkeypatch.setattr(fonte_csmarket, "ligado", lambda: True)
    monkeypatch.setattr(fonte_csmarket, "_carregar_listagens", lambda: g["um"])
    monkeypatch.setattr(fonte_steamdata, "guardados", lambda: g["dois"])
    monkeypatch.setattr(catalogo, "item", lambda n: {"nome": n} if n in g["catalogo"] else None)
    return g


def _fora(nomes, agora=SABADO):
    return worker._sem_anuncio_ha_dias(VIVOS | nomes, agora)


def test_dado_repetido_ha_semanas_nao_segura_o_item(guardado):
    guardado["um"][FADE] = {"ts": SABADO - 22 * 86400, "anuncios": 1, "busca_ts": SABADO}
    guardado["dois"][FADE] = {"ts": SABADO - 12 * 86400, "anuncios": 0, "busca_ts": SABADO}
    assert _fora({FADE}) == {FADE}
    guardado["dois"][FADE] = {"ts": SABADO - 2 * 86400}  # outra fonte viu anúncio
    assert _fora({FADE}) == set()


def test_listagem_velha_que_ninguem_pediu_de_novo_nao_tira_o_item(guardado):
    velho = SABADO - 20 * 86400
    guardado["um"]["Desert Eagle | Mint Fan (Field-Tested)"] = {"ts": velho, "busca_ts": velho + 3600}
    assert _fora({"Desert Eagle | Mint Fan (Field-Tested)"}) == set()


def test_a_segunda_fonte_diz_quando_foi_consultada():
    fonte_steamdata._gravar(fonte_steamdata._arq_precos(), {"ts": SABADO, "itens": {FADE: {"ts": 5.0}}})
    assert fonte_steamdata.guardados() == {FADE: {"ts": 5.0, "busca_ts": SABADO}}


def test_domingo_tenta_de_novo(guardado):
    guardado["um"][FADE] = {"ts": SABADO - 22 * 86400, "busca_ts": SABADO}
    assert _fora({FADE}, DOMINGO) == set()


def test_quem_nunca_veio_so_fica_se_estiver_no_catalogo(guardado):
    assert _fora({CAPSULA}) == {CAPSULA}
    guardado["catalogo"] = {CAPSULA}
    assert _fora({CAPSULA}) == set()


def test_fonte_parada_nao_esvazia_a_lista(guardado):
    for n in VIVOS:
        guardado["um"][n] = {"ts": SABADO - 9 * 86400, "busca_ts": SABADO}
    assert _fora({FADE}) == set()


def test_ciclo_nao_pede_o_item_sem_anuncio(monkeypatch, guardado):
    guardado["um"][FADE] = {"ts": SABADO - 22 * 86400, "busca_ts": SABADO}
    monkeypatch.setattr(worker.time, "time", lambda: SABADO)
    monkeypatch.setattr(worker, "_verificar_arquivos_do_jogo", lambda: None)
    monkeypatch.setattr(worker, "_com_containers_novos", lambda c: c)
    monkeypatch.setattr(worker, "_fonte_do_ciclo", lambda h: ("csmarket", 1.0))
    for nome in ("_cotacoes", "_catalogo_csgotrader"):
        monkeypatch.setattr(worker, nome, lambda: None)
    monkeypatch.setattr(worker.fonte_skinstrack, "_chave", lambda: "")
    pedidos = []
    monkeypatch.setattr(fonte_csmarket, "preparar", lambda o, **k: pedidos.extend(o) or {})
    worker.run_once({"Facas": sorted(VIVOS) + [FADE]})
    assert set(pedidos) == VIVOS
