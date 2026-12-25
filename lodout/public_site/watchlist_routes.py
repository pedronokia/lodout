"""Blueprint da watchlist pessoal -- `/conta/watchlist`.

Avalia as regras com `alerts.evaluate_item` (sem alteração), usando só
dado já compartilhado -- preço (`PriceCache`), volume/oferta
(`signals.load_item_volume`/`load_item_supply`) e nota (último scan
público). Zero chamada nova à Steam por visita à página -- mesmo
princípio da Fase 1.
"""
from __future__ import annotations

import math
import threading
import time

from flask import (
    Blueprint, current_app, flash, has_app_context, make_response, redirect, render_template,
    request, session, url_for,
)

from lodout import alerts, scan_store, signals
from lodout.public_site.i18n import nome_item as localize_name
from lodout.prices import PriceCache
from lodout.public_site import (
    encomenda,
    catalogo, discord_notify, favoritos_novidades, favoritos_semana, fmt, raridade,
    user_watchlist, user_webhook,
)
from lodout.public_site.auth import csrf_protect, csrf_token, login_required
from lodout.public_site.rate_limit import (
    MUTATION_MAX_HITS, MUTATION_WINDOW_S, rate_limited,
)

bp = Blueprint("watchlist", __name__)

_RULE_FIELDS = (
    "price_below", "price_drop_pct", "volume_spike", "supply_drop",
    "score_above",
)
_MAX_NOME = 200
_MAX_PRECO = 10_000_000.0


def _regras_com_alvo(item: dict) -> dict:
    regras = dict(item.get("rules") or {})
    if not regras.get("price_below") and item.get("target"):
        regras["price_below"] = item["target"]
    return regras


def _scan_lookup() -> dict:
    """{name: resultado bruto} do último scan público -- leitura, sem
    rede. Serve tanto pra nota (_avaliar já usava) quanto pra ícone/
    raridade (achado 2026-11-07: a watchlist não mostrava ícone nenhum,
    só nome em texto -- os outros itens persistidos por usuário, mesmo
    sendo watchlist/trades e não candidato do scan, cruzam pelo nome do
    mesmo jeito que ranking_page() já faz)."""
    scan = scan_store.load_last_scan()
    if not scan:
        return {}
    return {r["name"]: r for r in scan["results"]}


def _preco_atual(name: str, por_nome_scan: dict, cache: PriceCache) -> "float | None":
    raw = por_nome_scan.get(name)
    if raw and isinstance(raw.get("price"), (int, float)):
        return float(raw["price"])
    preco = cache.get(name)
    if preco is not None:
        return preco
    return catalogo.precos([name]).get(name)


def _avaliar(items: list[dict]) -> list[dict]:
    cache = PriceCache()
    nomes = [it["name"] for it in items]
    por_nome_scan = _scan_lookup()
    # Item fora da coleta: imagem e preço do dia vêm do catálogo do
    # Mercado (leitura local), como na conta -- antes ficava "—".
    imagens = raridade.completar_com_catalogo(por_nome_scan, nomes)
    precos = {}
    for n in nomes:
        raw = por_nome_scan.get(n)
        if raw and isinstance(raw.get("price"), (int, float)):
            precos[n] = float(raw["price"])
        else:
            precos[n] = cache.get(n)
    sem_preco = [n for n, p in precos.items() if p is None]
    if sem_preco:
        precos.update(catalogo.precos(sem_preco))
    out = []
    for it in items:
        name = it["name"]
        price = precos.get(name)
        raw = por_nome_scan.get(name)
        score = raw.get("score") if raw else None
        alertas = alerts.evaluate_item(
            it, price,
            volume_history=signals.load_item_volume(name),
            supply_history=signals.load_item_supply(name),
            current_score=score,
        )
        out.append({
            **it,
            "preco_abaixo": (it.get("rules") or {}).get("price_below") or it.get("target") or "",
            "name_fmt": localize_name(name),
            "price": price,
            "price_fmt": fmt.brl(price),
            # Encomenda sugerida (17/11, a mesma do Ranking): a watchlist é
            # a lista do que a pessoa quer comprar; o valor é copiável.
            "encomenda": encomenda.sugestao(price, raw.get("encomenda") if raw else None),
            "encomenda_nao": encomenda.sem_vantagem(price, raw.get("encomenda") if raw else None),
            "score": score,
            # O "alvo" de quando o item foi adicionado também é um alerta
            # de preço (alerts.evaluate_item); antes a tabela dizia "sem
            # regra" mesmo com ele (revisão 2026-11-16).
            "rules_resumo": alerts.format_rules_summary(_regras_com_alvo(it))
                            or "Nenhum alerta ainda",
            "alertas": alertas,
            "disparado": bool(alertas),
            **raridade.icone_raridade(imagens.get(name)),
        })
    return out


def _rules_do_form() -> dict:
    rules = {}
    for campo in _RULE_FIELDS:
        bruto = (request.form.get(campo) or "").strip()
        if not bruto:
            continue
        try:
            if campo == "price_below":
                valor = fmt.ler_reais(bruto)
            else:
                valor = float(bruto.replace(",", "."))
        except ValueError:
            raise ValueError(campo)
        if not math.isfinite(valor) or valor <= 0:
            raise ValueError(campo)
        if campo == "price_below" and valor > _MAX_PRECO:
            raise ValueError(campo)
        if campo in ("price_drop_pct", "score_above") and valor > 100:
            raise ValueError(campo)
        if campo == "score_above" and not valor.is_integer():
            raise ValueError(campo)
        rules[campo] = valor
    return rules


def _montar_texto_alertas(items: list[dict]) -> str:
    if len(items) == 1:
        it = items[0]
        return (f"Lodout: {it['name_fmt']} disparou um alerta — "
                f"{'; '.join(a['label'] for a in it['alertas'])}")
    linhas = [
        f"- {it['name_fmt']}: {'; '.join(a['label'] for a in it['alertas'])}"
        for it in items[:10]
    ]
    if len(items) > 10:
        linhas.append(f"... e mais {len(items) - 10} itens")
    return (f"Lodout: {len(items)} alertas disparados nos seus favoritos:\n"
            + "\n".join(linhas))


def _notificar_discord(steamid: str, items_avaliados: list[dict],
                       url: str) -> None:
    """Agrupa os alertas disparados agora em UMA única mensagem pro Discord
    do usuário, com reserva atômica (dedup de 1h) e backoff curto em falha.

    Em produção envia em thread daemon para nunca segurar a resposta HTTP de
    `/conta/watchlist`; em testes (`TESTING=True`) executa de forma síncrona."""
    if not url:
        return
    disparados = [it for it in items_avaliados if it["disparado"]]
    if not disparados:
        return
    reservados = user_webhook.reservar_notificacoes(
        steamid, [it["name"] for it in disparados])
    if not reservados:
        return
    por_nome: dict[str, dict] = {}
    for it in disparados:
        por_nome.setdefault(it["name"], it)
    a_enviar = [por_nome[nome] for nome in reservados if nome in por_nome]
    if not a_enviar:
        return
    texto = _montar_texto_alertas(a_enviar)
    nomes_enviados = [it["name"] for it in a_enviar]

    def _enviar_e_tratar() -> None:
        if not discord_notify.enviar(url, texto):
            user_webhook.registrar_falha(steamid, nomes_enviados)

    sincrono = not has_app_context() or bool(current_app.config.get("TESTING"))
    if sincrono:
        _enviar_e_tratar()
    else:
        threading.Thread(
            target=_enviar_e_tratar, daemon=True, name="watchlist-discord",
        ).start()


@bp.route("/conta/watchlist")
@bp.route("/conta/favoritos")
@login_required
def listar():
    steamid = session["steamid"]
    items = user_watchlist.load_items(steamid)
    avaliados = _avaliar(items)
    webhook_url = user_webhook.get_webhook_url(steamid)
    _notificar_discord(steamid, avaliados, webhook_url)
    # Wave 19 (05/12): o que mudou desde a última visita, sem Discord.
    novidades = favoritos_novidades.registrar_visita(steamid, avaliados)
    # De quando são os preços (auditoria 29/11: a página não dizia).
    scan = scan_store.load_last_scan()
    idade_precos = (f"Preços coletados {scan_store.idade_txt(scan['ts'])}."
                    if scan and scan.get("ts") else None)
    comparaveis = [it["name"] for it in avaliados if it.get("score") is not None][:3]
    from lodout.public_site import afiliados
    _loja_mais_barata(avaliados)
    return render_template(
        "conta_watchlist.html", items=avaliados,
        comparaveis=comparaveis,
        idade_precos=idade_precos, novidades=novidades,
        semana=favoritos_semana.resumo(avaliados),
        parceiros_compra=afiliados.ativos(),
        csrf_token=csrf_token(),
        webhook_url=webhook_url,
        erro_webhook=bool(request.args.get("erro_webhook")),
    )


def _loja_mais_barata(avaliados: "list[dict]") -> None:
    """07/12: põe em `loja_barata` a loja parceira com preço (até 36 h)
    mais barato que o de hoje na Steam. Só lê o banco local."""
    from lodout.public_site import server as _srv
    for it in avaliados:
        preco = it.get("price")
        if not isinstance(preco, (int, float)) or preco <= 0:
            continue
        barata = next((p for p in _srv._parceiros_com_preco(it["name"])
                       if "preco_reais" in p), None)
        if barata and barata["preco_reais"] < preco:
            it["loja_barata"] = barata


def contar_novidades(steamid: str) -> int:
    """Para o menu da conta (context processor do server)."""
    return favoritos_novidades.contar(steamid, _avaliar, user_watchlist.load_items)


@bp.route("/conta/watchlist/webhook", methods=["POST"])
@rate_limited(MUTATION_MAX_HITS, MUTATION_WINDOW_S)
@login_required
@csrf_protect
def salvar_webhook():
    steamid = session["steamid"]
    url = (request.form.get("webhook_url") or "").strip()
    # URL vazia limpa o webhook (válido); URL não-vazia precisa bater
    # com o formato oficial da Discord -- ver discord_notify.url_valida.
    if url and not discord_notify.url_valida(url):
        return redirect(url_for("watchlist.listar", erro_webhook="1"))
    user_webhook.set_webhook_url(steamid, url)
    return redirect(url_for("watchlist.listar"))


@bp.route("/conta/watchlist", methods=["POST"])
@rate_limited(MUTATION_MAX_HITS, MUTATION_WINDOW_S)
@login_required
@csrf_protect
def adicionar():
    steamid = session["steamid"]
    name = (request.form.get("name") or "").strip()
    if not name or len(name) > _MAX_NOME:
        flash("Informe um nome válido para o item.", "error")
        return redirect(url_for("watchlist.listar"))

    target_raw = (request.form.get("target") or "").strip()
    try:
        target = fmt.ler_reais(target_raw) if target_raw else 0.0
    except ValueError:
        flash(
            "O preço-alvo precisa ser um número válido e igual ou maior que zero.",
            "error",
        )
        return redirect(url_for("watchlist.listar"))
    if not math.isfinite(target) or target < 0 or target > _MAX_PRECO:
        flash(
            "O preço-alvo precisa ser um número válido e igual ou maior que zero.",
            "error",
        )
        return redirect(url_for("watchlist.listar"))

    atuais = user_watchlist.load_items(steamid)
    # 25/12: favoritar de novo criava uma linha repetida, e "remover"
    # apagava as duas. Agora só o preço do aviso muda, se veio um.
    repetido = next((it for it in atuais if it.get("name") == name), None)
    if repetido is not None:
        if target > 0:
            regras = dict(repetido.get("rules") or {}, price_below=target)
            user_watchlist.update_rules(steamid, name, regras)
            flash("Esse item já estava nos favoritos. O preço do aviso foi atualizado.", "success")
        else:
            flash("Esse item já está nos seus favoritos.", "success")
        return redirect(url_for("watchlist.listar"))

    if len(atuais) >= user_watchlist.MAX_ITEMS:
        flash(
            f"Limite de {user_watchlist.MAX_ITEMS} itens nos favoritos atingido. "
            "Remova algum antes de adicionar outro.",
            "error",
        )
        return redirect(url_for("watchlist.listar"))

    user_watchlist.add_item(steamid, name, target)
    return redirect(url_for("watchlist.listar"))


@bp.route("/conta/watchlist/<path:name>/regras", methods=["POST"])
@rate_limited(MUTATION_MAX_HITS, MUTATION_WINDOW_S)
@login_required
@csrf_protect
def editar_regras(name: str):
    steamid = session["steamid"]
    try:
        rules = _rules_do_form()
    except ValueError:
        flash(
            "Alertas não salvos. Use números maiores que zero; percentual "
            "e nota até 100, nota inteira.",
            "error",
        )
        return redirect(url_for("watchlist.listar"))

    baseline_raw = (request.form.get("baseline_price") or "").strip()
    baseline = None
    if baseline_raw:
        try:
            baseline = fmt.ler_reais(baseline_raw)
        except ValueError:
            flash(
                "O preço-base precisa ser um número válido maior que zero.",
                "error",
            )
            return redirect(url_for("watchlist.listar"))
        if not math.isfinite(baseline) or baseline <= 0 or baseline > _MAX_PRECO:
            flash(
                "O preço-base precisa ser um número válido maior que zero.",
                "error",
            )
            return redirect(url_for("watchlist.listar"))

    # Sem baseline informado mas com price_drop_pct: começa a contar a
    # queda a partir do preço guardado agora (coleta, cache ou catálogo).
    if rules.get("price_drop_pct") and baseline is None:
        baseline = _preco_atual(name, _scan_lookup(), PriceCache())
    user_watchlist.update_rules(steamid, name, rules, baseline_price=baseline)
    return redirect(url_for("watchlist.listar"))


@bp.route("/conta/watchlist/<path:name>/remover", methods=["POST"])
@rate_limited(MUTATION_MAX_HITS, MUTATION_WINDOW_S)
@login_required
@csrf_protect
def remover(name: str):
    steamid = session["steamid"]
    user_watchlist.remove_item(steamid, name)
    return redirect(url_for("watchlist.listar"))


@bp.route("/conta/watchlist/tabela.csv")
@bp.route("/conta/favoritos/tabela.csv")
@login_required
def exportar_csv():
    """Exporta a lista de favoritos e alertas como planilha (.csv) no padrão
    do Excel em português (separador ";", vírgula decimal, BOM UTF-8 e
    proteção contra injeção de fórmula)."""
    import csv
    import io
    from lodout.public_site.account import _celula_csv, _num_csv

    steamid = session["steamid"]
    avaliados = _avaliar(user_watchlist.load_items(steamid))

    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";", lineterminator="\r\n")
    escritor.writerow([
        "Item", "Nome na Steam", "Preço hoje", "Nota",
        "Avisar abaixo de", "Alerta ativo",
    ])
    for it in avaliados:
        escritor.writerow([
            _celula_csv(it.get("name_fmt") or localize_name(it.get("name") or "")),
            _celula_csv(it.get("name") or ""),
            _num_csv(it.get("price")),
            it.get("score") if it.get("score") is not None else "",
            _num_csv(it.get("preco_abaixo")),
            "sim" if it.get("triggered") else "não",
        ])
    nome = time.strftime("lodout-favoritos-%Y-%m-%d.csv", time.gmtime())
    resp = make_response("\ufeff" + saida.getvalue())
    resp.headers["Content-Type"] = "text/csv; charset=utf-8"
    resp.headers["Content-Disposition"] = f'attachment; filename="{nome}"'
    resp.headers["Cache-Control"] = "no-store"
    return resp
