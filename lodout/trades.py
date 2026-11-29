from __future__ import annotations

import json
import time
from pathlib import Path

from lodout._paths import DATA_DIR, atomic_write_text, load_json_record
from lodout.portfolio import net_proceeds

_DEFAULT_PATH = DATA_DIR / "trades.json"


def load_trades(path: Path | str | None = None) -> list[dict]:
    path = _DEFAULT_PATH if path is None else path
    data = load_json_record(path, [])
    return data if isinstance(data, list) else []


def save_trades(trades: list[dict], path: Path | str | None = None) -> None:
    path = _DEFAULT_PATH if path is None else path
    p = Path(path)
    try:
        atomic_write_text(p, json.dumps(trades, indent=2))
    except OSError as e:
        print(f"WARNING: failed to save trades: {e}", file=__import__('sys').stderr)


def build_trade(name: str, buy_cost: float, sell_price: float,
                quantity: int = 1,
                notes: str = "", tags: list[str] | None = None,
                buy_ts: float | None = None,
                source: str = "manual",
                steam_event_id: str | None = None,
                sell_ts: float | None = None) -> dict:
    """Monta o registro de trade sem tocar em disco.

    Existe separado de `record_trade` porque a importacao da Steam grava
    centenas de trades de uma vez: passar por `record_trade` faria um
    load+save do arquivo inteiro por trade.
    """
    cost_total = buy_cost * quantity
    net = net_proceeds(sell_price) * quantity
    pnl = net - cost_total
    now = time.time()
    return {
        "name": name,
        "buy_cost": buy_cost,
        "sell_price": sell_price,
        "quantity": quantity,
        "cost_total": cost_total,
        "net_received": round(net, 2),
        "pnl": round(pnl, 2),
        "pnl_pct": round((pnl / cost_total * 100) if cost_total else 0, 2),
        "buy_ts": buy_ts or now,
        "sell_ts": sell_ts or now,
        "notes": notes,
        "tags": tags or [],
        "source": source,
        "steam_event_id": steam_event_id,
    }


def record_trade(name: str, buy_cost: float, sell_price: float,
                 quantity: int = 1,
                 notes: str = "", tags: list[str] | None = None,
                 buy_ts: float | None = None,
                 path: Path | str | None = None,
                 source: str = "manual",
                 steam_event_id: str | None = None,
                 sell_ts: float | None = None) -> dict:
    """Registra trade. source distingue entrada manual de sync Steam (F10).
    steam_event_id identifica o evento original na Steam pra dedupe."""
    path = _DEFAULT_PATH if path is None else path
    trade = build_trade(
        name, buy_cost, sell_price, quantity,
        notes=notes, tags=tags, buy_ts=buy_ts,
        source=source, steam_event_id=steam_event_id, sell_ts=sell_ts,
    )
    trades = load_trades(path)
    trades.append(trade)
    save_trades(trades, path)
    return trade
