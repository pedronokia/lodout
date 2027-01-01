"""Portfólio pessoal (site público) -- mutação por usuário.

A matemática (valor, lucro, breakeven) continua em `portfolio.py`:
`evaluate_portfolio(positions, price_fn)` já recebe a lista direto. Os
dados de cada visitante são persistidos separadamente por conta.

Mesma forma de posição que `portfolio.json` já usa: {name, cost, quantity,
added_ts, source}.
"""
from __future__ import annotations

import secrets
import time
from pathlib import Path

from lodout.public_site import user_store

_KIND = "portfolio"


def load_positions(steamid: str,
                   path: "Path | str | None" = None) -> list[dict]:
    return user_store.load_user_json(steamid, _KIND, [], path=path)


def add_position(steamid: str, name: str, cost: "float | None",
                 quantity: int = 1,
                 path: "Path | str | None" = None) -> list[dict]:
    """Adiciona uma posição nova (não funde com uma existente do mesmo
    nome -- cada adição é uma linha própria com `lote` próprio)."""
    def _mut(positions):
        lista = list(positions) if isinstance(positions, list) else []
        lista.append({
            "name": name,
            "cost": cost,
            "quantity": quantity,
            "added_ts": time.time(),
            "source": "manual",
            "lote": novo_lote(),
        })
        return True, lista, lista

    _, result = user_store.update_user_json(steamid, _KIND, list, _mut, path=path)
    return result


def novo_lote() -> str:
    """Identificador curto de um lote (unidades do mesmo item com o mesmo
    valor pago). Só precisa ser único dentro da conta da pessoa."""
    return secrets.token_hex(4)


def _alvo(pos: dict, name: str, lote: "str | None") -> bool:
    """A posição é a que a pessoa quis mexer? Com `lote`, só aquele lote;
    sem, todas as posições do nome (comportamento de antes dos lotes)."""
    if pos.get("name") != name:
        return False
    return not lote or pos.get("lote") == lote


def update_position_cost(steamid: str, name: str, cost: "float | None",
                         path: "Path | str | None" = None,
                         lote: "str | None" = None) -> "list[dict] | None":
    """Atualiza o custo das posições com esse nome (só do `lote`, se
    dado). None se nenhuma posição bater (nada pra atualizar)."""
    def _mut(positions):
        lista = list(positions) if isinstance(positions, list) else []
        found = False
        for pos in lista:
            if _alvo(pos, name, lote):
                pos["cost"] = cost
                found = True
        if not found:
            return False, lista, None
        return True, lista, lista

    _, result = user_store.update_user_json(steamid, _KIND, list, _mut, path=path)
    return result


def update_position_meta(steamid: str, name: str, meta: int,
                         lote: "str | None" = None) -> bool:
    """Quanto a pessoa quer lucrar neste item, em % (30/12: item por item)."""
    def _mut(positions):
        lista = list(positions) if isinstance(positions, list) else []
        alvos = [p for p in lista if _alvo(p, name, lote)]
        for pos in alvos:
            pos["meta_pct"] = meta
        return bool(alvos), lista, bool(alvos)

    _, ok = user_store.update_user_json(steamid, _KIND, list, _mut)
    return bool(ok)


def _fora_alvo(pos: dict, name: str, lote: "str | None") -> bool:
    """Lote fora do inventário que a pessoa marcou (sem `lote`, só os
    marcados fora desse nome -- nunca os que ainda estão no inventário)."""
    return _alvo(pos, name, lote) and bool(pos.get("fora_desde"))


def marcar_anunciado(steamid: str, name: str, anunciado: bool,
                     lote: "str | None" = None,
                     path: "Path | str | None" = None,
                     preco: "float | None" = None) -> bool:
    """Item fora do inventário: a pessoa diz que está anunciado no Mercado
    (ou desmarca), e por quanto (`anuncio_preco`, o que o comprador paga
    por unidade; o "Vendi" já vem com ele). True se algo mudou (16/11)."""
    def _mut(positions):
        lista = list(positions) if isinstance(positions, list) else []
        mudou = False
        for pos in lista:
            if not _fora_alvo(pos, name, lote):
                continue
            antes = (bool(pos.get("anunciado")), pos.get("anuncio_preco"))
            if anunciado:
                pos["anunciado"] = True
                if preco is not None:
                    pos["anuncio_preco"] = round(float(preco), 2)
            else:
                pos.pop("anunciado", None)
                pos.pop("anuncio_preco", None)
                if pos.get("marcado_em"):
                    # Marcou antes de a leitura ver o item sair: desmarcar
                    # devolve as unidades para onde estavam.
                    _voltar_para_dentro(lista, pos)
                    return True, lista, True
            mudou = mudou or antes != (bool(pos.get("anunciado")), pos.get("anuncio_preco"))
        return mudou, lista, mudou

    _, mudou = user_store.update_user_json(steamid, _KIND, list, _mut, path=path)
    return bool(mudou)


MARCAS_FORA = ("fora_desde", "anunciado", "anuncio_preco", "marcado_em", "lote_origem")


def _voltar_para_dentro(lista: "list[dict]", pos: dict) -> None:
    """Tira as marcas de um lote que voltou; se ele saiu de um lote que
    ainda existe, com o mesmo valor pago, soma as unidades nele."""
    origem = pos.get("lote_origem")
    for m in MARCAS_FORA:
        pos.pop(m, None)
    mae = next((p for p in lista if origem and p is not pos
                and p.get("name") == pos.get("name") and p.get("lote") == origem
                and not p.get("fora_desde") and p.get("cost") == pos.get("cost")), None)
    if mae is not None:
        mae["quantity"] = int(mae.get("quantity") or 1) + int(pos.get("quantity") or 1)
        lista[:] = [p for p in lista if p is not pos]


def anunciar_do_inventario(steamid: str, name: str, quantidade: int,
                           lote: "str | None" = None,
                           path: "Path | str | None" = None,
                           preco: "float | None" = None) -> bool:
    """"Já anunciei" num item que a última leitura ainda via no inventário
    (30/12, relato do usuário: a leitura é 1x por dia, então quem anuncia
    depois dela não tinha como marcar). As unidades viram um lote fora do
    inventário com `marcado_em`; a leitura seguinte confirma ou desfaz."""
    def _mut(positions):
        lista = list(positions) if isinstance(positions, list) else []
        for i, pos in enumerate(lista):
            if not _alvo(pos, name, lote) or pos.get("fora_desde"):
                continue
            qtd = int(pos.get("quantity") or 1)
            if not 1 <= quantidade <= qtd:
                continue
            agora = time.time()
            marcas = {"fora_desde": agora, "marcado_em": agora, "anunciado": True}
            if preco is not None:
                marcas["anuncio_preco"] = round(float(preco), 2)
            pos.setdefault("lote", novo_lote())
            if quantidade == qtd:
                pos.update(marcas)
            else:
                pos["quantity"] = qtd - quantidade
                lista.insert(i + 1, {**pos, "quantity": quantidade, "lote": novo_lote(),
                                     "lote_origem": pos["lote"], **marcas})
            return True, lista, True
        return False, lista, False

    _, ok = user_store.update_user_json(steamid, _KIND, list, _mut, path=path)
    return bool(ok)


def tirar_vendidas(steamid: str, name: str, quantidade: int,
                   lote: "str | None" = None,
                   path: "Path | str | None" = None) -> "dict | None":
    """Tira `quantidade` unidades de um lote fora do inventário que a
    pessoa vendeu. Devolve o lote como estava (para registrar a venda) ou
    None se não achou, se o lote não tem valor pago ou se a quantidade
    não cabe."""
    def _mut(positions):
        lista = list(positions) if isinstance(positions, list) else []
        for i, pos in enumerate(lista):
            if not _fora_alvo(pos, name, lote):
                continue
            qtd = int(pos.get("quantity") or 1)
            if pos.get("cost") is None or not 1 <= quantidade <= qtd:
                continue
            antes = dict(pos)
            if quantidade == qtd:
                lista.pop(i)
            else:
                pos["quantity"] = qtd - quantidade
            return True, lista, antes
        return False, lista, None

    _, antes = user_store.update_user_json(steamid, _KIND, list, _mut, path=path)
    return antes


def devolver_lote(steamid: str, pos: dict,
                  path: "Path | str | None" = None) -> None:
    """Põe de volta um lote tirado por "Vendi" (desfazer a venda). Se o
    lote de onde saiu ainda existe (venda de parte das unidades), soma as
    unidades nele; senão, volta como lote próprio com ID único."""
    def _mut(positions):
        lista = list(positions) if isinstance(positions, list) else []
        lote = pos.get("lote")
        alvo = dict(pos)
        for atual in lista:
            if lote and atual.get("lote") == lote:
                if (atual.get("name") == alvo.get("name")
                        and atual.get("cost") == alvo.get("cost")
                        and atual.get("fora_desde")):
                    atual["quantity"] = (
                        int(atual.get("quantity") or 1) + int(alvo.get("quantity") or 1)
                    )
                    return True, lista, None
                alvo["lote"] = novo_lote()
                break
        if not alvo.get("lote"):
            alvo["lote"] = novo_lote()
        lista.append(alvo)
        return True, lista, None

    user_store.update_user_json(steamid, _KIND, list, _mut, path=path)


def remove_position(steamid: str, name: str,
                    path: "Path | str | None" = None,
                    lote: "str | None" = None) -> bool:
    """Remove as posições com esse nome (só o `lote`, se dado). True se
    algo foi removido."""
    def _mut(positions):
        lista = list(positions) if isinstance(positions, list) else []
        remaining = [p for p in lista if not _alvo(p, name, lote)]
        changed = len(remaining) != len(lista)
        return changed, remaining, changed

    _, changed = user_store.update_user_json(steamid, _KIND, list, _mut, path=path)
    return bool(changed)


def separar(steamid: str, name: str, quantidade: int,
            lote: "str | None" = None,
            path: "Path | str | None" = None) -> "str | None":
    """Tira `quantidade` unidades de uma posição no inventário e cria um
    lote novo, sem valor pago, logo depois dela -- pra quem pagou valores
    diferentes pelo mesmo item (pedido do usuário, 2026-11-15). Devolve o
    id do lote novo, ou None se não der (posição não achada ou quantidade
    fora de 1..unidades-1)."""
    def _mut(positions):
        lista = list(positions) if isinstance(positions, list) else []
        for i, pos in enumerate(lista):
            if not _alvo(pos, name, lote) or pos.get("fora_desde"):
                continue
            qtd = int(pos.get("quantity") or 1)
            if not 1 <= quantidade < qtd:
                continue
            pos["quantity"] = qtd - quantidade
            pos.setdefault("lote", novo_lote())
            novo = {**pos, "quantity": quantidade, "cost": None,
                    "added_ts": time.time(), "lote": novo_lote()}
            lista.insert(i + 1, novo)
            return True, lista, novo["lote"]
        return False, lista, None

    _, novo_id = user_store.update_user_json(steamid, _KIND, list, _mut, path=path)
    return novo_id


def dividir(steamid: str, name: str, partes: "list[tuple[int, float | None]]",
            lote: "str | None" = None,
            path: "Path | str | None" = None) -> int:
    """Separa uma posição de uma vez pelo valor pago (pedido do usuário,
    31/12): `partes` = [(quantidade, valor ou None)], que precisam somar
    exatamente as unidades dela. Valores iguais viram um lote só. Devolve
    quantos lotes ficaram, ou 0 se não der (nada é gravado)."""
    grupos: dict = {}
    for quantidade, custo in partes:
        if quantidade < 1:
            return 0
        grupos[custo] = grupos.get(custo, 0) + quantidade

    def _mut(positions):
        lista = list(positions) if isinstance(positions, list) else []
        for i, pos in enumerate(lista):
            if not _alvo(pos, name, lote) or pos.get("fora_desde"):
                continue
            if int(pos.get("quantity") or 1) != sum(grupos.values()):
                continue
            novos = [{**pos, "quantity": q, "cost": custo,
                      "lote": (pos.get("lote") or novo_lote()) if n == 0 else novo_lote()}
                     for n, (custo, q) in enumerate(grupos.items())]
            lista[i:i + 1] = novos
            return True, lista, len(novos)
        return False, lista, 0

    _, n = user_store.update_user_json(steamid, _KIND, list, _mut, path=path)
    return n or 0


def juntar(steamid: str, name: str,
           path: "Path | str | None" = None) -> str:
    """Junta os lotes de um item numa posição só, com o valor médio
    ponderado pelas unidades (sem misturar itens do inventário Steam com
    linhas adicionadas à mão). Devolve "ok", "nada" (menos de 2 lotes) ou
    "misto" (algum lote com valor e outro sem: juntar inventaria um
    preço, então não junta)."""
    def _mut(positions):
        lista = list(positions) if isinstance(positions, list) else []
        # Lotes fora do inventário (anunciados ou vendidos) ficam como estão:
        # juntar com eles misturaria o que a pessoa ainda tem com o que talvez
        # já tenha vendido (revisão 16/11). Também não mistura origem steam/manual.
        candidatos = [p for p in lista if p.get("name") == name and not p.get("fora_desde")]
        steam_lotes = [p for p in candidatos if p.get("source") == "steam"]
        manuais = [p for p in candidatos if p.get("source") != "steam"]
        lotes = steam_lotes if len(steam_lotes) >= 2 else (manuais if len(manuais) >= 2 else [])
        if len(lotes) < 2:
            return False, lista, "nada"
        com_valor = [p for p in lotes if p.get("cost") is not None]
        if com_valor and len(com_valor) != len(lotes):
            return False, lista, "misto"
        unidades = sum(int(p.get("quantity") or 1) for p in lotes)
        custo = (round(sum(float(p["cost"]) * int(p.get("quantity") or 1)
                           for p in lotes) / unidades, 2)
                 if com_valor else None)
        primeiro = lista.index(lotes[0])
        unido = {**lotes[0], "quantity": unidades, "cost": custo}
        unido.pop("lote", None)
        restantes = [p for p in lista if not any(p is l for l in lotes)]
        restantes.insert(min(primeiro, len(restantes)), unido)
        return True, restantes, "ok"

    _, status = user_store.update_user_json(steamid, _KIND, list, _mut, path=path)
    return status
