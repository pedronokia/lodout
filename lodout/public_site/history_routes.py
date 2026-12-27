"""Blueprint do histórico pessoal -- `/conta/historico`.

O ponto é gravado em `account.py:conta()` (toda visita a `/conta`
registra o valor atual, com dedup -- ver `user_history.
record_if_changed`). Esta tela exibe a série já guardada e, desde 16/11,
os itens que a pessoa marcou como vendidos na conta (`user_vendidos`).
"""
from __future__ import annotations

import time

from flask import (
    Blueprint, flash, make_response, redirect, render_template, request, session, url_for,
)

from lodout.public_site.i18n import nome_item as localize_name
from lodout.public_site import fmt, raridade, user_vendidos
from lodout.public_site.watchlist_routes import _scan_lookup
from lodout.public_site.auth import csrf_protect, csrf_token, login_required
from lodout.public_site.rate_limit import (
    MUTATION_MAX_HITS, MUTATION_WINDOW_S, rate_limited,
)

bp = Blueprint("history", __name__)


@bp.route("/conta/historico")
@login_required
def listar():
    steamid = session["steamid"]
    # Registros antigos de compra e venda de "Meus trades" (até 17/11)
    # vêm para "Itens vendidos" (user_trocas.migrar_trades_antigos).
    from lodout.public_site import user_trocas
    user_trocas.migrar_trades_antigos(steamid)

    brutos = user_vendidos.load(steamid)
    # Imagem de cada item, como em Favoritos (27/12): só leitura local.
    imagens = raridade.completar_com_catalogo(
        _scan_lookup(), [v["name"] for v in brutos if v.get("name")])
    vendidos_todos = []
    for i, v in enumerate(brutos):
        pnl = float(v.get("pnl") or 0)
        recebeu = float(v.get("net_received") or 0)
        vendidos_todos.append({
            "index": i,
            "venda_id": v.get("id") or "",
            "nome": localize_name(v.get("name") or ""),
            "nome_steam": v.get("name") or "",
            "quantidade": int(v.get("quantity") or 1),
            "data": fmt.data_hora_br(v.get("sell_ts") or 0)[:10],
            "pagou_fmt": fmt.brl(v.get("buy_cost")),
            "vendeu_fmt": fmt.brl(v.get("sell_price")),
            "recebeu": recebeu,
            "recebeu_fmt": fmt.brl(v.get("net_received")),
            "pnl": pnl,
            "lucro_fmt": ("+" if pnl > 0 else "") + fmt.brl(pnl),
            "lucro_classe": "valor-positivo" if pnl > 0 else "valor-negativo" if pnl < 0 else "",
            "ts": v.get("sell_ts") or 0,
            # Venda marcada na conta ("Vendi") volta para a conta ao desfazer;
            # a registrada à mão em "Meus trades" (até 17/11) só é apagada.
            "da_conta": v.get("source") == "conta",
            **raridade.icone_raridade(imagens.get(v.get("name") or "")),
        })

    busca = (request.args.get("q") or "").strip()[:120]
    ordem = (request.args.get("ordem") or "recentes").strip().lower()
    if ordem not in ("recentes", "maior_lucro", "menor_lucro", "maior_venda"):
        ordem = "recentes"
    resultado = (request.args.get("resultado") or "todos").strip().lower()
    if resultado not in ("todos", "lucro", "prejuizo"):
        resultado = "todos"

    vendidos = list(vendidos_todos)
    if busca:
        q_low = busca.lower()
        vendidos = [
            v for v in vendidos
            if q_low in v["nome"].lower() or q_low in v["nome_steam"].lower()
        ]
    if resultado == "lucro":
        vendidos = [v for v in vendidos if v["pnl"] > 0]
    elif resultado == "prejuizo":
        vendidos = [v for v in vendidos if v["pnl"] < 0]

    if ordem == "maior_lucro":
        vendidos.sort(key=lambda v: (-v["pnl"], -v["ts"]))
    elif ordem == "menor_lucro":
        vendidos.sort(key=lambda v: (v["pnl"], -v["ts"]))
    elif ordem == "maior_venda":
        vendidos.sort(key=lambda v: (-v["recebeu"], -v["ts"]))
    else:
        vendidos.sort(key=lambda v: -v["ts"])

    contagem_resultado = {
        "todos": len(vendidos_todos),
        "lucro": sum(1 for v in vendidos_todos if v["pnl"] > 0),
        "prejuizo": sum(1 for v in vendidos_todos if v["pnl"] < 0),
    }
    total_vendidos = sum(v.get("pnl") or 0 for v in brutos)
    total_recebido = sum(v.get("net_received") or 0 for v in brutos)
    total_pago = sum((v.get("buy_cost") or 0) * int(v.get("quantity") or 1) for v in brutos)
    no_lucro_n = sum(1 for v in brutos if (v.get("pnl") or 0) > 0)
    resumo_vendas = None
    if brutos:
        roi_pct = ((total_vendidos / total_pago) * 100.0) if total_pago > 0 else None
        if roi_pct is not None:
            sinal_roi = "+" if roi_pct > 0 else ""
            roi_txt = f"{sinal_roi}{roi_pct:.1f}% sobre o pago".replace(".", ",")
        else:
            roi_txt = "já sem a taxa da Steam"
        taxa_lucro = int(round((no_lucro_n / len(brutos)) * 100))
        resumo_vendas = {
            "lucro_fmt": ("+" if total_vendidos > 0 else "") + fmt.brl(total_vendidos),
            "lucro_classe": ("valor-positivo" if total_vendidos > 0 else
                             "valor-negativo" if total_vendidos < 0 else ""),
            "roi_txt": roi_txt,
            "recebido_fmt": fmt.brl(total_recebido),
            "pago_fmt": fmt.brl(total_pago),
            "total_vendas": len(brutos),
            "no_lucro_n": no_lucro_n,
            "taxa_lucro_pct": taxa_lucro,
        }

    return render_template(
        "conta_historico.html",
        vendidos=vendidos,
        total_vendas_bruto=len(vendidos_todos),
        resumo_vendas=resumo_vendas,
        busca_hist=busca,
        ordem_hist=ordem,
        resultado_hist=resultado,
        contagem_resultado=contagem_resultado,
        filtros_ativos=bool(busca or resultado != "todos" or ordem != "recentes"),
        vendidos_total_fmt=("+" if total_vendidos > 0 else "") + fmt.brl(total_vendidos),
        vendidos_total_classe=("valor-positivo" if total_vendidos > 0 else
                               "valor-negativo" if total_vendidos < 0 else ""),
        csrf_token=csrf_token(),
    )


@bp.route("/conta/historico/vendidos/<int:index>/desfazer", methods=["POST"])
@rate_limited(MUTATION_MAX_HITS, MUTATION_WINDOW_S)
@login_required
@csrf_protect
def desfazer_venda(index: int):
    """Marcou "Vendi" por engano: a venda sai do histórico e o item volta
    para a conta com o valor pago, na aba "Fora do inventário" (revisão
    16/11, rodada 2; antes só dava para apagar, e o item sumia de vez)."""
    from lodout.public_site import recuperar_posicoes, user_portfolio
    steamid = session["steamid"]
    venda_id = (request.form.get("venda_id") or "").strip() or None
    venda_name = (request.form.get("venda_name") or "").strip() or None
    venda_ts_raw = (request.form.get("venda_ts") or "").strip()
    venda_ts = None
    if venda_ts_raw:
        try:
            venda_ts = float(venda_ts_raw)
        except ValueError:
            venda_ts = None
    tirado = user_vendidos.remover(
        steamid, index, venda_id=venda_id, sell_ts=venda_ts, name=venda_name)
    if not tirado:
        return redirect(url_for("history.listar"))
    nome = tirado.get("name") or ""
    if tirado.get("source") != "conta":
        flash(f"A venda de {localize_name(nome)} saiu do histórico.", "success")
        return redirect(url_for("history.listar"))
    if nome and tirado.get("buy_cost") is not None:
        user_portfolio.devolver_lote(steamid, user_vendidos.posicao_de_volta(tirado, time.time()))
        recuperar_posicoes.deixar_de_ignorar(steamid, nome)
    flash(f"Venda desfeita: {localize_name(nome)} voltou para a sua conta "
          "como “fora do inventário”.", "success")
    return redirect(url_for("account.conta", filtro="fora"))


@bp.route("/conta/historico/tabela.csv")
@login_required
def exportar_csv():
    """Exporta os itens vendidos como planilha (.csv) no padrão do Excel em
    português (separador ";", vírgula decimal, BOM UTF-8 e proteção contra
    injeção de fórmula, igual ao /conta/tabela.csv)."""
    import csv
    import io
    from lodout.public_site.account import _celula_csv, _num_csv

    steamid = session["steamid"]
    from lodout.public_site import user_trocas
    user_trocas.migrar_trades_antigos(steamid)
    brutos = sorted(user_vendidos.load(steamid), key=lambda v: -(v.get("sell_ts") or 0))

    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";", lineterminator="\r\n")
    escritor.writerow([
        "Item", "Nome na Steam", "Quantidade", "Vendido em",
        "Pagou (cada)", "Vendeu (cada)", "Recebeu", "Lucro",
    ])
    for v in brutos:
        nome_steam = v.get("name") or ""
        escritor.writerow([
            _celula_csv(localize_name(nome_steam)),
            _celula_csv(nome_steam),
            int(v.get("quantity") or 1),
            fmt.data_hora_br(v.get("sell_ts") or 0)[:10],
            _num_csv(v.get("buy_cost")),
            _num_csv(v.get("sell_price")),
            _num_csv(v.get("net_received")),
            _num_csv(v.get("pnl")),
        ])
    nome = time.strftime("lodout-historico-%Y-%m-%d.csv", time.gmtime())
    resp = make_response("\ufeff" + saida.getvalue())
    resp.headers["Content-Type"] = "text/csv; charset=utf-8"
    resp.headers["Content-Disposition"] = f'attachment; filename="{nome}"'
    resp.headers["Cache-Control"] = "no-store"
    return resp
