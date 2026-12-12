"""Calculadora de trade-up (/trade-up, 13/12): regras de montagem, conta
de chance e float, valor esperado com a taxa da Steam e a página."""
from __future__ import annotations

import math
import time

import pytest

from lodout.public_site import catalogo, tradeup
from lodout.public_site.server import create_app

REDLINE = "AK-47 | Redline (Field-Tested)"
ATOMIC = "M4A1-S | Atomic Alloy (Field-Tested)"


@pytest.fixture(autouse=True)
def _catalogo_limpo():
    for caminho in (catalogo._caminho_banco(), catalogo._caminho_estado()):
        for extra in ("", "-wal", "-shm"):
            p = caminho.with_name(caminho.name + extra)
            if p.exists():
                p.unlink()
    catalogo.CAMBIO_FIXO = 1.0
    yield
    catalogo.CAMBIO_FIXO = None


def _semear(precos: dict, agora: "float | None" = None):
    conn = catalogo.conectar()
    catalogo.gravar(conn, "Rifles", [
        {"hash_name": n, "name": n, "price": p, "listings": 10,
         "name_color": "eb4b4b", "icon": "h" + str(i)}
        for i, (n, p) in enumerate(precos.items())], agora=agora)
    conn.close()


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


# ── Regras puras ───────────────────────────────────────────────────

def _tudo_existe(_n):
    return True


def _entradas(*pares):
    return [{"nome": n, "float": f, "preco": p, "preco_ts": None}
            for n, f, p in pares]


def test_desgaste_do_float_nos_limites():
    assert tradeup.desgaste_do_float(0.0) == "Factory New"
    assert tradeup.desgaste_do_float(0.0699) == "Factory New"
    assert tradeup.desgaste_do_float(0.07) == "Minimal Wear"
    assert tradeup.desgaste_do_float(0.15) == "Field-Tested"
    assert tradeup.desgaste_do_float(0.38) == "Well-Worn"
    assert tradeup.desgaste_do_float(0.45) == "Battle-Scarred"
    assert tradeup.desgaste_do_float(1.0) == "Battle-Scarred"


def test_float_inicial_e_o_meio_do_desgaste_dentro_da_faixa_da_skin():
    # Redline: faixa 0,10-0,70; Field-Tested 0,15-0,38 -> meio 0,265.
    assert tradeup.float_inicial(REDLINE) == pytest.approx(0.265)
    f, ajustado = tradeup.ajustar_float(REDLINE, 0.9)
    assert ajustado and f < 0.38
    f, ajustado = tradeup.ajustar_float(REDLINE, 0.2)
    assert not ajustado and f == 0.2


def test_inelegiveis_souvenir_covert_e_fora_de_colecao():
    assert "Souvenir" in tradeup.motivo_inelegivel("Souvenir AK-47 | Safari Mesh (Field-Tested)")
    assert tradeup.motivo_inelegivel("AWP | Asiimov (Field-Tested)")  # Covert
    assert tradeup.motivo_inelegivel("Coisa que não existe")
    assert tradeup.motivo_inelegivel(REDLINE) is None


def test_montar_segue_raridade_e_versao_do_primeiro():
    aceitos, recusados = tradeup.montar(_entradas(
        (REDLINE, None, 10.0),
        ("StatTrak™ " + REDLINE, None, 30.0),
        ("P250 | Sand Dune (Field-Tested)", None, 0.1),
        (ATOMIC, None, 5.0),
    ), _tudo_existe)
    assert [a["nome"] for a in aceitos] == [REDLINE, ATOMIC]
    motivos = " ".join(r["motivo"] for r in recusados)
    assert "StatTrak" in motivos and "Raridade diferente" in motivos


def test_montar_recusa_o_11o_item():
    aceitos, recusados = tradeup.montar(_entradas(*[(REDLINE, None, 1.0)] * 11),
                                        _tudo_existe)
    assert len(aceitos) == 10 and len(recusados) == 1
    assert "10 itens" in recusados[0]["motivo"]


def test_calcular_chances_float_e_valor_esperado_conferidos_a_mao():
    """7 Redline (Phoenix) + 3 Atomic Alloy (Huntsman), floats no meio do
    Field-Tested. Conta à mão:
    - Phoenix tem 2 Covert (AUG Chameleon, AWP Asiimov): 7/10 ÷ 2 = 35%
      cada; Huntsman tem 2 (AK-47 Vulcan, M4A4 Desert-Strike): 15% cada.
    - Redline 0,265 na faixa 0,10-0,70 -> 0,275; Atomic 0,265 na faixa
      0,00-0,90 -> 0,29444; média = (7×0,275 + 3×0,29444)/10 = 0,28083.
    - AWP Asiimov (0,18-1,00): 0,18 + 0,28083×0,82 = 0,41028 -> Well-Worn.
    """
    aceitos, _ = tradeup.montar(_entradas(*([(REDLINE, None, 10.0)] * 7
                                           + [(ATOMIC, None, 5.0)] * 3)),
                                _tudo_existe)
    precos = {
        "AWP | Asiimov (Well-Worn)": (115.0, 1.0),
        "AUG | Chameleon (Minimal Wear)": (23.0, 1.0),
        "AK-47 | Vulcan (Field-Tested)": (230.0, 1.0),
    }
    r = tradeup.calcular(aceitos, _tudo_existe,
                         lambda nomes: {n: precos[n] for n in nomes if n in precos})
    chances = {s["nome_base"]: s["chance"] for s in r["saidas"]}
    assert chances["AWP | Asiimov"] == pytest.approx(0.35)
    assert chances["AK-47 | Vulcan"] == pytest.approx(0.15)
    assert math.isclose(sum(chances.values()), 1.0)
    assert r["media_normalizada"] == pytest.approx(0.280833, abs=1e-5)
    awp = next(s for s in r["saidas"] if s["nome_base"] == "AWP | Asiimov")
    assert awp["float"] == pytest.approx(0.410283, abs=1e-5)
    assert awp["nome"] == "AWP | Asiimov (Well-Worn)"
    # Custo 7×10 + 3×5 = 85. Líquido do AWP = 115/1,15 = 100.
    assert r["custo"] == pytest.approx(85.0)
    assert awp["liquido"] == pytest.approx(100.0)
    # M4A4 Desert-Strike sem preço: valor esperado parcial, sem resultado.
    assert r["parcial"] is True
    assert r["chance_sem_preco"] == pytest.approx(0.15)
    assert r["resultado_esperado"] is None
    esperado = 0.35 * 100 + 0.35 * 20 + 0.15 * 200
    assert r["valor_esperado"] == pytest.approx(esperado)
    # Lucro (líquido > 85): AWP (100) e Vulcan (200) = 50%.
    assert r["chance_lucro"] == pytest.approx(0.50)
    assert r["melhor"]["nome_base"] == "AK-47 | Vulcan"
    assert r["pior"]["nome_base"] == "AUG | Chameleon"


def test_calcular_completo_tem_resultado_esperado():
    aceitos, _ = tradeup.montar(_entradas(*[(REDLINE, None, 10.0)] * 10), _tudo_existe)
    r = tradeup.calcular(aceitos, _tudo_existe,
                         lambda nomes: {n: (57.5, 1.0) for n in nomes})
    assert r["parcial"] is False
    assert [s["chance"] for s in r["saidas"]] == [pytest.approx(0.5)] * 2
    # Líquido 57,5/1,15 = 50 em cada; custo 100 -> -50.
    assert r["resultado_esperado"] == pytest.approx(-50.0)
    assert r["chance_lucro"] == 0


def test_calcular_so_com_10_itens_e_custo_some_sem_preco():
    aceitos, _ = tradeup.montar(_entradas(*[(REDLINE, None, 10.0)] * 9), _tudo_existe)
    assert tradeup.calcular(aceitos, _tudo_existe, lambda n: {}) is None
    aceitos, _ = tradeup.montar(_entradas(*([(REDLINE, None, 10.0)] * 9
                                           + [(REDLINE, None, None)])), _tudo_existe)
    r = tradeup.calcular(aceitos, _tudo_existe, lambda n: {})
    assert r["custo"] is None and r["valor_esperado"] in (None, 0, 0.0)
    assert r["chance_lucro"] is None or r["chance_lucro"] == 0


def test_stattrak_so_entra_saida_que_existe_em_stattrak():
    st = "StatTrak™ " + REDLINE
    existe = {st, "StatTrak™ AWP | Asiimov (Field-Tested)"}.__contains__
    aceitos, _ = tradeup.montar(_entradas(*[(st, None, 30.0)] * 10), existe)
    r = tradeup.calcular(aceitos, existe, lambda n: {})
    assert [s["nome_base"] for s in r["saidas"]] == ["AWP | Asiimov"]
    assert r["saidas"][0]["chance"] == pytest.approx(1.0)
    assert r["saidas"][0]["nome"].startswith("StatTrak™ ")


def test_aplicar_acao_duplicar_completar_remover():
    base = [{"nome": REDLINE, "f_txt": "0.2", "p_txt": ""},
            {"nome": ATOMIC, "f_txt": "", "p_txt": "5"}]
    assert len(tradeup.aplicar_acao(base, "dup:0", None)) == 3
    cheio = tradeup.aplicar_acao(base, "completar:1", None)
    assert len(cheio) == 10 and cheio[-1]["nome"] == ATOMIC
    assert [e["nome"] for e in tradeup.aplicar_acao(base, "remover:0", None)] == [ATOMIC]
    assert tradeup.aplicar_acao(base, "add", REDLINE)[-1]["nome"] == REDLINE
    assert tradeup.aplicar_acao(base, "dup:9", None) == base


def test_ler_numero_aceita_virgula_e_ponto():
    assert tradeup.ler_numero("1.234,56", 1e6) == pytest.approx(1234.56)
    assert tradeup.ler_numero("1234.56", 1e6) == pytest.approx(1234.56)
    assert tradeup.ler_numero("0,265", 1) == pytest.approx(0.265)
    assert tradeup.ler_numero("abc", 1) is None
    assert tradeup.ler_numero("-3", 1) is None
    assert tradeup.ler_numero("5", 1) is None


# ── Página ──────────────────────────────────────────────────────────

def _url(nomes, **extra):
    from urllib.parse import urlencode
    pares = [("n", n) for n in nomes] + list(extra.items())
    return "/trade-up?" + urlencode(pares)


def test_pagina_vazia_explica_as_regras(client):
    r = client.get("/trade-up")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "Trade-up" in html and "Souvenir" in html
    assert "CS2" not in html and "/100" not in html


def test_pagina_com_10_itens_mostra_saidas_datadas_e_parcial(client):
    agora = time.time() - 3600
    _semear({REDLINE: 10.0, ATOMIC: 5.0,
             "AWP | Asiimov (Well-Worn)": 115.0,
             "AUG | Chameleon (Minimal Wear)": 23.0,
             "AK-47 | Vulcan (Field-Tested)": 230.0}, agora=agora)
    html = client.get(_url([REDLINE] * 7 + [ATOMIC] * 3)).get_data(as_text=True)
    assert "AWP | Asiimov" in html and "35,0%" in html
    assert "f=&amp;" not in html  # link sem campos vazios
    assert "parcial" in html.lower()
    assert "sem preço conhecido" in html
    assert "estimad" in html.lower()
    assert "R$ 85,00" in html                     # custo dos 10
    assert "noindex" in html
    assert "CS2" not in html


def test_atalho_redireciona_para_o_endereco_limpo(client):
    r = client.get(_url([REDLINE], acao="completar:0"))
    assert r.status_code == 303
    assert r.headers["Location"].count("n=AK-47") == 10


def test_busca_lista_so_elegiveis(client):
    _semear({REDLINE: 10.0, "AWP | Asiimov (Field-Tested)": 100.0,
             "Souvenir AK-47 | Safari Mesh (Field-Tested)": 1.0})
    html = client.get("/trade-up?q=ak-47").get_data(as_text=True)
    assert 'value="AK-47 | Redline (Field-Tested)"' in html
    assert 'value="Souvenir' not in html


def test_pagina_em_ingles(client):
    client.set_cookie("pref_idioma", "en")
    html = client.get(_url([REDLINE] * 10)).get_data(as_text=True)
    assert 'lang="en"' in html
    assert "Souvenir" in html
    assert "Classified contract" in html and "Secreto" not in html
    assert "Faltam" not in html and "Seus itens" not in html


def test_pagina_fica_em_reais_com_outra_moeda(client, monkeypatch):
    from lodout import cotacoes
    monkeypatch.setattr(cotacoes, "ler", lambda: {"USD": {"brl": 5.5, "data": "2026-12-11"}})
    _semear({REDLINE: 10.0})
    client.set_cookie("pref_moeda", "USD")
    html = client.get(_url([REDLINE])).get_data(as_text=True)
    assert "Nesta página os valores ficam em reais" in html
    assert 'value="10,00"' in html


def test_enter_num_campo_nao_dispara_duplicar(client):
    # O 1º botão de envio do formulário é o que o Enter usa: tem de ser o
    # que só recalcula, sem `name` (nada de acao=dup/remover).
    html = client.get(_url([REDLINE, ATOMIC])).get_data(as_text=True)
    form = html[html.find('<form class="tradeup-form"'):]
    primeiro = form[form.find("<button"):form.find("</button>")]
    assert "name=" not in primeiro and "tradeup-padrao" in primeiro
