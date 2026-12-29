"""O que vem na caixa, /caixas sem números repetidos e /comparar com
comparações prontas (26/12). Só apresentação: nada disto entra na nota."""
import re
import time

import pytest

from lodout import tradeup_base
from lodout.public_site import caixa_conteudo, server


def _precos(nomes):
    return {n: {"preco": 500.0 if "★" in n else 2.0 if "Field" in n else 5.0,
                "ts": time.time() - 60, "icon": "abc"} for n in nomes}


@pytest.fixture
def cliente(monkeypatch):
    agora = time.time()

    def item(nome, nota, preco, volume, cor=""):
        return {"name": nome, "category": "Caixas" if cor else "Rifles", "score": nota, "price": preco,
                "case_label": "", "breakdown": [], "pump_risk": {"level": "low"},
                "volume": volume, "supply": 900, "name_color": cor}
    itens = [item("Fracture Case", 90, 2.4, 9000, "b0c3d9"),
             item("Kilowatt Case", 80, 0.7, 20000, "b0c3d9"),
             item("AK-47 | Redline (Field-Tested)", 85, 140.0, 90),
             item("AK-47 | Redline (Minimal Wear)", 60, 400.0, 9)]
    monkeypatch.setattr(server.scan_store, "load_last_scan",
                        lambda *a, **k: {"ts": agora, "results": [dict(i) for i in itens]})
    monkeypatch.setattr(server, "_historico_do_item", lambda n: [
        {"ts": agora - (40 - i) * 86400, "price": 100.0 + i} for i in range(41)])
    monkeypatch.setattr(caixa_conteudo.catalogo, "precos_datados", _precos)
    return server.create_app().test_client()


def _texto(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def test_chances_oficiais_somam_100():
    assert round(sum(caixa_conteudo.CHANCES.values()), 3) == 100.0
    assert [caixa_conteudo._um_em(c) for c in caixa_conteudo.CHANCES.values()] == [
        "4 em 5", "1 em 6", "1 em 31", "1 em 156", "1 em 391"]


def test_todas_as_caixas_de_armas_tem_as_5_raridades(monkeypatch):
    monkeypatch.setattr(caixa_conteudo.catalogo, "precos_datados", _precos)
    nomes = {c["nome"] for col in tradeup_base.carregar()["colecoes"].values()
             for c in col["containers"] if c["tipo"] == "caixa"}
    assert len(nomes) >= 42
    for nome in nomes:
        grupos = caixa_conteudo.conteudo(nome)["grupos"]
        assert len(grupos) == 5 and all(g["itens"] for g in grupos), nome


def test_fora_das_caixas_de_armas_nao_ha_chance():
    for nome in ("Sealed Genesis Terminal", "Sealed Dead Hand Terminal",
                 "Stockholm 2021 Legends Sticker Capsule", "Nao Existe Case"):
        assert caixa_conteudo.conteudo(nome) is None


def test_preco_velho_ou_ausente_nao_vira_preco_de_hoje(monkeypatch):
    velho = time.time() - 40 * 86400
    monkeypatch.setattr(caixa_conteudo.catalogo, "precos_datados",
                        lambda ns: {n: {"preco": 3.0, "ts": velho, "icon": None} for n in ns})
    c = caixa_conteudo.conteudo("Fracture Case")
    assert all(g["min"] is None and g["max"] is None for g in c["grupos"])


def test_pagina_da_caixa_mostra_chances_precos_e_raridade_certa(cliente):
    html = cliente.get("/item/Fracture%20Case").get_data(as_text=True)
    txt = _texto(html)
    assert 'id="o-que-vem"' in html and html.count('class="caixa-grupo raridade-') == 5
    assert "79,9%" in txt and "0,26%" in txt and "1 em 391" in txt
    assert "Hoje elas custam de R$ 2,00 a R$ 5,00." in txt
    assert "Para abrir é preciso uma chave" in txt
    assert "Nível Básico" in txt and "Nível Consumidor" not in txt
    arma = cliente.get("/item/AK-47%20%7C%20Redline%20(Field-Tested)").get_data(as_text=True)
    assert 'id="o-que-vem"' not in arma


def test_pagina_da_caixa_em_ingles(cliente):
    cliente.set_cookie("pref_idioma", "en")
    txt = _texto(cliente.get("/item/Fracture%20Case").get_data(as_text=True))
    assert "What&#39;s in this case" in txt or "What's in this case" in txt
    assert "79.9%" in txt and "1 in 391" in txt and "Mil-Spec Grade" in txt
    assert "Base Grade" in txt


def test_caixas_sem_quadro_repetido_e_com_variacao(cliente):
    html = cliente.get("/caixas").get_data(as_text=True)
    assert "caixas-kpi" not in html
    assert 'data-filtro-status="ativa"' in html  # os números seguem nas abas
    assert _texto(html).count("Subiu 5,3% em 7 dias") == 2  # leitor de tela
    # À vista, o período é dito uma vez, no alto da lista (29/12).
    assert html.count("Variação em 7 dias") == 1 and "var-rotulo" not in html


def test_comparar_vazio_oferece_comparacoes_prontas(cliente):
    html = cliente.get("/comparar").get_data(as_text=True)
    txt = _texto(html)
    assert "Comparar Top 3 de hoje" in txt
    assert "As 2 caixas mais vendidas do dia" in txt
    assert "A mesma skin em 2 desgastes" in txt
    links = re.findall(r'comparar-pronta" href="([^"]+)"', html)
    assert len(links) == 3
    assert "Kilowatt" in links[1].split("Fracture")[0]  # mais vendida primeiro
    for link in links:
        assert cliente.get(link.replace("&amp;", "&")).status_code == 200
