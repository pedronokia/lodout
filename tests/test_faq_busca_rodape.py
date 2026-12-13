"""Rodada de 11/12 (3ª do rodapé): rodapé distribuído em tela larga, FAQ
completa e datada, e busca sem resultado que ensina."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from lodout import scan_store
from lodout.public_site import i18n_en, server

_CSS = Path(__file__).resolve().parents[1] / "lodout/public_site/static/style.css"
_FORNECEDORES = re.compile(r"pricempire|csmarket|skinstrack|csgotrader|buff", re.I)


def _visivel(html: str) -> str:
    html = html.split("<main", 1)[1].split("</main>", 1)[0]
    html = re.sub(r"<script.*?</script>", "", html, flags=re.S)
    return re.sub(r"<[^>]+>", " ", html)


@pytest.fixture
def client():
    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client()


# ── Rodapé ────────────────────────────────────────────────────────────


def test_rodape_em_grade_sem_vao_em_tela_larga():
    """Polimento de 13/12 (pedido do usuário: "colunas alinhadas sem vão
    enorme"): substitui o space-between de 12/12, que empurrava Explorar
    para o meio e Entenda para a borda. Agora marca, Explorar (duas colunas
    internas) e Entenda ficam numa grade fixa."""
    css = _CSS.read_text(encoding="utf-8")
    assert "Rodapé em tela larga (12/12, 4ª rodada" not in css
    bloco = css.split("/* 6. Rodapé limpo", 1)[1].split("/* ", 1)[0]
    assert "@media (min-width: 901px)" in bloco
    assert "grid-template-columns: minmax(0, 5fr) minmax(0, 7fr);" in bloco
    assert ".rodape-nav::before { content: none; }" in bloco
    assert ".rodape-nav-explorar" in bloco and "repeat(2, minmax(0, 1fr))" in bloco
    assert "justify-content: space-between" not in bloco


def test_spotlight_sem_resultado_ensina(client):
    """Busca rápida do topo (12/12): o mesmo bloco da busca vazia fica num
    <template> e o busca_topo.js copia abaixo do "Nenhum item encontrado"."""
    html = client.get("/metodo").data.decode("utf-8")
    tpl = html.split('<template id="spotlight-ensina">', 1)[1].split("</template>", 1)[0]
    assert tpl.count('class="busca-vazia-exemplo"') == 3
    assert 'id="titulo-busca-vazia-spotlight"' in tpl
    assert "nome da arma" in tpl and 'href="/ranking"' in tpl
    assert "coleção" not in tpl and "CS2" not in tpl
    js = (_CSS.parent / "busca_topo.js").read_text(encoding="utf-8")
    trecho = js.split("if (!lista.length) {", 1)[1].split("return;", 1)[0]
    assert 'getElementById("spotlight-ensina")' in trecho and "cloneNode(true)" in trecho


def test_spotlight_sem_resultado_em_ingles(client):
    client.set_cookie("pref_idioma", "en")
    html = client.get("/metodo").data.decode("utf-8")
    tpl = html.split('<template id="spotlight-ensina">', 1)[1].split("</template>", 1)[0]
    assert "What you can search for" in tpl and "See the Ranking" in tpl
    assert "Tip: search by weapon name" in tpl


def test_spotlight_e_pagina_sem_id_repetido(client, monkeypatch, tmp_path):
    _scan(tmp_path, monkeypatch)
    html = client.get("/?q=xyzabc").data.decode("utf-8")
    assert html.count('id="titulo-busca-vazia"') == 1
    assert html.count('id="titulo-busca-vazia-spotlight"') == 1


# ── FAQ ───────────────────────────────────────────────────────────────

_PERGUNTAS = (
    "O que é a nota?", "O que a nota não é?", "De onde vêm os preços?",
    "Com que frequência os preços atualizam?", "O link de afiliado altera a nota?",
    "O Lodout vende skins?", "Preciso de conta ou login?",
    "O que fica guardado de quem visita?", "Como avaliar o meu inventário?",
    "Como falar com o Lodout?",
)


def test_faq_cobre_os_temas_e_tem_data(client):
    html = client.get("/faq").data.decode("utf-8")
    for pergunta in _PERGUNTAS:
        assert pergunta in html
    assert '<time datetime="2026-12-12">Atualizada em 12 de dezembro de 2026.</time>' in html
    assert 'href="mailto:contato@lodout.com"' in html
    texto = _visivel(html)
    assert "CS2" not in texto and not _FORNECEDORES.search(texto)
    assert "lucro garantido" not in texto.lower()


def test_faq_jsonld_bate_com_as_perguntas_visiveis(client):
    html = client.get("/faq").data.decode("utf-8")
    bloco = re.search(r'<script type="application/ld\+json">\s*(\{[^<]*"FAQPage".*?)</script>', html, re.S)
    dados = json.loads(bloco.group(1))
    assert dados["dateModified"] == "2026-12-12"
    nomes = [q["name"] for q in dados["mainEntity"]]
    visiveis = re.findall(r'<h2 class="secao-titulo">(.*?)</h2>', html)
    assert nomes == visiveis
    assert not _FORNECEDORES.search(json.dumps(dados, ensure_ascii=False))


def test_faq_toda_em_ingles(client):
    client.set_cookie("pref_idioma", "en")
    html = client.get("/faq").data.decode("utf-8")
    assert "Updated on December 12, 2026." in html
    assert "Does Lodout sell skins?" in html and "Do affiliate links change the score?" in html
    texto = _visivel(html)
    for pergunta in _PERGUNTAS:
        assert pergunta not in texto
    template = (Path(__file__).resolve().parents[1] / "lodout/public_site/templates/faq.html").read_text(encoding="utf-8")
    for chave in re.findall(r"\bth?\('((?:[^'\\]|\\.)*)'", template):
        assert chave in i18n_en.TEXTOS, chave


# ── Busca sem resultado ───────────────────────────────────────────────


def _scan(tmp_path, monkeypatch):
    p = tmp_path / "scanner_last.json"
    scan_store.save_last_scan("Rifles", [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 80, "price": 100.0,
         "case_label": "", "pump_risk": {"level": "low"}, "category": "Rifles",
         "breakdown": []}], path=p)
    original = scan_store.load_last_scan
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: original(path=p))


def test_busca_sem_resultado_ensina(client, monkeypatch, tmp_path):
    _scan(tmp_path, monkeypatch)
    html = client.get("/?q=xyzabc").data.decode("utf-8")
    bloco = html.split('class="busca-vazia"', 1)[1].split("</section>", 1)[0]
    assert bloco.count('class="busca-vazia-exemplo"') == 3
    for termo in ("q=AK-47+Redline", "q=Glove+Case", "q=Copenhagen+2024+Legends"):
        assert termo in bloco
    assert "Skin" in bloco and "Caixa" in bloco and "Cápsula" in bloco
    assert "nome da arma" in bloco and 'href="/ranking"' in bloco
    # A busca não pesquisa nome de coleção: a dica não promete isso.
    assert "coleção" not in bloco


def test_busca_sem_resultado_em_ingles(client, monkeypatch, tmp_path):
    _scan(tmp_path, monkeypatch)
    client.set_cookie("pref_idioma", "en")
    html = client.get("/?q=xyzabc").data.decode("utf-8")
    bloco = html.split('class="busca-vazia"', 1)[1].split("</section>", 1)[0]
    assert "What you can search for" in bloco and "Glove Case" in bloco
    assert "See the Ranking" in bloco and "Capsule" in bloco


def test_busca_com_resultado_nao_mostra_o_bloco(client, monkeypatch, tmp_path):
    _scan(tmp_path, monkeypatch)
    html = client.get("/?q=redline").data.decode("utf-8")
    assert 'class="busca-vazia"' not in html


def test_online_e_visitas_na_coluna_da_marca(client):
    html = client.get("/metodo").data.decode("utf-8")
    rodape = html.split('<footer class="rodape"', 1)[1]
    marca = rodape.split('<div class="rodape-marca">', 1)[1].split('<nav class="rodape-nav"', 1)[0]
    base = rodape.split('<div class="rodape-base">', 1)[1]
    assert 'class="versao rodape-versao"' in marca
    assert 'rodape-versao' not in base


def test_contador_de_visitas_mantem_separador_de_milhar():
    # 12/12: ao subir para a coluna da marca, o contador passou a vir
    # antes do `set _sep` e saiu "2394" em vez de "2.394".
    tpl = (Path(__file__).resolve().parents[1]
           / "lodout/public_site/templates/partials/_rodape_links.html").read_text(encoding="utf-8")
    assert tpl.index("set _sep") < tpl.index('replace(",", _sep)')
