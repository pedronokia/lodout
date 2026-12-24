"""Replay e avaliação da nota com o livro de ofertas gravado por dia.

Serve ao experimento `plans/experimento-liquidez-fila.md`: recalcular a nota
de um dia passado com cada variante de regra de liquidez (spread + book) e
comparar com o preço N dias depois, em vez de esperar N dias por variante.

`notas_do_dia` usa o MESMO caminho do scan ao vivo (`scan_engine.scan_item`
com `fonte="csmarket"`), alimentado pelo contexto do dia gravado em
`fonte_csmarket` (`livro_diario.sqlite3`). Não faz rede e não toca no scan
publicado: o contexto e a régua de liquidez só mudam dentro do processo do
replay. Em produção, `signals._REGUA_LIQUIDEZ` fica None (nada muda).
"""
from __future__ import annotations

import statistics
import time
from datetime import datetime, timezone

from lodout import fonte_csmarket, scan_engine, signals

# Variantes de régua para spread/book (planos V0-V4 do experimento).
# Assinatura: (fator, pontos, volume_24h, media_volume) -> pontos.
REGUAS = {
    "V1": lambda fator, pontos, v24, _media: (
        pontos if (v24 or 0) >= 5 else 0.0),
    "V2": lambda fator, pontos, v24, _media: (
        pontos if (v24 or 0) >= 1 else 0.0),
    "V3": lambda fator, pontos, v24, _media: (
        pontos * min(1.0, (v24 or 0) / 10.0)),
    "V4": lambda fator, pontos, _v24, media: (
        pontos if (media or 0) >= 1 else 0.0),
}


def notas_do_dia(dia: str, nomes: "list[str]",
                 categoria_por_nome: "dict[str, str] | None" = None,
                 regua=None) -> dict:
    """{nome: resultado do scan} para um dia 'AAAA-MM-DD', sem rede.

    `categoria_por_nome` alimenta `pump_risk` por evento da Valve (mesma
    `category` que o worker passa). `regua` é uma das `REGUAS` (ou None para
    o comportamento atual, V0). Itens sem dado naquele dia ficam de fora,
    como acontece ao vivo.

    Só usa o que já existia no dia (24/12): vendas até a véspera e a série de
    volume até o fim do dia. Não grava nada. O histórico entra em dia, sem o
    atraso de até 7 dias da renovação semanal; por isso a nota pode diferir da
    que o site mostrou."""
    ctx = fonte_csmarket.contexto_do_dia(dia)
    if not ctx:
        return {}
    contexto_antes = dict(fonte_csmarket._CONTEXTO)
    fim_do_dia = _dia_ts(dia) + 86400
    fonte_csmarket._CONTEXTO.clear()
    fonte_csmarket._CONTEXTO.update(ctx)
    anterior = signals._REGUA_LIQUIDEZ
    if regua is not None:
        signals._REGUA_LIQUIDEZ = regua
    out = {}
    try:
        for nome in nomes:
            try:
                r = scan_engine.scan_item(
                    nome, category=(categoria_por_nome or {}).get(nome),
                    fonte="csmarket", persistir_historico=False,
                    volume_history=[v for v in signals.load_item_volume(nome)
                                    if float(v.get("ts") or 0) < fim_do_dia])
            except Exception:
                continue
            if r:
                out[nome] = r
    finally:
        signals._REGUA_LIQUIDEZ = anterior
        fonte_csmarket._CONTEXTO.clear()
        fonte_csmarket._CONTEXTO.update(contexto_antes)
    return out


# ── Avaliação: nota do dia × preço N dias depois ──────────────────────


def _dia_ts(dia: str) -> float:
    return datetime.strptime(dia, "%Y-%m-%d").replace(
        tzinfo=timezone.utc).timestamp()


def _mediana_ate(serie: "list[tuple]", dia: str) -> "float | None":
    """Mediana do último dia <= dia (a série vem ordenada por dia)."""
    valor = None
    for d, mediana, _volume in serie:
        if d <= dia:
            valor = mediana
        else:
            break
    return valor


def _mediana_apos(serie: "list[tuple]", ts: float) -> "float | None":
    """Mediana do primeiro dia cujo dia >= o timestamp dado."""
    alvo = time.strftime("%Y-%m-%d", time.gmtime(ts))
    for d, mediana, _volume in serie:
        if d >= alvo:
            return mediana
    return None


def _ranks(valores: "list[float]") -> "list[float]":
    """Posições 1..n, com a média das posições para valores empatados."""
    ordem = sorted(range(len(valores)), key=lambda i: valores[i])
    ranks = [0.0] * len(valores)
    i = 0
    while i < len(valores):
        j = i
        while j + 1 < len(valores) and valores[ordem[j + 1]] == valores[ordem[i]]:
            j += 1
        media = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[ordem[k]] = media
        i = j + 1
    return ranks


def _spearman(pares: "list[tuple[float, float]]") -> "float | None":
    """Correlação de Spearman entre as notas e os retornos (None se poucos
    pares ou se uma das séries é constante)."""
    if len(pares) < 3:
        return None
    xs = _ranks([p[0] for p in pares])
    ys = _ranks([p[1] for p in pares])
    n = len(pares)
    mx = sum(xs) / n
    my = sum(ys) / n
    numerador = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den_x = sum((x - mx) ** 2 for x in xs) ** 0.5
    den_y = sum((y - my) ** 2 for y in ys) ** 0.5
    if not den_x or not den_y:
        return None
    return numerador / (den_x * den_y)


def avaliar(notas_por_dia: dict, horizonte_dias: int = 30) -> dict:
    """Métricas do experimento para um conjunto de dias já recalculados.

    `notas_por_dia` = {dia 'AAAA-MM-DD': {nome: resultado do scan}}.
    Retorno = (mediana do dia+N - mediana do dia) / mediana do dia, usando o
    histórico diário de vendas do CSMarketAPI. Não prevê futuro: mede o que
    a nota daquele dia teria acertado depois."""
    pares = []            # (score, retorno, is_container)
    top_retornos = []     # retornos dos itens do Top 20 de cada dia
    for dia, resultados in notas_por_dia.items():
        if not resultados:
            continue
        futuro_ts = _dia_ts(dia) + horizonte_dias * 86400
        for nome, r in resultados.items():
            serie = fonte_csmarket.vendas(nome)
            if not serie:
                continue
            base = _mediana_ate(serie, dia)
            futuro = _mediana_apos(serie, futuro_ts)
            if not base or base <= 0 or futuro is None:
                continue
            retorno = (futuro - base) / base
            pares.append((r.get("score") or 0, retorno,
                          bool(r.get("is_container"))))
            r["_retorno_replay"] = retorno
        top = sorted(resultados.values(),
                     key=lambda r: -(r.get("score") or 0))[:20]
        top_retornos.extend(r["_retorno_replay"] for r in top
                            if "_retorno_replay" in r)
    skins = [(s, r) for s, r, c in pares if not c]
    containers = [(s, r) for s, r, c in pares if c]
    return {
        "itens_dias": len(pares),
        "spearman": _spearman([(s, r) for s, r, _c in pares]),
        "spearman_skins": _spearman(skins),
        "spearman_containers": _spearman(containers),
        "top20_mediana_retorno": (statistics.median(top_retornos)
                                  if top_retornos else None),
        "top20_itens": len(top_retornos),
    }


def avaliar_variantes(dias: "list[str]", nomes: "list[str]",
                      horizonte_dias: int = 30,
                      split_seed: "int | None" = None) -> dict:
    """Métricas por variante (V0..V4), no MESMO dado, para os `dias`.

    Com `split_seed`, separa os itens em calibração/confirmação por ITEM
    (`score_backtest.split_itens`, 70/30 estratificado por container) e
    devolve as duas avaliações. O número que se reporta é o da confirmação,
    e a variante escolhida só é medida nela UMA vez."""
    grupos = {"todos": nomes}
    if split_seed is not None:
        from lodout import score_backtest
        itens = [{"name": n,
                  "is_container": (" Case" in n or "Capsule" in n
                                   or "Autograph" in n)} for n in nomes]
        cal, conf = score_backtest.split_itens(itens, seed=split_seed)
        grupos = {"calibracao": [i["name"] for i in cal],
                  "confirmacao": [i["name"] for i in conf]}
    out = {}
    for grupo, lista in grupos.items():
        variantes = {"V0": None, **REGUAS}
        for nome_regua, regua in variantes.items():
            notas = {dia: notas_do_dia(dia, lista, regua=regua)
                     for dia in dias}
            out.setdefault(grupo, {})[nome_regua] = avaliar(
                notas, horizonte_dias)
    return out
