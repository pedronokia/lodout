"""Religa o worker que travou ligado (01/01/2027, pedido do usuário).

O Docker só religa o processo que CAI. Cada etapa da coleta ganha aqui um prazo
bem acima do normal (a coleta leva de 5 a 10 minutos); passou dele, o processo
anota em `tentativas` e sai, o Docker o sobe de novo (`restart: unless-stopped`)
e a coleta retoma do checkpoint. Depois de `_MAX_RELIGADAS` em 6 h, para de
religar: se travar sempre no mesmo ponto, reiniciar não resolve e só gasta cota.
"""
from __future__ import annotations

import contextlib
import logging
import os
import threading
import time

from lodout import tentativas

_logger = logging.getLogger(__name__)
_CONFERE_S = 60.0
_MAX_RELIGADAS = 3
_JANELA_S = 6 * 3600
_atual: "tuple[str, float] | None" = None  # (etapa, limite em time.monotonic)
_desistiu = False


@contextlib.contextmanager
def etapa(nome: str, minutos: float):
    global _atual
    anterior, _atual = _atual, (nome, time.monotonic() + minutos * 60)
    try:
        yield
    finally:
        _atual = anterior


def conferir(sair=os._exit) -> bool:
    """True se a etapa estourou o prazo e o processo foi mandado sair."""
    global _desistiu
    atual = _atual
    if atual is None or time.monotonic() < atual[1] or _desistiu:
        return False
    agora = time.time()
    religadas = sum(1 for t in tentativas.ler() if t.get("oque") == "travou"
                    and t.get("ok") and agora - float(t.get("ts") or 0) < _JANELA_S)
    _desistiu = religadas >= _MAX_RELIGADAS
    tentativas.registrar("travou", not _desistiu, etapa=atual[0])
    if _desistiu:
        _logger.error("Worker travado em %s; já religado %d vezes, não religa mais",
                      atual[0], religadas)
        return False
    _logger.error("Worker travado em %s: saindo para ser religado", atual[0])
    sair(1)
    return True


def ligar() -> None:
    espera = threading.Event()  # nunca acionado: um relógio só desta linha

    def _vigiar():
        while not espera.wait(_CONFERE_S):
            try:
                conferir()
            except Exception:
                _logger.warning("conferência do prazo falhou", exc_info=True)
    threading.Thread(target=_vigiar, name="prazo-worker", daemon=True).start()
