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
    assert acao["target"]["urlTemplate"].endswith("/?q={search_term_string}")
    assert acao["query-input"] == "required name=search_term_string"


# ── Bloco 74: breadcrumb em todas as páginas editoriais ──────────────

@pytest.mark.parametrize("rota, nome", [
    ("/faq", "Perguntas frequentes"), ("/glossario", "Glossário"),
    ("/como-usar", "Como usar"), ("/privacidade", "Privacidade"),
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
