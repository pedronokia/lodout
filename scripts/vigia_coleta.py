"""O agente da coleta lê isto (01/01/2027): `manutencao-vm` -> `vigia-coleta`.

Só leitura, sem rede e sem chave. Roda no container do worker e diz, numa
linha, se a coleta está bem; o resto é a prova. O que fazer com cada resposta
está em `plans/pending/agente-da-coleta.md`.
"""
import json
import time

from lodout import scan_store

_FOLGA_H = 1.5  # cada coleta começa 24 h depois do FIM da anterior, e dura minutos


def avaliar(ciclos: "list[dict]", agora: float, intervalo_h: float = 24.0) -> "tuple[str, str]":
    """(veredito, motivo). OK, PARCIAL, RESERVA e FALHA falam da última coleta;
    PAROU quer dizer que a coleta seguinte já devia ter terminado."""
    if not ciclos:
        return "PAROU", "nenhuma coleta registrada"
    u = max(ciclos, key=lambda c: c.get("ts") or 0)
    idade_h = (agora - float(u["ts"])) / 3600
    if idade_h > intervalo_h + _FOLGA_H:
        return "PAROU", f"última coleta há {idade_h:.1f} h"
    r = scan_store.resultado_do_ciclo(u)
    contas = scan_store.contas_do_ciclo(u) or {}
    motivo = ", ".join(f"{k} {v}" for k, v in contas.items()) or "sem contagem"
    return {"ok": "OK"}.get(r, r.upper()), motivo


def tecnico(ciclos: "list[dict]", idades_h: "list[float]", estado_segunda: dict,
            agora: float) -> "dict":
    """O que avisa ANTES de a coleta falhar: fonte congelada, cota que não chega
    ao fim do mês, hora que escorrega e queda dia a dia (01/01/2027)."""
    from lodout import fonte_steamdata as sd
    dia = time.gmtime(agora).tm_mday
    usados = sd.chamadas_no_mes(estado_segunda, agora)
    mais_novo = min(idades_h, default=None)
    bons = [c for c in ciclos if c.get("itens")]
    alertas = []
    if mais_novo is None or mais_novo > 12:
        alertas.append("fonte principal congelada")
    if not sd._tem_contagem(estado_segunda) and usados >= sd.LIMITE_MES:
        alertas.append("cota da segunda fonte acabou")
    elif sd._adiantada(estado_segunda, agora):
        alertas.append("segunda fonte poupando cota: hoje não será consultada")
    if bons and 2 <= time.gmtime(bons[-1]["ts"] - 10800).tm_hour < 7:
        alertas.append("coleta caiu na hora do cálculo da noite")
    ultimos = [scan_store.resultado_do_ciclo(c) for c in ciclos[-3:]]
    if len(ultimos) == 3 and "ok" not in ultimos:
        alertas.append("3 coletas seguidas sem fechar completa")
    return {"alertas": alertas,
            "principal_sem_dado_novo_ha_h": None if mais_novo is None else round(mais_novo, 1),
            "cota_segunda": f"{usados} de {sd._teto(estado_segunda)}, dia {dia}",
            "do_dia_por_coleta": [f"{c.get('do_dia')}/{c.get('alvos')}" for c in ciclos[-7:]]}


def resumo_tentativas(linhas: "list[dict]", agora: float, horas: float = 48.0) -> dict:
    """Por fonte ou etapa: quantas deram certo, quantas falharam e a última falha."""
    out: dict = {}
    for t in linhas:
        if agora - float(t.get("ts") or 0) > horas * 3600:
            continue
        r = out.setdefault(t.get("oque"), {"certas": 0, "falhas": 0})
        r["certas" if t.get("ok") else "falhas"] += 1
        if not t.get("ok") or t.get("oque") == "travou":
            r["ultima_falha"] = {**{k: v for k, v in t.items() if k not in ("ts", "oque", "ok")},
                                 "hora": _br(t["ts"])}
    return out


def destoam(a: "dict[str, dict]", b: "dict[str, dict]", folga_h: float = 12.0) -> "list[tuple]":
    """Itens em que duas fontes, com leituras de até 12 h entre si, diferem mais de
    30% no menor anúncio: uma delas está errada. Só relata."""
    out = []
    for n in a.keys() & b.keys():
        x, y = a[n], b[n]
        if not (x.get("ask") and y.get("ask") and x.get("ts") and y.get("ts")):
            continue
        dif = (y["ask"] / x["ask"] - 1) * 100
        if abs(x["ts"] - y["ts"]) <= folga_h * 3600 and abs(dif) > 30:
            out.append((n, x["ask"], y["ask"], round(dif)))
    return sorted(out, key=lambda t: -abs(t[3]))[:10]


def _br(ts) -> "str | None":
    return time.strftime("%d/%m %H:%M", time.gmtime(float(ts) - 10800)) if ts else None


def _tentar(nome: str, f) -> None:
    """Uma parte que falha não pode esconder as outras."""
    try:
        print(nome, json.dumps(f(), ensure_ascii=False, default=str)[:1500])
    except Exception as e:
        print(nome, "ERRO", type(e).__name__, str(e)[:200])


def main() -> None:
    from lodout import fonte_csmarket, fonte_skinstrack, fonte_steamdata
    from lodout._paths import ambiente
    agora = time.time()
    intervalo = float(ambiente("WORKER_INTERVAL_HORAS", "24") or 24)
    ciclos = scan_store.load_historico_ciclos()
    veredito, motivo = avaliar(ciclos, agora, intervalo)
    print("VEREDITO", veredito, "|", motivo)
    print("AGORA", _br(agora), "| próxima coleta começa por volta de",
          _br(max(c["ts"] for c in ciclos) + intervalo * 3600) if ciclos else None)
    for c in ciclos[-5:]:
        print("COLETA", _br(c.get("ts")), scan_store.resultado_do_ciclo(c),
              "| minutos", c.get("duracao_min"), "|", scan_store.contas_do_ciclo(c),
              "| faltaram", (c.get("falhas") or [])[:12])

    def principal():
        e = fonte_csmarket._ler_estado()
        tss = [x.get("ts") or 0 for x in fonte_csmarket._carregar_listagens().values()]
        return {"parada": e.get("fonte_parada"), "ultimo_ciclo": e.get("ultimo_ciclo"),
                "dado_mais_novo": _br(max(tss, default=0)),
                "itens_com_dado_de_menos_de_20h": sum(agora - t < 20 * 3600 for t in tss),
                "itens": len(tss)}

    def catalogo():
        ctx = fonte_skinstrack.preparar(baixar_se_preciso=False) or {}
        return {"de": _br(ctx.get("ts")), "itens": len(ctx.get("itens") or {})}

    def no_site():
        rs = (scan_store.load_last_scan() or {}).get("results") or []
        alvos = [r for r in rs if r.get("fonte") == "csmarket"]
        return {"itens": len(rs), "da_coleta": len(alvos),
                "mantidos_de_antes": sum(bool(r.get("mantido_do_ciclo_anterior")) for r in rs),
                "com_contagem_guardada": sum(bool(r.get("fila_guardada_ts")) for r in alvos)}

    _tentar("TECNICO", lambda: tecnico(
        ciclos, [(agora - x["ts"]) / 3600 for x in fonte_csmarket._carregar_listagens().values()
                 if x.get("ts")], fonte_steamdata._ler(fonte_steamdata._arq_estado()), agora))
    def tentadas():
        from lodout import tentativas
        return resumo_tentativas(tentativas.ler(), agora)
    _tentar("TENTATIVAS_48H", tentadas)
    _tentar("FONTE_PRINCIPAL", principal)
    _tentar("SEGUNDA_FONTE", lambda: fonte_steamdata.painel(agora))

    def terceira():
        from lodout import fonte_apiskins as ap
        e = ap._ler()
        return {"ligada": ap.ligado(), "consultas_em_30_dias": len(ap.usadas(e, agora)),
                "limite": ap.LIMITE_30_DIAS, "itens": len(e.get("itens") or {})}
    _tentar("TERCEIRA_FONTE", terceira)
    _tentar("PRECOS_QUE_DESTOAM", lambda: destoam(
        fonte_csmarket._carregar_listagens(),
        fonte_steamdata._ler(fonte_steamdata._arq_precos()).get("itens") or {}))
    _tentar("CATALOGO", catalogo)
    _tentar("NO_SITE", no_site)


if __name__ == "__main__":
    main()
