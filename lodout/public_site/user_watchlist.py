"""Watchlist pessoal (site público) -- mutação por usuário.

A avaliação de regras (`alerts.evaluate_item`) e o resumo de regras
(`alerts.format_rules_summary`) continuam 100% em `alerts.py`, sem
alteração. Os dados de cada visitante são persistidos separadamente por
conta.
"""
from __future__ import annotations

import time
from pathlib import Path

from lodout.public_site import user_store

_KIND = "watchlist"
MAX_ITEMS = 200


def load_items(steamid: str, path: "Path | str | None" = None) -> list[dict]:
    dados = user_store.load_user_json(steamid, _KIND, [], path=path)
    return dados if isinstance(dados, list) else []


def add_item(steamid: str, name: str, target: float = 0.0,
             path: "Path | str | None" = None) -> list[dict]:
    """Adiciona um item novo até MAX_ITEMS. Não funde com existente do mesmo nome."""
    def _mut(atual):
        items = list(atual) if isinstance(atual, list) else []
        if len(items) >= MAX_ITEMS:
            return False, items, items
        items.append({
            "name": name, "target": target, "triggered": False,
            "added_ts": time.time(), "rules": {}, "triggered_rules": [],
        })
        return True, items, items

    _, items = user_store.update_user_json(steamid, _KIND, list, _mut, path=path)
    return items


def update_rules(steamid: str, name: str, rules: dict,
                 baseline_price: "float | None" = None,
                 path: "Path | str | None" = None) -> "list[dict] | None":
    """Substitui as regras do item. None se o nome não existir.

    Reseta `triggered_rules` -- regra nova precisa poder disparar de
    novo, mesmo que a antiga já tivesse disparado.
    """
    def _mut(atual):
        items = list(atual) if isinstance(atual, list) else []
        found = False
        for it in items:
            if it.get("name") == name:
                it["rules"] = rules
                it["target"] = float(rules["price_below"]) if rules.get("price_below") else 0.0
                if baseline_price is not None:
                    it["baseline_price"] = baseline_price
                it["triggered_rules"] = []
                found = True
        if not found:
            return False, items, None
        return True, items, items

    _, resultado = user_store.update_user_json(steamid, _KIND, list, _mut, path=path)
    return resultado


def remove_item(steamid: str, name: str,
                path: "Path | str | None" = None) -> bool:
    def _mut(atual):
        items = list(atual) if isinstance(atual, list) else []
        remaining = [it for it in items if it.get("name") != name]
        changed = len(remaining) != len(items)
        return changed, remaining, changed

    _, changed = user_store.update_user_json(steamid, _KIND, list, _mut, path=path)
    return bool(changed)
