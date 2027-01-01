"""Backtest diário da nota, no servidor e sem consultar a Steam.

Pergunta: no passado, itens com nota alta subiram mais que os de nota
baixa -- a ponto de pagar a taxa de 15% da Steam? Usa as cópias da página
de cada item que a coleta já guarda (`data/rodizio_paginas/`, histórico
completo de preço) e `score_backtest.relatorio()` (replay sem lookahead).
Resultado em `data/backtest_resultado.json`, no `/api/health` -> backtest.

Limites de leitura (ver score_backtest.py): a amostra são os itens que o
site acompanha HOJE (populares, sobreviventes -- viés de seleção), o
livro de ofertas não tem histórico, e passado não garante futuro.
"""
from __future__ import annotations

import json
import logging
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from lodout import _paths, cases, scan_engine, scan_store, score_backtest
from lodout.public_site import fmt

_logger = logging.getLogger(__name__)
# 20 h, não 24: de madrugada (`segundos_ate_a_janela`) o de ontem terminou
# depois das 3h, e com 24 h ele pularia um dia sim, um dia não.
INTERVALO_S = 20 * 3600
# Janela de Brasília em que o cálculo pode COMEÇAR (26/12). Ele leva de 1 a 5
# horas e ocupa ~460 MB de uma VM de 945 MB: rodava logo depois da coleta, no
# horário de visita, e deixava o site lento.
JANELA_BR = (2, 6)
# Medição por fator (revisão 17/11): a faixa 85-100 teve o pior resultado
# a 1 ano. Split fixo por item -- hipóteses saem da calibração (70%), o
# que se reporta é a confirmação (30%). Só mede; não muda a nota.
_FATORES_SEED = 20261117


def _caminho():
    # LODOUT_BACKTEST_SAIDA: só para conferir, na VM, o resultado de dois
    # jeitos de rodar sem tocar no arquivo que o site lê (12/12).
    outro = os.environ.get("LODOUT_BACKTEST_SAIDA")
    return Path(outro) if outro else _paths.DATA_DIR / "backtest_resultado.json"


def ler() -> dict:
    dados = _paths.load_json_record(_caminho(), {})
    return dados if isinstance(dados, dict) else {}


def ligado() -> bool:
    from lodout._ambiente import ambiente
    return (ambiente("BACKTEST_DIARIO") or "").strip().lower() in ("1", "true", "sim")


def _experimento_ligado() -> bool:
    from lodout._ambiente import ambiente
    return (ambiente("EXPERIMENTO_CAIXAS") or "").strip().lower() in ("1", "true", "sim")


def montar_itens() -> "list[dict]":
    scan = scan_store.load_last_scan() or {}
    itens = []
    for r in scan.get("results") or []:
        nome = r.get("name")
        guardada = scan_engine._ler_pagina_guardada(nome) if nome else None
        hist = (guardada[1] or {}).get("price_history") if guardada else None
        if hist:
            itens.append({"name": nome, "price_history": hist,
                          "is_container": cases.is_container(nome)})
    return itens


# ── Revisão da nota das caixas (2026-11-16) ──────────────────────────
# O backtest diário mostrou que a nota quase não ordena caixas a 30 e 90
# dias. Variantes e regra de decisão registradas ANTES de ver os dados:
# - split fixo por item (score_backtest.split_itens, seed abaixo): 70% das
#   caixas calibram, 30% confirmam;
# - variantes medidas só na calibração;
# - uma variante só ganha se melhorar o Spearman das caixas em pelo menos
#   2 dos 3 horizontes (30, 90, 365 d) sem piorar o de 365 d em mais de
#   0,02;
# - a escolhida roda UMA vez na confirmação (_CAIXAS_CONFIRMAR); o número
#   da confirmação é o que se reporta, sem ajustar depois de vê-lo.
# Nada disto muda a nota do site: só mede.
_CAIXAS_SEED = 20261116
_CAIXAS_VARIANTES = (
    ("atual", {}),
    ("reversao_em_caixas", {"_REVERSAL_IN_CONTAINERS": True}),
    ("sem_nivel_de_preco", {"_PRICE_LEVEL_ENABLED": False}),
    ("sem_queda_do_topo", {"_DRAWDOWN_AT_HIGH_ENABLED": False}),
    ("bonus_de_idade", {"_VINTAGE_BONUS_ENABLED": True}),
)
# Nome da variante a confirmar (depois de ver a calibração), ou None.
_CAIXAS_CONFIRMAR: "str | None" = None


def _medir_variante(itens, mudancas: dict, horizontes=(30, 90, 365)) -> dict:
    from lodout import signals
    antes = {k: getattr(signals, k) for k in mudancas}
    try:
        for k, v in mudancas.items():
            setattr(signals, k, v)
        out = {}
        for h in horizontes:
            r = score_backtest.avaliar(itens, h)
            out[str(h)] = {"n": r["n"], "spearman": r["spearman"]}
        return out
    finally:
        for k, v in antes.items():
            setattr(signals, k, v)


def experimento_caixas(itens: "list[dict]") -> dict:
    calibracao, confirmacao = score_backtest.split_itens(itens, seed=_CAIXAS_SEED)
    cal = [i for i in calibracao if i.get("is_container")]
    conf = [i for i in confirmacao if i.get("is_container")]
    out = {"caixas_calibracao": len(cal), "caixas_confirmacao": len(conf),
           "calibracao": {}}
    for nome, mudancas in _CAIXAS_VARIANTES:
        out["calibracao"][nome] = _medir_variante(cal, mudancas)
    if _CAIXAS_CONFIRMAR:
        mud = dict(_CAIXAS_VARIANTES).get(_CAIXAS_CONFIRMAR)
        if mud is not None:
            out["confirmacao"] = {
                "variante": _CAIXAS_CONFIRMAR,
                "atual": _medir_variante(conf, {}),
                _CAIXAS_CONFIRMAR: _medir_variante(conf, mud),
            }
    return out


# Teste "para a frente" (22/11, pedido do usuário): o replay acima não
# consegue medir os fatores do livro de ofertas ("Fácil de comprar e
# vender" +25, "Bem mais encomendas do que itens à venda" +20), que não têm histórico
# na Steam -- e são eles que mais pesam no Top 20 de hoje. Aqui a nota é
# a de VERDADE, a que o site mostrou naquele dia (notas_historico, desde
# 17/11), comparada com o preço `horizonte` dias depois (a mesma conta de
# retorno do replay: bruto, sem a taxa de 15%). Os pesos mudaram em 22/11
# (fatores "mediana" e "multi_period" de skins saíram): notas antes e
# depois disso não são a mesma régua. Pares do mesmo item em dias
# seguidos não são independentes: ler o Spearman com cuidado.
_PARA_FRENTE_HORIZONTES = (7, 30)
_PARA_FRENTE_MIN_PARES = 30
PESOS_MUDARAM_EM = "2026-12-15"


# Wave 17 (05/12): as cópias da Steam pararam em ~27/11 (a coleta passou
# para fontes externas e o scan não as renova mais), então o retorno 30 dias
# depois sairia sempre vazio. O retorno agora vem da série diária em DÓLAR do
# CSMarketAPI (fonte_csmarket.series_diarias), base e alvo da mesma série --
# a conta fica livre do câmbio. Item sem essa série usa a cópia da Steam
# (reais). O resultado também sai quebrado por tipo, pelo Top 20 do dia, pela
# régua em vigor no dia da nota e pelo split calibração/confirmação.
_REGUAS = (
    # (chave, de, até -- dia de Brasília 'AAAA-MM-DD', inclusive)
    ("steam_pesos_antigos", "0000-00-00", "2026-11-21"),
    ("steam_pesos_novos", "2026-11-22", "2026-11-29"),
    ("skinstrack_sem_livro", "2026-11-30", "2026-11-30"),
    ("csmarket_livro_completo", "2026-12-01", "2026-12-14"),
    ("livro_recalibrado_15dez", "2026-12-15", "9999-99-99"),
)
_MOEDA = ("Retorno pela mediana diária de vendas em dólar (CSMarketAPI), base e "
          "alvo da mesma série, sem o efeito do câmbio; itens sem essa série "
          "usam a cópia da Steam, em reais.")


def _dia_br(ts: float) -> str:
    from lodout.public_site import notas_historico
    return time.strftime("%Y-%m-%d", time.gmtime(ts + notas_historico._FUSO_BR_S))


def _regua(dia: str) -> str:
    return next(k for k, de, ate in _REGUAS if de <= dia <= ate)


# Foto de nota tirada num ciclo pela reserva (08/12: a fonte principal
# parou e o ciclo usou a do catálogo, sem fila de encomendas): régua à parte.
_REGUA_RESERVA = "reserva_sem_livro"
_REGUA_POR_ITEM = "reserva_por_item"
_REGUA_ESTAVEL = "nota_estavel"  # 24/12, lodout/nota_estavel.py
_RESERVA_TOLERANCIA_S = 15 * 60


def _tempos_de_reserva(por_item: bool = False) -> "list[float]":
    from lodout import fonte_csmarket
    try:
        return fonte_csmarket.tempos_de_reserva(por_item=por_item)
    except Exception:  # medir não pode derrubar o backtest do dia
        _logger.exception("Horas da reserva ilegíveis")
        return []


def _tempos_de_nota_estavel() -> "list[float]":
    from lodout import fonte_csmarket
    try:
        return fonte_csmarket.tempos_de_nota_estavel()
    except Exception:  # medir não pode derrubar o backtest do dia
        _logger.exception("Horas da nota estável ilegíveis")
        return []


def _regua_da_foto(ts: float, dia: str, reserva: "list[float]",
                   por_item: "list[float] | None" = None,
                   estavel: "list[float] | None" = None) -> str:
    if any(abs(ts - t) <= _RESERVA_TOLERANCIA_S for t in por_item or []):
        return _REGUA_POR_ITEM
    if any(abs(ts - t) <= _RESERVA_TOLERANCIA_S for t in reserva):
        return _REGUA_RESERVA
    if any(abs(ts - t) <= _RESERVA_TOLERANCIA_S for t in estavel or []):
        return _REGUA_ESTAVEL
    return _regua(dia)


def _resumo(linhas: "list[dict]") -> dict:
    """n, itens, mediana e (com pares suficientes) o Spearman de um recorte."""
    import statistics
    out = {"pares": len(linhas), "itens": len({r["name"] for r in linhas})}
    if not linhas:
        return out
    rets = [r["retorno_pct"] for r in linhas]
    out["mediana_pct"] = round(statistics.median(rets), 1)
    out["passou_taxa_pct"] = round(100 * sum(1 for x in rets if x >= 15) / len(rets))
    out["caiu_pct"] = round(100 * sum(1 for x in rets if x < 0) / len(rets))
    if len(linhas) >= _PARA_FRENTE_MIN_PARES:
        sp = score_backtest.spearman([r["score"] for r in linhas], rets)
        out["spearman"] = round(sp, 3) if sp is not None else None
    return out


def _top20_salvo() -> "dict[str, set]":
    """{dia de Brasília: nomes} do último Top 20 gravado em cada dia
    (rankings.json, o que o site mostrou)."""
    from lodout import ranking
    out: "dict[str, set]" = {}
    for snap in ranking.load_snapshots():
        ts = snap.get("ts") if isinstance(snap, dict) else None
        if not ts:
            continue
        out[_dia_br(float(ts))] = {i.get("name") for i in snap.get("items") or []
                                   if isinstance(i, dict)}
    return out


def _series_csmarket(desde_ts: "float | None") -> "dict[str, list[dict]]":
    if not desde_ts:
        return {}
    from lodout import fonte_csmarket
    desde = time.strftime("%Y-%m-%d", time.gmtime(desde_ts - 3 * 86400))
    try:
        return fonte_csmarket.series_diarias(desde)
    except Exception:  # medir não pode derrubar o backtest do dia
        _logger.exception("Série diária do CSMarketAPI indisponível")
        return {}


def teste_para_frente(itens: "list[dict]", horizonte_dias: int = 30,
                      agora: "float | None" = None,
                      series: "dict | None" = None,
                      top20: "dict | None" = None,
                      reserva: "list[float] | None" = None) -> dict:
    from lodout.public_site import notas_historico
    agora = time.time() if agora is None else agora
    inicio = notas_historico.primeiro_ts_completo()
    if series is None:
        series = _series_csmarket(inicio)
    if top20 is None:
        top20 = _top20_salvo()
    if reserva is None:
        reserva = _tempos_de_reserva()
    por_item = _tempos_de_reserva(por_item=True)
    estavel = _tempos_de_nota_estavel()
    copias = {i["name"]: i["price_history"] for i in itens if i.get("price_history")}
    fotos = notas_historico.fotos_diarias(agora - horizonte_dias * 86400)
    # Dias sem Top 20 gravado: as 20 maiores notas da foto do dia.
    por_dia: "dict[str, list]" = {}
    for nome, ts, nota in fotos:
        por_dia.setdefault(_dia_br(ts), []).append((nota, nome))
    top_do_dia = {}
    for dia, notas in por_dia.items():
        salvo = top20.get(dia)
        top_do_dia[dia] = salvo if salvo else {
            n for _s, n in sorted(notas, key=lambda x: (-x[0], x[1]))[:20]}
    linhas, fontes = [], {"csmarket": 0, "steam": 0}
    for nome, ts, nota in fotos:
        ph, fonte = series.get(nome), "csmarket"
        if not ph:
            ph, fonte = copias.get(nome), "steam"
        if not ph:
            continue
        ret = score_backtest.forward_return(ph, ts, horizonte_dias, tolerancia_dias=2.0)
        if ret is None:
            continue
        dia = _dia_br(ts)
        fontes[fonte] += 1
        linhas.append({"name": nome, "score": nota, "retorno_pct": ret, "dia": dia, "ts": ts,
                       "regua": _regua_da_foto(ts, dia, reserva, por_item, estavel),
                       "is_container": cases.is_container(nome),
                       "top20": nome in top_do_dia.get(dia, ())})
    out = {"horizonte_dias": horizonte_dias, "pares": len(linhas),
           "itens": len({r["name"] for r in linhas}),
           "dias": len({r["dia"] for r in linhas}),
           "notas_desde": inicio, "pesos_mudaram_em": PESOS_MUDARAM_EM,
           "moeda": _MOEDA, "fontes": fontes}
    if inicio:
        out["primeiro_resultado_ts"] = inicio + horizonte_dias * 86400
    if len(linhas) >= _PARA_FRENTE_MIN_PARES:
        sp = score_backtest.spearman([r["score"] for r in linhas],
                                     [r["retorno_pct"] for r in linhas])
        out["spearman"] = round(sp, 3) if sp is not None else None
        out["faixas"] = score_backtest.resumo_por_faixa(linhas)
    if not linhas:
        return out
    out["todos"] = _resumo(linhas)
    out["por_tipo"] = {
        "skins": _resumo([r for r in linhas if not r["is_container"]]),
        "caixas": _resumo([r for r in linhas if r["is_container"]])}
    dias_top = {r["dia"] for r in linhas}
    out["top20"] = {**_resumo([r for r in linhas if r["top20"]]),
                    "dias_com_top20_gravado": len(dias_top & set(top20)),
                    "dias_pela_foto_do_dia": len(dias_top - set(top20))}
    out["por_regua"] = {}
    for chave, de, ate in _REGUAS:
        recorte = [r for r in linhas if r["regua"] == chave]
        if recorte:
            out["por_regua"][chave] = {
                "de": de if de[0] != "0" else None, "ate": ate if ate[0] != "9" else None,
                **_resumo(recorte),
                "top20": _resumo([r for r in recorte if r["top20"]])}
    for chave in (_REGUA_RESERVA, _REGUA_POR_ITEM, _REGUA_ESTAVEL):
        recorte = [r for r in linhas if r["regua"] == chave]
        if recorte:
            out["por_regua"][chave] = {
                "dias": sorted({r["dia"] for r in recorte}), **_resumo(recorte),
                "top20": _resumo([r for r in recorte if r["top20"]])}
    # Split por item, a mesma semente dos fatores do replay: o que se
    # reporta numa decisão é a confirmação (plans/experimento-liquidez-fila.md).
    nomes = [{"name": n, "is_container": cases.is_container(n)}
             for n in sorted({r["name"] for r in linhas})]
    cal, conf = score_backtest.split_itens(nomes, seed=_FATORES_SEED)
    lados = {"calibracao": {i["name"] for i in cal}, "confirmacao": {i["name"] for i in conf}}
    out["split"] = {"seed": _FATORES_SEED, **{
        lado: {**_resumo([r for r in linhas if r["name"] in ns]),
               "top20": _resumo([r for r in linhas if r["name"] in ns and r["top20"]])}
        for lado, ns in lados.items()}}
    try:
        out["dia_a_dia"] = _dia_a_dia(linhas, inicio, horizonte_dias, fotos,
                                      top_do_dia, reserva, por_item, estavel)
    except Exception:  # medir não pode derrubar o backtest do dia
        _logger.exception("Medição dia a dia falhou")
    return out


def _dia_a_dia(linhas, inicio, horizonte, fotos, top_do_dia, reserva,
               por_item, estavel) -> dict:
    """Medição dentro de cada dia (27/12). Só para o admin."""
    from lodout.public_site import medicao_nota
    desde = time.strftime("%Y-%m-%d", time.gmtime((inicio or linhas[0]["ts"]) - 40 * 86400))
    out = medicao_nota.medir(linhas, medicao_nota.series_com_vendas(desde), horizonte)
    reguas = {}
    for _nome, ts, _nota in fotos:
        dia = _dia_br(ts)
        if dia not in reguas:
            reguas[dia] = _regua_da_foto(ts, dia, reserva, por_item, estavel)
    out["troca_top20"] = medicao_nota.troca_top(top_do_dia, reguas)
    return out


def rodar_se_preciso() -> bool:
    """Roda no máximo 1x por dia. True se rodou."""
    if time.time() - float(ler().get("ts") or 0) < INTERVALO_S:
        return False
    inicio = time.time()
    itens = montar_itens()
    if not itens:
        return False
    rel = score_backtest.relatorio(itens, fatores_seed=_FATORES_SEED)
    try:
        rel["para_frente"] = {str(h): teste_para_frente(itens, h)
                              for h in _PARA_FRENTE_HORIZONTES}
    except Exception:  # medir não pode derrubar o backtest do dia
        _logger.exception("Teste para a frente falhou")
    # O experimento das caixas saiu daqui (16/11): rodando dentro do worker,
    # ele não terminou em mais de 2 h e segurou a coleta e o Top 20 a tarde
    # toda (o backtest sem ele leva ~4 min). Só roda se ligado de propósito
    # (LODOUT_EXPERIMENTO_CAIXAS=1) -- melhor fora do worker.
    if _experimento_ligado():
        try:
            rel["experimento_caixas"] = experimento_caixas(itens)
        except Exception:  # medir não pode derrubar o backtest do dia
            _logger.exception("Experimento das caixas falhou")
    rel["ts"] = time.time()
    rel["duracao_s"] = round(time.time() - inicio, 1)
    _paths.atomic_write_text(_caminho(), json.dumps(rel, ensure_ascii=False))
    _logger.info("Backtest diário: %d itens em %.0fs", len(itens), rel["duracao_s"])
    return True


# ── Processo filho (12/12, corte 1 de memória do worker) ─────────────
# `montar_itens` abre o histórico inteiro de ~536 cópias de uma vez (~380
# MB medidos na VM de 945 MB). Dentro do worker, essa memória não voltava
# ao sistema depois do backtest e ia para o swap. Num processo filho que
# termina, ela volta inteira no fim. A conta é a mesma função
# (`rodar_se_preciso`), com o mesmo ambiente e o mesmo DATA_DIR. O prazo é
# só rede de segurança: na VM de 945 MB o backtest de 12/12 levou 5,2 h.
_TIMEOUT_FILHO_S = 10 * 3600


def segundos_ate_a_janela(agora: "float | None" = None) -> float:
    """0 dentro da `JANELA_BR`; senão, quanto falta para ela abrir."""
    dt = datetime.fromtimestamp(time.time() if agora is None else agora, tz=fmt.FUSO_BR)
    if JANELA_BR[0] <= dt.hour < JANELA_BR[1]:
        return 0.0
    abre = dt.replace(hour=JANELA_BR[0], minute=0, second=0, microsecond=0)
    if abre <= dt:
        abre += timedelta(days=1)
    return (abre - dt).total_seconds()


# ── Ritmo do cálculo (01/01/2027) ────────────────────────────────────
# A VM tem 1/8 de OCPU garantido (0,25 de um vCPU; documentação da Oracle,
# Always Free Resources, lida em 01/01). O backtest gastava 0,39 sem parar
# por 1h16, e a causa provável da lentidão da madrugada é a Oracle frear a
# máquina inteira, o site junto: `nice` e `cpu_shares` só valem na disputa DENTRO da VM. Com 0,17
# de um vCPU ele cabe na cota e sobra para as páginas: ~3 h em vez de 1h16,
# das 2h às 5h. A conta e o resultado não mudam, só as pausas.
CPU_FRACAO = 0.17
_FATIA_CPU_S = 0.1
# Depois disso ele termina sem pausas: não pode alcançar a coleta (12h20).
_PAUSA_MAX_S = 4 * 3600


def _cpu_fracao() -> float:
    """`LODOUT_BACKTEST_CPU` muda o ritmo; 0 (ou 1) desliga as pausas."""
    from lodout._ambiente import ambiente
    try:
        f = float(ambiente("BACKTEST_CPU") or CPU_FRACAO)
    except ValueError:
        return CPU_FRACAO
    return f if 0 < f < 1 else 0.0


def ligar_pausas(fracao: float):
    """A cada `_FATIA_CPU_S` de processador gasto, para o bastante para a
    média ficar em `fracao`. Vale para o processo inteiro (relógio de CPU do
    sistema), então só no processo filho. Devolve a função que desliga."""
    estado = {"cpu": time.process_time(), "pausado": 0.0}

    def armar(segundos: float) -> None:
        signal.setitimer(signal.ITIMER_PROF, segundos)

    def pausar(_sinal, _quadro) -> None:
        gasto = time.process_time() - estado["cpu"]
        pausa = gasto * (1 / fracao - 1)
        time.sleep(pausa)
        estado["pausado"] += pausa
        estado["cpu"] = time.process_time()
        if estado["pausado"] < _PAUSA_MAX_S:
            armar(_FATIA_CPU_S)

    signal.signal(signal.SIGPROF, pausar)
    armar(_FATIA_CPU_S)

    def desligar() -> None:
        # Ignorar, e não a ação padrão (que encerra o processo): ao fechar,
        # o Python devolve a ação padrão e um aviso atrasado o derrubava
        # depois de gravar o resultado (código -27, visto em 01/01).
        signal.signal(signal.SIGPROF, signal.SIG_IGN)
        armar(0)

    return desligar


def rodar_em_processo_filho() -> bool:
    """Roda `rodar_se_preciso` num processo à parte. True se o filho rodou
    e gravou um resultado novo."""
    antes = float(ler().get("ts") or 0)
    if time.time() - antes < INTERVALO_S:
        return False
    env = dict(os.environ)
    env["LODOUT_DATA_DIR"] = str(_paths.DATA_DIR)
    try:
        r = subprocess.run([sys.executable, "-m", "lodout.public_site.backtest_diario"],
                           env=env, timeout=_TIMEOUT_FILHO_S,
                           cwd=str(Path(__file__).resolve().parents[2]))
    except subprocess.TimeoutExpired:
        _logger.error("Backtest diário: processo filho passou de %d s", _TIMEOUT_FILHO_S)
        return False
    if r.returncode != 0:
        _logger.error("Backtest diário: processo filho saiu com %d", r.returncode)
        return False
    return float(ler().get("ts") or 0) > antes


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if hasattr(os, "nice"):
        os.nice(10)  # cede a vez ao resto do worker (26/12)
    desligar_pausas = ligar_pausas(_cpu_fracao()) if _cpu_fracao() else None
    try:
        rodar_se_preciso()
    finally:
        if desligar_pausas:
            desligar_pausas()
