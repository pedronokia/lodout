"""Caixa do dia (02/01/2027, ideia do usuário)."""
from __future__ import annotations

import re
import time

import pytest

from lodout import recommendations, scan_store
from lodout.public_site import afiliados, caixa_do_dia, server


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("LODOUT_AFILIADO_TRADEIT", "codigo")
    return server.create_app().test_client()


def _item(nome, preco, nota=80, **extra):
    return {"name": nome, "price": preco, "score": nota, **extra}


def test_dia_vira_a_meia_noite_de_brasilia():
    assert caixa_do_dia.dia(1798945199) == "2027-01-02"      # 02h59 UTC do dia 3
    assert caixa_do_dia.dia(1798945200) == "2027-01-03"


def test_skins_deixa_de_fora_o_que_nao_presta(monkeypatch):
    monkeypatch.setattr(recommendations, "faltas_da_nota", lambda c: c.get("faltas") or [])
    boa = _item("AK-47 | Redline (Field-Tested)", 50.0)
    itens = [boa, _item("Fracture Case", 2.0, is_container=True),
             _item("Sticker | NAVI", 5.0), _item("AWP | Atheris (Field-Tested)", 0),
             _item("M4A4 | Magnesium (Field-Tested)", 5.0, pump_risk={"level": "medium"}),
             _item("USP-S | Cortex (Field-Tested)", 9.0, faltas=["fila"])]
    assert caixa_do_dia.skins(itens) == [boa]


def test_mais_barata_fora_so_com_diferenca_que_se_acredita():
    itens = [_item(f"AK-47 | {n}", 100.0) for n in ("A", "B", "C", "D")]
    linha = lambda slug, pct: [{"slug": slug, "pct": pct}]
    lojas = {"AK-47 | A": linha("dmarket", -20), "AK-47 | B": linha("dmarket", -70),
             "AK-47 | C": linha("dmarket", -3), "AK-47 | D": linha("", 0)}
    achada = caixa_do_dia.mais_barata_fora(itens, lojas, "2027-01-02")
    assert achada["name"] == "AK-47 | A" and achada["loja"]["slug"] == "dmarket"
    assert caixa_do_dia.mais_barata_fora(itens, {}, "2027-01-02") is None


def test_boa_e_barata_e_a_mesma_o_dia_todo_e_muda_com_os_dias():
    itens = [_item(f"AK-47 | {n}", 5.0, 75 + n) for n in range(12)]
    itens += [_item("AK-47 | Cara", 50.0, 99), _item("AK-47 | Fraca", 5.0, 40)]
    de = lambda d, lista=itens: caixa_do_dia.boa_e_barata(lista, d)["name"]
    assert de("2027-01-02") == de("2027-01-02", itens[::-1])
    assert len({de(f"2027-01-{d:02d}") for d in range(1, 20)}) > 4
    assert not {"AK-47 | Cara", "AK-47 | Fraca"} & {de(f"2027-01-{d:02d}") for d in range(1, 29)}


def test_as_duas_skins_sao_de_armas_diferentes():
    """02/01/2027 (pedido do usuário): "sempre vir armas diferentes na caixa"."""
    aks = [_item(f"{p}AK-47 | {n}", 5.0, 95) for n in range(20) for p in ("", "StatTrak™ ")]
    outra = _item("AWP | Atheris (Field-Tested)", 5.0, 71)
    for d in range(1, 29):
        achada = caixa_do_dia.boa_e_barata([*aks, outra], f"2027-01-{d:02d}", "AK-47 | Elite Build")
        assert achada["name"] == outra["name"]
    assert caixa_do_dia.boa_e_barata(aks, "2027-01-02", "★ StatTrak™ AK-47 | X") is None


def test_bonus_vai_para_a_pagina_de_trocas_com_o_nosso_codigo(client, monkeypatch):
    assert afiliados.destino_parceiro("tradeit", pagina="trocas") == "https://tradeit.gg/csgo/trade?aff=codigo"
    assert "/csgo/store" in afiliados.destino_parceiro("tradeit", "AK-47 | Redline")
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: None)
    html = client.get("/caixa-do-dia").get_data(as_text=True)
    assert 'href="/ir/tradeit?pagina=trocas"' in html and "Até US$ 5" in html
    assert "Só para conta nova" in html and "sem sorteio" in html


def test_sem_parceira_nem_skin_a_pagina_nao_promete_nada(monkeypatch):
    monkeypatch.delenv("LODOUT_AFILIADO_TRADEIT", raising=False)
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: None)
    html = server.create_app().test_client().get("/caixa-do-dia").get_data(as_text=True)
    assert "ainda está sendo montada" in html and "Tradeit" not in html


def test_sem_javascript_a_caixa_ja_vem_aberta(client, monkeypatch):
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: None)
    html = client.get("/caixa-do-dia").get_data(as_text=True)
    assert re.search(r'class="caixa-dia caixa-dia-aberta"', html)
    assert re.search(r"data-caixa-abrir[^>]* hidden>", html)
    assert '<section id="caixa-dentro" class="caixa-dentro" aria-labelledby' in html


def test_home_chama_para_a_caixa(client, monkeypatch):
    scan = {"ts": time.time(), "results": [_item("AK-47 | Redline (Field-Tested)", 50.0)]}
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: scan)
    html = client.get("/").get_data(as_text=True)
    assert re.search(r'class="home-caixa[^"]*" href="/caixa-do-dia"', html)
    assert "home-caixa" not in client.get("/catalogo").get_data(as_text=True)
    assert "/caixa-do-dia</loc>" in client.get("/sitemap.xml").get_data(as_text=True)
