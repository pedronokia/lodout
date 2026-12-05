"""Blueprint de recompensas e bordas equipáveis — `/conta/recompensas`."""
from __future__ import annotations

from flask import (
    Blueprint, flash, redirect, render_template, request, session, url_for,
)

from lodout.public_site import user_rewards
from lodout.public_site.auth import csrf_protect, csrf_token, login_required
from lodout.public_site.rate_limit import (
    MUTATION_MAX_HITS, MUTATION_WINDOW_S, rate_limited,
)

bp = Blueprint("rewards", __name__)


@bp.route("/conta/recompensas")
@login_required
def listar():
    steamid = session["steamid"]
    recompensas = user_rewards.avaliar_recompensas(steamid)
    return render_template(
        "conta_recompensas.html",
        recompensas=recompensas,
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
    return redirect(url_for("rewards.listar"))
