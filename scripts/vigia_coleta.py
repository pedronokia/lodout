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

    _tentar("FONTE_PRINCIPAL", principal)
    _tentar("SEGUNDA_FONTE", lambda: fonte_steamdata.painel(agora))
    _tentar("CATALOGO", catalogo)
    _tentar("NO_SITE", no_site)


if __name__ == "__main__":
    main()
