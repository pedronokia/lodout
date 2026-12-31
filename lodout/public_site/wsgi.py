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

from lodout.public_site import aquecimento, mercado
from lodout.public_site.server import aquecer_busca, create_app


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


def aquecer_listas(aplicacao) -> None:
    """Monta /guias e /caixas, que ficam guardadas (`server._lista_pronta`),
    e o que a 1ª busca precisaria montar (`server.aquecer_busca`)."""
    try:
        aquecer_busca()
    except Exception:
        logging.getLogger(__name__).warning("aquecimento da busca falhou", exc_info=True)
    for rota in ("/catalogo", "/guias", "/caixas"):
        try:
            aplicacao.test_client().head(rota)
        except Exception:
            logging.getLogger(__name__).warning("aquecimento de %s falhou", rota, exc_info=True)


def _chave_coleta():
    """Identidade do arquivo da coleta (mtime, tamanho), ou None. O caminho
    é lido na hora (`scan_store._DEFAULT_PATH`), para os testes isolarem."""
    from lodout import scan_store
    try:
        st = scan_store._DEFAULT_PATH.stat()
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size)


def vigiar_coleta(aplicacao, intervalo: float = 10.0, parar=None,
                  rotas=("/", "/ranking")) -> None:
    """Aquece ao subir e de novo a cada coleta nova (12/12).

    O aquecimento só rodava quando o processo subia: quando o worker
    gravava a coleta nova, o 1º visitante pagava a recarga (medido em
    27,9 s na VM). Agora uma linha olha só a data e o tamanho do arquivo
    da coleta a cada `intervalo` segundos (um `stat`, sem ler o arquivo)
    e, se mudou, abre a home e o Ranking por dentro com `aquecer` (HEAD:
    não conta visita, não consulta a rede). Vale também para a rodada
    rápida do Top 20, que regrava o mesmo arquivo."""
    log = logging.getLogger(__name__)
    parar = parar or threading.Event()
    ultima = object()
    while not parar.is_set():
        try:
            chave = _chave_coleta()
            if chave != ultima:
                if chave is not None and not isinstance(ultima, tuple):
                    log.info("aquecimento: ao subir")
                elif chave is not None:
                    log.info("aquecimento: coleta nova")
                aquecer(aplicacao, rotas)
                ultima = chave
                aquecimento.terminou()
                # A visão geral do mercado (26/12) usa o histórico que o
                # worker grava antes da coleta: 1x por dia de dado novo.
                mercado.atualizar()
                # /guias e /caixas são as listas mais pesadas (26/12). Vêm
                # depois do "pronto", para não atrasar o deploy.
                aquecer_listas(aplicacao)
            # O /readyz espera este 1º aquecimento (22/12): o teste
            # pós-deploy abre a home já montada. Marcado também quando a
            # coleta ainda não existe ou o aquecimento falhou, para nunca
            # segurar o "pronto" além disso.
            aquecimento.terminou()
        except Exception:  # pragma: no cover - o vigia nunca derruba o site
            log.warning("vigia da coleta falhou", exc_info=True)
        parar.wait(intervalo)


if "gunicorn" in sys.modules:
    configurar_log()
app = create_app()
if "gunicorn" in sys.modules:
    aquecimento.comecou()
    threading.Thread(target=vigiar_coleta, args=(app,), name="aquecer",
                     daemon=True).start()
