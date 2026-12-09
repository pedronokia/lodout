"""Pessoas únicas por mês (08/12): sem cookie, sem IP guardado, sal do mês
apagado na virada; base do pedido de afiliado do CSFloat."""
from __future__ import annotations

import sqlite3

import pytest

from lodout.public_site import visits
from lodout.public_site.server import create_app


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()

NAV = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1"
NAV2 = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0 Safari/537.36"
DIA = 86400
# 2026-12-08 15:00 UTC (12:00 em Brasília)
AGORA = 1796742000.0


def test_conta_pessoa_uma_vez_por_dia_e_por_mes(tmp_path):
    db = tmp_path / "visitas.sqlite3"
    for _ in range(3):
        assert visits.registrar_unico("200.1.1.1", NAV, path=db, now=AGORA)
    visits.registrar_unico("200.1.1.2", NAV, path=db, now=AGORA)
    visits.registrar_unico("200.1.1.1", NAV2, path=db, now=AGORA)
    visits.registrar_unico("200.1.1.1", NAV, path=db, now=AGORA + DIA)
    r = visits.pessoas_unicas(path=db, now=AGORA + DIA)
    assert r["mes_atual"] == {"mes": "2026-12", "pessoas": 3}
    assert r["por_dia"] == [("2026-12-08", 3), ("2026-12-09", 1)]


def test_robo_e_sem_ip_nao_contam(tmp_path):
    db = tmp_path / "visitas.sqlite3"
    for ua in ("Googlebot/2.1", "Mozilla/5.0 (compatible; bingbot/2.0)",
               "curl/8.4", "python-httpx/0.27", "", None,
               "Mozilla/5.0 HeadlessChrome/120", "WhatsApp/2.23",
               "Mozilla/5.0 (compatible; Discordbot/2.0)"):
        assert not visits.registrar_unico("200.1.1.1", ua, path=db, now=AGORA)
    assert not visits.registrar_unico(None, NAV, path=db, now=AGORA)
    assert visits.pessoas_unicas(path=db, now=AGORA)["mes_atual"]["pessoas"] == 0


def test_virada_do_mes_apaga_sal_e_codigos_e_guarda_so_a_contagem(tmp_path):
    db = tmp_path / "visitas.sqlite3"
    visits.registrar_unico("200.1.1.1", NAV, path=db, now=AGORA)
    visits.registrar_unico("200.1.1.2", NAV, path=db, now=AGORA)
    janeiro = AGORA + 25 * DIA  # 2027-01-02
    visits.registrar_unico("200.1.1.1", NAV, path=db, now=janeiro)
    conn = sqlite3.connect(db)
    try:
        assert conn.execute("SELECT mes FROM unicos_sal").fetchall() == [("2027-01",)]
        assert conn.execute("SELECT DISTINCT mes FROM unicos_vistos").fetchall() == [("2027-01",)]
        # Nenhum IP em lugar nenhum do banco.
        for (tabela,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'"):
            for linha in conn.execute(f"SELECT * FROM {tabela}"):
                assert not any("200.1.1" in str(v) for v in linha)
    finally:
        conn.close()
    r = visits.pessoas_unicas(path=db, now=janeiro, dias=40)
    assert r["meses"] == [("2026-12", 2)]
    assert r["mes_atual"] == {"mes": "2027-01", "pessoas": 1}
    assert ("2026-12-08", 2) in r["por_dia"] and ("2027-01-02", 1) in r["por_dia"]


def test_sem_banco_devolve_vazio(tmp_path):
    r = visits.pessoas_unicas(path=tmp_path / "nada.sqlite3", now=AGORA)
    assert r["mes_atual"]["pessoas"] == 0 and r["meses"] == [] and r["por_dia"] == []
    assert not (tmp_path / "nada.sqlite3").exists()


def test_pagina_html_conta_e_api_nao(client, monkeypatch):
    chamadas = []
    monkeypatch.setattr(visits, "registrar_unico",
                        lambda ip, ua, **k: chamadas.append((ip, ua)) or True)
    client.get("/", headers={"User-Agent": NAV})
    client.get("/metodo", headers={"User-Agent": NAV})
    client.get("/api/health", headers={"User-Agent": NAV})
    client.get("/robots.txt", headers={"User-Agent": NAV})
    client.get("/nao-existe-xyz", headers={"User-Agent": NAV})
    assert len(chamadas) == 2 and all(ua == NAV for _ip, ua in chamadas)


def test_privacidade_explica_a_contagem(client):
    html = client.get("/privacidade").get_data(as_text=True)
    assert "pessoas diferentes usam o site por mês" in html
    assert "O endereço não é guardado" in html
