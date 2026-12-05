"""Wave 19, Lote 1 (05/12): o que mudou nos favoritos desde a última visita."""
from __future__ import annotations

import pytest

from lodout.public_site import db, favoritos_novidades as fn, user_watchlist, watchlist_routes
from lodout.public_site.server import create_app
from tests.test_watchlist_routes import _login

SID = "76561198000000000"


def _it(nome, score=None, price=None, alertas=()):
    return {"name": nome, "name_fmt": nome, "score": score, "price": price,
            "alertas": [{"label": a} for a in alertas]}


def test_comparar_so_mostra_o_que_mudou_o_bastante():
    base = fn.foto([_it("A", 60, 10.0), _it("B", 60, 10.0), _it("C", None, 10.0),
                    _it("D", 50, 10.0)])
    atual = fn.foto([_it("A", 64, 10.4),             # abaixo dos limiares
                     _it("B", 52, 11.0),             # nota -8, preço +10%
                     _it("C", 70, 10.0),             # ganhou nota
                     _it("D", 50, 10.0, ["Preço abaixo de R$ 11,00"]),
                     _it("E", 99, 1.0)])             # acabou de entrar: não conta
    novs = {n["name"]: n for n in fn.comparar(base, atual)}
    assert set(novs) == {"B", "C", "D"}
    assert novs["B"]["linhas"] == ["Nota caiu de 60 para 52",
                                   "Preço subiu 10%: de R$ 10,00 para R$ 11,00"]
    assert novs["C"]["linhas"] == ["Ganhou nota: 70"]
    assert novs["D"]["linhas"] == ["Alerta disparou: Preço abaixo de R$ 11,00"]
    assert [n["name"] for n in fn.comparar(base, atual)][0] == "D"   # alerta primeiro


def test_alerta_que_continua_disparado_nao_conta_de_novo():
    base = fn.foto([_it("D", 50, 10.0, ["X"])])
    assert fn.comparar(base, fn.foto([_it("D", 50, 10.0, ["X"])])) == []


def test_visita_guarda_foto_e_recarregar_mantem_a_lista(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "_DB_PATH", tmp_path / "u.db")
    r = fn.registrar_visita(SID, [_it("A", 60, 10.0)], agora=1000.0)
    assert r["primeira_visita"] and r["novidades"] == []
    r = fn.registrar_visita(SID, [_it("A", 70, 10.0)], agora=1000.0 + 2 * 86400)
    assert [n["linhas"] for n in r["novidades"]] == [["Nota subiu de 60 para 70"]]
    assert r["desde_txt"] == "há 2 dias"
    # F5 na mesma hora: a lista continua.
    r = fn.registrar_visita(SID, [_it("A", 70, 10.0)], agora=1000.0 + 2 * 86400 + 60)
    assert len(r["novidades"]) == 1
    # Visita seguinte, depois da janela: compara com a última foto.
    r = fn.registrar_visita(SID, [_it("A", 70, 10.0)], agora=1000.0 + 3 * 86400)
    assert r["novidades"] == []


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "_DB_PATH", tmp_path / "public_site.db")
    precos = {"AK-47": 10.0}

    class _FakeCache:
        def get(self, name, now=None):
            return precos.get(name)

    monkeypatch.setattr(watchlist_routes, "PriceCache", _FakeCache)
    monkeypatch.setattr("lodout.signals.load_item_volume", lambda name: [])
    monkeypatch.setattr("lodout.signals.load_item_supply", lambda name: [])
    monkeypatch.setattr("lodout.scan_store.load_last_scan", lambda: None)
    fn.limpar_cache()
    app = create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    c.precos = precos
    return c


def test_menu_conta_avisa_e_a_pagina_mostra(client, monkeypatch):
    _login(client, monkeypatch, SID)
    user_watchlist.add_item(SID, "AK-47")
    html = client.get("/conta/favoritos").get_data(as_text=True)
    assert "A partir de agora, o Lodout guarda a nota e o preço" in html
    assert "badge-novidades" not in html

    client.precos["AK-47"] = 12.0
    fn.limpar_cache()
    inicio = client.get("/").get_data(as_text=True)
    assert 'class="badge-novidades"' in inicio
    assert "1 novidade nos favoritos" in inicio

    html = client.get("/conta/favoritos").get_data(as_text=True)
    assert "Preço subiu 20%: de R$ 10,00 para R$ 12,00." in html
    assert 'class="badge-novidades"' not in html     # viu: o número some
    assert "CS2" not in html and "/100" not in html


# ── Lote 2: a semana ────────────────────────────────────────────────

def test_resumo_da_semana(monkeypatch):
    from lodout import fonte_skinstrack
    from lodout.public_site import favoritos_semana as fs, notas_historico
    agora = 1_796_500_000.0
    dia = 86400.0
    notas = {"A": [{"ts": agora - 7 * dia, "score": 60}], "B": [{"ts": agora - 7 * dia, "score": 70}],
             "C": [{"ts": agora - 2 * dia, "score": 50}]}
    precos = {"A": [[agora - 7 * dia, 10.0], [agora, 11.0]],
              "B": [[agora - 7 * dia, 10.0], [agora, 10.05]],
              "C": [[agora - 1 * dia, 10.0], [agora, 20.0]]}     # 1 dia só: sem dado
    monkeypatch.setattr(notas_historico, "serie", lambda n, d, agora=None: notas.get(n, []))
    monkeypatch.setattr(fonte_skinstrack, "serie", lambda n: precos.get(n, []))
    r = fs.resumo([_it("A", 68), _it("B", 70), _it("C", 55), _it("D", None)], agora=agora)
    assert (r["subiram"], r["cairam"], r["estaveis"], r["sem_dado"]) == (1, 0, 1, 2)
    por = {l["name"]: l for l in r["linhas"]}
    assert set(por) == {"A", "B"}
    assert por["A"]["nota_txt"] == "60 → 68" and por["A"]["preco_txt"] == "+10,0%"
    assert por["B"]["nota_txt"] == "70, igual" and por["B"]["preco_txt"] == "estável"
    assert r["linhas"][0]["name"] == "A"
    assert fs.resumo([]) is None


def test_pagina_mostra_a_semana(client, monkeypatch):
    from lodout import fonte_skinstrack
    import time as _t
    agora = _t.time()
    monkeypatch.setattr(fonte_skinstrack, "serie",
                        lambda n: [[agora - 7 * 86400, 10.0], [agora, 9.0]])
    _login(client, monkeypatch, SID)
    user_watchlist.add_item(SID, "AK-47")
    html = client.get("/conta/favoritos").get_data(as_text=True)
    assert "Seus favoritos nos últimos 7 dias" in html
    assert "1 caiu." in html
    assert "−10,0%" in html
