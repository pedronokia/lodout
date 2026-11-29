"""Testes de regressão do Pacote G e das correções de 429 no scan/worker."""
from __future__ import annotations

from pathlib import Path

from lodout import _paths, scan_engine, steam_api
from lodout.public_site import (
    oportunidades_alerta,
    visits,
    worker,
    worker_alert,
)


def _reset_cooldowns() -> None:
    steam_api._limpar_rate_limit("priceoverview")
    steam_api._limpar_rate_limit("market_listings")


def test_scan_item_para_em_429_sem_chamar_listing_page(monkeypatch):
    _reset_cooldowns()
    chamou_page = []
    dormidas = []

    def _overview_429(name):
        steam_api._registrar_rate_limit("priceoverview")
        return None

    monkeypatch.setattr(steam_api, "has_cached_page_data", lambda n: False)
    monkeypatch.setattr(steam_api, "get_market_overview", _overview_429)
    monkeypatch.setattr(steam_api, "get_market_page_data", lambda n: chamou_page.append(n))
    monkeypatch.setattr(scan_engine.time, "sleep", lambda s: dormidas.append(s))

    assert scan_engine.scan_item("AK-47 | Redline (Field-Tested)") is None
    assert chamou_page == []
    assert dormidas == []
    _reset_cooldowns()


def test_scan_item_modo_pagina_para_em_429_sem_fallback_overview(monkeypatch):
    _reset_cooldowns()
    chamou_overview = []
    dormidas = []

    def _page_429(name):
        steam_api._registrar_rate_limit("market_listings")
        return None

    monkeypatch.setattr(steam_api, "has_cached_page_data", lambda n: False)
    monkeypatch.setattr(steam_api, "get_market_page_data", _page_429)
    monkeypatch.setattr(steam_api, "get_market_overview", lambda n: chamou_overview.append(n))
    monkeypatch.setattr(scan_engine.time, "sleep", lambda s: dormidas.append(s))

    assert scan_engine.scan_item(
        "AK-47 | Redline (Field-Tested)", fonte="pagina", fator_preco=0.01
    ) is None
    assert chamou_overview == []
    assert dormidas == []
    _reset_cooldowns()


def test_scan_item_e_run_full_scan_respeitam_ritmo_na_pausa_interna(monkeypatch):
    _reset_cooldowns()
    dormidas = []
    monkeypatch.setattr(steam_api, "RATE_LIMIT_DELAY_S", 2.0)
    monkeypatch.setattr(steam_api, "has_cached_page_data", lambda n: False)
    monkeypatch.setattr(steam_api, "get_market_overview", lambda n: None)
    monkeypatch.setattr(steam_api, "get_market_page_data", lambda n: None)
    monkeypatch.setattr(scan_engine.time, "sleep", lambda s: dormidas.append(s))

    scan_engine.scan_item("Item Teste", ritmo=2.0)
    assert dormidas == [4.0]

    # run_full_scan encaminha ritmo para scan_item quando o alvo aceita `ritmo`
    recebidos = []

    def _fake_com_ritmo(name, category=None, ritmo=1.0):
        recebidos.append((name, ritmo))
        return {"name": name, "score": 50}

    monkeypatch.setattr(scan_engine, "scan_item", _fake_com_ritmo)
    scan_engine.run_full_scan({"Cat": ["A"]}, ritmo=1.75)
    assert recebidos == [("A", 1.75)]


def test_espera_apos_ciclo_por_429_aguarda_intervalo_cheio():
    assert worker._espera_apos_ciclo(6.0, 1, por_429=True) == 6.0 * 3600
    assert worker._espera_apos_ciclo(6.0, 2, por_429=True) == 6.0 * 3600
    # Sem 429 continua tentando antes (1h, 2h, 4h)
    assert worker._espera_apos_ciclo(6.0, 1, por_429=False) == 1.0 * 3600
    assert worker._espera_apos_ciclo(6.0, 2, por_429=False) == 2.0 * 3600


def test_manutencao_pos_ciclo_faz_checkpoint_em_visitas_sqlite(tmp_path):
    visits.registrar(tmp_path / "visitas.sqlite3", now=1_700_000_000.0)
    res = worker._manutencao_pos_ciclo(tmp_path)
    assert res["checkpoints"] >= 1


def test_worker_alert_catalogo_404_ja_alertado_nao_mascara_atraso_72h(monkeypatch, tmp_path):
    t0 = 1_800_000_000.0
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK", "https://discord.com/api/webhooks/1/tok")
    monkeypatch.setattr(worker_alert.catalogo, "ligado", lambda: True)
    estado = tmp_path / "cat_alert.json"
    enviados = []
    monkeypatch.setattr(
        worker_alert.discord_notify, "enviar",
        lambda url, msg: enviados.append(msg) or True)

    resumo_estado = {
        "ultima_completa_ts": t0 - 10 * 3600,
        "fim_ultima_rodada_ts": t0 - 60,
        "motivo": "incompleta_404",
        "erros_404_fatias_rodada": 10,
        "itens_ultima": 1000,
    }
    monkeypatch.setattr(worker_alert.catalogo, "resumo", lambda: resumo_estado)

    # 1) Alerta imediato da rodada com 404
    assert worker_alert.verificar_catalogo_e_alertar(now=t0, path=estado) is True
    assert "10 categoria(s)" in enviados[-1]

    # 2) 30h depois: mesma rodada (fim_rodada <= ultimo_alerta), volta completa tem só 40h (<=72h)
    assert worker_alert.verificar_catalogo_e_alertar(now=t0 + 30 * 3600, path=estado) is False

    # 3) 70h depois de t0 (80h sem volta completa > 72h): deve alertar atraso em vez de silenciar!
    assert worker_alert.verificar_catalogo_e_alertar(now=t0 + 70 * 3600, path=estado) is True
    assert "sem completar uma volta há 80h" in enviados[-1]


def test_worker_alert_segue_data_dir_dinamicamente(monkeypatch, tmp_path):
    novo_dir = tmp_path / "alertas_isolados"
    monkeypatch.setattr(_paths, "DATA_DIR", novo_dir)
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK", "https://discord.com/api/webhooks/1/tok")
    monkeypatch.setattr(worker_alert.discord_notify, "enviar", lambda url, msg: True)
    agora = 1_800_000_000.0
    hist = [{"ts": agora - 5 * 3600, "itens": 100}]
    assert worker_alert.verificar_e_alertar(hist, now=agora) is True
    assert (novo_dir / "worker_alert_state.json").exists()


def test_oportunidades_alerta_deduplica_por_nome_quando_dict_foi_copiado():
    # Simula maior_queda com cópia enriquecida com `variacao_pct` (dict != original)
    container = {"name": "Dreams & Nightmares Case", "score": 82, "price": 8.0, "volume": 9000}
    container_queda = {**container, "variacao_pct": -12.5}
    oportunidades = {
        "maior_nota": {"name": "AK-47 | Redline (Field-Tested)", "score": 90, "price": 50.0},
        "maior_queda": container_queda,
        "mais_negociado": container,
        "destaque_container": container,
        "total_analisado": 200,
    }
    payload = oportunidades_alerta.montar_embed(oportunidades)
    fields = payload["embeds"][0]["fields"]
    # Apenas "Maior nota hoje" e "Maior queda recente" — sem duplicar a caixa
    assert len(fields) == 2
    assert [f["name"] for f in fields] == ["Maior nota hoje", "Maior queda recente"]


def test_docker_compose_worker_healthcheck_alerta_e_fonte_pagina():
    raiz = Path(__file__).resolve().parent.parent
    compose = (raiz / "docker-compose.public-site.yml").read_text(encoding="utf-8")
    assert 'test: ["CMD", "test", "-w", "/data"]' in compose
    assert "LODOUT_WORKER_ALERT_HORAS=13" in compose
    assert "LODOUT_SCAN_FONTE=pagina" in compose
