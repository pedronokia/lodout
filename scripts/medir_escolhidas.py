"""Só leitura (01/01/2027, pergunta do usuário: "você separou as melhores?").
O que se sabe das 36 skins baratas: nota parcial, variação de 30 dias e quanto
falta para pagar a taxa. Sem rede, nada é gravado. `medir-escolhidas`."""
import sqlite3
from statistics import median

from lodout import fonte_skinstrack as sk, scan_store

NOMES = [
    "Desert Eagle | The Daily Deagle (Field-Tested)",
    "Desert Eagle | Mint Fan (Field-Tested)",
    "Glock-18 | Coral Bloom (Field-Tested)",
    "Five-SeveN | Fraise Crane (Field-Tested)",
    "USP-S | PC-GRN (Minimal Wear)",
    "Glock-18 | Ocean Topo (Factory New)",
    "Five-SeveN | Scrawl (Minimal Wear)",
    "P2000 | Lifted Spirits (Minimal Wear)",
    "USP-S | Royal Guard (Field-Tested)",
    "R8 Revolver | Banana Cannon (Field-Tested)",
    "Tec-9 | Rebel (Minimal Wear)",
    "Five-SeveN | Hybrid (Field-Tested)",
    "Five-SeveN | Sky Blue (Factory New)",
    "Desert Eagle | Blue Ply (Well-Worn)",
    "Glock-18 | Teal Graf (Field-Tested)",
    "UMP-45 | Warm Blooded (Field-Tested)",
    "MAC-10 | Light Box (Minimal Wear)",
    "MP5-SD | Liquidation (Minimal Wear)",
    "MAC-10 | Ensnared (Minimal Wear)",
    "MP7 | Just Smile (Field-Tested)",
    "MP5-SD | Picnic (Factory New)",
    "P90 | Reef Grief (Field-Tested)",
    "MAC-10 | Pipsqueak (Field-Tested)",
    "MAC-10 | Poplar Thicket (Minimal Wear)",
    "FAMAS | Yeti Camo (Field-Tested)",
    "M4A4 | Aeolian Dark (Factory New)",
    "G3SG1 | Dream Glade (Field-Tested)",
    "Galil AR | Connexion (Field-Tested)",
    "SG 553 | Cyberforce (Minimal Wear)",
    "SG 553 | Dragon Tech (Field-Tested)",
    "AK-47 | VariCamo Grey (Factory New)",
    "SSG 08 | Memorial (Minimal Wear)",
    "SG 553 | Danger Close (Field-Tested)",
    "Galil AR | Control (Field-Tested)",
    "AUG | Tom Cat (Field-Tested)",
    "M4A4 | Zubastick (Minimal Wear)"
]
R = {r["name"]: r for r in (scan_store.load_last_scan() or {}).get("results") or []}
con = sqlite3.connect(f"file:{sk._arq_historico()}?mode=ro", uri=True, timeout=10)
linhas = []
for n in NOMES:
    s = con.execute("SELECT p.dia, p.preco, p.encomenda, p.anuncios FROM pontos p JOIN nomes x ON x.id=p.item WHERE x.nome=? ORDER BY p.dia", (n,)).fetchall()
    r = R.get(n) or {}
    if len(s) < 8:
        linhas.append((-1, n, "pouco historico", len(s), r.get("score")))
        continue
    p = [x[1] for x in s]
    hoje, ini, meio = median(p[-3:]), median(p[:3]), median(p[len(p) // 2 - 1:len(p) // 2 + 2])
    linhas.append((r.get("score") or 0, n, "risco", r.get("pump_risk") if not isinstance(r.get("pump_risk"), dict) else r["pump_risk"].get("level"), "R$", round(hoje, 2), "30d %+.0f%%" % (100 * (hoje / ini - 1)),
                   "1a metade %+.0f%%" % (100 * (meio / ini - 1)), "2a %+.0f%%" % (100 * (hoje / meio - 1)), "max/min", round(max(p), 2), round(min(p), 2), "encomenda", s[-1][2] and round(s[-1][2], 2), "anuncios", s[-1][3], "no site", bool(r)))
for x in sorted(linhas, key=lambda x: -x[0]):
    print("==", *x)
notas = sorted(r["score"] for r in R.values() if r.get("score") is not None and 1 <= (r.get("price") or 0) < 5)
print("== todas de R$ 1 a 5 com nota:", len(notas), "mediana", notas and notas[len(notas) // 2], "| 70 ou mais", sum(x >= 70 for x in notas))
