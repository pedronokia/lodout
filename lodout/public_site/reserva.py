"""Coleta pela reserva, vista por quem usa o site (11/12, pedido do usuário).

Quando a fonte principal para, o ciclo roda pela reserva (08/12): sem a
fila de encomendas, a nota sai mais baixa, e isso não é o mercado. Aqui
ficam as perguntas que as telas fazem:

- `estado()`: como saiu a coleta que está no site (fonte única, 31/12).
- `ativa()`: a última coleta com preço foi pela reserva? (aviso na home e
  no Ranking);
- `parcial()`: a última coleta deixou parte dos itens para trás? (aviso);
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


def tempos(por_item: bool = False) -> "list[float]":
    """Horas das fotos de nota tiradas pela reserva inteira (sem a fila) ou,
    com `por_item`, das fotos em que ela completou 10% ou mais dos itens."""
    agora = time.monotonic()
    chave = "tempos_por_item" if por_item else "tempos"
    guardado = _cache.get(chave)
    if guardado and agora - guardado[0] < _CACHE_S:
        return guardado[1]
    try:
        from lodout import fonte_csmarket
        valor = (fonte_csmarket.tempos_de_reserva(por_item=True) if por_item
                 else fonte_csmarket.tempos_de_reserva())
    except Exception:  # ler não pode derrubar a página
        _logger.warning("Horas da reserva ilegíveis", exc_info=True)
        valor = []
    _cache[chave] = (agora, valor)
    return valor


def completados() -> "list[tuple[float, int, int]]":
    """[(hora, completados, buscados)] das coletas em que a reserva completou
    algum item: o arquivo próprio (400 dias) mais as 20 últimas coletas."""
    agora = time.monotonic()
    guardado = _cache.get("completados")
    if guardado and agora - guardado[0] < _CACHE_S:
        return guardado[1]
    valor: "dict[float, tuple[float, int, int]]" = {}
    try:
        from lodout import fonte_csmarket
        for ts, n, alvos in fonte_csmarket.completados_por_coleta():
            valor[round(ts, 3)] = (ts, n, alvos)
        for c in scan_store.load_historico_ciclos():
            n = c.get("completados_por_item")
            if c.get("sucesso") and not c.get("reserva") and isinstance(n, int) and n > 0:
                valor[round(float(c["ts"]), 3)] = (float(c["ts"]), n, int(c.get("alvos") or 0))
    except Exception:  # ler não pode derrubar a página
        _logger.warning("Itens completados pela reserva ilegíveis", exc_info=True)
    _cache["completados"] = (agora, [v for _k, v in sorted(valor.items())])
    return _cache["completados"][1]


def estado() -> "dict | None":
    """Estado da coleta que está NO SITE: a fonte única do topo e da tabela do
    /status, da home e do Ranking (31/12, pedido do usuário). Até ali o topo
    olhava só a idade ("Tudo funcionando", "Coleta completa"), a tabela olhava
    `resultado_do_ciclo` e o aviso contava os itens mantidos no scan: em 30/12
    os três discordavam.

    `resultado` ("ok", "parcial", "reserva") e `contas` são da última coleta
    que trouxe preço; a tentativa sem preço novo não troca os dados do site e
    vai em `tentativa_falhou`. `recuperados`: itens com o preço de antes que
    ganharam preço novo depois, na nova busca; não muda o resultado. None sem
    histórico de coletas."""
    agora = time.monotonic()
    guardado = _cache.get("estado")
    if guardado and agora - guardado[0] < _CACHE_S:
        return guardado[1]
    valor = None
    try:
        ciclos = scan_store.load_historico_ciclos()
        no_site = next((c for c in reversed(ciclos)
                        if scan_store.resultado_do_ciclo(c) != "falha"), None)
        if no_site:
            contas = scan_store.contas_do_ciclo(no_site)
            recuperados = 0
            if contas and contas["mantidos"]:
                scan = scan_store.load_last_scan() or {}
                ainda = sum(1 for r in scan.get("results") or []
                            if r.get("mantido_do_ciclo_anterior"))
                recuperados = max(0, contas["mantidos"] - ainda)
            valor = {"resultado": scan_store.resultado_do_ciclo(no_site),
                     "ts": no_site.get("ts"), "contas": contas,
                     "recuperados": recuperados,
                     "tentativa_falhou": no_site is not ciclos[-1]}
    except Exception:  # ler não pode derrubar a página
        _logger.warning("Estado da coleta ilegível", exc_info=True)
    _cache["estado"] = (agora, valor)
    return valor


def ativa() -> bool:
    """A coleta que está no site saiu inteira pela reserva."""
    return (estado() or {}).get("resultado") == "reserva"


def foi_reserva(ts: "float | None", lista: "list[float] | None" = None) -> bool:
    if not isinstance(ts, (int, float)):
        return False
    lista = tempos() if lista is None else lista
    return any(abs(float(ts) - t) <= TOLERANCIA_S for t in lista)


def mesma_regua(ts_a: "float | None", ts_b: "float | None") -> bool:
    lista = tempos()
    return foi_reserva(ts_a, lista) == foi_reserva(ts_b, lista)
