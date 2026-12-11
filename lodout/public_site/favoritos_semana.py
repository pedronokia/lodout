"""Resumo da semana dos favoritos (Wave 19, Lote 2, 05/12).

Janela fixa de 7 dias, diferente das novidades "desde a última visita"
(`favoritos_novidades`): serve para quem entra todo dia e quer ver a semana.
Para cada favorito: a nota de 7 dias atrás contra a de agora
(`notas_historico`, fotos de todos os itens) e a variação do menor anúncio
no histórico diário do mercado inteiro (`fonte_skinstrack.serie`; o
percentual sai da própria série, então a cotação não entra). Só dado
guardado: nenhuma consulta à Steam. Descreve o passado; não é previsão.
"""
from __future__ import annotations

import time

_DIAS = 7
_MIN_DIAS_PRECO = 5      # menos que isso não é "a semana"
_ESTAVEL_PCT = 1.0


def _nota_antes(nome: str, agora: float) -> "int | None":
    from lodout.public_site import notas_historico
    pontos = notas_historico.serie(nome, _DIAS + 0.5, agora=agora)
    if not pontos or agora - pontos[0]["ts"] < (_DIAS - 1) * 86400:
        return None
    # Nota de uma coleta pela reserva (sem a fila de encomendas) contra uma
    # com a fila, ou o contrário: não se comparam (11/12).
    from lodout.public_site import reserva
    if reserva.foi_reserva(pontos[0]["ts"]) != reserva.ativa():
        return None
    return pontos[0]["score"]


def _preco_pct(nome: str, agora: float) -> "float | None":
    try:
        from lodout import fonte_skinstrack
        pontos = fonte_skinstrack.serie(nome)
    except Exception:
        return None
    janela = [p for p in pontos if isinstance(p[1], (int, float)) and p[1] > 0
              and p[0] >= agora - (_DIAS + 0.5) * 86400]
    if len(janela) < 2 or janela[-1][0] - janela[0][0] < _MIN_DIAS_PRECO * 86400:
        return None
    return (janela[-1][1] - janela[0][1]) / janela[0][1] * 100


def _pct_txt(v: float) -> str:
    sinal = "+" if v > 0 else "−"
    return f"{sinal}{abs(v):.1f}%".replace(".", ",")


def resumo(avaliados: "list[dict]", agora: "float | None" = None) -> "dict | None":
    """{linhas, subiram, cairam, estaveis, sem_dado} ou None sem favoritos.
    `avaliados` vem de `watchlist_routes._avaliar` (nota atual em `score`)."""
    if not avaliados:
        return None
    agora = time.time() if agora is None else agora
    linhas, subiram, cairam, estaveis, sem_dado = [], 0, 0, 0, 0
    for it in avaliados:
        nome = it.get("name")
        if not nome:
            continue
        s1 = it.get("score")
        s0 = _nota_antes(nome, agora) if s1 is not None else None
        pct = _preco_pct(nome, agora)
        if pct is None:
            sem_dado += 1
        elif pct >= _ESTAVEL_PCT:
            subiram += 1
        elif pct <= -_ESTAVEL_PCT:
            cairam += 1
        else:
            estaveis += 1
        if pct is None and (s0 is None or s1 is None):
            continue
        delta = (s1 - s0) if (s0 is not None and s1 is not None) else None
        linhas.append({
            "name": nome,
            "name_fmt": it.get("name_fmt") or nome,
            "nota_txt": (f"{s0} → {s1}" if delta else
                         (f"{s1}, igual" if delta == 0 else "—")),
            "nota_delta": delta,
            "preco_txt": ("estável" if pct is not None and abs(pct) < _ESTAVEL_PCT
                          else (_pct_txt(pct) if pct is not None else "—")),
            "preco_pct": pct,
            "peso": max(abs(delta or 0), abs(pct or 0)),
        })
    linhas.sort(key=lambda l: -l["peso"])
    return {"linhas": linhas, "subiram": subiram, "cairam": cairam,
            "estaveis": estaveis, "sem_dado": sem_dado, "dias": _DIAS}
