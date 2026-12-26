"""O que vem numa caixa de armas: chance de cada raridade, skins e preços (26/12).

Só apresentação, com dado já guardado: nenhuma consulta de rede e nada disto
entra na nota.

- Conteúdo: arquivos do jogo (`tradeup_base.json` e `tradeup_raros.json`).
- Chances: comunicado oficial de probabilidades da operadora do jogo na China
  (csgo.com.cn/news/gamebroad/20170911/206155.shtml, "概率公示"), lido em
  26/12/2026, tabela "caixas que precisam de chave". O mesmo texto diz que
  itens da mesma raridade têm chance igual e que, quando a caixa dá StatTrak™,
  a chance é de 1 em 10. Terminais e pacotes têm outras tabelas e ficam fora.
- Não calculamos "retorno médio": a divisão por desgaste e o preço da chave em
  reais não têm fonte oficial.
"""
from __future__ import annotations

import time

from lodout import tradeup_base, tradeup_raros
from lodout.public_site import catalogo, tradeup

# Chance em % (escala 0 a 100) por índice de raridade; "raro" = faca ou luva.
CHANCES = {2: 79.923, 3: 15.985, 4: 3.197, 5: 0.639, "raro": 0.256}
_CLASSES = {2: "raridade-milspec", 3: "raridade-restricted",
            4: "raridade-classified", 5: "raridade-covert", "raro": "raridade-dourado"}
_VALIDADE_S = 30 * 86400.0  # a mesma validade de preço da busca


def _colecao_da_caixa(nome_caixa: str) -> "str | None":
    for sid, col in (tradeup_base.carregar().get("colecoes") or {}).items():
        if any(c.get("tipo") == "caixa" and c.get("nome") == nome_caixa
               for c in col.get("containers") or []):
            return sid
    return None


def _nomes_de_mercado(base: str, tem_float: bool = True) -> "list[str]":
    if not tem_float:
        return [base]  # faca sem acabamento: sem desgaste no nome
    return [f"{base} ({d})" for d, _lo, _hi in tradeup.DESGASTES]


def _um_em(chance: float) -> str:
    return "4 em 5" if chance > 75 else f"1 em {round(100 / chance)}"


def conteudo(nome_caixa: str, agora: "float | None" = None) -> "dict | None":
    """Grupos por raridade, da mais comum para a mais rara; None quando não é
    uma caixa de armas da base ou falta alguma raridade."""
    sid = _colecao_da_caixa(nome_caixa)
    if not sid:
        return None
    skins: dict = {r: {} for r in CHANCES}
    for nome, dados in (tradeup_base.carregar().get("skins") or {}).items():
        raridade = (dados.get("col") or {}).get(sid)
        if raridade in skins:  # None = skin que saiu da caixa
            skins[raridade][nome] = _nomes_de_mercado(nome)
    tipos = set()
    for e in tradeup_raros.sorteio(sid) or []:
        tipos.add(e["tipo"])
        skins["raro"][e["nome"]] = _nomes_de_mercado(e["nome"], e["float_max"] is not None)
    if not all(skins.values()):
        return None

    agora = time.time() if agora is None else agora
    dados = catalogo.precos_datados(
        [m for grupo in skins.values() for ms in grupo.values() for m in ms])
    grupos = []
    for raridade, chance in CHANCES.items():
        itens = []
        for nome, mercados in skins[raridade].items():
            achados = [(dados[m]["preco"], m) for m in mercados
                       if m in dados and dados[m]["preco"]
                       and agora - (dados[m]["ts"] or 0) <= _VALIDADE_S]
            icone = next((dados[m]["icon"] for m in mercados
                          if (dados.get(m) or {}).get("icon")), None)
            itens.append({
                "nome": nome, "icon": icone,
                "min": min(achados)[0] if achados else None,
                "max": max(achados)[0] if achados else None,
                "link": min(achados)[1] if achados else
                next((m for m in mercados if m in dados), None),
            })
        itens.sort(key=lambda i: (i["min"] is None, i["min"] or 0, i["nome"]))
        com_preco = [i for i in itens if i["min"] is not None]
        grupos.append({
            "classe": _CLASSES[raridade],
            "nome": (tradeup.RARIDADES_PT[raridade] if raridade != "raro" else
                     "Luva" if tipos == {"luva"} else
                     "Faca" if tipos == {"faca"} else "Faca ou luva"),
            "arma": raridade != "raro",
            "chance": chance, "um_em": _um_em(chance), "itens": itens,
            "min": min((i["min"] for i in com_preco), default=None),
            "max": max((i["max"] for i in com_preco), default=None),
        })
    return {"grupos": grupos, "total": sum(len(g["itens"]) for g in grupos)}
