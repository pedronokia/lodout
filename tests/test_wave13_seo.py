"""Wave 13 (04/12): dados estruturados (JSON-LD) e sitemap."""
from __future__ import annotations

import json
import re

import pytest

from lodout.public_site.server import create_app


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _jsonld(html: str) -> "list[dict]":
    blocos = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, flags=re.S)
    return [json.loads(b) for b in blocos]


def _do_tipo(html: str, tipo: str) -> "list[dict]":
    return [b for b in _jsonld(html) if b.get("@type") == tipo]


# ── Bloco 73: busca do site no resultado do Google ───────────────────

def test_home_declara_searchaction_da_busca(client):
    site = _do_tipo(client.get("/").data.decode("utf-8"), "WebSite")
    assert len(site) == 1
    acao = site[0]["potentialAction"]
    assert acao["@type"] == "SearchAction"
    assert acao["target"]["urlTemplate"].endswith("/catalogo?q={search_term_string}")
    assert acao["query-input"] == "required name=search_term_string"


# ── Bloco 74: breadcrumb em todas as páginas editoriais ──────────────

@pytest.mark.parametrize("rota, nome", [
    ("/faq", "Perguntas frequentes"), ("/glossario", "Glossário"),
    ("/como-usar", "Como usar"), ("/privacidade", "Privacidade"),
    ("/cookies", "Política de cookies"),
    ("/changelog", "Mudanças"), ("/api", "API"), ("/comparar", "Comparar itens"),
])
def test_paginas_editoriais_tem_breadcrumb(client, rota, nome):
    resp = client.get(rota)
    assert resp.status_code == 200, rota
    trilha = _do_tipo(resp.data.decode("utf-8"), "BreadcrumbList")
    assert len(trilha) == 1
    itens = trilha[0]["itemListElement"]
    assert [i["position"] for i in itens] == [1, 2]
    assert itens[0]["name"] == "Lodout" and itens[1]["name"] == nome
    assert itens[1]["item"].endswith(rota)


# ── Bloco 75: item do catálogo (sem nota) ────────────────────────────

@pytest.fixture
def catalogo_isolado(tmp_path, monkeypatch):
    from lodout import _paths, scan_store
    from lodout.public_site import catalogo
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(catalogo, "CAMBIO_FIXO", 1.0)
    monkeypatch.setattr(scan_store, "load_last_scan", lambda *a, **k: None)
    return catalogo


def _gravar(catalogo, nome, agora, listings=40):
    conn = catalogo.conectar()
    catalogo.gravar(conn, "Rifles", [{"hash_name": nome, "price": 12.5, "listings": listings}],
                    agora=agora)
    conn.close()


def test_item_do_catalogo_com_preco_do_dia_tem_oferta(client, catalogo_isolado):
    import time
    _gravar(catalogo_isolado, "AK-47 | Teste Fresco (Field-Tested)", time.time() - 3600)
    html = client.get("/item/AK-47 | Teste Fresco (Field-Tested)").data.decode("utf-8")
    produto = _do_tipo(html, "Product")[0]
    assert "AK-47" in produto["name"]
    assert produto["offers"]["price"] == "12.50" and produto["offers"]["priceCurrency"] == "BRL"
    assert produto["offers"]["availability"] == "https://schema.org/InStock"
    assert produto["offers"]["url"].startswith("https://steamcommunity.com/market/listings/730/")
    trilha = _do_tipo(html, "BreadcrumbList")[0]["itemListElement"]
    assert trilha[1]["name"] == produto["name"]


def test_item_do_catalogo_com_preco_parado_nao_tem_oferta(client, catalogo_isolado):
    import time
    _gravar(catalogo_isolado, "AK-47 | Teste Parado (Field-Tested)", time.time() - 5 * 86400)
    html = client.get("/item/AK-47 | Teste Parado (Field-Tested)").data.decode("utf-8")
    produto = _do_tipo(html, "Product")[0]
    assert "offers" not in produto
    assert "atualizado há 5 dias" in produto["description"]


def test_item_do_catalogo_sem_anuncio_fica_fora_de_estoque(client, catalogo_isolado):
    import time
    _gravar(catalogo_isolado, "AK-47 | Teste Vazio (Field-Tested)", time.time(), listings=0)
    html = client.get("/item/AK-47 | Teste Vazio (Field-Tested)").data.decode("utf-8")
    assert _do_tipo(html, "Product")[0]["offers"]["availability"] == "https://schema.org/OutOfStock"


# ── Bloco 76: sitemap do catálogo ────────────────────────────────────

def test_sitemap_do_catalogo_so_com_preco_valido(client, catalogo_isolado, monkeypatch):
    import time
    import xml.etree.ElementTree as ET
    from lodout import scan_store
    agora = time.time()
    _gravar(catalogo_isolado, "AK-47 | Fresco (Field-Tested)", agora - 3600, listings=10)
    _gravar(catalogo_isolado, "AK-47 | Semana (Field-Tested)", agora - 7 * 86400, listings=90)
    _gravar(catalogo_isolado, "AK-47 | Velho (Field-Tested)", agora - 40 * 86400)
    _gravar(catalogo_isolado, "AK-47 | Com Nota (Field-Tested)", agora)
    monkeypatch.setattr(scan_store, "load_last_scan", lambda *a, **k: {
        "ts": agora, "results": [{"name": "AK-47 | Com Nota (Field-Tested)", "score": 50}]})
    resp = client.get("/sitemap-catalogo.xml")
    assert resp.status_code == 200 and resp.mimetype == "application/xml"
    assert resp.headers["Cache-Control"] == "public, max-age=3600"
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    urls = ET.fromstring(resp.data).findall("s:url", ns)
    locs = [u.find("s:loc", ns).text for u in urls]
    # Mais anunciado primeiro; sem o parado há 40 dias; sem o que já tem nota.
    assert [l.rsplit("/item/", 1)[1] for l in locs] == [
        "AK-47%20%7C%20Semana%20(Field-Tested)", "AK-47%20%7C%20Fresco%20(Field-Tested)"]
    assert urls[0].find("s:lastmod", ns).text == time.strftime(
        "%Y-%m-%d", time.gmtime(agora - 7 * 86400))


def test_sitemap_do_catalogo_sem_banco_e_vazio_e_valido(client, catalogo_isolado):
    import xml.etree.ElementTree as ET
    resp = client.get("/sitemap-catalogo.xml")
    assert resp.status_code == 200
    assert ET.fromstring(resp.data).tag.endswith("urlset")


def test_robots_lista_os_dois_sitemaps(client):
    corpo = client.get("/robots.txt").data.decode("utf-8")
    assert "sitemap-catalogo.xml\n" in corpo
    assert corpo.rstrip("\n").endswith("/sitemap.xml")


def test_sitemap_do_catalogo_respeita_o_teto(catalogo_isolado, monkeypatch):
    import time
    monkeypatch.setattr(catalogo_isolado, "SITEMAP_MAX", 2)
    for i in range(4):
        _gravar(catalogo_isolado, f"Item {i}", time.time(), listings=i)
    assert [n for n, _t in catalogo_isolado.nomes_para_sitemap()] == ["Item 3", "Item 2"]


# ── Bloco 77: todo JSON-LD do site é JSON válido e bem escapado ─────

# Sem "/": a rota /item/<nome> não aceita barra, e nome da Steam não tem.
_NOME_DIFICIL = 'Sticker | "Aspas" & Cia <Holo>'

_PAGINAS = ["/", "/ranking", "/metodo", "/sobre", "/status", "/novidades", "/faq",
            "/glossario", "/como-usar", "/privacidade", "/cookies", "/changelog", "/api", "/comparar"]


@pytest.fixture
def scan_com_nome_dificil(monkeypatch):
    import time
    from lodout import scan_store
    item = {"name": _NOME_DIFICIL, "score": 70, "price": 10.0, "case_label": "",
            "pump_risk": {"level": "low"}, "category": "Adesivos",
            "breakdown": [{"factor": "spread", "delta": 25,
                           "label": 'Fácil de "comprar" & vender (+25)'}]}
    monkeypatch.setattr(scan_store, "load_last_scan",
                        lambda *a, **k: {"ts": time.time(), "category": "", "results": [dict(item)]})


def _validar_jsonld(html: str, onde: str) -> int:
    blocos = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, flags=re.S)
    for bruto in blocos:
        try:
            dado = json.loads(bruto)
        except ValueError as e:  # pragma: no cover - a mensagem é o diagnóstico
            raise AssertionError(f"JSON-LD inválido em {onde}: {e}\n{bruto[:300]}")
        assert dado.get("@context") == "https://schema.org", onde
        assert isinstance(dado.get("@type"), str) and dado["@type"], onde
        # Entidade HTML dentro de JSON quebra endereços ("&amp;" no lugar de "&").
        assert "&amp;" not in bruto and "&#34;" not in bruto and "&#39;" not in bruto, onde
        if dado["@type"] == "BreadcrumbList":
            posicoes = [i["position"] for i in dado["itemListElement"]]
            assert posicoes == list(range(1, len(posicoes) + 1)), onde
    return len(blocos)


@pytest.mark.parametrize("rota", _PAGINAS)
def test_jsonld_das_paginas_publicas(client, scan_com_nome_dificil, rota):
    resp = client.get(rota)
    assert resp.status_code == 200, rota
    assert _validar_jsonld(resp.data.decode("utf-8"), rota) >= 1, f"{rota} sem JSON-LD"


def test_jsonld_do_item_com_nome_dificil(client, scan_com_nome_dificil):
    from urllib.parse import quote
    html = client.get("/item/" + quote(_NOME_DIFICIL, safe="")).data.decode("utf-8")
    assert _validar_jsonld(html, "item") >= 2
    produto = _do_tipo(html, "Product")[0]
    assert produto["name"].endswith('"Aspas" & Cia <Holo>')
    # tojson escapa < > & como \u003c etc.: nada no bloco abre ou fecha tag.
    bloco = html.split('"@type": "Product"', 1)[1].split("</script>", 1)[0]
    assert "<Holo>" not in bloco and "\\u003cHolo\\u003e" in bloco
