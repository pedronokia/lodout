"""Gera `lodout/tradeup_raros.json`: o sorteio raro (faca/luva) de cada
coleção, para o trade-up de 5 Ocultos.

Rodar FORA da VM de produção (o parser lê o items_game inteiro), depois de
um update do jogo ou de uma caixa nova, e DEPOIS de `gerar_base_tradeup.py`
(o nome da caixa é ligado à coleção pela base):

    python scripts/gerar_raros_tradeup.py       # baixa jogo + conjunto
    python scripts/gerar_raros_tradeup.py --items-game items_game.txt \\
        --crates crates.json --skins skins.json --commit <sha>

Fontes: lista de raros por coleção, StatTrak e float do jogo
(GameTracking-CS2); conteúdo de cada lista do conjunto comunitário
ByMykel/CSGO-API (licença MIT). Divergências são impressas e gravadas no
campo `divergencias`; nada é sobrescrito em silêncio. Nenhuma consulta à
Steam.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from lodout import gamedata, tradeup_raros_extrair as ext  # noqa: E402
from lodout._paths import atomic_write_text  # noqa: E402

DESTINO = RAIZ / "lodout" / "tradeup_raros.json"
BASE = RAIZ / "lodout" / "tradeup_base.json"


def _baixar(url: str) -> str:
    code, body = gamedata._http_get(url, timeout=120.0)
    if code != 200 or not body:
        raise SystemExit(f"download falhou ({code}): {url}")
    return body


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--items-game")
    ap.add_argument("--crates")
    ap.add_argument("--skins")
    ap.add_argument("--commit", default="")
    ap.add_argument("--saida", default=str(DESTINO))
    args = ap.parse_args(argv)

    items = (Path(args.items_game).read_text(encoding="utf-8-sig")
             if args.items_game else _baixar(gamedata._RAW_URL.format(
                 ref="master", path=gamedata._ITEMS_PATH)))
    crates_txt = (Path(args.crates).read_text(encoding="utf-8")
                  if args.crates else _baixar(ext.URL_CONJUNTO.format(arquivo="crates.json")))
    skins_txt = (Path(args.skins).read_text(encoding="utf-8")
                 if args.skins else _baixar(ext.URL_CONJUNTO.format(arquivo="skins.json")))
    commit = args.commit
    if not commit and not args.items_game:
        commits = gamedata.fetch_recent_commits(1)
        commit = commits[0]["sha"] if commits else ""

    base = json.loads(BASE.read_text(encoding="utf-8"))
    dados, diag = ext.extrair(
        items, json.loads(crates_txt), json.loads(skins_txt), base,
        commit=commit, gerado_em=time.strftime("%Y-%m-%d", time.gmtime()),
        hashes={"crates.json": ext._sha(crates_txt),
                "skins.json": ext._sha(skins_txt),
                "items_game.txt": ext._sha(items)})
    texto = json.dumps(dados, ensure_ascii=False, separators=(",", ":")) + "\n"
    atomic_write_text(args.saida, texto)
    print(f"{args.saida}: {len(texto.encode('utf-8'))} bytes")
    print(json.dumps(ext.resumo(dados), ensure_ascii=False, indent=1))
    for k, v in diag.items():
        print(f"  {k}: {len(v)}")
        for x in v[:12]:
            print(f"    {x}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
