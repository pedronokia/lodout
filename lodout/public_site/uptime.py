""""No ar desde quando" -- primeira vez que o processo `web` rodou.

Grava uma única vez, na primeira chamada depois de criado o arquivo. Não é
uptime de servidor (reinícios não resetam -- o arquivo sobrevive), é
"desde quando existe essa instalação do site".
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from lodout import _paths
from lodout._paths import atomic_write_text, load_json_record

# Override opcional para testes; quando None resolve dinamicamente `_paths.DATA_DIR`.
_DEFAULT_PATH: "Path | None" = None
_CACHE: "dict[str, float]" = {}


def _caminho_padrao() -> Path:
    if _DEFAULT_PATH is not None:
        return Path(_DEFAULT_PATH)
    return Path(_paths.DATA_DIR) / "no_ar_desde.json"


def limpar_cache() -> None:
    """Descarta o cache em memória (usado por testes)."""
    _CACHE.clear()


def no_ar_desde(path: "Path | str | None" = None,
                now: "float | None" = None) -> float:
    """Timestamp da primeira vez que isto foi chamado. Idempotente."""
    p = Path(path) if path is not None else _caminho_padrao()
    chave = str(p.resolve())
    if chave in _CACHE:
        return _CACHE[chave]
    data = load_json_record(p, None)
    if isinstance(data, dict) and data.get("ts"):
        ts = float(data["ts"])
        _CACHE[chave] = ts
        return ts
    ts = time.time() if now is None else now
    try:
        atomic_write_text(p, json.dumps({"ts": ts}))
        _CACHE[chave] = ts
    except OSError:
        pass
    return ts
