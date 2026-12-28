"""Contagem de pessoas com cookie (28/12): só gente de verdade, com recusa,
sem ligar à conta e com o número só no /admin."""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pytest

from lodout.public_site import rate_limit, visits
from lodout.public_site.server import create_app

NAV = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0 Safari/537.36"}
DIA = 86400
AGORA = 1796742000.0  # 2026-12-08 12:00 em Brasília
STATIC = Path(visits.__file__).parent / "static"


@pytest.fixture
def client():
    rate_limit.reset()
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_conta_uma_vez_por_dia_e_reconhece_quem_volta(tmp_path):
    db = tmp_path / "v.sqlite3"
    ana, bia = visits.nova_visita(AGORA), visits.nova_visita(AGORA)
    for _ in range(3):
        assert visits.registrar_pessoa(ana, path=db, now=AGORA)
    visits.registrar_pessoa(bia, path=db, now=AGORA)
    visits.registrar_pessoa(ana, path=db, now=AGORA + DIA)
    r = visits.pessoas_reais(path=db, now=AGORA + DIA)
    assert r["hoje"] == 1
    assert r["mes_atual"] == {"mes": "2026-12", "pessoas": 2, "voltaram": 1}
    assert r["por_dia"] == [("2026-12-08", 2, 0), ("2026-12-09", 1, 1)]


def test_virada_do_mes_guarda_so_os_totais(tmp_path):
    db = tmp_path / "v.sqlite3"
    ana = visits.nova_visita(AGORA)
    visits.registrar_pessoa(ana, path=db, now=AGORA)
    visits.registrar_pessoa(visits.nova_visita(AGORA), path=db, now=AGORA)
    janeiro = AGORA + 25 * DIA
    visits.registrar_pessoa(ana, path=db, now=janeiro)
    conn = sqlite3.connect(db)
    try:
        assert conn.execute("SELECT mes FROM gente_vistos").fetchall() == [("2027-01",)]
        assert conn.execute("SELECT mes FROM unicos_sal").fetchall() == [("2027-01",)]
        # O código do cookie nunca vai para o banco.
        assert ana[:32] not in "\n".join(conn.iterdump())
    finally:
        conn.close()
    r = visits.pessoas_reais(path=db, now=janeiro, dias=40)
    assert r["meses"] == [("2026-12", 2, 0)]
    assert r["mes_atual"] == {"mes": "2027-01", "pessoas": 1, "voltaram": 1}
    assert ("2026-12-08", 2, 0) in r["por_dia"]


def test_rota_grava_cookie_e_nao_diz_o_numero(client):
    r = client.post("/api/visita", json={}, headers=NAV)
    assert r.get_json() == {"ok": True}
    c = r.headers["Set-Cookie"]
    assert re.match(r"lodout_visita=[0-9a-f]{32}\.\d{4}-\d{2}-\d{2};", c)
    assert "HttpOnly" in c and "SameSite=Lax" in c and f"Max-Age={395 * DIA}" in c
    # 2ª vez no mesmo navegador: não troca o cookie nem soma outra pessoa.
    assert "Set-Cookie" not in client.post("/api/visita", json={}, headers=NAV).headers
    assert visits.pessoas_reais()["mes_atual"]["pessoas"] == 1


def test_recusar_vale_ate_a_pessoa_mudar_de_ideia(client):
    assert "lodout_visita=nao;" in client.post(
        "/api/visita", json={"contar": False}, headers=NAV).headers["Set-Cookie"]
    assert "Set-Cookie" not in client.post("/api/visita", json={}, headers=NAV).headers
    assert visits.pessoas_reais()["mes_atual"]["pessoas"] == 0
    assert "Voltar a contar" in client.get("/cookies").get_data(as_text=True)
    client.post("/api/visita", json={"contar": True}, headers=NAV)
    assert visits.pessoas_reais()["mes_atual"]["pessoas"] == 1
    assert "Não contar este navegador" in client.get("/cookies").get_data(as_text=True).split("<main")[1].split("</main>")[0]
    assert "Voltar a contar" not in client.get("/cookies").get_data(as_text=True)


def test_robo_outro_site_e_admin_nao_contam(client):
    assert "Set-Cookie" not in client.post(
        "/api/visita", json={}, headers={"User-Agent": "Googlebot/2.1"}).headers
    assert client.post("/api/visita", data="x", headers=NAV).status_code == 400
    assert client.post("/api/visita", json={}, headers={
        **NAV, "Sec-Fetch-Site": "cross-site"}).status_code == 400
    import time
    with client.session_transaction() as s:
        s["admin"] = time.time()
    client.post("/api/visita", json={}, headers=NAV)
    assert visits.pessoas_reais()["mes_atual"]["pessoas"] == 0


def test_abrir_paginas_nao_cria_o_cookie(client):
    for rota in ("/", "/mercado", "/privacidade", "/cookies"):
        assert "lodout_visita" not in str(client.get(rota, headers=NAV).headers)


def test_so_conta_com_tempo_e_gesto_e_o_aviso_tem_recusa(client):
    js = (STATIC / "contagem.js").read_text(encoding="utf-8")
    for trecho in ("MINIMO_MS = 10000", "isTrusted", "navigator.webdriver", "visibilityState"):
        assert trecho in js
    html = client.get("/").get_data(as_text=True)
    modelo = html.split('<template id="aviso-contagem">')[1].split("</template>")[0]
    assert 'data-contar="nao"' in modelo and "/cookies" in modelo
    assert "botao-primario" not in modelo


def test_politica_explica_o_cookie(client):
    html = client.get("/cookies").get_data(as_text=True)
    assert "lodout_visita" in html and "13 meses" in html
    assert "Não é ligado à sua conta" in html
    assert "Sem cookie de rastreamento" not in html
