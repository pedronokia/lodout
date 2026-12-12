"""Extração do sorteio raro (faca/luva) por coleção, para o trade-up de
Ocultos (12/12). Roda FORA da produção (`scripts/gerar_raros_tradeup.py`).

De onde vem cada parte:

- Arquivos do jogo (`items_game.txt`, o mesmo do `gamedata.py`): quais
  coleções têm sorteio raro e o nome da lista (`item_sets` -> `unusuals`
  -> `unique`), e se há lista StatTrak (`strange`). Também a faixa de
  float de cada acabamento (paint kit, pelo `paint_index`).
- Conjunto comunitário ByMykel/CSGO-API (licença MIT): o CONTEÚDO de cada
  lista (que faca/luva e que acabamento, com a fase do Doppler e afins).
  Esse conteúdo não existe nos arquivos do jogo: lá só está o nome da
  lista.

Nada é sobrescrito em silêncio. Divergências entram no diagnóstico (e no
campo `divergencias` do arquivo): coleção do jogo sem caixa no conjunto,
caixa do conjunto sem coleção no jogo, caixas que dividem a mesma lista
no jogo com conteúdo diferente no conjunto, lista StatTrak que traz luva
(não existe luva StatTrak), float diferente do paint kit do jogo (vale o
do jogo) e fase no meio do nome.
"""
from __future__ import annotations

import hashlib
from typing import Optional

from lodout import tradeup_extrair

VERSAO = 1
FONTE_RAROS = "ByMykel/CSGO-API (licença MIT)"
URL_CONJUNTO = ("https://raw.githubusercontent.com/ByMykel/CSGO-API/main/"
                "public/api/en/{arquivo}")


def listas_do_jogo(ig: dict) -> "dict[str, dict]":
    """set_id -> {"unique": lista, "strange": lista|None} das coleções
    com sorteio raro nos arquivos do jogo."""
    out: "dict[str, dict]" = {}
    for sid, blocos in tradeup_extrair._juntar(ig.get("item_sets")).items():
        u = tradeup_extrair._primeiro(blocos[0], "unusuals")
        if not isinstance(u, dict):
            continue
        uni = tradeup_extrair._primeiro(u, "unique")
        if not uni:
            continue
        out[sid] = {"unique": uni,
                    "strange": tradeup_extrair._primeiro(u, "strange")}
    return out


def _faixas_por_indice(ig: dict) -> "dict[str, tuple[float, float]]":
    kits = tradeup_extrair._juntar(ig.get("paint_kits"))
    padrao = (0.06, 0.8)
    for blocos in kits.get("0", []):
        try:
            padrao = (float(tradeup_extrair._primeiro(blocos, "wear_remap_min")),
                      float(tradeup_extrair._primeiro(blocos, "wear_remap_max")))
        except (TypeError, ValueError):
            pass
    out = {}
    for pid, blocos in kits.items():
        blk = blocos[0]
        mn = tradeup_extrair._primeiro(blk, "wear_remap_min")
        mx = tradeup_extrair._primeiro(blk, "wear_remap_max")
        try:
            out[str(pid)] = (float(mn) if mn is not None else padrao[0],
                             float(mx) if mx is not None else padrao[1])
        except (TypeError, ValueError):
            continue
    return out


def _sha(texto: "str | bytes") -> str:
    if isinstance(texto, str):
        texto = texto.encode("utf-8")
    return hashlib.sha256(texto).hexdigest()[:16]


def extrair(items_game: str, crates: list, skins: list, base: dict, *,
            commit: str = "", gerado_em: str = "",
            hashes: "Optional[dict]" = None) -> "tuple[dict, dict]":
    """(dados, diagnostico). `base` é a base de trade-up já gerada
    (`tradeup_base.json`), usada para ligar o nome da caixa à coleção."""
    ig = tradeup_extrair.parse_kv(items_game)["items_game"][0]
    jogo = listas_do_jogo(ig)
    faixas_jogo = _faixas_por_indice(ig)
    por_id = {s.get("id"): s for s in skins}
    caixa_para_set = {k["nome"]: sid
                      for sid, col in (base.get("colecoes") or {}).items()
                      for k in col.get("containers") or []}

    diag: "dict[str, list]" = {
        "colecao_sem_caixa": [], "caixa_sem_colecao": [],
        "lista_dividida_diferente": [], "luva_em_lista_stattrak": [],
        "float_diferente_do_jogo": [], "fase_fora_do_nome": [],
        "sem_dados_do_raro": [],
    }

    conteudo: "dict[str, list]" = {}   # set_id -> itens
    caixa_de: "dict[str, str]" = {}
    for cx in crates:
        raros = cx.get("contains_rare") or []
        if not raros:
            continue
        sid = caixa_para_set.get(cx.get("name"))
        if sid is None or sid not in jogo:
            diag["caixa_sem_colecao"].append(cx.get("name"))
            continue
        itens = []
        for r in raros:
            sk = por_id.get(r.get("id"))
            if sk is None:
                diag["sem_dados_do_raro"].append(f"{cx.get('name')}: {r.get('name')}")
                continue
            nome = sk.get("name") or r.get("name") or ""
            fase = sk.get("phase") or r.get("phase")
            if fase:
                # O nome vem com a fase no fim ("... | Doppler Ruby") ou já
                # sem ela ("... | Doppler"); fase no meio do nome é erro.
                if nome.endswith(" " + fase):
                    nome = nome[: -len(fase) - 1]
                elif fase in nome:
                    diag["fase_fora_do_nome"].append(nome)
            cat = ((sk.get("category") or {}).get("name") or "").lower()
            tipo = "luva" if "glove" in cat else "faca"
            fmin, fmax = sk.get("min_float"), sk.get("max_float")
            pid = str(sk.get("paint_index") or "")
            if fmin is not None and pid in faixas_jogo:
                jmin, jmax = faixas_jogo[pid]
                if abs(jmin - fmin) > 1e-6 or abs(jmax - fmax) > 1e-6:
                    diag["float_diferente_do_jogo"].append(
                        f"{nome}{' ' + fase if fase else ''}: conjunto "
                        f"{fmin}-{fmax}, jogo {jmin}-{jmax} (vale o do jogo)")
                    fmin, fmax = jmin, jmax
            itens.append([nome, fase, fmin, fmax, tipo])
        itens.sort(key=lambda x: (x[0], x[1] or ""))
        conteudo[sid] = itens
        caixa_de[sid] = cx.get("name")

    for sid in jogo:
        if sid not in conteudo:
            diag["colecao_sem_caixa"].append(sid)

    # Listas do jogo: o conteúdo de quem divide a mesma lista tem de bater.
    listas: "dict[str, list]" = {}
    colecoes: "dict[str, dict]" = {}
    for sid in sorted(conteudo):
        nome_lista = jogo[sid]["unique"]
        chave = nome_lista
        if nome_lista in listas and listas[nome_lista] != conteudo[sid]:
            diag["lista_dividida_diferente"].append(
                f"{nome_lista}: {caixa_de[sid]} difere das outras caixas "
                "da mesma lista (guardado à parte)")
            chave = f"{nome_lista}@{sid}"
        listas.setdefault(chave, conteudo[sid])
        st = bool(jogo[sid].get("strange"))
        if st and any(i[4] == "luva" for i in conteudo[sid]):
            diag["luva_em_lista_stattrak"].append(caixa_de[sid])
        colecoes[sid] = {"lista": chave, "st": st, "caixa": caixa_de[sid]}

    divergencias = [f"{k}: {x}" for k, v in diag.items()
                    if k != "sem_dados_do_raro" for x in v]
    divergencias += [f"sem_dados_do_raro: {x}" for x in diag["sem_dados_do_raro"]]
    dados = {
        "versao": VERSAO,
        "fonte": {
            "colecoes_e_float": "items_game.txt (arquivos do jogo)",
            "conteudo_das_listas": FONTE_RAROS,
            "jogo_commit": commit,
            "arquivos": hashes or {},
            "gerado_em": gerado_em,
        },
        "colecoes": colecoes,
        "listas": listas,
        "divergencias": divergencias,
    }
    return dados, diag


def resumo(dados: dict) -> dict:
    """Contagens para o diagnóstico impresso."""
    pares = sum(len(dados["listas"][c["lista"]])
                for c in dados["colecoes"].values())
    distintos = {(i[0], i[1]) for lst in dados["listas"].values() for i in lst}
    return {
        "colecoes": len(dados["colecoes"]),
        "listas": len(dados["listas"]),
        "pares_colecao_raro": pares,
        "raros_distintos_com_fase": len(distintos),
        "nomes_distintos": len({d[0] for d in distintos}),
        "com_fase": sum(1 for d in distintos if d[1]),
        "luvas": len({i[0] for lst in dados["listas"].values()
                      for i in lst if i[4] == "luva"}),
        "colecoes_so_luva": sum(1 for c in dados["colecoes"].values()
                                if not c["st"]),
        "divergencias": len(dados["divergencias"]),
    }
