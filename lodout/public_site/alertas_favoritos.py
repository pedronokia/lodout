"""Alerta pessoal no Discord enviado pelo worker (Wave 19, Lote 3, 05/12).

Antes, as regras dos favoritos só eram avaliadas quando a pessoa abria
`/conta/favoritos`: quem configurou o Discord e não abria o site nunca era
avisado. Agora o worker, ao fim de cada coleta completa, avalia os
favoritos de quem tem webhook e manda UMA mensagem por conta com os
alertas que passaram a disparar desde a avaliação anterior (por borda: o
mesmo alerta que continua disparado não é repetido a cada coleta).

Só dado já guardado (a coleta que acabou, o cache de preços e o
catálogo): nenhuma consulta à Steam. A mensagem vai para o webhook que a
própria pessoa cadastrou. Na primeira avaliação de uma conta, o estado é
só registrado, sem mensagem: os alertas que já estavam disparados foram
avisados quando a pessoa abriu a página.
"""
from __future__ import annotations

import logging
import time

from lodout import alerts, signals
from lodout.localization import localize_name
from lodout.prices import PriceCache
from lodout.public_site import (
    catalogo, discord_notify, user_store, user_watchlist, user_webhook,
)

_logger = logging.getLogger(__name__)
_KIND = "alerta_worker"
_SEP = "\x1f"


def _avaliar(items: "list[dict]", por_nome: dict, cache) -> "list[dict]":
    nomes = [it["name"] for it in items if it.get("name")]
    precos = {}
    for n in nomes:
        raw = por_nome.get(n)
        if raw and isinstance(raw.get("price"), (int, float)):
            precos[n] = float(raw["price"])
        else:
            precos[n] = cache.get(n)
    faltam = [n for n, p in precos.items() if p is None]
    if faltam:
        precos.update(catalogo.precos(faltam))
    out = []
    for it in items:
        nome = it.get("name")
        if not nome:
            continue
        raw = por_nome.get(nome)
        alertas = alerts.evaluate_item(
            it, precos.get(nome),
            volume_history=signals.load_item_volume(nome),
            supply_history=signals.load_item_supply(nome),
            current_score=raw.get("score") if raw else None,
        )
        out.append({"name": nome, "name_fmt": localize_name(nome), "alertas": alertas})
    return out


def _texto(itens: "list[dict]") -> str:
    if len(itens) == 1:
        it = itens[0]
        return (f"Lodout: {it['name_fmt']} disparou um alerta — "
                f"{'; '.join(it['labels'])}")
    linhas = [f"- {it['name_fmt']}: {'; '.join(it['labels'])}" for it in itens[:10]]
    if len(itens) > 10:
        linhas.append(f"... e mais {len(itens) - 10} itens")
    return (f"Lodout: {len(itens)} alertas novos nos seus favoritos:\n"
            + "\n".join(linhas))


def _eh_de_nota(chave: str) -> bool:
    return chave.split(_SEP, 1)[-1].startswith(alerts.ROTULO_NOTA)


def verificar_e_enviar(resultados: "list[dict]", agora: "float | None" = None,
                       reserva: bool = False) -> dict:
    """Avalia todas as contas com webhook. Devolve contagens (para o log).

    `reserva` (11/12): a coleta saiu sem a fila de encomendas e a nota caiu
    sem o mercado mudar. O alerta de nota não é avaliado nessa coleta e o
    estado dele fica como estava: assim ele não "volta a disparar" quando a
    fila voltar e a nota subir de novo."""
    agora = time.time() if agora is None else agora
    por_nome = {r["name"]: r for r in resultados or [] if r.get("name")}
    cache = PriceCache()
    res = {"contas": 0, "enviadas": 0, "falhas": 0, "primeira_vez": 0}
    for sid in user_store.steamids_com_dado("webhook"):
        url = user_webhook.get_webhook_url(sid)
        items = user_watchlist.load_items(sid) if url else []
        if not url or not items:
            continue
        res["contas"] += 1
        try:
            avaliados = _avaliar(items, por_nome, cache)
        except Exception:
            _logger.warning("alerta dos favoritos: avaliação falhou", exc_info=True)
            continue
        if reserva:
            avaliados = [{**it, "alertas": [a for a in it["alertas"]
                                            if a.get("rule") != "score_above"]}
                         for it in avaliados]
        ativos = {f"{it['name']}{_SEP}{a['label']}"
                  for it in avaliados for a in it["alertas"] if a.get("label")}
        estado = user_store.load_user_json(sid, _KIND, None)
        if reserva and isinstance(estado, dict):
            ativos |= {k for k in estado.get("ativos") or [] if _eh_de_nota(k)}
        if not isinstance(estado, dict):
            user_store.save_user_json(sid, _KIND, {"ativos": sorted(ativos), "ts": agora})
            res["primeira_vez"] += 1
            continue
        antes = set(estado.get("ativos") or [])
        novos = []
        for it in avaliados:
            labels = [a["label"] for a in it["alertas"]
                      if a.get("label") and f"{it['name']}{_SEP}{a['label']}" not in antes]
            if labels:
                novos.append({**it, "labels": labels})
        salvar = ativos
        if novos:
            if discord_notify.enviar(url, _texto(novos)):
                res["enviadas"] += 1
            else:
                # Falhou: os novos ficam de fora do estado para tentar de
                # novo na próxima coleta.
                res["falhas"] += 1
                salvar = ativos - {f"{it['name']}{_SEP}{l}" for it in novos for l in it["labels"]}
        user_store.save_user_json(sid, _KIND, {"ativos": sorted(salvar), "ts": agora})
    return res
