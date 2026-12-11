"""Ponto de entrada WSGI de produção (gunicorn).

`server.run()` é o dev server do Flask -- ótimo pra testar local
(`scripts/dev_public_site.py`), mas é single-threaded e não é feito pra
tráfego real. Em produção, o processo "web" aponta pra este módulo:

    gunicorn --bind 0.0.0.0:8000 --workers 2 lodout.public_site.wsgi:app
"""
from __future__ import annotations

import logging
import sys

from lodout.public_site.server import create_app


def configurar_log() -> None:
    """Log do web no stderr do container, com data e nível (11/12).

    Antes o web não configurava nada: os avisos só saíam pelo tratamento
    de último recurso do Python (sem data, sem nível) e o INFO sumia, então
    não dava para contar as leituras de inventário no `docker logs`.
    Só sob o Gunicorn (produção): os testes importam este módulo e o
    servidor de desenvolvimento não passa por aqui. httpx fica em WARNING:
    ele loga o endereço de cada requisição em INFO."""
    raiz = logging.getLogger()
    if not raiz.handlers:
        manipulador = logging.StreamHandler(sys.stderr)
        manipulador.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s %(message)s"))
        raiz.addHandler(manipulador)
    raiz.setLevel(logging.INFO)
    for nome in ("httpx", "httpcore"):
        logging.getLogger(nome).setLevel(logging.WARNING)


if "gunicorn" in sys.modules:
    configurar_log()
app = create_app()
