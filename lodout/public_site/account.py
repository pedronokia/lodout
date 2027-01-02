"""Blueprint de conta: "Entrar com Steam" + portfólio pessoal.

O dashboard público (`server.py`/`index.html`) continua anônimo e sem
conta, como na Fase 1 -- isto aqui é opcional, só pra quem quiser
acompanhar a própria carteira.
"""
from __future__ import annotations

import logging
import math
import re
import secrets
import time
import urllib.parse
from datetime import datetime
from statistics import median

from flask import (
    Blueprint, flash, jsonify, make_response, redirect, render_template, request,
    send_file, session, url_for,
)

from lodout import _paths, adesivos_colados, cases, cotacoes, portfolio, precos_lojas, scan_store
from lodout.localization import localize_name as _localize_name_pt
from lodout.public_site.i18n import nome_item as localize_name
from lodout.prices import PriceCache
from lodout.public_site import (
    afiliados,
    catalogo, encomenda, fmt, i18n, inventario, raridade, steam_openid, user_history, user_portfolio,
    user_rewards, user_store, user_trocas, user_vendidos, user_watchlist,
)
from lodout.public_site.auth import csrf_protect, csrf_token, login_required
from lodout.public_site.rate_limit import (
    CUSTO_MAX_HITS, CUSTO_WINDOW_S, LOGIN_MAX_HITS, LOGIN_WINDOW_S,
    MUTATION_MAX_HITS, MUTATION_WINDOW_S, rate_limited,
)
from lodout.public_site.profile_fetcher import (
    apagar_perfil_cache, avatar_redimensionado, caminho_avatar,
    fetch_public_profile,
)

bp = Blueprint("account", __name__)

_logger = logging.getLogger(__name__)


def _openid_return_to_matches(expected: "str | None") -> bool:
    if not expected or request.args.get("openid.return_to") != expected:
        return False

    expected_url = urllib.parse.urlsplit(expected)
    current_url = urllib.parse.urlsplit(request.base_url)
    if (expected_url.scheme, expected_url.netloc, expected_url.path) != (
            current_url.scheme, current_url.netloc, current_url.path):
        return False

    expected_query = urllib.parse.parse_qs(
        expected_url.query, keep_blank_values=True)
    return all(
        request.args.getlist(key) == values
        for key, values in expected_query.items()
    )


def _preco_do_dia(positions: "list[dict]"):
    """Preço de cada item da conta: o da coleta com nota em BRL quando
    existe; depois PriceCache (legado/testes); senão o do catálogo amplo
    (todo o Mercado, convertido do dólar). Só leitura local, sem rede."""
    scan = scan_store.load_last_scan()
    do_scan: dict = {}
    scan_ts = None
    visto_em: dict = {}
    if scan:
        scan_ts = scan.get("ts")
        for r in scan.get("results") or []:
            nome_r = r.get("name")
            preco_r = r.get("price")
            if nome_r and isinstance(preco_r, (int, float)):
                do_scan[nome_r] = float(preco_r)
                # 30/12: a hora do preço DESTE item; a coleta repete o último
                # quando a fonte não traz um novo.
                visto_em[nome_r] = r.get("coletado_em") or scan_ts
    cache = PriceCache()
    nomes = [p.get("name") for p in positions]
    faltam_cat = [n for n in nomes if n and n not in do_scan]
    do_catalogo = catalogo.precos(faltam_cat) if faltam_cat else {}
    datas: dict = {}

    def _preco(nome: str):
        if nome in do_scan:
            if visto_em.get(nome):
                datas[nome] = visto_em[nome]
            return do_scan[nome]
        preco = cache.get(nome)
        if preco is not None:
            datas[nome] = cache.ts(nome)
            return preco
        return do_catalogo.get(nome)

    meta_cat: dict = {}

    def _data(nome: str):
        """Quando o preço usado foi coletado (para "coletado há 3 h").
        As datas do catálogo vêm numa leitura só, na primeira pergunta."""
        if nome in datas:
            return datas[nome]
        if nome in do_catalogo:
            if not meta_cat:
                meta_cat.update(catalogo.metadados(list(do_catalogo)) or {"": {}})
            return (meta_cat.get(nome) or {}).get("atualizado_em")
        return None
    _preco.data = _data
    return _preco


def _scan_lookup() -> dict:
    """{name: resultado bruto} do último scan público -- só pro ícone/
    raridade/nota (achado 2026-11-07: o portfólio não mostrava ícone
    nenhum, igual watchlist/trades antes do mesmo fix -- ver
    raridade.py)."""
    scan = scan_store.load_last_scan()
    if not scan:
        return {}
    return {r["name"]: r for r in scan["results"]}


# Meta de lucro da pessoa (2026-11-15): começa em 20%, ela escolhe. Fica
# em user_data (kind "preferencias"), junto do resto do que é dela.
_META_LUCRO_PADRAO = 20
_META_LUCRO_MAX = 500
_MAX_NOME = 200
_MAX_QUANTIDADE = 10_000
_MAX_PRECO = 10_000_000.0


def _meta_lucro(steamid: str) -> int:
    """Meta de quem ainda não escolheu uma no item: a que valia para a conta
    toda até 30/12, ou o padrão."""
    prefs = user_store.load_user_json(steamid, "preferencias", {})
    try:
        meta = int((prefs or {}).get("meta_lucro_pct", _META_LUCRO_PADRAO))
    except (TypeError, ValueError):
        return _META_LUCRO_PADRAO
    return meta if 1 <= meta <= _META_LUCRO_MAX else _META_LUCRO_PADRAO


def _meta_do_item(pos: dict, padrao: int) -> int:
    meta = pos.get("meta_pct")
    return meta if isinstance(meta, int) and 1 <= meta <= _META_LUCRO_MAX else padrao


_PRECOS_VENDA: dict = {}


def _precos_da_venda(nome: str) -> "list[float]":
    """Os 30 dias de preço do item, guardados por até 1 h: a conta lê o
    histórico de cada item da lista (~3 ms cada na VM)."""
    agora = time.time()
    chave = (str(_paths.DATA_DIR), nome)
    achado = _PRECOS_VENDA.get(chave)
    if achado and 0 <= agora - achado[0] < 3600:
        return achado[1]
    precos = encomenda.precos_recentes(nome)
    if len(_PRECOS_VENDA) >= 3000:
        _PRECOS_VENDA.clear()
    _PRECOS_VENDA[chave] = (agora, precos)
    return precos


def _preco_antigo(quando) -> bool:
    """O preço guardado não é de hoje (Brasília)? Sem a hora, não afirma."""
    if not isinstance(quando, (int, float)) or quando <= 0:
        return False
    dia = datetime.fromtimestamp(quando, tz=fmt.FUSO_BR).date()
    return dia < datetime.fromtimestamp(time.time(), tz=fmt.FUSO_BR).date()


def _venda_sugerida(row: dict) -> "dict | None":
    """Por quanto anunciar esta linha (28/12), com o porquê já escrito."""
    if row.get("price") is None:
        return None
    s = encomenda.sugestao_venda(row["price"], _precos_da_venda(row["name"]),
                                 row.get("cost") if row.get("has_cost") else None,
                                 cai_no_drop=cases.cai_no_drop(row["name"]))
    if not s:
        return None
    esperar = s["esperar"] and dict(s["esperar"], texto=encomenda.explicacao_esperar(s))
    return dict(s, texto=encomenda.explicacao_venda(s, bool(row.get("preco_antigo"))), esperar=esperar)


def _contar_unidades(rows: "list[dict]", positions: "list[dict]") -> None:
    """Quantas unidades a pessoa tem de cada nome, somando os lotes."""
    total: dict = {}
    for p in positions:
        total[p.get("name")] = total.get(p.get("name"), 0) + int(p.get("quantity") or 1)
    for r in rows:
        r["unidades_do_nome"] = total.get(r["name"])


def _texto_raspagem(nivel: "float | None") -> str:
    if nivel is None:
        return ""
    return i18n.t("intacto") if nivel < 0.005 else \
        i18n.t("raspado {n}%", n=max(1, round(nivel * 100)))


def _venda_com_adesivos(row: dict, soma: float) -> "dict | None":
    """O preço da skin sem adesivo mais a parte deles que costuma voltar."""
    if row.get("price") is None or soma < 0.01:
        return None
    gratis = row.get("has_cost") and row.get("cost") == 0
    historico = [] if gratis else _precos_da_venda(row["name"])
    base = round(row["price"], 2)
    if len(historico) >= encomenda.MIN_DIAS:
        base = max(base, round(median(historico), 2))
    valor = round(base + soma, 2)
    recebe = portfolio.recebe(valor)

    def v(n):
        return fmt.reais(n).replace(" ", "\u00a0")
    frases = [i18n.t("Estimativa: {skin} da skin + {soma} dos adesivos.", skin=v(base), soma=v(soma)),
              i18n.t("Você recebe {recebe}.", recebe=v(recebe))]
    custo = row.get("cost") if row.get("has_cost") else None
    if custo and recebe < custo - 0.005:
        frases.append(i18n.t("Perde {perda} por unidade.", perda=v(round(custo - recebe, 2))))
    frases.append(i18n.t("Pode demorar ou não vender. Não é previsão."))
    return {"valor": valor, "valor_fmt": fmt.reais(valor), "copiar": f"{valor:.2f}".replace(".", ","),
            "texto": " ".join(frases), "esperar": None}


def _juntar_adesivos(rows: "list[dict]", colados: dict) -> None:
    """Adesivos colados de cada linha (02/01/2027, pedido do usuário). Se todas
    as unidades têm os mesmos, a venda sugerida da linha já os conta; senão, cada
    conjunto mostra o próprio valor, ao lado do valor da skin sem adesivo."""
    alvo = {r["name"] for r in rows} & set(colados)
    if not alvo:
        return
    nomes = [n for a in alvo for u in colados[a] for n in adesivos_colados.candidatos(u)]
    scan = _scan_lookup()
    precos = {n: p for n, p in catalogo.precos(nomes).items() if p}
    precos.update({n: scan[n]["price"] for n in set(nomes) & set(scan) if scan[n].get("price")})
    conhecidos = set(precos) | set(catalogo.itens(nomes))
    dolar = (cotacoes.ler().get("USD") or {}).get("brl") or catalogo.cambio()
    for row in rows:
        if row["name"] not in alvo:
            continue
        conjuntos: dict = {}
        for u in colados[row["name"]]:
            chave = tuple(sorted(adesivos_colados.resolver(u, conhecidos), key=str))
            conjuntos[chave] = conjuntos.get(chave, 0) + 1
        grupos = []
        for adesivos, n in conjuntos.items():
            venda = _venda_com_adesivos(
                row, adesivos_colados.acrescimo(list(adesivos), precos, dolar))
            grupos.append({
                "n": n, "venda": venda,
                "itens": [{"nome": re.sub(r"^(Sticker|Adesivo) \| ", "", i18n.nome_item(nome)),
                           "estado": _texto_raspagem(r),
                           "preco": fmt.reais(precos[nome]) if precos.get(nome) else i18n.t("sem preço")}
                          for nome, r in adesivos]})
        total = row.get("unidades_do_nome") or row.get("quantity") or 1
        todas = len(grupos) == 1 and grupos[0]["n"] >= total
        if todas and grupos[0]["venda"]:
            row["venda"] = grupos[0]["venda"]
        row["adesivos"] = [
            {"titulo": (i18n.t("Adesivos colados") if todas else
                        i18n.tn("{n} unidade com adesivos", "{n} unidades com adesivos", g["n"])),
             "itens": g["itens"],
             **({k: g["venda"][k] for k in ("valor_fmt", "copiar", "texto")}
                if g["venda"] and not todas else {}),
             "sem_efeito": not g["venda"]}
            for g in sorted(grupos, key=lambda g: -(g["venda"] or {"valor": 0})["valor"])]


def _formatar_linhas(avaliacao: dict, meta_pct: int = _META_LUCRO_PADRAO,
                     colados: "dict | None" = None) -> dict:
    """Acrescenta campos *_fmt pro template -- mesmo padrão de
    `server.py:_candidatos` (formata em Python, template fica simples).

    Por item com custo conhecido: o preço de venda para empatar (custo +
    a taxa da Steam) e o preço para lucrar `meta_pct` % já com a taxa --
    a pergunta de quem comprou para revender (2026-11-15)."""
    por_nome_scan = _scan_lookup()
    # Sem imagem na coleta nem no inventário (ex.: item adicionado à mão):
    # a imagem vem do catálogo do Mercado, leitura local (2026-11-15).
    sem_imagem = [r["name"] for r in avaliacao["rows"]
                  if not (por_nome_scan.get(r["name"]) or {}).get("icon") and not r.get("icon")]
    do_catalogo = raridade.completar_com_catalogo({}, sem_imagem) if sem_imagem else {}
    for row in avaliacao["rows"]:
        custo = row.get("cost") or 0
        row["meta"] = _meta_do_item(row, meta_pct)
        if row.get("has_cost") and custo > 0:
            empate = portfolio.break_even_price(custo)
            row["empate"] = empate
            row["empate_fmt"] = fmt.brl(empate)
            row["alvo_fmt"] = fmt.brl(empate * (1 + row["meta"] / 100))
        raw = por_nome_scan.get(row["name"])
        row["name_fmt"] = localize_name(row["name"])
        # Nome em cima, desgaste embaixo em cinza (polimento, 2026-11-15).
        row["nome_curto"], row["exterior_fmt"] = row["name_fmt"], None
        ext = catalogo.exterior_do_item(row["name"])
        if ext:
            # Em inglês o nome vem com o desgaste do Mercado ("Field-Tested").
            em_ingles, em_portugues = catalogo.EXTERIORES[ext]
            for rotulo in (em_portugues, em_ingles.strip("()")):
                sufixo = f" ({rotulo})"
                if row["name_fmt"].endswith(sufixo):
                    row["nome_curto"] = row["name_fmt"][:-len(sufixo)]
                    row["exterior_fmt"] = rotulo
                    break
        row["busca_extra"] = _palavras_busca(row["name"])
        row["price_fmt"] = fmt.brl(row.get("price"))
        row["venda"] = _venda_sugerida(row)
        if row.get("price") is not None:
            row["valor_total_fmt"] = fmt.brl(row["price"] * (row.get("quantity") or 1))
        row["cost_fmt"] = fmt.brl(row.get("cost"))
        row["gratis"] = bool(row.get("has_cost") and custo == 0)
        row["pnl_fmt"] = fmt.brl(row.get("pnl"))
        row["confira"] = _confira(custo if row.get("has_cost") else None, row.get("price"))
        row["pnl_pct_fmt"] = _pct_curto(row.get("pnl_pct")) \
            if row.get("has_cost") and row.get("pnl") is not None and custo > 0 else None
        pnl_pct = row.get("pnl_pct")
        row["atingiu_meta"] = bool(row.get("has_cost") and custo > 0 and pnl_pct is not None and pnl_pct >= row["meta"])
        row["score"] = raw.get("score") if raw else None
        # Item do inventário fora da coleta: a imagem vem do próprio
        # inventário (hash do CDN da Steam), em vez de ficar sem foto.
        row.update(raridade.icone_raridade(
            raw or do_catalogo.get(row["name"]) or {"icon": row.get("icon")}))
    _juntar_adesivos(avaliacao["rows"], colados or {})
    avaliacao["textos"] = _formatar_totais(avaliacao)
    return avaliacao


def _formatar_totais(avaliacao: dict) -> dict:
    """Preenche os campos *_fmt e contadores de `avaliacao['totals']` e devolve
    os textos dos cartões do topo, sem precisar formatar cada linha da tabela."""
    t = avaliacao["totals"]
    # Quanto valem hoje os itens sem valor pago (cartão "Sem valor pago").
    t["market_sem_custo"] = sum(
        (r.get("price") or 0) * (r.get("quantity") or 1)
        for r in avaliacao["rows"] if not r.get("has_cost"))
    t["cost_fmt"] = fmt.brl(t.get("cost"))
    t["cost_known_fmt"] = fmt.brl(t.get("cost_known"))
    t["market_fmt"] = fmt.brl(t.get("market"))
    t["net_if_sold_fmt"] = fmt.brl(t.get("net_if_sold"))
    return _textos_totais(t)


# Palavras em português para a busca da conta achar o tipo do item cujo
# nome a Steam só tem em inglês: "cápsula" não achava "Sticker Capsule",
# nem "luva" achava "Sport Gloves" (revisão 2026-11-16).
_PALAVRAS_TIPO = (
    ("Autograph Capsule", "cápsula de autógrafo"),
    ("Capsule", "cápsula"),
    (" Case", "caixa"),
    ("Gloves", "luva luvas"),
    ("Hand Wraps", "luva luvas faixas"),
    ("Souvenir", "lembrança"),
)
# Cápsulas antigas sem "Capsule" no nome ("EMS Katowice 2014 Legends",
# "2020 RMR Challengers").
_CAPSULA_SEM_NOME = ("Legends", "Challengers", "Contenders")


def _palavras_busca(nome: str) -> str:
    if nome.startswith("Sticker |"):
        return ""  # o nome já aparece como "Adesivo | …"
    extra = [pt for en, pt in _PALAVRAS_TIPO if en in nome]
    if nome.startswith("★") and "Gloves" not in nome and "Hand Wraps" not in nome:
        extra.append("faca")
    if not extra and "|" not in nome and any(p in nome for p in _CAPSULA_SEM_NOME):
        extra.append("cápsula")
    return " ".join(extra)


def _confira(custo: "float | None", preco: "float | None") -> str:
    """Aviso discreto quando o valor pago parece digitado errado: muito
    abaixo (menos de 1/5) ou muito acima (mais de 10x) do preço de hoje.
    Não diz que está errado -- só pede pra conferir (2026-11-15, depois
    do problema que cortava números na digitação)."""
    if not custo or not preco:
        return ""
    if custo < preco / 5:
        return "confira: bem abaixo do preço"
    if custo > preco * 10:
        return "confira: bem acima do preço"
    return ""


def _pct_curto(pct: "float | None") -> "str | None":
    """"−88%", "+12%", "0%": porcentagem inteira com o sinal de menos
    tipográfico, para a linha do item (o cartão usa uma casa decimal)."""
    if pct is None:
        return None
    n = round(pct)
    return ("+" if n > 0 else "\u2212" if n < 0 else "") + f"{abs(n)}%"


def _textos_totais(t: dict) -> dict:
    """Textos dos cartões do topo e do aviso de itens sem valor pago.
    A página e a resposta JSON de "salvar valor pago" usam os mesmos,
    pra o topo atualizar sem recarregar e sem divergir do servidor."""
    # Itens, não linhas: lotes do mesmo item contam uma vez (revisão 16/11
    # -- separar em lotes fazia "500 itens" virar "501 itens").
    n = t.get("itens", t.get("positions")) or 0
    com = t.get("itens_com_custo", t.get("known_cost")) or 0
    sem = t.get("itens_sem_custo", t.get("unknown_cost")) or 0
    if sem:
        aviso = i18n.tn(
            "{n} item está sem o valor pago. Preencha, ou marque “Veio de graça”, para ele entrar na conta.",
            "{n} itens estão sem o valor pago. Preencha, ou marque “Veio de graça”, para eles entrarem na conta.",
            sem)
    else:
        aviso = ""
    falta_valor = float(t.get("market_sem_custo") or 0)
    return {
        "valor": t.get("market_fmt") or fmt.brl(t.get("market")),
        "valor_sub": i18n.tn("{n} item", "{n} itens", n),
        "liquido": t.get("net_if_sold_fmt") or fmt.brl(t.get("net_if_sold")),
        "liquido_sub": i18n.t("recebe {valor} depois da taxa", valor=(
            t.get('net_if_sold_fmt') or fmt.brl(t.get('net_if_sold'))).replace(" ", "\u00a0")),
        "falta_texto": i18n.tn("{n} item", "{n} itens", sem) if sem else "",
        "falta_sub": (i18n.t("valem {valor} hoje", valor=fmt.brl(falta_valor)) if sem and falta_valor else ""),
        "pago": t.get("cost_known_fmt") or fmt.brl(t.get("cost_known")),
        "pago_sub": i18n.tn("em {com} de {n} item", "em {com} de {n} itens", n, com=com),
        "aviso_sem_custo": aviso,
        "com_valor": com,
        "total_itens": n,
    }


@bp.route("/entrar")
def entrar():
    """Tela de entrada da conta (13/12, pedido do usuário): antes, /conta
    e o "Entrar com Steam" do topo iam direto para a Steam, sem nada do
    Lodout. Aqui a pessoa vê o que a conta libera e a frase de segurança;
    o botão leva ao /login de sempre (o login em si não muda). Quem já
    entrou vai direto para a conta."""
    if session.get("steamid"):
        return redirect(url_for("account.conta"))
    return render_template("entrar.html")


@bp.route("/login")
@rate_limited(LOGIN_MAX_HITS, LOGIN_WINDOW_S)
def login():
    state = secrets.token_urlsafe(32)
    return_to = url_for(
        "account.login_callback", state=state, _external=True)
    session["steam_openid_return_to"] = return_to
    realm = request.url_root
    return redirect(steam_openid.login_redirect_url(return_to, realm))


@bp.route("/login/callback")
@rate_limited(LOGIN_MAX_HITS, LOGIN_WINDOW_S)
def login_callback():
    return_to = session.get("steam_openid_return_to")
    if not _openid_return_to_matches(return_to):
        return redirect(url_for("index"))
    session.pop("steam_openid_return_to", None)

    steamid = steam_openid.verify_callback(request.args.to_dict())
    if not steamid:
        return redirect(url_for("index"))
    perfil = fetch_public_profile(steamid) or {}
    user_store.upsert_user(
        steamid,
        persona_name=perfil.get("name"),
        avatar_url=perfil.get("avatar_url"),
    )
    session.pop("csrf_token", None)
    session["steamid"] = steamid
    session.permanent = True  # 30 dias ou até "Sair" (PERMANENT_SESSION_LIFETIME)
    # Inventário sincroniza sozinho a cada login (ação da própria pessoa),
    # em segundo plano pra não deixar o login lento (conta-inventario.md).
    inventario.sincronizar_em_segundo_plano(steamid)
    return redirect(url_for("account.conta"))


@bp.route("/conta/avatar.jpg")
@login_required
def avatar():
    path = caminho_avatar(session["steamid"])
    if path is None:
        return "", 404
    lado = request.args.get("t", type=int)
    if lado:
        reduzido = avatar_redimensionado(session["steamid"], lado)
        if reduzido is not None:
            path = reduzido
    try:
        data = path.read_bytes()
    except OSError:
        return "", 404
    resp = make_response(data)
    resp.mimetype = "image/jpeg"
    resp.headers["Cache-Control"] = "private, max-age=300"
    return resp


@bp.route("/logout")
def logout():
    # Sair limpa o que é da conta: mensagens pendentes ("entrou na sua
    # lista"…) não podem aparecer para a próxima pessoa que entrar no mesmo
    # navegador, e o token de formulário recomeça (revisão 2026-11-16).
    # O login de admin é separado e continua.
    session.pop("steamid", None)
    session.pop("csrf_token", None)
    session.pop("_flashes", None)
    return redirect(url_for("index"))


@bp.route("/conta")
@login_required
def conta():
    steamid = session["steamid"]
    positions = user_portfolio.load_positions(steamid)
    # Preço vem do mesmo cache compartilhado da Fase 1 -- leitura pura,
    # sem rede. Se o item nunca foi escaneado, a linha some sem preço
    # quando a Steam não respondeu).
    preco_do_dia = _preco_do_dia(positions)
    avaliacao_bruta = portfolio.evaluate_portfolio(positions, preco_do_dia)
    for row in avaliacao_bruta["rows"]:
        quando = preco_do_dia.data(row["name"]) if row.get("price") is not None else None
        row["preco_antigo"] = _preco_antigo(quando)
        row["preco_idade"] = scan_store.idade_txt(quando) if quando else None
    # Grava o ponto de histórico ANTES de formatar -- precisa do valor
    # numérico (totals.market), não do "_fmt" em string. Dedup embutido:
    # visitar /conta duas vezes seguidas sem nada mudar não dobra a série.
    itens_agora: dict = {}
    for pos in positions:
        itens_agora[pos["name"]] = itens_agora.get(pos["name"], 0) + int(pos.get("quantity") or 1)
    serie = user_history.record_if_changed(
        steamid, avaliacao_bruta["totals"]["market"], itens=itens_agora)
    mudanca = _mudanca_recente(serie)
    _marcar_lotes(avaliacao_bruta["rows"], positions)
    # Mais valioso primeiro (2026-11-15): com o inventário inteiro na
    # lista, a ordem de chegada deixava a faca no meio dos adesivos.
    # Lotes do mesmo item ficam juntos (ordem pelo valor do item todo).
    valor_por_nome: dict = {}
    for r in avaliacao_bruta["rows"]:
        valor_por_nome[r["name"]] = valor_por_nome.get(r["name"], 0) + \
            (r.get("price") or 0) * (r.get("quantity") or 1)
    avaliacao_bruta["rows"].sort(
        key=lambda r: (-valor_por_nome[r["name"]], r["name"]))
    meta = _meta_lucro(steamid)
    estado_inv = inventario.estado(steamid)
    # Busca interrompida (servidor reiniciou no meio): o "buscando…" não
    # fica preso -- depois de 5 min vale o último estado conhecido.
    if estado_inv.get("em_andamento") and \
            time.time() - float(estado_inv.get("iniciado_ts") or 0) > 300:
        estado_inv["em_andamento"] = False
    _contar_unidades(avaliacao_bruta["rows"], positions)
    avaliacao = _formatar_linhas(avaliacao_bruta, meta, inventario.colados(steamid))
    avaliacao["fora_n"] = len({r["name"] for r in avaliacao["rows"] if r.get("fora_desde")})
    buff163_resumo = _enriquecer_buff163_conta(avaliacao["rows"])
    # `usuario` NÃO é passado aqui de propósito (2026-10-27): o context
    # processor `_inject_usuario` (server.py) já busca o mesmo
    # `user_store.get_user(steamid)` pra TODO template com sessão ativa
    # -- passar de novo aqui só dobrava a leitura SQLite (mesma conexão
    # aberta/fechada duas vezes) sem mudar nenhum valor, já que é
    # exatamente o mesmo steamid da sessão.
    try:
        conta_patente = user_rewards.avaliar_recompensas(steamid)["patente"]
    except Exception:
        conta_patente = None
    return render_template(
        "conta.html", avaliacao=avaliacao,
        csrf_token=csrf_token(),
        inventario_estado=estado_inv,
        inventario_idade=(scan_store.idade_txt(estado_inv["ts"])
                          if estado_inv.get("ts") else None),
        inventario_ultimo_ok=(scan_store.idade_txt(estado_inv["ultimo_ok_ts"])
                              if estado_inv.get("ultimo_ok_ts") else None),
        mudanca_valor=mudanca,
        taxa_steam_pct=round(portfolio.STEAM_FEE * 100),
        conta_patente=conta_patente,
        buff163_resumo=buff163_resumo,
        loja_que_compra=afiliados.loja_que_compra(),
    )


# Base da comparação do cartão "Vale hoje": o ponto mais recente com pelo
# menos 20 h. Antes era o ponto anterior do histórico (só grava quando o
# total muda), então reabrir a conta minutos depois repetia o mesmo
# "+R$ X desde a última vez" (revisão 2026-11-16).
_MUDANCA_IDADE_MIN_S = 20 * 3600




def _enriquecer_buff163_conta(rows: "list[dict]") -> "dict | None":
    """Anexa a referência global da Buff163 (via Pricempire/SQLite local) em
    cada linha da carteira e devolve o resumo consolidado do inventário.
    Zero chamada externa por visitante."""
    if not rows:
        return None
    nomes = list(dict.fromkeys(r.get("name") for r in rows if r.get("name")))
    if not nomes:
        return None
    try:
        lote = precos_lojas.precos_dos_itens(nomes, ["buff163"])
        cambio = catalogo.cambio() if lote else None
    except Exception:
        return None
    if not lote or not cambio:
        return None

    usa_usd = fmt.moeda_atual() == "USD"
    total_buff_brl = 0.0
    total_buff_usd = 0.0
    total_steam_pareado = 0.0
    cobertos_nomes: set[str] = set()
    com_preco_nomes: set[str] = set()

    for row in rows:
        nome = row.get("name") or ""
        qtd = int(row.get("quantity") or 1)
        steam_unit = row.get("price")
        tem_steam = steam_unit is not None and float(steam_unit) > 0
        if tem_steam and not row.get("fora_desde"):
            com_preco_nomes.add(nome)
        pr = (lote.get(nome) or {}).get("buff163")
        if not pr or not pr.get("usd") or float(pr["usd"]) <= 0:
            continue
        usd = float(pr["usd"])
        brl = usd * cambio
        row["buff163_fmt"] = fmt.usd(usd) if usa_usd else fmt.brl(brl)
        row["buff163_total_fmt"] = (
            fmt.usd(usd * qtd) if usa_usd else fmt.brl(brl * qtd)
        )
        if tem_steam and not row.get("fora_desde"):
            cobertos_nomes.add(nome)
            total_buff_brl += brl * qtd
            total_buff_usd += usd * qtd
            total_steam_pareado += float(steam_unit) * qtd

    if not cobertos_nomes or total_buff_brl <= 0:
        return None

    steam_premio_pct = None
    if total_steam_pareado > 0:
        pct = int(round((total_steam_pareado / total_buff_brl - 1.0) * 100.0))
        if -95 <= pct <= 500:
            steam_premio_pct = pct

    return {
        "total_fmt": fmt.usd(total_buff_usd) if usa_usd else fmt.brl(total_buff_brl),
        "steam_premio_pct": steam_premio_pct,
        "cobertos": len(cobertos_nomes),
        "total_itens": len(com_preco_nomes) or len(cobertos_nomes),
    }


def _mudanca_recente(serie: "list[dict]", agora: "float | None" = None) -> "dict | None":
    """Quanto o total de "Vale hoje" mudou desde ontem (ou nos últimos N
    dias, se o ponto de ~24 h atrás não existir). Inclui itens que
    entraram ou saíram, não só preço -- o título explica."""
    if not serie or len(serie) < 2:
        return None
    agora = time.time() if agora is None else agora
    atual = serie[-1]
    antes = None
    for ponto in reversed(serie[:-1]):
        if agora - float(ponto.get("ts") or 0) >= _MUDANCA_IDADE_MIN_S:
            antes = ponto
            break
    if antes is None:
        return None
    # Ponto zerado = visita com a conta ainda vazia (antes do inventário
    # chegar): comparar com ele dava "+ o valor inteiro" (achado
    # 2026-11-15, print do usuário). Sem base, sem frase.
    if float(antes.get("total") or 0) <= 0 or float(atual.get("total") or 0) <= 0:
        return None
    # Dobrou ou caiu à metade de uma vez: quase sempre é a carteira que
    # mudou de tamanho (inventário novo) ou uma correção de preço do site
    # (2026-11-15: catálogo em dólar), não o mercado. Melhor não dizer.
    razao = float(atual["total"]) / float(antes["total"])
    if razao > 2 or razao < 0.5:
        return None
    diff = float(atual.get("total") or 0) - float(antes.get("total") or 0)
    if abs(diff) < 0.005:
        return None
    idade = agora - float(antes.get("ts") or 0)
    dias = int(idade // 86400)
    periodo = "desde ontem" if idade < 48 * 3600 else f"nos últimos {dias} dias"
    # Itens entraram ou saíram desde a base: a diferença não é só preço,
    # e a frase diz isso (revisão 16/11; antes só o title, que celular e
    # teclado não mostram). Pontos antigos, sem `comp`, ficam sem nota.
    nota = ""
    if antes.get("comp") and atual.get("comp") and antes["comp"] != atual["comp"]:
        ua, ub = int(atual.get("unid") or 0), int(antes.get("unid") or 0)
        nota = ("contando itens que entraram" if ua > ub else
                "contando itens que saíram" if ua < ub else
                "contando itens que entraram e saíram")
    return {
        "nota": nota,
        "texto": ("+" if diff > 0 else "") + fmt.brl(diff),
        "classe": "valor-positivo" if diff > 0 else "valor-negativo",
        "periodo": periodo,
        "quando": scan_store.idade_txt(antes.get("ts") or 0, now=agora),
    }


def resumo_na_conta(steamid: "str | None", name: str) -> "dict | None":
    """O que a pessoa tem deste item, pra página do item ("Na sua conta",
    2026-11-15): unidades, e por lote com valor pago, por quanto vender."""
    if not steamid:
        return None
    lotes = [p for p in user_portfolio.load_positions(steamid) if p.get("name") == name]
    # Vendas deste item, marcadas com "Vendi" (revisão 30, 16/11): a
    # página do item mostra também o que a pessoa já vendeu dele.
    vendas = []
    for v in user_vendidos.load(steamid):
        if v.get("name") != name:
            continue
        pnl_v = float(v.get("pnl") or 0)
        vendas.append({
            "quantidade": int(v.get("quantity") or 1),
            "preco_fmt": fmt.brl(v.get("sell_price")),
            "data": fmt.dia_mes_br(float(v.get("sell_ts") or 0)),
            "valor_fmt": fmt.brl(abs(pnl_v)),
            "tipo": "lucro" if pnl_v > 0.005 else ("prejuízo" if pnl_v < -0.005 else "empate"),
            "classe": "valor-positivo" if pnl_v > 0.005 else ("valor-negativo" if pnl_v < -0.005 else ""),
            "ts": float(v.get("sell_ts") or 0),
        })
    vendas.sort(key=lambda v: -v["ts"])
    if not lotes and not vendas:
        return None
    # Fora do inventário (anunciado no Mercado ou vendido, revisão 30).
    fora = [p for p in lotes if p.get("fora_desde")]
    fora_unid = sum(int(p.get("quantity") or 1) for p in fora)
    anunciado_unid = sum(int(p.get("quantity") or 1) for p in fora if p.get("anunciado"))
    precos_anuncio = sorted({float(p["anuncio_preco"]) for p in fora
                             if p.get("anunciado") and p.get("anuncio_preco")})
    anuncio_fmt = fmt.brl(precos_anuncio[0]) if len(precos_anuncio) == 1 else None
    fora_quando = fmt.dia_mes_br(min(float(p["fora_desde"]) for p in fora)) if fora else None
    meta = _meta_lucro(steamid)
    unidades = sum(int(p.get("quantity") or 1) for p in lotes)
    com_valor = []
    for p in lotes:
        custo = p.get("cost")
        if portfolio.has_cost_basis(p) and custo is not None:
            custo_f = float(custo)
            empate = portfolio.break_even_price(custo_f) if custo_f > 0 else None
            com_valor.append({
                "quantidade": int(p.get("quantity") or 1),
                "pago_fmt": fmt.brl(custo_f),
                "empate_fmt": fmt.brl(empate) if empate is not None else None,
                "alvo_fmt": fmt.brl(empate * (1 + _meta_do_item(p, meta) / 100)) if empate is not None else None,
                "meta": _meta_do_item(p, meta),
            })
    sem_valor = unidades - sum(l["quantidade"] for l in com_valor)
    # Lucro se vender hoje (revisão 2026-11-16): o mesmo preço e a mesma
    # conta da página "Minha conta", só dos lotes com valor pago.
    lucro = None
    try:
        preco = _preco_do_dia(lotes)(name)
    except Exception:
        preco = None
    if preco is not None and com_valor:
        pnl = custo_total = 0.0
        for p in lotes:
            if portfolio.has_cost_basis(p) and p.get("cost") is not None:
                d = portfolio.position_pnl(float(p["cost"]), float(preco), int(p.get("quantity") or 1))
                pnl += d["pnl"]
                custo_total += d["cost_total"]
        pct = pnl / custo_total * 100 if custo_total else None
        lucro = {
            "valor_fmt": fmt.brl(abs(pnl)),
            "tipo": "lucro" if pnl > 0.005 else ("prejuízo" if pnl < -0.005 else "empate"),
            "classe": "valor-positivo" if pnl > 0.005 else ("valor-negativo" if pnl < -0.005 else ""),
            "pct_fmt": _pct_curto(pct) if pct is not None else "",
            "atingiu_meta": bool(pct is not None and pct >= meta),
        }
    return {"unidades": unidades, "lotes": com_valor, "sem_valor": sem_valor, "meta": meta,
            "lucro": lucro, "busca": localize_name(name),
            "fora_unid": fora_unid, "anunciado_unid": anunciado_unid,
            "fora_quando": fora_quando, "vendas": vendas, "anuncio_fmt": anuncio_fmt}


def _marcar_lotes(rows: "list[dict]", positions: "list[dict]") -> None:
    """Leva o id do lote de cada posição para a linha (mesma ordem: uma
    linha por posição) e numera os lotes do mesmo item ("lote 1 de 2")."""
    total: dict = {}
    for pos in positions:
        total[pos.get("name")] = total.get(pos.get("name"), 0) + 1
    dentro: dict = {}
    for pos in positions:
        if not pos.get("fora_desde"):
            dentro[pos.get("name")] = dentro.get(pos.get("name"), 0) + 1
    visto: dict = {}
    juntar_mostrado: set = set()
    for row, pos in zip(rows, positions):
        row["lote"] = pos.get("lote")
        n = total.get(pos.get("name"), 1)
        visto[pos.get("name")] = visto.get(pos.get("name"), 0) + 1
        row["lotes_total"] = n
        row["lote_numero"] = visto[pos.get("name")]
        # Fora do inventário (anunciado no Mercado ou vendido, revisão
        # 16/11): a pessoa diz se vendeu. Sem "separar"/"juntar" nela.
        fora = pos.get("fora_desde")
        row["fora_desde"] = fora
        row["fora_quando"] = fmt.dia_mes_br(float(fora)) if fora else None
        row["anunciado"] = bool(fora and pos.get("anunciado"))
        row["marcado_a_mao"] = bool(row["anunciado"] and pos.get("marcado_em"))
        preco_anuncio = pos.get("anuncio_preco") if row["anunciado"] else None
        row["anuncio_preco"] = preco_anuncio
        row["anuncio_preco_fmt"] = fmt.brl(preco_anuncio) if preco_anuncio else None
        row["anuncio_preco_campo"] = (f"{preco_anuncio:.2f}".replace(".", ",")
                                      if preco_anuncio else None)
        row["origem"] = pos.get("source")
        # "juntar lotes" na 1ª linha no inventário, com 2+ lotes no inventário.
        row["mostra_juntar"] = bool(
            not fora and dentro.get(pos.get("name"), 0) > 1
            and pos.get("name") not in juntar_mostrado)
        if row["mostra_juntar"]:
            juntar_mostrado.add(pos.get("name"))


@bp.route("/conta/posicoes/<path:name>/separar", methods=["POST"])
@rate_limited(MUTATION_MAX_HITS, MUTATION_WINDOW_S)
@login_required
@csrf_protect
def separar_lote(name: str):
    """Pagou valores diferentes pelo mesmo item: separa unidades num lote
    novo, sem valor pago, pra pessoa informar (pedido 2026-11-15)."""
    steamid = session["steamid"]
    try:
        quantidade = int((request.form.get("quantidade") or "").strip())
    except ValueError:
        quantidade = 0
    lote = (request.form.get("lote") or "").strip() or None
    if user_portfolio.separar(steamid, name, quantidade, lote=lote):
        flash(f"Separado: {quantidade} {'unidade ficou' if quantidade == 1 else 'unidades ficaram'} "
              "numa linha própria. Informe o valor pago.", "success")
    else:
        flash("Não foi possível separar: escolha de 1 até uma unidade a menos que o total.", "error")
    return redirect(url_for("account.conta"))


@bp.route("/conta/posicoes/<path:name>/dividir", methods=["POST"])
@rate_limited(MUTATION_MAX_HITS, MUTATION_WINDOW_S)
@login_required
@csrf_protect
def dividir_posicao(name: str):
    """Separa o item pelo valor pago, tudo num envio só (31/12, pedido do
    usuário: "apesar de ser o mesmo item, eu não paguei o mesmo valor")."""
    qtds, valores = request.form.getlist("qtd"), request.form.getlist("valor")
    partes: "list[tuple[int, float | None]]" = []
    try:
        if not 2 <= len(qtds) == len(valores) <= 100:
            raise ValueError
        for q, v in zip(qtds, valores):
            custo = fmt.ler_reais(v) if v.strip() else None
            if custo is not None and not (math.isfinite(custo) and 0 <= custo <= _MAX_PRECO):
                raise ValueError
            partes.append((int(q), custo))
    except ValueError:
        flash("Não foi possível separar: confira as quantidades e os valores.", "error")
        return redirect(url_for("account.conta"))
    lote = (request.form.get("lote") or "").strip() or None
    n = user_portfolio.dividir(session["steamid"], name, partes, lote=lote)
    if n > 1:
        flash("Pronto: cada valor pago ganhou um cartão próprio.", "success")
    elif n == 1:
        flash("Todas as unidades têm o mesmo valor, então seguem juntas.", "success")
    else:
        flash("Não foi possível separar: a quantidade deste item mudou. Tente de novo.", "error")
    return redirect(url_for("account.conta"))


@bp.route("/conta/posicoes/<path:name>/juntar", methods=["POST"])
@rate_limited(MUTATION_MAX_HITS, MUTATION_WINDOW_S)
@login_required
@csrf_protect
def juntar_lotes(name: str):
    """Junta os lotes de um item de novo, com o valor médio ponderado."""
    steamid = session["steamid"]
    resultado = user_portfolio.juntar(steamid, name)
    if resultado == "ok":
        flash("Lotes juntados numa linha só, com o valor médio que você pagou.", "success")
    elif resultado == "misto":
        flash("Para juntar, informe o valor pago de todos os lotes (ou de nenhum).", "error")
    return redirect(url_for("account.conta"))


@bp.route("/conta/posicoes/<path:name>/meta", methods=["POST"])
@rate_limited(CUSTO_MAX_HITS, CUSTO_WINDOW_S)
@login_required
@csrf_protect
def definir_meta(name: str):
    """"Quero lucrar X%" de um item (30/12, pedido do usuário: cada item tem o
    seu, no lugar da barra que valia para a conta toda). Só o conta.js chama."""
    try:
        meta = int((request.form.get("meta") or "").strip())
    except ValueError:
        meta = 0
    if not 1 <= meta <= _META_LUCRO_MAX:
        return jsonify({"ok": False, "erro": i18n.t(
            "Digite um número de 1 a {max}.", max=_META_LUCRO_MAX)}), 400
    lote = (request.form.get("lote") or "").strip() or None
    if not user_portfolio.update_position_meta(session["steamid"], name, meta, lote=lote):
        return jsonify({"ok": False, "recarregar": True}), 404
    return jsonify({"ok": True, "meta": meta})


_ATUALIZAR_INVENTARIO_INTERVALO_S = 300


@bp.route("/conta/inventario/atualizar", methods=["POST"])
@rate_limited(MUTATION_MAX_HITS, MUTATION_WINDOW_S)
@login_required
@csrf_protect
def atualizar_inventario():
    """"Atualizar agora": busca o inventário a pedido da pessoa (ação
    explícita, como o login). No máximo 1x a cada 5 min por conta, e
    nunca durante uma pausa pedida pela Steam (2026-11-15)."""
    from lodout import steam_api
    steamid = session["steamid"]
    est = inventario.estado(steamid)
    em_andamento = bool(
        est.get("em_andamento")
        and time.time() - float(est.get("iniciado_ts") or 0) < _ATUALIZAR_INVENTARIO_INTERVALO_S
    )
    if em_andamento:
        pass
    elif time.time() - float(est.get("ts") or 0) < _ATUALIZAR_INVENTARIO_INTERVALO_S:
        flash("Seu inventário acabou de ser atualizado. Tente de novo em alguns minutos.", "info")
    elif steam_api.em_cooldown("inventory"):
        flash("A Steam pediu uma pausa. Tentaremos de novo mais tarde.", "info")
    else:
        inventario.sincronizar_em_segundo_plano(steamid)
    return redirect(url_for("account.conta"))


@bp.route("/conta/posicoes", methods=["POST"])
@rate_limited(MUTATION_MAX_HITS, MUTATION_WINDOW_S)
@login_required
@csrf_protect
def adicionar_posicao():
    steamid = session["steamid"]
    name = (request.form.get("name") or "").strip()
    if not name or len(name) > _MAX_NOME:
        flash("Informe o nome do item." if not name
              else f"O nome do item pode ter no máximo {_MAX_NOME} caracteres.",
              "error")
        return redirect(url_for("account.conta"))

    cost_raw = (request.form.get("cost") or "").strip()
    cost = None
    if cost_raw:
        try:
            cost = fmt.ler_reais(cost_raw)
        except ValueError:
            cost = None
        if cost is None or not math.isfinite(cost) or cost < 0 or cost > _MAX_PRECO:
            flash(
                "O custo precisa ser um número válido e igual ou maior que zero.",
                "error",
            )
            return redirect(url_for("account.conta"))

    quantity_raw = (request.form.get("quantity") or "").strip()
    try:
        quantity = int(quantity_raw) if quantity_raw else 1
    except ValueError:
        quantity = 0
    if quantity < 1 or quantity > _MAX_QUANTIDADE:
        flash(
            "A quantidade precisa ser um número inteiro maior que zero."
            if quantity < 1
            else f"A quantidade pode ser no máximo {_MAX_QUANTIDADE}.",
            "error",
        )
        return redirect(url_for("account.conta"))

    user_portfolio.add_position(steamid, name, cost, quantity)
    aviso = _aviso_nome_desconhecido(name)
    if aviso:
        flash(aviso, "info")
    else:
        flash(f"{localize_name(name)} entrou na sua lista.", "success")
    return redirect(url_for("account.conta"))


def _nome_parecido(name: str) -> "str | None":
    """O nome do catálogo que corresponde ao digitado com erro: corrige a
    palavra ("asimov" -> "asiimov"), exige TODAS as palavras no nome
    sugerido (o `parecidos` sozinho vai tirando palavras e devolveria "uma
    AWP qualquer") e prefere o mesmo desgaste."""
    import re as _re
    desgaste = _re.search(r"\([^)]*\)\s*$", name)
    sem_desgaste = _re.sub(r"\([^)]*\)", " ", name)
    alvo = catalogo.sugerir_busca(sem_desgaste) or sem_desgaste
    palavras = catalogo._palavras(alvo)
    if not palavras:
        return None
    bons = []
    for linha in catalogo.parecidos(alvo, limite=12):
        nome_s = linha.get("nome") or ""
        texto = catalogo.texto_busca(nome_s + " " + _localize_name_pt(nome_s))
        if all(p in texto for p in palavras):
            bons.append(nome_s)
    if desgaste:
        for nome_s in bons:
            if nome_s.endswith(desgaste.group(0).strip()):
                return nome_s
    return bons[0] if bons else None


def _aviso_nome_desconhecido(name: str) -> "str | None":
    """Nome que não está na coleta nem no catálogo do Mercado (auditoria
    29/11): o item entra, mas ficaria "sem preço" sem explicação. Diz isso
    na hora e, quando acha, sugere o nome certo. Só o banco local."""
    scan = scan_store.load_last_scan() or {}
    if any(r.get("name") == name for r in scan.get("results") or []):
        return None
    # Sem o banco do catálogo não dá para afirmar que o nome não existe.
    if not catalogo._caminho_banco().exists():
        return None
    try:
        if catalogo.item(name) is not None:
            return None
        sugestao = _nome_parecido(name)
    except Exception:  # noqa: BLE001 -- sem catálogo, segue sem sugestão
        _logger.warning("sugestão de nome falhou", exc_info=True)
        return None
    base = (f"{localize_name(name)} entrou na sua lista, mas esse nome não "
            "está no Mercado da Steam, então o item vai ficar sem preço.")
    if sugestao:
        return (f"{base} Você quis dizer “{localize_name(sugestao)}”? "
                "Remova este e adicione com o nome certo.")
    return f"{base} Confira o nome nas sugestões que aparecem enquanto você digita."


@bp.route("/conta/posicoes/<path:name>/custo", methods=["POST"])
@rate_limited(CUSTO_MAX_HITS, CUSTO_WINDOW_S)
@login_required
@csrf_protect
def editar_custo(name: str):
    """Salva quanto a pessoa pagou. Pelo script da conta (Accept: JSON)
    devolve os números novos só desta linha -- sem recarregar a página
    inteira (conta-inventario.md, fase 3). Sem JavaScript, redireciona
    como sempre."""
    steamid = session["steamid"]
    quer_json = "application/json" in (request.headers.get("Accept") or "")
    # Aceita "35,10" além de "35.10" (teclado brasileiro).
    cost_raw = (request.form.get("cost") or "").strip()
    lote = (request.form.get("lote") or "").strip() or None
    erro = None
    # Campo apagado de propósito (limpar=1): o item volta a ficar sem valor
    # pago -- pra corrigir um valor errado ou desfazer (2026-11-15).
    if not cost_raw and request.form.get("limpar") == "1":
        user_portfolio.update_position_cost(steamid, name, None, lote=lote)
    if cost_raw:
        try:
            cost = fmt.ler_reais(cost_raw)
        except ValueError:
            cost = None
        if cost is None or not math.isfinite(cost) or cost < 0 or cost > _MAX_PRECO:
            erro = "O valor pago precisa ser um número igual ou maior que zero (ex.: 35,10)."
        else:
            user_portfolio.update_position_cost(steamid, name, cost, lote=lote)
    if quer_json:
        if erro:
            return jsonify({"ok": False, "erro": i18n.traduzir(erro)}), 400
        todas = user_portfolio.load_positions(steamid)
        alvo_idx = next(
            (i for i, p in enumerate(todas)
             if p.get("name") == name and (not lote or p.get("lote") == lote)),
            None,
        )
        if alvo_idx is None:
            # Tirado da lista em outra aba (ou pela sincronização) depois
            # que esta página abriu (revisão 2026-11-16).
            return jsonify({"ok": False, "recarregar": True, "erro":
                            "Este item não está mais na sua lista. "}), 404
        meta_pct = _meta_lucro(steamid)
        preco_do_dia = _preco_do_dia(todas)
        av_todas = portfolio.evaluate_portfolio(todas, preco_do_dia)
        totais = _formatar_totais(av_todas)
        linha = dict(av_todas["rows"][alvo_idx], preco_antigo=_preco_antigo(preco_do_dia.data(name)))
        _contar_unidades([linha], todas)
        row = _formatar_linhas(
            {"rows": [linha], "totals": dict(av_todas["totals"])},
            meta_pct, inventario.colados(steamid),
        )["rows"][0]
        pnl = row.get("pnl") if row.get("has_cost") else None
        return jsonify({
            "ok": True,
            "has_cost": bool(row.get("has_cost")),
            "gratis": row["gratis"],
            "totais": totais,
            "empate_fmt": row.get("empate_fmt"),
            "alvo_fmt": row.get("alvo_fmt"),
            "venda": {k: row["venda"][k] for k in ("valor_fmt", "copiar", "texto", "esperar")} if row.get("venda") else None,
            "adesivos": row.get("adesivos"),
            "lucro_fmt": row.get("pnl_fmt") if pnl is not None else None,
            "lucro_pct_fmt": row.get("pnl_pct_fmt") or "",
            "empate": round(row["empate"], 4) if row.get("empate") else None,
            "confira": i18n.traduzir(row.get("confira") or ""),
            "lucro": round(pnl, 4) if pnl is not None else None,
            "lucro_classe": ("valor-positivo" if pnl and pnl > 0 else
                             "valor-negativo" if pnl and pnl < 0 else ""),
            "atingiu_meta": row.get("atingiu_meta", False),
        })
    if erro:
        flash(erro, "error")
    return redirect(url_for("account.conta"))


@bp.route("/conta/posicoes/<path:name>/remover", methods=["POST"])
@rate_limited(MUTATION_MAX_HITS, MUTATION_WINDOW_S)
@login_required
@csrf_protect
def remover_posicao(name: str):
    steamid = session["steamid"]
    lote = (request.form.get("lote") or "").strip() or None
    alvos = [p for p in user_portfolio.load_positions(steamid)
             if p.get("name") == name and (not lote or p.get("lote") == lote)]
    if not user_portfolio.remove_position(steamid, name, lote=lote):
        return redirect(url_for("account.conta"))
    # Removido de propósito: o quadro de recuperação não oferece de volta.
    from lodout.public_site import recuperar_posicoes
    recuperar_posicoes.ignorar(steamid, [name])
    # Confirmação depois de remover (revisão 2026-11-16: a página só
    # recarregava, sem dizer nada). Item fora do inventário não "volta na
    # próxima atualização" (revisão 16/11, rodada 2).
    if alvos and all(p.get("fora_desde") for p in alvos):
        flash(f"{localize_name(name)} saiu da sua lista. Se voltar ao inventário, "
              "volta sem o valor pago.", "success")
    else:
        flash(f"{localize_name(name)} saiu da sua lista. "
              "Se ainda estiver no inventário, volta na próxima atualização.", "success")
    return redirect(url_for("account.conta"))


@bp.route("/conta/posicoes/<path:name>/anunciado", methods=["POST"])
@rate_limited(MUTATION_MAX_HITS, MUTATION_WINDOW_S)
@login_required
@csrf_protect
def marcar_anunciado(name: str):
    """"Está anunciado no Mercado" (caixa de marcar). Fica na conta até a
    pessoa marcar "Vendi" ou remover (pedido do usuário, 16/11). Com
    `dentro=1`, o item ainda aparecia no inventário na última leitura
    (30/12): marca só as unidades escolhidas."""
    steamid = session["steamid"]
    lote = (request.form.get("lote") or "").strip() or None
    anunciado = request.form.get("anunciado") == "1"
    # Preço do anúncio (pedido do usuário, 16/11): opcional; inválido é
    # recusado em vez de ignorado, pra pessoa não achar que salvou.
    preco = None
    bruto = (request.form.get("anuncio_preco") or "").strip()
    if anunciado and bruto:
        try:
            preco = fmt.ler_reais(bruto)
        except ValueError:
            preco = None
        if preco is None or not math.isfinite(preco) or preco <= 0 or preco > _MAX_PRECO:
            flash("Confira o preço do anúncio (o que o comprador paga, ex.: 35,10).", "error")
            return redirect(url_for("account.conta"))
    if anunciado and request.form.get("dentro") == "1":
        try:
            quantidade = int((request.form.get("quantidade") or "1").strip())
        except ValueError:
            quantidade = 0
        mudou = user_portfolio.anunciar_do_inventario(steamid, name, quantidade,
                                                      lote=lote, preco=preco)
        if not mudou:
            flash("Não foi possível marcar: confira a quantidade.", "error")
    else:
        mudou = user_portfolio.marcar_anunciado(steamid, name, anunciado,
                                                lote=lote, preco=preco)
    if mudou:
        if anunciado:
            flash(f"{localize_name(name)}: anunciado no Mercado"
                  + (f" por {fmt.brl(preco)}" if preco else "")
                  + ". Quando vender, marque “Vendi”.", "success")
        else:
            flash(f"{localize_name(name)}: não está mais marcado como anunciado.", "success")
    return redirect(url_for("account.conta"))


@bp.route("/conta/posicoes/<path:name>/vendido", methods=["POST"])
@rate_limited(MUTATION_MAX_HITS, MUTATION_WINDOW_S)
@login_required
@csrf_protect
def marcar_vendido(name: str):
    """"Vendi": o item vai para "Itens vendidos", na página Histórico, com
    quanto a pessoa pagou e por quanto vendeu, e sai da lista (pedido do
    usuário, 16/11; "Meus trades" são as trocas)."""
    steamid = session["steamid"]
    lote = (request.form.get("lote") or "").strip() or None
    try:
        preco = fmt.ler_reais(request.form.get("sell_price"))
    except ValueError:
        preco = None
    try:
        quantidade = int((request.form.get("quantidade") or "1").strip())
    except ValueError:
        quantidade = 0
    if preco is None or not math.isfinite(preco) or preco <= 0 or preco > _MAX_PRECO:
        flash("Informe o valor que o comprador pagou (ex.: 35,10).", "error")
        return redirect(url_for("account.conta"))
    if quantidade < 1 or quantidade > _MAX_QUANTIDADE:
        flash("Não foi possível registrar a venda: confira a quantidade e o valor pago.",
              "error")
        return redirect(url_for("account.conta"))
    # Segunda confirmação (pedido do usuário, 16/11): a janela só envia
    # depois do "Sim, vendi"; sem JavaScript, a caixa "Confirmo que vendi".
    if request.form.get("confirmado") != "1":
        flash("Confirme que vendeu: nada foi alterado.", "error")
        return redirect(url_for("account.conta"))
    vendido = user_portfolio.tirar_vendidas(steamid, name, quantidade, lote=lote)
    if vendido is None:
        flash("Não foi possível registrar a venda: confira a quantidade e o valor pago.",
              "error")
        return redirect(url_for("account.conta"))
    venda = user_vendidos.adicionar(steamid, name, float(vendido["cost"]), preco, quantidade,
                                    posicao=vendido)
    # Vendido não volta pelo quadro de recuperação (revisão 16/11, rodada 2).
    from lodout.public_site import recuperar_posicoes
    recuperar_posicoes.ignorar(steamid, [name])
    pnl = venda.get("pnl") or 0
    resultado = (f"lucro de {fmt.brl(pnl)}" if pnl > 0 else
                 f"prejuízo de {fmt.brl(-pnl)}" if pnl < 0 else "sem lucro nem prejuízo")
    flash(f"{localize_name(name)} foi para “Itens vendidos”, no Histórico: vendido por {fmt.brl(preco)}"
          f"{' cada' if quantidade > 1 else ''}, {resultado} depois da taxa.", "success")
    return redirect(url_for("account.conta"))


def _celula_csv(valor) -> str:
    """Texto seguro pra planilha: nome que começa com = + - @ viraria
    fórmula no Excel (injeção de CSV), então ganha um apóstrofo."""
    texto = "" if valor is None else str(valor)
    return "'" + texto if texto[:1] in ("=", "+", "-", "@", "\t", "\r") else texto


def _num_csv(v) -> str:
    """Número com vírgula decimal (planilha em português)."""
    return "" if v is None else f"{v:.2f}".replace(".", ",")


@bp.route("/conta/tabela.csv")
@login_required
def exportar_tabela():
    """A tabela da conta como planilha (.csv), com os mesmos números da
    tela. Separador ";" e vírgula decimal, como o Excel em português
    espera; BOM pra acentos abrirem certos (2026-11-15)."""
    import csv
    import io
    steamid = session["steamid"]
    positions = user_portfolio.load_positions(steamid)
    meta = _meta_lucro(steamid)
    avaliacao = portfolio.evaluate_portfolio(positions, _preco_do_dia(positions))
    _marcar_lotes(avaliacao["rows"], positions)
    _contar_unidades(avaliacao["rows"], positions)
    avaliacao = _formatar_linhas(avaliacao, meta, inventario.colados(steamid))
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";", lineterminator="\r\n")
    escritor.writerow([
        "Item", "Nome na Steam", "Quantidade", "Lote",
        "Você pagou (cada)", "Vale hoje (cada)", "Vale hoje (total)",
        "Lucro se vender hoje", "Lucro (%)",
        "Venda sem prejuízo (cada)", "Quero lucrar (%)", "Venda para esse lucro (cada)",
        "Venda sugerida (cada)", "Situação"])
    for r in avaliacao["rows"]:
        custo = r.get("cost") if r.get("has_cost") else None
        empate = portfolio.break_even_price(custo) if custo else None
        qtd = r.get("quantity") or 1
        escritor.writerow([
            _celula_csv(r.get("name_fmt")), _celula_csv(r.get("name")), qtd,
            r.get("lote_numero") if (r.get("lotes_total") or 1) > 1 else "",
            _num_csv(custo), _num_csv(r.get("price")),
            _num_csv(r["price"] * qtd if r.get("price") is not None else None),
            _num_csv(r.get("pnl") if custo is not None else None),
            _num_csv(r.get("pnl_pct") if custo else None),
            _num_csv(empate), r["meta"] if empate else "",
            _num_csv(empate * (1 + r["meta"] / 100) if empate else None),
            _num_csv(r["venda"]["valor"] if r.get("venda") else None),
            # Revisão 30 (16/11): anunciado / fora do inventário.
            (("anunciado no Mercado" + (f" por {r['anuncio_preco_fmt']}" if r.get("anuncio_preco_fmt") else ""))
             if r.get("anunciado") else
             f"fora do inventário desde {r['fora_quando']}" if r.get("fora_desde") else
             "no inventário" if r.get("origem") == inventario.SOURCE_STEAM else
             "adicionado à mão"),
        ])
    nome = time.strftime("lodout-conta-%Y-%m-%d.csv", time.gmtime())
    resp = make_response("\ufeff" + saida.getvalue())
    resp.headers["Content-Type"] = "text/csv; charset=utf-8"
    resp.headers["Content-Disposition"] = f'attachment; filename="{nome}"'
    resp.headers["Cache-Control"] = "no-store"
    return resp


# Tipos que já saem acima com nome próprio (os carregadores tratam
# formato antigo e migração); o resto sai cru em "outros_dados".
_TIPOS_EXPORTADOS = {"portfolio", "trocas", "trades", "watchlist", "history",
                     "vendidos", "preferencias"}


def _outros_dados(steamid: str) -> dict:
    """Auditoria 29/11: a exportação deixava de fora o webhook do Discord
    que a pessoa cadastrou, os alertas já enviados e o estado da
    sincronização do inventário. Agora sai todo tipo guardado."""
    outros = {kind: user_store.load_user_json(steamid, kind, None)
              for kind in user_store.tipos_do_usuario(steamid)
              if kind not in _TIPOS_EXPORTADOS}
    return {"outros_dados": outros} if outros else {}


@bp.route("/conta/exportar")
@login_required
def exportar_dados():
    """JSON com todo dado pessoal ligado a essa conta -- LGPD/direito de
    portabilidade: o usuário não deveria precisar pedir pra ninguém pra
    ter uma cópia do que o Lodout guarda sobre ele."""
    steamid = session["steamid"]
    usuario = user_store.get_user(steamid)
    resp = jsonify({
        "exportado_em": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "usuario": usuario,
        "portfolio": user_portfolio.load_positions(steamid),
        "trocas": user_trocas.load(steamid),
        "watchlist": user_watchlist.load_items(steamid),
        "historico_valor": user_history.load_history(steamid),
        "vendidos": user_vendidos.load(steamid),
        "preferencias": user_store.load_user_json(steamid, "preferencias", {}),
        **_outros_dados(steamid),
    })
    resp.headers["Content-Disposition"] = (
        f'attachment; filename="lodout-dados-{steamid}.json"')
    resp.headers["Cache-Control"] = "private, no-store"
    return resp


@bp.route("/conta/excluir")
@login_required
def excluir_confirmar():
    """Tela de confirmação -- a exclusão em si é só na rota POST abaixo.
    Página própria (não um `confirm()` de JS) porque o site não usa
    JavaScript em nenhuma outra tela."""
    return render_template("conta_excluir.html", csrf_token=csrf_token())


@bp.route("/conta/excluir", methods=["POST"])
@rate_limited(MUTATION_MAX_HITS, MUTATION_WINDOW_S)
@login_required
@csrf_protect
def excluir():
    """Apaga a conta e todo dado pessoal (portfólio/trades/watchlist/
    histórico) -- irreversível. Ver `user_store.delete_user`."""
    steamid = session["steamid"]
    user_store.delete_user(steamid)
    apagar_perfil_cache(steamid)
    session.clear()
    # Confirmação na página inicial (antes não dizia nada).
    flash("Sua conta no Lodout foi excluída, com todos os seus dados.", "success")
    return redirect(url_for("index"))
