"""Idioma (07/12): inglês por partes -- topo, rodapé, home, item, ranking."""
from __future__ import annotations

import glob
import re
import urllib.parse
from pathlib import Path

import pytest

from lodout import scan_store
from lodout.public_site import catalogo, i18n, i18n_en, server

NOME = "AK-47 | Redline (Field-Tested)"
_URL = "/item/AK-47%20%7C%20Redline%20%28Field-Tested%29"
_TEMPLATES = Path(server.__file__).parent / "templates"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "_ADMIN_PASSWORD_HASH", "")
    monkeypatch.setattr(catalogo, "CAMBIO_FIXO", 5.5)
    p = tmp_path / "scanner_last.json"
    scan_store.save_last_scan("Rifles", [{
        "name": NOME, "score": 82, "price": 120.5,
        "pump_risk": {"level": "low"},
        "breakdown": [{"label": "Preço 12% abaixo do típico", "points": 8}],
        "encomenda": {"maior": 100.0, "pedidos": 42},
    }], path=p)
    original = scan_store.load_last_scan
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: original(path=p))
    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _en(client, url):
    client.set_cookie("pref_idioma", "en")
    return client.get(url)


# ---------------------------------------------------------------- cookie

def test_escolher_idioma_grava_cookie_inclusive_portugues(client):
    resp = client.get("/preferencias?idioma=en&voltar=/ranking")
    assert resp.status_code == 303
    assert resp.headers["Location"].endswith("/ranking")
    cookie = resp.headers["Set-Cookie"]
    assert "pref_idioma=en" in cookie and "HttpOnly" in cookie and "SameSite=Lax" in cookie
    # Português também fica gravado (07/12): tira a sugestão do inglês.
    resp = client.get("/preferencias?idioma=pt&voltar=/")
    assert "pref_idioma=pt" in resp.headers["Set-Cookie"]
    # Idioma desconhecido não grava nada; destino externo volta para "/".
    resp = client.get("/preferencias?idioma=xx&voltar=//evil.example")
    assert "Set-Cookie" not in resp.headers
    assert resp.headers["Location"].endswith("/")


def test_portugues_e_o_padrao(client):
    body = client.get("/").data.decode()
    assert '<html lang="pt-BR"' in body
    assert "Antes de comprar uma skin de" in body and 'entenda <span class="titulo-destaque">o preço dela</span>' in body
    assert "only in Portuguese" not in body
    assert 'aria-label="Buscar skin ou caixa"' in client.get("/catalogo").data.decode()


# ------------------------------------------------------ páginas em inglês

def test_home_item_e_ranking_em_ingles(client):
    home = _en(client, "/").data.decode()
    assert '<html lang="en"' in home
    assert "Before you buy a <span class=\"sem-quebra\">Counter-Strike 2</span> skin, understand <span class=\"titulo-destaque\">its price</span>" in home
    assert "only in Portuguese" not in home
    item = _en(client, _URL).data.decode()
    assert '<html lang="en"' in item
    assert "Price 12% below typical" in item
    assert "only in Portuguese" not in item
    ranking = _en(client, "/ranking").data.decode()
    assert '<html lang="en"' in ranking
    assert "only in Portuguese" not in ranking


def test_paginas_de_texto_em_ingles(client):
    esperado = {
        "/metodo": "How the score works",
        "/faq": "Frequently asked questions",
        "/glossario": "The site's terms, in a few words.",
        "/sobre": "What it is, who it is for and who runs it.",
        "/como-usar": "Four steps.",
        "/privacidade": "We use cookies to keep you signed in",
        "/cookies": "The site language.",
    }
    for url, texto in esperado.items():
        body = _en(client, url).data.decode()
        assert '<html lang="en"' in body, url
        assert texto in body.replace("&#39;", "'"), url
        assert "only in Portuguese" not in body, url
    for url, texto in {
        "/status": "Latest price collections",
        "/novidades": "Counter-Strike 2 news",
        "/comparar": "Compare items",
        "/api": "The same list as the Catalog, in JSON.",
        "/changelog": "The notes for each change are written in Portuguese.",
    }.items():
        body = _en(client, url).data.decode()
        assert '<html lang="en"' in body and texto in body, url
        assert "only in Portuguese" not in body, url
    # Em português, os mesmos parágrafos seguem iguais.
    client.delete_cookie("pref_idioma")
    assert "Como funciona a nota" in client.get("/metodo").data.decode()


def test_404_em_ingles_sem_aviso(client):
    for url in ("/pagina-que-nao-existe", "/item/Nada%20XYZ"):
        resp = _en(client, url)
        body = resp.data.decode()
        assert resp.status_code == 404
        assert '<html lang="en"' in body and "<title>Page not found" in body
        assert "only in Portuguese" not in body


def test_pagina_nao_traduzida_avisa_e_marca_o_portugues(client, monkeypatch):
    # Quase tudo já está em inglês: simula uma página fora da lista.
    monkeypatch.setattr(i18n, "PAGINAS_TRADUZIDAS", i18n.PAGINAS_TRADUZIDAS - {"status"})
    body = _en(client, "/status").data.decode()
    assert '<html lang="pt-BR"' in body
    assert "This page is only in Portuguese for now" in body
    # Topo e rodapé em inglês levam lang="en".
    assert '<header class="topo" lang="en"' in body


def test_api_continua_em_portugues(client):
    client.set_cookie("pref_idioma", "en")
    dados = client.get("/api/recommendations").get_json()
    texto = repr(dados)
    assert "abaixo do típico" in texto and "below typical" not in texto


# ------------------------------------------------------------ traduções

@pytest.fixture
def ingles():
    token = i18n.usar_idioma("en")
    yield
    i18n.voltar_idioma(token)


def test_trad_por_padrao_e_pontos_no_fim(ingles):
    assert i18n.traduzir("há 3 h") == "3 h ago"
    assert i18n.traduzir("07/12") == "Dec 7"
    assert i18n.traduzir("desde 07/12") == "since Dec 7"
    assert i18n.traduzir("Preço 12% abaixo do típico (+8)") == "Price 12% below typical (+8)"
    assert i18n.traduzir("Nas últimas 24 h: 1.234 vendas.") == "Last 24 h: 1,234 sales."
    # Sem tradução: o português fica (nunca quebra).
    assert i18n.traduzir("Texto que ninguém traduziu") == "Texto que ninguém traduziu"


def test_t_mantem_a_maiuscula_e_portugues_fora_da_visita():
    assert i18n.t("Início") == "Início"
    token = i18n.usar_idioma("en")
    try:
        assert i18n.t("Início") == "Home"
        assert i18n.tn("{n} item", "{n} itens", 2) == i18n_en.TEXTOS.get("{n} itens", "{n} itens").format(n=2)
    finally:
        i18n.voltar_idioma(token)


_T = re.compile(r"""\b(?:t|th)\(\s*(['"])((?:(?!\1).)+?)\1""", re.S)
_TN = re.compile(r"""\btn\(\s*(['"])((?:(?!\1).)+?)\1\s*,\s*(['"])((?:(?!\3).)+?)\3""", re.S)


def test_toda_chave_literal_dos_modelos_tem_ingles():
    faltando = []
    for arquivo in sorted(glob.glob(str(_TEMPLATES / "**" / "*.html"), recursive=True)):
        texto = Path(arquivo).read_text(encoding="utf-8")
        chaves = [m.group(2) for m in _T.finditer(texto)]
        chaves += [g for m in _TN.finditer(texto) for g in (m.group(2), m.group(4))]
        faltando += [(Path(arquivo).name, c) for c in chaves if c not in i18n_en.TEXTOS]
    assert faltando == []


# ------------------------------------------------------------- voltar_pref

def test_seletor_volta_sem_parametros_de_rastreio(client):
    body = client.get("/catalogo?q=ak&utm_source=x&fbclid=y").data.decode()
    # O seletor do topo (07/12: o do rodapé saiu) leva o `voltar` em cada link.
    m = re.search(r'/preferencias\?idioma=\w+&amp;voltar=([^"&]*)"', body)
    assert m, "o seletor do topo precisa do voltar"
    voltar = urllib.parse.unquote(m.group(1))
    assert "utm_" not in voltar and "fbclid" not in voltar
    assert "q=ak" in voltar


# ------------------------------------------------------- páginas da conta

_STEAMID = "76561198000000042"


def _logar(client):
    with client.session_transaction() as sess:
        sess["steamid"] = _STEAMID
        sess["csrf_token"] = "tok"


def test_paginas_da_conta_em_ingles(client):
    from lodout.public_site import user_portfolio, user_watchlist
    user_portfolio.add_position(_STEAMID, NOME, 100.0, 1)
    user_watchlist.add_item(_STEAMID, NOME, target=130.0)
    _logar(client)
    esperado = {
        "/conta": ("My account", "Current value", "Break even", "Remove AK-47 | Redline (Field-Tested)"),
        "/conta/favoritos": ("Favorites", "Add to favorites", "Edit alerts", "price below R$ 130.00"),
        "/conta/historico": ("Sales history", "No items sold</strong>", "in your <a href"),
        "/conta/recompensas": ("Rewards and borders", "Lodout Cobalt", "Recruit"),
        "/conta/excluir": ("Delete my account", "Cancel and go back"),
    }
    for url, textos in esperado.items():
        body = _en(client, url).data.decode()
        assert '<html lang="en"' in body, url
        assert "only in Portuguese" not in body, url
        for texto in textos:
            assert texto in body, (url, texto)
        # O nome do item fica o do Mercado, sem o desgaste em português.
        assert "Testada em Campo" not in body, url
    # Em português, nada muda.
    client.delete_cookie("pref_idioma")
    body = client.get("/conta/favoritos").data.decode()
    assert "Adicionar aos favoritos" in body and "preço abaixo de R$ 130,00" in body


def test_mensagem_depois_de_uma_acao_sai_em_ingles(client):
    _logar(client)
    client.set_cookie("pref_idioma", "en")
    resp = client.post("/conta/watchlist", data={"csrf_token": "tok", "name": ""},
                       follow_redirects=True)
    assert "Enter a valid name for the item." in resp.data.decode()


def test_textos_do_servidor_na_conta():
    token = i18n.usar_idioma("en")
    try:
        assert (i18n.traduzir("Alerta disparou: Preço chegou a R$ 30,00 (alerta abaixo de R$ 31,00)")
                == "Alert triggered: Price reached R$ 30.00 (alert below R$ 31.00)")
        assert i18n.traduzir("Nota caiu de 60 para 52") == "Score fell from 60 to 52"
        assert (i18n.traduzir("preço abaixo de R$ 1.230,50, queda de 2,5%")
                == "price below R$ 1,230.50, drop of 2.5%")
        assert i18n.traduzir("3 / 5 vendas") == "3 / 5 sales"
        assert i18n.traduzir("Borda “Rosa Secreto” equipada no seu avatar.") == (
            "Border “Covert Pink” equipped on your avatar.")
        assert i18n.traduzir("−4,2%") == "−4.2%"
        assert i18n.nome_item(NOME) == NOME
    finally:
        i18n.voltar_idioma(token)
    assert i18n.nome_item(NOME) != NOME   # português: desgaste traduzido


def test_rodape_sem_seletor_de_idioma(client):
    """07/12 (pedido do usuário): idioma e moeda só no topo."""
    body = client.get("/").data.decode()
    assert "rodape-idioma-campo" not in body
    rodape = body[body.index('<footer class="rodape"'):]
    assert "/preferencias" not in rodape


# ------------------------------------------- sugestão do inglês (07/12)

_NAVEGADOR_EN = {"Accept-Language": "en-US,en;q=0.9,pt-BR;q=0.8"}


def test_navegador_em_ingles_ve_a_sugestao(client):
    resp = client.get("/ranking", headers=_NAVEGADOR_EN)
    body = resp.data.decode()
    assert 'class="sugestao-idioma" lang="en"' in body
    assert "Lodout is also available in English." in body
    assert "/preferencias?idioma=en&amp;voltar=/ranking" in body
    assert "/preferencias?idioma=pt&amp;voltar=/ranking" in body
    assert "Accept-Language" in resp.headers.get("Vary", "")
    # A página segue em português até a pessoa escolher.
    assert '<html lang="pt-BR"' in body


def test_sugestao_so_sem_escolha_e_com_ingles_na_frente(client):
    for cabecalho in ("pt-BR,pt;q=0.9,en;q=0.8", "es-ES,es;q=0.9", ""):
        body = client.get("/", headers={"Accept-Language": cabecalho}).data.decode()
        assert "sugestao-idioma" not in body, cabecalho
    # Quem já escolheu (português ou inglês) não vê mais a sugestão.
    for idioma in ("pt", "en"):
        client.set_cookie("pref_idioma", idioma)
        body = client.get("/", headers=_NAVEGADOR_EN).data.decode()
        assert "sugestao-idioma" not in body, idioma
    client.delete_cookie("pref_idioma")
    # Página fora das traduzidas (API) não ganha a sugestão nem o Vary.
    resp = client.get("/api/recommendations", headers=_NAVEGADOR_EN)
    assert "sugestao-idioma" not in resp.data.decode()


def test_escolher_portugues_pela_sugestao_tira_a_sugestao(client):
    client.get("/preferencias?idioma=pt&voltar=/")
    body = client.get("/", headers=_NAVEGADOR_EN).data.decode()
    assert "sugestao-idioma" not in body
    assert '<html lang="pt-BR"' in body


def test_desgaste_em_ingles_desce_para_a_linha_menor(client):
    """No inglês o nome é o do Mercado; o desgaste também vira a linha
    menor (`titulo-desgaste`), como em português (07/12)."""
    from lodout.public_site import server
    titulo = str(server._titulo_com_desgaste("AK-47 | Redline (Field-Tested)"))
    assert titulo.endswith('<span class="titulo-desgaste">(Field-Tested)</span>')
    for desgaste in ("Factory New", "Minimal Wear", "Well-Worn", "Battle-Scarred"):
        assert "titulo-desgaste" in str(server._titulo_com_desgaste(f"AWP | Asiimov ({desgaste})"))
    # Adesivo com parênteses que não são desgaste fica como está.
    assert "titulo-desgaste" not in str(server._titulo_com_desgaste("Sticker | Crown (Foil)"))


def test_titulo_da_home_nao_quebra_o_nome_do_jogo_em_ingles(client):
    body = _en(client, "/").data.decode()
    assert ('<h1 class="home-tese-titulo">Before you buy a <span class="sem-quebra">'
            'Counter-Strike 2</span> skin, understand '
            '<span class="titulo-destaque">its price</span></h1>') in body


def test_wave39_correcoes_ingles_rotulo_caixa_conta_favoritos_status(client):
    token = i18n.usar_idioma("en")
    try:
        assert server._rotulo_caixa("Revolution Case (ativa)", "M4A1-S | Emphorosaur-S") == "Revolution Case (active)"
        assert server._rotulo_caixa("Operation Riptide Case (descontinuada, 2021)", "M4A1-S | Night Terror") == "Operation Riptide Case (discontinued, released in 2021)"
        assert i18n.traduzir("Nenhum alerta ainda") == "No alerts yet"
    finally:
        i18n.voltar_idioma(token)
    assert server._rotulo_caixa("Revolution Case (ativa)", "M4A1-S | Emphorosaur-S") == "Caixa da Revolução (ativa)"

    client.set_cookie("pref_idioma", "en")
    status_html = client.get("/status").data.decode("utf-8")
    assert "days ago" not in status_html.split("Online</span>", 1)[1].split("</div>", 1)[0] if "Online</span>" in status_html else True
    js = (Path(__file__).resolve().parents[1] / "lodout" / "public_site" / "static" / "app.js").read_text(encoding="utf-8")
    assert 'Favorite " + nome' in js
    conta_tpl = (Path(__file__).resolve().parents[1] / "lodout" / "public_site" / "templates" / "conta.html").read_text(encoding="utf-8")
    assert "<title>{{ t('Minha conta') }} — Lodout</title>" in conta_tpl
    assert "{{ t(conta_patente) }}" in conta_tpl
    sim_tpl = (Path(__file__).resolve().parents[1] / "lodout" / "public_site" / "templates" / "partials" / "_simulador.html").read_text(encoding="utf-8")
    assert "help.steampowered.com/{{ 'en' if idioma == 'en' else 'pt-br' }}" in sim_tpl


def test_placeholders_de_traducao_batem_com_a_chave():
    """15/12: traduzir o nome de um placeholder ({dia} -> {day}) derrubava
    /ranking com HTTP 500 em inglês (KeyError no .format())."""
    from lodout.public_site import i18n_en
    rx = re.compile(r"\{(\w+)\}")
    desalinhados = [
        (k, v) for k, v in i18n_en.TEXTOS.items()
        if set(rx.findall(k)) != set(rx.findall(v))
    ]
    assert desalinhados == []
    token = i18n.usar_idioma("en")
    try:
        assert i18n.traduzir("No ar há 51 dias") == "Online for 51 days"
        assert i18n.traduzir("há 51 dias") == "51 days ago"
    finally:
        i18n.voltar_idioma(token)
