"""Variação do preço por período e faixa de desgaste (26/12).

Só apresentação, com dado já guardado: nenhuma consulta de rede e nada disto
entra na nota. A porcentagem descreve o que já aconteceu; não é previsão.
"""
from __future__ import annotations

import time
from datetime import date, datetime

from lodout import tradeup_base, tradeup_raros
from lodout.public_site import fmt, tradeup

_DIA = 86400.0
# O último preço precisa ser recente e tem de haver um preço perto do começo
# do período: com 12 dias de histórico, "90 dias" não teria sentido.
_FIM_MAX_DIAS = 3.0


def _folga(dias: int) -> float:
    return max(1.5, dias * 0.1)


def _ts(valor) -> "float | None":
    """Hora em segundos; registros antigos guardam a data por extenso."""
    try:
        return float(valor)
    except (TypeError, ValueError):
        pass
    try:
        return datetime.fromisoformat(str(valor).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def serie_do_periodo(hist: "list[dict]", dias: int,
                     agora: "float | None" = None) -> "list[dict]":
    """Pontos do período, começando no preço mais perto do primeiro dia.
    [] quando o histórico guardado não cobre o período.

    O período conta do ÚLTIMO preço, e não da hora em que a página abre
    (01/01/2027): contando de agora, à noite o começo pulava um dia e a
    porcentagem mudava sozinha, sem preço novo, e não batia com /mercado."""
    agora = time.time() if agora is None else agora
    pontos = sorted(
        ({"ts": _ts(p.get("ts")), "price": float(p["price"])}
         for p in hist or [] if _ts(p.get("ts")) and p.get("price")),
        key=lambda p: p["ts"])
    if len(pontos) < 2 or agora - pontos[-1]["ts"] > _FIM_MAX_DIAS * _DIA:
        return []
    corte = pontos[-1]["ts"] - dias * _DIA
    inicio = min(range(len(pontos)), key=lambda i: abs(pontos[i]["ts"] - corte))
    if abs(pontos[inicio]["ts"] - corte) > _folga(dias) * _DIA:
        return []
    serie = pontos[inicio:]
    return serie if len(serie) >= 2 else []


def variacao_pct(hist: "list[dict]", dias: int,
                 agora: "float | None" = None) -> "float | None":
    """Variação em % (escala 0 a 100) do começo do período até o último
    preço; None sem histórico que cubra o período."""
    serie = serie_do_periodo(hist, dias, agora)
    if not serie:
        return None
    return round((serie[-1]["price"] / serie[0]["price"] - 1) * 100, 1)


def _dia_do_valor(com_preco: "list[tuple[float, date]]", valor: float) -> date:
    """O primeiro dia da última sequência seguida com esse preço."""
    i = max(k for k, (p, _) in enumerate(com_preco) if p == valor)
    while i and com_preco[i - 1][0] == valor:
        i -= 1
    return com_preco[i][1]


def extremos(pontos: "list[dict]", dias: int, agora: "float | None" = None,
             visto_em: "float | None" = None) -> "dict | None":
    """Menor e maior preço do período, com o dia de cada um (29/12).

    `pontos`: 1 por dia (notas_historico.historico_combinado). A foto do dia
    repete o último preço quando a coleta não traz um novo; por isso o valor
    repetido em dias seguidos fica com o PRIMEIRO deles, e o preço atual nunca
    ganha data depois de `visto_em` (a hora em que ele foi visto). `desde` só vem quando o histórico guardado
    começa depois do período pedido: aí a página não pode dizer "90 dias"."""
    com_preco = sorted(((float(p["price"]), date.fromisoformat(p["day"]))
                        for p in pontos or [] if p.get("price")), key=lambda p: p[1])
    if not com_preco:
        return None
    if visto_em:
        dia_visto = datetime.fromtimestamp(float(visto_em), tz=fmt.FUSO_BR).date()
        atual, repetidos = com_preco[-1][0], 0
        while com_preco and com_preco[-1][0] == atual and com_preco[-1][1] > dia_visto:
            com_preco.pop()
            repetidos += 1
        if repetidos and (atual, dia_visto) not in com_preco:
            com_preco.append((atual, dia_visto))
            com_preco.sort(key=lambda p: p[1])
    menor, maior = min(p for p, _ in com_preco), max(p for p, _ in com_preco)
    primeiro = min(d for _, d in com_preco)
    corte = datetime.fromtimestamp(
        (time.time() if agora is None else agora) - dias * _DIA, tz=fmt.FUSO_BR).date()
    return {"min": menor, "min_dia": _dia_do_valor(com_preco, menor),
            "max": maior, "max_dia": _dia_do_valor(com_preco, maior),
            "n": len({d for _, d in com_preco}),
            "desde": primeiro if (primeiro - corte).days > _folga(dias) else None}


def _faixa_da_skin(nome: str) -> "tuple[float, float] | None":
    base = tradeup_base.nome_base(nome)
    if not base.startswith("★"):
        reg = tradeup_base.skin(nome)
        if reg and reg["float_min"] is not None and reg["float_max"] is not None:
            return float(reg["float_min"]), float(reg["float_max"])
        return None
    # "★ StatTrak™ Karambit | Fade": a estrela vem antes da versão.
    alvo = base.replace("★ StatTrak™ ", "★ ", 1)
    faixas = {(float(e[2]), float(e[3]))
              for lista in (tradeup_raros.carregar().get("listas") or {}).values()
              for e in lista
              if e[0] == alvo and e[2] is not None and e[3] is not None}
    # Fases com faixas diferentes: não dá para dizer uma só.
    return next(iter(faixas)) if len(faixas) == 1 else None


def faixa_de_desgaste(nome: str) -> "dict | None":
    """Faixa de float em que a skin existe, pelos arquivos do jogo, cortada
    nos desgastes, com o do item marcado. None sem dado ou sem desgaste."""
    atual = tradeup.desgaste_do_nome(nome)
    faixa = _faixa_da_skin(nome) if atual else None
    if not faixa or faixa[1] <= faixa[0]:
        return None
    menor, maior = faixa
    trechos = []
    for desgaste, ini, fim in tradeup.DESGASTES:
        a, b = max(ini, menor), min(fim, maior)
        if b - a > 1e-9:
            trechos.append({
                "desgaste": desgaste, "atual": desgaste == atual,
                "x": round(a * 200, 1), "w": round(max((b - a) * 200 - 1.5, 1.5), 1)})
    if not any(t["atual"] for t in trechos):
        return None
    return {"min": menor, "max": maior, "trechos": trechos}
