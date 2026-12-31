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
fora = json.dumps({"em": time.time(), "arquivos": arquivos, "nomes": nomes, "pontos": por_ts, "diario": diario},
                  ensure_ascii=False, separators=(",", ":")).encode()
z = base64.b64encode(gzip.compress(fora, 6)).decode()
print("bytes", len(fora), len(z), {k: len(json.dumps(v)) for k, v in arquivos.items()})
print("<<<PREVIA")
for i in range(0, len(z), 4000):
    print(z[i:i + 4000])
print("PREVIA>>>")
