"""Wave 18 (05/12): preço do catálogo parado pelo CSGOTrader."""
from __future__ import annotations

import json
import time

import httpx
import pytest

from lodout import fonte_csgotrader
from lodout.public_site import catalogo


def _semear(conn, nome, preco, ts, fonte=None):
    conn.execute(
        "INSERT INTO itens (nome, nome_pt, busca, preco, a_venda, categoria,"
        " raridade, exterior, versao, icon, atualizado_em, fonte_preco)"
        " VALUES (?, ?, ?, ?, 7, 'Adesivos', '', NULL, 'normal', NULL, ?, ?)",
        (nome, nome, nome.lower(), preco, ts, fonte))


@pytest.fixture
def banco():
    agora = time.time()
    conn = catalogo.conectar()
    with conn:
        _semear(conn, "Parado", 1.00, agora - 12 * 86400)
        _semear(conn, "Fresco Skinstrack", 2.00, agora - 3600)
        _semear(conn, "Ja do CSGOTrader", 3.00, agora - 3600, "csgotrader")
        _semear(conn, "Salto", 1.00, agora - 12 * 86400)
        _semear(conn, "Fora do arquivo", 1.00, agora - 12 * 86400)
    conn.close()
    return agora


def _linha(nome):
    conn = catalogo.conectar()
    try:
        return dict(conn.execute("SELECT * FROM itens WHERE nome = ?", (nome,)).fetchone())
    finally:
        conn.close()


def test_atualizar_parados_respeita_frescor_e_salto(banco):
    agora = banco
    res = catalogo.atualizar_parados(
        {"Parado": 1.20, "Fresco Skinstrack": 9.0, "Ja do CSGOTrader": 3.30,
         "Salto": 10.0}, agora=agora)
    assert res == {"atualizados": 2, "frescos_mantidos": 1,
                   "sem_preco_na_fonte": 1, "salto_descartado": 1}
    assert _linha("Parado")["preco"] == pytest.approx(1.20)
    assert _linha("Parado")["fonte_preco"] == "csgotrader"
    assert _linha("Parado")["a_venda"] == 7          # anúncios ficam
    assert _linha("Fresco Skinstrack")["preco"] == pytest.approx(2.00)
    assert _linha("Ja do CSGOTrader")["preco"] == pytest.approx(3.30)
    assert _linha("Salto")["preco"] == pytest.approx(1.00)
    # O Skinstrack voltou a cobrir: a marca da fonte sai.
    catalogo.atualizar_precos({"Parado": (1.10, 9)}, agora=agora)
    assert _linha("Parado")["fonte_preco"] is None


def test_banco_antigo_ganha_a_coluna(tmp_path, monkeypatch):
    import sqlite3
    caminho = catalogo._caminho_banco()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    velho = sqlite3.connect(str(caminho))
    velho.executescript(catalogo._ESQUEMA.replace(",\n    fonte_preco TEXT", ""))
    velho.close()
    conn = catalogo.conectar()
    cols = {r[1] for r in conn.execute("PRAGMA table_info(itens)")}
    conn.close()
    assert "fonte_preco" in cols


class _Resp:
    def __init__(self, dados, status=200):
        self._dados, self.status_code = dados, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("erro", request=None, response=None)

    def json(self):
        return self._dados


def test_baixar_fica_so_com_preco_de_24h(monkeypatch):
    monkeypatch.setattr(fonte_csgotrader, "_http_get", lambda url, **kw: _Resp({
        "A": {"last_24h": 1.5, "last_7d": 1.4},
        "B": {"last_24h": None, "last_7d": 2.0},
        "C": {"last_24h": 0},
        "D": "lixo",
    }))
    assert fonte_csgotrader.baixar() == {"A": 1.5}


def test_atualizar_catalogo_desligado_nao_baixa(monkeypatch):
    monkeypatch.delenv("LODOUT_CSGOTRADER", raising=False)
    monkeypatch.setattr(fonte_csgotrader, "_http_get",
                        lambda *a, **k: pytest.fail("baixou desligado"))
    assert fonte_csgotrader.atualizar_catalogo() is None


def test_atualizar_catalogo_baixa_uma_vez_e_guarda_erro(banco, monkeypatch):
    agora = banco
    monkeypatch.setenv("LODOUT_CSGOTRADER", "1")
    chamadas = []

    def falso(url, **kw):
        chamadas.append(url)
        return _Resp({"Parado": {"last_24h": 1.3}})

    monkeypatch.setattr(fonte_csgotrader, "_http_get", falso)
    res = fonte_csgotrader.atualizar_catalogo(agora=agora)
    assert res["atualizados"] == 1
    assert fonte_csgotrader.atualizar_catalogo(agora=agora + 3600) is None
    assert len(chamadas) == 1
    assert fonte_csgotrader.em_uso(agora + 3600)
    assert fonte_csgotrader.resumo()["itens_no_arquivo"] == 1

    def quebra(url, **kw):
        raise httpx.ConnectError("sem rede")

    monkeypatch.setattr(fonte_csgotrader, "_http_get", quebra)
    assert fonte_csgotrader.atualizar_catalogo(agora=agora + 21 * 3600) is None
    estado = fonte_csgotrader.ler_estado()
    assert "ConnectError" in estado["ultimo_erro"]
    assert estado["ultimo_download_ts"] == agora   # o anterior continua valendo


def test_cobertura_conta_por_fonte(banco):
    cob = catalogo.cobertura_precos(agora=banco)
    assert cob["por_fonte"] == {"steam_ou_skinstrack": 4, "csgotrader": 1}


def test_pagina_do_item_avisa_a_fonte(banco, monkeypatch):
    from lodout.public_site.server import create_app
    catalogo.atualizar_parados({"Parado": 1.2}, agora=time.time())
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as c:
        html = c.get("/item/Parado").get_data(as_text=True)
    # 05/12: o site não diz mais o nome das fontes (pedido do usuário).
    assert "nas últimas 24 h" in html and "CSGOTrader" not in html
    assert "A quantidade à venda pode ser antiga." in html
    assert '"@type": "Offer"' not in html and '"Offer"' not in html


def test_metodo_nao_cita_a_fonte(monkeypatch):
    from lodout.public_site import server
    monkeypatch.setattr(server, "_fonte_precos", lambda: "csmarket")
    app = server.create_app()
    app.config["TESTING"] = True
    fonte_csgotrader._gravar_estado({})
    with app.test_client() as c:
        antes = c.get("/metodo").get_data(as_text=True)
        fonte_csgotrader._gravar_estado({"ultimo_download_ts": time.time()})
        depois = c.get("/metodo").get_data(as_text=True)
    # 05/12: o Método não cita mais as fontes (pedido do usuário).
    assert "CSGOTrader" not in antes
    assert "CSGOTrader" not in depois and "Skinstrack" not in depois
    assert "CS2" not in depois.split("</head>", 1)[1]  # 01/01/2027: "CS2" vale só no <head> (título do Google); no corpo, não.


def test_precos_recentes_usa_cache_local_e_complementa_reserva(monkeypatch, tmp_path):
    from lodout import fonte_skinstrack

    from lodout import _paths
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setenv("LODOUT_CSGOTRADER", "1")
    chamadas = {"n": 0}

    def fake_baixar():
        chamadas["n"] += 1
        return {
            "Glove Case": 9.50,
            "Shanghai 2024 Contenders Sticker Capsule": 0.40,
            "Budapest 2025 Challengers Sticker Capsule": 0.15,
        }

    monkeypatch.setattr(fonte_csgotrader, "baixar", fake_baixar)
    agora = 1796750000.0
    p1 = fonte_csgotrader.precos_recentes(agora=agora)
    assert chamadas["n"] == 1
    assert p1["Shanghai 2024 Contenders Sticker Capsule"] == pytest.approx(0.40)

    # Segunda chamada dentro da janela usa o cache local sem baixar de novo
    p2 = fonte_csgotrader.precos_recentes(agora=agora + 3600)
    assert chamadas["n"] == 1
    assert p2 == p1

    # Complementa contexto do Skinstrack SEM sobrescrever itens já cobertos
    fonte_skinstrack._CONTEXTO.clear()
    fonte_skinstrack._CONTEXTO.update(
        ts=agora,
        novo=True,
        cambio=5.50,
        itens={"Glove Case": {"usd": 10.0, "anuncios": 500, "encomenda_usd": 9.8}},
        ajustes={},
        fator_encomenda=1.0,
    )
    alvos = [
        "Glove Case",
        "Shanghai 2024 Contenders Sticker Capsule",
        "Budapest 2025 Challengers Sticker Capsule",
    ]
    n = fonte_skinstrack.complementar_com_precos(p2, alvos, agora=agora)
    assert n == 2
    # Skinstrack preservado intacto
    assert fonte_skinstrack._CONTEXTO["itens"]["Glove Case"]["usd"] == pytest.approx(10.0)
    assert fonte_skinstrack._CONTEXTO["itens"]["Glove Case"]["anuncios"] == 500
    # Cápsula complementada sem inventar fila/anúncios
    cap = fonte_skinstrack._CONTEXTO["itens"]["Shanghai 2024 Contenders Sticker Capsule"]
    assert cap["usd"] == pytest.approx(0.40)
    assert cap["anuncios"] is None
    assert cap["encomenda_usd"] is None

    page, ov = fonte_skinstrack.pagina_e_overview("Shanghai 2024 Contenders Sticker Capsule")
    assert page is not None and ov is not None
    assert page["order_book"]["best_ask"] == pytest.approx(2.20)
    assert page["order_book"]["sell_count"] is None
    assert page["order_book"]["buy_count"] is None


def test_preparar_so_csgotrader_quando_skinstrack_falha(monkeypatch, tmp_path):
    from lodout import fonte_skinstrack

    from lodout import _paths
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(fonte_skinstrack, "cotacao_ptax", lambda *a, **kw: 5.60)
    fonte_skinstrack._gravar_estado({"cambio_base": 5.60, "ptax_base": 5.60})

    ctx = fonte_skinstrack.preparar_so_csgotrader(
        {"Glove Case": 9.50, "Shanghai 2024 Contenders Sticker Capsule": 0.40},
        ["Glove Case", "Shanghai 2024 Contenders Sticker Capsule"],
        agora=1796750000.0,
    )
    assert ctx is not None
    assert len(ctx["itens"]) == 2
    assert ctx["cambio"] == pytest.approx(5.60)
