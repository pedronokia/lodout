"""Worker do site público -- o ÚNICO processo que fala com a Steam.

Roda em loop, separado do servidor web: escaneia (respeitando o mesmo
`RATE_LIMIT_DELAY_S`/disjuntor de sempre), grava em `scan_store.json`/
`rankings.json`, dorme, repete. `server.py` só LÊ esses arquivos --
nenhum visitante do site dispara uma chamada à Steam (ver AGENTS.md e o
plano desta fase: 1000 visitantes não multiplicam o tráfego porque não
existe "scraping por visitante").

Uso: `python -m lodout.public_site.worker` (num processo "worker"
separado do "web" no provedor de hospedagem -- Fase 3).
"""
from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import signal
import sys
import time
from pathlib import Path

from lodout import (
    gamedata, ranking, recommendations, scan_engine, scan_store, scan_targets, signals,
    steam_api, steam_news,
)
from lodout import _paths, cotacoes, expansao_skinstrack, fonte_aberta, fonte_apiskins, fonte_csgotrader, fonte_csmarket, fonte_skinstrack, fonte_steamdata, nota_estavel, precos_lojas, tentativas

# Fontes de fora da Steam (que barra a VM desde 28/11): nenhuma consulta à
# Steam, ciclo diário, sem rodada rápida do Top 20.
_EXTERNAS = ("skinstrack", "csmarket")


def _fonte_externa() -> "str | None":
    if fonte_csmarket.ligado():
        return "csmarket"
    if fonte_skinstrack.ligado():
        return "skinstrack"
    return None
from lodout._paths import atomic_write_text, load_json_record
from lodout.public_site import (
    backtest_diario, catalogo, db_backup, inventario, itens_extras, notas_historico,
    prazo_worker, scan_progress, top_estavel,
    worker_alert,
)
from lodout._ambiente import ambiente

_PROGRESSO_RE = re.compile(r"^\[(\d+)/(\d+)\] (.+)$")

# `logging` em vez de `print(..., file=sys.stderr)` -- achado ao vivo em
# 2026-10-26: o print do except em main() só mostrava `str(e)`
# ("'<=' not supported..."), sem o traceback. Descobrir ONDE a exceção
# nascia exigiu reproduzir o bug manualmente numa sessão à parte --
# `exc_info=True` grava o traceback completo de graça, sem precisar
# disso da próxima vez.
logging.basicConfig(
    level=logging.INFO, stream=sys.stderr,
    format="%(asctime)s %(levelname)s %(message)s")
_logger = logging.getLogger("lodout.worker")

_INTERVALO_HORAS_DEFAULT = 6.0
_TOP_RANKING = 20

# Adesivos somam ~9700 itens entre as 4 categorias (torneio/autógrafo/
# comunidade/evento) -- um ciclo completo incluindo eles levaria ~22h por
# forca do RATE_LIMIT_DELAY_S (2 req/item x 4s x ~9900 itens). Sem eles, o
# ciclo cobre ~170 itens (armas/caixas/cápsulas) em ~23min, o que cabe num
# intervalo de poucas horas. Adesivos podem entrar numa varredura própria,
# mais espaçada, se um dia fizer sentido pro produto.
_CATEGORIAS_PESADAS = (
    "Adesivos de torneio", "Adesivos de autógrafo",
    "Adesivos da comunidade", "Adesivos de evento",
)


def categorias_padrao() -> "dict[str, list[str]]":
    """`scan_targets.SCAN_BY_CATEGORY` sem as categorias de adesivo."""
    return {k: v for k, v in scan_targets.SCAN_BY_CATEGORY.items()
            if k not in _CATEGORIAS_PESADAS}


# Dia do mês (Brasília) em que os itens que a fonte não traz são tentados.
_DIA_DA_TENTATIVA = 15


def _trocar_itens(categories: "dict[str, list[str]]",
                  agora: float) -> "dict[str, list[str]]":
    """Tira da coleta diária os itens que a fonte nunca trouxe e põe os que
    entram no lugar (01/01, `scan_targets`). Só com a fonte atual ligada. Com
    ela parada, item que ela nunca trouxe não teria como ser coletado e
    ficaria com preço velho: ele espera, com a nota parcial de sempre."""
    if not fonte_csmarket.ligado():
        return categories
    dia = time.gmtime(agora - 3 * 3600).tm_mday
    voltou = fonte_csmarket.itens_cobertos(agora)
    fora = (set() if dia == _DIA_DA_TENTATIVA
            else scan_targets.A_FONTE_NAO_TRAZ - voltou)
    # Listagem de semanas atrás não serve à reserva: só as dos últimos 7 dias.
    conhecidos = voltou if fonte_csmarket.fonte_parada() else None
    return {cat: [n for n in nomes if n not in fora]
            + [n for n in scan_targets.NO_LUGAR.get(cat, [])
               if n not in nomes and (conhecidos is None or n in conhecidos)]
            for cat, nomes in categories.items()}


# 01/01/2027, pedido do usuário: "se não tem no mercado, tem que parar de puxar".
# A fonte repete todo dia a última listagem de quem ficou sem anúncio: a Karambit
# Fade seguia com "1 anúncio" num dado de 22 dias. Vale a hora do dado.
_SEM_ANUNCIO_DADO_DIAS = 7.0
_DIA_DE_TENTAR = 6  # domingo (Brasília): quem voltou a ter anúncio volta sozinho
# Mais do que isto de uma vez é fonte parada, e não item sem anúncio.
_SEM_ANUNCIO_TETO = 0.1


def _sem_anuncio_ha_dias(nomes: "set[str]", agora: float) -> "set[str]":
    """Os `nomes` em que toda fonte respondeu com dado de mais de 7 dias, pelo que
    já está guardado (sem rede). Item que nenhuma trouxe só conta se também não
    estiver no catálogo: o recém-chegado à lista precisa da primeira tentativa."""
    if not (nomes and fonte_csmarket.ligado()):
        return set()
    if time.gmtime(agora - 3 * 3600).tm_wday == _DIA_DE_TENTAR:
        return set()
    guardadas = (fonte_csmarket._carregar_listagens(), fonte_steamdata.guardados())
    fora = set()
    for nome in nomes:
        # Idade que o dado tinha quando a fonte respondeu: listagem que só ficou
        # velha porque ninguém a pediu de novo não prova nada.
        idades = [float(d.get("busca_ts") or d["ts"]) - float(d["ts"])
                  for d in (g.get(nome) for g in guardadas)
                  if isinstance(d, dict) and isinstance(d.get("ts"), (int, float))]
        if (min(idades) > _SEM_ANUNCIO_DADO_DIAS * 86400 if idades
                else catalogo.item(nome) is None):
            fora.add(nome)
    if len(fora) > _SEM_ANUNCIO_TETO * len(nomes):
        _logger.warning("%d de %d itens sem dado há 7 dias: fonte parada, "
                        "ninguém sai da lista", len(fora), len(nomes))
        return set()
    return fora


# Ritmo adaptativo: multiplica a pausa entre itens quando o ciclo
# anterior levou 429, e volta devagar pro normal em ciclos limpos.
_RITMO_MAX = 2.0
_RITMO_SOBE = 1.25
_RITMO_DESCE = 0.9


def _ritmo_do_ciclo(historico: "list[dict]") -> float:
    """Ritmo deste ciclo a partir do último registrado. Sem dado de
    pausas (ciclo antigo), 1.0."""
    if not historico:
        return 1.0
    ultimo = historico[-1]
    pausas = ultimo.get("pausas_429")
    anterior = float(ultimo.get("ritmo") or 1.0)
    if not isinstance(pausas, int):
        return 1.0
    if pausas > 0:
        return round(min(_RITMO_MAX, anterior * _RITMO_SOBE), 2)
    return round(max(1.0, anterior * _RITMO_DESCE), 2)


# Item que fica `_SEM_ANUNCIO_CICLOS` ciclos seguidos sem preço, SEM ter
# levado bloqueio, provavelmente não tem anúncio no Market: passa a ser
# tentado só uma vez a cada `_SEM_ANUNCIO_ESPERA_H` horas. Volta ao
# normal na primeira vez que trouxer preço.
_SEM_ANUNCIO_CICLOS = 3
_SEM_ANUNCIO_ESPERA_H = 24.0
# Acima desta fração dos alvos sem preço no mesmo ciclo, é falha geral.
_SEM_ANUNCIO_FRACAO_MAX = 0.2


def _caminho_sem_anuncio() -> Path:
    return Path(_paths.DATA_DIR) / "scan_sem_anuncio.json"


def _carregar_sem_anuncio() -> "dict[str, dict]":
    dados = load_json_record(_caminho_sem_anuncio(), {})
    return dados if isinstance(dados, dict) else {}


def _tirar_itens_em_espera(categories: "dict[str, list[str]]",
                           registro: "dict[str, dict]",
                           agora: float) -> "tuple[dict[str, list[str]], list[str]]":
    """Categorias sem os itens em espera (sem anúncio, tentados há menos
    de `_SEM_ANUNCIO_ESPERA_H`). Devolve também os nomes que ficaram de
    fora."""
    limite = agora - _SEM_ANUNCIO_ESPERA_H * 3600
    fora: "list[str]" = []

    def _em_espera(nome: str) -> bool:
        r = registro.get(nome) or {}
        return (int(r.get("seguidas") or 0) >= _SEM_ANUNCIO_CICLOS
                and float(r.get("ultima") or 0) > limite)

    novas = {}
    for cat, nomes in categories.items():
        ficam = []
        for n in nomes:
            if _em_espera(n):
                fora.append(n)
            else:
                ficam.append(n)
        novas[cat] = ficam
    return novas, fora


def _atualizar_sem_anuncio(registro: "dict[str, dict]",
                           vieram: "set[str]", sem_preco: "list[str]",
                           agora: float) -> "dict[str, dict]":
    """Conta falhas seguidas sem bloqueio; zera quem trouxe preço. Item
    que falhou por 429 não mexe na contagem (não diz nada do item)."""
    novo = {k: v for k, v in registro.items() if k not in vieram}
    for nome in sem_preco:
        anterior = novo.get(nome) or {}
        novo[nome] = {"seguidas": int(anterior.get("seguidas") or 0) + 1,
                      "ultima": agora}
    return novo


def _ordenar_por_nota_anterior(
        categories: "dict[str, list[str]]") -> "dict[str, list[str]]":
    """Reordena os nomes de cada categoria pela nota do scan anterior
    (desc). Se o ciclo for interrompido pelo bloqueio da Steam (comum,
    ver as regras de rate limit e cooldown da Steam em AGENTS.md, os itens
    já conhecidos como mais relevantes
    ficam com dado fresco antes dos nunca vistos -- tratados como nota
    50 (nem primeiro, nem último), não penalizados por serem novos."""
    scan = scan_store.load_last_scan()
    notas = {r["name"]: r.get("score", 50) for r in scan["results"]} if scan else {}
    # Quem ficou sem preço novo no ciclo anterior (está no site com dado
    # velho) vai na frente -- é o dado mais atrasado do site.
    atrasados = {r["name"] for r in scan["results"]
                 if r.get("mantido_do_ciclo_anterior")} if scan else set()
    return {cat: sorted(nomes, key=lambda n: (n not in atrasados,
                                              -notas.get(n, 50)))
            for cat, nomes in categories.items()}


# Até quanto tempo um item que falhou no ciclo atual continua no site
# com o dado do ciclo anterior (marcado como tal). Depois disso some --
# preço de dois dias atrás já não é "o preço" de nada.
_MANTER_ANTERIOR_MAX_H = 48.0
# Com os preços pelo Skinstrack (30/11), item que essa fonte não traz
# (cápsulas de adesivo, algumas facas e luvas) não volta no ciclo seguinte:
# fica com o último preço da Steam, marcado, por até 30 dias, fora do Top 20
# e do histórico da nota (a régua era outra).
_MANTER_FORA_DA_FONTE_H = 30 * 24.0


def _manter_do_ciclo_anterior(novos: "list[dict]", anterior: "dict | None",
                              alvos: "set[str]",
                              agora: "float | None" = None,
                              fora_da_fonte: "bool | str" = False) -> "list[dict]":
    """Resultados do scan anterior pros itens-alvo que NÃO voltaram neste
    ciclo, marcados com `mantido_do_ciclo_anterior`. Sem isto, um item
    que falhou uma vez sumia do site por 6h e aparecia como "saiu do Top
    20" no ranking sem ter mudado nada."""
    if not anterior:
        return []
    agora = time.time() if agora is None else agora
    vieram = {r["name"] for r in novos}
    limite_normal = agora - _MANTER_ANTERIOR_MAX_H * 3600
    limite_fora = agora - _MANTER_FORA_DA_FONTE_H * 3600
    mantidos = []
    cobertos: "set[str] | None" = None
    for r in anterior.get("results") or []:
        nome = r.get("name")
        if nome in vieram or nome not in alvos:
            continue
        coletado = r.get("coletado_em") or anterior.get("ts") or 0
        # Só dado de outra fonte (régua antiga) vira "fora da fonte"; item
        # da fonte atual que faltou um dia segue a regra de sempre.
        # `fora_da_fonte` é o nome da fonte atual (True = "skinstrack").
        atual = "skinstrack" if fora_da_fonte is True else fora_da_fonte
        fora = bool(atual) and r.get("fonte") != atual
        if coletado < (limite_fora if fora else limite_normal):
            continue
        mantido = {**r, "coletado_em": coletado,
                   "mantido_do_ciclo_anterior": True}
        mantido.pop("fonte_atrasada", None)
        if fora:
            mantido["fora_da_fonte"] = True
            # 27/12: depois de uma coleta de reserva, o item vem com outra
            # `fonte` e caía aqui mesmo quando a fonte atual o cobre: não era
            # buscado de novo e a página falava em "última coleta na Steam".
            # Segue fora do Top 20 e do histórico (a régua é outra).
            if atual == "csmarket":
                if cobertos is None:
                    cobertos = fonte_csmarket.itens_cobertos(agora)
                if nome in cobertos:
                    mantido["fonte_atrasada"] = True
        mantidos.append(mantido)
    return mantidos


# Metadados fixos do item (não mudam entre coletas): imagem e raridade.
_METADADOS_FIXOS = ("icon", "name_color", "rarity_id")


def _completar_metadados_do_anterior(novos: "list[dict]",
                                     anterior: "dict | None") -> int:
    """Preenche, a partir do scan anterior, imagem e raridade que
    faltarem num resultado novo. Devolve quantos itens foram completados.

    Achado 2026-11-14: quando a listing page não vem (throttle leve), o
    preço sai do priceoverview, que não traz `icon`/`name_color`/
    `rarity_id` -- e o item aparecia no site sem imagem e sem a cor de
    raridade, mesmo já tendo os dois na coleta anterior. Não faz
    requisição nenhuma: só reaproveita o que já estava gravado."""
    if not anterior:
        return 0
    por_nome = {r.get("name"): r for r in anterior.get("results") or []}
    completados = 0
    for r in novos:
        velho = por_nome.get(r.get("name"))
        if not velho:
            continue
        mudou = False
        for campo in _METADADOS_FIXOS:
            if not r.get(campo) and velho.get(campo):
                r[campo] = velho[campo]
                mudou = True
        completados += mudou
    return completados


def _completar_metadados_do_catalogo(novos: "list[dict]") -> int:
    """Segundo recurso depois do ciclo anterior: item que segue sem
    imagem (ex.: entrou no scan agora e o preço veio do priceoverview)
    pega a imagem e a cor de raridade do catálogo do Mercado, que a
    varredura já gravou. Sem requisição nenhuma. Devolve quantos itens
    foram completados.

    Achado 2026-11-15: "AK-47 | Safari Mesh" apareceu no ranking sem
    foto -- era novo no scan, então não havia coleta anterior para
    herdar."""
    faltando = [r for r in novos if not r.get("icon")]
    if not faltando:
        return 0
    try:
        from lodout.public_site import catalogo, raridade
        meta = catalogo.metadados([r.get("name") for r in faltando])
    except Exception:
        _logger.warning("catálogo ilegível ao completar imagens", exc_info=True)
        return 0
    completados = 0
    for r in faltando:
        m = meta.get(r.get("name"))
        if not m or not m.get("icon"):
            continue
        r["icon"] = m["icon"]
        if not r.get("name_color") and not r.get("rarity_id"):
            cor = raridade.cor_da_raridade(m.get("raridade") or "")
            if cor:
                r["name_color"] = cor
        completados += 1
    return completados


# Eventos do gamedata que trazem um container novo pro jogo.
_EVENTOS_CONTAINER_NOVO = ("new_container", "xpshop_added")


def _com_containers_novos(
        categories: "dict[str, list[str]]") -> "dict[str, list[str]]":
    """Inclui no scan as caixas/cápsulas que `gamedata` viu aparecer nos
    arquivos do jogo, sem esperar alguém editar `scan_targets.py`. Só
    entra nome traduzido (o de mercado) e com sufixo reconhecível --
    nome interno cru (`crate_...`) não existe no Market."""
    try:
        eventos = gamedata.load_events_log()
    except Exception:
        _logger.warning("log de eventos do jogo ilegível", exc_info=True)
        return categories
    ja = {n for nomes in categories.values() for n in nomes}
    extra: "dict[str, list[str]]" = {}
    for ev in eventos:
        if not isinstance(ev, dict) or ev.get("type") not in _EVENTOS_CONTAINER_NOVO:
            continue
        interno = str(ev.get("internal") or "")
        nome = str(ev.get("name") or "")
        if not interno.startswith("crate_") or not nome or nome == interno:
            continue
        if nome.endswith(" Case"):
            cat = "Caixas"
        elif nome.endswith(" Capsule"):
            cat = "Cápsulas"
        else:
            continue
        if cat not in categories or nome in ja:
            continue
        ja.add(nome)
        extra.setdefault(cat, []).append(nome)
    if not extra:
        return categories
    _logger.info("Containers novos incluídos no scan: %s",
                 ", ".join(n for ns in extra.values() for n in ns))
    return {cat: list(nomes) + extra.get(cat, [])
            for cat, nomes in categories.items()}


# Checkpoint do ciclo em andamento (2026-11-13): antes, um reinício no
# meio do scan perdia o ciclo inteiro (o resultado só era gravado no
# fim) -- por isso o deploy do worker exigia escolher a hora. Agora o
# worker grava o que já coletou a cada `_CHECKPOINT_A_CADA` itens e, ao
# subir, retoma de onde parou se o checkpoint for recente.
_CHECKPOINT_A_CADA = 5
_CHECKPOINT_MAX_H = 3.0

# Pedido de parada (SIGTERM do `docker stop`/deploy): o laço do scan
# termina entre dois itens, com o checkpoint gravado.
_parar = False
_escaneando = False


def _ao_receber_sigterm(signum, frame) -> None:
    """Sinal de parada: não faz logging aqui (lock de logging pode dar
    deadlock dentro de handler de sinal). Fora de seção crítica/scan,
    encerra imediatamente; dentro, apenas marca `_parar`."""
    global _parar
    _parar = True
    if not _escaneando:
        raise SystemExit(0)


def _secao_critica():
    """Marca `_escaneando = True` durante gravações/backups/catálogo para
    que SIGTERM aguarde o fim da operação em vez de interromper no meio."""
    import contextlib

    @contextlib.contextmanager
    def _cm():
        global _escaneando
        anterior = _escaneando
        _escaneando = True
        try:
            yield
        finally:
            _escaneando = anterior

    return _cm()


def _caminho_checkpoint() -> Path:
    return Path(_paths.DATA_DIR) / "scan_parcial.json"


def _int_seguro(valor: object) -> int:
    try:
        return max(0, int(valor or 0))
    except (TypeError, ValueError):
        return 0


def _resumo_relatorio(relatorio: "dict | None") -> dict:
    """Metadados do ciclo que precisam sobreviver ao checkpoint.

    `sem_preco` fica de fora de propósito: um item sem preço na parte
    interrompida é repetido na retomada, então o resultado da parte atual
    é o que vale (26/11)."""
    relatorio = relatorio if isinstance(relatorio, dict) else {}
    return {
        "pausas_429": _int_seguro(relatorio.get("pausas_429")),
        "throttle_silencioso": _int_seguro(
            relatorio.get("throttle_silencioso")),
        "abortado": bool(relatorio.get("abortado")),
        "encerrou_por_429": bool(relatorio.get("encerrou_por_429")),
        "comparacao_fontes": (relatorio.get("comparacao_fontes")
                              if isinstance(relatorio.get("comparacao_fontes"),
                                            dict) else None),
    }


def _mesclar_relatorios(anterior: "dict | None",
                        atual: "dict | None") -> dict:
    """Soma os trechos do MESMO ciclo retomado do checkpoint."""
    antes = _resumo_relatorio(anterior)
    agora = _resumo_relatorio(atual)
    return {
        "pausas_429": antes["pausas_429"] + agora["pausas_429"],
        "throttle_silencioso": (antes["throttle_silencioso"]
                                + agora["throttle_silencioso"]),
        "abortado": antes["abortado"] or agora["abortado"],
        "encerrou_por_429": (antes["encerrou_por_429"]
                             or agora["encerrou_por_429"]),
        "comparacao_fontes": (agora["comparacao_fontes"]
                              or antes["comparacao_fontes"]),
        # Só a parte atual: itens sem preço antes do restart são repetidos.
        "sem_preco": list((atual or {}).get("sem_preco") or []),
    }


def _carregar_checkpoint(agora: float) -> "dict | None":
    """{"inicio", "results", "relatorio"} do ciclo interrompido, ou None
    se não há, está ilegível ou é velho demais pra ainda ser "este" ciclo."""
    try:
        dados = json.loads(_caminho_checkpoint().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(dados, dict):
        return None
    inicio = dados.get("inicio")
    results = dados.get("results")
    if (not isinstance(inicio, (int, float)) or not isinstance(results, list)
            or agora - inicio > _CHECKPOINT_MAX_H * 3600):
        return None
    results = [r for r in results
               if isinstance(r, dict) and "name" in r and "score" in r]
    return {"inicio": float(inicio), "results": results,
            "relatorio": _resumo_relatorio(dados.get("relatorio"))}


def _gravar_checkpoint(inicio: float, results: "list[dict]",
                       relatorio: "dict | None" = None) -> None:
    try:
        atomic_write_text(_caminho_checkpoint(), json.dumps(
            {"inicio": inicio, "results": results,
             "relatorio": _resumo_relatorio(relatorio)},
            ensure_ascii=False, default=str))
    except OSError:
        _logger.warning("não gravou o checkpoint do scan", exc_info=True)


def _apagar_checkpoint() -> None:
    try:
        _caminho_checkpoint().unlink()
    except FileNotFoundError:
        pass
    except OSError:
        _logger.warning("não apagou o checkpoint do scan", exc_info=True)


def _on_progress(msg: str) -> None:
    _logger.info(msg)
    m = _PROGRESSO_RE.match(msg)
    if not m:
        return
    try:
        scan_progress.registrar(int(m.group(1)), int(m.group(2)), m.group(3))
    except Exception:
        pass


def _verificar_arquivos_do_jogo() -> None:
    """Uma consulta por ciclo ao espelho dos arquivos do CS2 no GitHub
    (`gamedata.check_for_updates`) -- não fala com a Steam, então não
    entra na conta do rate limit. Se o items_game.txt mudou, grava os
    eventos e a data de saída do Armory em `retirements`, que a nota lê.
    Roda ANTES do scan pra caixa recém-aposentada já sair com o status
    novo neste mesmo ciclo. Falha aqui só vira aviso no log."""
    try:
        resultado = gamedata.check_for_updates()
    except Exception:
        _logger.warning("checagem dos arquivos do jogo falhou", exc_info=True)
        return
    if resultado.get("error"):
        _logger.warning("checagem dos arquivos do jogo: erro de %s",
                        resultado["error"])
    elif resultado.get("changed"):
        commit = resultado.get("commit") or {}
        _logger.info("Arquivos do jogo mudaram (%s, %s): %d evento(s)",
                     (commit.get("sha") or "")[:7], commit.get("date"),
                     len(resultado.get("events") or []))


def _segunda_fonte(ctx: "dict | None", ordem: "list[str]") -> "dict[str, dict]":
    """Preço e vendas do dia pela segunda fonte da reserva (29/12, LIGADA:
    `fonte_steamdata`). Só gasta consulta quando falta dado do dia para 10% ou
    mais dos alvos (a mesma régua da coleta completa): a falta de alguns itens raros é de todo dia."""
    if not (ordem and fonte_steamdata.ligado()
            and fonte_csmarket.reserva_por_item_ligada()):
        return {}
    if fonte_csmarket.do_dia(ctx, ordem) > scan_store.PARCIAL_FRACAO * len(ordem):
        return {}
    try:
        return fonte_steamdata.precos(ordem)
    except Exception:
        _logger.warning("segunda fonte da reserva falhou", exc_info=True)
        return {}


def _fonte_aberta(ctx: "dict | None", ordem: "list[str]") -> "dict[str, dict]":
    """Contagem de encomendas grátis (01/01/2027: `fonte_aberta`), na mesma
    condição da segunda fonte: só quando a principal não trouxe a coleta."""
    if not (ordem and fonte_aberta.ligado() and fonte_csmarket.reserva_por_item_ligada()):
        return {}
    if fonte_csmarket.do_dia(ctx, ordem) > scan_store.PARCIAL_FRACAO * len(ordem):
        return {}
    try:
        return fonte_aberta.contagens(ordem)
    except Exception:
        _logger.warning("fonte aberta falhou", exc_info=True)
        return {}


def _terceira_fonte(ordem: "list[str]") -> int:
    """Depois das outras (01/01/2027: `fonte_apiskins`): só os itens que ninguém
    trouxe no dia, e só se a coleta não fecharia completa. Devolve quantos completou."""
    if not (ordem and fonte_apiskins.ligado() and fonte_csmarket.reserva_por_item_ligada()):
        return 0
    agora = time.time()
    lst = fonte_csmarket._CONTEXTO.get("listagens") or {}
    faltam = [n for n in ordem if not fonte_csmarket.listagem_fresca(
        lst.get(n), agora, fonte_csmarket._RENOVA_H)]
    if len(ordem) - len(faltam) >= scan_store.PARCIAL_FRACAO * len(ordem):
        return 0
    try:
        achados = fonte_apiskins.precos(faltam, agora)
        return (fonte_csmarket.completar_com_reserva({}, faltam, agora, segunda=achados)
                if achados else 0)
    except Exception:
        _logger.warning("terceira fonte falhou", exc_info=True)
        return 0


def run_once(categories: "dict[str, list[str]] | None" = None) -> list[dict]:
    """Um ciclo: checa os arquivos do jogo, escaneia, grava scan_store +
    ranking. Devolve os resultados."""
    global _escaneando
    if categories is None:
        categories = _trocar_itens(categorias_padrao(), time.time())
        # Itens a mais com nota, escolhidos do catálogo (2026-11-16).
        try:
            ja = {n for ns in (*categories.values(), *scan_targets.NO_LUGAR.values())
                  for n in ns}
            for cat, nomes in itens_extras.alvos(ja).items():
                categories[cat] = list(categories.get(cat, [])) + nomes
        except Exception:
            _logger.warning("itens extras não entraram neste ciclo", exc_info=True)
    _verificar_arquivos_do_jogo()
    categories = _com_containers_novos(categories)
    agora = time.time()
    sem_anuncio = _carregar_sem_anuncio()
    categories, em_espera = _tirar_itens_em_espera(
        categories, sem_anuncio, agora)
    try:
        sumidos = _sem_anuncio_ha_dias(
            {n for nomes in categories.values() for n in nomes}, agora)
    except Exception:
        sumidos = set()
        _logger.warning("itens sem anúncio não conferidos", exc_info=True)
    if sumidos:
        categories = {cat: [n for n in nomes if n not in sumidos]
                      for cat, nomes in categories.items()}
        em_espera = em_espera + sorted(sumidos)
    if em_espera:
        _logger.info("Em espera (sem anúncio): %s",
                     ", ".join(em_espera))
    alvos = {n for nomes in categories.values() for n in nomes}
    anterior = scan_store.load_last_scan()
    historico_ciclos = scan_store.load_historico_ciclos()
    ritmo = _ritmo_do_ciclo(historico_ciclos)
    fonte, fator_preco = _fonte_do_ciclo(historico_ciclos)
    reserva = False
    por_item = 0
    do_dia = None
    if fonte == "pagina":
        _logger.info("Modo 1 requisição por item (fator de preço %s)",
                     fator_preco)
    if fonte == "skinstrack":
        # Preços pelo Skinstrack (30/11/2026): 1 chamada por dia, nenhuma
        # consulta à Steam. Sem dado recente, o ciclo não grava nada e o
        # site segue com a coleta anterior (nova tentativa em 1 h, 2 h, 4 h).
        ctx = fonte_skinstrack.preparar()
        if not ctx:
            _logger.warning("Skinstrack sem dado recente: ciclo não rodou")
            return []
        # Mesma chamada, mercado inteiro: preço do catálogo do dia (pedido
        # do usuário, 30/11) e, com 30 dias de histórico, nota para itens
        # que nunca tiveram cópia da Steam.
        try:
            fonte_skinstrack.atualizar_catalogo(ctx["itens"], ctx["ts"])
        except Exception:
            _logger.warning("catálogo não atualizado pelo Skinstrack", exc_info=True)
        _catalogo_csgotrader()
        try:
            ja = {n for nomes in categories.values() for n in nomes}
            for cat, nomes in fonte_skinstrack.alvos_com_historico(ja).items():
                categories[cat] = list(categories.get(cat, [])) + nomes
                alvos.update(nomes)
        except Exception:
            _logger.warning("itens novos do Skinstrack não entraram", exc_info=True)
    if fonte == "csmarket":
        # CSMarketAPI (01/12): livro, volume e histórico por item, 1 crédito
        # cada. O Skinstrack, se tem chave, segue no preço do catálogo inteiro.
        ctx_sk = None
        if fonte_skinstrack._chave():
            try:
                ctx_sk = fonte_skinstrack.preparar()
                tentativas.registrar("catalogo", bool(ctx_sk),
                                     itens=len((ctx_sk or {}).get("itens") or {}))
                if ctx_sk:
                    fonte_skinstrack.atualizar_catalogo(ctx_sk["itens"], ctx_sk["ts"])
            except Exception:
                ctx_sk = None
                _logger.warning("catálogo pelo Skinstrack falhou", exc_info=True)
                tentativas.registrar("catalogo", False, motivo="exceção")
        _cotacoes()
        _catalogo_csgotrader()
        ordem = [n for nomes in _ordenar_por_nota_anterior(categories).values()
                 for n in nomes]
        prioridade = _prioridade_do_scan_anterior()
        ordem.sort(key=lambda n: prioridade.get(n, 0.0))
        ctx_cm = fonte_csmarket.preparar(ordem)
        do_dia = fonte_csmarket.do_dia(ctx_cm, ordem)
        # Reserva por item (24/12): ligada em produção em 25/12, com o ok do
        # usuário. Muda a nota dos itens sem listagem fresca.
        segunda = _segunda_fonte(ctx_cm, ordem)
        abertas = _fonte_aberta(ctx_cm, ordem)
        if ((ctx_sk or segunda or abertas or fonte_apiskins.ligado())
                and fonte_csmarket.reserva_por_item_ligada()):
            try:
                por_item = fonte_csmarket.completar_com_reserva(
                    ctx_sk or {}, ordem, segunda=segunda, abertas=abertas)
                por_item += _terceira_fonte(ordem)
                if por_item:
                    ctx_cm = dict(fonte_csmarket._CONTEXTO)
                if por_item and fonte_steamdata.principal():
                    # Tudo o que a nota usa: coleta de verdade, não reserva. O
                    # preço do catálogo não vai para o livro: é outra medida.
                    inteiros = fonte_csmarket.inteiros(ctx_cm, ordem)
                    fonte_csmarket.gravar_livro_do_dia({
                        n: l for n, l in inteiros.items() if l["origem"] == "segunda"})
                    do_dia += len(inteiros)
                    por_item -= len(inteiros)
            except Exception:
                _logger.warning("reserva por item falhou", exc_info=True)
        uteis = fonte_csmarket.uteis_no_ciclo(ctx_cm, ordem)
        if ordem and uteis < fonte_csmarket.RESERVA_FRACAO_MIN * len(ordem):
            mais_novo = fonte_csmarket.dado_mais_novo(ctx_cm)
            if ctx_sk:
                # Reserva (08/12 + Wave 54): a fonte principal parou; o preço do
                # dia sai do Skinstrack e os itens fora dele (ex.: 100 cápsulas)
                # são complementados pelo CSGOTrader (100% grátis, sem inventar fila).
                extras_ct = 0
                try:
                    precos_ct = fonte_csgotrader.precos_recentes()
                    if precos_ct:
                        extras_ct = fonte_skinstrack.complementar_com_precos(precos_ct, ordem)
                except Exception:
                    _logger.warning("Complemento CSGOTrader na reserva falhou", exc_info=True)
                _logger.warning(
                    "CSMarketAPI com preço para %d de %d itens (dado mais novo: "
                    "%s): ciclo pela reserva (Skinstrack + %d itens via CSGOTrader)",
                    uteis, len(ordem),
                    time.strftime("%d/%m %H:%M UTC", time.gmtime(mais_novo))
                    if mais_novo else "nenhum",
                    extras_ct)
                fonte, reserva = "skinstrack", True
            else:
                ctx_ct = None
                try:
                    precos_ct = fonte_csgotrader.precos_recentes()
                    if precos_ct:
                        ctx_ct = fonte_skinstrack.preparar_so_csgotrader(precos_ct, ordem)
                except Exception:
                    _logger.warning("Reserva de 2o nível (CSGOTrader) falhou", exc_info=True)
                if ctx_ct:
                    _logger.warning(
                        "CSMarketAPI e Skinstrack indisponíveis: ciclo pela reserva "
                        "CSGOTrader (%d itens)", len(ctx_ct.get("itens") or {}))
                    fonte, reserva = "skinstrack", True
                elif not ctx_cm:
                    _logger.warning("CSMarketAPI sem dado recente: ciclo não rodou")
                    return []
        _precos_lojas(ordem)
    if ritmo > 1.0:
        _logger.info("Ciclo anterior levou 429: ritmo %.2fx", ritmo)
    inicio = time.time()
    checkpoint = _carregar_checkpoint(inicio)
    ja_coletados: "list[dict]" = list(checkpoint["results"]) if checkpoint else []
    inicio_ciclo = checkpoint["inicio"] if checkpoint else inicio
    relatorio_anterior = checkpoint["relatorio"] if checkpoint else {}
    if ja_coletados:
        _logger.info("Retomando ciclo interrompido: %d itens já coletados",
                     len(ja_coletados))
    acumulados = list(ja_coletados)

    falhas: "list[str]" = []
    relatorio: dict = {}

    def _on_resultado(r: dict) -> None:
        acumulados.append(r)
        if len(acumulados) % _CHECKPOINT_A_CADA == 0:
            _gravar_checkpoint(
                inicio_ciclo, acumulados,
                _mesclar_relatorios(relatorio_anterior, relatorio))
    # Quem tinha histórico no ciclo anterior: página sem histórico agora,
    # em sequência, é suspeita de throttle silencioso (scan_engine).
    tinham_historico = None if fonte in _EXTERNAS else {
        r["name"] for r in (anterior or {}).get("results") or []
        if ((r.get("data_quality") or {}).get("n") or 0) > 0}
    steam_api.limpar_cache_paginas()
    _escaneando = True
    try:
        novos = scan_engine.run_full_scan(
            _ordenar_por_nota_anterior(categories), on_progress=_on_progress,
            falhas=falhas, ritmo=ritmo, relatorio=relatorio,
            tinham_historico=tinham_historico,
            pular={r["name"] for r in ja_coletados},
            on_resultado=_on_resultado,
            prioridade=_prioridade_do_scan_anterior() or None,
            fonte=fonte, fator_preco=fator_preco,
            cancelled=lambda: _parar)
    finally:
        _escaneando = False
    relatorio = _mesclar_relatorios(relatorio_anterior, relatorio)
    if _parar:
        # Parada pedida no meio: só grava checkpoint se já coletou algo
        # (evita checkpoint vazio forçando scan imediato no próximo start).
        if acumulados:
            _gravar_checkpoint(inicio_ciclo, acumulados, relatorio)
            _logger.info("Scan interrompido com %d itens no checkpoint",
                         len(acumulados))
        else:
            _logger.info("Scan interrompido antes do primeiro item; sem checkpoint")
        return []
    novos = ja_coletados + novos
    if relatorio.get("throttle_silencioso"):
        _logger.warning("Throttle silencioso detectado %d vez(es)",
                        relatorio["throttle_silencioso"])
    sem_preco = relatorio.get("sem_preco") or []
    if fonte in _EXTERNAS:
        # Item fora da lista do Skinstrack não é "sem anúncio" na Steam:
        # fica com o dado anterior, sem entrar em espera.
        sem_preco = []
    # Falha em massa (rede da VM fora, Steam mudou a página) não é "item
    # sem anúncio": só conta quando o ciclo trouxe preço pra maioria.
    # Sem esta trava, 3 ciclos sem rede punham o site inteiro em espera.
    if sem_preco and (not novos
                      or len(sem_preco) > _SEM_ANUNCIO_FRACAO_MAX * len(alvos)):
        _logger.warning("%d itens sem preço sem bloqueio: falha geral, "
                        "contagem de sem-anúncio não mexida", len(sem_preco))
        sem_preco = []
    with _secao_critica():
        try:
            atomic_write_text(_caminho_sem_anuncio(), json.dumps(
                _atualizar_sem_anuncio(
                    sem_anuncio, {r["name"] for r in novos}, sem_preco,
                    time.time()),
                ensure_ascii=False))
        except OSError:
            _logger.warning("não gravou scan_sem_anuncio.json", exc_info=True)
        if relatorio.get("comparacao_fontes"):
            _logger.info("Listing page vs priceoverview: %s",
                         relatorio["comparacao_fontes"])
        # Ciclo sem NENHUM item novo (Steam bloqueando tudo) não regrava
        # nada: o scan anterior continua valendo inteiro, como antes.
        mantidos = (_manter_do_ciclo_anterior(
            novos, anterior, alvos,
            fora_da_fonte=fonte if fonte in _EXTERNAS else False)
                    if novos else [])
        completados = _completar_metadados_do_anterior(novos, anterior)
        if completados:
            _logger.info("Imagem/raridade herdadas do ciclo anterior: %d itens",
                         completados)
        do_catalogo = _completar_metadados_do_catalogo(novos)
        if do_catalogo:
            _logger.info("Imagem/raridade vindas do catálogo: %d itens", do_catalogo)
        if falhas:
            _logger.info("Sem resultado neste ciclo (%d): %s", len(falhas),
                         ", ".join(falhas[:30]))
        resultados_base = novos + mantidos
        extras_expansao: list[dict] = []
        if novos:
            try:
                ja_res = {r["name"] for r in resultados_base if r.get("name")}
                extras_expansao = expansao_skinstrack.avaliar_expansao(ja_res)
            except Exception:
                _logger.warning("Expansão Skinstrack falhou", exc_info=True)
        resultados = resultados_base + extras_expansao
        if novos:
            scan_store.save_last_scan("Todas as categorias", resultados)
            # Ordena ANTES de cortar: `resultados` vem na ordem do scan
            # (categoria por categoria), então `[:20]` direto pegava os 20
            # primeiros escaneados, não as 20 maiores notas. Desempate pela
            # nota bruta (antes do clamp em 100) também aqui -- sem isso,
            # o corte em 20 podia excluir por acaso um item com nota bruta
            # maior que um dos 20 escolhidos, só por ordem de chegada.
            # Skinstrack: nota com régua de hoje só entre itens da mesma
            # fonte; o preço guardado da Steam não entra no Top 20.
            na_disputa = ([r for r in resultados if not r.get("fora_da_fonte")]
                          if fonte in _EXTERNAS else resultados)
            ordenados = sorted(
                na_disputa, key=lambda r: (
                    -r.get("score", 0), -signals.raw_score(r.get("breakdown"))))
            # Top 20 só com itens de nota completa (11/12), igual à home:
            # sem isso "O que mudou no Top 20" e a rodada rápida (que
            # renova exatamente estes nomes) seguiam os itens da expansão.
            # `ordenados` continua inteiro para o histórico das notas.
            pela_media = top_estavel.ordenar(ordenados, ordenados, time.time())
            if pela_media is None:
                ranking.save_snapshot(recommendations.completos_primeiro(
                    ordenados)[:_TOP_RANKING])
            else:
                ranking.save_snapshot(recommendations.completos_primeiro(
                    pela_media)[:_TOP_RANKING], manter_ordem=True)
            # Nota de TODOS os itens, para o gráfico da nota (até 1 ano) e o
            # Ranking de 90 dias / 1 ano (notas_historico.py, pedido 17/11).
            ts_foto = time.time()
            if reserva:
                try:
                    fonte_csmarket.registrar_reserva(ts_foto)
                except OSError:
                    _logger.warning("hora da reserva não gravada", exc_info=True)
            elif por_item >= fonte_csmarket.POR_ITEM_REGUA_MIN * max(1, len(alvos)):
                try:
                    fonte_csmarket.registrar_reserva(ts_foto, por_item=True)
                except OSError:
                    _logger.warning("hora da reserva por item não gravada", exc_info=True)
            elif fonte == "csmarket" and (
                    nota_estavel.ligada() or fonte_csmarket.historico_frequente()):
                try:
                    fonte_csmarket.registrar_nota_estavel(ts_foto)
                except OSError:
                    _logger.warning("hora da nota estável não gravada", exc_info=True)
            notas_historico.gravar_snapshot({"ts": ts_foto, "items": [
                {"name": r["name"], "score": int(r.get("score") or 0), "position": i + 1}
                for i, r in enumerate(ordenados) if r.get("name")]})
            try:
                from lodout.public_site import oportunidades_alerta
                oportunidades_alerta.verificar_e_enviar(resultados_base)
            except Exception:
                _logger.exception("Falha silenciosa ao processar alerta de oportunidades Discord")
            # Wave 19 (05/12): alerta pessoal dos favoritos no Discord de
            # quem cadastrou, sem precisar abrir o site.
            try:
                from lodout.public_site import alertas_favoritos
                _logger.info("Alertas dos favoritos: %s",
                             alertas_favoritos.verificar_e_enviar(
                                 resultados, reserva=reserva))
            except Exception:
                _logger.exception("Falha ao avaliar os alertas dos favoritos")
        _apagar_checkpoint()
        # Termômetro da extração de miniatura (sem requisição extra): se o
        # número ficar igual ao total, o HTML da Steam mudou de formato.
        _logger.info("Itens sem miniatura: %d de %d",
                     sum(1 for r in novos if not r.get("icon")),
                     len(novos))
        duracao_min = (time.time() - inicio) / 60
        scan_store.registrar_ciclo(
            len(novos), duracao_min, alvos=len(alvos),
            mantidos=len(mantidos), falhas=falhas,
            extras={
                "ritmo": ritmo,
                "pausas_429": relatorio.get("pausas_429", 0),
                "throttle_silencioso": relatorio.get("throttle_silencioso", 0),
                "abortado": bool(relatorio.get("abortado")),
                "encerrou_por_429": bool(relatorio.get("encerrou_por_429")),
                "fonte": fonte,
                "reserva": reserva,
                "do_dia": do_dia,
                "completados_por_item": 0 if reserva else por_item,
                "em_espera": em_espera,
                "comparacao_fontes": relatorio.get("comparacao_fontes"),
            })
        try:
            fonte_csmarket.registrar_completados(scan_store.load_historico_ciclos())
        except OSError:
            _logger.warning("itens completados pela reserva não gravados", exc_info=True)
        _logger.info("Ciclo concluído: %d itens novos (+%d mantidos do ciclo "
                     "anterior) em %.1fmin", len(novos), len(mantidos),
                     duracao_min)
        if _parar:
            return resultados
        # Anúncios oficiais do CS2 -- DEPOIS do scan pra nunca atrasar a
        # coleta de preço; 1 requisição a cada ~6h no máximo e família própria
        # no disjuntor (ver steam_news.py).
        try:
            _logger.info("Notícias oficiais: %s", steam_news.atualizar_noticias())
        except Exception:
            _logger.warning("busca de notícias falhou", exc_info=True)
        # Backup do banco de contas/portfolio pessoal -- auto-limitado a 1x/
        # ~20h por `fazer_backup_se_necessario`, então chamar a cada ciclo
        # (mesmo de 6 em 6h) não produz backup demais.
        try:
            db_backup.fazer_backup_se_necessario()
        except Exception:
            _logger.warning("backup do banco falhou", exc_info=True)
        # Backup do histórico de notas (notas_historico.sqlite3, até 400 dias --
        # impossível reconstruir a partir da Steam se corromper).
        try:
            db_backup.fazer_backup_notas_se_necessario()
        except Exception:
            _logger.warning("backup do histórico de notas falhou", exc_info=True)
        # O livro de encomendas e os históricos diários (01/01/2027).
        try:
            db_backup.fazer_backup_coleta_se_necessario()
        except Exception:
            _logger.warning("backup dos dados da coleta falhou", exc_info=True)
        # Backup dos JSON globais do dashboard (scan_store/ranking) -- achado
        # da 2a rodada (2026-10-25): só o SQLite tinha backup até aqui.
        try:
            db_backup.fazer_backup_json_se_necessario()
        except Exception:
            _logger.warning("backup dos JSON falhou", exc_info=True)
        # Limpeza do cache de ícones (remove versões antigas .v3 já substituídas
        # e aplica teto de arquivos pra evitar crescimento ilimitado no volume).
        try:
            from lodout.public_site import icon_cache
            removidos = icon_cache.limpar_antigos()
            if removidos:
                _logger.info("Limpeza de icon_cache: %d arquivos removidos", removidos)
        except Exception:
            _logger.warning("limpeza do cache de ícones falhou", exc_info=True)
        # Manutenção leve pós-ciclo: checkpoint WAL passivo nos SQLites e
        # remoção de .tmp órfãos de crashes antigos em DATA_DIR.
        try:
            _manutencao_pos_ciclo()
        except Exception:
            _logger.warning("manutenção pós-ciclo falhou", exc_info=True)
    # Alerta Discord do dono se o worker ficar horas sem trazer item
    # nenhum (ver worker_alert.py) -- sem webhook configurado, é no-op.
    try:
        worker_alert.verificar_e_alertar(scan_store.load_historico_ciclos())
    except Exception:
        _logger.warning("alerta de atraso falhou", exc_info=True)
    # Alerta Discord do dono se o ciclo voltou com cobertura baixa ou
    # viu throttle silencioso -- mesmo webhook, dedup próprio de 24 h.
    try:
        worker_alert.verificar_qualidade_e_alertar(
            scan_store.load_historico_ciclos())
    except Exception:
        _logger.warning("alerta de qualidade do scan falhou", exc_info=True)
    # Alerta Discord do dono se o disco da VM estiver ficando cheio --
    # mesmo webhook/env var do alerta acima, checagem independente.
    try:
        worker_alert.verificar_disco_e_alertar()
    except Exception:
        _logger.warning("alerta de disco falhou", exc_info=True)
    # Alerta Discord do dono se algum grupo de backup parou de renovar
    # -- mesmo webhook, dedup próprio de 24h (worker_alert.py).
    try:
        worker_alert.verificar_backup_e_alertar()
    except Exception:
        _logger.warning("alerta de backup falhou", exc_info=True)
    # Alerta Discord do dono se o catálogo amplo parou de completar uma
    # volta -- mesmo webhook, dedup próprio de 24h (worker_alert.py).
    try:
        worker_alert.verificar_catalogo_e_alertar()
    except Exception:
        _logger.warning("alerta de catálogo falhou", exc_info=True)
    return resultados


def espera_ate_proximo_ciclo(intervalo_horas: float,
                             now: "float | None" = None) -> float:
    """Segundos até o próximo ciclo, contados do fim do último ciclo
    registrado (`scan_store.registrar_ciclo`). 0 sem histórico ou quando o
    ciclo já está atrasado.

    Existe para reiniciar o worker não custar um scan: antes, `main()`
    escaneava assim que subia, então todo deploy de código do worker
    dependia de decidir à mão quando pagar ~28 min de requisições à Steam
    fora da cadência (2026-10-29)."""
    historico = scan_store.load_historico_ciclos()
    if not historico:
        return 0.0
    ultimo = max(float(c["ts"]) for c in historico)
    agora = time.time() if now is None else now
    return max(0.0, ultimo + intervalo_horas * 3600 - agora)


# Ciclo que não trouxe NENHUM item (Steam em manutenção, rede da VM fora,
# bloqueio longo): em vez de deixar o site 6 h a mais com dado velho, tenta
# de novo em 1 h, depois 2 h, 4 h... nunca mais rápido que isso e nunca
# depois do intervalo normal. Cada tentativa custa poucas requisições
# (o ciclo aborta cedo se a Steam segue fora -- ver scan_engine).
_RETENTATIVA_VAZIO_H = (1.0, 2.0, 4.0)


def _cotacoes() -> None:
    """07/12: dólar e euro do Banco Central para a troca de moeda do site
    (no máximo 1 consulta a cada 12 h; nada com a Steam). Falha aqui nunca
    derruba o ciclo: a página segue com a cotação anterior ou em reais."""
    try:
        cotacoes.atualizar()
    except Exception:
        _logger.warning("cotações não atualizadas", exc_info=True)


def _catalogo_csgotrader() -> None:
    """Wave 18 (05/12): depois do Skinstrack, o CSGOTrader dá preço ao item
    do catálogo que ficou parado (no máximo 1 download a cada 20 h; nada
    com a Steam). Falha aqui nunca derruba o ciclo."""
    try:
        fonte_csgotrader.atualizar_catalogo()
    except Exception:
        _logger.warning("catálogo pelo CSGOTrader falhou", exc_info=True)
    try:
        from lodout import notas_catalogo
        notas_catalogo.atualizar_notas_catalogo(baixar_csgotrader=False)
    except Exception:
        _logger.warning("notas do catálogo amplo falharam", exc_info=True)


def _precos_lojas(ordem: "list[str]") -> None:
    """07/12: preço das lojas parceiras na página do item, DEPOIS da coleta
    da nota e só com a sobra de créditos (`precos_lojas.orcamento`). Falha
    aqui nunca derruba o ciclo."""
    try:
        precos_lojas.atualizar_pelos_arquivos()
        precos_lojas.atualizar_pricempire()
        precos_lojas.atualizar_pela_api(ordem)
    except Exception:
        _logger.warning("preço das lojas falhou", exc_info=True)


def _precos_lojas_ao_subir() -> None:
    """Ao subir, o preço das lojas usa os itens da última coleta (pela nota,
    do maior para o menor): sem isto, o deploy que liga isto só mostraria
    preço depois da próxima coleta diária. Mesma verba e mesma renovação de
    20 h, então reiniciar de novo não gasta crédito em dobro."""
    if not (precos_lojas.ligado() and fonte_csmarket.ligado()):
        return
    scan = scan_store.load_last_scan() or {}
    nomes = [r["name"] for r in sorted(
        (r for r in scan.get("results") or [] if r.get("name")),
        key=lambda r: -(r.get("score") or 0))]
    _precos_lojas(nomes)


def _skinstrack_ao_subir() -> None:
    """Com o Skinstrack, ao subir: grava o histórico e o preço do catálogo
    do último download guardado, se ainda não foram (nenhuma chamada nova).
    Sem isto, um deploy que muda essa parte só valeria no ciclo seguinte,
    até 24 h depois."""
    if not (fonte_skinstrack.ligado()
            or (fonte_csmarket.ligado() and fonte_skinstrack._chave())):
        return
    try:
        ctx = fonte_skinstrack.preparar(baixar_se_preciso=False)
        if ctx:
            fonte_skinstrack.atualizar_catalogo(ctx["itens"], ctx["ts"])
    except Exception:
        _logger.warning("Skinstrack ao subir: histórico/catálogo não gravados",
                        exc_info=True)


def _scan_velho_com_skinstrack(intervalo_horas: float,
                               now: "float | None" = None) -> bool:
    """Ao ligar o Skinstrack (30/11), o histórico de ciclos tem tentativas
    recentes que a Steam barrou: sem isto, o primeiro ciclo esperaria o
    intervalo inteiro contado da última tentativa, com o site parado.
    Vale também ao trocar para o CSMarketAPI (01/12)."""
    if not _fonte_externa():
        return False
    scan = scan_store.load_last_scan()
    agora = time.time() if now is None else now
    return not scan or agora - float(scan.get("ts") or 0) > intervalo_horas * 3600


def _espera_apos_ciclo(intervalo_horas: float, vazios_seguidos: int,
                       por_429: bool = False) -> float:
    """Segundos até o próximo ciclo depois de um ciclo terminar.

    Quando o ciclo terminou vazio por bloqueio 429 da Steam, aguarda o
    intervalo cheio (ex. 6 h) para o IP esfriar em vez de tentar de novo em
    1 h e perpetuar a cadeia de bloqueios."""
    if vazios_seguidos <= 0:
        return intervalo_horas * 3600
    if por_429:
        _logger.info(
            "Ciclo sem nenhum item por bloqueio 429 (%d seguido(s)): "
            "aguardando intervalo cheio de %.1f h",
            vazios_seguidos, intervalo_horas,
        )
        return intervalo_horas * 3600
    idx = min(vazios_seguidos, len(_RETENTATIVA_VAZIO_H)) - 1
    horas = min(intervalo_horas, _RETENTATIVA_VAZIO_H[idx])
    _logger.info("Ciclo sem nenhum item (%d seguido(s)): nova tentativa "
                 "em %.1f h", vazios_seguidos, horas)
    return horas * 3600


# Modo de 1 requisição por item (scan_engine `fonte="pagina"`): só com
# LODOUT_SCAN_FONTE=pagina E uma medição recente do modo sombra que
# mostre a listing page batendo com o priceoverview. A razão medida vira
# o fator de conversão do preço do book.
_FONTE_PAGINA_MIN_ITENS = 50
_FONTE_PAGINA_MIN_CONCORDA = 95.0
_FONTE_PAGINA_MIN_MEDIANA = 90.0
_FONTE_PAGINA_MIN_VOLUME = 85.0
_FONTE_PAGINA_MAX_DIF_NOTA = 0.5


def _nota_pagina_ok(comp: dict) -> "bool | None":
    """Valida a comparação direta de nota (`nota_com_pagina`), ou None se ausente."""
    nota = comp.get("nota_com_pagina")
    if not isinstance(nota, dict):
        return None
    itens = nota.get("itens") or 0
    if isinstance(itens, bool) or itens < _FONTE_PAGINA_MIN_ITENS:
        return False
    dif_media = nota.get("diferenca_media")
    if (isinstance(dif_media, bool)
            or not isinstance(dif_media, (int, float))
            or dif_media > _FONTE_PAGINA_MAX_DIF_NOTA):
        return False
    mais_de_5 = nota.get("mais_de_5_pontos")
    if (isinstance(mais_de_5, bool)
            or not isinstance(mais_de_5, (int, float))
            or mais_de_5 > 0):
        return False
    return True


def _fonte_do_ciclo(historico: "list[dict]") -> "tuple[str, float | None]":
    """("pagina", fator) se ligado e validado; senão ("ambas", None).

    Usa o ciclo mais recente que TEM comparação (no modo página quase
    não há priceoverview pra comparar). Quando o histórico de ciclos não
    tiver mais nenhuma comparação boa, um ciclo volta ao modo completo e
    mede de novo -- o modo se revalida sozinho."""
    externa = _fonte_externa()
    if externa:
        return externa, None
    if str(ambiente("SCAN_FONTE", "ambas")).strip().lower() != "pagina":
        return "ambas", None
    for c in reversed(historico):
        comp = c.get("comparacao_fontes")
        if not isinstance(comp, dict):
            continue
        n = comp.get("itens_preco") or 0
        if n < _FONTE_PAGINA_MIN_ITENS:
            continue
        razao = comp.get("razao_preco")
        concorda = comp.get("preco_concorda_pct") or 0
        mediana_ok = (comp.get("mediana_concorda_pct") or 0) >= _FONTE_PAGINA_MIN_MEDIANA
        volume_ok = (comp.get("volume_concorda_pct") or 0) >= _FONTE_PAGINA_MIN_VOLUME
        nota_ok = _nota_pagina_ok(comp)
        # Desde 22/11 a mediana saiu da nota (`signals._MEDIANA_PESO == 0`):
        # quando há medição direta da nota final (`nota_com_pagina`), ela
        # valida o impacto real (e barra divergência mesmo se a mediana passar).
        # Se a mediana voltar a pesar na nota, volta a exigir `mediana_ok`.
        if signals._MEDIANA_PESO:
            qualidade_ok = mediana_ok and (nota_ok is not False)
        elif nota_ok is not None:
            qualidade_ok = nota_ok
        else:
            qualidade_ok = mediana_ok
        if isinstance(razao, (int, float)) and razao > 0 \
                and concorda >= _FONTE_PAGINA_MIN_CONCORDA \
                and qualidade_ok and volume_ok:
            return "pagina", float(razao)
        return "ambas", None  # medição mais recente reprovou
    return "ambas", None


def _prioridade_do_scan_anterior() -> "dict[str, float]":
    """Chave de ordem global do próximo ciclo (menor primeiro): quem está
    no site com dado do ciclo anterior vem antes de tudo; depois, maior
    nota primeiro. Nome nunca visto fica no meio (nota 50)."""
    scan = scan_store.load_last_scan()
    if not scan:
        return {}
    out = {}
    for r in scan["results"]:
        nota = float(r.get("score") or 0)
        out[r["name"]] = (-1000.0 if r.get("mantido_do_ciclo_anterior")
                          else 0.0) - nota
    return out


# ── Rodada rápida do Top 20 (2026-11-13) ─────────────────────────────
# Entre duas coletas completas, a cada `LODOUT_TOP_RAPIDO_HORAS` (padrão
# 2 h; 0 desliga) o worker atualiza só os 20 itens do ranking atual: são
# os mais vistos do site, e assim o preço deles nunca passa de ~2 h.
# ~40 requisições por rodada (+~22% no total com ciclo de 6 h), no mesmo
# ritmo/disjuntor da coleta completa. O ranking em si só é recalculado na
# coleta completa -- 20 itens frescos contra 165 de horas atrás não
# formam um Top 20 justo.
_TOP_RAPIDO_HORAS_DEFAULT = 2.0
# Com o CSMarketAPI (01/12) a rodada rápida volta: 6 h custam ~2.400
# créditos/mês (20 itens × 4 rodadas × 30 dias) dentro do plano grátis.
_TOP_RAPIDO_HORAS_CSMARKET = 6.0
# Janela de reutilização da listagem na rodada rápida: menor que o passo de
# 6 h, para cada rodada trazer preço novo em vez de repetir a do ciclo.
_TOP_CSMARKET_RENOVA_H = 5.0
# Não começa rodada rápida se a coleta completa estiver a menos disto.
_TOP_RAPIDO_MARGEM_S = 30 * 60
# Espera mínima do primeiro passo depois de subir: o site também está subindo.
_PASSO_MIN_S = 5 * 60


def rodada_top() -> "list[dict]":
    """Atualiza os itens do Top 20 atual no scan_store, sem mexer no
    ranking, no histórico de coletas nem no checkpoint. Devolve os
    resultados novos ([] se não havia o que fazer ou foi interrompida)."""
    global _escaneando
    snaps = ranking.load_snapshots()
    scan = scan_store.load_last_scan()
    if not snaps or not scan:
        return []
    nomes = [it["name"] for it in snaps[-1].get("items", [])]
    por_nome = {r["name"]: r for r in scan["results"]}
    nomes = [n for n in nomes if n in por_nome]
    if not nomes:
        return []
    categorias: "dict[str, list[str]]" = {}
    for n in nomes:
        categorias.setdefault(por_nome[n].get("category") or "Top 20",
                              []).append(n)
    tinham_historico = {
        n for n in nomes
        if ((por_nome[n].get("data_quality") or {}).get("n") or 0) > 0}
    fonte_rapida = None
    if fonte_csmarket.ligado():
        # Rodada rápida pelo CSMarketAPI (01/12): 1 crédito por item, sem
        # histórico novo e sem apagar o `ultimo_ciclo` do painel de
        # cobertura (o gasto fica em `ultima_rodada_top` no estado).
        # Fonte parada (sondagem de 08/12): a rodada não tem reserva, então
        # espera a coleta diária achar dado fresco em vez de gastar crédito
        # e registrar uma rodada vazia a cada 6 h.
        if fonte_csmarket.fonte_parada():
            # 01/01/2027: a outra fonte atualiza o Top 20, se trouxer os quatro dados.
            segunda = fonte_steamdata.rapida(nomes)
            if len(segunda) < len(nomes) / 2:
                _logger.info("Rodada rápida: fonte principal parada; pulando")
                return []
            fonte_csmarket.recomecar_listagens(nomes)
            fonte_csmarket.completar_com_reserva({}, nomes, segunda=segunda)
            inteiros = fonte_csmarket.inteiros(fonte_csmarket._CONTEXTO, nomes)
            if not inteiros:
                return []
            fonte_csmarket.gravar_livro_do_dia(inteiros)
        elif not fonte_csmarket.preparar(
                nomes, renovar_h=_TOP_CSMARKET_RENOVA_H,
                com_historico=False, registrar_em="ultima_rodada_top"):
            _logger.info("Rodada rápida: CSMarketAPI sem dado recente")
            return []
        elif fonte_csmarket.fonte_parada():
            _logger.info("Rodada rápida: a sondagem achou a fonte parada; pulando")
            return []
        fonte_rapida = "csmarket"
    inicio = time.time()
    _logger.info("Rodada rápida do Top 20: %d itens", len(nomes))
    relatorio: dict = {}
    _escaneando = True
    try:
        novos = scan_engine.run_full_scan(
            categorias, on_progress=_logger.info,
            ritmo=_ritmo_do_ciclo(scan_store.load_historico_ciclos()),
            relatorio=relatorio, tinham_historico=tinham_historico,
            cancelled=lambda: _parar, fonte=fonte_rapida or "ambas")
    finally:
        _escaneando = False
    duracao = (time.time() - inicio) / 60
    if _parar:
        return []  # parada para deploy não é falha da coleta
    bloqueou = bool(relatorio.get("encerrou_por_429"))
    abortou = bool(relatorio.get("abortado"))
    completou = (len(novos) == len(nomes) and not bloqueou and not abortou)
    pausas = relatorio.get("pausas_429", 0)
    if not novos:
        # Sem nada novo, o scan anterior segue valendo (como antes), mas
        # a rodada entra no histórico pra /api/health contar falhas.
        motivo = ("bloqueio da Steam" if bloqueou else
                  "sem resultado" if abortou else "sem preço novo")
        scan_store.registrar_resultado_rodada_top(
            0, len(nomes), duracao, sucesso=False, pausas_429=pausas,
            abortado=abortou, encerrou_por_429=bloqueou, motivo=motivo)
        _logger.info("Rodada rápida do Top 20 não completou: 0 de %d "
                     "em %.1fmin (%s)", len(nomes), duracao, motivo)
        return []
    # Relê: entre o início e agora nada mais escreve o scan_store (o
    # worker é um processo só), mas reler deixa claro que é merge.
    with _secao_critica():
        scan = scan_store.load_last_scan() or scan
        _completar_metadados_do_anterior(novos, scan)
        _completar_metadados_do_catalogo(novos)
        frescos = {r["name"]: r for r in novos}
        resultados = [frescos.get(r["name"], r) for r in scan["results"]]
        scan_store.save_last_scan(scan["category"], resultados, now=scan["ts"])
        if completou:
            scan_store.registrar_resultado_rodada_top(
                len(novos), len(nomes), duracao, sucesso=True,
                pausas_429=pausas, abortado=abortou,
                encerrou_por_429=bloqueou)
            _logger.info("Rodada rápida concluída: %d de %d em %.1fmin",
                         len(novos), len(nomes), duracao)
        else:
            motivo = ("bloqueio da Steam" if bloqueou else
                      "incompleta" if abortou else "faltaram itens")
            scan_store.registrar_resultado_rodada_top(
                len(novos), len(nomes), duracao, sucesso=False,
                pausas_429=pausas, abortado=abortou,
                encerrou_por_429=bloqueou, motivo=motivo)
            _logger.info("Rodada rápida do Top 20 não completou: %d de %d "
                         "em %.1fmin (%s)", len(novos), len(nomes), duracao,
                         motivo)
    return novos


def _fonte_voltou() -> bool:
    """A última coleta caiu na reserva e a fonte principal já responde com
    dado fresco (24/12)? Falha ao sondar nunca derruba o worker."""
    if not fonte_csmarket.ligado() or not fonte_csmarket.fonte_parada():
        return False
    try:
        return fonte_csmarket.sondar_volta()
    except Exception:
        _logger.warning("sondagem da volta da fonte falhou", exc_info=True)
        return False


def _vale_refazer() -> bool:
    """A última coleta não fechou completa e agora há dado novo (01/01/2027)?
    Uma vez por dia, no máximo: sem o limite, a fonte que solta aos poucos faria
    quatro coletas por dia e gastaria os créditos do mês."""
    try:
        ciclos = scan_store.load_historico_ciclos() or []
        if (not fonte_csmarket.ligado() or not ciclos
                or scan_store.resultado_do_ciclo(ciclos[-1]) not in ("parcial", "reserva")):
            return False
        agora = time.time()
        if sum(1 for c in ciclos if c.get("itens")
               and agora - float(c.get("ts") or 0) < _REFAZER_JANELA_S) > 1:
            return False
        if fonte_steamdata.vale_tentar_de_novo(agora):
            return True
        if fonte_csmarket.fonte_parada():
            return False  # quem olha a volta dela é `_fonte_voltou`
        if precos_lojas.sobra_do_mes() < precos_lojas._PARA_FALTANTES:
            return False
        scan = scan_store.load_last_scan() or {}
        return fonte_csmarket.sondar_faltantes(
            [r["name"] for r in scan.get("results") or []
             if r.get("name") and not r.get("expansao_skinstrack")], agora)
    except Exception:
        _logger.warning("não deu para ver se vale refazer a coleta", exc_info=True)
        return False


_REFAZER_JANELA_S = 23 * 3600

# Teto de itens por rodada de recuperação: ~3 rodadas por dia, só em dia de
# coleta parcial (21/12: 117 itens de fora; 23/12: 77).
_FALTANTES_MAX = 60
_FALTANTES_FRESCO_H = 36.0


def _faltantes(scan: "dict | None") -> "list[dict]":
    """Itens da última coleta que ficaram com o dado de um ciclo anterior,
    as maiores notas primeiro. Fora: os que a fonte não traz
    (`fora_da_fonte` sem dado recente dela), que faltariam de novo."""
    cobertos = fonte_csmarket.itens_cobertos()
    faltam = [r for r in (scan or {}).get("results") or []
              if r.get("name") and r.get("mantido_do_ciclo_anterior")
              and (not r.get("fora_da_fonte") or r["name"] in cobertos)]
    return sorted(faltam, key=lambda r: -(r.get("score") or 0))[:_FALTANTES_MAX]


def rodada_faltantes() -> "list[dict]":
    """Busca de novo os itens que não vieram na coleta do dia (24/12) e
    troca o dado velho pelo novo no scan, sem mexer nos outros itens, no Top
    20 gravado nem no histórico de coletas. A conta da nota é a de sempre."""
    global _escaneando
    if not fonte_csmarket.ligado() or fonte_csmarket.fonte_parada():
        return []
    if (scan_store.load_historico_ciclos() or [{}])[-1].get("reserva"):
        return []  # coleta sem a fila: misturaria duas réguas na mesma lista
    scan = scan_store.load_last_scan()
    faltam = _faltantes(scan)
    if not faltam:
        return []
    # Só com a sobra do mês, a mesma guarda das lojas: a coleta diária da
    # nota nunca fica sem crédito por causa da recuperação.
    faltam = faltam[:max(0, precos_lojas.sobra_do_mes())]
    if not faltam:
        _logger.info("Itens que faltaram: sem sobra de créditos no mês")
        return []
    nomes = [r["name"] for r in faltam]
    ctx = fonte_csmarket.preparar(
        nomes, renovar_h=_TOP_CSMARKET_RENOVA_H, com_historico=False,
        registrar_em="ultima_rodada_faltantes", com_freio=False)
    listagens = (ctx or {}).get("listagens") or {}
    agora = time.time()
    categorias: "dict[str, list[str]]" = {}
    for r in faltam:
        if fonte_csmarket.listagem_fresca(listagens.get(r["name"]), agora,
                                          _FALTANTES_FRESCO_H):
            categorias.setdefault(r.get("category") or "Top 20", []).append(r["name"])
    if not categorias:
        _logger.info("Itens que faltaram: nenhum dos %d voltou", len(nomes))
        return []
    _escaneando = True
    try:
        novos = scan_engine.run_full_scan(
            categorias, on_progress=_logger.info, relatorio={},
            cancelled=lambda: _parar, fonte="csmarket")
    finally:
        _escaneando = False
    if _parar or not novos:
        return []
    with _secao_critica():
        scan = scan_store.load_last_scan() or scan
        _completar_metadados_do_anterior(novos, scan)
        _completar_metadados_do_catalogo(novos)
        frescos = {r["name"]: r for r in novos}
        scan_store.save_last_scan(
            scan["category"], [frescos.get(r["name"], r) for r in scan["results"]],
            now=scan["ts"])
    _logger.info("Itens que faltaram: %d de %d voltaram", len(novos), len(nomes))
    return novos


# O catálogo para esta folga antes da próxima coleta completa ou rodada do
# Top 20, pra nunca disputar a Steam com elas.
_CATALOGO_FOLGA_S = 10 * 60


def _esperar(segundos: float, permitido: bool = True) -> None:
    """Espera `segundos`; no tempo livre, avança o catálogo amplo
    (plans/archive/catalogo-grande.md) quando ligado e quando a Steam não
    está bloqueando a coleta (`permitido`)."""
    tem_tarefa = (catalogo.ligado() or inventario.diario_ligado()
                  or backtest_diario.ligado())
    if not (permitido and tem_tarefa and segundos > _CATALOGO_FOLGA_S):
        time.sleep(segundos)
        return
    fim = time.time() + segundos
    # Inventários das contas primeiro (poucos e rápidos), depois o catálogo.
    if inventario.diario_ligado() and not _parar:
        try:
            with _secao_critica():
                inventario.sincronizar_pendentes(fim - _CATALOGO_FOLGA_S,
                                                 deve_parar=lambda: _parar)
        except Exception:
            _logger.error("sincronização diária de inventários falhou",
                          exc_info=True)
    if catalogo.ligado() and not _parar:
        try:
            with _secao_critica():
                catalogo.varrer(fim - _CATALOGO_FOLGA_S, deve_parar=lambda: _parar)
        except Exception:
            _logger.error("varredura do catálogo falhou", exc_info=True)
    # Backtest diário da nota: só cálculo local, sem consulta à Steam. De
    # madrugada (26/12): de dia ele disputava a VM com quem visita. As esperas
    # do worker cobrem o dia todo, então a janela sempre cai dentro de uma.
    if backtest_diario.ligado() and not _parar:
        ate = backtest_diario.segundos_ate_a_janela()
        if ate < fim - time.time():
            time.sleep(ate)
            if not _parar:
                try:
                    with _secao_critica():
                        backtest_diario.rodar_em_processo_filho()
                except Exception:
                    _logger.error("backtest diário falhou", exc_info=True)
    falta = fim - time.time()
    if falta > 0 and not _parar:
        time.sleep(falta)


# Prazos em minutos, muito acima do medido (coleta: 5 a 10 min). Só com fonte de
# fora: pela Steam, uma coleta com pausas leva horas.
_PRAZO_COLETA_MIN = 60
_PRAZO_RODADA_MIN = 45


def _com_prazo(nome: str, minutos: float):
    return (prazo_worker.etapa(nome, minutos) if _fonte_externa()
            else contextlib.nullcontext())


def _coletar() -> bool:
    """Uma coleta completa, com prazo e com o resultado no histórico das
    tentativas, inclusive quando ela quebra."""
    inicio, erro, trouxe = time.time(), None, False
    try:
        with _com_prazo("coleta", _PRAZO_COLETA_MIN):
            trouxe = bool(run_once())
    except Exception as exc:
        _logger.error("ciclo do worker falhou", exc_info=True)
        erro = type(exc).__name__
    if not _parar:
        ultimo = (scan_store.load_historico_ciclos() or [{}])[-1]
        novo = float(ultimo.get("ts") or 0) >= inicio
        resultado = scan_store.resultado_do_ciclo(ultimo) if novo else "falha"
        tentativas.registrar(
            "coleta", resultado == "ok", resultado=resultado, erro=erro,
            minutos=round((time.time() - inicio) / 60, 1),
            contas=scan_store.contas_do_ciclo(ultimo) if novo else None)
    return trouxe


def _arq_passo() -> Path:
    return Path(_paths.DATA_DIR) / "coleta_passo.json"


def _ate_o_primeiro_passo(passo_s: float) -> float:
    """Segundos até o próximo passo (rodada do Top 20 e teste da fonte), contados
    do último passo ou da última coleta, e não da hora em que o worker subiu.
    Em 01/01/2027 ele subiu 4 vezes depois de uma coleta parcial: a contagem
    voltava a zero em cada uma e o teste não aconteceu o dia inteiro."""
    try:
        agora = time.time()
        ciclos = scan_store.load_historico_ciclos() or []
        dados = load_json_record(_arq_passo(), {})
        ultimo = max(float((dados if isinstance(dados, dict) else {}).get("ts") or 0),
                     float(ciclos[-1].get("ts") or 0) if ciclos else 0.0)
        if 0 < ultimo <= agora:
            return min(passo_s, max(_PASSO_MIN_S, ultimo + passo_s - agora))
    except Exception:
        _logger.warning("não deu para ler a hora do último passo", exc_info=True)
    return passo_s


def _dormir_com_rodadas_top(espera_s: float, permitido: bool = True) -> None:
    """Dorme `espera_s` até a próxima coleta completa, fazendo rodadas
    rápidas do Top 20 no caminho. Sem rodada quando desligado, quando a
    última coleta não trouxe nada (Steam fora) ou quando a completa está
    perto demais."""
    try:
        horas = float(ambiente("TOP_RAPIDO_HORAS", _TOP_RAPIDO_HORAS_DEFAULT))
    except (TypeError, ValueError):
        horas = _TOP_RAPIDO_HORAS_DEFAULT
    if fonte_csmarket.ligado():
        # CSMarketAPI tem listagem por item: a rodada rápida volta (01/12),
        # em 6 h por padrão (~2.400 créditos/mês). TOP_RAPIDO_HORAS segue
        # mandando quando definido explicitamente.
        if not (ambiente("TOP_RAPIDO_HORAS", "") or "").strip():
            horas = _TOP_RAPIDO_HORAS_CSMARKET
    elif _fonte_externa():
        horas = 0  # Skinstrack não tem listagem por item; a Steam barra a VM
    if not permitido or horas <= 0:
        _esperar(espera_s, permitido)
        return
    passo = horas * 3600
    fim = time.time() + espera_s
    proximo = _ate_o_primeiro_passo(passo)
    while True:
        falta = fim - time.time()
        if falta <= proximo + _TOP_RAPIDO_MARGEM_S:
            _esperar(max(0.0, falta))
            return
        _esperar(proximo)
        if _parar:
            return
        proximo = passo
        # Antes do passo, e não depois: se ele derrubar o worker, a subida
        # seguinte espera as horas inteiras em vez de repetir em 5 minutos.
        try:
            atomic_write_text(_arq_passo(), json.dumps({"ts": time.time()}))
        except OSError:
            _logger.warning("não deu para gravar a hora do passo", exc_info=True)
        with _com_prazo("teste da fonte", _PRAZO_RODADA_MIN):
            voltou, refazer = _fonte_voltou(), False
            if not voltou:
                refazer = _vale_refazer()
        if voltou:
            _logger.info("A fonte principal voltou: coleta completa agora, sem "
                         "esperar o próximo horário")
            return
        if refazer:
            _logger.info("A última coleta não fechou completa e há dado novo: "
                         "coleta completa agora")
            return
        try:
            with _com_prazo("rodada do Top 20", _PRAZO_RODADA_MIN):
                rodada_top()
        except Exception:
            _logger.error("rodada rápida do Top 20 falhou", exc_info=True)
        if _parar:
            return
        try:
            with _com_prazo("rodada dos que faltaram", _PRAZO_RODADA_MIN):
                rodada_faltantes()
        except Exception:
            _logger.error("rodada dos itens que faltaram falhou", exc_info=True)
        if _parar:
            return


def _manutencao_pos_ciclo(data_dir: "Path | None" = None) -> dict[str, int]:
    """Checkpoint WAL passivo nos bancos SQLite de `data_dir` (não bloqueia
    leitores do `web`) e varredura de arquivos `.tmp` órfãos."""
    import sqlite3

    pasta = Path(data_dir) if data_dir is not None else Path(_paths.DATA_DIR)
    checkpoints = 0
    for nome in ("public_site.db", "notas_historico.sqlite3",
                 "catalogo.sqlite3", "online.sqlite3", "visitas.sqlite3"):
        caminho = pasta / nome
        if not caminho.is_file():
            continue
        conn = None
        try:
            conn = sqlite3.connect(str(caminho), timeout=3.0)
            conn.execute("PRAGMA busy_timeout=3000")
            conn.execute("PRAGMA wal_checkpoint(PASSIVE)")
            checkpoints += 1
        except sqlite3.Error:
            pass
        finally:
            if conn is not None:
                conn.close()
    temps = _paths.sweep_stale_temps(pasta)
    return {"checkpoints": checkpoints, "temps_removidos": temps}


def _lock_instancia(lock_path: "Path | None" = None):
    """Context manager que garante no máximo 1 worker por `DATA_DIR` via
    `fcntl.flock(LOCK_EX | LOCK_NB)`. Evita dois workers simultâneos
    disparando 429 na Steam ou corrompendo `scan_parcial.json`."""
    import contextlib

    @contextlib.contextmanager
    def _cm():
        try:
            import fcntl
        except ImportError:
            yield
            return
        caminho = (Path(lock_path) if lock_path is not None
                   else Path(_paths.DATA_DIR) / "worker.lock")
        caminho.parent.mkdir(parents=True, exist_ok=True)
        f = open(caminho, "a+")
        try:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as e:
                raise RuntimeError(
                    f"outro worker já está rodando sobre {caminho.parent}"
                ) from e
            f.seek(0)
            f.truncate()
            f.write(f"{os.getpid()}\n")
            f.flush()
            yield caminho
        finally:
            try:
                fcntl.flock(f, fcntl.LOCK_UN)
            except OSError:
                pass
            f.close()

    return _cm()


def main(intervalo_horas: "float | None" = None) -> None:
    """`intervalo_horas=None` lê `LODOUT_WORKER_INTERVAL_HORAS` (env),
    com fallback pro default -- pra ajustar a cadência em produção sem
    mudar código."""
    if intervalo_horas is None:
        intervalo_horas = float(
            ambiente("WORKER_INTERVAL_HORAS",
                           _INTERVALO_HORAS_DEFAULT))
    try:
        lock_ctx = _lock_instancia()
        with lock_ctx:
            signal.signal(signal.SIGTERM, _ao_receber_sigterm)
            tentativas.registrar("subiu", True)
            prazo_worker.ligar()
            with _com_prazo("subida", _PRAZO_COLETA_MIN):
                _skinstrack_ao_subir()
                _cotacoes()
                _catalogo_csgotrader()
                _precos_lojas_ao_subir()
            espera = espera_ate_proximo_ciclo(intervalo_horas)
            if espera > 0 and _scan_velho_com_skinstrack(intervalo_horas):
                _logger.info("Preços pelo Skinstrack e coleta guardada velha: "
                             "ciclo agora")
                espera = 0
            if espera > 0 and _carregar_checkpoint(time.time()):
                _logger.info("Há um ciclo interrompido recente: retomando agora")
                espera = 0
            if espera > 0:
                _logger.info("Último ciclo terminou há pouco; próximo em %.1f min",
                             espera / 60)
                _dormir_com_rodadas_top(espera)
            vazios_seguidos = 0
            while True:
                trouxe = _coletar()
                if _parar:
                    return
                vazios_seguidos = 0 if trouxe else vazios_seguidos + 1
                por_429 = False
                if not trouxe:
                    hist = scan_store.load_historico_ciclos()
                    if hist:
                        por_429 = bool(hist[-1].get("encerrou_por_429"))
                _dormir_com_rodadas_top(
                    _espera_apos_ciclo(intervalo_horas, vazios_seguidos, por_429=por_429),
                    permitido=trouxe)
    except RuntimeError as e:
        _logger.error("worker encerrado: %s", e)


if __name__ == "__main__":
    main()
