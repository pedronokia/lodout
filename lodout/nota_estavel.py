"""Nota mais estável (24/12/2026), DESLIGADA por padrão.

Medido na VM (`manutencao-vm` -> `medir-nota`): em dias normais, cerca de 30%
das notas pulavam mais de 10 pontos de um dia para o outro, quase sempre
porque o spread de UM instante cruzava o limite; e a tendência "dos últimos 7
dias" saía de um histórico renovado 1x por semana. Três partes, sem mudar peso
nem limite nenhum:

- `spread`: vale a mediana dos spreads dos últimos 3 dias com dado;
- `historico`: os dias que o histórico semanal ainda não tem são completados
  com a mediana da listagem diária já guardada;
- `tendencia`: média de 3 dias em cada ponta, em vez de um dia contra outro.

`LODOUT_NOTA_ESTAVEL=1` liga as três no worker; `spread,historico` liga só as
citadas. Muda a nota: só liga com o ok do usuário. As fotos tiradas assim vão
para a régua `nota_estavel` do teste "para a frente".
"""
from __future__ import annotations

import statistics

from lodout._ambiente import ambiente

PARTES = ("spread", "historico", "tendencia")
SPREAD_DIAS = 3
# Dado mais velho que isto não entra na mediana do spread.
SPREAD_MAX_H = 96.0
# Histórico que acaba antes disto não diz a tendência "dos últimos 7 dias".
TENDENCIA_MAX_DIAS = 4
_LIMIAR_PCT = 3.0


def ligada(parte: "str | None" = None) -> bool:
    valor = str(ambiente("NOTA_ESTAVEL", "0") or "").strip().lower()
    partes = set(PARTES) if valor == "1" else {p.strip() for p in valor.split(",")} & set(PARTES)
    return bool(partes) if parte is None else parte in partes


def spread_mediano(pontos: "dict[float, float]") -> "float | None":
    """Mediana dos spreads (em %) dos últimos `SPREAD_DIAS` dados.
    `pontos` = {hora do dado na fonte: spread}. None sem nenhum."""
    ultimos = [pontos[t] for t in sorted(pontos)[-SPREAD_DIAS:]]
    return round(statistics.median(ultimos), 2) if ultimos else None


def tendencia(price_history: "list[dict] | None",
              agora: "float | None" = None) -> "dict | None":
    """{pct, verdict, dias}: média dos 3 últimos dias contra a dos 3 primeiros
    dos últimos 10, ou seja, 7 dias entre os centros. None com menos de 7 dias
    de dado ou com o histórico parado há mais de `TENDENCIA_MAX_DIAS` dias."""
    from lodout import signals
    diario = signals.daily_series(price_history or [], days=10)
    if len(diario) < 7:
        return None
    if agora is not None and agora - diario[-1]["time"] > (TENDENCIA_MAX_DIAS + 1) * 86400:
        return None
    antes = statistics.mean(d["price_median"] for d in diario[:3])
    depois = statistics.mean(d["price_median"] for d in diario[-3:])
    if not antes:
        return None
    pct = (depois / antes - 1) * 100
    return {"pct": round(pct, 2), "dias": len(diario),
            "verdict": ("rising" if pct > _LIMIAR_PCT else
                        "falling" if pct < -_LIMIAR_PCT else "stable")}


def aplicar(verdict: dict, page: "dict | None") -> dict:
    """O veredito com o spread e a tendência estáveis no lugar dos de um dia
    só. Sem nenhuma parte ligada, devolve o mesmo veredito."""
    page = page or {}
    if ligada("spread") and page.get("spread_pct_estavel") is not None:
        from lodout import steam_api
        verdict = {**verdict, **steam_api.veredito_do_spread(page["spread_pct_estavel"])}
    if ligada("tendencia") and page.get("price_history"):
        t = tendencia(page["price_history"], page.get("coletado_em"))
        verdict = {k: v for k, v in verdict.items() if k not in ("trend_pct", "trend_verdict")}
        if t:
            verdict.update(trend_pct=t["pct"], trend_verdict=t["verdict"])
    return verdict
