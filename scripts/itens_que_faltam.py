"""Só leitura (01/01/2027, pedido do usuário: trocar os 9 itens que a fonte nunca
traz). Quem entraria no lugar, e o que cada um já tem guardado. Sem rede e sem
gravar nada. `manutencao-vm` -> `itens-que-faltam`."""
import collections
import json
import sqlite3
import time

from lodout import fonte_csmarket as f, fonte_steamdata as d, scan_store, scan_targets
from lodout.public_site import catalogo, itens_extras, worker

AG = time.time()
fixos = {n for c, ns in scan_targets.SCAN_BY_CATEGORY.items() if not c.startswith("Adesivos") for n in ns}
extras = {i["nome"] for i in itens_extras.ler().get("itens") or []}
dias = collections.defaultdict(dict)
con = sqlite3.connect(f"file:{f._arq_livro_diario()}?mode=ro", uri=True, timeout=10)
for dia, nome, dados in con.execute("SELECT dia, nome, dados FROM livro"):
    dados = json.loads(dados)
    if f.tem_preco(dados, AG):
        dias[nome][dia] = dados.get("vendas_24h")
nunca = sorted(n for n in fixos if not dias[n])
print("== NUNCA VIERAM", len(nunca), nunca)
# 01/01 (pedido do usuário: não puxar item sem anúncio): os que quase nunca vêm.
feitos = sorted({dia for v in dias.values() for dia in v})
alvos = {n for ns in worker._trocar_itens(worker._com_containers_novos(worker.categorias_padrao()), AG).values() for n in ns} | extras
segs = (d._ler(d._arq_precos()) or {}).get("itens") or {}
brutas = f._carregar_listagens()
print("== DIAS COM DADO", len(feitos), feitos[0], feitos[-1])
_novos = {n for ns in scan_targets.NO_LUGAR.values() for n in ns}
print("== CONTAGEM", {n: [r.get("seguidas"), round((AG - float(r.get("ultima") or 0)) / 3600)] for n, r in worker._carregar_sem_anuncio().items()})
for n in sorted(alvos - _novos, key=lambda n: (max(dias[n], default=""), len(dias[n])))[:16]:
    b = brutas.get(n) or {}
    print("RARO", n, "| veio", len(dias[n]), "dias, ultimo", max(dias[n], default="nunca"), "| anuncios na ultima", b.get("anuncios"), "ask", b.get("ask"), "disp", b.get("disponivel"),
          "| segunda", (segs.get(n) or {}).get("anuncios"), "| catalogo", (catalogo.item(n) or {}).get("a_venda"))
_hoje = {r["name"]: r for r in (scan_store.load_last_scan() or {}).get("results") or []}
_poucos = []
for n in alvos:
    nums = [x for x in ((brutas.get(n) or {}).get("anuncios"), (segs.get(n) or {}).get("anuncios")) if x is not None]
    if not nums or min(nums) <= 5 or "Karambit" in n or "Hand Wraps" in n:
        _poucos.append(n)
print("== POUCOS", len(_poucos), "de", len(alvos))
for n in sorted(_poucos):
    b, g, r = brutas.get(n) or {}, segs.get(n) or {}, _hoje.get(n) or {}
    serie = [(dia[5:], v) for dia, v in sorted(con.execute("SELECT dia, json_extract(dados,'$.anuncios') FROM livro WHERE nome=?", (n,)).fetchall())][-31:]
    print("POUCO", n, "| dias com preco", len(dias[n]), "de", len(feitos), "ultimo", max(dias[n], default="nunca"), "| principal", b.get("anuncios"), b.get("ask"), "| segunda", g.get("anuncios"), g.get("ask"),
          "| no site", r.get("price"), "sem dado novo", r.get("mantido_do_ciclo_anterior"), "| anuncios por dia", " ".join(str(v) for _, v in serie))
def _idade(ts): return None if not ts else round((AG - ts) / 3600, 1)
for n in ("★ Karambit | Fade (Factory New)", "★ Hand Wraps | Leather (Minimal Wear)", "★ Moto Gloves | Spearmint (Field-Tested)", "★ Karambit | Tiger Tooth (Factory New)"):
    b, g = brutas.get(n) or {}, segs.get(n) or {}
    ult = [(dia, json.loads(x)) for dia, x in con.execute("SELECT dia, dados FROM livro WHERE nome=? ORDER BY dia DESC LIMIT 12", (n,))]
    print("IDADE", n, "| principal h", _idade(b.get("ts")), "disp", b.get("disponivel"), "enc", b.get("encomendas"), "v24", b.get("vendas_24h"), "| segunda h", _idade(g.get("ts")), g.get("anuncios"), "v24", g.get("vendas_24h"),
          "| catalogo", (catalogo.item(n) or {}).get("a_venda"), "| livro ask", [(dia[5:], x.get("ask"), x.get("vendas_24h")) for dia, x in ult])
# A regra nova (worker._sem_anuncio_ha_dias), copiada: a VM ainda não a tem.
import logging
_logger, fonte_csmarket, fonte_steamdata = logging.getLogger("x"), f, d
d.guardados = lambda: {n: {**i, "busca_ts": d._ler(d._arq_precos()).get("ts")} for n, i in segs.items()}
_SEM_ANUNCIO_DADO_DIAS, _DIA_DE_TENTAR, _SEM_ANUNCIO_TETO = 7.0, 6, 0.1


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


print("== REGRA no worker:", hasattr(worker, "_sem_anuncio_ha_dias"), "| codigo no ar desde", time.strftime("%d/%m %Hh%M", time.gmtime(__import__("os").stat("/proc/1").st_ctime - 10800)))
print("== SAIRIAM amanha", sorted(_sem_anuncio_ha_dias(alvos, AG + 15 * 3600)), "de", len(alvos))
print("== SAIRIAM domingo", sorted(_sem_anuncio_ha_dias(alvos, AG + 39 * 3600)))
cob = f.itens_cobertos()
print("extras", len(extras), "sem preco ha 7 dias:", sorted(extras - cob))
v = sorted((sum(x for x in dias[n].values() if x is not None) / max(1, sum(x is not None for x in dias[n].values())), n) for n in extras if dias[n])
print("== VENDAS/DIA dos 100 extras: menor", v[:5], "| meio", v[len(v) // 2])
R = {r["name"]: r for r in (scan_store.load_last_scan() or {}).get("results") or []}
ja = set(fixos)
atual = {n for ns in worker._com_containers_novos(worker.categorias_padrao()).values() for n in ns} | extras
cand = [(n, c) for n, c in itens_extras._candidatos(ja, 260) if n not in atual]
seg = (d._ler(d._arq_precos()) or {}).get("itens") or {}
L = f._carregar_listagens()
hist = f._conectar() if False else sqlite3.connect(f"file:{f._arq_historico()}?mode=ro", uri=True, timeout=10)
print("== CANDIDATOS na ordem de anuncios")
for n, c in cand[:24]:
    it = catalogo.item(n) or {}
    r = R.get(n) or {}
    h = hist.execute("SELECT COUNT(*), MAX(dia) FROM vendas WHERE nome=?", (n,)).fetchone()
    print("  ", n, "|", c, "| R$", round(it.get("preco") or 0, 2), "| anuncios", it.get("a_venda"), "| nota hoje", r.get("score"), "fonte", r.get("fonte"),
          "volume", r.get("volume"), "fila", bool(r.get("book")), "pontos", (r.get("data_quality") or {}).get("n"), "| vendas guardadas", h, "| segunda", n in seg, "| listagem", bool(L.get(n)))
print("== CREDITOS restantes", f.creditos_restantes(), "parada", f.fonte_parada(), "| segunda", d.painel())
if hasattr(worker, "_trocar_itens"):
    print("== TROCA: worker no ar desde", time.strftime("%d/%m %Hh%M", time.gmtime(__import__("os").stat("/proc/1").st_ctime - 10800)))
    base = worker.categorias_padrao()
    a = {n for ns in base.values() for n in ns}
    hoje = {n for ns in worker._trocar_itens(base, AG).values() for n in ns}
    f.fonte_parada = lambda: None
    volta = {n for ns in worker._trocar_itens(base, AG).values() for n in ns}
    print("hoje: saem", len(a - hoje), "entram", len(hoje - a), "| com a fonte de volta: saem", len(a - volta), "entram", sorted(volta - a))
