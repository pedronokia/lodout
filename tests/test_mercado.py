"""Página Mercado (26/12): conta do resumo, rota e linha da home."""
import sqlite3
import time

import pytest

from lodout import _paths, fonte_skinstrack
from lodout.public_site import catalogo, mercado, server

HOJE = int(time.time() // 86400)


@pytest.fixture
def pasta(tmp_path, monkeypatch):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(mercado, "ITENS_MIN", 5)
    monkeypatch.setattr(mercado, "ITENS_MIN_CATEGORIA", 2)
    return tmp_path


def _gravar(series, anuncios=100, categoria=lambda n: "Rifles"):
    """{nome: {dias atrás: preço}} no histórico e no catálogo."""
    conn = fonte_skinstrack._conectar_historico()
    fonte_skinstrack._gravar_pontos(conn, [
        (nome, [(HOJE - atras) * 86400 + 3600, preco, None, anuncios])
        for nome, s in series.items() for atras, preco in s.items()])
    conn.close()
    cat = catalogo.conectar()
    with cat:
        for nome in series:
            cat.execute(
                "INSERT INTO itens (nome, nome_pt, busca, preco, a_venda, categoria,"
                " versao, atualizado_em) VALUES (?, ?, ?, 10, 100, ?, 'normal', ?)",
                (nome, nome, nome.lower(), categoria(nome), time.time()))
    cat.close()


def _reta(ini, fim, dias=10):
    return {a: ini + (fim - ini) * (dias - a) / dias for a in range(dias + 1)}


def _mercado_exemplo():
    s = {f"AK-47 | Alta {i} (Field-Tested)": _reta(100, 120) for i in range(6)}
    s["AWP | Queda (Field-Tested)"] = _reta(100, 60)
    s["AWP | Parada (Field-Tested)"] = _reta(100, 100)
    return s


def test_conta_quantos_subiram_e_o_mesmo_numero_do_indice(pasta):
    _gravar(_mercado_exemplo())
    d = mercado.calcular()
    p = d["periodos"]["7"]
    assert (p["subiram"], p["cairam"], p["estaveis"]) == (6, 1, 1)
    assert p["pct"] > 0
    # O número grande e o índice guardado contam a mesma história.
    idx = dict(map(tuple, d["indice"]))
    assert (idx[HOJE] / idx[HOJE - 7] - 1) * 100 == pytest.approx(p["pct"], abs=0.05)
    assert "30" not in d["periodos"]  # só há 10 dias guardados
    assert p["quedas"][0]["name"] == "AWP | Queda (Field-Tested)"


def test_preco_solto_num_dia_so_nao_entra_nas_listas(pasta):
    s = _mercado_exemplo()
    salto = _reta(100, 100)
    salto[0] = 160.0
    s["M4A4 | Salto (Field-Tested)"] = salto
    comeco = _reta(100, 100)
    comeco[7] = 60.0
    s["M4A4 | Começo (Field-Tested)"] = comeco
    _gravar(s)
    nomes = [i["name"] for i in mercado.calcular()["periodos"]["7"]["altas"]]
    assert nomes and not any("M4A4" in n for n in nomes)


def test_fora_da_conta_barato_adesivo_e_sem_pagina(pasta):
    s = _mercado_exemplo()
    s["P250 | Barata (Field-Tested)"] = _reta(1, 2)
    s["Sticker | Caro"] = _reta(100, 150)
    _gravar(s, categoria=lambda n: "Adesivos" if n.startswith("Sticker") else "Rifles")
    assert mercado.calcular()["itens"] == 8


def test_uma_versao_por_skin(pasta):
    s = _mercado_exemplo()
    s["StatTrak™ AWP | Queda (Minimal Wear)"] = _reta(100, 70)
    _gravar(s)
    quedas = mercado.calcular()["periodos"]["7"]["quedas"]
    assert [q["name"] for q in quedas] == ["AWP | Queda (Field-Tested)"]


def test_dia_pela_metade_nao_vira_o_ultimo(pasta):
    s = {n: {a: p for a, p in serie.items() if a} for n, serie in _mercado_exemplo().items()}
    s["AWP | Parada (Field-Tested)"][0] = 100.0
    _gravar(s)
    assert mercado.calcular()["dia"] == HOJE - 1


def test_sem_historico_ou_com_poucos_itens(pasta):
    assert mercado.calcular() is None
    assert mercado.atualizar() is False
    _gravar({"AWP | Queda (Field-Tested)": _reta(100, 60)})
    assert mercado.calcular() is None


def test_atualiza_uma_vez_por_dia_de_dado(pasta):
    _gravar(_mercado_exemplo())
    assert mercado.atualizar() is True
    assert mercado.atualizar() is False
    assert mercado.resumo()["dia"] == HOJE


def test_erro_no_banco_nao_derruba(pasta, monkeypatch):
    _gravar(_mercado_exemplo())
    monkeypatch.setattr(mercado, "_dia_final",
                        lambda c: (_ for _ in ()).throw(sqlite3.OperationalError("x")))
    assert mercado.atualizar() is False


@pytest.fixture
def cliente(pasta):
    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_pagina_sem_dado(cliente):
    r = cliente.get("/mercado")
    assert r.status_code == 200
    assert "Ainda não há dados suficientes" in r.get_data(as_text=True)


@pytest.mark.parametrize("endereco", ["/mercado", "/mercado?dias=1", "/mercado?dias=abc",
                                      "/mercado?dias=30"])
def test_pagina_com_dado(cliente, endereco):
    _gravar(_mercado_exemplo())
    mercado.atualizar()
    html = cliente.get(endereco).get_data(as_text=True)
    assert "Maiores altas" in html and "Maiores quedas" in html
    assert "Não é previsão" in html
    assert ' style="' not in html
    for nome in ("CS2", "Skinstrack", "Pricempire", "/100"):
        assert nome not in html.split("<main")[1].split("</main>")[0]


def _main(html):
    return html.split("<main")[1].split("</main>")[0]


def test_pagina_abre_nas_altas_e_quedas(cliente):
    """31/12, pedido do usuário: sem gráfico, só a porcentagem, sem dizer
    quantos itens, e as categorias só na aba delas."""
    _gravar(_mercado_exemplo())
    mercado.atualizar()
    html = _main(cliente.get("/mercado").get_data(as_text=True))
    assert "<svg viewBox" not in html and "polyline" not in html and "<figure" not in html
    assert "subiram" not in html.lower() and 'class="mercado-mapa"' not in html
    assert "Por categoria" in html and "ver=categorias" in html
    aba = _main(cliente.get("/mercado?ver=categorias").get_data(as_text=True))
    assert 'aria-current="true"' in aba.split("mercado-mapa")[1]  # já abre com uma escolhida
    assert 'class="mercado-mapa"' in aba and "categoria=Rifles" in aba


def test_categoria_filtra_as_listas(cliente):
    s = _mercado_exemplo()
    s.update({f"Glock-18 | Alta {i} (Field-Tested)": _reta(100, 130) for i in range(3)})
    _gravar(s, categoria=lambda n: "Pistolas" if n.startswith("Glock") else "Rifles")
    mercado.atualizar()
    html = _main(cliente.get("/mercado?categoria=Pistolas").get_data(as_text=True))
    assert "Glock-18" in html and "AK-47" not in html
    assert "/catalogo?categoria=Pistolas" in html
    # O período continua na mesma categoria.
    assert "dias=1&amp;categoria=Pistolas" in html
    assert "AK-47" in _main(cliente.get("/mercado?categoria=xyz").get_data(as_text=True))


def test_resumo_antigo_sem_listas_por_categoria_e_refeito(cliente):
    _gravar(_mercado_exemplo())
    mercado.atualizar()
    dados = mercado.resumo()
    for p in dados["periodos"].values():
        for c in p["categorias"]:
            del c["altas"], c["quedas"]
    import json
    _paths.atomic_write_text(mercado._arquivo(), json.dumps(dados))
    html = _main(cliente.get("/mercado?ver=categorias").get_data(as_text=True))
    assert "Maiores altas" in html and "ver=categorias" not in html
    assert mercado.atualizar() is True and mercado.atualizar() is False


def test_pagina_em_ingles(cliente):
    _gravar(_mercado_exemplo())
    mercado.atualizar()
    cliente.set_cookie("pref_idioma", "en")
    html = cliente.get("/mercado").get_data(as_text=True)
    assert "Top gainers" in html and "not a forecast" in html
    assert 'lang="en"' in html


def test_linha_da_home_so_com_dado_recente(pasta, monkeypatch):
    app = server.create_app()
    with app.test_request_context("/"):
        assert server._mercado_na_home() is None
        _gravar(_mercado_exemplo())
        mercado.atualizar()
        assert server._mercado_na_home()["subiram_pct"] == 75
        monkeypatch.setattr(mercado, "recente", lambda d, dias=3: False)
        assert server._mercado_na_home() is None


@pytest.mark.parametrize("pct, dias, esperado", [
    (0.05, 7, "igual"), (1.0, 7, "alta-1"), (-3.0, 7, "baixa-2"), (6.8, 7, "alta-3"),
    (0.5, 1, "alta-2")])
def test_tom(pct, dias, esperado):
    assert mercado.tom(pct, dias) == esperado


def test_o_post_da_semana_le_esta_pagina(cliente):
    """Mudou o HTML de /mercado? scripts/post_semana.py precisa mudar junto (01/01/2027)."""
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location(
        "post_semana", Path(__file__).resolve().parents[1] / "scripts" / "post_semana.py")
    post = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(post)
    _gravar(_mercado_exemplo())
    mercado.atualizar()
    d = post.ler(cliente.get("/mercado").get_data(as_text=True))
    assert d["ate"] and d["altas"] and d["quedas"]
    for i in d["altas"] + d["quedas"]:
        assert i["nome"] and i["preco"].startswith("R$") and i["link"].startswith("/item/")


def _com_baratos():
    s = _mercado_exemplo()
    s["P250 | Barata (Field-Tested)"] = _reta(2, 3)
    s["P250 | Centavos (Field-Tested)"] = _reta(0.5, 0.9)
    s["M4A4 | Subiu de faixa (Field-Tested)"] = _reta(8, 12)
    return s


def test_faixas_de_preco_sem_mexer_na_conta_do_mercado(pasta):
    """01/01/2027, pedido do usuário: os baratos só entram nas listas da faixa deles."""
    _gravar(_mercado_exemplo())
    antes = mercado.calcular()
    _gravar({n: p for n, p in _com_baratos().items() if p[0] < 10})
    d = mercado.calcular()
    p = d["periodos"]["7"]
    assert (d["itens"], d["indice"]) == (antes["itens"], antes["indice"])
    assert {k: v for k, v in p.items() if k != "faixas"} == {
        k: v for k, v in antes["periodos"]["7"].items() if k != "faixas"}
    assert [i["name"] for i in p["faixas"]["ate10"]["altas"]] == ["P250 | Barata (Field-Tested)"]
    assert all(i["preco"] >= 100 for i in p["faixas"]["100"]["altas"])


def test_filtro_de_preco_na_pagina_e_atalho_na_home(cliente):
    _gravar(_com_baratos())
    mercado.atualizar()
    html = _main(cliente.get("/mercado").get_data(as_text=True))
    assert "P250" not in html and "preco=ate10" in html
    barato = _main(cliente.get("/mercado?preco=ate10").get_data(as_text=True))
    assert "P250" in barato and "AK-47" not in barato and "poucos centavos" in barato
    assert "dias=1&amp;preco=ate10" in barato  # trocar o período mantém a faixa
    assert "P250" not in _main(cliente.get("/mercado?preco=xyz").get_data(as_text=True))
    assert "mercado-precos" not in _main(cliente.get("/mercado?ver=categorias").get_data(as_text=True))


def test_resumo_de_antes_do_filtro_segue_abrindo_e_e_refeito(cliente):
    import json
    _gravar(_mercado_exemplo())
    mercado.atualizar()
    dados = mercado.resumo()
    for p in dados["periodos"].values():
        del p["faixas"]
    _paths.atomic_write_text(mercado._arquivo(), json.dumps(dados))
    html = _main(cliente.get("/mercado?preco=ate10").get_data(as_text=True))
    assert "AK-47" in html and "mercado-precos" not in html
    assert mercado.atualizar() is True
