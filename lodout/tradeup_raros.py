"""Leitor do sorteio raro (faca/luva) por coleção (12/12).

Lê `lodout/tradeup_raros.json`, gerado fora da produção por
`scripts/gerar_raros_tradeup.py` (ver `tradeup_raros_extrair.py`): ~42 KB,
~0,3 MB de memória, carregado sob demanda e 1x por processo. Sem rede.

- `colecoes`: set_id -> {lista, st (tem lista StatTrak no jogo), caixa}.
- `listas`: nome -> [[nome_base, fase|None, float_min|None,
  float_max|None, "faca"|"luva"], ...]. Faca sem acabamento ("★ Bayonet")
  não tem float nem desgaste no nome.

Coleção sem lista StatTrak no jogo é a de luvas: não existe luva
StatTrak, então ela não tem saída num contrato StatTrak.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Optional

_ARQUIVO = Path(__file__).with_name("tradeup_raros.json")
_LOCK = threading.Lock()
_CACHE: "dict | None" = None


def carregar(caminho: "Path | str | None" = None) -> dict:
    global _CACHE
    if caminho is not None:
        return json.loads(Path(caminho).read_text(encoding="utf-8"))
    with _LOCK:
        if _CACHE is None:
            try:
                _CACHE = json.loads(_ARQUIVO.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                _CACHE = {"colecoes": {}, "listas": {}}
        return _CACHE


def colecao(colecao_id: str, base: "dict | None" = None) -> Optional[dict]:
    b = base if base is not None else carregar()
    return (b.get("colecoes") or {}).get(colecao_id)


def sorteio(colecao_id: str, stattrak: bool = False,
            base: "dict | None" = None) -> "list[dict] | None":
    """As entradas do sorteio raro da coleção (cada fase é uma entrada),
    ou None quando a coleção não tem sorteio raro (ou não tem em StatTrak).
    """
    b = base if base is not None else carregar()
    col = (b.get("colecoes") or {}).get(colecao_id)
    if not col or (stattrak and not col.get("st")):
        return None
    itens = (b.get("listas") or {}).get(col.get("lista")) or []
    out = []
    for nome, fase, fmin, fmax, tipo in itens:
        if stattrak and tipo == "luva":
            continue
        out.append({"nome": nome, "fase": fase, "float_min": fmin,
                    "float_max": fmax, "tipo": tipo})
    return out or None
