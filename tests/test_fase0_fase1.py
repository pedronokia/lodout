"""Testes da Fase 0 (histórico diário + métricas leves) e Fase 1
(gráfico duplo preço+nota 7/30/90d, alertas locais sem login, atalho de
favoritos e filtros de arma e preço mínimo)."""
from __future__ import annotations

import json
import time
import urllib.parse

import pytest

from lodout import _paths
from lodout.public_site import charts, notas_historico, server, visits


@pytest.fixture
def ambiente_isolado(tmp_path, monkeypatch):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(visits, "_DEFAULT_PATH", None)
    visits.limpar_cache()
    notas_historico._INICIALIZADOS.clear()
    notas_historico._ULTIMO_DIARIO = None
    now = time.time()

    scan = {
        "ts": now - 3600,
        "results": [
            {
                "name": "AK-47 | Slate (Field-Tested)",
                "price": 18.50,
                "score": 82,
                "category": "Rifles",
                "pump_risk": {"level": "low"},
                "liquidity_depth": {"band": "high", "label": "Alta"},
                "breakdown": [
                    {"factor": "book", "delta": 16, "label": "Mais gente querendo comprar"},
                    {"factor": "case", "delta": 16, "label": "Caixa descontinuada"},
                ],
                "reasons": ["Mais gente querendo comprar", "Caixa descontinuada"],
            },
            {
                "name": "M4A1-S | Emphorosaur-S (Minimal Wear)",
                "price": 13.50,
                "score": 76,
                "category": "Rifles",
                "pump_risk": {"level": "low"},
                "liquidity_depth": {"band": "medium", "label": "Média"},
                "breakdown": [
                    {"factor": "book", "delta": 14, "label": "Mais gente querendo comprar"},
                ],
                "reasons": ["Mais gente querendo comprar"],
            },
            {
                "name": "AWP | Atheris (Field-Tested)",
                "price": 29.90,
                "score": 68,
                "category": "Rifles",
                "pump_risk": {"level": "low"},
                "liquidity_depth": {"band": "high", "label": "Alta"},
                "breakdown": [],
                "reasons": [],
            },
            {
                "name": "Kilowatt Case",
                "price": 4.20,
                "score": 60,
                "category": "Caixas",
                "pump_risk": {"level": "low"},
                "liquidity_depth": {"band": "high", "label": "Alta"},
                "breakdown": [],
                "reasons": [],
            },
        ],
    }
    (tmp_path / "scanner_last.json").write_text(json.dumps(scan), encoding="utf-8")
    monkeypatch.setattr(server.scan_store, "load_last_scan", lambda: scan)

    # Histórico real de preços (item_history.json) para AK-47 (5 dias) e só 1 ponto para AWP
    hist = {
        "AK-47 | Slate (Field-Tested)": [
            # Dias seguidos (12/12): com 2 dias de intervalo, a regra de
            # "linha para em dia sem coleta" (charts.lacunas_de_coleta)
            # deixava só pontos soltos entre 00h e 01h de Brasília.
            {"ts": now - 3 * 86400, "price": 16.00},
            {"ts": now - 2 * 86400, "price": 17.20},
            {"ts": now - 1 * 86400, "price": 18.50},
        ],
        "AWP | Atheris (Field-Tested)": [
            {"ts": now - 1 * 86400, "price": 29.90},
        ],
    }
    (tmp_path / "item_history.json").write_text(json.dumps(hist), encoding="utf-8")
    monkeypatch.setattr(server.signals, "load_item_history", lambda nome, *a, **k: hist.get(nome, []))

    # Pontos reais de nota no SQLite (3 dias para AK-47)
    for dias_atras, nota in ((3, 70), (2, 75), (1, 82)):
        notas_historico.gravar_snapshot({
            "ts": now - dias_atras * 86400,
            "items": [{"name": "AK-47 | Slate (Field-Tested)", "score": nota, "position": 1}],
        })

    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client(), tmp_path, scan


def test_fase0_snapshot_diario_e_historico_combinado(ambiente_isolado):
    _client, _tmp, scan = ambiente_isolado
    gravados = notas_historico.registrar_snapshot_diario(scan)
    assert gravados == 4
    # Segunda chamada com o mesmo ts é idempotente (zero escrita repetida)
    assert notas_historico.registrar_snapshot_diario(scan) == 0

    pontos = notas_historico.historico_combinado(
        "AK-47 | Slate (Field-Tested)",
        dias=30,
        price_hist=json.loads((_tmp / "item_history.json").read_text())["AK-47 | Slate (Field-Tested)"],
    )
    assert len(pontos) >= 3
    assert all(p["day"] for p in pontos)
    # Último dia gravado no snapshot diário carrega os motivos
    com_motivos = [p for p in pontos if p.get("motivos")]
    assert com_motivos
    assert com_motivos[-1]["motivos"][0]["factor"] == "book"


def test_fase0_metricas_leves_aberturas_e_retorno(ambiente_isolado):
    client, _tmp, _scan = ambiente_isolado
    # Abertura de página de item registra contagem anônima (com UA de navegador)
    nome = "AK-47 | Slate (Field-Tested)"
    r = client.get(
        f"/item/{urllib.parse.quote(nome)}",
        headers={"User-Agent": "Mozilla/5.0 Chrome/120.0"},
    )
    assert r.status_code == 200
    top = visits.itens_mais_abertos(dias=7, limite=5)
    assert top and top[0][0] == nome and top[0][1] == 1

    # Prefetch não conta
    client.get(
        f"/item/{urllib.parse.quote(nome)}",
        headers={"User-Agent": "Mozilla/5.0", "Sec-Purpose": "prefetch"},
    )
    assert visits.itens_mais_abertos(dias=7, limite=5)[0][1] == 1

    # Endpoint /api/retorno conta retorno anônimo em 7 dias
    assert visits.retornos_7d(7) == 0
    resp = client.post("/api/retorno", json={})
    assert resp.status_code == 200
    assert resp.get_json() == {"ok": True}
    assert visits.retornos_7d(7) == 1


def test_fase1_grafico_duplo_svg_e_pagina_item(ambiente_isolado):
    client, _tmp, _scan = ambiente_isolado
    # Menos de 2 pontos -> retorna vazio (não inventa dados)
    assert charts.dual_history_chart_svg([{"day": "2026-12-01", "label": "01/12", "price": 10.0, "score": 70}]) == ""

    nome = "AK-47 | Slate (Field-Tested)"
    for periodo in (7, 30, 90):
        r = client.get(f"/item/{urllib.parse.quote(nome)}?periodo={periodo}")
        assert r.status_code == 200
        html = r.get_data(as_text=True)
        assert "Histórico de preço e nota" in html
        assert "grafico-duplo" in html
        assert "grafico-duplo-linha-preco" in html
        assert "grafico-duplo-linha-nota" in html
        assert 'style="' not in html
        # Mantém tudo o que já existia na página do item
        assert "Por quê" in html
        assert "Alerta neste navegador" in html
        assert "data-alerta-local-form" in html

    # Item com poucos pontos mostra mensagem honesta em vez de inventar gráfico
    r_curto = client.get(f"/item/{urllib.parse.quote('Kilowatt Case')}?periodo=7")
    assert r_curto.status_code == 200
    html_curto = r_curto.get_data(as_text=True)
    assert "aparece quando houver histórico suficiente" in html_curto


def test_fase1_api_resumo_itens_e_filtros_arma_preco_min(ambiente_isolado):
    client, _tmp, _scan = ambiente_isolado
    r_api = client.get(
        "/api/resumo-itens?nome=AK-47%20%7C%20Slate%20(Field-Tested)&nome=Inexistente"
    )
    assert r_api.status_code == 200
    data = r_api.get_json()
    assert "AK-47 | Slate (Field-Tested)" in data["itens"]
    assert data["itens"]["AK-47 | Slate (Field-Tested)"]["score"] == 82
    assert data["itens"]["AK-47 | Slate (Field-Tested)"]["price"] == 18.5
    assert "Inexistente" not in data["itens"]

    # Home tem botões visíveis de Filtros e Favoritos + dropdown de Arma
    r_home = client.get("/catalogo")
    assert r_home.status_code == 200
    html_home = r_home.get_data(as_text=True)
    assert 'id="botao-filtros-barra"' in html_home
    assert 'id="botao-favoritos-barra"' in html_home
    assert 'name="arma"' in html_home
    assert 'name="preco_min"' in html_home
    assert 'id="banner-alertas-locais"' in html_home

    # Filtro por arma
    r_arma = client.get("/catalogo?arma=AK-47")
    assert r_arma.status_code == 200
    html_arma = r_arma.get_data(as_text=True)
    assert "AK-47 | Slate" in html_arma
    assert "Emphorosaur-S" not in html_arma
    assert "Arma:" in html_arma

    # Filtro por faixa de preço (preco_min + preco_max)
    r_faixa = client.get("/catalogo?preco_min=15&preco_max=25")
    assert r_faixa.status_code == 200
    html_faixa = r_faixa.get_data(as_text=True)
    assert "AK-47 | Slate" in html_faixa
    assert "Emphorosaur-S" not in html_faixa
    assert "AWP | Atheris" not in html_faixa
    assert "Preço mínimo:" in html_faixa


def test_rodape_tem_link_de_donate_com_coracao(ambiente_isolado):
    client, _tmp, _scan = ambiente_isolado
    html = client.get("/").get_data(as_text=True)
    assert "https://steamcommunity.com/tradeoffer/new/?partner=1724926347&amp;token=BF-doIBi" in html
    assert "rodape-donate" in html
    assert "Doação" in html
    assert "M28 49.4" in html
