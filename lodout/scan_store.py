"""Ultimo scan do Scanner, persistido.

Sem isso a tela abria vazia a cada execucao, e o unico jeito de rever o
resultado era escanear de novo -- dezenas de chamadas num endpoint que a
Steam bloqueia por dezenas de minutos. O resultado volta marcado com a
hora: a tela diz "ultimo scan ha' X", nunca finge que o dado e' de agora.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from lodout._paths import DATA_DIR, atomic_write_text

_DEFAULT_PATH = DATA_DIR / "scanner_last.json"
_HISTORICO_PATH = DATA_DIR / "scan_historico.json"
_HISTORICO_MAX = 20
# Nomes de itens sem resultado guardados por ciclo (o resto vira só a
# contagem em `alvos - itens`).
_FALHAS_MAX = 40


# Cache em memória do último scan, pela identidade do arquivo (caminho,
# mtime_ns, tamanho): scanner_last.json só muda a cada coleta (horas), mas
# era lido e decodificado do disco em toda visita à home, ranking, item e
# a cada tecla em /api/sugestoes.
_CACHE_SCAN: dict = {"chave": None, "dados": None}


def save_last_scan(category: str, results: list,
                   path: Path | str | None = None,
                   now: float | None = None) -> None:
    """Grava o scan concluido. Falha de disco nao derruba o scan."""
    path = _DEFAULT_PATH if path is None else path
    data = {"ts": time.time() if now is None else now,
            "category": category or "", "results": list(results or [])}
    try:
        atomic_write_text(path, json.dumps(data, ensure_ascii=False,
                                           default=str))
        _CACHE_SCAN["chave"] = None
    except OSError:
        pass


def load_last_scan(path: Path | str | None = None) -> "dict | None":
    """{ts, category, results} ou None (ausente, ilegivel ou vazio).

    E' cache: arquivo ruim vira None em silencio, sem quarentena.
    """
    path = _DEFAULT_PATH if path is None else path
    p = Path(path)
    try:
        st = p.stat()
    except OSError:
        return None
    chave = (str(p.resolve()), st.st_mtime_ns, st.st_size)
    if _CACHE_SCAN["chave"] != chave:
        resultado = None
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        if isinstance(data, dict):
            results = data.get("results")
            if (isinstance(results, list) and results
                    and all(isinstance(r, dict) and "name" in r and "score" in r
                            for r in results)):
                resultado = {
                    "ts": float(data.get("ts") or 0),
                    "category": str(data.get("category") or ""),
                    "results": results,
                }
        _CACHE_SCAN["dados"] = resultado
        _CACHE_SCAN["chave"] = chave
    cached = _CACHE_SCAN["dados"]
    if cached is None:
        return None
    # Devolve cópias rasas dos itens para evitar que mutações na rota
    # contaminem o cache compartilhado entre requisições.
    return {
        "ts": cached["ts"],
        "category": cached["category"],
        "results": [dict(r) for r in cached["results"]],
    }


def versao(scan: "dict | None") -> "tuple | None":
    """Identidade do arquivo de onde veio `scan` (caminho, data, tamanho), para
    guardar contas feitas com ele. A rodada rápida do Top 20 regrava a coleta
    com o MESMO `ts`: só o `ts` não basta. None se `scan` não é o que
    `load_last_scan` leu por último: aí não guarde nada."""
    dados = _CACHE_SCAN["dados"]
    if not scan or not dados:
        return None
    a, b = scan.get("results") or [], dados["results"]
    if (scan.get("ts") != dados["ts"] or len(a) != len(b)
            or a[0].get("name") != b[0].get("name")
            or a[0].get("score") != b[0].get("score")):
        return None
    return _CACHE_SCAN["chave"]


def registrar_ciclo(itens: int, duracao_min: float,
                    path: "Path | str | None" = None,
                    now: float | None = None,
                    alvos: "int | None" = None,
                    mantidos: int = 0,
                    falhas: "list[str] | None" = None,
                    extras: "dict | None" = None) -> None:
    """Soma um ciclo ao histórico (cap em `_HISTORICO_MAX`, mais novo por
    último). Existe pra página `/status` -- achado real de 2026-10-24: sem
    isso não tinha como distinguir "scan nunca rodou" de "scan rodou e
    falhou várias vezes seguidas" olhando só pro `scanner_last.json`
    (que só guarda o ÚLTIMO SUCESSO, nunca as falhas).

    `path=None` resolvido aqui dentro, não como default de parâmetro, para
    que o chamador possa redirecionar o arquivo em tempo de chamada.

    `alvos`/`mantidos`/`falhas` (2026-11-13): quantos itens o ciclo
    tentou, quantos ficaram com o dado do ciclo anterior e quais não
    voltaram -- pra /status mostrar cobertura, não só "deu certo".
    `extras` carrega o relatório do worker; desde 26/11 inclui
    `encerrou_por_429`, pra separar "terminou com pausas" de "foi cortado
    pelo bloqueio"."""
    p = Path(path) if path is not None else _HISTORICO_PATH
    historico = load_historico_ciclos(p)
    entrada = {
        "ts": time.time() if now is None else now,
        "itens": itens,
        "duracao_min": round(duracao_min, 1),
        "sucesso": itens > 0,
    }
    if alvos is not None:
        entrada["alvos"] = alvos
        entrada["mantidos"] = mantidos
        entrada["falhas"] = list(falhas or [])[:_FALHAS_MAX]
    for k, v in (extras or {}).items():
        entrada.setdefault(k, v)
    historico.append(entrada)
    historico = historico[-_HISTORICO_MAX:]
    try:
        atomic_write_text(p, json.dumps(historico, ensure_ascii=False))
    except OSError:
        pass


def load_historico_ciclos(path: "Path | str | None" = None) -> list[dict]:
    """Lista de ciclos, mais antigo primeiro. [] se ausente/ilegível.

    Descarta entradas sem "ts" (achado 2026-10-26): `worker_alert.
    verificar_e_alertar` faz `historico[0]["ts"]` sem `.get` -- uma
    entrada malformada ali derrubaria o alerta de worker atrasado, que
    existe justamente pra avisar quando algo está errado."""
    p = Path(path) if path is not None else _HISTORICO_PATH
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    return [c for c in data if isinstance(c, dict) and "ts" in c]


# Abaixo desta fração dos alvos com preço novo, a coleta é parcial. Numa
# coleta normal faltam ~3% (itens que a fonte não traz).
PARCIAL_FRACAO = 0.9


def resultado_do_ciclo(ciclo: "dict | None") -> str:
    """Como a coleta saiu, para o /status: "falha" (nada novo), "reserva"
    (preços novos, sem a fila de encomendas), "parcial" ou "ok"."""
    c = ciclo or {}
    if not c.get("sucesso"):
        return "falha"
    if c.get("reserva"):
        return "reserva"
    alvos, itens = c.get("alvos"), c.get("itens")
    # Preço "novo" com dado da fonte de ontem não é coleta completa (16/12).
    if isinstance(c.get("do_dia"), (int, float)) and isinstance(itens, (int, float)):
        itens = min(itens, c["do_dia"])
    if alvos and isinstance(itens, (int, float)) and itens < PARCIAL_FRACAO * alvos:
        return "parcial"
    return "ok"


def contas_do_ciclo(ciclo: "dict | None") -> "dict | None":
    """De onde veio cada item da coleta (31/12, pedido do usuário). A soma é
    sempre `alvos`: `novos` (dado do dia da fonte principal), `vespera` (dela,
    com 20 h ou mais), `completados` (pela reserva por item), `da_reserva`
    (coleta inteira pela reserva), `mantidos` (preço de antes) e `sem_preco`.
    None se o ciclo não guardou quantos itens buscou."""
    c = ciclo or {}
    n = {k: max(0, int(c.get(k) or 0)) if isinstance(c.get(k) or 0, (int, float)) else 0
         for k in ("alvos", "itens", "mantidos", "completados_por_item", "do_dia")}
    if not n["alvos"]:
        return None
    itens = min(n["itens"], n["alvos"])
    out = {"alvos": n["alvos"], "novos": 0, "vespera": 0, "completados": 0,
           "da_reserva": 0, "mantidos": min(n["mantidos"], n["alvos"] - itens)}
    if c.get("reserva"):
        out["da_reserva"] = itens
    else:
        out["completados"] = min(n["completados_por_item"], itens)
        da_principal = itens - out["completados"]
        out["novos"] = (min(n["do_dia"], da_principal)
                        if isinstance(c.get("do_dia"), (int, float)) else da_principal)
        out["vespera"] = da_principal - out["novos"]
    out["sem_preco"] = out["alvos"] - itens - out["mantidos"]
    return out


def ciclo_completo(ciclo: "dict | None") -> bool:
    """Ciclo cobriu todos os alvos e não foi cortado por bloqueio.

    26/11: `/status` contava só `sucesso` (houve preço novo), então um
    ciclo de 269 de 283 com pausas aparecia como igual a um 283 de 283
    sem pausa. Ciclos antigos sem `alvos` (ou sem o campo novo
    `encerrou_por_429`) continuam classificados pelo que têm, sem inventar
    metadado.
    """
    if not isinstance(ciclo, dict):
        return False
    if ciclo.get("abortado") or ciclo.get("encerrou_por_429"):
        return False
    alvos = ciclo.get("alvos")
    if isinstance(alvos, (int, float)) and alvos > 0:
        return (ciclo.get("itens") or 0) >= alvos
    return bool(ciclo.get("sucesso"))


def ciclo_sem_pausa(ciclo: "dict | None") -> bool:
    """Ciclo sem 429 e sem throttle silencioso -- condição do degrau de itens."""
    if not isinstance(ciclo, dict):
        return False
    return not (ciclo.get("pausas_429") or ciclo.get("throttle_silencioso")
                or ciclo.get("encerrou_por_429"))


def idade_txt(ts: float, now: float | None = None) -> str:
    """"agora há pouco", "há 5 min", "há 2 h", "há 3 dias"."""
    seg = max(0.0, (time.time() if now is None else now) - (ts or 0))
    if seg < 60:
        return "agora há pouco"
    if seg < 3600:
        return f"há {int(seg // 60)} min"
    if seg < 86400:
        return f"há {int(seg // 3600)} h"
    dias = int(seg // 86400)
    # Até 3 dias, as horas que sobram contam (crítica 29/11, 3ª rodada:
    # 47 h aparecia como "há 1 dia", e seis linhas do Status diziam o
    # mesmo "há 1 dia" sem dar para distinguir).
    horas = int((seg % 86400) // 3600)
    if dias < 3 and horas:
        return f"há {dias} dia{'s' if dias != 1 else ''} e {horas} h"
    return f"há {dias} dia{'s' if dias != 1 else ''}"


def ts_ultima_gravacao(path: "Path | str | None" = None) -> "float | None":
    """Quando o arquivo da coleta foi gravado pela última vez (coleta
    completa ou rodada rápida do Top 20), SEM decodificar o arquivo:
    é só um stat. Usado no rodapé de todas as páginas."""
    p = Path(path) if path is not None else _DEFAULT_PATH
    try:
        return p.stat().st_mtime
    except OSError:
        return None


def proxima_txt(ts: float, intervalo_horas: float,
                now: float | None = None) -> str:
    """"em ~5 h", "em ~20 min", "a qualquer momento" (atrasado).

    `ts` é o fim do último scan (gravado por `worker.run_once`);
    `intervalo_horas` é o mesmo valor usado pra dormir entre ciclos
    (ver `LODOUT_WORKER_INTERVAL_HORAS`). Só uma estimativa visual --
    o worker pode demorar mais se o ciclo anterior ainda estiver rodando.
    """
    agora = time.time() if now is None else now
    falta = max(0.0, (ts or 0) + intervalo_horas * 3600 - agora)
    if falta < 60:
        return "a qualquer momento"
    if falta < 3600:
        return f"em ~{int(falta // 60)} min"
    return f"em ~{int(falta // 3600)} h"


# ── Rodada rápida do Top 20 (2026-11-13) ─────────────────────────────

_RODADA_TOP_PATH = DATA_DIR / "rodada_top.json"
_RODADA_TOP_HISTORICO_PATH = DATA_DIR / "rodada_top_historico.json"
_RODADA_TOP_HISTORICO_MAX = 12


def registrar_rodada_top(itens: int, alvos: int, duracao_min: float,
                         path: "Path | str | None" = None,
                         now: "float | None" = None) -> None:
    """Grava a última rodada rápida do Top 20 que COMPLETOU (só a mais
    recente: é estado pro /status, não histórico). Rodadas cortadas por
    429 ficam só em `rodada_top_historico.json`, via
    `registrar_resultado_rodada_top`."""
    p = Path(path) if path is not None else _RODADA_TOP_PATH
    try:
        atomic_write_text(p, json.dumps({
            "ts": time.time() if now is None else now,
            "itens": itens, "alvos": alvos,
            "duracao_min": round(duracao_min, 1)}))
    except OSError:
        pass


def load_rodada_top(path: "Path | str | None" = None) -> "dict | None":
    p = Path(path) if path is not None else _RODADA_TOP_PATH
    try:
        dados = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return dados if isinstance(dados, dict) and "ts" in dados else None


def load_historico_rodadas_top(
        path: "Path | str | None" = None) -> list[dict]:
    """Últimas rodadas do Top 20, incluindo as que não completaram."""
    p = Path(path) if path is not None else _RODADA_TOP_HISTORICO_PATH
    try:
        dados = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(dados, list):
        return []
    return [r for r in dados if isinstance(r, dict) and "ts" in r]


def registrar_resultado_rodada_top(
        itens: int, alvos: int, duracao_min: float, *, sucesso: bool,
        pausas_429: int = 0, abortado: bool = False,
        encerrou_por_429: bool = False, motivo: str = "",
        path: "Path | str | None" = None,
        historico_path: "Path | str | None" = None,
        now: "float | None" = None) -> None:
    """Registra TODA rodada do Top 20 que chegou a consultar a Steam.

    `rodada_top.json` continua só com a última boa (o /status mostra a
    idade dela); as falhas recentes ficam no histórico e alimentam
    `top20_falhas_recentes` no /api/health. Parada manual do worker não
    entra: não é falha da coleta.
    """
    hp = (Path(historico_path) if historico_path is not None
          else _RODADA_TOP_HISTORICO_PATH)
    entrada = {
        "ts": time.time() if now is None else now,
        "itens": itens, "alvos": alvos,
        "duracao_min": round(duracao_min, 1),
        "sucesso": bool(sucesso),
        "pausas_429": int(pausas_429 or 0),
        "abortado": bool(abortado),
        "encerrou_por_429": bool(encerrou_por_429),
    }
    if motivo:
        entrada["motivo"] = str(motivo)
    historico = load_historico_rodadas_top(hp)
    historico.append(entrada)
    try:
        atomic_write_text(hp, json.dumps(
            historico[-_RODADA_TOP_HISTORICO_MAX:], ensure_ascii=False))
    except OSError:
        pass
    if sucesso:
        # Chamada sem kwargs quando o chamador não redirecionou o arquivo:
        # há testes que substituem `registrar_rodada_top` por uma função
        # de 3 argumentos só (contrato antigo, mantido de propósito).
        if path is None and now is None:
            registrar_rodada_top(itens, alvos, duracao_min)
        else:
            registrar_rodada_top(itens, alvos, duracao_min,
                                 path=path, now=now)


def resumo_rodadas_top(
        historico: "list[dict] | None" = None) -> dict:
    """{total, falhas, rodadas} das últimas `_RODADA_TOP_HISTORICO_MAX`."""
    dados = (load_historico_rodadas_top() if historico is None
             else historico)
    return {
        "total": len(dados),
        "falhas": sum(1 for r in dados if not r.get("sucesso")),
        "rodadas": list(dados[-_RODADA_TOP_HISTORICO_MAX:]),
    }
