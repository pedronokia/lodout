"""Testes do pipeline de coleta usado pelo worker do site."""
from __future__ import annotations

from lodout import scan_engine


def _mock_steam_ok(monkeypatch, price_history=None):
    monkeypatch.setattr(
        "lodout.steam_api.get_market_overview",
        lambda name: {"lowest": 100.0, "median": 120.0, "volume": 500})
    monkeypatch.setattr(
        "lodout.steam_api.get_market_page_data",
        lambda name: {
            "order_book": {"spread": 5, "buy_count": 10, "sell_count": 20},
            "price_history": price_history or [],
            "order_book_approx": False,
            "meta": {"collection": "Test Collection"},
        })
    monkeypatch.setattr(
        "lodout.steam_api.fair_value_verdict",
        lambda lowest, median, **kw: {
            "label": "COMPRA", "diff_pct": -5,
            "spread_verdict": "tight", "book_verdict": "buyer_dominant",
            "trend_verdict": "rising",
        })
    monkeypatch.setattr("lodout.signals.record_item_price",
                        lambda *a, **kw: None)
    monkeypatch.setattr("lodout.signals.record_item_volume",
                        lambda *a, **kw: None)
    monkeypatch.setattr("lodout.signals.record_item_supply",
                        lambda *a, **kw: None)
    monkeypatch.setattr("lodout.signals.record_item_snapshot",
                        lambda *a, **kw: None)
    monkeypatch.setattr("lodout.cases.case_status",
                        lambda name, collection=None: {"label": "", "case": "Test Case", "retired_at": None, "year": 2015, "is_discontinued": False, "is_rare": False})
    monkeypatch.setattr("lodout.cases.is_container",
                        lambda name: False)
    monkeypatch.setattr("lodout.signals.load_item_volume",
                        lambda name: [])
    monkeypatch.setattr("lodout.signals.pump_risk",
                        lambda price_history=None, volume_history=None, category=None: {"level": "low", "flags": 0, "reasons": []})
    monkeypatch.setattr("lodout.signals.enhanced_score",
                        lambda verdict, volume, supply, multi_trend=None, price_history=None, case_status=None, is_container=False, volume_history=None, category=None, pump_risk_result=None: (50, []))
    monkeypatch.setattr("lodout.signals.data_quality",
                        lambda ph: {"score": 100})


# ── scan_item ────────────────────────────────────────────────

def test_scan_item_sucesso(monkeypatch):
    _mock_steam_ok(monkeypatch)
    r = scan_engine.scan_item("AK-47 | Redline (Field-Tested)")
    assert r is not None
    assert r["name"] == "AK-47 | Redline (Field-Tested)"
    assert r["price"] == 100.0
    assert r["verdict"] == "COMPRA"
    assert r["verdict_ok"] is True
    assert r["derived_price"] is False
    assert isinstance(r["score"], int)
    assert isinstance(r["breakdown"], list)
    # texto traduzido, nao o codigo cru
    assert r["spread"] == "Pequena"
    assert r["book"] == "Mais compradores"
    assert r["trend"] == "Subindo"
    assert r["trend_code"] == "rising"


def test_scan_item_preserva_hash_do_icone(monkeypatch):
    _mock_steam_ok(monkeypatch)
    monkeypatch.setattr(
        "lodout.steam_api.get_market_page_data",
        lambda name: {
            "order_book": {"spread": 5, "buy_count": 10, "sell_count": 20},
            "price_history": [],
            "order_book_approx": False,
            "meta": {"icon_url": "skin-icon-hash"},
        },
    )

    resultado = scan_engine.scan_item("AK-47 | Redline (Field-Tested)")

    assert resultado["icon"] == "skin-icon-hash"


def test_scan_item_excecao_de_rede_devolve_none(monkeypatch):
    monkeypatch.setattr(
        "lodout.steam_api.get_market_overview",
        lambda name: (_ for _ in ()).throw(Exception("fail")))
    assert scan_engine.scan_item("X") is None


def test_scan_item_sem_overview_devolve_none(monkeypatch):
    monkeypatch.setattr(
        "lodout.steam_api.get_market_overview", lambda name: None)
    monkeypatch.setattr(
        "lodout.steam_api.get_market_page_data", lambda name: None)
    assert scan_engine.scan_item("X") is None


def test_scan_item_sem_preco_nenhum_devolve_none(monkeypatch):
    monkeypatch.setattr(
        "lodout.steam_api.get_market_overview",
        lambda name: {"lowest": None, "median": None, "volume": None})
    monkeypatch.setattr(
        "lodout.steam_api.get_market_page_data",
        lambda name: {"order_book": None, "price_history": []})
    assert scan_engine.scan_item("X") is None


def test_scan_item_deriva_preco_do_historico(monkeypatch):
    monkeypatch.setattr(
        "lodout.steam_api.get_market_overview",
        lambda name: {"lowest": None, "median": 50.0, "volume": None})
    monkeypatch.setattr(
        "lodout.steam_api.get_market_page_data",
        lambda name: {
            "order_book": None,
            "price_history": [{"time": 1, "price_median": 42.0}],
        })
    monkeypatch.setattr(
        "lodout.steam_api.fair_value_verdict",
        lambda lowest, median, **kw: {"label": "—", "diff_pct": 0})
    monkeypatch.setattr("lodout.signals.record_item_price",
                        lambda *a, **kw: None)
    r = scan_engine.scan_item("X")
    assert r is not None
    assert r["price"] == 42.0
    assert r["derived_price"] is True


def test_scan_item_grava_no_price_cache(monkeypatch):
    _mock_steam_ok(monkeypatch)

    class _FakeCache:
        def __init__(self):
            self.puts = []

        def put(self, name, price):
            self.puts.append((name, price))

    cache = _FakeCache()
    scan_engine.scan_item("X", price_cache=cache)
    assert cache.puts == [("X", 100.0)]


def test_scan_item_sem_price_cache_nao_quebra(monkeypatch):
    _mock_steam_ok(monkeypatch)
    assert scan_engine.scan_item("X", price_cache=None) is not None


def test_scan_item_usa_categoria_no_pump_risk(monkeypatch):
    """category e' passado pra pump_risk (exclusao de eventos da Valve)."""
    _mock_steam_ok(monkeypatch)
    recebido = {}

    def _fake_pump_risk(price_history=None, volume_history=None,
                        category=None):
        recebido["category"] = category
        return {"level": "low", "flags": 0, "reasons": []}

    monkeypatch.setattr("lodout.signals.pump_risk", _fake_pump_risk)
    scan_engine.scan_item("X", category="Facas")
    assert recebido["category"] == "Facas"


# ── run_full_scan ────────────────────────────────────────────

def test_run_full_scan_chama_scan_item_por_categoria(monkeypatch):
    chamados = []

    def _fake_scan_item(name, category=None, price_cache=None):
        chamados.append((name, category))
        return {"name": name, "score": 50}

    monkeypatch.setattr(scan_engine, "scan_item", _fake_scan_item)
    categorias = {"Facas": ["A", "B"], "Luvas": ["C"]}
    resultados = scan_engine.run_full_scan(categorias)
    assert sorted(chamados) == [("A", "Facas"), ("B", "Facas"), ("C", "Luvas")]
    assert len(resultados) == 3


def test_run_full_scan_dedupe_item_em_duas_categorias(monkeypatch):
    chamados = []

    def _fake_scan_item(name, category=None, price_cache=None):
        chamados.append(name)
        return {"name": name, "score": 50}

    monkeypatch.setattr(scan_engine, "scan_item", _fake_scan_item)
    categorias = {"Facas": ["A"], "Luvas": ["A"]}
    scan_engine.run_full_scan(categorias)
    assert chamados == ["A"]


def test_run_full_scan_ignora_item_sem_resultado(monkeypatch):
    monkeypatch.setattr(scan_engine, "scan_item",
                        lambda name, category=None, price_cache=None: None)
    resultados = scan_engine.run_full_scan({"Facas": ["A", "B"]})
    assert resultados == []


def test_run_full_scan_chama_on_progress(monkeypatch):
    monkeypatch.setattr(
        scan_engine, "scan_item",
        lambda name, category=None, price_cache=None: {"name": name,
                                                        "score": 1})
    progresso = []
    scan_engine.run_full_scan({"Facas": ["A", "B"]},
                              on_progress=progresso.append)
    assert progresso == ["[1/2] A", "[2/2] B"]


def test_run_full_scan_respeita_cancelled(monkeypatch):
    chamados = []

    def _fake_scan_item(name, category=None, price_cache=None):
        chamados.append(name)
        return {"name": name, "score": 1}

    monkeypatch.setattr(scan_engine, "scan_item", _fake_scan_item)
    # `cancelled()` e' checado tanto no laco de descoberta (1x, por
    # categoria) quanto no laco de itens (1x por item) -- a 1a chamada e'
    # a checagem da categoria "Facas", a 2a e' o item A, a 3a e' o item B.
    estado = {"n": 0}

    def _cancelled():
        estado["n"] += 1
        return estado["n"] > 2

    scan_engine.run_full_scan({"Facas": ["A", "B", "C"]},
                              cancelled=_cancelled)
    assert chamados == ["A"]


def test_run_full_scan_default_usa_scan_targets(monkeypatch):
    """Sem `categories`, usa scan_targets.SCAN_BY_CATEGORY (lista real)."""
    from lodout import scan_targets

    chamados = []
    monkeypatch.setattr(
        scan_engine, "scan_item",
        lambda name, category=None, price_cache=None:
            chamados.append(name) or {"name": name, "score": 1})
    scan_engine.run_full_scan()
    esperados = {n for items in scan_targets.SCAN_BY_CATEGORY.values()
                for n in items}
    assert set(chamados) == esperados


def test_run_full_scan_categories_vazio_nao_chama_nada(monkeypatch):
    chamados = []
    monkeypatch.setattr(
        scan_engine, "scan_item",
        lambda name, category=None, price_cache=None:
            chamados.append(name))
    scan_engine.run_full_scan({})
    assert chamados == []


def test_scan_item_nao_quebra_com_diff_pct_none(monkeypatch):
    """Achado ao vivo (2026-10-26): quando a mediana não vem (item sem
    histórico suficiente), `fair_value_verdict` devolve `diff_pct: None`
    de propósito (não ausente -- a CHAVE existe com valor None).
    `.get("diff_pct", 0)` sozinho não pega esse caso (o default só vale
    pra chave ausente) e `None <= 0` derrubava o scan inteiro do item
    com TypeError. Trava a correção de scan_engine.py:125."""
    monkeypatch.setattr(
        "lodout.steam_api.get_market_overview",
        lambda name: {"lowest": 100.0, "median": None, "volume": None})
    monkeypatch.setattr(
        "lodout.steam_api.get_market_page_data",
        lambda name: {
            "order_book": None, "price_history": [],
            "order_book_approx": False, "meta": {},
        })
    monkeypatch.setattr(
        "lodout.steam_api.fair_value_verdict",
        lambda lowest, median, **kw: {
            "label": "—", "diff_pct": None, "verdict": "unknown",
            "spread_verdict": None, "book_verdict": None,
            "trend_verdict": None,
        })
    monkeypatch.setattr("lodout.signals.record_item_price",
                        lambda *a, **kw: None)
    monkeypatch.setattr("lodout.signals.record_item_volume",
                        lambda *a, **kw: None)
    monkeypatch.setattr("lodout.signals.record_item_supply",
                        lambda *a, **kw: None)

    resultado = scan_engine.scan_item("Item Sem Mediana")
    assert resultado is not None
    assert resultado["verdict_ok"] is True  # None tratado como 0 <= 0


def test_facas_e_luvas_usam_nome_de_mercado_com_estrela():
    # Sem o "★ " a listing page não existe: as 28 facas/luvas voltavam
    # vazias em todo ciclo e as categorias apareciam sem nenhum item.
    from lodout import scan_targets

    for cat in ("Facas", "Luvas"):
        for nome in scan_targets.SCAN_BY_CATEGORY[cat]:
            assert nome.startswith("★ "), nome


def test_dragon_king_usa_nome_de_mercado_real():
    from lodout import cases, scan_targets

    nome = "M4A4 | 龍王 (Dragon King) (Minimal Wear)"
    assert nome in scan_targets.SCAN_BY_CATEGORY["Rifles"]
    assert cases.case_status(nome)["case"] == "Chroma Case"


# ── disjuntor durante o ciclo (2026-11-13) ───────────────────

def _sleep_que_fecha_disjuntor(monkeypatch, dormidas):
    """time.sleep falso: registra e, se for a espera do disjuntor,
    "passa o tempo" fechando-o."""
    from lodout import steam_api

    def _sleep(s):
        dormidas.append(s)
        if s >= 30:  # espera do disjuntor (>= 1 min), não a pausa entre itens
            steam_api._rate_limit_state.clear()

    monkeypatch.setattr(scan_engine.time, "sleep", _sleep)


def test_run_full_scan_espera_disjuntor_em_vez_de_pular(monkeypatch):
    from lodout import steam_api
    dormidas = []
    _sleep_que_fecha_disjuntor(monkeypatch, dormidas)
    chamados = []
    tentativas = {"B": 0}

    def _fake(name, category=None, price_cache=None):
        chamados.append(name)
        if name == "B" and tentativas["B"] == 0:
            tentativas["B"] += 1
            steam_api._registrar_rate_limit("market_listings")
            return None
        return {"name": name, "score": 50}

    monkeypatch.setattr(scan_engine, "scan_item", _fake)
    falhas = []
    progresso = []
    res = scan_engine.run_full_scan({"Facas": ["A", "B", "C"]},
                                    on_progress=progresso.append,
                                    falhas=falhas)
    # C não foi pulado; B voltou no fim, depois da pausa.
    assert chamados == ["A", "B", "C", "B"]
    assert sorted(r["name"] for r in res) == ["A", "B", "C"]
    assert falhas == []
    assert any(s >= 50 for s in dormidas)
    assert any("Steam pediu pausa" in m for m in progresso)
    assert "Repetindo depois da pausa: B" in progresso


def test_run_full_scan_item_que_falha_de_novo_vira_falha(monkeypatch):
    from lodout import steam_api
    _sleep_que_fecha_disjuntor(monkeypatch, [])

    def _fake(name, category=None, price_cache=None):
        if name == "B":
            steam_api._registrar_rate_limit("priceoverview")
            return None
        return {"name": name, "score": 50}

    monkeypatch.setattr(scan_engine, "scan_item", _fake)
    falhas = []
    scan_engine.run_full_scan({"Facas": ["A", "B"]}, falhas=falhas)
    assert falhas == ["B"]


def test_run_full_scan_sem_resultado_sem_429_nao_repete(monkeypatch):
    chamados = []
    monkeypatch.setattr(
        scan_engine, "scan_item",
        lambda name, category=None, price_cache=None:
            chamados.append(name) or None)
    falhas = []
    scan_engine.run_full_scan({"Facas": ["A", "B"]}, falhas=falhas)
    assert chamados == ["A", "B"]
    assert falhas == ["A", "B"]


def test_run_full_scan_bloqueio_longo_encerra_ciclo(monkeypatch):
    monkeypatch.setattr(scan_engine, "_cooldown_scan_s",
                        lambda: scan_engine._ESPERA_DISJUNTOR_MAX_S + 1)
    chamados = []
    monkeypatch.setattr(
        scan_engine, "scan_item",
        lambda name, category=None, price_cache=None:
            chamados.append(name) or {"name": name, "score": 1})
    monkeypatch.setattr(scan_engine.time, "sleep",
                        lambda s: (_ for _ in ()).throw(
                            AssertionError("não devia dormir o bloqueio")))
    falhas = []
    progresso = []
    res = scan_engine.run_full_scan({"Facas": ["A", "B"]},
                                    on_progress=progresso.append,
                                    falhas=falhas)
    assert res == [] and chamados == []
    assert falhas == ["A", "B"]
    assert any("ciclo encerrado" in m for m in progresso)


def test_run_full_scan_relatorio_marca_encerrou_por_429(monkeypatch):
    monkeypatch.setattr(scan_engine, "_cooldown_scan_s",
                        lambda: scan_engine._ESPERA_DISJUNTOR_MAX_S + 1)
    monkeypatch.setattr(
        scan_engine, "scan_item",
        lambda name, category=None, price_cache=None:
            {"name": name, "score": 1})
    monkeypatch.setattr(scan_engine.time, "sleep",
                        lambda s: (_ for _ in ()).throw(
                            AssertionError("não devia dormir o bloqueio")))
    rel = {}
    assert scan_engine.run_full_scan({"Facas": ["A", "B"]},
                                     relatorio=rel) == []
    assert rel["encerrou_por_429"] is True
    assert rel["pausas_429"] == 1


def test_scan_item_marca_momento_da_coleta(monkeypatch):
    _mock_steam_ok(monkeypatch)
    r = scan_engine.scan_item("X")
    assert r is not None and r["coletado_em"] > 0


def test_run_full_scan_relatorio_e_ritmo(monkeypatch):
    from lodout import steam_api
    monkeypatch.setattr(steam_api, "RATE_LIMIT_DELAY_S", 2.0)
    dormidas = []
    _sleep_que_fecha_disjuntor(monkeypatch, dormidas)

    def _fake(name, category=None, price_cache=None):
        if name == "Sem":
            return None
        if name == "Bloq":
            steam_api._registrar_rate_limit("priceoverview")
            return None
        return {"name": name, "score": 1,
                "_sombra": {"best_ask": 1000, "compras_24h": 10,
                            "lowest_overview": 10.0, "volume_overview": 10}}

    monkeypatch.setattr(scan_engine, "scan_item", _fake)
    rel = {}
    res = scan_engine.run_full_scan({"C": ["A", "Sem", "Bloq", "B"]},
                                    ritmo=1.5, relatorio=rel)
    assert all("_sombra" not in r for r in res)
    assert rel["sem_preco"] == ["Sem"]
    assert rel["pausas_429"] >= 1
    assert rel["comparacao_fontes"]["razao_preco"] == 0.01
    assert rel["comparacao_fontes"]["preco_concorda_pct"] == 100.0
    assert rel["comparacao_fontes"]["razao_volume"] == 1.0
    # Pausa entre itens multiplicada pelo ritmo.
    assert 3.0 in dormidas


def test_run_full_scan_relatorio_atualiza_pausas_durante_o_laco(monkeypatch):
    from lodout import steam_api
    dormidas = []
    _sleep_que_fecha_disjuntor(monkeypatch, dormidas)
    rel = {}
    vistos = []

    def _fake(name, category=None, price_cache=None):
        if name == "Bloq":
            steam_api._registrar_rate_limit("priceoverview")
            return None
        return {"name": name, "score": 1}

    def _progresso(msg):
        vistos.append((msg, rel.get("pausas_429")))

    monkeypatch.setattr(scan_engine, "scan_item", _fake)
    scan_engine.run_full_scan({"C": ["A", "Bloq", "B"]},
                              on_progress=_progresso, relatorio=rel)
    assert any(m.startswith("Steam pediu pausa") and p == 1
               for m, p in vistos)
    assert rel["pausas_429"] == 1


def test_comparar_fontes_mede_discordancia():
    sombras = [
        {"best_ask": 100, "lowest_overview": 1.00},
        {"best_ask": 200, "lowest_overview": 2.00},
        {"best_ask": 300, "lowest_overview": 6.00},  # fora
        {"best_ask": None, "lowest_overview": 5.0},
    ]
    r = scan_engine.comparar_fontes(sombras)
    assert r["itens_preco"] == 3
    assert r["razao_preco"] == 0.01
    assert r["preco_concorda_pct"] == 66.7
    assert r["itens_volume"] == 0 and r["razao_volume"] is None
    assert scan_engine.comparar_fontes([]) is None


def test_fonte_pagina_soma_compras_das_ultimas_24h():
    page = {"price_history": [
        {"time": 1000, "price_median": 1, "purchases": 50},
        {"time": 100000, "price_median": 1, "purchases": 3},
        {"time": 103600, "price_median": 1, "purchases": 4},
    ]}
    f = scan_engine._fonte_pagina(page, {"best_ask": 123}, False)
    assert f == {"best_ask": 123, "compras_24h": 7, "mediana_24h": 1}
    assert scan_engine._fonte_pagina(page, {"best_ask": 1}, True) is None


# ── throttle silencioso e variantes ──────────────────────────

def _res(name, sem_hist=False):
    return {"name": name, "score": 1, "_sem_historico": sem_hist}


def test_tres_paginas_seguidas_sem_historico_viram_pausa(monkeypatch):
    from lodout import steam_api
    dormidas = []
    _sleep_que_fecha_disjuntor(monkeypatch, dormidas)
    tentativas = {}

    def _fake(name, category=None, price_cache=None):
        tentativas[name] = tentativas.get(name, 0) + 1
        # Primeira passada de B, C, D: throttle silencioso.
        return _res(name, sem_hist=name in "BCD" and tentativas[name] == 1)

    monkeypatch.setattr(scan_engine, "scan_item", _fake)
    rel = {}
    progresso = []
    res = scan_engine.run_full_scan(
        {"C": ["A", "B", "C", "D", "E"]}, relatorio=rel,
        on_progress=progresso.append,
        tinham_historico={"A", "B", "C", "D", "E"})
    assert rel["throttle_silencioso"] == 1
    assert tentativas == {"A": 1, "B": 2, "C": 2, "D": 2, "E": 1}
    assert sorted(r["name"] for r in res) == ["A", "B", "C", "D", "E"]
    assert all("_sem_historico" not in r for r in res)
    assert any("bloqueio silencioso" in m for m in progresso)
    assert any(s >= 30 for s in dormidas)


def test_sem_historico_isolado_e_genuino(monkeypatch):
    chamados = []

    def _fake(name, category=None, price_cache=None):
        chamados.append(name)
        return _res(name, sem_hist=name in ("B", "C"))

    monkeypatch.setattr(scan_engine, "scan_item", _fake)
    rel = {}
    res = scan_engine.run_full_scan({"C": ["A", "B", "C", "D"]},
                                    relatorio=rel,
                                    tinham_historico={"A", "B", "C", "D"})
    assert rel["throttle_silencioso"] == 0
    assert chamados == ["A", "B", "C", "D"]
    assert [r["name"] for r in res] == ["A", "B", "C", "D"]


def test_item_novo_sem_historico_nao_conta(monkeypatch):
    monkeypatch.setattr(scan_engine, "scan_item",
                        lambda name, category=None, price_cache=None:
                            _res(name, sem_hist=True))
    rel = {}
    res = scan_engine.run_full_scan({"C": ["N1", "N2", "N3", "N4"]},
                                    relatorio=rel, tinham_historico=set())
    assert rel["throttle_silencioso"] == 0 and len(res) == 4


def test_suspeitos_no_fim_da_lista_entram(monkeypatch):
    monkeypatch.setattr(scan_engine, "scan_item",
                        lambda name, category=None, price_cache=None:
                            _res(name, sem_hist=name != "A"))
    res = scan_engine.run_full_scan({"C": ["A", "B", "C"]},
                                    tinham_historico={"A", "B", "C"})
    assert [r["name"] for r in res] == ["A", "B", "C"]


def test_resumo_variantes_ordena_e_resume():
    page = {"variants": {
        "AK-47 | Redline (Field-Tested)": [{"time": 1, "price_median": 9}],
        "StatTrak™ AK-47 | Redline (Minimal Wear)": [
            {"time": 100000, "price_median": 80.0, "purchases": 2},
            {"time": 90000, "price_median": 70.0, "purchases": 5},
            {"time": 1000, "price_median": 50.0, "purchases": 99}],
        "AK-47 | Redline (Minimal Wear)": [
            {"time": 50, "price_median": 40.5, "purchases": 1}],
        "AK-47 | Redline (Battle-Scarred)": [{"time": 5, "price_median": None}],
    }}
    v = scan_engine._resumo_variantes("AK-47 | Redline (Field-Tested)", page)
    assert [x["name"] for x in v] == [
        "AK-47 | Redline (Minimal Wear)",
        "StatTrak™ AK-47 | Redline (Minimal Wear)"]
    assert v[1] == {"name": "StatTrak™ AK-47 | Redline (Minimal Wear)",
                    "mediana": 80.0, "ts": 100000, "compras_24h": 7}
    assert scan_engine._resumo_variantes("X", None) == []


def test_run_full_scan_pula_ja_coletados_e_avisa_resultado(monkeypatch):
    chamados = []
    monkeypatch.setattr(
        scan_engine, "scan_item",
        lambda name, category=None, price_cache=None:
            chamados.append(name) or {"name": name, "score": 1,
                                      "_sombra": {"x": 1}})
    recebidos = []
    progresso = []
    scan_engine.run_full_scan({"C": ["A", "B", "C"]}, pular={"A"},
                              on_resultado=recebidos.append,
                              on_progress=progresso.append)
    assert chamados == ["B", "C"]
    assert [r["name"] for r in recebidos] == ["B", "C"]
    assert all("_sombra" not in r for r in recebidos)
    assert progresso == ["[1/2] B", "[2/2] C"]


def test_run_full_scan_aborta_quando_steam_fora(monkeypatch):
    chamados = []
    monkeypatch.setattr(
        scan_engine, "scan_item",
        lambda name, category=None, price_cache=None:
            chamados.append(name) or None)
    nomes = [f"I{i}" for i in range(30)]
    rel, falhas, progresso = {}, [], []
    res = scan_engine.run_full_scan({"C": nomes}, relatorio=rel,
                                    falhas=falhas,
                                    on_progress=progresso.append)
    assert res == []
    assert chamados == nomes[:scan_engine._ABORTA_SEM_NADA]
    assert rel["abortado"] is True
    assert falhas == nomes
    assert any("Steam fora do ar" in m for m in progresso)


def test_run_full_scan_falhas_depois_de_um_sucesso_nao_abortam(monkeypatch):
    chamados = []

    def _fake(name, category=None, price_cache=None):
        chamados.append(name)
        return {"name": name, "score": 1} if name == "I0" else None

    monkeypatch.setattr(scan_engine, "scan_item", _fake)
    nomes = [f"I{i}" for i in range(15)]
    rel = {}
    scan_engine.run_full_scan({"C": nomes}, relatorio=rel)
    assert chamados == nomes
    assert rel["abortado"] is False


def test_run_full_scan_prioridade_ordena_entre_categorias(monkeypatch):
    chamados = []
    monkeypatch.setattr(
        scan_engine, "scan_item",
        lambda name, category=None, price_cache=None:
            chamados.append(name) or {"name": name, "score": 1})
    scan_engine.run_full_scan(
        {"A": ["a1", "a2"], "B": ["b1", "b2"]},
        prioridade={"b2": -90, "a2": -80, "b1": -10})
    assert chamados == ["b2", "a2", "b1", "a1"]


# ── modo 1 requisição por item (fonte="pagina") ──────────────

def _pagina(approx=False, ask=12345):
    return {
        "order_book": {"best_ask": ask},
        "order_book_approx": approx,
        "price_history": [
            {"time": 1000, "price_median": 999.0, "purchases": 50},  # >24h
            {"time": 100000, "price_median": 120.0, "purchases": 1},
            {"time": 100500, "price_median": 100.0, "purchases": 5},
            {"time": 101000, "price_median": 110.0, "purchases": 2},
        ],
    }


def test_overview_da_pagina_converte_e_resume_24h():
    o = scan_engine._overview_da_pagina(_pagina(), 0.01)
    assert o == {"lowest": 123.45, "median": 100.0, "volume": 8}
    assert scan_engine._overview_da_pagina(_pagina(approx=True), 0.01) is None
    assert scan_engine._overview_da_pagina(_pagina(ask=None), 0.01) is None
    assert scan_engine._overview_da_pagina(None, 0.01) is None


def test_scan_item_modo_pagina_faz_uma_requisicao(monkeypatch):
    _mock_steam_ok(monkeypatch)
    chamadas = []
    monkeypatch.setattr("lodout.steam_api.get_market_overview",
                        lambda name: chamadas.append("overview") or None)
    monkeypatch.setattr("lodout.steam_api.get_market_page_data",
                        lambda name: chamadas.append("pagina") or _pagina())
    r = scan_engine.scan_item("X", fonte="pagina", fator_preco=0.01)
    assert chamadas == ["pagina"]
    assert r["price"] == 123.45 and r["volume"] == 8


def test_scan_item_usa_variante_em_cache_e_busca_so_o_preco(monkeypatch):
    """Página de um desgaste irmão em cache: não busca a página de novo,
    mas busca o preço de agora (priceoverview), como no book aproximado."""
    import time
    import pytest
    from lodout import steam_api
    monkeypatch.setattr(
        "lodout.steam_api.fair_value_verdict",
        lambda lowest, median, **kw: {
            "label": "COMPRA", "diff_pct": -5,
            "spread_verdict": "tight", "book_verdict": "buyer_dominant",
            "trend_verdict": "rising",
        })
    monkeypatch.setattr("lodout.signals.record_item_price", lambda *a, **kw: None)
    monkeypatch.setattr("lodout.signals.record_item_volume", lambda *a, **kw: None)
    monkeypatch.setattr("lodout.signals.record_item_supply", lambda *a, **kw: None)

    steam_api._PAGE_CACHE["AK-47 | Redline (Minimal Wear)"] = (
        time.time(),
        {
            "price_history": [
                {"time": time.time() - 3600, "price_median": 135.0, "purchases": 5},
                {"time": time.time() - 1800, "price_median": 140.0, "purchases": 3},
            ],
            "variants": {},
            "order_book": {"best_bid": 13000, "best_ask": 14500, "buy_count": 10, "sell_count": 8},
            "order_book_approx": True,
            "meta": {"rarity_id": "Rarity_Covert_Weapon", "name_color": "eb4b4b"},
        },
    )

    chamadas = []
    monkeypatch.setattr("lodout.steam_api.get_market_overview",
                        lambda name, **kw: chamadas.append(name) or
                        {"lowest": 142.5, "median": 139.0, "volume": 11})

    def _pagina_bloqueada(*args, **kwargs):
        raise AssertionError("Não deveria buscar a página de novo")

    monkeypatch.setattr("lodout.steam_api._MARKET_LISTING_URL", "http://bloqueado/{name}")
    monkeypatch.setattr("lodout.steam_api.em_cooldown", _pagina_bloqueada)

    r = scan_engine.scan_item("AK-47 | Redline (Minimal Wear)")
    assert chamadas == ["AK-47 | Redline (Minimal Wear)"]
    assert r is not None
    assert r["name"] == "AK-47 | Redline (Minimal Wear)"
    # Preço de agora (menor anúncio), não o último ponto do histórico.
    assert r["price"] == 142.5 and r["derived_price"] is False
    assert r["median"] == 139.0 and r["volume"] == 11
    assert r["score"] > 0


def test_scan_item_modo_pagina_book_aproximado_usa_overview(monkeypatch):
    _mock_steam_ok(monkeypatch)
    chamadas = []
    monkeypatch.setattr(
        "lodout.steam_api.get_market_overview",
        lambda name: chamadas.append("overview") or {
            "lowest": 50.0, "median": 55.0, "volume": 3})
    monkeypatch.setattr(
        "lodout.steam_api.get_market_page_data",
        lambda name: chamadas.append("pagina") or _pagina(approx=True))
    r = scan_engine.scan_item("X", fonte="pagina", fator_preco=0.01)
    assert chamadas == ["pagina", "overview"]
    assert r["price"] == 50.0


def test_run_full_scan_repassa_fonte_so_quando_pagina(monkeypatch):
    recebidos = []

    def _fake(name, category=None, price_cache=None, **kw):
        recebidos.append(kw)
        return {"name": name, "score": 1}

    monkeypatch.setattr(scan_engine, "scan_item", _fake)
    scan_engine.run_full_scan({"C": ["A"]})
    scan_engine.run_full_scan({"C": ["B"]}, fonte="pagina", fator_preco=0.01)
    assert recebidos == [{}, {"fonte": "pagina", "fator_preco": 0.01}]


def test_comparar_fontes_mede_mediana():
    sombras = [
        {"median_overview": 100.0, "mediana_24h": 101.0},
        {"median_overview": 50.0, "mediana_24h": 50.0},
        {"median_overview": 10.0, "mediana_24h": 20.0},  # fora
    ]
    r = scan_engine.comparar_fontes(sombras)
    assert r["itens_mediana"] == 3
    assert r["razao_mediana"] == 1.01
    assert r["mediana_concorda_pct"] == 66.7


def test_fonte_pagina_inclui_mediana_24h():
    f = scan_engine._fonte_pagina(_pagina(), {"best_ask": 1}, False)
    assert f["mediana_24h"] == 100.0


def test_comparar_fontes_separa_mediana_por_liquidez():
    sombras = [
        {"name": "Liquido", "median_overview": 10.0, "mediana_24h": 10.1,
         "volume_overview": 500},
        {"name": "Medio", "median_overview": 10.0, "mediana_24h": 10.0,
         "volume_overview": 40},
        {"name": "Parado", "median_overview": 10.0, "mediana_24h": 14.0,
         "volume_overview": 2},
        {"name": "Parado2", "median_overview": 10.0, "mediana_24h": 10.0,
         "volume_overview": 3},
    ]
    r = scan_engine.comparar_fontes(sombras)
    faixas = r["mediana_por_liquidez"]
    assert faixas["alta"] == {"itens": 1, "concorda_pct": 100.0}
    assert faixas["media"] == {"itens": 1, "concorda_pct": 100.0}
    assert faixas["baixa"] == {"itens": 2, "concorda_pct": 50.0}
    assert r["mediana_divergentes"] == [
        {"name": "Parado", "vendas_24h": 2, "razao": 1.386,
         "idade_ultimo_ponto_h": None}]




def test_scan_item_fator_todos_os_periodos_usa_media_do_dia(monkeypatch):
    # 2026-11-14: o fator "Caindo/Subindo em todos os períodos" da nota
    # passou a comparar médias do dia. Preço subindo há 100 dias com uma
    # única venda avulsa 20% mais barata no fim não pode virar "Caindo em
    # todos os períodos" (era o que acontecia com o ponto horário isolado).
    t0 = 1_790_000_000 - (1_790_000_000 % 86400)
    hist = [{"time": t0 + h * 3600, "price_median": 100 + h * 0.01, "purchases": 1}
            for h in range(100 * 24)]
    hist[-1] = dict(hist[-1], price_median=hist[-2]["price_median"] * 0.8)
    _mock_steam_ok(monkeypatch, price_history=hist)
    r = scan_engine.scan_item("AK-47 | Redline (Field-Tested)")
    rotulos = [b["label"] for b in r["breakdown"]]
    assert not any("Caindo em todos os períodos" in l for l in rotulos)


def test_comparar_fontes_mede_quantas_notas_mudariam_so_com_a_pagina():
    # 2026-11-15: a trava do modo de 1 consulta exige mediana a até 5%;
    # a medida que decide é quanto a NOTA mudaria.
    sombras = [
        {"name": "Igual", "nota_overview": 70, "nota_pagina": 70},
        {"name": "Pouco", "nota_overview": 60, "nota_pagina": 63},
        {"name": "Muito", "nota_overview": 50, "nota_pagina": 62},
        {"name": "Sem", "nota_overview": 40},
        {"name": "X", "lowest_overview": 10.0, "best_ask": 1000},
    ]
    r = scan_engine.comparar_fontes(sombras)["nota_com_pagina"]
    assert r["itens"] == 3 and r["mudariam"] == 2
    assert r["mais_de_5_pontos"] == 1
    assert r["diferenca_media"] == 5.0
    assert r["maiores"][0] == {"name": "Muito", "de": 50, "para": 62}


def test_scan_item_calcula_nota_so_com_a_pagina_em_sombra(monkeypatch):
    t0 = 1_790_000_000
    hist = [{"time": t0 + h * 3600, "price_median": 100.0, "purchases": 2}
            for h in range(48)]
    _mock_steam_ok(monkeypatch, price_history=hist)
    monkeypatch.setattr(
        "lodout.steam_api.get_market_page_data",
        lambda name: {"order_book": {"spread": 5, "buy_count": 10,
                                     "sell_count": 20, "best_ask": 10000},
                      "price_history": hist, "order_book_approx": False,
                      "meta": {}})
    r = scan_engine.scan_item("AK-47 | Redline (Field-Tested)")
    sombra = r["_sombra"]
    assert sombra["nota_overview"] == r["score"]
    assert isinstance(sombra["nota_pagina"], int)
    assert sombra["idade_ultimo_ponto_h"] is not None


def test_scan_item_guarda_revenda_historica(monkeypatch):
    t0 = 1_700_000_000
    hist = [{"time": t0 + d * 86400, "price_median": 100.0, "purchases": 3}
            for d in range(500)]
    _mock_steam_ok(monkeypatch, price_history=hist)
    r = scan_engine.scan_item("AK-47 | Redline (Field-Tested)")
    assert r["revenda_historica"]["30"] == {"pct": 0, "n": 365}


def test_guarda_a_copia_da_pagina_1x_por_dia(monkeypatch):
    # A cópia da página (histórico completo) alimenta o backtest diário.
    # O cálculo de nota com a cópia (rodízio em sombra) foi desligado em
    # 2026-11-16: a nota mudava demais com cópias de horas atrás.
    import shutil
    from lodout import _paths
    shutil.rmtree(_paths.DATA_DIR / "rodizio_paginas", ignore_errors=True)
    t0 = 1_790_000_000
    hist = [{"time": t0 + h * 3600, "price_median": 100.0, "purchases": 2}
            for h in range(48)]
    _mock_steam_ok(monkeypatch, price_history=hist)
    agora = [2_000_000_000.0]
    monkeypatch.setattr(scan_engine.time, "time", lambda: agora[0])
    nome = "AK-47 | Redline (Field-Tested)"
    r1 = scan_engine.scan_item(nome)
    assert "nota_rodizio" not in r1["_sombra"]
    assert scan_engine._ler_pagina_guardada(nome)[0] == agora[0]
    agora[0] += 6 * 3600
    scan_engine.scan_item(nome)
    # Renova só depois de 24 h.
    assert scan_engine._ler_pagina_guardada(nome)[0] == agora[0] - 6 * 3600
    agora[0] += 19 * 3600
    scan_engine.scan_item(nome)
    assert scan_engine._ler_pagina_guardada(nome)[0] == agora[0]
