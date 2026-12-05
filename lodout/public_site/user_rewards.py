"""Sistema de recompensas, patentes e bordas desbloqueáveis para o avatar.

Todas as conquistas são marcos objetivos de uso e organização da conta no
Lodout (sem prometer lucro nem incentivar compras). A escolha da borda
equipada fica salva em `user_data` sob `kind = "rewards"`, ganhando
automaticamente exportação LGPD (`/conta/exportar`) e exclusão irreversível
em `user_store.delete_user`.
"""
from __future__ import annotations

from pathlib import Path

from lodout.public_site import (
    user_history,
    user_portfolio,
    user_store,
    user_vendidos,
    user_watchlist,
    user_webhook,
)

KIND = "rewards"

# Catálogo fixo das 10 bordas equipáveis (ordem de progressão).
BORDAS: tuple[dict, ...] = (
    {
        "id": "cobalto",
        "nome": "Cobalto Lodout",
        "conquista": "Conta conectada",
        "descricao": "Entrou com sua conta da Steam no Lodout.",
        "raridade_label": "Padrão Lodout",
        "classe": "avatar-borda-cobalto",
    },
    {
        "id": "industrial",
        "nome": "Azul Industrial",
        "conquista": "Inventário acompanhado",
        "descricao": "Acompanha pelo menos 5 itens no inventário da conta.",
        "raridade_label": "Industrial",
        "classe": "avatar-borda-industrial",
        "acao_label": "Ver inventário",
        "acao_endpoint": "account.conta",
    },
    {
        "id": "militar",
        "nome": "Aço Militar",
        "conquista": "Primeiro custo anotado",
        "descricao": "Informou quanto pagou em pelo menos 1 item do inventário.",
        "raridade_label": "Nível Militar",
        "classe": "avatar-borda-militar",
        "acao_label": "Anotar custo",
        "acao_endpoint": "account.conta",
    },
    {
        "id": "restrito",
        "nome": "Roxo Restrito",
        "conquista": "Radar ligado",
        "descricao": "Adicionou pelo menos 1 item aos Favoritos para acompanhar.",
        "raridade_label": "Restrito",
        "classe": "avatar-borda-restrito",
        "acao_label": "Ir para Favoritos",
        "acao_endpoint": "watchlist.listar",
    },
    {
        "id": "esmeralda",
        "nome": "Esmeralda Gamma",
        "conquista": "Alerta configurado",
        "descricao": "Definiu preço-alvo ou regra num favorito, ou conectou alerta no Discord.",
        "raridade_label": "Gamma",
        "classe": "avatar-borda-esmeralda",
        "acao_label": "Configurar alerta",
        "acao_endpoint": "watchlist.listar",
    },
    {
        "id": "secreto",
        "nome": "Rosa Secreto",
        "conquista": "Primeira venda registrada",
        "descricao": "Registrou pelo menos 1 venda no Histórico da conta.",
        "raridade_label": "Secreto",
        "classe": "avatar-borda-secreto",
        "acao_label": "Ver Histórico",
        "acao_endpoint": "history.listar",
    },
    {
        "id": "safira",
        "nome": "Safira Doppler",
        "conquista": "Negociante ativo",
        "descricao": "Registrou pelo menos 5 vendas no Histórico da conta.",
        "raridade_label": "Doppler",
        "classe": "avatar-borda-safira",
        "acao_label": "Ver Histórico",
        "acao_endpoint": "history.listar",
    },
    {
        "id": "oculto",
        "nome": "Rubi Oculto",
        "conquista": "Inventário catalogado",
        "descricao": "Preencheu o valor pago em todos os itens da conta (mínimo 3 itens).",
        "raridade_label": "Oculto",
        "classe": "avatar-borda-oculto",
        "acao_label": "Preencher custos",
        "acao_endpoint": "account.conta",
    },
    {
        "id": "dourada",
        "nome": "Ouro Contrabando",
        "conquista": "Mestre do Lodout",
        "descricao": "Desbloqueou 5 outras bordas ou acompanhou a conta por 7 dias no histórico.",
        "raridade_label": "Especial",
        "classe": "avatar-borda-dourada",
    },
    {
        "id": "fade",
        "nome": "Gradiente Fade",
        "conquista": "Lenda do Lodout",
        "descricao": "Desbloqueou pelo menos 7 outras bordas da coleção do Lodout.",
        "raridade_label": "Fade",
        "classe": "avatar-borda-fade",
    },
)

_BORDAS_POR_ID: dict[str, dict] = {b["id"]: b for b in BORDAS}


PATENTES: tuple[tuple[int, str], ...] = (
    (0, "Recruta"),
    (2, "Operador"),
    (4, "Analista"),
    (6, "Colecionador"),
    (8, "Veterano"),
    (10, "Elite Lodout"),
)


def patente_por_desbloqueadas(n: int) -> str:
    atual = PATENTES[0][1]
    for minimo, nome in PATENTES:
        if n >= minimo:
            atual = nome
    return atual


def proxima_patente_por_desbloqueadas(n: int) -> "dict | None":
    for minimo, nome in PATENTES:
        if n < minimo:
            return {"nome": nome, "faltam": minimo - n, "alvo": minimo}
    return None


def trilha_patentes(n: int) -> list[dict]:
    atual_nome = patente_por_desbloqueadas(n)
    trilha: list[dict] = []
    for minimo, nome in PATENTES:
        if nome == atual_nome:
            estado = "atual"
        elif n >= minimo:
            estado = "conquistada"
        else:
            estado = "futura"
        trilha.append({"minimo": minimo, "nome": nome, "estado": estado})
    return trilha


def load_equipped(steamid: str, path: "Path | str | None" = None) -> "str | None":
    """Retorna o ID da borda equipada (ou None se nenhuma estiver ativa)."""
    dados = user_store.load_user_json(steamid, KIND, {}, path=path)
    if not isinstance(dados, dict):
        return None
    borda = dados.get("borda")
    if isinstance(borda, str) and borda in _BORDAS_POR_ID:
        return borda
    return None


def classe_borda_ativa(steamid: str, path: "Path | str | None" = None) -> str:
    """Classe CSS da borda equipada (ex.: `avatar-borda-cobalto`) ou `""`."""
    borda_id = load_equipped(steamid, path=path)
    if not borda_id:
        return ""
    return _BORDAS_POR_ID[borda_id]["classe"]


def _contar_dias_historico(historico: list[dict]) -> int:
    dias: set[str] = set()
    for p in historico:
        ts = p.get("ts")
        if isinstance(ts, (int, float)) and ts > 0:
            dias.add(str(int(ts // 86400)))
        elif isinstance(p.get("date"), str) and p["date"]:
            dias.add(p["date"][:10])
    return len(dias)


def _tem_alerta_configurado(favoritos: list[dict], steamid: str,
                            path: "Path | str | None" = None) -> bool:
    for item in favoritos:
        if isinstance(item.get("target"), (int, float)) and item["target"] > 0:
            return True
        regras = item.get("rules")
        if isinstance(regras, dict) and any(v not in (None, "", False, 0) for v in regras.values()):
            return True
    try:
        wh = user_webhook.load(steamid, path=path)
        if isinstance(wh, dict) and wh.get("url"):
            return True
    except Exception:
        pass
    return False


def avaliar_recompensas(steamid: str, path: "Path | str | None" = None) -> dict:
    """Calcula conquistas desbloqueadas, patente, progresso e borda equipada."""
    posicoes = user_portfolio.load_positions(steamid, path=path)
    favoritos = user_watchlist.load_items(steamid, path=path)
    vendidos = user_vendidos.load(steamid, path=path)
    historico = user_history.load_history(steamid, path=path)

    total_itens = len(posicoes)
    com_custo = sum(
        1 for p in posicoes
        if isinstance(p.get("cost"), (int, float)) and p["cost"] > 0
    )
    favoritos_n = len(favoritos)
    alerta_ok = _tem_alerta_configurado(favoritos, steamid, path=path)
    vendas_n = len(vendidos)
    dias_hist = _contar_dias_historico(historico)

    # Primeiro calcula as 8 conquistas base.
    base_estados: dict[str, tuple[bool, int, int, str]] = {
        "cobalto": (True, 1, 1, "1 / 1"),
        "industrial": (total_itens >= 5, min(total_itens, 5), 5, f"{min(total_itens, 5)} / 5 itens"),
        "militar": (com_custo >= 1, min(com_custo, 1), 1, f"{min(com_custo, 1)} / 1"),
        "restrito": (favoritos_n >= 1, min(favoritos_n, 1), 1, f"{min(favoritos_n, 1)} / 1"),
        "esmeralda": (alerta_ok, 1 if alerta_ok else 0, 1, "1 / 1" if alerta_ok else "0 / 1"),
        "secreto": (vendas_n >= 1, min(vendas_n, 1), 1, f"{min(vendas_n, 1)} / 1"),
        "safira": (vendas_n >= 5, min(vendas_n, 5), 5, f"{min(vendas_n, 5)} / 5 vendas"),
    }
    meta_oculto = max(total_itens, 3)
    oculto_ok = total_itens >= 3 and com_custo >= total_itens
    base_estados["oculto"] = (
        oculto_ok,
        min(com_custo, meta_oculto),
        meta_oculto,
        f"{min(com_custo, meta_oculto)} / {meta_oculto}",
    )

    outras_ok = sum(1 for ok, _, _, _ in base_estados.values() if ok)
    dourada_ok = outras_ok >= 5 or dias_hist >= 7
    if dias_hist >= 7 and outras_ok < 5:
        dourada_atual, dourada_meta = 7, 7
        dourada_txt = "7 / 7 dias"
    else:
        dourada_atual, dourada_meta = min(outras_ok, 5), 5
        dourada_txt = f"{dourada_atual} / 5 bordas"
    base_estados["dourada"] = (dourada_ok, dourada_atual, dourada_meta, dourada_txt)

    total_sem_fade = outras_ok + (1 if dourada_ok else 0)
    fade_ok = total_sem_fade >= 7
    base_estados["fade"] = (
        fade_ok,
        min(total_sem_fade, 7),
        7,
        f"{min(total_sem_fade, 7)} / 7 bordas",
    )

    equipada_id = load_equipped(steamid, path=path)
    if equipada_id and not base_estados.get(equipada_id, (False, 0, 1, ""))[0]:
        equipada_id = None

    itens: list[dict] = []
    equipada_obj: "dict | None" = None
    for b in BORDAS:
        bid = b["id"]
        ok, atual, meta, prog_txt = base_estados[bid]
        pct = 100 if ok else int(round((atual / meta) * 100)) if meta > 0 else 0
        eq = bid == equipada_id
        card = {
            **b,
            "desbloqueada": ok,
            "equipada": eq,
            "progresso_atual": atual,
            "progresso_meta": meta,
            "progresso_pct": max(0, min(100, pct)),
            "progresso_txt": prog_txt,
        }
        itens.append(card)
        if eq:
            equipada_obj = card

    desbloqueadas_n = sum(1 for it in itens if it["desbloqueada"])
    return {
        "itens": itens,
        "desbloqueadas_n": desbloqueadas_n,
        "bloqueadas_n": len(itens) - desbloqueadas_n,
        "total_n": len(itens),
        "progresso_total_pct": int(round((desbloqueadas_n / len(itens)) * 100)),
        "patente": patente_por_desbloqueadas(desbloqueadas_n),
        "proxima_patente": proxima_patente_por_desbloqueadas(desbloqueadas_n),
        "trilha_patentes": trilha_patentes(desbloqueadas_n),
        "borda_equipada": equipada_id,
        "borda_equipada_obj": equipada_obj,
        "metricas": {
            "total_itens": total_itens,
            "com_custo": com_custo,
            "favoritos_n": favoritos_n,
            "alerta_ok": alerta_ok,
            "vendas_n": vendas_n,
            "dias_hist": dias_hist,
        },
    }


def set_equipped(steamid: str, border_id: "str | None",
                 path: "Path | str | None" = None) -> tuple[bool, str]:
    """Equipa uma borda desbloqueada ou remove a borda atual (`""`/`None`)."""
    alvo = (border_id or "").strip()
    if not alvo:
        user_store.save_user_json(steamid, KIND, {"borda": None}, path=path)
        return True, "Borda removida do seu avatar."
    if alvo not in _BORDAS_POR_ID:
        return False, "Borda não encontrada."
    estado = avaliar_recompensas(steamid, path=path)
    alvo_obj = next((it for it in estado["itens"] if it["id"] == alvo), None)
    if not alvo_obj or not alvo_obj["desbloqueada"]:
        return False, "Desbloqueie esta conquista antes de equipar a borda."
    user_store.save_user_json(steamid, KIND, {"borda": alvo}, path=path)
    return True, f"Borda “{alvo_obj['nome']}” equipada no seu avatar."
