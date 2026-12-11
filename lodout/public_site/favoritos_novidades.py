"""O que mudou nos favoritos desde a última visita (Wave 19, Lote 1, 05/12).

Motivo para voltar ao site sem depender do Discord: a cada visita a
`/conta/favoritos`, o site guarda a nota, o preço e os alertas de cada
favorito; na visita seguinte, mostra o que mudou o bastante para importar
(nota andou `LIMIAR_NOTA` pontos ou mais, preço andou `LIMIAR_PRECO_PCT`% ou
mais, alerta que não estava disparado). O menu da conta mostra quantas
novidades há até a pessoa abrir a página.

Só usa dado que o site já guarda (coleta, cache de preços e catálogo):
nenhuma consulta à Steam. Recarregar a página na mesma hora mostra as
mesmas novidades (`_JANELA_S`), para a lista não sumir no F5.
"""
from __future__ import annotations

import time

from lodout import scan_store
from lodout.public_site import fmt, reserva, user_store

_KIND = "favoritos_visto"
LIMIAR_NOTA = 5
LIMIAR_PRECO_PCT = 5.0
_JANELA_S = 3600.0
_CACHE_TTL_S = 300.0
_cache_contagem: "dict[str, tuple[float, tuple, int]]" = {}


def limpar_cache() -> None:
    _cache_contagem.clear()


def foto(avaliados: "list[dict]", na_reserva: "bool | None" = None) -> dict:
    """{nome: {s: nota, p: preço, a: [alertas], an: [alertas de nota],
    r: coleta pela reserva}} dos itens já avaliados
    (`watchlist_routes._avaliar`). `r` (11/12): nota tirada sem a fila de
    encomendas não se compara com nota tirada com ela."""
    if na_reserva is None:
        na_reserva = reserva.ativa()
    return {
        it["name"]: {
            "s": it.get("score"),
            "p": it.get("price") if isinstance(it.get("price"), (int, float)) else None,
            "a": sorted({a["label"] for a in it.get("alertas") or [] if a.get("label")}),
            "an": sorted({a["label"] for a in it.get("alertas") or []
                          if a.get("label") and a.get("rule") == "score_above"}),
            "r": bool(na_reserva),
        }
        for it in avaliados if it.get("name")
    }


def _pct(v: float) -> str:
    if abs(v) >= 10:
        return f"{abs(v):.0f}%"
    return f"{abs(v):.1f}".rstrip("0").rstrip(".").replace(".", ",") + "%"


def comparar(base: dict, atual: dict, nomes_fmt: "dict[str, str] | None" = None) -> "list[dict]":
    """Novidades por item, as mais fortes primeiro: [{name, name_fmt,
    linhas: [texto], peso, tipo}]. Item sem foto anterior não conta (acabou
    de entrar nos favoritos)."""
    nomes_fmt = nomes_fmt or {}
    out = []
    for nome, agora in atual.items():
        antes = base.get(nome)
        if not isinstance(antes, dict):
            continue
        linhas, peso, tipo = [], 0.0, None
        # Uma visita com a coleta pela reserva (sem a fila) e a outra não:
        # a nota mudou pela falta do dado, não pelo mercado (11/12). Preço e
        # os outros alertas continuam valendo.
        mesma_regua = bool(antes.get("r")) == bool(agora.get("r"))
        de_nota = set() if mesma_regua else set(agora.get("an") or [])
        novos = [a for a in agora.get("a") or []
                 if a not in (antes.get("a") or []) and a not in de_nota]
        for a in novos:
            linhas.append(f"Alerta disparou: {a}")
            peso, tipo = peso + 1000, tipo or "alerta"
        s0, s1 = antes.get("s"), agora.get("s")
        if s0 is None and s1 is not None:
            linhas.append(f"Ganhou nota: {s1}")
            peso, tipo = peso + 50, tipo or "nota"
        elif (mesma_regua and s0 is not None and s1 is not None
              and abs(s1 - s0) >= LIMIAR_NOTA):
            verbo = "subiu" if s1 > s0 else "caiu"
            linhas.append(f"Nota {verbo} de {s0} para {s1}")
            peso, tipo = peso + abs(s1 - s0), tipo or ("nota_sobe" if s1 > s0 else "nota_cai")
        p0, p1 = antes.get("p"), agora.get("p")
        if p0 and p1 and p0 > 0:
            var = (p1 - p0) / p0 * 100
            if abs(var) >= LIMIAR_PRECO_PCT:
                verbo = "subiu" if var > 0 else "caiu"
                linhas.append(f"Preço {verbo} {_pct(var)}: de {fmt.brl(p0)} para {fmt.brl(p1)}")
                peso, tipo = peso + abs(var), tipo or ("preco_sobe" if var > 0 else "preco_cai")
        if linhas:
            out.append({"name": nome, "name_fmt": nomes_fmt.get(nome, nome),
                        "linhas": linhas, "peso": peso, "tipo": tipo})
    out.sort(key=lambda n: -n["peso"])
    return out


def _ler(steamid: str) -> dict:
    dados = user_store.load_user_json(steamid, _KIND, {})
    return dados if isinstance(dados, dict) else {}


def registrar_visita(steamid: str, avaliados: "list[dict]",
                     agora: "float | None" = None) -> dict:
    """Compara com a visita anterior, guarda a foto de agora e devolve
    {primeira_visita, novidades, desde_txt, desde_ts}."""
    agora = time.time() if agora is None else agora
    dados = _ler(steamid)
    atual = foto(avaliados)
    na_janela = (isinstance(dados.get("janela_ts"), (int, float))
                 and agora - dados["janela_ts"] < _JANELA_S
                 and isinstance(dados.get("base"), dict) and bool(dados["base"]))
    if na_janela:
        base, base_ts, janela_ts = dados["base"], dados.get("base_ts"), dados["janela_ts"]
    else:
        base, base_ts, janela_ts = dados.get("itens"), dados.get("ts"), agora
    user_store.save_user_json(steamid, _KIND, {
        "ts": agora, "itens": atual,
        "base": base if isinstance(base, dict) else {}, "base_ts": base_ts,
        "janela_ts": janela_ts,
    })
    _cache_contagem.pop(steamid, None)
    if not isinstance(base, dict):
        return {"primeira_visita": True, "novidades": []}
    nomes_fmt = {it["name"]: it.get("name_fmt") or it["name"] for it in avaliados}
    return {
        "primeira_visita": False,
        "novidades": comparar(base, atual, nomes_fmt),
        "desde_ts": base_ts,
        "desde_txt": scan_store.idade_txt(base_ts, now=agora) if base_ts else None,
        "limiar_nota": LIMIAR_NOTA,
        "limiar_preco": f"{LIMIAR_PRECO_PCT:.0f}%",
    }


def contar(steamid: str, avaliar, carregar_itens, agora: "float | None" = None) -> int:
    """Quantos favoritos têm novidade desde a última visita (para o menu).
    `avaliar`/`carregar_itens` vêm de watchlist_routes (sem import circular).
    Cache de 5 min por conta, renovado quando a coleta muda."""
    agora = time.time() if agora is None else agora
    dados = _ler(steamid)
    base = dados.get("itens")
    if not isinstance(base, dict) or not base:
        return 0
    chave = (scan_store.ts_ultima_gravacao(), dados.get("ts"))
    guardado = _cache_contagem.get(steamid)
    if guardado and guardado[1] == chave and agora - guardado[0] < _CACHE_TTL_S:
        return guardado[2]
    itens = carregar_itens(steamid)
    n = len(comparar(base, foto(avaliar(itens)))) if itens else 0
    _cache_contagem[steamid] = (agora, chave, n)
    return n
