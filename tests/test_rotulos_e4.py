"""Verdade de rótulo, Etapa 4 (18/12): rótulos e filtros dizem o que contam.
Cápsulas com os anos que existem (2023 e 2020 faltavam) e "sem ano
registrado" quando não há ano; motivo que combina com a nota; total de
/caixas e aba da home dizem que incluem pacotes; taxa da Steam "sobre o
líquido"; aviso de afiliado no topo do guia; lojas parceiras pelo nome;
nada de "CS2" no texto visível do changelog."""
from __future__ import annotations

import re
import time

import pytest

from lodout import scan_store
from lodout.public_site import afiliados, changelog, server


def _r(nome, nota, categoria, preco=5.0, reasons=None):
    reasons = reasons or []
    breakdown = []
    for m in reasons:
        pts = int(re.search(r"\(([+-]\d+)\)", m).group(1))
        breakdown.append({"factor": f"f{len(breakdown)}", "delta": pts, "label": m})
    return {"name": nome, "category": categoria, "price": preco, "score": nota,
            "pump_risk": {"level": "low"}, "case_label": "", "breakdown": breakdown,
            "reasons": reasons}


_SCAN = {"ts": time.time(), "results": [
    _r("Paris 2023 Legends Sticker Capsule", 60, "Cápsulas"),
    _r("2020 RMR Legends", 55, "Cápsulas"),
    _r("Copenhagen 2024 Legends Sticker Capsule", 50, "Cápsulas"),
    _r("Katowice 2019 Legends (Holo/Foil)", 40, "Cápsulas"),
    _r("Jackass Sticker Capsule", 0, "Cápsulas",
       reasons=["Preço abaixo de R$ 5 (+10)", "Caindo em todos os períodos (-15)"]),
    _r("Fracture Case", 70, "Caixas"),
    _r("Glove Case", 65, "Caixas"),
]}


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


def _texto(html):
    html = re.sub(r"<(script|style|template)\b.*?</\1>", " ", html, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def test_capsulas_mostram_os_anos_que_existem_e_sem_ano(client):
    html = client.get("/capsulas").data.decode("utf-8")
    anos = re.findall(r'data-filtro-ano="([^"]+)"', html)
    assert "2023" in anos and "2020" in anos and "2024" in anos
    assert "legacy" in anos and "sem" in anos
    assert "sem ano registrado" in html


def test_nota_zero_nao_mostra_motivo_positivo(client):
    html = client.get("/capsulas").data.decode("utf-8")
    linha = html.split('data-caixa-nome="jackass', 1)[1].split("</li>", 1)[0]
    assert "+10" not in linha
    # 31/12 (pedido do usuário): o cartão não traz mais o motivo.
    assert "15" not in linha.split("guia-item-metricas", 1)[1]


def test_motivo_da_nota_combina_com_o_sentido():
    assert server._motivo_da_nota({"score": 0, "reasons": ["A (+10)"]}) is None
    assert server._motivo_da_nota({
        "score": 10, "reasons": ["A (+10)"],
        "breakdown": [{"delta": 10, "label": "A (+10)"}, {"delta": -5, "label": "B (-5)"},
                      {"delta": -15, "label": "C (-15)"}]}) == "C (-15)"
    assert server._motivo_da_nota({"score": 90, "reasons": ["B (+14)"]}) == "B (+14)"


def test_aba_e_total_dizem_que_incluem_pacotes(client):
    home = client.get("/catalogo").data.decode("utf-8")
    assert "Caixas e pacotes" in home


def test_taxa_da_steam_sobre_o_liquido():
    from pathlib import Path
    raiz = Path(__file__).resolve().parents[1] / "lodout/public_site/templates"
    avaliar = (raiz / "avaliar.html").read_text(encoding="utf-8")
    tradeup = (raiz / "trade_up.html").read_text(encoding="utf-8")
    assert "−15%" not in avaliar
    assert "taxa de 15% sobre o líquido" in avaliar
    assert "sobre o líquido" in tradeup


def test_guia_fora_da_steam_tem_aviso_de_afiliado_no_topo(client):
    html = client.get("/guias/mais-baratos-fora-da-steam").data.decode("utf-8")
    cabecalho = html.index("</header>", html.index('class="cabecalho-pagina"'))
    aviso = html.index("guia-aviso-afiliado")
    assert aviso > cabecalho
    lista = html.find('id="caixas-lista"')
    assert lista == -1 or aviso < lista
    assert "comissão" in html


def test_transparencia_lista_as_lojas_parceiras(client, monkeypatch):
    monkeypatch.setattr(afiliados, "ativos", lambda: [
        {"nome": "DMarket"}, {"nome": "Tradeit"}])
    texto = _texto(client.get("/transparencia").data.decode("utf-8"))
    assert "Lojas parceiras hoje: DMarket, Tradeit" in texto


def test_changelog_sem_cs2_visivel(client):
    texto = _texto(client.get("/changelog").data.decode("utf-8"))
    assert not re.search(r"\bCS2\b", texto)
    assert not any(re.search(r"\bCS2\b", str(e)) for e in changelog.__dict__.values()
                   if isinstance(e, (list, tuple)))
