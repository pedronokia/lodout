"""Ponto de entrada WSGI de produção (gunicorn).

`server.run()` é o dev server do Flask -- ótimo pra testar local
(`scripts/dev_public_site.py`), mas é single-threaded e não é feito pra
tráfego real. Em produção, o processo "web" aponta pra este módulo:

    gunicorn --bind 0.0.0.0:8000 --workers 2 lodout.public_site.wsgi:app
"""
from __future__ import annotations

import logging
import sys
import threading
import time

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


def aquecer(aplicacao, rotas=("/", "/ranking")) -> None:
    """Abre a home e o Ranking uma vez, por dentro, logo que o processo
    sobe (12/12). Na VM de 1 GB, o 1º acesso depois de um deploy carregava
    a coleta (3 MB de JSON) e o catálogo do zero e passava dos 15 s do
    teste pós-deploy; quem pagava era o 1º visitante. HEAD não conta
    visita nem pessoa única (`index` e `_contar_pessoa` só contam GET) e
    não consulta a rede: só lê os arquivos locais, como qualquer página."""
    log = logging.getLogger(__name__)
    cliente = aplicacao.test_client()
    for rota in rotas:
        inicio = time.monotonic()
        try:
            status = cliente.head(rota).status_code
        except Exception:  # pragma: no cover - aquecer nunca derruba o site
            log.warning("aquecimento de %s falhou", rota, exc_info=True)
            continue
        log.info("aquecimento %s: %s em %.1f s", rota, status,
                 time.monotonic() - inicio)


if "gunicorn" in sys.modules:
    configurar_log()
app = create_app()
if "gunicorn" in sys.modules:
    threading.Thread(target=aquecer, args=(app,), name="aquecer",
                     daemon=True).start()
