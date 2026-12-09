"""Lógica de coleta e avaliação usada pelo worker do site público."""
from __future__ import annotations

import gzip
import hashlib
import inspect
import json
import sys
import math
import time
from typing import Callable

from lodout import (_paths, cases, discovery, fonte_csmarket, fonte_skinstrack,
                    scan_targets, signals, steam_api)
from lodout.prices import PriceCache
from lodout import textos


def _overview_da_pagina(page: "dict | None",
                        fator_preco: float) -> "dict | None":
    """{lowest, median, volume} só com a listing page, no formato do
    priceoverview -- pro modo de 1 requisição por item. None quando o
    book é de outro desgaste (aproximado) ou falta dado: aí quem chama
    faz a consulta completa.

    - lowest: menor anúncio do book x `fator_preco` (a razão medida pelo
      modo sombra entre priceoverview e o book; ex. 0.01 se o book vem
      em centavos).
    - median: mediana das vendas das 24 h anteriores ao ponto mais
      recente, ponderada pela quantidade de compras de cada ponto.
    - volume: compras nessas 24 h."""
    if not page or page.get("order_book_approx"):
        return None
    ask = (page.get("order_book") or {}).get("best_ask")
    if not isinstance(ask, (int, float)) or ask <= 0:
        return None
    median, volume = _mediana_volume_24h(page.get("price_history"))
    return {"lowest": round(ask * fator_preco, 2), "median": median,
            "volume": volume or None}


def _encomenda(ob: "dict | None", aproximado: bool, lowest: "float | None",
               fator_preco: "float | None") -> "dict | None":
    """Maior encomenda (pedido de compra) do item, em reais, e quantos
    pedidos há. O book vem na unidade da listing page: usa o fator medido
    do ciclo ou, sem ele, a potência de 10 que leva o menor anúncio do book
    ao menor preço já em reais. Book de outro desgaste não vale."""
    if not ob or aproximado:
        return None
    lance = ob.get("best_bid")
    if not isinstance(lance, (int, float)) or lance <= 0:
        return None
    fator = fator_preco
    if not fator:
        ask = ob.get("best_ask")
        if isinstance(ask, (int, float)) and ask > 0 and lowest:
            fator = 10 ** round(math.log10(float(lowest) / float(ask)))
    if not fator:
        return None
    maior = round(float(lance) * fator, 2)
    # Encomenda acima do menor anúncio seria comprada na hora: dado
    # incoerente (unidade errada ou book velho), melhor não mostrar.
    if lowest and maior > float(lowest) * 1.05:
        return None
    pedidos = ob.get("buy_count")
    return {"maior": maior,
            "pedidos": int(pedidos) if isinstance(pedidos, (int, float)) else None}


def _mediana_volume_24h(price_history: "list | None") -> "tuple[float | None, int | None]":
    """(mediana ponderada por compras, compras) das 24 h anteriores ao
    ponto mais recente do histórico da listing page."""
    hist = [p for p in price_history or []
            if isinstance(p, dict) and isinstance(p.get("time"), (int, float))
            and isinstance(p.get("price_median"), (int, float))]
    if not hist:
        return None, None
    corte = max(p["time"] for p in hist) - 86400
    janela = [p for p in hist if p["time"] > corte]
    volume = sum(int(p.get("purchases") or 0) for p in janela)
    pesos = sorted((p["price_median"], max(1, int(p.get("purchases") or 0)))
                   for p in janela)
    metade, acum = sum(w for _v, w in pesos) / 2, 0
    for v, w in pesos:
        acum += w
        if acum >= metade:
            return v, volume
    return None, volume


def scan_item(name: str, category: str | None = None,
             price_cache: "PriceCache | None" = None,
             fonte: str = "ambas",
             fator_preco: "float | None" = None,
             ritmo: float = 1.0,
             persistir_historico: bool = True) -> dict | None:
    """Avalia um item: preço, veredito, score + breakdown, riscos.

    `category` alimenta a exclusão de `pump_risk` por evento da Valve
    (ver `signals.pump_risk`). `price_cache`, se passado, recebe o preço
    mais recente (mesmo papel do `self._cache.put(...)` do Scanner).

    Retorna None se a Steam não devolveu preço nenhum     (falha de rede, item sem listagem, ou rate limit. Várias páginas sem
    `price_history` em sequência são suspeita de bloqueio, não prova de
    que os itens não têm histórico).

    `fonte="pagina"` (com `fator_preco`): 1 requisição por item -- tudo
    sai da listing page (`_overview_da_pagina`); só item com book
    aproximado ou sem dado faz o priceoverview também. Padrão "ambas":
    as 2 requisições de sempre.
    """
    overview_real = False
    fator_ritmo = max(1.0, float(ritmo or 1.0))
    # Fontes de fora (a Steam barra a VM desde 28/11): nenhuma consulta à
    # Steam. Skinstrack (30/11): histórico guardado da Steam + 1 ponto por
    # dia, sem volume. CSMarketAPI (01/12): livro, volume e histórico diário.
    externa = fonte in ("skinstrack", "csmarket")
    skinstrack = fonte == "skinstrack"
    try:
        if externa:
            modulo = fonte_skinstrack if skinstrack else fonte_csmarket
            page, overview = modulo.pagina_e_overview(name)
            if overview is None:
                return None
            fator_preco = 1.0
        elif steam_api.has_cached_page_data(name):
            # Página emprestada de um desgaste "irmão" (mesmo payload da
            # listing page): economiza a requisição pesada, mas o book é de
            # outro desgaste e o histórico não diz o preço de AGORA. Mesma
            # regra do modo "pagina" com book aproximado: busca o
            # priceoverview (1 requisição leve). Revisão 19/11: sem isso o
            # preço saía do último ponto do histórico.
            page = steam_api.get_market_page_data(name)
            overview = steam_api.get_market_overview(name)
            overview_real = overview is not None
        elif fonte == "pagina" and fator_preco:
            page = steam_api.get_market_page_data(name)
            if page is None and steam_api.em_cooldown("market_listings"):
                return None
            overview = _overview_da_pagina(page, fator_preco)
            if overview is None:
                time.sleep(steam_api.RATE_LIMIT_DELAY_S * fator_ritmo)
                overview = steam_api.get_market_overview(name)
                overview_real = overview is not None
        else:
            overview = steam_api.get_market_overview(name)
            overview_real = overview is not None
            # Se priceoverview acabou de levar 429, não faz a 2ª requisição
            # (market_listings) em seguida — evita duplicar 429 no mesmo item.
            if overview is None and steam_api.em_cooldown("priceoverview"):
                return None
            time.sleep(steam_api.RATE_LIMIT_DELAY_S * fator_ritmo)
            page = steam_api.get_market_page_data(name)
    except Exception as e:
        print(f"WARNING: scan_item({name}) failed: {e}", file=sys.stderr)
        return None

    lowest = overview.get("lowest") if overview else None
    median = overview.get("median") if overview else None
    volume = overview.get("volume") if overview else None
    derived_price = False

    if lowest is None and page and page.get("price_history"):
        ph = page["price_history"]
        last = ph[-1]
        price_val = last.get("price_median")
        if price_val and price_val > 0:
            lowest = price_val
            derived_price = True

    if (median is None or volume is None) and page and page.get("price_history"):
        m_24, v_24 = _mediana_volume_24h(page["price_history"])
        if median is None:
            median = m_24 if m_24 is not None else lowest
        if volume is None:
            volume = v_24

    if skinstrack:
        # Sem volume no Skinstrack: 0 viraria "Muito mais à venda do que se
        # vende (-10)" para todo item. Sem dado, sem fator.
        volume = None

    if lowest is None:
        return None

    if price_cache is not None:
        price_cache.put(name, lowest)

    ob = page.get("order_book") if page else None
    # Metadados oficiais da Steam (tags da description) -- vem na mesma
    # pagina, sem requisicao extra.
    meta = (page.get("meta") or {}) if page else {}
    verdict = steam_api.fair_value_verdict(
        lowest, median,
        spread=ob.get("spread") if ob else None,
        buy_count=ob.get("buy_count") if ob else None,
        sell_count=ob.get("sell_count") if ob else None,
        price_history=page.get("price_history") if page else None,
        tradable_restriction=meta.get("tradable_restriction"),
        best_ask=ob.get("best_ask") if ob else None,
    ) if page else steam_api.fair_value_verdict(lowest, median)
    supply = ob.get("sell_count") if ob else None
    if persistir_historico:
        signals.record_item_price(name, lowest)
        if volume:
            signals.record_item_volume(name, volume)
        if supply is not None:
            signals.record_item_supply(name, supply)

    # Fator "Subindo/Caindo em todos os períodos" com MÉDIAS DO DIA
    # (2026-11-14), não com um ponto horário isolado: no modo sombra da
    # coleta das 22:02, 27 de 172 itens (16%) mudavam -- 15 só estavam
    # "caindo" por uma venda avulsa e 11 tinham a queda real escondida por
    # uma venda avulsa mais alta. Mesma correção da tendência de 7 dias.
    multi = signals.multi_trend_diario(
        page.get("price_history", [])
    ) if page and page.get("price_history") else None
    # A colecao vem da tag ItemSet da Steam: resolve item que o mapa
    # manual _SKIN_TO_CASE nao cobre, sem sobrescrever o que ja' cobre.
    cs = cases.case_status(name, collection=meta.get("collection"))
    is_cont = cases.is_container(name)
    vol_hist = signals.load_item_volume(name) if persistir_historico else []

    # CSMarketAPI (30/11): a fonte dá a quantidade à venda de toda skin, e
    # "Muito mais à venda do que se vende (-10)" caía em 270 de 273 itens.
    # O fator fica só em caixas e cápsulas (ver o diagnóstico da comparação).
    supply_nota = (supply if (fonte != "csmarket" or is_cont) else None)
    score, breakdown = signals.enhanced_score(
        verdict, volume, supply_nota,
        multi_trend=multi,
        price_history=page.get("price_history") if page else None,
        case_status=cs,
        is_container=is_cont,
        volume_history=vol_hist,
        category=category,
    )

    dq = signals.data_quality(
        page.get("price_history") if page else []
    )

    pr = signals.pump_risk(
        price_history=page.get("price_history") if page else None,
        volume_history=vol_hist,
        category=category,
    )

    ob_approx = bool(page.get("order_book_approx")) if page else False
    if not externa:
        # A cópia guardada é o histórico da Steam; o das fontes de fora fica à parte.
        _guardar_copia_da_pagina(name, page)
    # Só mede comparação página vs priceoverview quando o priceoverview foi
    # realmente consultado; no modo `fonte="pagina"` com overview sintetizado
    # da própria página, gravar `_sombra` mascararia a revalidação do modo.
    sombra = _fonte_pagina(page, ob, ob_approx) if overview_real else None
    if sombra is not None and overview_real:
        sombra.update(_nota_so_com_a_pagina(
            sombra, score, lowest, volume, supply, ob, page, meta, multi,
            cs, is_cont, volume_history=vol_hist, category=category))
    approx_suffix = " ~" if ob_approx else ""

    return {
        "name": name,
        # Momento da coleta deste item -- o worker usa pra manter o dado
        # do ciclo anterior (marcado) quando o item falha no ciclo atual.
        "coletado_em": ((page or {}).get("coletado_em") or time.time()
                        if externa else time.time()),
        **({"fonte": fonte} if externa else {}),
        "price": lowest,
        "median": median,
        "score": score,
        "breakdown": breakdown,
        "data_quality": dq,
        "is_container": is_cont,
        # Codigo interno traduzido na hora (textos.py) -- quem exibe nao
        # precisa saber "tight"/"buyer_dominant"/"rising".
        "verdict": verdict.get("label", "—"),
        # `.get("diff_pct", 0)` sozinho não bastava: o default só vale
        # para chave ausente, não quando ela existe mas é None.
        "verdict_ok": (verdict.get("diff_pct")
                       if verdict.get("diff_pct") is not None else 0) <= 0,
        "spread": (textos.traduz(textos.SPREAD, verdict.get("spread_verdict"))
                   + (approx_suffix if verdict.get("spread_verdict") else "")),
        "book": (textos.traduz(textos.BOOK, verdict.get("book_verdict"))
                 + (approx_suffix if verdict.get("book_verdict") else "")),
        "trend": textos.traduz(textos.TREND, verdict.get("trend_verdict")),
        "trend_code": verdict.get("trend_verdict", ""),
        "volume": volume,
        "supply": supply,
        "sd_label": signals.supply_demand_ratio(volume, supply).get("label", ""),
        "liquidity_depth": signals.liquidity_depth(supply, vol_hist),
        "zscore": signals.price_zscore(
            page.get("price_history")) if page else {},
        "score_tooltip": signals.format_breakdown(breakdown),
        "case_label": cs.get("label", ""),
        "case_retired_at": cs.get("retired_at"),
        "case": cs.get("case"),
        "icon": meta.get("icon_url"),
        # Raridade da skin -- name_color (hex da Steam) e rarity_id (enum
        # estável) alimentam a cor de raridade do item na tabela. Vêm de
        # graça na mesma listing page, sem requisição extra.
        "rarity_id": meta.get("rarity_id"),
        "name_color": meta.get("name_color"),
        # quality_id (achado 2026-11-07, request real numa Karambit e
        # numas Sport Gloves): faca/luva tem name_color/rarity_id IGUAIS
        # aos de uma skin Covert comum -- só quality_id="unusual" (o
        # prefixo ★) distingue. Ver _raridade_suffix em server.py.
        "quality_id": meta.get("quality_id"),
        "category": category,
        "pump_risk": pr,
        "order_book_approx": ob_approx,
        # Encomendas (pedidos de compra) da mesma listing page, sem
        # requisição extra (pedido do usuário, 16/11): a maior e quantas.
        "encomenda": _encomenda(ob, ob_approx, lowest, fator_preco),
        "derived_price": derived_price,
        "variantes": _resumo_variantes(name, page),
        # "Isso já aconteceu antes?" na página do item: calculado aqui, com
        # o histórico completo que a página já trouxe (anos), em vez de
        # guardar o histórico inteiro. Nenhuma consulta a mais.
        "revenda_historica": signals.revenda_historica(
            page.get("price_history") if page else None),
        # Modo sombra (2026-11-13): o que a listing page sozinha diria de
        # menor preço e volume 24h, ao lado do priceoverview. Só medido --
        # `run_full_scan` tira isto do resultado (não vai pro scan_store
        # nem pra API) e resume em `comparar_fontes`.
        # Página veio sem histórico -- pode ser throttle silencioso da
        # Steam (AGENTS.md). `run_full_scan` decide e tira do resultado.
        "_sem_historico": not (page and page.get("price_history")),
        "_sombra": ({
            **(sombra or {}),
            "lowest_overview": (overview or {}).get("lowest"),
            "volume_overview": volume,
            "median_overview": (overview or {}).get("median"),
            "name": name,
        } if overview_real else None),
    }


# ── Cópia da página de cada item (2026-11-15) ─────────────────────────
# Guardada 1x por dia (histórico completo + ofertas) para o backtest diário
# (`public_site/backtest_diario.py`). Nasceu do "rodízio em sombra": medir
# quanto a nota mudaria se a página (a consulta pesada) fosse buscada só
# 1x por dia. Resultado (ciclo de 16/11 00:37 UTC, 140 itens): com cópia de
# até 8 h, 66% das notas iguais e diferença média de 5 pontos; de 8 a 16 h,
# 13% iguais e média de 20 pontos (ex.: 47 -> 100). A nota depende das
# últimas horas de preço; o rodízio não compensa e a medição foi desligada
# (2026-11-16). Nenhuma consulta a mais à Steam.
_RODIZIO_RENOVA_H = 24.0


def _rodizio_arquivo(name: str):
    nome = hashlib.sha1(name.encode("utf-8")).hexdigest() + ".json.gz"
    return _paths.DATA_DIR / "rodizio_paginas" / nome


def _ler_pagina_guardada(name: str) -> "tuple[float, dict] | None":
    arq = _rodizio_arquivo(name)
    if not arq.exists():
        return None
    try:
        dados = json.loads(gzip.decompress(arq.read_bytes()).decode("utf-8"))
        return float(dados["ts"]), dados["page"]
    except Exception:
        return None  # cópia ilegível: só não mede este item agora


def _guardar_pagina(name: str, page: dict, agora: float) -> None:
    guardada = _ler_pagina_guardada(name)
    if guardada and agora - guardada[0] < _RODIZIO_RENOVA_H * 3600:
        return
    pagina = {k: page.get(k) for k in
              ("price_history", "order_book", "order_book_approx", "meta")}
    arq = _rodizio_arquivo(name)
    try:
        arq.parent.mkdir(parents=True, exist_ok=True)
        _paths.atomic_write_bytes(arq, gzip.compress(
            json.dumps({"ts": agora, "name": name, "page": pagina}).encode("utf-8")))
    except OSError:
        pass


def _guardar_copia_da_pagina(name: str, page) -> None:
    if page and page.get("price_history"):
        _guardar_pagina(name, page, time.time())


def _nota_so_com_a_pagina(sombra: dict, score: int, lowest: float,
                          volume, supply, ob, page: dict, meta: dict,
                          multi, cs, is_cont: bool,
                          volume_history=None,
                          category: "str | None" = None) -> dict:
    """Modo sombra (2026-11-15): a nota que o item teria se a mediana e o
    volume viessem só da listing page (o modo de 1 consulta por item),
    ao lado da nota de verdade. A trava do modo exige mediana a até 5% do
    priceoverview em 90% dos itens e mede 81%; a pergunta que decide é
    quanto a NOTA mudaria. Só cálculo, nenhuma consulta a mais.

    Junto, a idade do ponto mais recente do histórico da página: se a
    divergência vier de janela desalinhada, aparece aqui."""
    hist = page.get("price_history") or []
    tempos = [p["time"] for p in hist
              if isinstance(p, dict) and isinstance(p.get("time"), (int, float))]
    out = {"nota_overview": score,
           "idade_ultimo_ponto_h": (round((time.time() - max(tempos)) / 3600, 1)
                                    if tempos else None)}
    mediana = sombra.get("mediana_24h")
    if not isinstance(mediana, (int, float)) or mediana <= 0:
        return out
    try:
        verdict_p = steam_api.fair_value_verdict(
            lowest, mediana,
            spread=ob.get("spread") if ob else None,
            buy_count=ob.get("buy_count") if ob else None,
            sell_count=ob.get("sell_count") if ob else None,
            price_history=hist,
            tradable_restriction=meta.get("tradable_restriction"),
            best_ask=ob.get("best_ask") if ob else None)
        nota_p, _ = signals.enhanced_score(
            verdict_p, sombra.get("compras_24h") or volume, supply,
            multi_trend=multi, price_history=hist, case_status=cs,
            is_container=is_cont, volume_history=volume_history,
            category=category)
    except Exception:
        return out
    out["nota_pagina"] = nota_p
    return out


def _fonte_pagina(page: "dict | None", ob: "dict | None",
                  ob_approx: bool) -> "dict | None":
    """Menor preço (book de venda) e compras das últimas 24h segundo a
    listing page -- só quando o book é do próprio item (não aproximado
    de outro wear). Valores crus, na unidade que a Steam mandou."""
    if not page or not ob or ob_approx:
        return None
    ask = ob.get("best_ask")
    hist = page.get("price_history") or []
    tempos = [p.get("time") for p in hist
              if isinstance(p.get("time"), (int, float))]
    compras = None
    if tempos:
        corte = max(tempos) - 86400
        compras = sum(int(p.get("purchases") or 0) for p in hist
                      if isinstance(p.get("time"), (int, float))
                      and p["time"] > corte)
    if not isinstance(ask, (int, float)) and compras is None:
        return None
    mediana, _vol = _mediana_volume_24h(hist)
    return {"best_ask": ask if isinstance(ask, (int, float)) else None,
            "compras_24h": compras,
            "mediana_24h": mediana}


# Ordem de exibição das variantes: desgaste (melhor -> pior) e, dentro
# dele, normal antes de StatTrak/Souvenir.
_ORDEM_DESGASTE = ("(Factory New)", "(Minimal Wear)", "(Field-Tested)",
                   "(Well-Worn)", "(Battle-Scarred)")
_VARIANTES_MAX = 12


def _resumo_variantes(nome: str, page: "dict | None") -> "list[dict]":
    """Outras versões da mesma skin (desgaste, StatTrak, Souvenir) que a
    listing page JÁ trouxe -- zero requisição extra. Pra cada uma: o
    preço mediano do ponto mais recente do histórico e as compras nas 24h
    anteriores a ele. É mediana de venda, não menor anúncio."""
    variantes = (page or {}).get("variants") or {}
    out = []
    for outro, hist in variantes.items():
        if outro == nome or not isinstance(hist, list):
            continue
        pontos = [p for p in hist if isinstance(p, dict)
                  and isinstance(p.get("time"), (int, float))
                  and isinstance(p.get("price_median"), (int, float))]
        if not pontos:
            continue
        ultimo = max(pontos, key=lambda p: p["time"])
        corte = ultimo["time"] - 86400
        out.append({
            "name": outro,
            "mediana": ultimo["price_median"],
            "ts": ultimo["time"],
            "compras_24h": sum(int(p.get("purchases") or 0) for p in pontos
                               if p["time"] > corte),
        })

    def _ordem(v: dict) -> tuple:
        n = v["name"]
        desgaste = next((i for i, w in enumerate(_ORDEM_DESGASTE) if w in n),
                        len(_ORDEM_DESGASTE))
        tipo = 1 if "StatTrak" in n else (2 if "Souvenir" in n else 0)
        return (desgaste, tipo, n)

    out.sort(key=_ordem)
    return out[:_VARIANTES_MAX]


def comparar_fontes(sombras: "list[dict]") -> "dict | None":
    """Quanto a listing page concorda com o priceoverview neste ciclo.

    `razao_preco` = mediana de lowest_overview / best_ask (1.0 = mesma
    unidade; 0.01 = book em centavos). `preco_concorda_pct` = % dos itens
    cujo preço convertido pela razão mediana fica a até 2% do overview.
    Mesma ideia pro volume (tolerância 25%) e pra mediana de 24 h
    (`razao_mediana`, tolerância 5%; a página já em reais, então a razão
    esperada é 1). Serve pra decidir, com dado de produção, se
    dá pra dispensar o priceoverview (metade das requisições por item)."""
    pares_p, pares_v, pares_m = [], [], []
    for f in sombras:
        lo, ask = f.get("lowest_overview"), f.get("best_ask")
        if isinstance(lo, (int, float)) and isinstance(ask, (int, float)) \
                and lo > 0 and ask > 0:
            pares_p.append(lo / ask)
        vo, vc = f.get("volume_overview"), f.get("compras_24h")
        if isinstance(vo, (int, float)) and isinstance(vc, (int, float)) \
                and vo > 0 and vc > 0:
            pares_v.append(vc / vo)
        mo, mp = f.get("median_overview"), f.get("mediana_24h")
        if isinstance(mo, (int, float)) and isinstance(mp, (int, float)) \
                and mo > 0 and mp > 0:
            pares_m.append(mp / mo)

    def _resumo(razoes: "list[float]", tol: float) -> "tuple[float | None, float | None]":
        if not razoes:
            return None, None
        ordenadas = sorted(razoes)
        med = ordenadas[len(ordenadas) // 2]
        ok = sum(1 for x in razoes if abs(x / med - 1) <= tol)
        return round(med, 6), round(100 * ok / len(razoes), 1)

    if not pares_p and not pares_v and not pares_m:
        return None
    rp, cp = _resumo(pares_p, 0.02)
    rv, cv = _resumo(pares_v, 0.25)
    rm, cm = _resumo(pares_m, 0.05)
    out = {"itens_preco": len(pares_p), "razao_preco": rp,
           "preco_concorda_pct": cp, "itens_volume": len(pares_v),
           "razao_volume": rv, "volume_concorda_pct": cv,
           "itens_mediana": len(pares_m), "razao_mediana": rm,
           "mediana_concorda_pct": cm}
    if rm:
        out.update(_mediana_por_liquidez(sombras, rm))
    nota = _comparar_notas(sombras)
    if nota:
        out["nota_com_pagina"] = nota
    return out


def _comparar_notas(sombras: "list[dict]") -> "dict | None":
    """Quantas notas mudariam com o modo de 1 consulta por item, e quanto."""
    pares = [(f.get("name"), f["nota_overview"], f["nota_pagina"])
             for f in sombras
             if isinstance(f.get("nota_overview"), (int, float))
             and isinstance(f.get("nota_pagina"), (int, float))]
    if not pares:
        return None
    difs = [(abs(p - o), n, o, p) for n, o, p in pares]
    mudam = [d for d in difs if d[0] > 0]
    mudam.sort(key=lambda d: -d[0])
    return {
        "itens": len(pares),
        "mudariam": len(mudam),
        "mudariam_pct": round(100 * len(mudam) / len(pares), 1),
        "mais_de_5_pontos": sum(1 for d in difs if d[0] > 5),
        "diferenca_media": round(sum(d[0] for d in difs) / len(difs), 2),
        "maiores": [{"name": n, "de": o, "para": p}
                    for _d, n, o, p in mudam[:10]],
    }


# Faixas de liquidez (vendas nas últimas 24 h, pelo priceoverview) pra
# ver onde a mediana da listing page diverge (2026-11-13: 87,2% no geral;
# a hipótese é que a divergência se concentra nos itens pouco negociados).
_FAIXAS_LIQUIDEZ = (("baixa", 0, 10), ("media", 10, 100), ("alta", 100, None))
_DIVERGENTES_MAX = 12


def _mediana_por_liquidez(sombras: "list[dict]", razao: float) -> dict:
    """Concordância da mediana por faixa de vendas/dia + os itens que
    mais divergem (nome, vendas, razão), pra decidir se dá pra usar a
    listing page sozinha só nos itens líquidos."""
    faixas = {nome: [0, 0] for nome, _a, _b in _FAIXAS_LIQUIDEZ}
    divergentes = []
    for f in sombras:
        mo, mp, vol = (f.get("median_overview"), f.get("mediana_24h"),
                       f.get("volume_overview"))
        if not (isinstance(mo, (int, float)) and isinstance(mp, (int, float))
                and mo > 0 and mp > 0 and isinstance(vol, (int, float))):
            continue
        r = (mp / mo) / razao
        ok = abs(r - 1) <= 0.05
        for nome, ini, fim in _FAIXAS_LIQUIDEZ:
            if vol >= ini and (fim is None or vol < fim):
                faixas[nome][0] += 1
                faixas[nome][1] += ok
                break
        if not ok:
            divergentes.append({"name": f.get("name"), "vendas_24h": vol,
                                "razao": round(r, 3),
                                "idade_ultimo_ponto_h": f.get("idade_ultimo_ponto_h")})
    divergentes.sort(key=lambda d: -abs(d["razao"] - 1))
    return {
        "mediana_por_liquidez": {
            nome: {"itens": n, "concorda_pct": (round(100 * ok / n, 1)
                                                if n else None)}
            for nome, (n, ok) in faixas.items()},
        "mediana_divergentes": divergentes[:_DIVERGENTES_MAX],
    }


# Itens SEGUIDOS cuja página veio sem histórico, sendo que no ciclo
# anterior tinham, pra tratar como throttle silencioso da Steam.
_SEM_HIST_SEGUIDOS = 3

# Primeiros itens do ciclo sem NENHUM resultado (e sem 429) pra concluir
# que a Steam (ou a rede) está fora e encerrar o ciclo.
_ABORTA_SEM_NADA = 10


# Famílias do disjuntor de `steam_api` que `scan_item` usa.
_FAMILIAS_SCAN = ("priceoverview", "market_listings")
# Teto de espera pelo disjuntor num ciclo. Passou disso, a Steam está
# bloqueando de verdade: o ciclo para e o worker mantém o dado anterior
# dos itens que faltaram, em vez de seguir batendo.
_ESPERA_DISJUNTOR_MAX_S = 45 * 60


def _cooldown_scan_s() -> float:
    return max(steam_api.cooldown_restante_s(f) for f in _FAMILIAS_SCAN)


def _algum_cooldown() -> bool:
    return any(steam_api.em_cooldown(f) for f in _FAMILIAS_SCAN)



# ── /avaliar: avaliador público de inventário (Fase 2) ──────────────────
#
# Cache simples em memória: {steamid: {"ts": float, "data": {...}}}
_AVALIAR_CACHE: dict = {}
_AVALIAR_CACHE_TTL_S = 300.0  # 5 min


def _extrair_steamid(entrada: str) -> str | None:
    """Extrai SteamID64 de link ou aceita SteamID64 direto.
    Vanity URL -> resolve via Steam Web API (ResolveVanityURL) no futuro;
    por ora só aceita SteamID64 explícito no link ou digitado."""
    import re
    _STEAMID64_RE = re.compile(r"^7656119\d{10}$")
    _VANITY_URL_RE = re.compile(
        r"^(?:https?://)?steamcommunity\.com/(?:id|profiles)/([^/?#]+)",
        re.IGNORECASE
    )
    if not entrada:
        return None
    entrada = entrada.strip()
    # SteamID64 direto
    _STEAMID64_RE = re.compile(r"^7656119\d{10}$")
    _VANITY_URL_RE = re.compile(
        r"^(?:https?://)?steamcommunity\.com/(?:id|profiles)/([^/?#]+)",
        re.IGNORECASE
    )
    if not entrada:
        return None
    entrada = entrada.strip()
    # SteamID64 direto
    if _STEAMID64_RE.match(entrada):
        return entrada
    # Link do inventário Steam
    m = _VANITY_URL_RE.match(entrada)
    if m:
        # Se for profiles/7656119..., já é SteamID64
        possivel = m.group(1)
        if _STEAMID64_RE.match(possivel):
            return possivel
        # Vanity URL (ex.: steamcommunity.com/id/meunome) - não resolvemos
        # aqui sem API key; o usuário deve colar o SteamID64 ou o link
        # completo do inventário que já contém o 7656119...
    return None


def _preco_do_dia_publico(positions: list[dict]) -> callable:
    """price_fn para portfolio.evaluate_portfolio: usa scan + catálogo.
    Igual a account._preco_do_dia mas sem user_portfolio/PriceCache legados."""
    scan = scan_store.load_last_scan()
    do_scan: dict = {}
    scan_ts = None
    if scan:
        scan_ts = scan.get("ts")
        for r in scan.get("results") or []:
            nome_r = r.get("name")
            preco_r = r.get("price")
            if nome_r and isinstance(preco_r, (int, float)):
                do_scan[nome_r] = float(preco_r)
    # catálogo para itens fora do scan
    from lodout.public_site import catalogo
    nomes = [p.get("name") for p in positions if p.get("name")]
    faltam = [n for n in nomes if n and n not in do_scan]
    do_catalogo = catalogo.precos(faltam) if faltam else {}

    def _preco(nome: str):
        if nome in do_scan:
            return do_scan[nome]
        return do_catalogo.get(nome)

    _preco._scan_ts = scan_ts
    _preco._do_scan = do_scan
    _preco._do_catalogo = do_catalogo
    return _preco


def _avaliar_inventario(steamid: str) -> dict:
    """Busca inventário público e avalia. Retorna dict com resultado ou erro."""
    from lodout import steam_api
    from lodout import portfolio as portfolio_mod

    # Rate limit da Steam (inventory) - usa o disjuntor do módulo
    if steam_api.em_cooldown("inventory"):
        return {"erro": "steam_rate_limited", "mensagem": "A Steam pediu pausa na leitura de inventários. Tente novamente em alguns minutos."}

    status, itens = steam_api.fetch_inventory(steamid)

    if status == steam_api.INV_PRIVATE:
        return {"erro": "private", "mensagem": "Este inventário está privado. Na Steam: Perfil → Editar perfil → Privacidade → Inventário: Público."}
    if status == steam_api.INV_EMPTY:
        return {"erro": "empty", "mensagem": "O inventário não tem itens vendíveis no Mercado da Steam (CS2)."}
    if status == steam_api.INV_RATE_LIMITED:
        return {"erro": "steam_rate_limited", "mensagem": "A Steam bloqueou a leitura (429). Tente novamente mais tarde."}
    if status != steam_api.INV_OK or not itens:
        return {"erro": "error", "mensagem": "Não foi possível ler o inventário. Confira o link e tente novamente."}

    # Converte para formato de posições (sem custo, source="steam")
    positions = []
    for it in itens:
        positions.append({
            "name": it["name"],
            "cost": None,
            "quantity": int(it.get("quantity") or 1),
            "source": "steam",
            "icon": it.get("icon"),
        })

    # Avalia com portfolio.evaluate_portfolio
    preco_fn = _preco_do_dia_publico(positions)
    avaliacao = portfolio_mod.evaluate_portfolio(positions, preco_fn)

    # Enriquece linhas com nota, ícone, rótulos
    scan = scan_store.load_last_scan()
    scan_by_name = {r["name"]: r for r in (scan.get("results") or [])} if scan else {}

    for row in avaliacao["rows"]:
        raw = scan_by_name.get(row["name"])
        row["score"] = raw.get("score") if raw else None
        row["has_score"] = row["score"] is not None
        row["price_fmt"] = fmt.brl(row.get("price"))
        row["valor_total_fmt"] = fmt.brl((row.get("price") or 0) * (row.get("quantity") or 1))
        row["name_fmt"] = localize_name(row["name"])
        row["icon"] = raw.get("icon") if raw else row.get("icon")
        row["raridade"] = raw.get("raridade_id") if raw else None
        row["name_color"] = raw.get("name_color") if raw else None
        # Rótulo "Dado limitado" ou "Sem nota no Lodout"
        if raw and raw.get("data_quality", {}).get("level") == "low":
            row["aviso_dado"] = "Dado limitado"
        elif not raw:
            row["aviso_dado"] = "Sem nota no Lodout"
        else:
            row["aviso_dado"] = None

    # Totais
    t = avaliacao["totals"]
    total_bruto = t.get("market", 0.0)
    total_liquido = t.get("net_if_sold", 0.0)
    com_preco = sum(1 for r in avaliacao["rows"] if r.get("price") is not None)
    sem_preco = len(avaliacao["rows"]) - com_preco
    com_nota = sum(1 for r in avaliacao["rows"] if r.get("has_score"))
    sem_nota = len(avaliacao["rows"]) - com_nota

    return {
        "ok": True,
        "steamid": steamid,
        "positions": avaliacao["rows"],
        "totais": {
            "bruto_fmt": fmt.brl(total_bruto),
            "liquido_fmt": fmt.brl(total_liquido),
            "itens": len(avaliacao["rows"]),
            "com_preco": com_preco,
            "sem_preco": sem_preco,
            "com_nota": com_nota,
            "sem_nota": sem_nota,
        },
        "idade_precos": scan_store.idade_txt(preco_fn._scan_ts) if preco_fn._scan_ts else None,
    }


def _avaliar_com_cache(steamid: str) -> dict:
    """Wrapper com cache em memória (5 min)."""
    import time
    agora = time.time()
    entry = _AVALIAR_CACHE.get(steamid)
    if entry and (agora - entry["ts"]) < _AVALIAR_CACHE_TTL_S:
        return {"cached": True, **entry["data"]}
    resultado = _avaliar_inventario(steamid)
    if resultado.get("ok"):
        _AVALIAR_CACHE[steamid] = {"ts": agora, "data": resultado}
    return {"cached": False, **resultado}


# Module-level cache for /avaliar
_AVALIAR_CACHE: dict = {}
_AVALIAR_CACHE_TTL_S = 300.0  # 5 min


def run_full_scan(categories: "dict[str, list[str]] | None" = None,
                  on_progress: "Callable[[str], None] | None" = None,
                  discovery_enabled: bool = False,
                  cancelled: "Callable[[], bool] | None" = None,
                  falhas: "list[str] | None" = None,
                  ritmo: float = 1.0,
                  relatorio: "dict | None" = None,
                  tinham_historico: "set[str] | None" = None,
                  pular: "set[str] | None" = None,
                  on_resultado: "Callable[[dict], None] | None" = None,
                  prioridade: "dict[str, float] | None" = None,
                  fonte: str = "ambas",
                  fator_preco: "float | None" = None,
                  ) -> list[dict]:
    """Escaneia as categorias (default: todas de `scan_targets`), sem Qt.

    Pensado pro worker do site público: roda num processo próprio, sem
    threading/sinais, respeitando o mesmo `RATE_LIMIT_DELAY_S` de sempre.
    `on_progress`/`cancelled` são ganchos opcionais pra quem chama logar
    ou pedir parada graciosa entre itens. `falhas`, se passada, recebe o
    nome de cada item que terminou o ciclo sem resultado.

    Disjuntor (2026-11-13): com uma família em cooldown depois de um 429,
    `steam_api` recusa a chamada sem requisição -- o laço antigo seguia
    pela lista e perdia ~8 itens por 429 (o ciclo voltava com 177-181 de
    185). Agora o laço ESPERA o cooldown acabar antes do próximo item
    (mesmo total de requisições, nenhum item pulado) e o item que levou
    o 429 é repetido UMA vez no fim do ciclo, bem depois do bloqueio --
    nunca em seguida (ver AGENTS.md). Esperas somadas acima de
    `_ESPERA_DISJUNTOR_MAX_S` encerram o ciclo.

    `ritmo` (>= 1) multiplica a pausa ENTRE itens -- o worker sobe quando
    o ciclo anterior levou 429 (lido de `steam_api.RATE_LIMIT_DELAY_S` na
    hora, nunca copiado). `relatorio`, se passado, recebe `pausas_429`
    (quantas vezes o laço esperou o disjuntor), `sem_preco` (itens que
    falharam sem bloqueio nenhum -- candidatos a "sem anúncio"),
    `throttle_silencioso` (quantas vezes a regra abaixo disparou) e
    `encerrou_por_429` (o teto de espera estourou e o ciclo foi cortado).
    Contadores e flags são escritos DURANTE o laço, não só no fim, pra
    sobreviver a checkpoint/reinício no meio do ciclo.

    Throttle silencioso (AGENTS.md): a Steam às vezes responde 200 com a
    página sem histórico. Um item assim entrava com nota calculada sem
    histórico -- nota errada, não item faltando. Com `tinham_historico`
    (itens que tinham histórico no ciclo anterior), `_SEM_HIST_SEGUIDOS`
    itens seguidos nessa situação abrem o disjuntor de listing page (a
    mesma pausa escalonada de um 429) e voltam pro fim do ciclo. Se um
    item normal aparece antes disso, os anteriores eram genuínos e
    entram como vieram.

    Retomada (2026-11-13): `pular` são nomes já coletados neste ciclo
    antes de um reinício (checkpoint do worker) -- não são buscados de
    novo. `on_resultado` é chamado com cada resultado aceito, na hora,
    pra quem chama gravar o checkpoint.

    `prioridade` (nome -> chave, menor primeiro) ordena a lista INTEIRA,
    não categoria por categoria: se o ciclo for cortado, quem fica sem
    preço é o menos relevante, não sempre a última categoria. Nome sem
    chave vale 0.

    Steam fora do ar (2026-11-13): se os `_ABORTA_SEM_NADA` primeiros
    itens falham sem nenhum resultado e sem 429 (manutenção, rede da VM
    caída), o ciclo encerra ali -- antes ele seguia a lista inteira com
    2 requisições por item, todas perdidas. `relatorio["abortado"]`.
    """
    ritmo = max(1.0, float(ritmo or 1.0))
    if categories is None:
        categories = scan_targets.SCAN_BY_CATEGORY

    items: list[tuple[str, str]] = []
    vistos: set[str] = set()
    for nome_cat, fallback in categories.items():
        if cancelled and cancelled():
            break
        achados, origem = discovery.resolve_scan_items(
            nome_cat, fallback, enabled=discovery_enabled,
        )
        for nome in achados:
            if nome not in vistos:
                vistos.add(nome)
                items.append((nome, nome_cat))
        if origem == discovery.SOURCE_DISCOVERY:
            time.sleep(steam_api.RATE_LIMIT_DELAY_S)

    def _avisa(msg: str) -> None:
        if on_progress:
            on_progress(msg)

    esperado = 0.0
    pausas = 0
    encerrou_por_429 = False

    def _espera_disjuntor() -> bool:
        """Dorme até o disjuntor fechar. False = estourou o teto do ciclo."""
        nonlocal esperado, pausas, encerrou_por_429
        espera = _cooldown_scan_s()
        if espera <= 0:
            return True
        pausas += 1
        # Escreve durante o laço (não só no fim) pra sobreviver a um
        # checkpoint do worker no meio do ciclo (26/11).
        if relatorio is not None:
            relatorio["pausas_429"] = pausas
        if esperado + espera > _ESPERA_DISJUNTOR_MAX_S:
            encerrou_por_429 = True
            if relatorio is not None:
                relatorio["encerrou_por_429"] = True
            _avisa("Steam segue bloqueando; ciclo encerrado antes do fim")
            return False
        _avisa(f"Steam pediu pausa (429): esperando {espera / 60:.1f} min")
        if cancelled is None:
            time.sleep(espera)
            esperado += espera
            return True
        restante = espera
        while restante > 0:
            if cancelled():
                return False
            passo = min(2.0, restante)
            time.sleep(passo)
            restante -= passo
            esperado += passo
        return not cancelled()

    if pular:
        items = [(n, c) for n, c in items if n not in pular]
    if prioridade:
        # sort é estável: empate mantém a ordem das categorias.
        items.sort(key=lambda it: prioridade.get(it[0], 0.0))

    # Só repassa parâmetros extras quando não são o padrão (os fakes de
    # teste de scan_item podem não conhecer fonte/fator_preco/ritmo).
    extra_item = ({"fonte": fonte, "fator_preco": fator_preco}
                  if fonte != "ambas" else {})
    if ritmo > 1.0:
        try:
            if "ritmo" in inspect.signature(scan_item).parameters:
                extra_item["ritmo"] = ritmo
        except (TypeError, ValueError):
            pass

    results: list[dict] = []
    sem_resultado: list[str] = []
    sem_preco: list[str] = []
    sombras: list[dict] = []

    suspeitos: list[tuple[str, str, dict]] = []
    throttle = 0

    def _libera_suspeitos() -> None:
        for _n, _c, r in suspeitos:
            _guarda(r)
        suspeitos.clear()

    def _avalia(name: str, cat: str, result: dict) -> None:
        nonlocal throttle
        if (tinham_historico is not None and result.get("_sem_historico")
                and name in tinham_historico):
            suspeitos.append((name, cat, result))
            if len(suspeitos) >= _SEM_HIST_SEGUIDOS:
                throttle += 1
                if relatorio is not None:
                    relatorio["throttle_silencioso"] = throttle
                _avisa(f"{len(suspeitos)} páginas seguidas sem histórico: "
                       "tratando como bloqueio silencioso")
                steam_api._registrar_rate_limit("market_listings")
                adiados.extend((n, c) for n, c, _r in suspeitos)
                suspeitos.clear()
            return
        _libera_suspeitos()
        _guarda(result)

    def _guarda(result: dict) -> None:
        result.pop("_sem_historico", None)
        sombra = result.pop("_sombra", None)
        if sombra:
            sombras.append(sombra)
        results.append(result)
        if on_resultado:
            on_resultado(result)
    adiados: list[tuple[str, str]] = []
    interrompido = False
    abortado = False
    for i, (name, cat) in enumerate(items):
        if cancelled and cancelled():
            interrompido = True
            break
        if not _espera_disjuntor():
            interrompido = True
            sem_resultado.extend(n for n, _c in items[i:])
            break
        _avisa(f"[{i + 1}/{len(items)}] {name}")
        result = scan_item(name, category=cat, **extra_item)
        if result:
            _avalia(name, cat, result)
        elif _algum_cooldown():
            # Este item levou o 429: tenta de novo só no fim do ciclo.
            adiados.append((name, cat))
        else:
            sem_resultado.append(name)
            sem_preco.append(name)
            if (len(sem_preco) >= _ABORTA_SEM_NADA and not results
                    and not suspeitos and not adiados):
                motivo_vazio = ("fonte de preços sem dado disponível."
                          if fonte in ("skinstrack", "csmarket")
                          else "Steam fora do ar?")
                _avisa(f"{len(sem_preco)} primeiros itens sem nenhuma "
                       f"resposta: {motivo_vazio} Ciclo encerrado")
                interrompido = abortado = True
                if relatorio is not None:
                    relatorio["abortado"] = True
                sem_resultado.extend(n for n, _c in items[i + 1:])
                break
        if fonte not in ("skinstrack", "csmarket"):
            time.sleep(steam_api.RATE_LIMIT_DELAY_S * ritmo)

    _libera_suspeitos()
    for name, cat in adiados:
        if interrompido or (cancelled and cancelled()) or not _espera_disjuntor():
            interrompido = True
            sem_resultado.append(name)
            continue
        _avisa(f"Repetindo depois da pausa: {name}")
        result = scan_item(name, category=cat, **extra_item)
        if result:
            _guarda(result)
        else:
            sem_resultado.append(name)
            if not _algum_cooldown():
                sem_preco.append(name)
        time.sleep(steam_api.RATE_LIMIT_DELAY_S * ritmo)

    if falhas is not None:
        falhas.extend(sem_resultado)
    if relatorio is not None:
        relatorio["pausas_429"] = pausas
        relatorio["sem_preco"] = sem_preco
        relatorio["comparacao_fontes"] = comparar_fontes(sombras)
        relatorio["throttle_silencioso"] = throttle
        relatorio["abortado"] = abortado
        # 26/11: "encerrou antes do fim" por 429 precisa ser distinguido
        # de uma coleta que terminou com todos os itens depois de pausas.
        relatorio["encerrou_por_429"] = encerrou_por_429
    return results
