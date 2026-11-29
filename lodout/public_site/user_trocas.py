"""Trocas entre jogadores ("Meus trades", pedido do usuário 17/11).

Antes, "Meus trades" registrava compra e venda encerradas -- o mesmo que
"Vendi" já leva para "Itens vendidos". Para o usuário, trade é TROCA: o
que ele deu, o que recebeu e quanto valia cada lado no dia. Troca direta
entre jogadores não paga a taxa da Steam, então o saldo é só a diferença
de valor de mercado.

Registro: {"ts", "deu": [{name, quantity, valor}], "recebeu": [...],
"notas"}; `valor` é o preço de mercado de UMA unidade no dia (a pessoa
digita; o formulário sugere o preço de hoje).

Os registros antigos de compra e venda (kind "trades") vão para
`user_vendidos` na primeira vez que a pessoa abre "Meus trades" ou o
Histórico (`migrar_trades_antigos`), marcados com source "trades".
"""
from __future__ import annotations

import time
from pathlib import Path

from lodout.public_site import user_store, user_vendidos

_KIND = "trocas"
_KIND_ANTIGO = "trades"
MAX_ITENS_POR_LADO = 10


def load(steamid: str, path: "Path | str | None" = None) -> list[dict]:
    dados = user_store.load_user_json(steamid, _KIND, [], path=path)
    return dados if isinstance(dados, list) else []


def total(lado: "list[dict]") -> float:
    return round(sum(int(i.get("quantity") or 1) * float(i.get("valor") or 0)
                     for i in lado or []), 2)


def adicionar(steamid: str, deu: "list[dict]", recebeu: "list[dict]",
              notas: str = "", ts: "float | None" = None,
              path: "Path | str | None" = None) -> dict:
    """Registra uma troca. Cada lado: [{name, quantity, valor}], já
    validado por quem chama (rota)."""
    troca = {
        "ts": time.time() if ts is None else ts,
        "deu": [dict(i) for i in deu][:MAX_ITENS_POR_LADO],
        "recebeu": [dict(i) for i in recebeu][:MAX_ITENS_POR_LADO],
        "notas": (notas or "")[:300],
    }

    def _mut(atual):
        registros = list(atual) if isinstance(atual, list) else []
        registros.append(troca)
        return True, registros, troca

    _, salva = user_store.update_user_json(steamid, _KIND, list, _mut, path=path)
    return salva


def remover(steamid: str, index: int, path: "Path | str | None" = None) -> "dict | None":
    def _mut(atual):
        registros = list(atual) if isinstance(atual, list) else []
        if not (0 <= index < len(registros)):
            return False, registros, None
        tirado = registros.pop(index)
        return True, registros, tirado

    _, tirado = user_store.update_user_json(steamid, _KIND, list, _mut, path=path)
    return tirado


def migrar_trades_antigos(steamid: str, path: "Path | str | None" = None) -> int:
    """Leva os registros antigos de compra e venda ("Meus trades" até
    17/11) para "Itens vendidos". Devolve quantos foram movidos (0 se não
    havia nada). Faz leitura leve primeiro para não adquirir lock de escrita
    em GET quando já não há nada a migrar; só abre `BEGIN IMMEDIATE` quando
    há dados antigos, relendo dentro da transação para evitar duplicidade."""
    import json
    from lodout.public_site import db

    conn = db.connect(path)
    try:
        # Caminho rápido só leitura (99,9% das visitas): evita BEGIN IMMEDIATE em GET.
        row_prev = conn.execute(
            "SELECT payload FROM user_data WHERE steamid = ? AND kind = ?",
            (steamid, _KIND_ANTIGO),
        ).fetchone()
        if row_prev is None:
            return 0
        try:
            prev_antigos = json.loads(row_prev[0])
        except ValueError:
            return 0
        if not isinstance(prev_antigos, list) or not prev_antigos:
            return 0

        conn.isolation_level = None
        conn.execute("BEGIN IMMEDIATE")
        row_ant = conn.execute(
            "SELECT payload FROM user_data WHERE steamid = ? AND kind = ?",
            (steamid, _KIND_ANTIGO),
        ).fetchone()
        if row_ant is None:
            conn.execute("ROLLBACK")
            return 0
        try:
            antigos = json.loads(row_ant[0])
        except ValueError:
            antigos = []
        if not isinstance(antigos, list) or not antigos:
            conn.execute("ROLLBACK")
            return 0

        row_vend = conn.execute(
            "SELECT payload FROM user_data WHERE steamid = ? AND kind = ?",
            (steamid, user_vendidos._KIND),
        ).fetchone()
        try:
            vendidos = json.loads(row_vend[0]) if row_vend else []
        except ValueError:
            vendidos = []
        if not isinstance(vendidos, list):
            vendidos = []

        movidos = 0
        for t in antigos:
            if isinstance(t, dict) and t.get("name") and t.get("sell_price") is not None:
                vendidos.append({**t, "source": "trades"})
                movidos += 1
        agora = time.time()
        conn.execute(
            "INSERT INTO user_data (steamid, kind, payload, updated_ts) "
            "VALUES (?, ?, ?, ?) "
            "ON CONFLICT(steamid, kind) DO UPDATE SET "
            "payload=excluded.payload, updated_ts=excluded.updated_ts",
            (steamid, user_vendidos._KIND, json.dumps(vendidos), agora),
        )
        conn.execute(
            "INSERT INTO user_data (steamid, kind, payload, updated_ts) "
            "VALUES (?, ?, ?, ?) "
            "ON CONFLICT(steamid, kind) DO UPDATE SET "
            "payload=excluded.payload, updated_ts=excluded.updated_ts",
            (steamid, _KIND_ANTIGO, "[]", agora),
        )
        conn.execute("COMMIT")
        return movidos
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()
