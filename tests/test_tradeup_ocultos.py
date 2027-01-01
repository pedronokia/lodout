"""Trade-up de 5 Ocultos -> faca ou luva (12/12): base de raros, regras do
contrato, conta conferida à mão, fases sem preço próprio e a página."""
# 01/01/2027 (ok do usuário): "CS2" vale só no <head>, que é o que o Google mostra;
# por isso as conferências da sigla olham do </head> em diante.
from __future__ import annotations

import json
import time
from urllib.parse import urlencode

import pytest

from lodout import tradeup_raros, tradeup_raros_extrair
from lodout.public_site import catalogo, tradeup
from lodout.public_site.server import create_app

ASIIMOV = "AWP | Asiimov (Field-Tested)"        # Phoenix: 65 facas
VULCAN = "AK-47 | Vulcan (Field-Tested)"        # Huntsman: 13 facas
HYPER = "M4A1-S | Hyper Beast (Field-Tested)"   # Chroma 2: 60, com fases
DRAGONFIRE = "SSG 08 | Dragonfire (Field-Tested)"  # Glove Case: só luvas
DRAGON_LORE = "AWP | Dragon Lore (Field-Tested)"   # Cobblestone: sem sorteio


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


def _entradas(*pares):
    return [{"nome": n, "float": f, "preco": p, "preco_ts": None}
            for n, f, p in pares]


def _nada_existe(_n):
    return False


# ── Base de raros ───────────────────────────────────────────────────

def test_base_de_raros_cobre_as_43_colecoes_sem_divergencia():
    dados = tradeup_raros.carregar()
    assert len(dados["colecoes"]) == 43
    assert dados["divergencias"] == []
    r = tradeup_raros_extrair.resumo(dados)
    assert r["pares_colecao_raro"] >= 1800 and r["com_fase"] > 100
    assert "MIT" in dados["fonte"]["conteudo_das_listas"]
    # Quem não tem lista StatTrak no jogo é caixa só de luvas, e vice-versa.
    for sid, col in dados["colecoes"].items():
        tipos = {i[4] for i in dados["listas"][col["lista"]]}
        assert tipos == ({"faca"} if col["st"] else {"luva"}), sid


def test_arquivo_pequeno_para_a_vm():
    from pathlib import Path
    caminho = Path(tradeup_raros.__file__).with_name("tradeup_raros.json")
    assert caminho.stat().st_size < 120_000


def test_sorteio_stattrak_sem_luva_e_colecao_sem_sorteio():
    assert tradeup_raros.sorteio("set_community_15", stattrak=True) is None
    assert len(tradeup_raros.sorteio("set_community_15")) == 24
    assert tradeup_raros.sorteio("set_cobblestone") is None
    assert len(tradeup_raros.sorteio("set_community_2", stattrak=True)) == 65


def test_extrator_reporta_divergencia_em_vez_de_sobrescrever():
    """Duas caixas da mesma lista do jogo com conteúdos diferentes no
    conjunto: as duas ficam guardadas e a divergência é registrada."""
    items_game = '''"items_game" { "item_sets" {
      "set_a" { "name" "#a" "unusuals" { "unique" "lista_x" "strange" "lista_x" } }
      "set_b" { "name" "#b" "unusuals" { "unique" "lista_x" "strange" "lista_x" } }
      "set_c" { "name" "#c" "unusuals" { "unique" "lista_y" } }
    } "paint_kits" { "0" { "wear_remap_min" "0.06" "wear_remap_max" "0.8" }
      "38" { "name" "aa_fade" "wear_remap_min" "0.0" "wear_remap_max" "0.08" } } }'''
    skins = [
        {"id": "k1", "name": "★ Bayonet | Fade", "min_float": 0.0, "max_float": 0.1,
         "paint_index": "38", "category": {"name": "Knives"}},
        {"id": "k2", "name": "★ Flip Knife | Doppler Ruby", "phase": "Ruby",
         "min_float": 0.0, "max_float": 0.08, "category": {"name": "Knives"}},
        {"id": "g1", "name": "★ Sport Gloves | Vice", "min_float": 0.06,
         "max_float": 0.8, "category": {"name": "Gloves"}},
    ]
    crates = [
        {"name": "Caixa A", "contains_rare": [{"id": "k1"}]},
        {"name": "Caixa B", "contains_rare": [{"id": "k1"}, {"id": "k2"}]},
        {"name": "Caixa C", "contains_rare": [{"id": "g1"}]},
        {"name": "Caixa Z", "contains_rare": [{"id": "k1"}]},
    ]
    base = {"colecoes": {s: {"containers": [{"nome": f"Caixa {s[-1].upper()}", "tipo": "caixa"}]}
                         for s in ("set_a", "set_b", "set_c")}}
    dados, diag = tradeup_raros_extrair.extrair(items_game, crates, skins, base)
    assert diag["caixa_sem_colecao"] == ["Caixa Z"]
    assert len(diag["lista_dividida_diferente"]) == 1
    assert dados["colecoes"]["set_b"]["lista"] != dados["colecoes"]["set_a"]["lista"]
    # Float do jogo vale (0,08), com a divergência registrada.
    fade = dados["listas"]["lista_x"][0]
    assert fade[:4] == ["★ Bayonet | Fade", None, 0.0, 0.08]
    assert diag["float_diferente_do_jogo"]
    # Fase sai do nome e vira campo.
    assert ["★ Flip Knife | Doppler", "Ruby"] in [i[:2] for lst in dados["listas"].values() for i in lst]
    assert dados["colecoes"]["set_c"]["st"] is False
    assert dados["divergencias"]


# ── Regras do contrato ──────────────────────────────────────────────

def test_oculto_abre_contrato_de_5_e_recusa_o_6o():
    aceitos, recusados = tradeup.montar(
        _entradas(*[(ASIIMOV, None, 100.0)] * 6), _nada_existe)
    assert len(aceitos) == 5 and len(recusados) == 1
    assert "5 itens" in recusados[0]["motivo"]
    assert tradeup.maximo_para(aceitos[0]["raridade"]) == 5


def test_oculto_sem_sorteio_e_stattrak_de_luva_recusados_com_motivo():
    assert "sorteio de faca ou luva" in tradeup.motivo_inelegivel(DRAGON_LORE)
    assert "luva StatTrak" in tradeup.motivo_inelegivel("StatTrak™ " + DRAGONFIRE)
    assert tradeup.motivo_inelegivel(DRAGONFIRE) is None
    aceitos, recusados = tradeup.montar(_entradas(
        (ASIIMOV, None, 1.0), (DRAGON_LORE, None, 1.0),
        ("AK-47 | Redline (Field-Tested)", None, 1.0)), _nada_existe)
    assert [a["nome"] for a in aceitos] == [ASIIMOV]
    motivos = " ".join(r["motivo"] for r in recusados)
    assert "sorteio de faca ou luva" in motivos and "Raridade diferente" in motivos


def test_oculto_stattrak_nao_mistura_com_normal():
    aceitos, recusados = tradeup.montar(_entradas(
        ("StatTrak™ " + ASIIMOV, None, 1.0), (VULCAN, None, 1.0)), _nada_existe)
    assert len(aceitos) == 1 and "StatTrak" in recusados[0]["motivo"]


def test_contrato_de_ocultos_conferido_a_mao():
    """3 AWP Asiimov (Phoenix, 65 entradas) + 2 AK-47 Vulcan (Huntsman,
    13 entradas), float 0,265 em todos. Conta à mão:
    - Chance: Phoenix 3/5 ÷ 65 = 0,923077% por entrada; Huntsman 2/5 ÷ 13
      = 3,076923%. Soma: 65 × 0,923077% + 13 × 3,076923% = 60% + 40%.
    - Float: Asiimov (0,265-0,18)/0,82 = 0,103659; Vulcan 0,265/0,90 =
      0,294444; média (3×0,103659 + 2×0,294444)/5 = 0,179973.
    - ★ Karambit | Fade (0-0,08): 0,014398 -> Factory New;
      ★ Karambit | Crimson Web (0,06-0,80): 0,193180 -> Field-Tested;
      ★ Karambit (sem acabamento): sem desgaste.
    - Líquido (preço ÷ 1,15): 10.000 -> 8.695,65; 3.000 -> 2.608,70;
      2.500 -> 2.173,91; Huntsman Fade 1.500 -> 1.304,35.
    - Valor esperado (parcial): 0,923077% × (8.695,65 + 2.608,70 +
      2.173,91) + 3,076923% × 1.304,35 = 164,55.
    - Custo: 3 × 100 + 2 × 230 = 760; chance de lucro (pelo menos):
      3 × 0,923077% + 3,076923% = 5,846%.
    """
    precos = {
        "★ Karambit | Fade (Factory New)": (10000.0, 1),
        "★ Karambit": (3000.0, 1),
        "★ Karambit | Crimson Web (Field-Tested)": (2500.0, 1),
        "★ Huntsman Knife | Fade (Factory New)": (1500.0, 1),
    }
    aceitos, _ = tradeup.montar(_entradas(
        *[(ASIIMOV, 0.265, 100.0)] * 3, *[(VULCAN, 0.265, 230.0)] * 2),
        _nada_existe)
    res = tradeup.calcular(aceitos, _nada_existe,
                           lambda nomes: {n: precos[n] for n in nomes if n in precos})
    assert res["modo"] == "raro"
    assert len(res["saidas"]) == 65 + 13
    assert sum(s["chance"] for s in res["saidas"]) == pytest.approx(1.0)
    por = {s["nome"]: s for s in res["saidas"]}
    assert por["★ Karambit | Fade (Factory New)"]["chance"] == pytest.approx(0.6 / 65)
    assert por["★ Huntsman Knife | Fade (Factory New)"]["chance"] == pytest.approx(0.4 / 13)
    assert res["media_normalizada"] == pytest.approx(0.179973, abs=1e-6)
    assert por["★ Karambit | Fade (Factory New)"]["float"] == pytest.approx(0.014398, abs=1e-6)
    cw = por["★ Karambit | Crimson Web (Field-Tested)"]
    assert cw["float"] == pytest.approx(0.193180, abs=1e-6) and cw["desgaste"] == "Field-Tested"
    van = por["★ Karambit"]
    assert van["float"] is None and van["desgaste"] is None and van["liquido"] == 2608.70
    assert res["custo"] == 760.0
    assert res["valor_esperado"] == pytest.approx(164.55, abs=0.01)
    assert res["parcial"] and res["resultado_esperado"] is None
    assert res["chance_lucro"] == pytest.approx(3 * 0.6 / 65 + 0.4 / 13)
    assert res["melhor"]["nome"] == "★ Karambit | Fade (Factory New)"
    assert res["pior"]["nome"] == "★ Huntsman Knife | Fade (Factory New)"
    assert not res["tem_luva"]


def test_fase_fica_sem_preco_por_fase_e_fora_do_valor_esperado():
    precos = {"★ Karambit | Doppler (Factory New)": (5000.0, 1)}
    aceitos, _ = tradeup.montar(_entradas(*[(HYPER, 0.2, 50.0)] * 5), _nada_existe)
    res = tradeup.calcular(aceitos, _nada_existe,
                           lambda nomes: {n: precos[n] for n in nomes if n in precos})
    fases = [s for s in res["saidas"] if s["nome_base"] == "★ Karambit | Doppler"]
    assert {s["fase"] for s in fases} == {"Phase 1", "Phase 2", "Phase 3", "Phase 4",
                                          "Ruby", "Sapphire", "Black Pearl"}
    for s in fases:
        assert s["chance"] == pytest.approx(1 / 60)
        assert s["preco"] is None and s["liquido"] is None
        assert s["preco_referencia"] == 5000.0
    assert res["valor_esperado"] is None and res["parcial"]
    assert res["chance_fase"] > 0


def test_stattrak_da_so_faca_stattrak():
    aceitos, _ = tradeup.montar(
        _entradas(*[("StatTrak™ " + ASIIMOV, 0.3, 300.0)] * 5), _nada_existe)
    res = tradeup.calcular(aceitos, _nada_existe, lambda _n: {})
    assert all(s["nome"].startswith("★ StatTrak™ ") for s in res["saidas"])
    assert not res["tem_luva"]
    assert "★ StatTrak™ Karambit" in {s["nome"] for s in res["saidas"]}


def test_luvas_com_desgaste_no_contrato_normal():
    aceitos, _ = tradeup.montar(_entradas(*[(DRAGONFIRE, 0.2, 80.0)] * 5), _nada_existe)
    res = tradeup.calcular(aceitos, _nada_existe, lambda _n: {})
    assert res["tem_luva"] and len(res["saidas"]) == 24
    assert all(s["tipo"] == "luva" and s["desgaste"] for s in res["saidas"])
    assert sum(s["chance"] for s in res["saidas"]) == pytest.approx(1.0)


def test_completar_usa_5_no_contrato_de_ocultos():
    itens = tradeup.aplicar_acao([{"nome": ASIIMOV}], "completar:0",
                                 maximo=tradeup.maximo_do_primeiro([{"nome": ASIIMOV}]))
    assert len(itens) == 5


# ── Página ──────────────────────────────────────────────────────────

def _url(nomes, **extra):
    pares = [("n", n) for n in nomes] + list(extra.items())
    return "/trade-up?" + urlencode(pares)


def test_pagina_explica_o_contrato_de_5(client):
    html = client.get("/trade-up").get_data(as_text=True)
    assert "Faca ou luva: 5 Ocultos (Covert) viram 1" in html
    assert "ainda não está nesta calculadora" not in html
    assert "CS2" not in html.split("</head>")[1]


def test_pagina_com_5_ocultos_mostra_saidas_e_fase(client):
    agora = time.time() - 3600
    _semear({HYPER: 50.0, "★ Karambit | Doppler (Factory New)": 5000.0,
             "★ Karambit | Tiger Tooth (Factory New)": 4000.0}, agora=agora)
    html = client.get(_url([HYPER] * 5)).get_data(as_text=True)
    assert "Custo dos 5" in html and "R$ 250,00" in html
    assert "Saídas possíveis: faca (60)" in html
    assert "sem preço por fase" in html and "Fase: Ruby" in html
    assert "menor anúncio do nome, qualquer fase" in html
    assert "parcial" in html.lower()
    assert "Ver mais 48 saídas" in html
    assert "Completar os 5" not in html          # contrato cheio
    assert "promessa de lucro" in html
    assert "CS2" not in html.split("</head>")[1]


def test_pagina_recusa_oculto_sem_sorteio(client):
    html = client.get(_url([ASIIMOV, DRAGON_LORE])).get_data(as_text=True)
    assert "não tem sorteio de faca ou luva" in html
    assert "Completar os 5 com este" in html


def test_atalho_completar_ocultos_redireciona_com_5(client):
    r = client.get(_url([ASIIMOV], acao="completar:0"))
    assert r.status_code == 303
    assert r.headers["Location"].count("n=AWP") == 5


def test_busca_sem_item_acha_oculto(client):
    _semear({ASIIMOV: 100.0, DRAGON_LORE: 9000.0})
    html = client.get("/trade-up?q=awp").get_data(as_text=True)
    assert f'value="{ASIIMOV}"' in html
    assert f'value="{DRAGON_LORE}"' not in html


def test_pagina_de_ocultos_em_ingles(client):
    client.set_cookie("pref_idioma", "en")
    html = client.get(_url([HYPER] * 5)).get_data(as_text=True)
    assert "Possible outcomes: knife (60)" in html
    assert "no price per phase" in html and "Phase: Ruby" in html
    assert "Cost of the 5" in html
    assert "Fase:" not in html and "Saídas possíveis" not in html
