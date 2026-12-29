"""Teste só de leitura (29/12/2026) da Steam Data API, plano grátis.

Pergunta: ela serve de reserva quando a nossa fonte para? Nada aqui é usado
pelo site; nota, preço e ordem não mudam.

  python scripts/comparar_steamdata.py baixar planilha.json.gz
      roda no Actions (`teste-csmarketapi` -> `steamdata`): 1 consulta em lote
      (o jogo inteiro) e 1 por item. O grátis dá 20 de cada por mês.
      A chave vem de STEAMDATAAPI_KEY e nunca é impressa.
  python scripts/comparar_steamdata.py escala saida.json.gz
      (30/12, teste grátis de 3 dias do plano Scale) para os nomes de NOMES (um
      por linha): cada item sozinho (o que o plano Dev daria), a lista de
      encomendas em lote e o histórico de dezembro. Sem nova tentativa.
  python scripts/comparar_steamdata.py comparar planilha.json.gz log.txt
      roda fora da VM; log.txt = `manutencao-vm` -> `exportar-listagens`.

Campos lidos na documentação oficial (steamdataapi.com/docs) em 29/12/2026:
preços em centavos de dólar; `latest` = menor anúncio na Steam, `buyorder` =
maior encomenda, `sold24h` = vendas de 24 h, `priceUpdatedAt` = hora do dado.
"""
from __future__ import annotations

import base64
import gzip
import json
import os
import re
import statistics as st
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

API = "https://steamdataapi.com/api/v1"
ITEM = "AK-47 | Redline (Field-Tested)"
# Só compara dado de horas próximas: preço de dias diferentes não prova erro.
JANELA_H = 12


class _SemDesvio(urllib.request.HTTPRedirectHandler):
    """Não segue desvio: o cabeçalho com a chave iria junto."""

    def redirect_request(self, *a, **k):
        return None


def _pedir(caminho: str, chave: str, corpo: "dict | None" = None) -> "tuple[int, bytes]":
    req = urllib.request.Request(
        API + caminho, data=json.dumps(corpo).encode() if corpo else None, headers={
            "Authorization": f"Bearer {chave}", "Accept-Encoding": "gzip",
            "User-Agent": "price-check/1.0",
            **({"Content-Type": "application/json"} if corpo else {})})
    try:
        with urllib.request.build_opener(_SemDesvio).open(req, timeout=120) as r:
            corpo, codigo = r.read(), r.status
            if r.headers.get("Content-Encoding") == "gzip":
                corpo = gzip.decompress(corpo)
            return codigo, corpo
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def baixar(destino: str) -> int:
    chave = os.environ.get("STEAMDATAAPI_KEY", "").strip()
    print("chave presente:", bool(chave))
    if not chave:
        print("Falta o segredo STEAMDATAAPI_KEY; nada foi consultado.")
        return 1
    codigo, corpo = _pedir("/items/all?game=cs2", chave)
    print("lote HTTP", codigo, len(corpo), "bytes")
    if codigo != 200:  # sem nova tentativa: cada uma gasta a cota
        print(corpo[:300].decode("utf-8", "replace").replace(chave, "[oculto]"))
        return 1
    planilha = json.loads(corpo)
    planilha["baixado_ts"] = time.time()
    codigo, corpo = _pedir(
        f"/items/{urllib.parse.quote(ITEM, safe='')}?game=cs2", chave)
    print("item HTTP", codigo)
    if codigo == 200:
        planilha["item_exemplo"] = json.loads(corpo)
    with open(destino, "wb") as f:
        f.write(gzip.compress(json.dumps(planilha).encode()))
    resumo(planilha)
    return 0


def escala(destino: str) -> int:
    chave = os.environ.get("STEAMDATAAPI_KEY", "").strip()
    nomes = [n.strip() for n in os.environ.get("NOMES", "").splitlines() if n.strip()]
    print("chave presente:", bool(chave), "| nomes:", len(nomes))
    if not chave or not nomes or len(nomes) > 500:
        return 1
    fora: dict = {"inicio_ts": time.time(), "itens": {}, "vendas": {}, "historico": []}
    codigos: dict = {}

    def pedir(grupo: str, caminho: str, corpo: "dict | None" = None):
        codigo, dados = _pedir(caminho, chave, corpo)
        codigos.setdefault(grupo, {}).setdefault(codigo, 0)
        codigos[grupo][codigo] += 1
        if codigo == 200:
            return json.loads(dados)
        if codigos[grupo][codigo] == 1:
            print(grupo, codigo, dados[:200].decode("utf-8", "replace").replace(chave, "[oculto]"))
        return None

    fora["encomendas"] = pedir("encomendas em lote", "/buy-orders",
                               {"game": "cs2", "market": "steam", "names": nomes})
    for i in range(0, len(nomes), 100):
        fora["historico"].append(pedir("historico em lote", "/items/history", {
            "game": "cs2", "from": "2026-12-01", "to": "2026-12-30", "names": nomes[i:i + 100]}))
    for n in nomes:
        q = urllib.parse.quote(n, safe="")
        for grupo, onde, caminho in (
                ("item", "itens", f"/items/{q}?game=cs2"),
                ("vendas por dia", "vendas",
                 f"/items/{q}/history?game=cs2&source=steam&from=2026-12-01&to=2026-12-30")):
            if codigos.get(grupo, {}).get(429) or codigos.get(grupo, {}).get(403):
                continue  # sem cota ou sem acesso: não insiste
            fora[onde][n] = pedir(grupo, caminho)
        time.sleep(0.1)  # o Scale dá 300 históricos por minuto
    fora["fim_ts"] = time.time()
    with open(destino, "wb") as f:
        f.write(gzip.compress(json.dumps(fora).encode()))
    print("respostas:", codigos, "| segundos:", round(fora["fim_ts"] - fora["inicio_ts"]))
    return 0


def _ts(texto) -> "float | None":
    try:
        return datetime.fromisoformat(texto.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return None


def _usd(centavos) -> "float | None":
    return centavos / 100 if isinstance(centavos, (int, float)) and centavos > 0 else None


def itens(planilha: dict) -> dict:
    fora = {}
    for x in planilha.get("data") or []:
        p = x.get("prices") or {}
        fora[x["marketHashName"]] = {
            "ask": _usd(p.get("latest")), "bid": _usd(p.get("buyorder")),
            "vendas_24h": x.get("sold24h"), "ts": _ts(x.get("priceUpdatedAt"))}
    return fora


def _idades(ts: list, agora: float) -> str:
    h = sorted((agora - t) / 3600 for t in ts if t)
    if not h:
        return "sem hora"
    return (f"n {len(h)} | <12h {sum(x < 12 for x in h) / len(h):.0%} | <24h "
            f"{sum(x < 24 for x in h) / len(h):.0%} | mediana {st.median(h):.1f} h"
            f" | p90 {h[int(len(h) * .9)]:.1f} h")


def resumo(planilha: dict) -> None:
    d, agora = itens(planilha), planilha["baixado_ts"]
    print("itens", len(d), "| cachedAt", planilha.get("cachedAt"))
    print("idade do dado:", _idades([x["ts"] for x in d.values()], agora))
    for c in ("ask", "bid", "vendas_24h"):
        print(f"com {c}:", sum(x[c] is not None for x in d.values()))
    e = planilha.get("item_exemplo") or {}
    print("item exemplo:", e.get("prices"), e.get("volume"), "| lote:", d.get(ITEM))


def ler_exporta(texto: str) -> dict:
    """Junta as linhas `EXPORTA <base64>` do log do Actions."""
    # O log também ecoa o próprio script (`print('EXPORTA ' + ...)`): não serve.
    t = "".join(re.findall(r"EXPORTA ([A-Za-z0-9+/=]+)\s*$", texto, re.M))
    return json.loads(gzip.decompress(base64.b64decode(t)))


def comparar(planilha: dict, nosso: dict) -> dict:
    """Mede cobertura, idade e diferença; não grava nada."""
    d, agora = itens(planilha), planilha["baixado_ts"]
    pares = {n: (d[n], x) for n, x in nosso.items() if n in d}
    perto = [(a, b) for a, b in pares.values() if a["ts"] and b.get("ts")
             and abs(a["ts"] - b["ts"]) <= JANELA_H * 3600]
    r = {"nossos": len(nosso), "achados": len(pares), "hora_proxima": len(perto),
         "completos_24h": sum(1 for a, _ in pares.values()
                              if a["ask"] and a["bid"] and a["vendas_24h"] is not None
                              and a["ts"] and agora - a["ts"] < 86400),
         "idade_dela": _idades([a["ts"] for a, _ in pares.values()], agora),
         "idade_nossa": _idades([b.get("ts") for _, b in pares.values()], agora)}
    for c in ("ask", "bid", "vendas_24h"):
        v = [(a[c], b[c]) for a, b in perto if a[c] and b.get(c)]
        if v:
            q = [x / y for x, y in v]
            r[c] = {"n": len(v), "razao_mediana": round(st.median(q), 3),
                    "ate_10pct": round(sum(abs(x - 1) <= .1 for x in q) / len(q), 3),
                    "iguais": round(sum(abs(x - y) < .005 for x, y in v) / len(v), 3)}
    # Mesma leitura (hora a até 2 min E os 3 números iguais) = indício de que
    # as duas bebem da mesma origem e param juntas.
    iguais = [1 for a, b in perto if abs(a["ts"] - b["ts"]) <= 120
              and all(a[c] is not None and b.get(c) is not None
                      and abs(a[c] - b[c]) < .005 for c in ("ask", "bid", "vendas_24h"))]
    r["mesma_leitura"] = len(iguais)
    return r


def main(args: "list[str]") -> int:
    if len(args) == 2 and args[0] == "baixar":
        return baixar(args[1])
    if len(args) == 2 and args[0] == "escala":
        return escala(args[1])
    if len(args) == 3 and args[0] == "comparar":
        planilha = json.loads(gzip.decompress(open(args[1], "rb").read()))
        resumo(planilha)
        nosso = ler_exporta(open(args[2], encoding="utf-8").read())
        for k, v in comparar(planilha, nosso["listagens"]).items():
            print(f"{k}: {v}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
