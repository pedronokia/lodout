"""Histórico das tentativas da coleta (01/01/2027, pedido do usuário).

O log do container some a cada reinício do worker: no diagnóstico de 01/01 não
havia como saber que fonte falhou, a que horas e quantas vezes. Aqui fica uma
linha por tentativa, em `data/coleta_tentativas.json`, só com contagens: nada de
endereço, chave ou nome de pessoa. Falha ao gravar nunca atrapalha a coleta.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path

from lodout import _paths

_logger = logging.getLogger(__name__)
_MAX = 600  # ~50 dias no ritmo normal
_TRAVA = threading.Lock()


def _arquivo() -> Path:
    return _paths.DATA_DIR / "coleta_tentativas.json"


def ler() -> "list[dict]":
    dados = _paths.load_json_record(_arquivo(), [])
    return [d for d in dados if isinstance(d, dict)] if isinstance(dados, list) else []


def registrar(oque: str, ok: bool, **dados) -> None:
    # Com prazo: quem registra a travada pode encontrar a trava presa por ela.
    presa = _TRAVA.acquire(timeout=5)
    try:
        linhas = ler() + [{"ts": round(time.time()), "oque": oque, "ok": bool(ok), **dados}]
        _paths.atomic_write_text(_arquivo(), json.dumps(linhas[-_MAX:], ensure_ascii=False))
    except Exception:
        _logger.warning("tentativa da coleta não registrada", exc_info=True)
    finally:
        if presa:
            _TRAVA.release()
