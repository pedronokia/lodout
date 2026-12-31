"""Só leitura (31/12/2026): imprime compactados os dados de MERCADO da última
coleta, para ver o site com números reais FORA da VM. Nada de contas, sessões,
SteamIDs, visitas nem chaves: só a lista abaixo."""
import base64
import gzip
import json
import sqlite3
import time

from lodout import _paths
from lodout.public_site import notas_historico as nh

D = _paths.DATA_DIR
arquivos = {}
for nome in ("scanner_last.json", "scan_historico.json", "rankings.json", "rodada_top.json",
             "csmarket/reserva.json", "cotacoes.json", "mercado/resumo.json"):
    p = D / nome
    if p.exists():
        arquivos[nome] = json.loads(p.read_text(encoding="utf-8"))
c = sqlite3.connect(f"file:{nh._caminho()}?mode=ro", uri=True, timeout=10)
nomes, idx, linhas = [], {}, []
for n, ts, s, pos, comp in c.execute("SELECT name, ts, score, position, completo FROM pontos ORDER BY ts, position"):
    if n not in idx:
        idx[n] = len(nomes)
        nomes.append(n)
    linhas.append((idx[n], ts, s, pos, comp))
diario = c.execute("SELECT day, name, price, score, motivos_json, ts FROM diario WHERE name IN (?,?)",
                   ("AK-47 | Redline (Field-Tested)", "Fracture Case")).fetchall()
por_ts = {}
for i, ts, s, pos, comp in linhas:
    por_ts.setdefault(ts, [comp, []])[1].append((i, s, pos))
# 31/12 (rodada de enxugamento): o que as páginas de item, Caixas e Cápsulas
# também leem -- histórico de preço, lojas, vendas por dia e catálogo -- só dos
# itens que aparecem nas capturas.
from lodout import signals
from lodout.public_site import caixa_conteudo as cc

res = (arquivos.get("scanner_last.json") or {}).get("results") or []
alvo = {r["name"] for r in res if " | " not in r.get("name", "")}
alvo |= {it["name"] for d in (7, 30, 90) for it in nh.ranking_consistente(d)["itens"][:20]}
alvo |= {r["name"] for r in res if r.get("name", "").startswith("AK-47 | Ice Coaled")}
corte = time.time() - 100 * 86400
hist = {n: [p for p in signals.load_item_history(n) if p.get("ts", 0) >= corte] for n in alvo}


def linhas_de(arq, sql, nomes_):
    if not (D / arq).exists():
        return []
    con = sqlite3.connect(f"file:{D / arq}?mode=ro", uri=True, timeout=10)
    nomes_, saida = sorted(nomes_), []
    for i in range(0, len(nomes_), 400):
        lote = nomes_[i:i + 400]
        saida += con.execute(sql.format(",".join("?" * len(lote))), lote).fetchall()
    con.close()
    return saida


from lodout import tradeup_base, tradeup_raros
sid = cc._colecao_da_caixa("Fracture Case")
conteudo = {m for n, d in tradeup_base.carregar()["skins"].items() if sid in (d.get("col") or {})
            for m in cc._nomes_de_mercado(n)}
conteudo |= {m for e in tradeup_raros.sorteio(sid) or []
             for m in cc._nomes_de_mercado(e["nome"], e["float_max"] is not None)}
cat = alvo | conteudo | {"★ Karambit | Doppler (Factory New)", "Sticker | Crown (Foil)"}
extra = {
    "historico": hist,
    "lojas": linhas_de("lojas/precos.sqlite3", "SELECT loja, nome, usd, anuncios, ts FROM preco WHERE nome IN ({})", cat),
    "catalogo": linhas_de("catalogo.sqlite3", "SELECT nome, nome_pt, busca, preco, a_venda, categoria, raridade, exterior, versao, icon, atualizado_em, fonte_preco FROM itens WHERE nome IN ({})", cat),
    "vendas": linhas_de("csmarket/historico.sqlite3", "SELECT nome, dia, mediana, volume FROM vendas WHERE dia >= '2026-11-15' AND nome IN ({})", {"Fracture Case", "AK-47 | Ice Coaled (Field-Tested)"}),
}
p = D / "catalogo_cambio.json"
if p.exists():
    arquivos["catalogo_cambio.json"] = json.loads(p.read_text(encoding="utf-8"))
fora = json.dumps({"em": time.time(), "arquivos": arquivos, "nomes": nomes, "pontos": por_ts, "diario": diario, "extra": extra},
                  ensure_ascii=False, separators=(",", ":")).encode()
z = base64.b64encode(gzip.compress(fora, 6)).decode()
print("bytes", len(fora), len(z), {k: len(json.dumps(v)) for k, v in arquivos.items()})
print("<<<PREVIA")
for i in range(0, len(z), 4000):
    print(z[i:i + 4000])
print("PREVIA>>>")
