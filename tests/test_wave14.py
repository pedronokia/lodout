"""Wave 14 (04/12): um só h1 na home, oferta só com preço fresco, gráfico
de preço no item do catálogo e ícones no tamanho certo."""
from __future__ import annotations

import json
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
    assert '<h2 class="hero-title"' in html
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
    from pathlib import Path
    return (Path(__file__).resolve().parents[1] / "lodout" / "public_site" / "static"
            / "style.css").read_text(encoding="utf-8")


def _ultima_regra(css: str, seletor: str) -> str:
    padrao = re.escape(seletor) + r"\s*\{([^{}]*)\}"
    achados = re.findall(padrao, css)
    assert achados, seletor
    return achados[-1]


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
    regra = _ultima_regra(_css(), ".detalhe-motivo,\n.detalhe-motivo-cartao")
    assert "padding:" in regra and "border-left: 2px solid var(--accent)" in regra


def test_proxima_atualizacao_usa_a_fonte_do_texto():
    """Pedido do usuário (04/12): sem a fonte mono no meio da linha de status."""
    regra = _ultima_regra(_css(), ".badge-cooldown")
    assert "font-family: inherit" in regra and "tabular-nums" in regra
