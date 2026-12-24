"""Testes da página /caixas (Wave 50) e responsividade mobile-first de guias."""
from __future__ import annotations

import pytest

from lodout.public_site import estaticos_minificados, server


@pytest.fixture()
def cliente():
    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_caixas_responde_200_em_pt_e_en(cliente):
    r_pt = cliente.get("/caixas")
    assert r_pt.status_code == 200
    html_pt = r_pt.get_data(as_text=True)
    assert "Caixas de Counter-Strike 2" in html_pt
    assert "caixas.js" in html_pt
    assert 'style="' not in html_pt
    assert "CS2" not in html_pt
    assert "0 a 100" not in html_pt

    cliente.set_cookie("pref_idioma", "en")
    r_en = cliente.get("/caixas")
    assert r_en.status_code == 200
    html_en = r_en.get_data(as_text=True)
    assert "Counter-Strike 2 cases" in html_en
    assert "This page is only in Portuguese" not in html_en
    assert 'style="' not in html_en


def test_caixas_esta_no_sitemap_rodape_e_guias(cliente):
    r_sm = cliente.get("/sitemap.xml")
    assert r_sm.status_code == 200
    assert "/caixas</loc>" in r_sm.get_data(as_text=True)

    r_home = cliente.get("/")
    assert r_home.status_code == 200
    assert 'href="/caixas"' in r_home.get_data(as_text=True)

    r_guias = cliente.get("/guias")
    assert r_guias.status_code == 200
    assert 'href="/caixas"' in r_guias.get_data(as_text=True)


def test_caixas_js_registrado_e_csp_safe(cliente):
    assert "caixas.js" in estaticos_minificados.ARQUIVOS
    r_js = cliente.get("/static/caixas.js")
    assert r_js.status_code == 200
    js = r_js.get_data(as_text=True)
    assert "data-filtro-status" in js
    assert ".style." not in js


def test_capsulas_responde_200_em_pt_e_en(cliente):
    r_pt = cliente.get("/capsulas")
    assert r_pt.status_code == 200
    html_pt = r_pt.get_data(as_text=True)
    assert "Cápsulas de Counter-Strike 2" in html_pt
    assert "caixas.js" in html_pt
    assert 'style="' not in html_pt
    assert "CS2" not in html_pt
    assert "0 a 100" not in html_pt

    cliente.set_cookie("pref_idioma", "en")
    r_en = cliente.get("/capsulas")
    assert r_en.status_code == 200
    html_en = r_en.get_data(as_text=True)
    assert "Counter-Strike 2 capsules" in html_en
    assert "This page is only in Portuguese" not in html_en
    assert 'style="' not in html_en


def test_capsulas_esta_no_sitemap_rodape_e_guias(cliente):
    r_sm = cliente.get("/sitemap.xml")
    assert r_sm.status_code == 200
    assert "/capsulas</loc>" in r_sm.get_data(as_text=True)

    r_home = cliente.get("/")
    assert r_home.status_code == 200
    assert 'href="/capsulas"' in r_home.get_data(as_text=True)

    r_guias = cliente.get("/guias")
    assert r_guias.status_code == 200
    assert 'href="/capsulas"' in r_guias.get_data(as_text=True)


def test_capsulas_tem_chips_de_major_e_js_com_desconto(cliente, monkeypatch):
    # Os anos dos chips saem das cápsulas da página (18/12): sem cápsula de
    # um ano, sem o chip dele.
    from lodout import scan_store
    caps = [{"name": nome, "category": "Cápsulas", "price": 5.0, "score": 50,
             "pump_risk": {"level": "low"}, "case_label": "", "breakdown": []}
            for nome in ("Austin 2025 Legends Sticker Capsule",
                         "Boston 2018 Legends (Holo/Foil)")]
    monkeypatch.setattr(scan_store, "load_last_scan",
                        lambda *a, **k: {"ts": 1796750000.0, "results": caps})
    r = cliente.get("/capsulas")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert 'data-filtro-ano="2025"' in html
    assert 'data-filtro-ano="legacy"' in html
    assert "Total hoje" in html

    r_js = cliente.get("/static/caixas.js")
    assert r_js.status_code == 200
    js = r_js.get_data(as_text=True)
    assert "data-filtro-ano" in js
    assert "data-caixa-desconto" in js
    assert ".style." not in js


def test_guias_hub_tem_3_ferramentas_e_rifles_tem_filtro_por_arma(cliente, monkeypatch):
    from lodout import scan_store

    fake_scan = {
        "ts": 1796750000.0,
        "results": [
            {
                "name": "AK-47 | Redline (Field-Tested)",
                "category": "Rifles",
                "price": 120.0,
                "score": 82,
                "pump_risk": {"level": "low"},
                "trend_code": "rising",
                "zscore": {"z": -1.2, "mean": 140.0, "std": 10.0},
            },
            {
                "name": "AWP | Hyper Beast (Field-Tested)",
                "category": "Rifles",
                "price": 185.0,
                "score": 85,
                "pump_risk": {"level": "low"},
                "trend_code": "stable",
                "zscore": {"z": -0.8, "mean": 200.0, "std": 12.0},
            },
        ],
    }
    monkeypatch.setattr(server.scan_store, "load_last_scan", lambda *a, **kw: fake_scan)

    r_hub = cliente.get("/guias")
    assert r_hub.status_code == 200
    html_hub = r_hub.get_data(as_text=True)
    assert "guias-hubs-grade" in html_hub
    assert 'href="/caixas"' in html_hub
    assert 'href="/capsulas"' in html_hub
    assert 'href="/calculadora"' in html_hub

    r_rifles = cliente.get("/guias/melhores-rifles")
    assert r_rifles.status_code == 200
    html_r = r_rifles.get_data(as_text=True)
    assert 'data-filtro-status="ak47"' in html_r
    assert 'data-filtro-status="awp"' in html_r
    assert 'data-caixa-status="ak47"' in html_r
    assert 'data-caixa-status="awp"' in html_r
    assert "caixas.js" in html_r

    r_media = cliente.get("/guias/abaixo-da-media")
    assert r_media.status_code == 200
    html_m = r_media.get_data(as_text=True)
    assert 'data-ordenar="desvio"' in html_m
    assert 'data-caixa-desvio="14"' in html_m


def test_drop_ativo_conta_so_o_que_o_registro_diz_estar_no_drop(cliente, monkeypatch):
    """Contagem de 13/12: pacote de lembrança, caixa de música e item sem
    registro iam para "Drop ativo" por exclusão (133 de 170 no ar)."""
    itens = [
        {"name": "Kilowatt Case", "category": "Caixas", "price": 3.0, "score": 60},
        {"name": "Chroma 2 Case", "category": "Caixas", "price": 9.0, "score": 55},
        {"name": "Paris 2023 Anubis Souvenir Package", "category": "Caixas", "price": 5.0, "score": 50},
        {"name": "NIGHTMODE Music Kit Box", "category": "Caixas", "price": 20.0, "score": 40},
    ]
    monkeypatch.setattr(server.scan_store, "load_last_scan", lambda: {"ts": 0, "results": []})
    monkeypatch.setattr(server, "_candidatos_filtrados", lambda *a, **k: [dict(i) for i in itens])
    html = cliente.get("/caixas").get_data(as_text=True)
    import re
    abas = dict(re.findall(r'data-filtro-status="(\w+)"[^>]*>[^<]*<span class="caixas-aba-n">(\d+)<', html))
    assert abas == {"todas": "4", "ativa": "1", "descontinuada": "1", "outra": "2"}
    assert html.count('data-caixa-status="ativa"') == 1
    assert html.count('data-caixa-status="outra"') == 2


def test_skins_acompanhadas_conta_o_conteudo_real_da_caixa(cliente, monkeypatch):
    """14/12: "N de M skins acompanhadas". M vem dos arquivos do jogo (armas
    da coleção + facas e luvas do sorteio raro) e N é quantas delas estão
    na coleta, cada desgaste e versão uma vez só. Antes o número contava
    cada anúncio (131 na Caixa de Luvas) e depois o campo `case` do item,
    que casava "Sport Gloves" por trecho e jogava luvas de OUTRAS caixas na
    de Luvas (75)."""
    total = len(server._skins_da_caixa("Glove Case"))
    assert total == 41                         # 17 armas + 24 luvas
    assert len(server._skins_da_caixa("Shadow Case")) == 29
    assert server._skins_da_caixa("Caixa que não existe") is None
    itens = [{"name": "Glove Case", "category": "Caixas", "price": 3.0, "score": 60}]
    variantes = [
        # Glove Case: 2 skins de arma e 1 luva, em várias versões.
        "M4A4 | Buzz Kill (Factory New)", "StatTrak™ M4A4 | Buzz Kill (Minimal Wear)",
        "USP-S | Cyrex (Field-Tested)",
        "★ Sport Gloves | Pandora's Box (Field-Tested)",
        "★ Sport Gloves | Pandora's Box (Minimal Wear)",
        # Luva de OUTRA caixa (Hydra), com "case" errado: não conta.
        "★ Sport Gloves | Vice (Field-Tested)",
        # Skin de outra caixa: não conta.
        "AK-47 | Redline (Field-Tested)",
    ]
    resultados = [{"name": n, "case": "Glove Case", "category": "Rifles"} for n in variantes]
    monkeypatch.setattr(server.scan_store, "load_last_scan", lambda: {"ts": 0, "results": resultados})
    monkeypatch.setattr(server, "_candidatos_filtrados", lambda *a, **k: [dict(i) for i in itens])
    html = cliente.get("/caixas").get_data(as_text=True)
    assert f"3 de {total} skins acompanhadas" in html
    assert "pelos arquivos do jogo" in html
    # O rótulo nunca mais aparece sem o total da caixa ao lado.
    import re
    assert not re.search(r"\d+ skins? acompanhadas?<", html.replace(f"3 de {total} skins acompanhadas<", ""))




def _linhas_lista(html):
    import re
    lista = html.split('id="caixas-lista"', 1)[1].split("</ol>", 1)[0]
    return re.findall(r'<li class="card guia-item-linha linha-container.*?</li>', lista, re.S)


@pytest.mark.parametrize("rota,categoria", [("/caixas", "Caixas"), ("/capsulas", "Cápsulas")])
def test_linha_mostra_numero_e_faixa_da_nota_juntos(cliente, monkeypatch, rota, categoria):
    """22/12: cada linha com nota mostra o número e o nome da faixa no mesmo
    bloco (antes o anel ficava no meio e "forte" solto na ponta); item sem
    nota mostra o selo, sem número inventado."""
    itens = [
        {"name": "Kilowatt Case", "category": categoria, "price": 3.0, "score": 81},
        {"name": "Chroma 2 Case", "category": categoria, "price": 9.0, "score": 40},
        {"name": "Item Sem Nota Case", "category": categoria, "price": 1.0, "score": None},
    ]
    monkeypatch.setattr(server.scan_store, "load_last_scan", lambda: {"ts": 0, "results": []})
    monkeypatch.setattr(server, "_candidatos_filtrados", lambda *a, **k: [dict(i) for i in itens])
    html = cliente.get(rota).get_data(as_text=True)
    linhas = _linhas_lista(html)
    assert len(linhas) == 3
    blocos = [li.split('class="linha-container-nota"', 1)[1] for li in linhas]
    assert ">81</span><span class=\"nota-rotulo nota-rotulo-alta\">forte</span>" in blocos[0]
    assert ">40</span><span class=\"nota-rotulo nota-rotulo-baixa\">fraca</span>" in blocos[1]
    assert "sem nota ainda" in blocos[2] and "nota-rotulo" not in blocos[2]
    assert 'data-paginar="30"' in html and 'id="caixas-ver-mais"' in html


def test_legenda_explica_empate_e_ref_global_sem_nomear_fonte(cliente, monkeypatch):
    itens = [{"name": "Kilowatt Case", "category": "Caixas", "price": 3.0, "score": 60}]
    monkeypatch.setattr(server.scan_store, "load_last_scan", lambda: {"ts": 0, "results": []})
    monkeypatch.setattr(server, "_candidatos_filtrados", lambda *a, **k: [dict(i) for i in itens])
    monkeypatch.setattr(server, "_enriquecer_buff163_lista", lambda lista: True)
    for cookie, empate, ref in (("pt", "<strong>Empate</strong>:", "<strong>Ref. global</strong>:"),
                                ("en", "<strong>Break-even</strong>:", "<strong>Global ref.</strong>:")):
        cliente.set_cookie("pref_idioma", cookie)
        html = cliente.get("/caixas").get_data(as_text=True)
        legenda = html.split('class="lista-containers-legenda', 1)[1].split("</p>", 1)[0]
        assert empate in legenda and ref in legenda
        assert "buff" not in legenda.lower()


def test_mostrar_mais_so_nas_listas_paginadas():
    """O "Mostrar mais" do caixas.js só age com data-paginar: as listas dos
    guias, que usam o mesmo script, continuam inteiras."""
    from pathlib import Path
    js = Path("lodout/public_site/static/caixas.js").read_text(encoding="utf-8")
    assert 'getAttribute("data-paginar")' in js
    assert "if (passo > 0) aplicar();" in js


def test_caixas_diz_por_onde_cada_uma_entra_no_jogo(cliente, monkeypatch):
    """24/12: a Fever vem do Arsenal, os terminais caem no drop semanal e a
    Recoil saiu do drop em março de 2026."""
    import re as _re
    itens = [{"name": n, "category": "Caixas", "price": 5.0, "score": 60} for n in (
        "Fever Case", "Kilowatt Case", "Sealed Genesis Terminal", "Recoil Case")]
    monkeypatch.setattr(server.scan_store, "load_last_scan", lambda: {"ts": 0, "results": []})
    monkeypatch.setattr(server, "_candidatos_filtrados", lambda *a, **k: [dict(i) for i in itens])
    html = cliente.get("/caixas").get_data(as_text=True)
    assert html.count('data-caixa-status="ativa"') == 3
    assert html.count('data-caixa-status="descontinuada"') == 1
    selos = _re.findall(r'caixas-selo caixas-selo-ativa">([^<]+)<', html)
    assert sorted(selos) == ["Arsenal", "Drop semanal", "Drop semanal"]
