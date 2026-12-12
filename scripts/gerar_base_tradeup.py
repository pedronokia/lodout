"""Gera `lodout/tradeup_base.json` a partir dos arquivos do jogo.

Rodar FORA da VM de produção (na sua máquina ou numa sessão de
desenvolvimento), depois de um update do jogo:

    python scripts/gerar_base_tradeup.py            # baixa do GameTracking-CS2
    python scripts/gerar_base_tradeup.py --items-game items_game.txt \
        --english csgo_english.txt --commit <sha>    # arquivos já baixados
    python scripts/gerar_base_tradeup.py --nomes nomes.txt   # + cobertura

`--nomes` é um arquivo com um nome de mercado por linha (por exemplo, os
itens do `/sitemap.xml` e do `/sitemap-catalogo.xml`); com ele, o script
imprime a cobertura (coleção, raridade e faixa de float) sem gravar nada
além da base. Nenhuma consulta à Steam.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from lodout import gamedata, tradeup_extrair  # noqa: E402
from lodout._paths import atomic_write_text  # noqa: E402

DESTINO = RAIZ / "lodout" / "tradeup_base.json"


def _baixar(path: str) -> str:
    code, body = gamedata._http_get(
        gamedata._RAW_URL.format(ref="master", path=path))
    if code != 200 or not body:
        raise SystemExit(f"download falhou ({code}): {path}")
    return body


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--items-game")
    ap.add_argument("--english")
    ap.add_argument("--commit", default="")
    ap.add_argument("--nomes", help="arquivo com nomes de mercado (cobertura)")
    ap.add_argument("--saida", default=str(DESTINO))
    args = ap.parse_args(argv)

    if args.items_game:
        items = Path(args.items_game).read_text(encoding="utf-8-sig")
    else:
        items = _baixar(gamedata._ITEMS_PATH)
    if args.english:
        english = Path(args.english).read_text(encoding="utf-8-sig")
    else:
        english = _baixar(gamedata._ENGLISH_PATH)
    commit = args.commit
    if not commit and not args.items_game:
        commits = gamedata.fetch_recent_commits(1)
        commit = commits[0]["sha"] if commits else ""

    base, diag = tradeup_extrair.extrair(
        items, english, commit=commit,
        gerado_em=time.strftime("%Y-%m-%d", time.gmtime()))
    texto = json.dumps(base, ensure_ascii=False, separators=(",", ":"),
                       sort_keys=False) + "\n"
    atomic_write_text(args.saida, texto)
    print(f"{args.saida}: {len(texto.encode('utf-8'))} bytes, "
          f"{len(base['colecoes'])} coleções, {len(base['skins'])} skins")
    for k, v in diag.items():
        print(f"  {k}: {len(v)}")
        for x in v[:12]:
            print(f"    {x}")

    if args.nomes:
        nomes = [n for n in Path(args.nomes).read_text(
            encoding="utf-8").splitlines() if n.strip()]
        cob = tradeup_extrair.cobertura(base, nomes)
        resumo = {k: (len(v) if isinstance(v, list) else v)
                  for k, v in cob.items()}
        print(json.dumps(resumo, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
