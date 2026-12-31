"""Apelidos e siglas que os jogadores digitam na busca (27/12)."""
from __future__ import annotations

import time

import pytest

from lodout import _paths, scan_store
from lodout.public_site import catalogo, server

_CASOS = [
    ("scout", "SSG 08 | Blood in the Water (Minimal Wear)"),
    ("deagle", "Desert Eagle | Blaze (Factory New)"),
    ("krieg", "SG 553 | Integrale (Field-Tested)"),
    ("dualies", "Dual Berettas | Melondrama (Well-Worn)"),
    ("bfk", "★ Butterfly Knife | Night (Battle-Scarred)"),
    ("fn", "Desert Eagle | Blaze (Factory New)"),
    ("mw", "SSG 08 | Blood in the Water (Minimal Wear)"),
    ("ft", "SG 553 | Integrale (Field-Tested)"),
    ("(ft)", "SG 553 | Integrale (Field-Tested)"),
    ("ww", "Dual Berettas | Melondrama (Well-Worn)"),
    ("BS", "★ Butterfly Knife | Night (Battle-Scarred)"),
    ("Deagle blaze FN", "Desert Eagle | Blaze (Factory New)"),
]
# Só entravam pelo pedaço da palavra ("Drift", "fnatic"...).
_INTRUSOS = ["Dual Berettas | Drift Wood (Factory New)", "Sticker | fnatic | Paris 2023",
             "Sticker | Teamwork (Holo)", "Sticker | nawwk | Paris 2023"]
_NOMES = list(dict.fromkeys([n for _, n in _CASOS] + _INTRUSOS))


@pytest.fixture
def cliente(monkeypatch, tmp_path):
    monkeypatch.setattr(scan_store, "_DEFAULT_PATH", tmp_path / "scan.json")
    scan_store.save_last_scan("all", [
        {"name": n, "score": 60, "price": 10.0, "case_label": "", "category": "Rifles",
         "pump_risk": {"level": "low"}, "breakdown": []} for n in _NOMES])
    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client()


@pytest.mark.parametrize("busca,nome", _CASOS)
def test_apelido_acha_na_busca_rapida(cliente, busca, nome):
    achados = [i["nome"] for i in
               cliente.get("/api/sugestoes", query_string={"q": busca}).get_json()]
    assert nome in achados
    if busca.lower() == "ft":
        assert not set(achados) & set(_INTRUSOS)


def test_apelido_acha_na_home_e_no_catalogo(cliente, monkeypatch, tmp_path):
    html = cliente.get("/catalogo?q=scout&ver=lista").get_data(as_text=True)
    assert "Blood in the Water" in html and "Você quis dizer" not in html
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(catalogo, "CAMBIO_FIXO", 5.0)
    catalogo._consultas.clear()
    conn = catalogo.conectar()
    with conn:
        for n in _NOMES:
            conn.execute(
                "INSERT INTO itens (nome, nome_pt, busca, preco, a_venda, categoria, versao,"
                " atualizado_em) VALUES (?,?,?,?,?,?,?,?)",
                (n, n, catalogo.texto_busca(catalogo.nome_para_busca(n, n)), 2.0, 5,
                 "Rifles", "normal", time.time()))
    conn.close()
    for busca, nome in _CASOS:
        total, itens = catalogo.consultar({"busca": busca}, [], "relevancia", 20, 0)
        assert nome in [i["nome"] for i in itens], busca
        assert "Sticker | fnatic | Paris 2023" not in [i["nome"] for i in itens]
    catalogo._consultas.clear()


def test_palavra_parecida_com_apelido_continua_igual():
    assert catalogo.palavras_da_busca("blitzkrieg fnatic") == ["blitzkrieg", "fnatic"]


def test_sugestao_nao_troca_o_apelido(monkeypatch):
    monkeypatch.setattr(catalogo, "_vocabulario", lambda: frozenset({"count", "asiimov"}))
    assert catalogo.sugerir_busca("scout asimov") == "scout asiimov"
