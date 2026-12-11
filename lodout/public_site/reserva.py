"""Coleta pela reserva, vista por quem usa o site (11/12, pedido do usuário).

Quando a fonte principal para, o ciclo roda pela reserva (08/12): sem a
fila de encomendas, a nota sai mais baixa, e isso não é o mercado. Aqui
ficam as perguntas que as telas fazem:

- `ativa()`: a última coleta completa foi pela reserva? (aviso na home e
  no Ranking);
- `foi_reserva(ts)`: a foto de nota tirada nessa hora foi da reserva?
- `mesma_regua(ts_a, ts_b)`: dá para comparar a nota dessas duas fotos?
  Se uma é da reserva e a outra não, a diferença de nota vem da falta da
  fila: o Ranking, os favoritos e o alerta do Discord não a contam como
  mudança.

O site não diz o nome de nenhuma fonte (decisão de 05/12). Só lê arquivos
locais: nada aqui consulta a Steam ou a fonte.
"""
from __future__ import annotations

import logging
import time

from lodout import scan_store

_logger = logging.getLogger(__name__)

# Mesma folga do backtest (`backtest_diario._RESERVA_TOLERANCIA_S`): a hora
# gravada na reserva sai segundos depois da foto do Top 20 e da nota.
TOLERANCIA_S = 15 * 60
_CACHE_S = 60.0
_cache: dict = {}


def limpar_cache() -> None:
    _cache.clear()


def tempos() -> "list[float]":
    """Horas das fotos de nota tiradas pela reserva."""
    agora = time.monotonic()
    guardado = _cache.get("tempos")
    if guardado and agora - guardado[0] < _CACHE_S:
        return guardado[1]
    try:
        from lodout import fonte_csmarket
        valor = fonte_csmarket.tempos_de_reserva()
    except Exception:  # ler não pode derrubar a página
        _logger.warning("Horas da reserva ilegíveis", exc_info=True)
        valor = []
    _cache["tempos"] = (agora, valor)
    return valor


def ativa() -> bool:
    """A última coleta completa saiu pela reserva."""
    agora = time.monotonic()
    guardado = _cache.get("ativa")
    if guardado and agora - guardado[0] < _CACHE_S:
        return guardado[1]
    try:
        ciclos = scan_store.load_historico_ciclos()
        valor = bool(ciclos) and bool(ciclos[-1].get("reserva"))
    except Exception:
        _logger.warning("Histórico de coletas ilegível", exc_info=True)
        valor = False
    _cache["ativa"] = (agora, valor)
    return valor


def foi_reserva(ts: "float | None", lista: "list[float] | None" = None) -> bool:
    if not isinstance(ts, (int, float)):
        return False
    lista = tempos() if lista is None else lista
    return any(abs(float(ts) - t) <= TOLERANCIA_S for t in lista)


def mesma_regua(ts_a: "float | None", ts_b: "float | None") -> bool:
    lista = tempos()
    return foi_reserva(ts_a, lista) == foi_reserva(ts_b, lista)
