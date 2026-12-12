"""Base de trade-up (12/12): extração dos arquivos do jogo e o leitor.

Nada disto aparece no site ainda; os testes protegem a base (coleção,
raridade e faixa de float) antes da calculadora existir.
"""
import json
import subprocess
import sys
import tracemalloc
from pathlib import Path

import pytest

from lodout import tradeup_base as tb
from lodout import tradeup_extrair as te

RAIZ = Path(__file__).resolve().parent.parent

ITEMS_GAME = r'''
"items_game"
{
	"prefabs"
	{
		"melee" { "item_class" "weapon_knife" }
		"melee_unusual" { "prefab" "melee" }
		"weapon_case_base" { "item_name" "#CSGO_WeaponCase_Standard" }
		"weapon_case" { "prefab" "weapon_case_base" }
		"weapon_case_souvenirpkg" { "prefab" "weapon_case_base" }
		"rifle" { "item_class" "x" }
		"weapon_ak47_prefab" { "prefab" "rifle" "item_name" "#SFUI_WPNHUD_AK47" }
	}
	"items"
	{
		"7" { "name" "weapon_ak47" "prefab" "weapon_ak47_prefab" }
		"36" { "name" "weapon_p250" "item_name" "#SFUI_WPNHUD_P250" }
		"500" { "name" "weapon_bayonet" "prefab" "melee_unusual" "item_name" "#SFUI_WPNHUD_KnifeBayonet"
			"tags" { "ItemSet" { "tag_value" "set_teste" } } }
		"4001" { "name" "crate_teste" "item_name" "#CSGO_crate_teste" "prefab" "weapon_case"
			"tags" { "ItemSet" { "tag_value" "set_teste" } } }
		"4002" { "name" "crate_souv" "item_name" "#CSGO_crate_souv" "prefab" "weapon_case_souvenirpkg"
			"tags" { "ItemSet" { "tag_value" "set_mapa" } } }
	}
	"paint_kits"
	{
		"0" { "name" "default" "wear_remap_min" "0.060000" "wear_remap_max" "0.800000" }
		"10" { "name" "cu_red" "description_tag" "#PaintKit_cu_red_Tag" "wear_remap_min" "0.100000" "wear_remap_max" "0.700000" }
		"11" { "name" "cu_fire" "description_tag" "#PaintKit_cu_fire_Tag" "wear_remap_max" "0.760000" }
		"12" { "name" "hy_sand" "description_tag" "#PaintKit_hy_sand_tag" }
		"13" { "name" "cu_lost" "description_tag" "#PaintKit_cu_lost_Tag" }
		"14" { "name" "gd_p1" "description_tag" "#PaintKit_gd_Tag" "wear_remap_min" "0.0" "wear_remap_max" "0.08" }
		"15" { "name" "gd_p2" "description_tag" "#PaintKit_gd_Tag" "wear_remap_min" "0.0" "wear_remap_max" "0.08" }
		"16" { "name" "mx_a" "description_tag" "#PaintKit_mx_Tag" "wear_remap_min" "0.0" "wear_remap_max" "0.5" }
		"17" { "name" "mx_b" "description_tag" "#PaintKit_mx_Tag" "wear_remap_min" "0.0" "wear_remap_max" "0.9" }
		"18" { "name" "kn_fade" "description_tag" "#PaintKit_kn_fade_Tag" }
	}
	"item_sets"
	{
		"set_teste"
		{
			"name" "#CSGO_set_teste"
			"items"
			{
				"[cu_red]weapon_ak47" "1"
				"[cu_fire]weapon_ak47" "1"
				"[cu_lost]weapon_p250" "1"
				"[gd_p1]weapon_p250" "1"
				"[gd_p2]weapon_p250" "1"
				"[mx_a]weapon_p250" "1"
				"[mx_b]weapon_p250" "1"
				"[kn_fade]weapon_bayonet" "1"
			}
		}
		"set_mapa"
		{
			"name" "#CSGO_set_mapa"
			"items" { "[hy_sand]weapon_p250" "1" }
		}
		"set_agentes"
		{
			"name" "#CSGO_set_agentes"
			"items" { "customplayer_x" "1" }
		}
	}
	"client_loot_lists"
	{
		"crate_teste_legendary" { "[cu_red]weapon_ak47" "1" "[gd_p1]weapon_p250" "1" "[gd_p2]weapon_p250" "1" }
		"crate_teste_ancient" { "[cu_fire]weapon_ak47" "1" "[mx_a]weapon_p250" "1" }
		"crate_teste_mythical" { "[mx_b]weapon_p250" "1" }
		"crate_teste_unusual" { "[kn_fade]weapon_bayonet" "1" }
	}
	"client_loot_lists"
	{
		"set_mapa_common" { "[hy_sand]weapon_p250" "1" }
	}
}
'''

ENGLISH = '''﻿"lang"
{
"Tokens"
{
	"SFUI_WPNHUD_AK47"		"AK-47"
	"SFUI_WPNHUD_P250"		"P250"
	"SFUI_WPNHUD_KnifeBayonet"		"Bayonet"
	"PaintKit_cu_red_Tag"		"Redline"
	"PaintKit_cu_fire_Tag"		"Fire Serpent"
	"PaintKit_hy_sand_Tag"		"Sand Dune"
	"PaintKit_cu_lost_Tag"		"Lost"
	"PaintKit_gd_Tag"		"Gamma Doppler"
	"PaintKit_mx_Tag"		"Mixed"
	"PaintKit_kn_fade_Tag"		"Fade"
	"CSGO_set_teste"		"The Teste Collection"
	"CSGO_set_mapa"		"The Mapa Collection"
	"CSGO_crate_teste"		"Teste Case"
	"CSGO_crate_souv"		"Mapa Souvenir Package"
}
}
'''


@pytest.fixture(scope="module")
def extraido():
    return te.extrair(ITEMS_GAME, ENGLISH.lstrip("﻿"), commit="abc",
                      gerado_em="2026-12-12")


def test_colecao_raridade_e_faixa(extraido):
    base, _diag = extraido
    sk = base["skins"]
    assert sk["AK-47 | Redline"] == {"col": {"set_teste": 4}, "f": [0.1, 0.7]}
    # Só o máximo no paint kit: o mínimo vem do kit "0".
    assert sk["AK-47 | Fire Serpent"]["f"] == [0.06, 0.76]
    assert sk["AK-47 | Fire Serpent"]["fp"] == "min"
    # Nenhum limite: os dois vêm do padrão (token com _tag minúsculo).
    assert sk["P250 | Sand Dune"] == {"col": {"set_mapa": 0},
                                     "f": [0.06, 0.8], "fp": "ambos"}
    assert base["colecoes"]["set_teste"] == {
        "nome": "The Teste Collection",
        "containers": [{"nome": "Teste Case", "tipo": "caixa"}]}
    assert base["colecoes"]["set_mapa"]["containers"] == [
        {"nome": "Mapa Souvenir Package", "tipo": "souvenir"}]
    assert base["fonte"]["commit"] == "abc"
    assert len(base["fonte"]["sha256_items_game"]) == 64


def test_sem_chute(extraido):
    base, diag = extraido
    sk = base["skins"]
    # Na coleção, mas fora de toda lista de sorteio: sem raridade.
    assert sk["P250 | Lost"]["col"] == {"set_teste": None}
    assert ("set_teste", "P250 | Lost") in diag["sem_raridade"]
    # Mesmo nome com dados iguais (fases): fica, com os dados.
    assert sk["P250 | Gamma Doppler"] == {"col": {"set_teste": 4},
                                         "f": [0.0, 0.08]}
    # Mesmo nome com dados diferentes: nenhum dos dois é escolhido.
    assert sk["P250 | Mixed"] == {"col": {"set_teste": None}}
    assert diag["mesmo_nome_dados_diferentes"]


def test_faca_e_coleção_sem_arma_ficam_de_fora(extraido):
    base, diag = extraido
    assert not any("Bayonet" in n for n in base["skins"])
    assert "[kn_fade]weapon_bayonet" in diag["faca_luva"]
    assert "set_agentes" not in base["colecoes"]
    assert "set_agentes" in diag["colecoes_sem_arma"]
    # A faca carrega a tag da caixa, mas não vira container.
    assert len(base["colecoes"]["set_teste"]["containers"]) == 1


def test_leitor_versoes_e_saidas(extraido):
    base, _ = extraido
    st = tb.skin("StatTrak™ AK-47 | Redline (Field-Tested)", base=base)
    assert st["versao"] == "stattrak" and st["elegivel"]
    assert st["raridade_nome"] == "Classified"
    assert (st["float_min"], st["float_max"]) == (0.1, 0.7)
    sv = tb.skin("Souvenir P250 | Sand Dune (Battle-Scarred)", base=base)
    assert sv["versao"] == "souvenir" and sv["elegivel"]  # out/2025
    assert tb.skin("AK-47 | Fire Serpent (Minimal Wear)",
                   base=base)["elegivel"] is False  # Covert: sem degrau acima
    assert tb.skin("P250 | Lost (Field-Tested)", base=base)["elegivel"] is False
    assert tb.skin("★ Bayonet | Fade (Factory New)", base=base) is None
    assert [s["nome"] for s in tb.saidas("set_teste", 4, base=base)] == [
        "AK-47 | Fire Serpent"]
    assert tb.saidas("set_teste", 5, base=base) == []
    assert tb.saidas("set_teste", None, base=base) == []
    assert tb.colecao("set_mapa", base=base)["nome"] == "The Mapa Collection"
    assert tb.nome_base("StatTrak™ AK-47 | Redline (Well-Worn)") == \
        "AK-47 | Redline"


def test_cobertura(extraido):
    base, _ = extraido
    nomes = [
        "AK-47 | Redline (Field-Tested)",
        "StatTrak™ AK-47 | Redline (Factory New)",  # FN abaixo de 0,10
        "Souvenir P250 | Sand Dune (Factory New)",
        "P250 | Lost (Field-Tested)",
        "M4A4 | Howl (Field-Tested)",
        "★ Bayonet | Fade (Factory New)",
        "Teste Case",
        "Sticker | Algo (Holo)",
    ]
    c = te.cobertura(base, nomes)
    assert c["por_tipo"] == {"skin_arma": 5, "faca_luva": 1, "outro": 2}
    assert c["com_colecao"] == 4 and c["sem_colecao"] == [
        "M4A4 | Howl (Field-Tested)"]
    assert c["sem_raridade"] == ["P250 | Lost (Field-Tested)"]
    assert c["fora_da_faixa"] == ["StatTrak™ AK-47 | Redline (Factory New)"]
    assert c["faixa_padrao_do_jogo"] == 2
    assert c["por_versao"]["souvenir"]["total"] == 1


def test_script_gera_arquivo(tmp_path):
    ig = tmp_path / "items_game.txt"
    en = tmp_path / "csgo_english.txt"
    nomes = tmp_path / "nomes.txt"
    ig.write_text(ITEMS_GAME, encoding="utf-8")
    en.write_text(ENGLISH, encoding="utf-8")
    nomes.write_text("AK-47 | Redline (Field-Tested)\n", encoding="utf-8")
    saida = tmp_path / "base.json"
    sys.path.insert(0, str(RAIZ / "scripts"))
    try:
        import gerar_base_tradeup as g
        assert g.main(["--items-game", str(ig), "--english", str(en),
                       "--commit", "x", "--nomes", str(nomes),
                       "--saida", str(saida)]) == 0
    finally:
        sys.path.remove(str(RAIZ / "scripts"))
    base = json.loads(saida.read_text(encoding="utf-8"))
    assert base["skins"]["AK-47 | Redline"]["col"] == {"set_teste": 4}


# ---------------------------------------------------------------------------
# O arquivo gerado que vai no repositório
# ---------------------------------------------------------------------------

ARQUIVO = RAIZ / "lodout" / "tradeup_base.json"


def test_arquivo_pequeno_e_barato_de_carregar():
    # VM de 1 GB: a base tem de continuar pequena (medido em 12/12:
    # ~118 KB em disco, ~2,1 MB de memória ao carregar).
    assert ARQUIVO.stat().st_size < 300_000
    tracemalloc.start()
    try:
        tb.carregar(ARQUIVO)
        _atual, pico = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert pico < 8 * 1024 * 1024


def test_arquivo_exemplos_conhecidos():
    base = tb.carregar(ARQUIVO)
    r = tb.skin("AK-47 | Redline (Field-Tested)", base=base)
    assert r["colecoes"] == ["set_community_2"]
    assert base["colecoes"]["set_community_2"]["nome"] == \
        "The Phoenix Collection"
    assert r["raridade_nome"] == "Classified"
    assert (r["float_min"], r["float_max"]) == (0.1, 0.7)
    assert {s["nome"] for s in tb.saidas("set_community_2", 4, base=base)} \
        == {"AUG | Chameleon", "AWP | Asiimov"}
    fm = tb.skin("AK-47 | Frontside Misty (Field-Tested)", base=base)
    assert base["colecoes"][fm["colecoes"][0]]["nome"] == \
        "The Shadow Collection"
    assert (fm["float_min"], fm["float_max"]) == (0.02, 0.87)
    fs = tb.skin("AK-47 | Fire Serpent (Field-Tested)", base=base)
    assert (fs["float_min"], fs["float_max"]) == (0.06, 0.76)
    sd = tb.skin("P250 | Sand Dune (Battle-Scarred)", base=base)
    assert sd["raridade_nome"] == "Consumer Grade"
    assert sd["faixa_padrao"] == "ambos"


def test_arquivo_consistente():
    base = tb.carregar(ARQUIVO)
    assert base["versao"] == 1 and base["fonte"]["commit"]
    assert len(base["colecoes"]) >= 90 and len(base["skins"]) >= 1400
    for nome, reg in base["skins"].items():
        assert not nome.startswith("★")
        assert "Knife" not in nome and "Gloves" not in nome
        assert set(reg["col"]) <= set(base["colecoes"]), nome
        for r in reg["col"].values():
            assert r is None or 0 <= r <= 6
        if "f" in reg:
            assert 0.0 <= reg["f"][0] < reg["f"][1] <= 1.0, nome


def test_site_nao_carrega_o_extrator():
    # O extrator (pesado, ~115 MB de pico) nunca roda na produção. A base
    # leve (tradeup_base) é lida pela calculadora /trade-up desde 12/12.
    for p in (RAIZ / "lodout" / "public_site").rglob("*.py"):
        texto = p.read_text(encoding="utf-8")
        assert "tradeup_extrair" not in texto, p


def test_base_so_carrega_sob_demanda():
    # Subir o site não lê o JSON: só a rota /trade-up, 1x por processo.
    import subprocess
    import sys
    codigo = ("from lodout.public_site.server import create_app; create_app(); "
              "from lodout import tradeup_base as tb; print(tb._CACHE is None)")
    saida = subprocess.run([sys.executable, "-c", codigo], cwd=RAIZ,
                           capture_output=True, text=True, timeout=120)
    assert saida.stdout.strip().endswith("True"), saida.stderr[-500:]


def test_carregar_padrao_e_arquivo_ausente(monkeypatch, tmp_path):
    monkeypatch.setattr(tb, "_CACHE", None)
    assert tb.skin("AK-47 | Redline (Field-Tested)")["raridade"] == 4
    assert tb.colecao("set_community_2")["nome"] == "The Phoenix Collection"
    # Sem arquivo (ou JSON quebrado): base vazia, nunca erro na página.
    monkeypatch.setattr(tb, "_CACHE", None)
    monkeypatch.setattr(tb, "_ARQUIVO", tmp_path / "nao_existe.json")
    assert tb.skin("AK-47 | Redline (Field-Tested)") is None
    assert tb.saidas("set_community_2", 4) == []
    monkeypatch.setattr(tb, "_CACHE", None)


def test_mapa_manual_de_caixas_bate_com_os_arquivos_do_jogo():
    # 12/12: 12 skins estavam na caixa errada em cases._SKIN_TO_CASE e 2
    # nomes de coleção nunca casavam. Toda skin de arma do mapa tem de cair
    # numa caixa (ou coleção) da sua coleção no jogo.
    from lodout import cases
    base = tb.carregar()
    nomes = {c["nome"] for c in base["colecoes"].values()}
    for skin, caso in cases._SKIN_TO_CASE.items():
        info = next((tb.skin(f"{skin} ({d})") for d in
                     ("Field-Tested", "Factory New", "Minimal Wear",
                      "Well-Worn", "Battle-Scarred") if tb.skin(f"{skin} ({d})")), None)
        if info is None:
            continue  # faca, luva e itens fora de toda coleção
        cols = [base["colecoes"][c] for c in info["colecoes"]]
        aceitos = {c["nome"] for c in cols} | {k["nome"] for c in cols for k in c["containers"]}
        assert caso in aceitos, (skin, caso, aceitos)
    for colecao in cases._COLLECTION_TO_CASE:
        assert colecao in nomes, colecao
