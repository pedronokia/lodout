"""Só leitura (31/12/2026, pergunta do usuário: "por que a gente insiste em
coletar item em falta?"). Quem a coleta busca, quem a fonte nunca traz e quanto
isso pesa no resultado. Sem rede e sem gravar nada. `manutencao-vm` ->
`itens-que-faltam`."""
import collections
import json
import sqlite3
import time

from lodout import fonte_csmarket as f, scan_store, scan_targets
from lodout.public_site import catalogo, itens_extras

AG = time.time()


def br(ts):
    return time.strftime("%d/%m %Hh%M", time.gmtime(ts - 10800)) if ts else "-"


ciclos = scan_store.load_historico_ciclos()
print("== CICLOS")
for c in ciclos[-20:]:
    print(br(c["ts"]), scan_store.resultado_do_ciclo(c), json.dumps(scan_store.contas_do_ciclo(c)), "falhas", len(c.get("falhas") or []))
R = {r["name"]: r for r in (scan_store.load_last_scan() or {}).get("results") or []}
L = f._carregar_listagens()
fixos = {n: c for c, ns in scan_targets.SCAN_BY_CATEGORY.items() if not c.startswith("Adesivos") for n in ns}
extras = {i["nome"]: i["categoria"] for i in itens_extras.ler().get("itens") or []}
u = next(c for c in reversed(ciclos) if c.get("sucesso"))
outros = {n: "novo" for n in list(R) + list(u.get("falhas") or []) if n not in fixos and n not in extras and (n in L)}
print("== ALVOS do ultimo ciclo", u.get("alvos"), "| fixos", len(fixos), "extras", len(extras), "outros na coleta", len(outros))
todos = {**outros, **extras, **fixos}
dias = collections.defaultdict(dict)
con = sqlite3.connect(f"file:{f._arq_livro_diario()}?mode=ro", uri=True, timeout=10)
for dia, nome, dados in con.execute("SELECT dia, nome, dados FROM livro"):
    d = json.loads(dados)
    if nome in todos and f.tem_preco(d, AG):
        dias[nome][dia] = d
por_dia = collections.Counter(d for v in dias.values() for d in v)
print("itens com preco por dia no livro:", sorted(por_dia.items()))
bons = {d for d, n in por_dia.items() if n >= 200}
print("dias bons (200+ itens):", len(bons))
cat = sqlite3.connect(f"file:{catalogo._caminho() if hasattr(catalogo, '_caminho') else ''}?mode=ro", uri=True) if hasattr(catalogo, "_caminho") else catalogo._conectar_leitura()
grupos = collections.defaultdict(list)
for n, categoria in todos.items():
    ok = len(set(dias[n]) & bons)
    l = L.get(n) or {}
    vendas = [x.get("vendas_24h") for x in dias[n].values() if x.get("vendas_24h") is not None]
    media = sum(vendas) / len(vendas) if vendas else None
    q = cat.execute("SELECT a_venda, atualizado_em FROM itens WHERE nome=?", (n,)).fetchone()
    g = "nunca" if not dias[n] else "raro (<50% dos dias bons)" if ok < len(bons) * .5 else "normal"
    grupos[g].append((n, categoria, ok, media, l.get("anuncios"), l.get("disponivel"), br(l.get("ts")), q and q[0], q and br(q[1]), "fixo" if n in fixos else "extra" if n in extras else "novo", n in R))
for g, v in grupos.items():
    print("== GRUPO", g, len(v), collections.Counter(x[1] for x in v).most_common())
    if g != "normal":
        for x in sorted(v): print("  ", x)
med = [x for x in grupos["normal"] if x[3] is not None]
print("== DEMANDA (media de vendas por dia, itens que vem)")
for teto in (1, 3, 5, 10, 50): print("  menos de", teto, "vendas/dia:", sum(x[3] < teto for x in med), "de", len(med))
for x in sorted(med, key=lambda x: x[3])[:40]: print("  ", round(x[3], 1), x[0], x[1], "anuncios", x[4], x[9])
print("== ESPERA", len(json.loads((__import__('pathlib').Path(f._paths.DATA_DIR) / "scan_sem_anuncio.json").read_text() or "{}")))
e = f._ler_estado(); print({k: e.get(k) for k in ("fonte_parada", "ultimo_ciclo", "ultima_rodada_faltantes")})
