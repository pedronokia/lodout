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
    body = client.get("/catalogo").data.decode("utf-8")
    assert "raridade-covert" in body and "raridade-classified" in body
    assert 'class="cartao-item-topo-meta"' in body
    # Item sem raridade no dado: nada de classe de raridade inventada.
    itens = _itens(6)
    for it in itens:
        it.pop("name_color")
    _salva(tmp_path, monkeypatch, itens)
    body = client.get("/catalogo").data.decode("utf-8")
    grade = body[body.index('class="grade-cards"'):]
    grade = grade[:grade.index("</ul>")]
    assert "raridade-covert" not in grade and "raridade-classified" not in grade


def test_home_em_ingles_traduz_a_raridade(
        client, tmp_path, monkeypatch):
    _salva(tmp_path, monkeypatch, _itens(30))
    monkeypatch.setattr(
        "lodout.public_site.server.signals.load_item_history", _historico)
    client.set_cookie("pref_idioma", "en")
    body = client.get("/catalogo").data.decode("utf-8")
    assert "Covert" in body and "Classified" in body
    assert "More info" in body


def test_dourado_sempre_com_texto_escuro():
    # Fundo dourado com texto branco dava ~1,7:1: as peças cheias de
    # dourado usam --texto-sobre-ouro.
    trecho = _CSS[_CSS.index("Fundo dourado leva sempre texto escuro"):]
    bloco = trecho[:trecho.index("}") + 1]
    assert "color: var(--texto-sobre-ouro)" in bloco
    assert ".botao-primario" in bloco


def test_numeros_com_zero_liso_sem_fonte_externa():
    assert "--font-num: 'Geist', 'Barlow', sans-serif;" in _CSS
    assert "fonts.googleapis" not in _CSS
    assert "@import url(" not in _CSS


# ---- Rodada de assinatura (13/12, pedido do usuário) ----------------------

def _root_topo():
    ini = _CSS.index(":root {")
    return _CSS[ini:_CSS.index("\n}", ini)]


def test_vitrine_leva_a_raridade_do_destaque(client, tmp_path, monkeypatch):
    """14/12 (pedido do usuário): abertura enxuta sem Destaque do dia; a
    raridade real segue pintando cada cartão na vitrine."""
    _salva(tmp_path, monkeypatch, _itens(6))
    body = client.get("/").data.decode("utf-8")
    assert 'class="home-abertura home-abertura-enxuta"' in body
    assert "hero-destaque" not in body
    assert "raridade-covert" in body
    assert "home-acoes" in body
    # 30/12 (pedido do usuário): a vitrine é do Catálogo.
    assert "grade-cards" not in body
    lista = client.get("/catalogo").data.decode("utf-8")
    assert "raridade-covert" in lista[lista.index('class="grade-cards"'):]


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


def _bloco_destaque(body):
    if 'class="home-abertura-skin' not in body:
        return ""
    return body.split('class="home-abertura-skin', 1)[1].split("</a>", 1)[0]


def test_destaque_da_home_e_a_skin_de_maior_nota(client, tmp_path, monkeypatch):
    """22/12: a caixa de nota 99 lidera a lista, mas o destaque é a 1ª SKIN
    (na mesma ordem), com legenda, preço e nota dela. A ordem não muda."""
    itens = _itens(3)
    for it in itens:
        it["icon"] = "abc123"
    caixa = {"name": "Danger Zone Case", "score": 99, "price": 6.63,
             "case_label": "", "pump_risk": {"level": "low"}, "breakdown": [],
             "icon": "abc123", "is_container": True}
    adesivo = {"name": "Sticker | Teste | Paris 2023", "score": 98, "price": 1.0,
               "case_label": "", "pump_risk": {"level": "low"}, "breakdown": [],
               "icon": "abc123"}
    _salva(tmp_path, monkeypatch, [caixa, adesivo] + itens)
    body = client.get("/").data.decode("utf-8")
    bloco = _bloco_destaque(body)
    assert ">Maior nota<" in bloco and "Skin de maior" not in bloco and "nota hoje" not in bloco
    assert "AK-47%20%7C%20Teste%200%20" in bloco and ">90<" in bloco
    # 30/12 (pedido do usuário): a nota é o selo, sem "nota 90 forte" escrito.
    assert 'class="home-selo-nota nota-alta" role="img" aria-label="Nota 90 de 100"' in bloco
    assert "nota-rotulo" not in bloco
    assert "R$ 10,00" in bloco
    # 31/12 (pedido do usuário): o selo é pequeno e vem na linha do rótulo.
    assert bloco.index("home-nota-linha") < bloco.index("home-selo-nota") < bloco.index(">Maior nota<") < bloco.index("R$ 10,00")
    assert "Danger Zone" not in bloco and "Sticker" not in bloco
    assert "Maior nota da lista hoje" not in body
    # A lista (no Catálogo desde 30/12) continua com a caixa em 1º.
    body = client.get("/catalogo").data.decode("utf-8")
    assert re.search(r'data-nome="([^"]+)"', body).group(1) == "Danger Zone Case"


def test_sem_skin_com_nota_nao_ha_destaque(client, tmp_path, monkeypatch):
    caixa = {"name": "Danger Zone Case", "score": 99, "price": 6.63,
             "case_label": "", "pump_risk": {"level": "low"}, "breakdown": [],
             "icon": "abc123", "is_container": True}
    _salva(tmp_path, monkeypatch, [caixa])
    body = client.get("/").data.decode("utf-8")
    assert _bloco_destaque(body) == ""
    assert ">Maior nota<" not in body


@pytest.mark.parametrize("rota", ["/avaliar", "/entrar", "/sobre", "/novidades"])
def test_paginas_de_texto_mostram_skins_reais_da_coleta(client, tmp_path, monkeypatch, rota):
    """23/12: as páginas só de texto mostram skins da última coleta (as de
    maior nota, uma por skin, com imagem), cada uma levando à página do item.
    Caixa e adesivo ficam de fora; sem imagem, não entra."""
    itens = _itens(3)
    for it in itens:
        it["icon"] = "abc123"
    caixa = {"name": "Danger Zone Case", "score": 99, "price": 6.63,
             "case_label": "", "pump_risk": {"level": "low"}, "breakdown": [],
             "icon": "abc123", "is_container": True}
    _salva(tmp_path, monkeypatch, [caixa] + itens)
    body = client.get(rota).data.decode("utf-8")
    assert 'class="skins-coleta' in body
    assert "Skins com as maiores notas hoje" in body
    bloco = body.split('class="skins-coleta', 1)[1].split("</aside>", 1)[0]
    assert "AK-47%20%7C%20Teste%200%20" in bloco
    assert "Danger Zone" not in bloco


def test_sem_coleta_nao_ha_faixa_de_skins(client, tmp_path, monkeypatch):
    _salva(tmp_path, monkeypatch, [])
    body = client.get("/sobre").data.decode("utf-8")
    assert 'class="skins-coleta' not in body


@pytest.mark.parametrize("rota", ["/avaliar", "/entrar", "/sobre", "/novidades"])
def test_faixa_de_skins_escreve_a_raridade_no_selo_da_imagem(client, tmp_path, monkeypatch, rota):
    """23/12: cada cartão da faixa de skins traz a raridade escrita (ponto +
    nome) no canto de cima da imagem, o mesmo lugar da vitrine e do "Veja
    também"."""
    itens = _itens(2)
    for it in itens:
        it["icon"] = "abc123"
    itens[0]["name_color"] = "EB4B4B"
    _salva(tmp_path, monkeypatch, itens)
    body = client.get(rota).data.decode("utf-8")
    bloco = body.split('class="skins-coleta', 1)[1].split("</aside>", 1)[0]
    img = bloco.split('class="skins-coleta-img"', 1)[1].split('class="skins-coleta-nome"', 1)[0]
    assert 'class="skins-coleta-rar selo-raridade"' in img
    assert "Oculto" in img


def test_caixa_de_imagem_tem_espera_com_tom_da_raridade():
    """23/12: enquanto a imagem não chega, a caixa mostra o tom da raridade e
    um desenho de espera (pódio, avaliar, novidades, listas, vitrine);
    busca_topo.js marca .img-pronta ao carregar e o desenho some."""
    from pathlib import Path
    raiz = Path(__file__).resolve().parent.parent / "lodout" / "public_site" / "static"
    css = (raiz / "style.css").read_text(encoding="utf-8")
    js = (raiz / "busca_topo.js").read_text(encoding="utf-8")
    for caixa in (".podio-palco", ".icone-item-quadro-com-imagem", ".skins-coleta-img",
                  ".cartao-top-imagem", ".linha-container-imagem", ".cartao-item-imagem"):
        assert caixa in js
    assert "lodout-espera-brilho" in css and ".img-pronta" in css
    assert "img-pronta" in js and "img-falhou" in js


def test_sobre_tem_indice_das_secoes_no_topo(client, tmp_path, monkeypatch):
    """23/12: o topo do /sobre traz o índice das seções (ocupa o lado direito
    em tela larga); cada link aponta para um título que existe."""
    import re
    _salva(tmp_path, monkeypatch, [])
    body = client.get("/sobre").data.decode("utf-8")
    indice = body.split('class="sobre-indice"', 1)[1].split("</nav>", 1)[0]
    alvos = re.findall(r'href="#([a-z-]+)"', indice)
    assert len(alvos) == 6
    for alvo in alvos:
        assert f'id="{alvo}"' in body


def test_meta_das_capsulas_sem_ponto_repetido(client, tmp_path, monkeypatch):
    """23/12: na linha de metadados das cápsulas, o "·" entre os itens vem só
    do CSS. O motivo da nota trazia um "· " escrito no começo e a linha saía
    "2025 · · Preço subindo...". Nenhum item da linha começa com o ponto."""
    import re
    capsula = {"name": "Austin 2025 Contenders Sticker Capsule", "score": 76,
               "price": 1.2, "case_label": "", "pump_risk": {"level": "low"},
               "category": "Cápsulas",
               "breakdown": [{"label": "Preço subindo nos últimos 7 dias",
                              "delta": 15}],
               "reasons": ["Preço subindo nos últimos 7 dias (+15)"]}
    _salva(tmp_path, monkeypatch, [capsula])
    body = client.get("/capsulas").data.decode("utf-8")
    metas = re.findall(r'<span class="caixas-item-meta">(.*?)</span>\s*</span>\s*<span class="guia-item-metricas',
                       body, re.DOTALL)
    assert metas, "a cápsula de teste precisa aparecer na lista"
    meta = metas[0]
    # 31/12 (pedido do usuário): o motivo da nota saiu do cartão; fica no item.
    assert "Preço subindo" not in body and "2025" in meta
    for trecho in re.findall(r'<span class="caixas-meta-sep">(.*?)</span>', meta, re.DOTALL):
        assert not trecho.strip().startswith("·"), trecho
    assert "· ·" not in re.sub(r"<[^>]+>", " ", meta).replace("  ", " ")


def test_formato_da_imagem_pelo_nome_e_atributo_nas_caixas(client, tmp_path, monkeypatch):
    """23/12: a caixa da imagem amplia o desenho conforme o formato dele na
    imagem quadrada da Steam (arma/faca/luva larga, caixa/cápsula média,
    resto alto), dito pelo servidor no atributo `data-img`."""
    from lodout.public_site.server import _formato_img
    assert _formato_img("AK-47 | Redline (Field-Tested)") == "larga"
    assert _formato_img("StatTrak™ AWP | Asiimov (Battle-Scarred)") == "larga"
    assert _formato_img("★ Karambit") == "larga"
    assert _formato_img("★ Sport Gloves | Vice (Field-Tested)") == "larga"
    assert _formato_img("Prisma Case") == "media"
    assert _formato_img("Austin 2025 Contenders Sticker Capsule") == "media"
    assert _formato_img("Sticker | BLAST.tv | Paris 2023") == "alta"
    assert _formato_img("Sir Bloody Miami Darryl | The Professionals") == "alta"
    assert _formato_img("") == "alta"
    _salva(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 80, "price": 50.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": [],
         "icon": "abc"},
    ])
    body = client.get("/").data.decode("utf-8")
    assert 'class="cartao-top-imagem" data-img="larga"' in body
    css = (Path(client.application.root_path) / "static" / "style.css").read_text(encoding="utf-8")
    assert '[data-img="larga"]' in css and "scale: var(--img-zoom)" in css


def test_top20_traz_o_motivo_no_meio_do_cartao(client, tmp_path, monkeypatch):
    """23/12: em tela larga o meio do cartão do Top 20 mostra o motivo
    principal da nota (mesmo texto das outras listas), em vez de vão."""
    _salva(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 80, "price": 50.0,
         "case_label": "", "pump_risk": {"level": "low"},
         "breakdown": [{"label": "Preço subindo nos últimos 7 dias (+15)", "delta": 15}],
         "reasons": ["Preço subindo nos últimos 7 dias (+15)"], "icon": "abc"},
    ])
    body = client.get("/").data.decode("utf-8")
    motivos = [re.sub(r"\s+", " ", m) for m in
               re.findall(r'<span class="cartao-top-motivo">([^<]*)</span>', body)]
    assert motivos == ["Preço subindo nos últimos 7 dias · +15 pts"]


def test_espera_da_imagem_usa_silhueta_do_tipo_do_item():
    """23/12: enquanto a imagem não chega, a caixa mostra a silhueta do
    tipo do item (arma, caixa, adesivo, faca, luva) no tom da raridade, em
    vez da faixa genérica; a busca rápida e o topo do item também."""
    from pathlib import Path
    from lodout.public_site.server import _silhueta_img
    assert _silhueta_img("★ Karambit | Fade (Factory New)") == "faca"
    assert _silhueta_img("★ Sport Gloves | Vice (Field-Tested)") == "luva"
    assert _silhueta_img("★ Hand Wraps | Cobalt Skulls (Field-Tested)") == "luva"
    assert _silhueta_img("AK-47 | Redline (Field-Tested)") == ""
    static = Path(__file__).resolve().parents[1] / "lodout" / "public_site" / "static"
    css = (static / "style.css").read_text(encoding="utf-8")
    for nome in ("arma", "caixa", "adesivo", "faca", "luva"):
        assert (static / "silhuetas" / f"{nome}.svg").is_file()
        assert f'url("/static/silhuetas/{nome}.svg")' in css
    js = (static / "busca_topo.js").read_text(encoding="utf-8")
    assert ".spotlight-item-img-wrap" in js.split("var CAIXAS =", 1)[1].split(";", 1)[0]
    assert "data-sil=" in js
