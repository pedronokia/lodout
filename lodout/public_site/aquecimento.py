"""Estado do aquecimento da home e do Ranking, para o `/readyz` (22/12).

O deploy confere o `/readyz` e logo depois o teste pós-deploy abre a home.
Na VM de 1 GB a 1ª montagem da home leva ~10 s; o `/readyz` dizia "pronto"
antes disso, o teste abria a home junto com o aquecimento e as duas
montagens passavam dos 15 s (deploys de e7fe526f, 22/12). Agora o
`/readyz` só diz pronto depois do 1º aquecimento, com um teto para nunca
travar o deploy: passado `TETO_S` desde o início, responde pronto mesmo
sem ter terminado.

Sem aquecimento em andamento (testes, preview local, processo fora do
Gunicorn), `pronto()` é sempre verdadeiro.
"""
from __future__ import annotations

import threading
import time

TETO_S = 45.0

_trava = threading.Lock()
_inicio: "float | None" = None
_terminou = threading.Event()


def comecou(agora: "float | None" = None) -> None:
    """Marca o início do 1º aquecimento (chamado ao subir sob o Gunicorn)."""
    global _inicio
    with _trava:
        _inicio = time.monotonic() if agora is None else agora
        _terminou.clear()


def terminou() -> None:
    """Marca o fim do 1º aquecimento (a home e o Ranking já montados)."""
    _terminou.set()


def pronto(agora: "float | None" = None) -> bool:
    """Verdadeiro se não há aquecimento, se ele terminou ou se passou do teto."""
    with _trava:
        inicio = _inicio
    if inicio is None or _terminou.is_set():
        return True
    agora = time.monotonic() if agora is None else agora
    return (agora - inicio) >= TETO_S


def _reiniciar() -> None:
    """Só para testes: volta ao estado de "sem aquecimento"."""
    global _inicio
    with _trava:
        _inicio = None
        _terminou.clear()
