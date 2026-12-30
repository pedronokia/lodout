"""Itens que a pessoa marcou como vendidos na conta (pedido do usuário,
16/11). Ficam na página Histórico, com quanto pagou, por quanto vendeu e
o lucro já sem a taxa da Steam -- separados de "Meus trades" (as trocas).

A Steam não mostra vendas nem trocas publicamente (só com login ou chave
de API, que o site nunca pede): a venda é marcada pela própria pessoa.
"""
from __future__ import annotations

from pathlib import Path
import secrets

from lodout import portfolio, trades as trades_mod
from lodout.public_site import user_store

_KIND = "vendidos"


def load(steamid: str, path: "Path | str | None" = None) -> list[dict]:
    dados = user_store.load_user_json(steamid, _KIND, [], path=path)
    return dados if isinstance(dados, list) else []


# Campos do lote guardados com a venda, para "Desfazer venda" devolver o
# item como estava (revisão 16/11, rodada 2).
_CAMPOS_LOTE = ("lote", "source", "added_ts", "fora_desde", "anunciado", "anuncio_preco")


def adicionar(steamid: str, name: str, custo: float, preco_venda: float,
              quantidade: int, path: "Path | str | None" = None,
              posicao: "dict | None" = None) -> dict:
    """Registra a venda. `preco_venda` é o que o comprador pagou (por
    unidade); o líquido desconta a taxa no centavo, igual ao
    valor que o histórico da Steam mostra (30/12).
    `posicao` é o lote de onde saiu (para desfazer)."""
    venda = trades_mod.build_trade(name, custo, preco_venda, quantidade,
                                   source="conta",
                                   recebido=portfolio.recebe(preco_venda))
    venda["id"] = secrets.token_hex(6)
    if posicao:
        venda["posicao"] = {k: posicao[k] for k in _CAMPOS_LOTE if posicao.get(k) is not None}

    def _mut(atual):
        registros = list(atual) if isinstance(atual, list) else []
        registros.append(venda)
        return True, registros, venda

    _, salva = user_store.update_user_json(steamid, _KIND, list, _mut, path=path)
    return salva


def remover(steamid: str, index: int, path: "Path | str | None" = None,
            venda_id: "str | None" = None,
            sell_ts: "float | None" = None,
            name: "str | None" = None) -> "dict | None":
    """Remove a venda atomicamente. Se `venda_id` for informado, casa pelo
    ID estável (evita desfazer o item errado após concorrência/duplo clique);
    senão valida índice + opcionalmente `name`/`sell_ts`."""
    def _mut(atual):
        registros = list(atual) if isinstance(atual, list) else []
        alvo = None
        if venda_id:
            for i, reg in enumerate(registros):
                if isinstance(reg, dict) and reg.get("id") == venda_id:
                    alvo = i
                    break
            if alvo is None:
                return False, registros, None
        else:
            if not (0 <= index < len(registros)):
                return False, registros, None
            candidato = registros[index]
            if not isinstance(candidato, dict):
                return False, registros, None
            if name is not None and (candidato.get("name") or "") != name:
                return False, registros, None
            if sell_ts is not None:
                cand_ts = candidato.get("sell_ts")
                if not isinstance(cand_ts, (int, float)) or abs(float(cand_ts) - sell_ts) > 1e-3:
                    return False, registros, None
            alvo = index
        tirado = registros.pop(alvo)
        return True, registros, tirado

    _, tirado = user_store.update_user_json(steamid, _KIND, list, _mut, path=path)
    return tirado


def posicao_de_volta(venda: dict, agora: float) -> dict:
    """O lote que volta para a conta ao desfazer a venda: com o valor pago
    e marcado como fora do inventário (se o item estiver no inventário, a
    próxima sincronização tira a marca)."""
    antes = venda.get("posicao") if isinstance(venda.get("posicao"), dict) else {}
    pos = {k: antes[k] for k in _CAMPOS_LOTE if antes.get(k) is not None}
    pos.update({"name": venda.get("name"), "cost": venda.get("buy_cost"),
                "quantity": int(venda.get("quantity") or 1)})
    pos.setdefault("source", "steam")
    pos.setdefault("added_ts", agora)
    pos.setdefault("fora_desde", agora)
    return pos
