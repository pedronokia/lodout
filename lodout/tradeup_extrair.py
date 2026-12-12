"""Extração da base de trade-up a partir dos arquivos do jogo (12/12).

Lê o `items_game.txt` e o `csgo_english.txt` (os mesmos arquivos que
`gamedata.py` acompanha no GameTracking-CS2) e monta, para cada skin de
arma que pertence a uma coleção:

- a coleção (ou coleções) e os containers que a soltam;
- a raridade DENTRO de cada coleção, tirada das listas de sorteio
  (`client_loot_lists` com sufixo de raridade: `*_common` ... `*_immortal`);
- a faixa de float (`wear_remap_min`/`wear_remap_max` do paint kit; o
  limite que faltar vem do padrão do próprio jogo, o paint kit "0", e a
  skin leva a marca `fp` = "ambos", "min" ou "max", o limite herdado).

Nada aqui é chute: skin que está numa coleção mas fora de toda lista de
sorteio fica SEM raridade (`r` ausente) e é contada à parte. A raridade do
paint kit (`paint_kits_rarity`) NÃO é usada como reserva, porque ela difere
da raridade real em ~30% das skins (a arma soma um degrau).

Facas e luvas ficam de fora (não são coleção de trade-up nesta base), e
StatTrak/Souvenir não aparecem aqui: a base é por skin; a versão sai do
nome de mercado na hora de ler (`tradeup_base.versao`).

Este módulo é para rodar FORA da produção (`scripts/gerar_base_tradeup.py`):
o parser carrega o items_game inteiro (~8 MB de texto, ~150 MB de memória
de pico). O site só lê o resultado pronto (`lodout/tradeup_base.json`).
"""
from __future__ import annotations

import hashlib
import re
from typing import Iterable, Optional

# Ordem das raridades de arma no jogo (índice = degrau do trade-up).
RARIDADES = (
    "common",     # Consumer Grade
    "uncommon",   # Industrial Grade
    "rare",       # Mil-Spec
    "mythical",   # Restricted
    "legendary",  # Classified
    "ancient",    # Covert
    "immortal",   # Contraband
)
NOMES_RARIDADE_EN = (
    "Consumer Grade", "Industrial Grade", "Mil-Spec Grade", "Restricted",
    "Classified", "Covert", "Contraband",
)

# Prefabs cujas armas NÃO entram como coleção de trade-up.
_PREFABS_FORA = ("melee", "hands")

_TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|(\{)|(\})|(//[^\n]*)')


# ---------------------------------------------------------------------------
# KeyValues
# ---------------------------------------------------------------------------

def parse_kv(texto: str) -> dict:
    """KeyValues da Valve -> dict. Chave repetida vira lista de valores
    (o items_game repete blocos de topo como `paint_kits` várias vezes)."""
    raiz: dict = {}
    pilha = [raiz]
    chave: Optional[str] = None
    for m in _TOKEN.finditer(texto):
        s, abre, fecha, comentario = m.groups()
        if comentario is not None:
            continue
        if abre:
            d: dict = {}
            pilha[-1].setdefault(chave, []).append(d)
            pilha.append(d)
            chave = None
        elif fecha:
            if len(pilha) > 1:
                pilha.pop()
            chave = None
        elif chave is None:
            chave = s
        else:
            pilha[-1].setdefault(chave, []).append(s)
            chave = None
    return raiz


def _juntar(blocos: "list[dict] | None") -> dict:
    out: dict = {}
    for blk in blocos or []:
        for k, v in blk.items():
            out.setdefault(k, []).extend(v)
    return out


def _primeiro(d: dict, k: str):
    v = d.get(k)
    return v[0] if v else None


def parse_localizacao(texto: str) -> "dict[str, str]":
    """Todas as chaves do csgo_english, em minúsculas (o arquivo mistura
    `PaintKit_x_Tag` e `PaintKit_x_tag`)."""
    loc: "dict[str, str]" = {}
    for m in re.finditer(r'^\s*"([^"]+)"\s+"((?:[^"\\]|\\.)*)"', texto,
                         re.MULTILINE):
        loc.setdefault(m.group(1).lower(), m.group(2).replace('\\"', '"'))
    return loc


def _traduz(token: "str | None", loc: "dict[str, str]") -> "str | None":
    if not token:
        return None
    return loc.get(token.lstrip("#").lower())


# ---------------------------------------------------------------------------
# Extração
# ---------------------------------------------------------------------------

def _cadeia_prefab(nome: str, prefabs: dict, vistos: "set[str] | None" = None
                   ) -> "list[str]":
    vistos = vistos if vistos is not None else set()
    out = []
    for p in (nome or "").split():
        if p in vistos:
            continue
        vistos.add(p)
        out.append(p)
        blk = prefabs.get(p)
        if blk:
            out.extend(_cadeia_prefab(_primeiro(blk[0], "prefab") or "",
                                      prefabs, vistos))
    return out


def _campo_herdado(item: dict, campo: str, prefabs: dict):
    if campo in item:
        return _primeiro(item, campo)
    for p in _cadeia_prefab(_primeiro(item, "prefab") or "", prefabs):
        blk = prefabs.get(p)
        if blk and campo in blk[0]:
            return _primeiro(blk[0], campo)
    return None


def _armas(ig: dict, loc: dict) -> "dict[str, dict]":
    """`weapon_ak47` -> {nome: "AK-47", fora: bool}."""
    prefabs = _juntar(ig.get("prefabs"))
    itens = _juntar(ig.get("items"))
    out: "dict[str, dict]" = {}
    for _idx, lst in itens.items():
        it = lst[0]
        nome_int = _primeiro(it, "name")
        if not nome_int:
            continue
        cadeia = _cadeia_prefab(_primeiro(it, "prefab") or "", prefabs)
        nome = _traduz(_campo_herdado(it, "item_name", prefabs), loc)
        out[nome_int] = {
            "nome": nome,
            "fora": any(p in _PREFABS_FORA for p in cadeia),
            "prefabs": cadeia,
        }
    return out


def _containers(ig: dict, loc: dict) -> "dict[str, list[dict]]":
    """Coleção -> containers que trazem a tag ItemSet dela."""
    prefabs = _juntar(ig.get("prefabs"))
    itens = _juntar(ig.get("items"))
    out: "dict[str, list[dict]]" = {}
    for _idx, lst in itens.items():
        it = lst[0]
        tags = _primeiro(it, "tags")
        if not tags or "ItemSet" not in tags:
            continue
        cadeia = _cadeia_prefab(_primeiro(it, "prefab") or "", prefabs)
        if any(p in _PREFABS_FORA for p in cadeia):
            continue  # a faca carrega a tag da caixa, mas não é container
        colecao = _primeiro(tags["ItemSet"][0], "tag_value")
        if not colecao:
            continue
        if "weapon_case_souvenirpkg" in cadeia or any(
                "souvenir" in p for p in cadeia):
            tipo = "souvenir"
        elif "weapon_case" in cadeia:
            tipo = "caixa"
        else:
            tipo = "outro"  # pacote que se abre sozinho, Armory, promoção
        out.setdefault(colecao, []).append({
            "nome": _traduz(_campo_herdado(it, "item_name", prefabs), loc)
                    or _primeiro(it, "name"),
            "tipo": tipo,
        })
    return out


def _raridade_por_entrada(listas: dict) -> "dict[str, set[int]]":
    out: "dict[str, set[int]]" = {}
    for nome, blocos in listas.items():
        sufixo = nome.rsplit("_", 1)[-1]
        if sufixo not in RARIDADES:
            continue
        r = RARIDADES.index(sufixo)
        for blk in blocos:
            for entrada in blk:
                if entrada.startswith("["):
                    out.setdefault(entrada, set()).add(r)
    return out


def _faixas(ig: dict) -> "tuple[dict[str, dict], tuple[float, float]]":
    kits = _juntar(ig.get("paint_kits"))
    padrao = (0.06, 0.8)
    for blocos in kits.get("0", []):
        try:
            padrao = (float(_primeiro(blocos, "wear_remap_min")),
                      float(_primeiro(blocos, "wear_remap_max")))
        except (TypeError, ValueError):
            pass
    out: "dict[str, dict]" = {}
    for _id, blocos in kits.items():
        blk = blocos[0]
        nome = _primeiro(blk, "name")
        if not nome:
            continue
        mn, mx = _primeiro(blk, "wear_remap_min"), _primeiro(blk, "wear_remap_max")
        info = {"tag": _primeiro(blk, "description_tag")}
        # Cada limite vale sozinho: o Fire Serpent traz só o máximo (0,76).
        # O que faltar vem do paint kit "0", como no jogo.
        info["f"] = (float(mn) if mn is not None else padrao[0],
                     float(mx) if mx is not None else padrao[1])
        if mn is None or mx is None:
            info["fp"] = "ambos" if mn is None and mx is None else (
                "min" if mn is None else "max")
        out[nome] = info
    return out, padrao


def extrair(items_game: str, english: str, *, commit: str = "",
            gerado_em: str = "") -> "tuple[dict, dict]":
    """(base, diagnostico). `base` é o que vai para o arquivo; o
    diagnóstico traz as contagens do que ficou de fora e por quê."""
    ig = parse_kv(items_game)["items_game"][0]
    loc = parse_localizacao(english)
    armas = _armas(ig, loc)
    conts = _containers(ig, loc)
    kits, padrao = _faixas(ig)
    rar = _raridade_por_entrada(_juntar(ig.get("client_loot_lists")))
    sets = _juntar(ig.get("item_sets"))

    diag = {"faca_luva": [], "sem_raridade": [], "raridade_conflito": [],
            "sem_nome": [], "sem_faixa": [], "colecoes_sem_arma": [],
            "mesmo_nome_outro_kit": [], "mesmo_nome_dados_diferentes": []}
    colecoes: "dict[str, dict]" = {}
    skins: "dict[str, dict]" = {}
    for set_id in sorted(sets):
        blk = sets[set_id][0]
        entradas = list((_primeiro(blk, "items") or {}).keys())
        nome_col = _traduz(_primeiro(blk, "name"), loc) or set_id
        tem_arma = False
        for entrada in entradas:
            m = re.match(r"\[([^\]]+)\](.+)$", entrada)
            if not m:
                continue
            kit, arma = m.groups()
            info_arma = armas.get(arma)
            if info_arma is None or not arma.startswith("weapon_"):
                if info_arma is not None and info_arma["fora"]:
                    diag["faca_luva"].append(entrada)
                continue
            if info_arma["fora"]:
                diag["faca_luva"].append(entrada)
                continue
            info_kit = kits.get(kit)
            nome_skin = _traduz(info_kit.get("tag") if info_kit else None, loc)
            if not info_arma["nome"] or not nome_skin:
                diag["sem_nome"].append(entrada)
                continue
            tem_arma = True
            mercado = f"{info_arma['nome']} | {nome_skin}"
            sk = skins.setdefault(mercado, {"col": {}})
            faixa = ([round(info_kit["f"][0], 4), round(info_kit["f"][1], 4)]
                     if info_kit and "f" in info_kit else None)
            rs = rar.get(entrada)
            if "k" in sk:
                # Mesmo nome de mercado com outro paint kit (as fases da
                # Gamma Doppler da Glock): só vale se os dados baterem.
                diag["mesmo_nome_outro_kit"].append((mercado, entrada))
                antes = sk["col"].get(set_id, "ausente")
                rar_nova = next(iter(rs)) if rs and len(rs) == 1 else None
                if sk.get("f") != faixa or (antes != "ausente"
                                            and antes != rar_nova):
                    diag["mesmo_nome_dados_diferentes"].append(
                        (mercado, entrada))
                    sk["conflito"] = True
            sk["k"] = entrada
            if faixa is not None:
                sk["f"] = faixa
                if info_kit.get("fp"):
                    sk["fp"] = info_kit["fp"]
            else:
                diag["sem_faixa"].append(entrada)
            if not rs:
                sk["col"][set_id] = None
                diag["sem_raridade"].append((set_id, mercado))
            elif len(rs) > 1:
                sk["col"][set_id] = None
                diag["raridade_conflito"].append((set_id, mercado, sorted(rs)))
            else:
                sk["col"][set_id] = next(iter(rs))
        if not tem_arma:
            diag["colecoes_sem_arma"].append(set_id)
            continue
        colecoes[set_id] = {
            "nome": nome_col,
            "containers": sorted(conts.get(set_id, []),
                                 key=lambda c: (c["tipo"], c["nome"])),
        }

    for sk in skins.values():
        sk.pop("k", None)
        if sk.pop("conflito", False):
            # Dados que não batem entre kits do mesmo nome: nada de escolher
            # um deles; a skin fica sem faixa e sem raridade.
            sk.pop("f", None)
            sk.pop("fp", None)
            sk["col"] = {c: None for c in sk["col"]}
    base = {
        "versao": 1,
        "fonte": {
            "arquivos": "items_game.txt + csgo_english.txt (GameTracking-CS2)",
            "commit": commit,
            "gerado_em": gerado_em,
            "sha256_items_game": hashlib.sha256(
                items_game.encode("utf-8")).hexdigest(),
        },
        "raridades": list(NOMES_RARIDADE_EN),
        "faixa_padrao": [padrao[0], padrao[1]],
        "colecoes": colecoes,
        "skins": dict(sorted(skins.items())),
    }
    return base, diag


# ---------------------------------------------------------------------------
# Cobertura contra uma lista de nomes de mercado (o catálogo do site)
# ---------------------------------------------------------------------------

_DESGASTES = {
    "Factory New": (0.0, 0.07),
    "Minimal Wear": (0.07, 0.15),
    "Field-Tested": (0.15, 0.38),
    "Well-Worn": (0.38, 0.45),
    "Battle-Scarred": (0.45, 1.0),
}


def classificar_nome(nome: str) -> str:
    """Tipo do item pelo nome de mercado, só para a conta de cobertura."""
    if nome.startswith("★"):
        return "faca_luva"
    if " | " not in nome:
        return "outro"
    if not nome.endswith(tuple(f"({d})" for d in _DESGASTES)):
        return "outro"  # adesivo, agente, chaveiro, grafite...
    return "skin_arma"


def cobertura(base: dict, nomes: Iterable[str]) -> dict:
    """Quantos itens ganham coleção, raridade e faixa de float, e por quê
    os outros ficam sem. Usa o leitor de verdade (`tradeup_base`)."""
    from lodout import tradeup_base

    por_tipo: "dict[str, int]" = {}
    c = {"skins_arma": 0, "com_colecao": 0, "com_raridade": 0,
         "com_faixa": 0, "faixa_padrao_do_jogo": 0,
         "sem_colecao": [], "sem_raridade": [], "fora_da_faixa": [],
         "por_versao": {}}
    for nome in nomes:
        tipo = classificar_nome(nome)
        por_tipo[tipo] = por_tipo.get(tipo, 0) + 1
        if tipo != "skin_arma":
            continue
        c["skins_arma"] += 1
        info = tradeup_base.skin(nome, base=base)
        versao = tradeup_base.versao(nome)
        pv = c["por_versao"].setdefault(
            versao, {"total": 0, "com_colecao": 0, "com_raridade": 0,
                     "com_faixa": 0})
        pv["total"] += 1
        if info is None:
            c["sem_colecao"].append(nome)
            continue
        c["com_colecao"] += 1
        pv["com_colecao"] += 1
        if info.get("raridade") is not None:
            c["com_raridade"] += 1
            pv["com_raridade"] += 1
        else:
            c["sem_raridade"].append(nome)
        if info.get("float_min") is not None:
            c["com_faixa"] += 1
            pv["com_faixa"] += 1
            if info.get("faixa_padrao"):
                c["faixa_padrao_do_jogo"] += 1
            desgaste = nome.rsplit("(", 1)[-1].rstrip(")")
            lo, hi = _DESGASTES[desgaste]
            if not (info["float_min"] < hi and info["float_max"] > lo):
                c["fora_da_faixa"].append(nome)
    c["por_tipo"] = por_tipo
    return c
