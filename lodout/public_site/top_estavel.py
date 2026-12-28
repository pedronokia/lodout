"""Top 20 pela nota média dos últimos 5 dias (28/12/2026), DESLIGADO.

Medido em 28/12 (`manutencao-vm` -> `simular-top-estavel`, só leitura): ~54% do
Top 20 sai de um dia para o outro, porque a nota anda em degraus; pela média de
5 dias saem ~28%, sem perda clara em 7 dias (amostra pequena). Decisão do
usuário: 31/12, junto com `lodout/nota_estavel.py`.

`LODOUT_TOP_ESTAVEL=1` liga, no web (home, API e Comparar) E no worker (o Top 20
gravado, a rodada rápida e "O que mudou"). Muda só a ORDEM das 20 primeiras
vagas; a nota de cada item é a mesma. Entram a nota de agora e a última foto de
cada um dos 4 dias anteriores com foto, sem os dias de reserva. Só lê
`notas_historico`: nada de rede.
"""
from __future__ import annotations

import logging

from lodout import recommendations
from lodout._ambiente import ambiente
from lodout.public_site import notas_historico, reserva

_logger = logging.getLogger(__name__)

DIAS = 5
# Depois de uma parada longa, nota mais velha que isto não entra na média.
MAX_DIAS_ATRAS = 10
_CACHE: dict = {"chave": None, "dados": {}}


def ligado() -> bool:
    return str(ambiente("TOP_ESTAVEL", "0") or "").strip() == "1"


def _notas_anteriores(ts: float) -> "dict[str, list[int]]":
    """{nome: notas} dos dias (de Brasília) anteriores ao de `ts`."""
    inicio_do_dia = ts - (ts + notas_historico._FUSO_BR_S) % 86400
    fotos_reserva = reserva.tempos()
    chave = (notas_historico._identidade_banco(), inicio_do_dia, tuple(fotos_reserva))
    if chave[0] is not None and _CACHE["chave"] == chave:
        return _CACHE["dados"]
    dias = [t for (t,) in notas_historico._ler(
        "SELECT MAX(ts) FROM pontos WHERE completo = 1 AND ts >= ? AND ts < ? "
        "GROUP BY CAST((ts + ?) / 86400 AS INTEGER)",
        (inicio_do_dia - MAX_DIAS_ATRAS * 86400, inicio_do_dia, notas_historico._FUSO_BR_S))
        if not reserva.foi_reserva(t, fotos_reserva)]
    dias = sorted(dias)[-(DIAS - 1):]
    out: "dict[str, list[int]]" = {}
    if dias:
        for nome, nota in notas_historico._ler(
                "SELECT name, score FROM pontos WHERE completo = 1 AND ts IN (%s)"
                % ",".join("?" * len(dias)), tuple(dias)):
            out.setdefault(nome, []).append(nota)
    _CACHE.update(chave=chave, dados=out)
    return out


def ordenar(itens: "list[dict]", universo: "list[dict]",
            ts: "float | None") -> "list[dict] | None":
    """`itens` pela nota média (empate: a ordem em que vieram, a da nota de
    agora). None quando a ordem do dia continua valendo: desligado, coleta de
    reserva (menos de `TOP_MIN_COMPLETOS` itens completos: a nota sai de outra
    régua), sem dias anteriores ou histórico ilegível."""
    if not ligado() or not ts:
        return None
    if (sum(1 for r in universo if recommendations.fatores_completos(r))
            < recommendations.TOP_MIN_COMPLETOS):
        return None
    try:
        antes = _notas_anteriores(float(ts))
    except Exception:  # a ordem não pode derrubar a página nem a coleta
        _logger.warning("Top 20 pela média: histórico ilegível", exc_info=True)
        return None
    if not antes:
        return None

    def media(r: dict) -> float:
        notas = [*antes.get(r.get("name") or "", ()), r.get("score") or 0]
        return sum(notas) / len(notas)
    return sorted(itens, key=lambda r: -media(r))
