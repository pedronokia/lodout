"""Troca de moeda (07/12): real, dólar e euro pela cotação do Banco Central."""
from __future__ import annotations

import json
import re
import time

import httpx
import pytest

from lodout import _paths, cotacoes, scan_store
from lodout.public_site import catalogo, fmt, server

AGORA = 1_765_000_000.0
NOME = "AK-47 | Redline (Field-Tested)"
_URL = "/item/AK-47%20%7C%20Redline%20%28Field-Tested%29"


# ------------------------------------------------------------------ fmt

def test_brl_mostra_na_moeda_da_visita_e_reais_fica_em_reais():
    assert fmt.brl(43.5) == "R$ 43,50"
    token = fmt.usar_moeda("USD", 5.0)
    try:
        assert fmt.moeda_atual() == "USD"
        assert fmt.brl(43.5) == "US$ 8,70"
        assert fmt.brl(-10) == "−US$ 2,00"
        assert fmt.reais(43.5) == "R$ 43,50"      # encomenda, simulador, conta
        assert fmt.usd(5) == "US$ 5,00"           # dólar original, sem converter
    finally:
        fmt.voltar_moeda(token)
    token = fmt.usar_moeda("EUR", 6.25)
    try:
        assert fmt.brl(12_500) == "€ 2.000,00"
    finally:
        fmt.voltar_moeda(token)
    # Moeda desconhecida ou cotação inválida: real.
    for codigo, taxa in (("JPY", 0.03), ("USD", 0), ("USD", -1)):
        token = fmt.usar_moeda(codigo, taxa)
        try:
            assert fmt.brl(1) == "R$ 1,00"
        finally:
            fmt.voltar_moeda(token)


# ------------------------------------------------------------- cotações

def _resposta(valores, status=200):
    def _get(url, params=None, **kw):
        req = httpx.Request("GET", url)
        moeda = params["@moeda"].strip("'")
        return httpx.Response(status, json={"value": valores.get(moeda, [])}, request=req)
    return _get


def test_cotacao_pega_o_fechamento_do_dia_mais_recente(monkeypatch):
    valores = {
        "USD": [
            {"cotacaoVenda": 5.31, "dataHoraCotacao": "2026-12-03 13:05:00.1", "tipoBoletim": "Fechamento PTAX"},
            {"cotacaoVenda": 5.40, "dataHoraCotacao": "2026-12-04 13:09:23.4", "tipoBoletim": "Fechamento PTAX"},
            {"cotacaoVenda": 5.45, "dataHoraCotacao": "2026-12-04 11:00:00.0", "tipoBoletim": "Intermediário"},
            {"cotacaoVenda": 99.0, "dataHoraCotacao": "2026-12-05 10:00:00.0", "tipoBoletim": "Abertura"},
        ],
        "EUR": [
            {"cotacaoVenda": 6.30, "dataHoraCotacao": "2026-12-04 13:09:23.4", "tipoBoletim": "Fechamento PTAX"},
        ],
    }
    monkeypatch.setattr(cotacoes, "_http_get", _resposta(valores))
    cotacoes.atualizar(agora=AGORA, forcar=True)
    lido = cotacoes.ler(agora=AGORA)
    assert lido["USD"] == {"brl": 5.40, "data": "2026-12-04"}   # 99 é lixo: fora da faixa
    assert lido["EUR"]["brl"] == 6.30


def test_falha_mantem_a_anterior_e_cotacao_velha_some(monkeypatch):
    monkeypatch.setattr(cotacoes, "_http_get", _resposta({"USD": [
        {"cotacaoVenda": 5.4, "dataHoraCotacao": "2026-12-04 13:09:23.4", "tipoBoletim": "Fechamento PTAX"}]}))
    cotacoes.atualizar(agora=AGORA, forcar=True)
    # Antes de 12 h não consulta de novo.
    assert cotacoes.atualizar(agora=AGORA + 3600) is None
    monkeypatch.setattr(cotacoes, "_http_get", _resposta({}, status=503))
    cotacoes.atualizar(agora=AGORA + 13 * 3600)
    assert cotacoes.ler(agora=AGORA + 13 * 3600)["USD"]["brl"] == 5.4
    assert "EUR" not in cotacoes.ler(agora=AGORA)
    # Mais de 10 dias sem cotação nova: a moeda sai do seletor.
    assert cotacoes.ler(agora=AGORA + 11 * 86400) == {}


def test_sem_arquivo_nao_ha_cotacao():
    assert cotacoes.ler() == {}


# ------------------------------------------------------------ no site

def _gravar_cotacoes(usd=5.0, eur=6.0):
    agora = time.time()
    (_paths.DATA_DIR / "cotacoes.json").write_text(json.dumps({
        "USD": {"brl": usd, "data": "2026-12-04 13:09:23.4", "visto": agora},
        "EUR": {"brl": eur, "data": "2026-12-04 13:09:23.4", "visto": agora},
        "ts": agora,
    }))


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "_ADMIN_PASSWORD_HASH", "")
    monkeypatch.setattr(catalogo, "CAMBIO_FIXO", 5.5)
    p = tmp_path / "scanner_last.json"
    scan_store.save_last_scan("Rifles", [{
        "name": NOME, "score": 82, "price": 120.5,
        "pump_risk": {"level": "low"}, "breakdown": [],
        "encomenda": {"maior": 100.0, "pedidos": 42},
    }], path=p)
    original = scan_store.load_last_scan
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: original(path=p))
    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_topo_so_oferece_moeda_com_cotacao(client):
    """07/12 (pedido do usuário): idioma e moeda só no topo; o rodapé não
    tem mais o formulário."""
    body = client.get("/").data.decode("utf-8")
    assert 'class="rodape-moeda"' not in body
    assert 'id="rodape-idioma-campo"' not in body
    assert 'id="menu-exibicao-idioma"' in body      # o idioma aparece sempre
    assert 'id="menu-exibicao-moeda"' not in body   # sem cotação: só real
    _gravar_cotacoes()
    body = client.get("/").data.decode("utf-8")
    assert 'class="rodape-moeda"' not in body
    assert 'id="menu-exibicao-moeda"' in body
    assert "/preferencias?moeda=USD" in body
    assert "/preferencias?moeda=EUR" in body
    # Nome e código, sem símbolo (07/12, pedido do usuário: "R$ trocar
    # para BRL, os demais também").
    assert '<span class="exibicao-rotulo">Dólar</span> <span class="exibicao-codigo-moeda">USD</span>' in body
    assert '<span class="exibicao-rotulo">Euro</span> <span class="exibicao-codigo-moeda">EUR</span>' in body
    assert '<span class="exibicao-rotulo">Real</span> <span class="exibicao-codigo-moeda">BRL</span>' in body
    assert '<span class="exibicao-moeda">BRL</span>' in body
    assert "US$)" not in body.split('class="menu-exibicao"')[1].split("</details>")[0]


def test_escolher_moeda_grava_cookie_e_volta_para_a_pagina(client):
    resp = client.get("/preferencias/moeda?moeda=usd&voltar=/ranking?ver=lista")
    assert resp.status_code == 303
    assert resp.headers["Location"].endswith("/ranking?ver=lista")
    cookie = resp.headers["Set-Cookie"]
    assert "pref_moeda=USD" in cookie and "HttpOnly" in cookie and "SameSite=Lax" in cookie
    # Real apaga o cookie.
    resp = client.get("/preferencias/moeda?moeda=BRL&voltar=/")
    assert "pref_moeda=;" in resp.headers["Set-Cookie"]
    # Moeda desconhecida não grava nada; destino fora do site volta para o início.
    resp = client.get("/preferencias/moeda?moeda=JPY&voltar=//exemplo.com")
    assert "Set-Cookie" not in resp.headers
    assert resp.headers["Location"].endswith("/") and "exemplo.com" not in resp.headers["Location"]
    resp = client.get("/preferencias/moeda?moeda=USD&voltar=https://exemplo.com")
    assert "exemplo.com" not in resp.headers["Location"]


def test_item_em_dolar_com_encomenda_em_reais(client):
    _gravar_cotacoes(usd=5.0)
    client.set_cookie("pref_moeda", "USD")
    body = client.get(_URL).data.decode("utf-8")
    assert "US$ 24,10" in body                      # 120,50 / 5
    assert "Preços convertidos de reais pela cotação do Banco Central de 04/12" in body
    assert re.search(r'moeda=USD[^"]*" rel="nofollow" aria-current="true"', body)
    # JSON-LD continua em reais, como o preço que a Steam brasileira mostra.
    assert '"priceCurrency": "BRL"' in body


def test_api_e_imagem_ficam_em_reais_mesmo_com_dolar_escolhido(client):
    _gravar_cotacoes(usd=5.0)
    client.set_cookie("pref_moeda", "USD")
    api = client.get("/api/recommendations").get_data(as_text=True)
    assert "US$" not in api


def test_moeda_sem_cotacao_mostra_reais(client):
    client.set_cookie("pref_moeda", "EUR")
    body = client.get(_URL).data.decode("utf-8")
    assert "R$ 120,50" in body and "€" not in body


def test_fora_de_uma_pagina_volta_a_ser_real(client):
    _gravar_cotacoes(usd=5.0)
    client.set_cookie("pref_moeda", "USD")
    client.get(_URL)
    assert fmt.brl(10) == "R$ 10,00"
