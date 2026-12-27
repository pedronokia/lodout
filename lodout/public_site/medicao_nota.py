"""A nota separa os itens DENTRO do mesmo dia? (27/12, ok do usuário)

O teste para a frente junta todos os dias numa conta só: um dia em que o
mercado inteiro caiu pesa contra a nota (ou a favor) sem ela ter nada com
isso. Aqui cada dia é medido sozinho e só depois vem a média, como fazem as
ferramentas abertas de avaliação de fatores (Alphalens, lido em 27/12):
  - acerto do dia: Spearman nota x retorno só entre os itens daquele dia;
  - vantagem: mediana dos 20 de maior nota menos a mediana de todos no dia;
  - as mesmas 20 vagas escolhidas por regras simples, sem nota nenhuma. Se a
    nota não ganha delas, ela não acrescenta;
  - troca do Top 20 de um dia para o outro.

Só mede: nenhuma nota, peso ou ordem usa isto. Aparece no /admin e no
/admin/saude, nunca no /api/health público. Dias seguidos dividem quase a
mesma janela de preço: `janelas` diz quantos períodos independentes existem.
"""
from __future__ import annotations

import statistics
import zlib

from lodout import score_backtest

VAGAS = 20
MIN_ITENS_DIA = 40
_DIA = 86400
_FOLGA = 3 * _DIA
REGRAS = ("nota", "mais_vendidos", "mais_baratos", "mais_caros",
          "mais_cairam_30d", "mais_subiram_30d")


def _antes(serie, ts: float, dias: float = 5):
    """Último ponto da série até `ts`, com no máximo `dias` de idade."""
    achado = None
    for p in serie or ():
        if p[0] > ts:
            break
        achado = p
    return achado if achado and ts - achado[0] <= dias * _DIA else None


def _pistas(serie, ts: float) -> dict:
    """O que se sabia do item na hora da nota: nunca olha depois de `ts`."""
    agora = _antes(serie, ts)
    if not agora:
        return {}
    out = {"mais_baratos": -agora[1], "mais_caros": agora[1]}
    vendas = [p[2] for p in serie if ts - 7 * _DIA < p[0] <= ts]
    if sum(vendas):
        out["mais_vendidos"] = sum(vendas)
    # A queda é medida até 3 dias ANTES da nota: o preço do dia é a base do
    # retorno, e um preço baixo por acaso contaria duas vezes (o item entraria
    # como "caiu" e depois "subiria" só por voltar ao normal). No ensaio de
    # 27/12, sem essa folga, a regra parecia melhor do que é.
    recente, velho = _antes(serie, ts - _FOLGA), _antes(serie, ts - _FOLGA - 30 * _DIA)
    if recente and velho:
        var = recente[1] / velho[1] - 1
        out.update(mais_cairam_30d=-var, mais_subiram_30d=var)
    return out


def _escolher(linhas: "list[dict]", regra: str) -> "list[dict]":
    com = [r for r in linhas if r["_p"].get(regra) is not None]
    # Empate por um código fixo do nome, não pela ordem alfabética (que
    # juntaria todas as AK-47 nas vagas de nota igual).
    com.sort(key=lambda r: (-r["_p"][regra], zlib.crc32(r["name"].encode())))
    return com[:VAGAS] if len(com) >= 2 * VAGAS else []


def _juntar(dias: "list[dict]", horizonte: int) -> dict:
    ordem = sorted(d["ts"] for d in dias)
    ics = [d["ic"] for d in dias if d["ic"] is not None]
    out = {"dias": len(dias),
           "janelas": max(1, int((ordem[-1] - ordem[0]) // (horizonte * _DIA)) + 1),
           "acerto_medio": round(statistics.mean(ics), 3) if ics else None,
           "dias_acerto_positivo": sum(1 for x in ics if x > 0), "regras": {}}
    for regra in REGRAS:
        v = [d["regras"][regra] for d in dias if regra in d["regras"]]
        if v:
            out["regras"][regra] = {
                "dias": len(v),
                "vantagem_media": round(statistics.mean(x[0] for x in v), 1),
                "dias_a_frente": sum(1 for x in v if x[0] > 0),
                "cobriu_taxa_pct": round(statistics.mean(x[1] for x in v))}
    return out


def medir(linhas: "list[dict]", series: dict, horizonte: int) -> dict:
    """`linhas`: as do teste para a frente (name, score, ts, dia, regua,
    retorno_pct). `series`: {nome: [(ts, preço, vendas)]} em ordem."""
    por_dia: "dict[str, list]" = {}
    for r in linhas:
        por_dia.setdefault(r["dia"], []).append(r)
    dias = []
    for grupo in por_dia.values():
        if len(grupo) < MIN_ITENS_DIA:
            continue
        grupo = [{**r, "_p": {**_pistas(series.get(r["name"]), r["ts"]),
                              "nota": r["score"]}} for r in grupo]
        todos = statistics.median(r["retorno_pct"] for r in grupo)
        regras = {}
        for regra in REGRAS:
            rets = [r["retorno_pct"] for r in _escolher(grupo, regra)]
            if rets:
                regras[regra] = (statistics.median(rets) - todos,
                                 100 * sum(1 for x in rets if x >= 15) / len(rets))
        dias.append({"ts": grupo[0]["ts"], "regua": grupo[0]["regua"], "regras": regras,
                     "ic": score_backtest.spearman([r["score"] for r in grupo],
                                                   [r["retorno_pct"] for r in grupo])})
    if not dias:
        return {}
    out = {**_juntar(dias, horizonte), "por_regua": {}}
    for regua in sorted({d["regua"] for d in dias}):
        out["por_regua"][regua] = _juntar([d for d in dias if d["regua"] == regua], horizonte)
    return out


def troca_top(top_do_dia: "dict[str, set]", regua_do_dia: "dict[str, str]") -> dict:
    """Quantos itens do Top 20 saíram de um dia para o seguinte. Só compara
    dias vizinhos da mesma régua: a troca de régua não é ruído da nota."""
    from datetime import date
    saidas = []
    dias = sorted(top_do_dia)
    for a, b in zip(dias, dias[1:]):
        if ((date.fromisoformat(b) - date.fromisoformat(a)).days == 1
                and regua_do_dia.get(a) == regua_do_dia.get(b)
                and len(top_do_dia[a]) >= 10):
            saidas.append(100 * len(top_do_dia[a] - top_do_dia[b]) / len(top_do_dia[a]))
    if not saidas:
        return {}
    return {"pares_de_dias": len(saidas), "media_pct": round(statistics.mean(saidas)),
            "pior_pct": round(max(saidas))}


def series_com_vendas(desde: str) -> dict:
    """{nome: [(fim do dia UTC, mediana em dólar, vendas)]} já guardados."""
    from lodout import fonte_csmarket
    if not fonte_csmarket._arq_historico().exists():
        return {}
    out: dict = {}
    conn = fonte_csmarket._conectar()
    try:
        for nome, dia, mediana, volume in conn.execute(
                "SELECT nome, dia, mediana, volume FROM vendas WHERE dia >= ? "
                "AND mediana > 0 ORDER BY nome, dia", (desde,)):
            out.setdefault(nome, []).append(
                (fonte_csmarket._dia_ts(dia) + _DIA - 1, float(mediana), int(volume or 0)))
    finally:
        conn.close()
    return out
