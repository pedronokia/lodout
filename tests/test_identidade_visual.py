"""Identidade visual "terminal de trader" (pedido do usuário, 12-13/12).

Preto quase puro, dourado só na marca e na ação principal, números em
mono do sistema, faixa de cotações na home, destaque grande com o brilho
da raridade e a raridade de cada item nos cartões e na página do item.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from lodout import scan_store
from lodout.public_site import raridade
from lodout.public_site.server import create_app

_CSS = (Path(__file__).parent.parent / "lodout" / "public_site" / "static"
        / "style.css").read_text(encoding="utf-8")


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    app.jinja_env.auto_reload = True
    app.jinja_env.cache = {}
    return app.test_client()


_LOAD_ORIGINAL = scan_store.load_last_scan


def _salva(tmp_path, monkeypatch, resultados):
    original = _LOAD_ORIGINAL
    p = tmp_path / "scanner_last.json"
    scan_store.save_last_scan("Rifles", resultados, path=p)
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: original(path=p))


def _historico(nome, *a, **kw):
    # Série que termina em alta, para a faixa ter variação.
    return [{"ts": 1_700_000_000 + i * 3600, "price": 10.0 + i * 0.37}
            for i in range(30)]


def _itens(n=6):
    # A raridade sai da cor do nome que o próprio item traz (dado real).
    cores = ["EB4B4B", "D32CE6", "8847FF", "4B69FF", "5E98D9", "B0C3D9"]
    return [
        {"name": f"AK-47 | Teste {i} (Field-Tested)", "score": 90 - i,
         "price": 10.0 + i, "case_label": "", "pump_risk": {"level": "low"},
         "breakdown": [], "name_color": cores[i % len(cores)]}
        for i in range(n)
    ]


def test_raridade_curta_nos_dois_idiomas():
    assert raridade.raridade_curta("raridade-covert") == "Oculto"
    assert raridade.raridade_curta("milspec") == "Militar"
    assert raridade.raridade_curta("") == ""
    assert raridade.raridade_curta("raridade-inexistente") == ""
    # Mesmo cinza, nome do jogo diferente: caixa/cápsula é "Nível Básico".
    assert raridade.raridade_curta("raridade-consumer", "Revolver Case") == "Básico"
    assert raridade.raridade_curta("raridade-consumer", "Sand Dune") == "Consumidor"
    assert raridade.raridade_titulo_exibido(
        "raridade-consumer", "Raridade: Nível Consumidor (cinza)",
        "Rio 2022 Challengers Autograph Capsule") == "Raridade: Nível Básico (cinza)"


def test_faixa_de_cotacoes_saiu_de_todas_as_paginas(
        client, tmp_path, monkeypatch):
    """14/12 (pedido do usuário, "topo mais limpo"): a faixa de preços que
    rolava sob o cabeçalho saiu da home, e o código dela também."""
    _salva(tmp_path, monkeypatch, _itens(30))
    for url in ("/", "/?q=AK", "/ranking"):
        body = client.get(url).data.decode("utf-8")
        assert "faixa-cotac" not in body and "data-faixa-pausar" not in body
    assert "faixa-cotac" not in _CSS and "faixa-rolar" not in _CSS
    raiz = Path(__file__).resolve().parents[1] / "lodout" / "public_site"
    assert not (raiz / "templates" / "partials" / "_faixa_cotacoes.html").exists()
    assert "faixa-cotac" not in (raiz / "static" / "app.js").read_text(encoding="utf-8")


def test_cartao_e_destaque_mostram_a_raridade_do_dado(
        client, tmp_path, monkeypatch):
    _salva(tmp_path, monkeypatch, _itens(6))
    body = client.get("/").data.decode("utf-8")
    assert 'class="cartao-item-raridade"' in body
    assert ">Oculto<" in body and ">Secreto<" in body
    # Destaque grande: a seção leva a classe de raridade do 1º item.
    assert re.search(r'<section[^>]*hero-destaque[^>]*raridade-covert', body)
    # Item sem raridade no dado: nada de etiqueta inventada.
    itens = _itens(6)
    for it in itens:
        it.pop("name_color")
    _salva(tmp_path, monkeypatch, itens)
    body = client.get("/").data.decode("utf-8")
    assert 'class="cartao-item-raridade"' not in body


def test_home_em_ingles_traduz_a_raridade(
        client, tmp_path, monkeypatch):
    _salva(tmp_path, monkeypatch, _itens(30))
    monkeypatch.setattr(
        "lodout.public_site.server.signals.load_item_history", _historico)
    client.set_cookie("pref_idioma", "en")
    body = client.get("/").data.decode("utf-8")
    assert ">Covert<" in body and ">Classified<" in body


def test_dourado_sempre_com_texto_escuro():
    # Fundo dourado com texto branco dava ~1,7:1: as peças cheias de
    # dourado usam --texto-sobre-ouro.
    trecho = _CSS[_CSS.index("Fundo dourado leva sempre texto escuro"):]
    bloco = trecho[:trecho.index("}") + 1]
    assert "color: var(--texto-sobre-ouro)" in bloco
    assert ".botao-primario" in bloco


def test_numeros_em_mono_do_sistema_sem_fonte_externa():
    assert "--font-num: 'Chakra Petch', ui-monospace, 'SF Mono'" in _CSS
    assert "fonts.googleapis" not in _CSS
    assert "@import url(" not in _CSS


# ---- Rodada de assinatura (13/12, pedido do usuário) ----------------------

def _root_topo():
    ini = _CSS.index(":root {")
    return _CSS[ini:_CSS.index("\n}", ini)]


def test_vitrine_leva_a_raridade_do_destaque(client, tmp_path, monkeypatch):
    _salva(tmp_path, monkeypatch, _itens(6))
    body = client.get("/").data.decode("utf-8")
    # A faixa da vitrine pinta o brilho com a raridade do próprio item.
    assert re.search(r'class="home-abertura home-abertura-com-destaque '
                     r'home-vitrine raridade-covert"', body)
    # A ação principal continua antes do destaque no HTML (celular empilha).
    assert body.index("home-acoes") < body.index("hero-destaque")
    itens = _itens(6)
    for it in itens:
        it.pop("name_color")
    _salva(tmp_path, monkeypatch, itens)
    body = client.get("/").data.decode("utf-8")
    assert 'home-vitrine "' in body  # sem raridade no dado, sem classe


def test_raio_unico_e_chanfro_so_na_marca():
    """Polimento de 13/12 (pedido do usuário): o chanfro da rodada de
    assinatura saiu de cartões, botões, painéis, tabela e caixas; fica só no
    desenho da etiqueta "lodout". O resto usa um raio único, sem recorte
    por clip-path (que apagava a borda na diagonal)."""
    root = _root_topo()
    assert "--raio:" in root
    assert "--grade-linha:" not in root
    assert "--grade-passo:" not in root
    assert "--chanfro" not in _CSS
    assert "corner-shape" not in _CSS
    assert "clip-path: polygon(" not in _CSS
    bloco = _CSS[_CSS.index("/* 1. Raio único"):]
    bloco = bloco[:bloco.index("}")]
    assert ".cartao-item" in bloco and ".botao-primario" in bloco and ".tabela-wrap" in bloco
    assert "border-radius: var(--raio)" in bloco
    # Fundo limpo (13/12, pedido do usuário): sem grade xadrez repetitiva nem imagem baixada.
    bloco = _CSS[_CSS.index("/* 2. Fundo limpo no preto"):]
    bloco = bloco[:bloco.index("/* 4. Espectro")]
    assert "radial-gradient" in bloco and "url(" not in bloco
    assert "background-repeat: no-repeat" in bloco
    # Espectro das raridades acima do rodapé, nas cores do jogo, em ordem.
    esp = _CSS[_CSS.index("footer.rodape::before {"):]
    esp = esp[:esp.index("}")]
    cores = ["#b0c3d9", "#4b69ff", "#8847ff", "#d32ce6", "#eb4b4b", "#e4ae39"]
    pos = [esp.index(c) for c in cores]
    assert pos == sorted(pos)
