"""Página do item, item 17 do checklist (11/12): preço por desgaste com
StatTrak™/Souvenir lado a lado, itens parecidos, vendas por dia e a data do
preço no item do catálogo. Mais o polimento do rodapé e a quebra do texto
longo em /novidades, publicados na mesma rodada."""
from __future__ import annotations

import json
import re
import time
import urllib.parse
from datetime import date, timedelta
from pathlib import Path

import pytest

from lodout import fonte_csmarket, scan_store
from lodout.public_site import catalogo, server

_CSS = Path(__file__).resolve().parents[1] / "lodout/public_site/static/style.css"


def _r(nome, preco, nota, caixa="Phoenix Weapon Case (descontinuada, 2014)",
       categoria="Rifles", risco="low"):
    return {"name": nome, "category": categoria, "price": preco, "score": nota,
            "pump_risk": {"level": risco}, "case_label": caixa,
            "breakdown": [], "reasons": []}


_SCAN = {"ts": time.time(), "results": [
    _r("AK-47 | Redline (Field-Tested)", 142.5, 78),
    _r("AK-47 | Redline (Minimal Wear)", 310.0, 71),
    _r("StatTrak™ AK-47 | Redline (Field-Tested)", 389.9, 74),
    _r("AWP | Asiimov (Field-Tested)", 640.0, 81),
    _r("AWP | Asiimov (Well-Worn)", 500.0, 90),
    _r("P90 | Trigon (Field-Tested)", 22.4, 58),
    _r("SG 553 | Pulse (Field-Tested)", 8.5, 61),
    _r("AUG | Chameleon (Field-Tested)", 9.5, 40),
    _r("Nova | Antique (Field-Tested)", 7.0, 99, risco="high"),
    _r("AK-47 | Slate (Field-Tested)", 25.0, 82, caixa="Snakebite Case (ativa)"),
    _r("Glove Case", 55.0, 80, caixa="Glove Case (descontinuada, 2016)", categoria="Caixas"),
    _r("Clutch Case", 45.0, 78, caixa="Clutch Case (ativa)", categoria="Caixas"),
]}

_REDLINE = "/item/" + urllib.parse.quote("AK-47 | Redline (Field-Tested)")


@pytest.fixture(autouse=True)
def _dados_isolados(tmp_path, monkeypatch):
    from lodout import _paths
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(scan_store, "load_last_scan", lambda *a, **k: _SCAN)
    monkeypatch.setattr(server.signals, "load_item_history", lambda *a, **k: [])
    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _secao(html, id_titulo):
    ini = html.index(f'aria-labelledby="{id_titulo}"')
    return html[ini:html.index("</section>", ini)]


def _visivel(html):
    html = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S)
    return re.sub(r"<[^>]+>", " ", html)


# ── StatTrak™ e Souvenir lado a lado ─────────────────────────────────


def test_tabela_de_desgaste_com_stattrak_lado_a_lado(client):
    html = client.get(_REDLINE).data.decode("utf-8")
    sec = _secao(html, "titulo-outros-desgastes")
    cabecalho = sec.split("<thead>", 1)[1].split("</thead>", 1)[0]
    assert re.findall(r"<th scope=\"col\">([^<]+)</th>", cabecalho) == [
        "Desgaste", "Normal", "StatTrak™"]
    # Souvenir não existe para esta skin: a coluna não aparece.
    assert "Souvenir" not in sec
    # Desgaste sem nenhuma versão (Nova de Fábrica) não vira linha vazia.
    assert "Nova de Fábrica" not in sec
    assert 'aria-current="page"' in sec and "R$ 389,90" in sec
    # Pouco Usada sem StatTrak: "—", não um preço estimado.
    linha_mw = sec.split("Pouco Usada", 1)[1].split("</tr>", 1)[0]
    assert "R$ 310,00" in linha_mw and "tabela-desgastes-vazia" in linha_mw
    assert 'href="/item/StatTrak%E2%84%A2%20AK-47%20%7C%20Redline%20%28Field-Tested%29"' in sec \
        or "StatTrak%E2%84%A2" in sec


def test_partes_do_nome_com_estrela_e_versao():
    assert server._partes_do_nome("★ StatTrak™ Karambit | Fade (Factory New)") == (
        "★ ", "StatTrak™ ", "Karambit | Fade")
    assert server._partes_do_nome("Souvenir AWP | Dragon Lore (Field-Tested)") == (
        "", "Souvenir ", "AWP | Dragon Lore")
    assert server._partes_do_nome("Glove Case") is None


# ── Itens parecidos ──────────────────────────────────────────────────


def test_itens_parecidos_mesma_colecao_antes_e_ate_quatro(client):
    html = client.get(_REDLINE).data.decode("utf-8")
    sec = _secao(html, "titulo-itens-parecidos")
    nomes = re.findall(r'class="item-veja-nome" translate="no">([^<]+)<', sec)
    assert len(nomes) == 4
    # Uma versão por skin (a de maior nota: Asiimov Bem Desgastada, 90),
    # mesma coleção primeiro e por nota; nunca a própria skin.
    assert nomes[0].startswith("AWP | Asiimov") and "Bem Desgastada" in nomes[0]
    assert sum("Asiimov" in n for n in nomes) == 1
    assert not any("Redline" in n for n in nomes)
    # Risco alto fica fora (a página dele não aparece na lista pública).
    assert not any("Antique" in n for n in nomes)
    assert "Mesma coleção" in sec
    assert sec.count('href="/item/') == 4
    assert re.search(r"R\$ [\d.,]+", sec)


def test_itens_parecidos_mesma_arma_quando_sobra_vaga(client, monkeypatch):
    scan = {"ts": time.time(), "results": [
        _r("AK-47 | Redline (Field-Tested)", 142.5, 78),
        _r("AK-47 | Slate (Field-Tested)", 25.0, 82, caixa="Snakebite Case (ativa)"),
        _r("M4A4 | Howl (Field-Tested)", 9000.0, 70, caixa="Huntsman Weapon Case (descontinuada, 2014)"),
    ]}
    monkeypatch.setattr(scan_store, "load_last_scan", lambda *a, **k: scan)
    sec = _secao(client.get(_REDLINE).data.decode("utf-8"), "titulo-itens-parecidos")
    lista = sec.split('<ul class="item-veja-grid">', 1)[1]
    assert "AK-47 | Slate" in lista and "Mesma arma" in lista
    assert "Howl" not in lista


def test_caixa_sem_parecidos_nao_mostra_secao_vazia(client):
    html = client.get("/item/Glove%20Case").data.decode("utf-8")
    assert "titulo-itens-parecidos" not in html
    # A comparação por faixa de preço segue para caixas no bloco "Veja também".
    assert "Comparar na mesma faixa" in html


# ── Vendas por dia ───────────────────────────────────────────────────


def _gravar_cotacao(tmp_path_data, brl=5.0):
    from lodout import _paths
    (_paths.DATA_DIR / "cotacoes.json").write_text(json.dumps(
        {"USD": {"brl": brl, "data": date.today().isoformat(), "visto": time.time()},
         "ts": time.time()}), encoding="utf-8")


def test_vendas_por_dia_quatorze_dias_com_lacuna_honesta(client):
    hoje = date.today()
    dias = [((hoje - timedelta(days=i)).isoformat(), 20.0 + i, 10 + i)
            for i in range(2, 30) if i not in (5, 6)]
    fonte_csmarket.gravar_vendas("AK-47 | Redline (Field-Tested)", dias, time.time())
    _gravar_cotacao(None, brl=5.0)
    html = client.get(_REDLINE).data.decode("utf-8")
    sec = _secao(html, "titulo-vendas-por-dia")
    corpo = sec.split("<tbody>", 1)[1].split("</tbody>", 1)[0]
    assert corpo.count("<tr") == 14
    assert corpo.count("sem dado") == 2
    # Mais recente primeiro: 2 dias atrás, mediana 22 dólares x 5,00.
    primeiro = corpo.split("</tr>", 1)[0]
    assert (hoje - timedelta(days=2)).strftime("%d/%m") in primeiro
    assert "R$ 110,00" in primeiro and ">12<" in primeiro
    vendas_janela = sum(10 + i for i in range(2, 16) if i not in (5, 6))
    assert f"{vendas_janela} vendas em 12 dias com dado" in sec
    assert "Convertido de dólar pela cotação do Banco Central." in sec


def test_vendas_sem_dado_nao_mostra_secao(client):
    html = client.get(_REDLINE).data.decode("utf-8")
    assert "vendas-por-dia" not in html


def test_vendas_velhas_demais_nao_aparecem(client):
    velho = date.today() - timedelta(days=45)
    fonte_csmarket.gravar_vendas("AK-47 | Redline (Field-Tested)",
                                 [(velho.isoformat(), 20.0, 10)], time.time())
    assert "vendas-por-dia" not in client.get(_REDLINE).data.decode("utf-8")


def test_vendas_sem_cotacao_ficam_em_dolar():
    hoje = date.today()
    fonte_csmarket.gravar_vendas("X | Y (Field-Tested)",
                                 [((hoje - timedelta(days=1)).isoformat(), 3.5, 7)], time.time())
    app = server.create_app()
    with app.test_request_context("/"):
        v = server._vendas_por_dia("X | Y (Field-Tested)", hoje=hoje)
    assert v["em_dolar"] is True
    assert v["dias"][0]["mediana_fmt"] == "US$ 3,50"
    assert [d["mediana_fmt"] for d in v["dias"][1:]] == [None] * 13


def test_vendas_por_dia_em_ingles(client):
    hoje = date.today()
    fonte_csmarket.gravar_vendas("AK-47 | Redline (Field-Tested)",
                                 [((hoje - timedelta(days=1)).isoformat(), 20.0, 1234)], time.time())
    client.set_cookie("pref_idioma", "en")
    html = client.get(_REDLINE).data.decode("utf-8")
    sec = _secao(html, "titulo-vendas-por-dia")
    assert "Sales per day" in sec and "no data" in sec and "1,234" in sec
    assert "See also" in html
    assert "Wear" in html


# ── Data do preço no item do catálogo ────────────────────────────────


def test_item_do_catalogo_mostra_data_do_preco(monkeypatch):
    monkeypatch.setattr(scan_store, "load_last_scan", lambda *a, **k: None)
    monkeypatch.setattr(catalogo, "cambio", lambda *a, **k: 5.0)
    conn = catalogo.conectar()
    catalogo.gravar(conn, "SMGs", [{
        "hash_name": "MP9 | Starlight Protector (Field-Tested)", "price": 15.0, "listings": 42}])
    conn.close()
    app = server.create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    html = c.get("/item/" + urllib.parse.quote("MP9 | Starlight Protector (Field-Tested)")).data.decode("utf-8")
    # 31/12: o resumo do item tem um padrão só (`res-*`); só a classe mudou.
    assert re.search(r'class="res-apoio card-preco-data">coletado (há|agora)[^<]*<', html)
    c.set_cookie("pref_idioma", "en")
    html_en = c.get("/item/" + urllib.parse.quote("MP9 | Starlight Protector (Field-Tested)")).data.decode("utf-8")
    assert re.search(r'card-preco-data">collected [^<]*<', html_en)


# ── Regras do site nas partes novas ──────────────────────────────────


def test_partes_novas_sem_cs2_nem_fornecedor(client):
    hoje = date.today()
    fonte_csmarket.gravar_vendas("AK-47 | Redline (Field-Tested)",
                                 [((hoje - timedelta(days=1)).isoformat(), 20.0, 3)], time.time())
    texto = _visivel(client.get(_REDLINE).data.decode("utf-8").split("</head>")[1])  # 01/01/2027: a sigla vale no <head>
    assert "CS2" not in texto
    assert not re.search(r"pricempire|csmarket|skinstrack|csgotrader", texto, re.I)


# ── Rodapé (2ª rodada) e /novidades ──────────────────────────────────


def test_rodape_explorar_numa_coluna_e_perto_da_marca():
    css = _CSS.read_text(encoding="utf-8")
    bloco = css.split("2ª rodada: \"sobrou vazio\"", 1)[1]
    assert "grid-template-columns: 440px max-content;" in bloco
    assert "justify-content: start;" in bloco
    assert ".rodape-nav-links" not in bloco


def test_rodape_explorar_sem_subcolunas(client):
    html = client.get("/metodo").data.decode("utf-8")
    explorar = html.split('class="rodape-nav-grupo rodape-nav-explorar"', 1)[1].split("</div>", 1)[0]
    ferramentas = html.split('class="rodape-nav-grupo rodape-nav-ferramentas"', 1)[1].split("</div>", 1)[0]
    assert "rodape-nav-links" not in explorar
    assert explorar.count("<a ") == 6  # 01/01/2027, ok do usuário: três links novos
    assert ferramentas.count("<a ") == 6


def test_novidades_quebra_endereco_longo():
    css = _CSS.read_text(encoding="utf-8")
    bloco = css.split("/* /novidades (11/12)", 1)[1].split("}", 1)[0]
    assert ".lista-novidades .novidade-texto" in bloco and "overflow-wrap: anywhere;" in bloco


def test_css_mesma_faixa_nao_estoura_no_celular():
    css = (Path(__file__).resolve().parents[1] / "lodout" / "public_site" / "static" / "style.css").read_text(encoding="utf-8")
    bloco = css[css.index("Comparar na mesma faixa de preço (11/12)"):]
    assert "grid-template-columns: minmax(0, 1fr)" in bloco
    assert "white-space: normal" in bloco
    assert "overflow-wrap: anywhere" in bloco
