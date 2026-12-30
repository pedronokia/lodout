"""Só leitura (30/12, pedido do usuário): quantos itens ganhariam nota parcial
subindo o limite da expansão, e quanto isso pesa na VM. Roda por `manutencao-vm`
-> `simular-mais-notas`; nada é gravado e a rede fica bloqueada."""
import collections
import json
import re
import resource
import socket
import time

from lodout import expansao_skinstrack as e, fonte_skinstrack as f, recommendations, scan_engine, scan_store
from lodout.public_site import catalogo


def _sem_rede(*_a, **_k):
    raise OSError("rede bloqueada na simulação")


socket.socket.connect = _sem_rede
socket.create_connection = _sem_rede
f._gravar_estado = lambda *_a, **_k: None
f.atualizar_historico = lambda *_a, **_k: None

T0 = time.time()
MAX_S, MAX_MB = 20 * 60, 230   # o worker divide 512 MB com este processo


def mb():
    with open("/proc/self/status", encoding="utf-8") as a:
        return next(int(x.split()[1]) for x in a if x.startswith("VmRSS")) / 1024


def base(n):
    n = re.sub(r"★ |StatTrak™ |Souvenir ", "", n)
    return re.sub(r" \([^)]*\)$", "", n)


def visivel(r):
    return bool(recommendations.buy_candidates([r], limit=1))


scan = scan_store.load_last_scan() or {}
res = scan.get("results") or []
nucleo = {r["name"] for r in res if not r.get("expansao_skinstrack")}
atuais = {r["name"] for r in res if r.get("expansao_skinstrack")}
vis = [r for r in res if visivel(r)]
notas_vis = sorted((r.get("score") or 0 for r in vis), reverse=True)
skins_vis = {base(r["name"]) for r in vis}
bytes_atual = len(json.dumps([r for r in res if r.get("expansao_skinstrack")]))
print("HOJE: coleta", len(res), "| nucleo", len(nucleo), "| parciais", len(atuais), "| visiveis", len(vis),
      "| skins distintas", len(skins_vis), "| MB por mil parciais", round(bytes_atual / max(1, len(atuais)) / 1000, 2))
del res, vis, scan

dias = f.dias_por_item(1)
piso = 1.0 / float(catalogo.cambio() or 5.5)
conn = catalogo._conectar_leitura()
motivos = collections.Counter()
for nome, cat, av, preco in conn.execute("SELECT nome, categoria, a_venda, preco FROM itens"):
    if cat == "Adesivos":
        m = "adesivo"
    elif nome in nucleo:
        m = "já no núcleo"
    elif cat not in e._CATEGORIAS_PERMITIDAS:
        m = "cápsula fora da expansão"
    elif not preco or preco < piso:
        m = "menos de R$ 1"
    elif not dias.get(nome):
        m = "sem histórico guardado"
    elif dias[nome] < e._DIAS_MIN:
        m = "menos de 7 dias"
    elif int(av or 0) < e._MIN_ANUNCIOS[cat]:
        m = "poucos anúncios"
    else:
        m = "PODE TER NOTA"
        motivos["  " + cat] += 1
    motivos[m] += 1
conn.close()
del dias
print("CATALOGO:", dict(motivos.most_common()))

e._LIMITE_MAX = 20000
alvos = e.selecionar_alvos(nucleo, limite=5000)
hoje = {n for n, _ in e.selecionar_alvos(nucleo, limite=e.LIMITE_PADRAO)}
print("alvos com limite 5000:", len(alvos), "| com 1800:", len(hoje), "| iguais aos de hoje:", len(hoje & atuais))
ctx = f.preparar(baixar_se_preciso=False)
print("contexto:", len((ctx or {}).get("itens") or {}), "itens | memória", round(mb()), "MB")

novos = collections.defaultdict(list)
faltas, cats, falhou, tam, feitos = collections.Counter(), collections.Counter(), 0, 0, 0
t1 = time.time()
for nome, cat in alvos:
    if nome in atuais:
        continue
    if time.time() - T0 > MAX_S or mb() > MAX_MB:
        print("PAREI ANTES DO FIM: tempo", round(time.time() - T0), "s, memória", round(mb()), "MB")
        break
    feitos += 1
    try:
        r = scan_engine.scan_item(nome, category=cat, fonte="skinstrack", persistir_historico=False)
    except Exception as erro:
        r = None
        faltas["erro " + type(erro).__name__] += 1
    if not r:
        falhou += 1
        continue
    tam += len(json.dumps(r, default=str))
    faltas.update(recommendations.faltas_da_nota(r))
    novos["vis" if visivel(r) else "esc"].append((nome, r.get("score") or 0, (r.get("data_quality") or {}).get("n")))
    if visivel(r):
        cats[cat] += 1
dt = time.time() - t1
v = novos["vis"]
print("NOVOS avaliados:", feitos, "| sem resultado", falhou, "| visíveis", len(v), "| escondidos por alta", len(novos["esc"]))
print("tempo", round(dt), "s |", round(dt / max(1, feitos) * 1000), "ms por item | memória", round(mb()),
      "MB, pico", round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024), "MB | peso extra no arquivo", round(tam / 1e6, 2), "MB")
print("faltas:", dict(faltas), "| por categoria:", dict(cats))
print("skins distintas novas na lista:", len({base(n) for n, _, _ in v} - skins_vis))
fx = lambda L: {k: sum(1 for x in L if a <= x < b) for k, a, b in (("0-44", 0, 45), ("45-69", 45, 70), ("70-84", 70, 85), ("85+", 85, 999))}
print("notas hoje", fx(notas_vis), "| notas novas", fx([s for _, s, _ in v]))
for pos in (50, 100, 200):
    if len(notas_vis) >= pos:
        corte = notas_vis[pos - 1]
        print("acima da nota da posição", pos, "(", corte, "):", sum(1 for _, s, _ in v if s > corte), "novos")
d = sorted(x for _, _, x in v if x is not None)
if d:
    print("pontos de histórico dos novos: menor", d[0], "| meio", d[len(d) // 2], "| maior", d[-1])
print("maiores notas novas:", sorted(v, key=lambda x: -x[1])[:12])
