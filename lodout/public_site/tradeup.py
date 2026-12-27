"""Calculadora de trade-up (12/12): a conta, sem tela.

Usa a base dos arquivos do jogo (`lodout.tradeup_base`) e preços que a
rota passa prontos. Nada de rede: preço e existência no catálogo chegam
por funções (`precos_fn`, `existe_fn`), para os testes isolarem.

Regras (Counter-Strike 2 depois das atualizações de outubro de 2025 e de
maio de 2026, conforme as notas do jogo e os testes da comunidade):
- 10 itens da mesma raridade, todos StatTrak ou todos normais; o primeiro
  define a raridade e a versão. Souvenir conta como normal (desde maio
  de 2026 o jogo aceita Souvenir misturado com normais, e a saída é
  normal); Souvenir não mistura com StatTrak.
- Chance: cada coleção leva a fatia de entradas dela (n/10), dividida por
  igual entre as saídas válidas da coleção no degrau acima.
- Float: cada entrada é normalizada pela faixa da própria skin
  ((f - min) / (max - min)); a média volta para a faixa de cada saída.
- StatTrak: a saída só vale se a versão StatTrak dela existir no catálogo.
- Revenda: o líquido desconta a taxa da Steam (`portfolio.net_proceeds`).

Contrato de Ocultos (desde a atualização de outubro de 2025): 5 itens
Ocultos (Covert) viram 1 faca ou luva do sorteio raro da coleção de um
deles (`lodout.tradeup_raros`). Cada coleção leva n/5 da chance, dividida
por igual entre as entradas da lista dela (cada fase do Doppler e afins é
uma entrada). StatTrak dá só faca StatTrak (não existe luva StatTrak); a
coleção sem sorteio raro, ou só de luvas num contrato StatTrak, é recusada
com motivo. Fase sem preço próprio: o anúncio do Mercado não diz a fase,
então a saída fica "sem preço por fase" e fora do valor esperado (o menor
anúncio do nome aparece só como referência).

Nenhum número inventado: saída sem preço fica sem valor e o valor
esperado vira "parcial", com a fatia de chance que ele cobre.
"""
from __future__ import annotations

import math
from typing import Callable, Optional

from lodout import portfolio, tradeup_base, tradeup_raros

MAX_ITENS = 10
MAX_OCULTOS = 5
RARIDADE_OCULTO = 5
TAXA = portfolio.STEAM_FEE
# Nomes das raridades como o site já usa (raridade.py), por índice.
RARIDADES_PT = ("Nível Consumidor", "Nível Industrial", "Nível Militar",
                "Restrito", "Secreto", "Oculto", "Contrabandeado")
# Em inglês, os nomes oficiais (o dicionário geral traduz "Secreto" pelo
# contexto das recompensas, que é outro).
RARIDADES_EN = ("Consumer Grade", "Industrial Grade", "Mil-Spec Grade",
                "Restricted", "Classified", "Covert", "Contraband")


def nome_raridade(nome_pt: str) -> str:
    """Nome da raridade no idioma da visita."""
    from lodout.public_site import i18n
    if nome_pt in RARIDADES_PT and i18n.ingles():
        return RARIDADES_EN[RARIDADES_PT.index(nome_pt)]
    return nome_pt

# (nome no Mercado, início, fim) -- o fim é exclusivo, menos no último.
DESGASTES = (
    ("Factory New", 0.0, 0.07),
    ("Minimal Wear", 0.07, 0.15),
    ("Field-Tested", 0.15, 0.38),
    ("Well-Worn", 0.38, 0.45),
    ("Battle-Scarred", 0.45, 1.0),
)
DESGASTES_PT = {
    "Factory New": "Nova de Fábrica", "Minimal Wear": "Pouco Usada",
    "Field-Tested": "Testada em Campo", "Well-Worn": "Bem Desgastada",
    "Battle-Scarred": "Veterana de Guerra"}
_EPS = 1e-6


def desgaste_do_nome(nome: str) -> "str | None":
    for d, _lo, _hi in DESGASTES:
        if (nome or "").rstrip().endswith(f"({d})"):
            return d
    return None


def desgaste_do_float(f: float) -> str:
    for d, _lo, hi in DESGASTES[:-1]:
        if f < hi:
            return d
    return DESGASTES[-1][0]


def nome_mercado(nome_base: str, desgaste: str, stattrak: bool) -> str:
    return f"{'StatTrak™ ' if stattrak else ''}{nome_base} ({desgaste})"


def faixa_do_item(nome: str, base: "dict | None" = None
                  ) -> "tuple[float, float] | None":
    """Floats possíveis para ESTE nome: a faixa da skin cortada pelo
    desgaste do nome. None se o desgaste não cabe na faixa da skin."""
    info = tradeup_base.skin(nome, base=base)
    d = desgaste_do_nome(nome)
    if not info or d is None or info.get("float_min") is None:
        return None
    _n, lo, hi = next(x for x in DESGASTES if x[0] == d)
    a, b = max(lo, info["float_min"]), min(hi, info["float_max"])
    if a >= b:
        return None
    return a, b


def float_inicial(nome: str, base: "dict | None" = None) -> "float | None":
    """O meio do desgaste escolhido (dentro da faixa da skin)."""
    faixa = faixa_do_item(nome, base)
    if faixa is None:
        return None
    return round((faixa[0] + faixa[1]) / 2, 4)


def ajustar_float(nome: str, valor: "float | None",
                  base: "dict | None" = None) -> "tuple[float | None, bool]":
    """(float usado, ajustado?). Fora do desgaste do nome, encosta na borda."""
    faixa = faixa_do_item(nome, base)
    if faixa is None:
        return None, False
    if valor is None or not math.isfinite(valor):
        return float_inicial(nome, base), False
    a, b = faixa
    topo = b if b >= 1.0 else b - _EPS
    if valor < a:
        return round(a, 6), True
    if valor > topo:
        return round(topo, 6), True
    return valor, False


def maximo_para(raridade: "int | None") -> int:
    """Itens do contrato: 5 para Ocultos (faca/luva), 10 nos outros."""
    return MAX_OCULTOS if raridade == RARIDADE_OCULTO else MAX_ITENS


def maximo_do_primeiro(entradas: "list[dict]", base: "dict | None" = None) -> int:
    """Tamanho do contrato pelo primeiro item que pode entrar."""
    for e in entradas:
        nome = (e.get("nome") or "").strip()
        if not motivo_inelegivel(nome, base):
            return maximo_para((tradeup_base.skin(nome, base=base) or {}).get("raridade"))
    return MAX_ITENS


def motivo_inelegivel(nome: str, base: "dict | None" = None,
                      raros: "dict | None" = None) -> "str | None":
    """Por que este item não entra (texto em português), ou None."""
    info = tradeup_base.skin(nome, base=base)
    if info is None:
        return "Este item não está em nenhuma coleção de trade-up."
    if info["raridade"] is None:
        return "A raridade deste item não é conhecida nos arquivos do jogo."
    if info["raridade"] > RARIDADE_OCULTO:
        return "Itens Contrabando não têm raridade acima para trocar."
    if info["raridade"] == RARIDADE_OCULTO:
        col = info["colecoes"][0]
        if tradeup_raros.sorteio(col, False, base=raros) is None:
            return ("A coleção deste Oculto não tem sorteio de faca ou luva, "
                    "então ele não entra no trade-up.")
        if (info["versao"] == "stattrak"
                and tradeup_raros.sorteio(col, True, base=raros) is None):
            return ("A coleção deste Oculto só sorteia luvas, e não existe "
                    "luva StatTrak™.")
    if desgaste_do_nome(nome) is None or faixa_do_item(nome, base) is None:
        return "Este desgaste não existe para esta skin."
    return None


def _saidas_validas(colecao: str, raridade: int, stattrak: bool,
                    existe_fn: Callable[[str], bool],
                    base: "dict | None") -> "list[dict]":
    saidas = tradeup_base.saidas(colecao, raridade, base=base)
    if not stattrak:
        return saidas
    return [s for s in saidas
            if any(existe_fn(nome_mercado(s["nome"], d, True))
                   for d, _a, _b in DESGASTES)]


def montar(entradas: "list[dict]", existe_fn: Callable[[str], bool],
           base: "dict | None" = None, raros: "dict | None" = None
           ) -> "tuple[list[dict], list[dict]]":
    """Valida a lista na ordem: (aceitos, recusados). O primeiro aceito
    define raridade e versão; cada recusado traz `motivo`."""
    aceitos: "list[dict]" = []
    recusados: "list[dict]" = []
    ref: "dict | None" = None
    for e in entradas:
        nome = (e.get("nome") or "").strip()
        motivo = motivo_inelegivel(nome, base, raros)
        info = tradeup_base.skin(nome, base=base) if not motivo else None
        if info and ref is not None:
            if info["raridade"] != ref["raridade"]:
                motivo = ("Raridade diferente do primeiro item: todos "
                          "precisam ser {r}.")
            elif (info["versao"] == "stattrak") != (ref["versao"] == "stattrak"):
                if "souvenir" in (info["versao"], ref["versao"]):
                    motivo = ("Souvenir não mistura com StatTrak™: o "
                              "contrato segue a versão do primeiro item.")
                else:
                    motivo = ("Não dá para misturar StatTrak e normal: siga "
                              "a versão do primeiro item.")
        if info and not motivo and info["raridade"] != RARIDADE_OCULTO:
            colecao = info["colecoes"][0]
            if not _saidas_validas(colecao, info["raridade"],
                                   info["versao"] == "stattrak",
                                   existe_fn, base):
                motivo = ("A coleção deste item não tem saída em StatTrak "
                          "no catálogo." if info["versao"] == "stattrak"
                          else "A coleção deste item não tem degrau acima.")
        limite = maximo_para(ref["raridade"] if ref is not None else None)
        if len(aceitos) >= limite and not motivo:
            motivo = ("O contrato de Ocultos já tem 5 itens."
                      if limite == MAX_OCULTOS else "O contrato já tem 10 itens.")
        if motivo:
            recusados.append({
                "nome": nome, "motivo": motivo,
                "raridade_ref": (RARIDADES_PT[ref["raridade"]]
                                 if ref is not None else "")})
            continue
        if ref is None:
            ref = info
        f, ajustado = ajustar_float(nome, e.get("float"), base)
        aceitos.append({
            "nome": nome,
            "nome_base": info["nome_base"],
            "colecao": info["colecoes"][0],
            "raridade": info["raridade"],
            "raridade_nome": RARIDADES_PT[info["raridade"]],
            "stattrak": info["versao"] == "stattrak",
            "souvenir": info["versao"] == "souvenir",
            "float": f,
            "float_ajustado": ajustado,
            "faixa_skin": (info["float_min"], info["float_max"]),
            "faixa": faixa_do_item(nome, base),
            "preco": e.get("preco"),
            "preco_ts": e.get("preco_ts"),
            "preco_editado": bool(e.get("preco_editado")),
        })
    return aceitos, recusados


def _normalizado(f: float, lo: float, hi: float) -> float:
    if hi <= lo:
        return 0.0
    return min(1.0, max(0.0, (f - lo) / (hi - lo)))


def tetos_de_float(aceitos: "list[dict]", saida: dict) -> "list[dict]":
    """Float que os itens não podem passar para a saída vir num desgaste
    melhor (`melhora`) ou não piorar (27/12). É a conta da saída ao contrário:
    a média normalizada precisa ficar abaixo de (fim do desgaste - mín) /
    (máx - mín), e cada item é trazido de volta para a faixa da própria skin.

    Com uma skin só, o limite vale para o float médio. Com várias, é por item:
    se todos ficam abaixo do seu, a média também fica."""
    lo, hi, atual = saida["float_min"], saida["float_max"], saida.get("desgaste")
    if lo is None or hi is None or hi <= lo or atual is None:
        return []
    skins: "dict[str, tuple[float, float]]" = {}
    for a in aceitos:
        skins.setdefault(a["nome_base"], a["faixa_skin"])
    ordem = [d for d, _a, _b in DESGASTES]
    i = ordem.index(atual)
    out = []
    # O melhor desgaste mais perto que a skin tem, depois o atual.
    for j in (i - 1, i):
        if j < 0 or DESGASTES[j][2] <= lo or DESGASTES[j][2] >= hi:
            continue        # não existe nesta skin, ou qualquer float serve
        media = (DESGASTES[j][2] - lo) / (hi - lo)
        itens = []
        for nome, (a, b) in skins.items():
            teto = math.floor((a + media * (b - a)) * 1e4 + 1e-6) / 1e4
            if teto <= a:
                break       # arredondado, não sobra float possível
            itens.append({"nome_base": nome, "teto": teto})
        else:
            out.append({"desgaste": ordem[j], "desgaste_pt": DESGASTES_PT[ordem[j]],
                        "melhora": j < i, "itens": itens})
    return out


def calcular(aceitos: "list[dict]", existe_fn: Callable[[str], bool],
             precos_fn: Callable[[list], dict],
             base: "dict | None" = None,
             raros: "dict | None" = None) -> "dict | None":
    """Resultado do contrato com exatamente 10 itens aceitos (senão None).

    `precos_fn(nomes)` -> {nome: (preço em reais, ts)} dos que têm preço.
    Com o primeiro item Oculto, o contrato é de 5 e a saída é faca/luva."""
    if aceitos and aceitos[0]["raridade"] == RARIDADE_OCULTO:
        return calcular_raro(aceitos, precos_fn, raros=raros)
    if len(aceitos) != MAX_ITENS:
        return None
    raridade = aceitos[0]["raridade"]
    st = aceitos[0]["stattrak"]
    media = sum(_normalizado(a["float"], *a["faixa_skin"])
                for a in aceitos) / MAX_ITENS

    por_colecao: "dict[str, int]" = {}
    for a in aceitos:
        por_colecao[a["colecao"]] = por_colecao.get(a["colecao"], 0) + 1

    saidas: "dict[str, dict]" = {}
    for colecao, n in por_colecao.items():
        validas = _saidas_validas(colecao, raridade, st, existe_fn, base)
        for s in validas:
            reg = saidas.setdefault(s["nome"], {
                "nome_base": s["nome"], "colecao": colecao, "chance": 0.0,
                "float_min": s["float_min"], "float_max": s["float_max"]})
            reg["chance"] += (n / MAX_ITENS) / len(validas)

    nomes = []
    for reg in saidas.values():
        f = reg["float_min"] + media * (reg["float_max"] - reg["float_min"])
        reg["float"] = round(f, 6)
        reg["desgaste"] = desgaste_do_float(f)
        reg["tetos"] = tetos_de_float(aceitos, reg)
        reg["nome"] = nome_mercado(reg["nome_base"], reg["desgaste"], st)
        nomes.append(reg["nome"])
    precos = precos_fn(nomes) or {}

    resumo = _resumir(aceitos, saidas.values(), precos)
    resumo.update({
        "modo": "normal",
        "raridade_saida": RARIDADES_PT[raridade + 1],
        "stattrak": st,
        "media_normalizada": round(media, 6),
        "colecoes": por_colecao,
    })
    return resumo


def _resumir(aceitos: "list[dict]", saidas, precos: dict) -> dict:
    """Preço, líquido e resultado de cada saída e o resumo do contrato.
    Saída com `fase` não usa o preço do nome (ele não separa a fase):
    fica sem preço e guarda o do nome como `preco_referencia`."""
    custo_ok = all(isinstance(a["preco"], (int, float)) and a["preco"] > 0
                   for a in aceitos)
    custo = round(sum(a["preco"] for a in aceitos), 2) if custo_ok else None

    lista = []
    for reg in saidas:
        p = precos.get(reg["nome"])
        tem = bool(p and p[0] and p[0] > 0)
        reg["preco_referencia"] = reg["preco_referencia_ts"] = None
        if tem and reg.get("fase"):
            reg["preco_referencia"] = round(float(p[0]), 2)
            reg["preco_referencia_ts"] = p[1]
            tem = False
        if tem:
            reg["preco"] = round(float(p[0]), 2)
            reg["preco_ts"] = p[1]
            reg["liquido"] = round(portfolio.net_proceeds(reg["preco"]), 2)
        else:
            reg["preco"] = reg["preco_ts"] = reg["liquido"] = None
        reg["resultado"] = (round(reg["liquido"] - custo, 2)
                            if reg["liquido"] is not None and custo is not None
                            else None)
        lista.append(reg)
    lista.sort(key=lambda r: (-r["chance"], r["nome"], r.get("fase") or ""))

    com_preco = [r for r in lista if r["liquido"] is not None]
    cobertura = sum(r["chance"] for r in com_preco)
    sem_preco = 1.0 - cobertura if lista else 0.0
    parcial = sem_preco > 1e-9
    valor_esperado = round(sum(r["chance"] * r["liquido"] for r in com_preco), 2)
    lucro = None
    if custo is not None:
        lucro = sum(r["chance"] for r in com_preco if r["liquido"] > custo)
    melhor = max(com_preco, key=lambda r: r["liquido"]) if com_preco else None
    pior = min(com_preco, key=lambda r: r["liquido"]) if com_preco else None
    return {
        "saidas": lista,
        "custo": custo,
        "valor_esperado": valor_esperado if com_preco else None,
        "parcial": parcial,
        "cobertura": cobertura,
        "chance_sem_preco": sem_preco if parcial else 0.0,
        "chance_fase": sum(r["chance"] for r in lista if r.get("fase")),
        "resultado_esperado": (round(valor_esperado - custo, 2)
                               if custo is not None and com_preco and not parcial
                               else None),
        "chance_lucro": lucro,
        "melhor": melhor,
        "pior": pior,
    }


def nome_mercado_raro(nome_base: str, desgaste: "str | None",
                      stattrak: bool) -> str:
    """"★ Bayonet | Fade" -> "★ StatTrak™ Bayonet | Fade (Factory New)".
    Faca sem acabamento ("★ Bayonet") não tem desgaste no nome."""
    nome = nome_base
    if stattrak:
        nome = ("★ StatTrak™ " + nome[2:]) if nome.startswith("★ ") \
            else "StatTrak™ " + nome
    return f"{nome} ({desgaste})" if desgaste else nome


def calcular_raro(aceitos: "list[dict]", precos_fn: Callable[[list], dict],
                  raros: "dict | None" = None) -> "dict | None":
    """Contrato de 5 Ocultos -> faca ou luva (None sem os 5)."""
    if len(aceitos) != MAX_OCULTOS:
        return None
    st = aceitos[0]["stattrak"]
    media = sum(_normalizado(a["float"], *a["faixa_skin"])
                for a in aceitos) / MAX_OCULTOS
    por_colecao: "dict[str, int]" = {}
    for a in aceitos:
        por_colecao[a["colecao"]] = por_colecao.get(a["colecao"], 0) + 1

    saidas: "dict[tuple, dict]" = {}
    for colecao, n in por_colecao.items():
        lista = tradeup_raros.sorteio(colecao, st, base=raros) or []
        for r in lista:
            reg = saidas.setdefault((r["nome"], r["fase"]), {
                "nome_base": r["nome"], "fase": r["fase"], "tipo": r["tipo"],
                "colecao": colecao, "chance": 0.0,
                "float_min": r["float_min"], "float_max": r["float_max"]})
            reg["chance"] += (n / MAX_OCULTOS) / len(lista)

    for reg in saidas.values():
        if reg["float_min"] is None:
            reg["float"] = reg["desgaste"] = None
        else:
            f = reg["float_min"] + media * (reg["float_max"] - reg["float_min"])
            reg["float"] = round(f, 6)
            reg["desgaste"] = desgaste_do_float(f)
        reg["tetos"] = tetos_de_float(aceitos, reg)
        reg["nome"] = nome_mercado_raro(reg["nome_base"], reg["desgaste"], st)
    precos = precos_fn(sorted({r["nome"] for r in saidas.values()})) or {}
    resumo = _resumir(aceitos, saidas.values(), precos)
    # Até ~125 saídas de chance parecida: na mesma chance, as com preço
    # (da mais valiosa para a menos) vêm antes das sem preço.
    resumo["saidas"].sort(key=lambda r: (-round(r["chance"], 12),
                                         -(r["liquido"] if r["liquido"] is not None else -1),
                                         r["nome"], r.get("fase") or ""))
    resumo.update({
        "modo": "raro",
        "raridade_saida": None,
        "stattrak": st,
        "media_normalizada": round(media, 6),
        "colecoes": por_colecao,
        "tem_luva": any(r["tipo"] == "luva" for r in resumo["saidas"]),
    })
    return resumo


# ---------------------------------------------------------------------------
# Atalhos da montagem (lista de entradas como na URL)
# ---------------------------------------------------------------------------

def aplicar_acao(entradas: "list[dict]", acao: str,
                 adicionar: "str | None" = None,
                 maximo: int = MAX_ITENS) -> "list[dict]":
    """Duplicar, completar os 10, remover ou adicionar. Ação inválida
    devolve a lista como estava."""
    itens = [dict(e) for e in entradas]
    tipo, _sep, arg = (acao or "").partition(":")
    if tipo == "add" and adicionar:
        itens.append({"nome": adicionar})
        return itens[:MAX_ITENS * 2]
    try:
        k = int(arg)
    except ValueError:
        return itens
    if not 0 <= k < len(itens):
        return itens
    if tipo == "dup":
        itens.insert(k + 1, dict(itens[k]))
    elif tipo == "completar":
        while len(itens) < maximo:
            itens.append(dict(itens[k]))
    elif tipo == "remover":
        itens.pop(k)
    return itens[:MAX_ITENS * 2]


def ler_numero(bruto: "str | None", maximo: float) -> Optional[float]:
    """"1.234,56", "1234.56" ou "0,15" -> float; vazio ou inválido -> None."""
    s = (bruto or "").strip().replace(" ", "")
    if not s or len(s) > 20:
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") \
            else s.replace(",", "")
    else:
        s = s.replace(",", ".")
    try:
        v = float(s)
    except ValueError:
        return None
    if not math.isfinite(v) or v < 0 or v > maximo:
        return None
    return v
