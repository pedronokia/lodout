"""Blueprint de recompensas e bordas equipáveis — `/conta/recompensas`."""
from __future__ import annotations

from flask import (
    Blueprint, flash, redirect, render_template, request, session, url_for,
)

from lodout.public_site import afiliados, user_rewards
from lodout.public_site.auth import csrf_protect, csrf_token, login_required
from lodout.public_site.rate_limit import (
    MUTATION_MAX_HITS, MUTATION_WINDOW_S, rate_limited,
)

bp = Blueprint("rewards", __name__)

_FILTROS_VALIDOS = ("todas", "desbloqueadas", "bloqueadas")


@bp.route("/conta/recompensas")
@login_required
def listar():
    steamid = session["steamid"]
    recompensas = user_rewards.avaliar_recompensas(steamid)
    filtro = (request.args.get("filtro") or "todas").strip().lower()
    if filtro not in _FILTROS_VALIDOS:
        filtro = "todas"
    if filtro == "desbloqueadas":
        itens_visiveis = [it for it in recompensas["itens"] if it["desbloqueada"]]
    elif filtro == "bloqueadas":
        itens_visiveis = [it for it in recompensas["itens"] if not it["desbloqueada"]]
    else:
        itens_visiveis = recompensas["itens"]
    return render_template(
        "conta_recompensas.html",
        recompensas=recompensas,
        itens_visiveis=itens_visiveis,
        filtro_ativo=filtro,
        parceiros_compra=afiliados.ativos(),
        csrf_token=csrf_token(),
    )


@bp.route("/conta/recompensas/equipar", methods=["POST"])
@rate_limited(MUTATION_MAX_HITS, MUTATION_WINDOW_S)
@login_required
@csrf_protect
def equipar():
    steamid = session["steamid"]
    borda = request.form.get("borda", "")
    ok, msg = user_rewards.set_equipped(steamid, borda)
    flash(msg, "ok" if ok else "erro")
    filtro = (request.form.get("filtro") or "").strip().lower()
    if filtro in ("desbloqueadas", "bloqueadas"):
        return redirect(url_for("rewards.listar", filtro=filtro))
    return redirect(url_for("rewards.listar"))
