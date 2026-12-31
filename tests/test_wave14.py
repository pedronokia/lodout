"""Wave 14 (04/12): um só h1 na home, oferta só com preço fresco, gráfico
de preço no item do catálogo e ícones no tamanho certo."""
from __future__ import annotations

import json
from pathlib import Path

from tests.css_contract import CssText, css_rule_containing
import re
import time

import pytest

from lodout import scan_store
from lodout.public_site.server import create_app


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _scan(monkeypatch, itens):
    base = {"case_label": "", "pump_risk": {"level": "low"}, "breakdown": [],
            "reasons": ["Preço baixo (+10)"]}
    resultados = [{**base, **i} for i in itens]
    monkeypatch.setattr(scan_store, "load_last_scan",
                        lambda *a, **k: {"ts": time.time(), "category": "", "results": [dict(r) for r in resultados]})


# ── Bloco 79 ─────────────────────────────────────────────────────────

def test_home_tem_um_so_h1_com_ou_sem_destaque(client, monkeypatch):
    _scan(monkeypatch, [{"name": "Item Alto", "score": 95, "price": 2.0}])
    html = client.get("/").data.decode("utf-8")
    assert len(re.findall(r"<h1[\s>]", html)) == 1
    assert "hero-destaque" not in html
    monkeypatch.setattr(scan_store, "load_last_scan", lambda *a, **k: None)
    assert len(re.findall(r"<h1[\s>]", client.get("/").data.decode("utf-8"))) == 1


# ── Bloco 80 ─────────────────────────────────────────────────────────

def _oferta(html: str):
    for bloco in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, flags=re.S):
        dado = json.loads(bloco)
        if dado.get("@type") == "Product":
            return dado.get("offers")
    raise AssertionError("sem Product")


def test_item_com_preco_do_dia_tem_oferta(client, monkeypatch):
    _scan(monkeypatch, [{"name": "Fresco", "score": 70, "price": 10.0,
                         "fonte": "csmarket", "coletado_em": time.time() - 6 * 3600}])
    html = client.get("/item/Fresco").data.decode("utf-8")
    assert _oferta(html)["price"] == "10.00"
    # Hora do dado na fonte (CSMarketAPI), não a da gravação.
    assert "coletado há 6 h" in html


def test_item_mantido_de_outra_fonte_nao_tem_oferta(client, monkeypatch):
    _scan(monkeypatch, [{"name": "Capsula", "score": 60, "price": 0.52,
                         "mantido_do_ciclo_anterior": True, "fora_da_fonte": True,
                         "coletado_em": time.time() - 3600}])
    assert _oferta(client.get("/item/Capsula").data.decode("utf-8")) is None


def test_item_com_preco_velho_nao_tem_oferta(client, monkeypatch):
    _scan(monkeypatch, [{"name": "Velho", "score": 60, "price": 5.0,
                         "coletado_em": time.time() - 3 * 86400}])
    assert _oferta(client.get("/item/Velho").data.decode("utf-8")) is None


def test_preco_fresco_sem_hora_do_item_usa_a_da_coleta():
    from lodout.public_site import server
    agora = 1_000_000.0
    assert server._preco_fresco({}, {"ts": agora - 3600}, agora=agora) is True
    assert server._preco_fresco({}, {"ts": agora - 40 * 3600}, agora=agora) is False
    assert server._preco_fresco({}, None, agora=agora) is False


# ── Bloco 81: variação do item do catálogo, em texto ─────────────────

DIA = 86400


def _serie(monkeypatch, pontos):
    from lodout import fonte_skinstrack
    monkeypatch.setattr(fonte_skinstrack, "serie", lambda nome: pontos)


def test_variacao_de_7_dias(monkeypatch):
    from lodout.public_site import server
    agora = 2_000_000_000.0
    _serie(monkeypatch, [[agora - 20 * DIA, 50.0, None, 1],  # fora da janela
                         [agora - 7 * DIA, 100.0, None, 1], [agora - 3 * DIA, 101.0, None, 1],
                         [agora, 103.1, None, 1]])
    assert server._variacao_do_catalogo("X", agora=agora) == \
        "Nos últimos 7 dias, o menor anúncio subiu 3,1%."


def test_variacao_curta_queda_e_estavel(monkeypatch):
    from lodout.public_site import server
    agora = 2_000_000_000.0
    _serie(monkeypatch, [[agora - 4 * DIA, 100.0, None, 1], [agora, 88.0, None, 1]])
    txt = server._variacao_do_catalogo("X", agora=agora)
    assert txt.startswith("Desde ") and txt.endswith("o menor anúncio caiu 12,0%.")
    _serie(monkeypatch, [[agora - 4 * DIA, 100.0, None, 1], [agora, 100.5, None, 1]])
    assert "ficou estável" in server._variacao_do_catalogo("X", agora=agora)


def test_variacao_sem_dado_suficiente(monkeypatch):
    from lodout import fonte_skinstrack
    from lodout.public_site import server
    agora = 2_000_000_000.0
    _serie(monkeypatch, [[agora, 100.0, None, 1]])
    assert server._variacao_do_catalogo("X", agora=agora) is None
    _serie(monkeypatch, [[agora - DIA, 100.0, None, 1], [agora, 120.0, None, 1]])
    assert server._variacao_do_catalogo("X", agora=agora) is None

    def quebra(nome):
        raise RuntimeError("banco ocupado")
    monkeypatch.setattr(fonte_skinstrack, "serie", quebra)
    assert server._variacao_do_catalogo("X", agora=agora) is None


def test_item_do_catalogo_mostra_a_variacao(client, tmp_path, monkeypatch):
    from lodout import _paths
    from lodout.public_site import catalogo
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(catalogo, "CAMBIO_FIXO", 1.0)
    monkeypatch.setattr(scan_store, "load_last_scan", lambda *a, **k: None)
    conn = catalogo.conectar()
    catalogo.gravar(conn, "Rifles", [{"hash_name": "AK-47 | Var (Field-Tested)", "price": 9.0,
                                      "listings": 3}], agora=time.time())
    conn.close()
    agora = time.time()
    _serie(monkeypatch, [[agora - 7 * DIA, 10.0, None, 1], [agora, 9.0, None, 1]])
    html = client.get("/item/AK-47 | Var (Field-Tested)").data.decode("utf-8")
    assert '<p class="card-coleta">Nos últimos 7 dias, o menor anúncio caiu 10,0%.</p>' in html


# ── Bloco 82: ícone de 48 px para tela comum ─────────────────────────

def test_filtro_icone_1x():
    from lodout.public_site.server import _icone_1x
    assert _icone_1x("/icone/abc.webp?v=3") == "/icone/abc.webp?v=3&tam=48"
    assert _icone_1x("/icone/abc.webp?v=3&tam=96") == "/icone/abc.webp?v=3&tam=96"
    assert _icone_1x("https://outro.site/x.png") == "https://outro.site/x.png"
    assert _icone_1x(None) is None


def test_quadros_de_40px_oferecem_1x_2x_e_3x():
    from pathlib import Path
    pasta = Path(__file__).resolve().parents[1] / "lodout" / "public_site" / "templates"
    achados = 0
    for arq in pasta.glob("*.html"):
        for tag in re.findall(r"<img [^>]*>", arq.read_text(encoding="utf-8")):
            if 'width="40"' in tag and "icon_url" in tag:
                achados += 1
                assert "|icone_1x }} 1x" in tag and "|icone_mini }} 2x" in tag, f"{arq.name}: {tag[:120]}"
                assert 'src="{{' in tag and "|icone_1x }}\" srcset" in tag, f"{arq.name}"
    assert achados >= 5


def test_icone_48_sai_da_copia_em_disco_sem_rede(tmp_path, monkeypatch):
    from io import BytesIO

    from PIL import Image

    from lodout.public_site import icon_cache
    monkeypatch.setattr(icon_cache, "_CACHE_DIR", tmp_path)

    def sem_rede(*a, **k):
        raise AssertionError("não devia ir à rede")
    monkeypatch.setattr(icon_cache, "_baixar_original", sem_rede)
    buf = BytesIO()
    Image.new("RGBA", (384, 384), (200, 30, 30, 255)).save(buf, "WEBP")
    icon_cache._gravar(icon_cache._caminho("abc123", 384), buf.getvalue())
    dados = icon_cache.obter("abc123", 48)
    assert dados and Image.open(BytesIO(dados)).size == (48, 48)


# ── Correções a partir das capturas do usuário (04/12) ───────────────

def _css():
    return CssText((Path(__file__).resolve().parents[1] / "lodout" / "public_site"
                    / "static" / "style.css").read_text(encoding="utf-8"))


def _ultima_regra(css: str, seletor: str) -> str:
    inicio = css.rindex(seletor)
    abre = css.find("{", inicio)
    fecha = css.find("}", abre)
    assert abre >= 0 and fecha >= 0, seletor
    return css[abre + 1:fecha]


def test_conta_venda_por_empilha_e_nao_sai_da_tabela():
    """A coluna "Venda por" virava 2 colunas lado a lado: o preço da meta
    saía da tabela e "Sem prejuízo"/"Lucrar X%" se sobrepunham."""
    css = _css()
    sel = "table.tabela-conta .linha-posicao:not(.linha-sem-custo) .venda-por-bloco"
    ultima = _ultima_regra(css, sel)
    assert "display: inline-flex" in ultima and "flex-direction: column" in ultima
    # É a última palavra sobre esse seletor no arquivo.
    assert css.rindex(sel + " {") > css.rindex("grid-template-columns: auto minmax(7.6em")


def test_conta_resumo_no_celular_em_2x2():
    """Os 4 cartões do resumo ficavam em 4 colunas a 390 px (valores sobrepostos)."""
    css = _css()
    ultimo_640 = css[css.rindex("@media (max-width: 640px)"):]
    regra = _ultima_regra(ultimo_640, "body.pagina-conta .resumo-cards-conta.conta-kpis")
    assert "repeat(2, minmax(0, 1fr))" in regra


def test_gaveta_do_motivo_tem_respiro():
    """A moldura do "Por quê" do cartão deixava o texto colado no filete."""
    regra = css_rule_containing(
        _css(), ".detalhe-motivo,.detalhe-motivo-cartao",
        "border-left: 2px solid var(--accent)")
    assert "padding:" in regra and "border-left: 2px solid var(--accent)" in regra


def test_proxima_atualizacao_usa_a_fonte_do_texto():
    """Pedido do usuário (04/12): sem a fonte mono no meio da linha de status."""
    regra = _ultima_regra(_css(), ".badge-cooldown")
    assert "font-family: inherit" in regra and "tabular-nums" in regra


# ── Status (04/12, a partir da captura do usuário) ───────────────────

def _status_csmarket(monkeypatch, client):
    agora = time.time()
    _scan(monkeypatch, [{"name": "A", "score": 70, "price": 1.0, "fonte": "csmarket",
                         "coletado_em": agora - 7 * 3600}])
    original = scan_store.load_last_scan
    monkeypatch.setattr(scan_store, "load_last_scan",
                        lambda *a, **k: dict(original(), ts=agora - 7 * 3600))
    monkeypatch.setattr(scan_store, "load_rodada_top",
                        lambda *a, **k: {"ts": agora - 13 * 3600, "itens": 20, "alvos": 20})
    monkeypatch.setattr(scan_store, "load_historico_ciclos", lambda *a, **k: [
        {"ts": agora - 7 * 3600, "itens": 274, "alvos": 288, "mantidos": 8, "duracao_min": 4.8,
         "sucesso": True, "ritmo": 1.46, "falhas": ["Item X"], "pausas_429": 0}])
    return client.get("/status").data.decode("utf-8")


def test_status_top20_mostra_a_atualizacao_mais_recente(client, monkeypatch):
    html = _status_csmarket(monkeypatch, client)
    cartao = html.split("Última atualização do Top 20", 1)[1].split("</div>", 1)[0]
    assert "há 7 h" in cartao
    # 05/12: a rodada entre coletas (ritmo do Top 20) saiu da página pública.
    assert "Última rodada entre coletas" not in html


def test_status_com_fonte_de_fora_sem_textos_da_steam(client, monkeypatch):
    html = _status_csmarket(monkeypatch, client)
    assert "mais devagar que o normal" not in html
    assert "sem pausa da Steam" not in html
    assert "A Steam não enviou preço para estes itens" not in html
    assert 'class="saude-ciclos"' in html


def test_status_sem_repetir_a_cobertura(client, monkeypatch):
    html = _status_csmarket(monkeypatch, client)
    # 05/12 (pedido do usuário): só a barra visual em "Últimas coletas de
    # preços", sem os textos extras acima ou abaixo dela. Em 30/12 os
    # números saíram da tabela; em 31/12 ele pediu a conta de cada coleta.
    antes_da_tabela = html.split('class="tabela-candidatos tabela-status"', 1)[0]
    assert 'class="saude-ciclos"' in antes_da_tabela
    assert "itens com preço novo" not in antes_da_tabela
    assert "a mais recente à direita" not in antes_da_tabela
    assert "Itens que ficaram sem preço novo" not in antes_da_tabela
    # 31/12 (pedido do usuário: "verdade curta na superfície, prova atrás de um
    # toque"): a conta da última coleta fica no bloco fechado.
    abertura, detalhes = antes_da_tabela.split("<main", 1)[1].split('id="detalhes-da-coleta"', 1)
    assert "274" not in abertura and "274 de " in detalhes.split("</details>", 1)[0]
    assert "274" not in detalhes.split("</details>", 1)[1]
    assert "274 de " in html.split('class="tabela-candidatos tabela-status"', 1)[1]


def test_status_frases_na_fonte_do_texto():
    css = _css()
    for sel in (".estado-scan-proximo", ".cobertura-ciclo,\n.falhas-ciclo"):
        assert "font-family: inherit" in _ultima_regra(css, sel), sel
    from pathlib import Path
    tpl = (Path(__file__).resolve().parents[1] / "lodout" / "public_site" / "templates"
           / "status.html").read_text(encoding="utf-8")
    # 05/12 ("Deixar só a barra sem esses textos ai"): textos extras saíram.
    assert "Uma coleta por dia. Próxima" not in tpl
    assert "Uma vez por dia, os preços" not in tpl
    assert 'class="saude-ciclos"' in tpl


def test_buscar_e_filtros_preenchem_o_grupo_sem_borda_propria():
    """Captura do usuário (04/12): "Filtros" com 44 px e "Buscar" com 36 px
    vazavam do grupo de 32 px, com borda dupla."""
    regra = _ultima_regra(_css(), ".topo-busca-grupo .botao-spotlight-gatilho,\n.topo-busca-grupo .botao-filtro-topo")
    for trecho in ("height: 100%", "min-height: 0", "border: 0"):
        assert trecho in regra


def test_gaveta_ver_mais_sem_caixa_dentro_de_caixa():
    css = _css()
    lista = _ultima_regra(css, ".detalhe-motivo .lista-breakdown,\n.detalhe-motivo-cartao .lista-breakdown")
    assert "border: 0" in lista and "background: transparent" in lista
    itens = _ultima_regra(css, ".detalhe-motivo .lista-breakdown li,\n.detalhe-motivo-cartao .lista-breakdown li")
    assert "border-bottom: 0" in itens
    # O extrato da página do item segue emoldurado.
    assert "border: 1px solid var(--border)" in css_rule_containing(
        css, ".lista-breakdown.lista-motivos > li",
        "border: 1px solid var(--border)")


def test_icones_pequenos_com_halo_claro_atras_da_arma():
    """04/12: no Ranking o quadro quase preto engolia a arte escura das
    armas. Ícone pequeno com imagem ganha um halo claro no centro."""
    css = _css()
    bloco = css_rule_containing(
        css, ".icone-item-quadro.icone-item-quadro-compacto"
        ".icone-item-quadro-com-imagem",
        "radial-gradient")
    assert ".icone-item-quadro.icone-item-quadro-compacto.icone-item-quadro-com-imagem" in css
    assert ".tabela-itens .icone-item-quadro.icone-item-quadro-com-imagem" in css
    assert "radial-gradient(circle at 50% 45%, rgba(232, 230, 225, 0.18)" in bloco


def test_icone_3x_pede_144_e_rota_aceita():
    """06/12: quadro de 40 px em tela de densidade 3 baixava o de 192."""
    from lodout.public_site import icon_cache
    from lodout.public_site.server import _icone_3x
    assert _icone_3x("/icone/abc.webp?v=3") == "/icone/abc.webp?v=3&tam=144"
    assert _icone_3x("/icone/abc.webp?v=3&tam=96") == "/icone/abc.webp?v=3&tam=96"
    assert _icone_3x("https://cdn.example/x.png") == "https://cdn.example/x.png"
    assert 144 in icon_cache.TAMANHOS_PERMITIDOS


def test_templates_de_lista_nao_usam_192_no_3x():
    from pathlib import Path
    pasta = Path(__file__).resolve().parents[1] / "lodout" / "public_site" / "templates"
    for f in pasta.rglob("*.html"):
        for linha in f.read_text(encoding="utf-8").splitlines():
            if 'width="40"' in linha:
                assert "icon_url }} 3x" not in linha, f.name


def test_preload_da_inter_some_so_no_iphone_e_mac(client):
    """06/12: no iPhone/iPad/Mac o texto usa a fonte do sistema."""
    alvo = "fonts/inter-latin-opsz-normal.woff2"
    comum = client.get("/metodo", headers={"User-Agent": "Mozilla/5.0 (Linux; Android 14) Chrome/131.0"})
    assert alvo in comum.get_data(as_text=True).split("</head>")[0]
    for ua in ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) Safari/604.1",
               "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Safari/605.1.15"):
        cabeca = client.get("/metodo", headers={"User-Agent": ua}).get_data(as_text=True).split("</head>")[0]
        assert 'rel="preload" as="font"' not in cabeca
        assert "style.css" in cabeca
