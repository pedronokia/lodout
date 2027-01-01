"""Post da semana (01/01/2027, pedido do usuário: "Montar a divulgação").

Lê as maiores altas e quedas de 7 dias na página pública /mercado e grava numa
pasta: 2 imagens (1080 x 1350), 1 vídeo curto (1080 x 1920) e os textos.
Não publica em lugar nenhum. Roda FORA da VM: usa Playwright e ffmpeg.

    python scripts/post_semana.py PASTA [--so-imagens]

Regras: plans/pending/agente-da-divulgacao.md. Todo número sai do site.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import html
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

SITE = "https://lodout.com"
_ESTATICO = Path(__file__).resolve().parents[1] / "lodout" / "public_site" / "static"
_CHROMIUM = "/opt/pw-browsers/chromium"
IDADE_MAX_DIAS = 3
QPS, DURACAO_MS = 24, 15000
_CORES = {"consumer": "#b0c3d9", "industrial": "#7fb2e6", "milspec": "#7d92ff", "restricted": "#a77bff",
          "classified": "#e66bf0", "covert": "#ff7676", "dourado": "#ecc25f"}


def _texto(pedaco: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", pedaco)).split())


def ler(pagina: str) -> dict:
    """{"ate": "01/01", "media": "+3,7%", "altas": [...], "quedas": [...]}"""
    ate = re.search(r"até (\d\d/\d\d)", _texto(pagina))
    media = re.search(r"Variação média em 7 dias:\s*([+\-−]?\d+(?:,\d+)?%)", _texto(pagina))
    itens = []
    for bloco in re.findall(r'<a class="mercado-item".*?</a>', pagina, flags=re.S):
        var = re.search(r"(Subiu|Caiu) ([\d,]+)% em 7 dias", bloco)
        if not var:
            continue
        nome = _texto(re.search(r'class="mercado-item-nome"[^>]*>(.*?)</span>\s*<span class="mercado-item-preco',
                                bloco, flags=re.S).group(1))
        base, _, desgaste = nome.partition(" (")
        itens.append({
            "nome": base, "desgaste": desgaste.rstrip(")"), "alta": var.group(1) == "Subiu", "pct": var.group(2),
            "preco": _texto(re.search(r'mercado-item-preco num">(.*?)</span>', bloco, flags=re.S).group(1)),
            "raridade": (re.search(r"raridade-(\w+)", bloco) or [None, ""])[1],
            "link": html.unescape(re.search(r'href="([^"]+)"', bloco).group(1)),
            "imagem": html.unescape((re.search(r'<img src="([^"]+)"', bloco) or [None, ""])[1]).split("&tam=")[0]})
    return {"ate": ate and ate.group(1), "media": media and media.group(1),
            "altas": [i for i in itens if i["alta"]][:5], "quedas": [i for i in itens if not i["alta"]][:5]}


def problema(d: dict, hoje: dt.date) -> "str | None":
    """Por que estes números não podem virar post; None se podem."""
    if not d["ate"] or len(d["altas"]) < 5 or len(d["quedas"]) < 3:
        return "a página Mercado não trouxe as listas de 7 dias"
    dia, mes = map(int, d["ate"].split("/"))
    ate = dt.date(hoje.year, mes, dia)
    if ate > hoje + dt.timedelta(days=1):
        ate = ate.replace(year=hoje.year - 1)
    if (hoje - ate).days > IDADE_MAX_DIAS:
        return f"os preços são de {d['ate']}: velhos demais para um post"
    return None


def textos(d: dict) -> "dict[str, str]":
    a, q = d["altas"], d["quedas"]

    def linha(i, n):
        return f"{n}. {i['nome']} ({i['desgaste']}): {'+' if i['alta'] else '-'}{i['pct']}%, {i['preco']}"

    criterio = f"Mercado da Steam, 7 dias até {d['ate']}, itens a partir de R$ 10."
    aviso = "Isso é o que já aconteceu, não é previsão."
    legenda = "\n".join([
        f"A {a[0]['nome']} subiu {a[0]['pct']}% em 7 dias. Você tinha alguma dessas?", "",
        "Mais subiram:", *(linha(i, n) for n, i in enumerate(a, 1)), "",
        "Mais caíram:", *(linha(i, n) for n, i in enumerate(q, 1)), "",
        f"{criterio} {aviso}", "", "Lista completa e de graça: lodout.com/mercado", "",
        "#cs2 #cs2skins #counterstrike2 #skinscs2 #cs2brasil"])
    grupo = "\n".join([
        f"Skins que mais subiram e caíram em 7 dias (até {d['ate']}):", "",
        "Subiram:", *(linha(i, n) for n, i in enumerate(a[:3], 1)), "", "Caíram:", *(linha(i, n) for n, i in enumerate(q[:3], 1)), "",
        f"{aviso} Lista completa: {SITE}/mercado"])
    return {"legenda.txt": legenda + "\n", "mensagem-para-grupos.txt": grupo + "\n"}


def _uri(dados: bytes, tipo: str) -> str:
    return f"data:{tipo};base64," + base64.b64encode(dados).decode()


def _baixar(caminho: str) -> bytes:
    alvo = urllib.parse.urljoin(SITE, caminho)
    if not alvo.startswith(SITE + "/"):
        raise ValueError("só o próprio site")
    with urllib.request.urlopen(urllib.request.Request(alvo, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
        return r.read()


def _sem_margem(dados: bytes) -> bytes:
    """Tira a borda transparente: a arma fica no maior tamanho que cabe inteiro."""
    import io

    from PIL import Image
    img = Image.open(io.BytesIO(dados)).convert("RGBA")
    caixa = img.getchannel("A").point(lambda a: 255 if a > 16 else 0).getbbox()
    saida = io.BytesIO()
    (img.crop(caixa) if caixa else img).save(saida, "PNG")
    return saida.getvalue()


def _estilo() -> str:
    fontes = "".join(
        f"@font-face{{font-family:{fam};font-weight:{peso};src:url({_uri((_ESTATICO / 'fonts' / arq).read_bytes(), 'font/woff2')})}}"
        for fam, peso, arq in (("T", 700, "barlow-condensed-latin-700-normal.woff2"),
                               ("N", 600, "barlow-semi-condensed-latin-600-normal.woff2"),
                               ("B", 500, "barlow-latin-500-normal.woff2"),
                               ("G", "100 900", "geist-latin.woff2")))
    return fontes + """
*{box-sizing:border-box;margin:0}body{width:1080px;background:#111217;color:#eceef4;font:500 32px B;overflow:hidden}
.tela{position:relative;width:1080px;padding:72px 72px 0;overflow:hidden;background:#111217}
.logo{display:block;height:58px}h1{font:700 118px/.94 T;text-transform:uppercase;color:#f6f7fb;letter-spacing:-.005em}
.sobe{color:#3ddc84}.cai{color:#ff6b68}.apoio{color:#9ca1b2;font-size:31px;line-height:1.35}
ol{list-style:none;padding:0;display:grid;gap:14px}
li{display:grid;grid-template-columns:190px 1fr auto;align-items:center;gap:28px;height:138px;padding:0 32px 0 20px;border-radius:16px;background:#1a1c24}
li img{width:180px;height:112px;object-fit:contain}.nome{font:600 43px/1.08 N;color:var(--c);white-space:nowrap}.longo{font-size:34px}
.sub{color:#9ca1b2;font-size:28px;margin-top:5px}.pct{font:700 50px G;letter-spacing:-.03em;font-variant-numeric:tabular-nums}
"""


def _itens(itens: "list[dict]") -> str:
    e = html.escape
    return "".join(
        f'<li class="linha" style="--c:{_CORES.get(i["raridade"], "#d6d9e4")}"><img src="{i["uri"]}" alt="">'
        f'<div><div class="nome{" longo" if len(i["nome"]) > 22 else ""}">{e(i["nome"])}</div><div class="sub">{e(i["desgaste"])} · {e(i["preco"])}</div></div>'
        f'<div class="pct {"sobe" if i["alta"] else "cai"}">{"+" if i["alta"] else "−"}{i["pct"]}%</div></li>'
        for i in itens)


def _pagina_imagem(d: dict, alta: bool, logo: str) -> str:
    itens = d["altas"] if alta else d["quedas"]
    titulo = ('As 5 skins que<br><span class="sobe">mais subiram</span>' if alta
              else 'As 5 skins que<br><span class="cai">mais caíram</span>')
    return f"""<style>{_estilo()}</style><div class="tela" style="height:1350px">
<img class="logo" src="{logo}"><h1 style="margin:42px 0 18px">{titulo}</h1>
<p class="apoio" style="margin-bottom:34px">Mercado da Steam, 7 dias até {d['ate']}</p><ol>{_itens(itens)}</ol>
<p class="apoio" style="position:absolute;left:72px;right:72px;bottom:58px;font-size:28px;display:flex;justify-content:space-between">
<span>A partir de R$ 10. Não é previsão.</span><b style="color:#eceef4">lodout.com</b></p></div>"""


def _pagina_video(d: dict, logo: str, caixa: str) -> str:
    top = d["altas"][0]
    # A lista entra do 5º para o 1º; o 1º é a skin da silhueta da abertura.
    altas = re.sub(r'class="linha"', "{}", _itens(d["altas"]))
    for n in range(5):
        altas = altas.replace("{}", f'class="linha entra" data-t="{2900 + (4 - n) * 850}"', 1)
    quedas = re.sub(r'class="linha"', "{}", _itens(d["quedas"][:3]))
    for n in range(3):
        quedas = quedas.replace("{}", f'class="linha entra" data-t="{9100 + (2 - n) * 600}"', 1)
    return f"""<style>{_estilo()}
.cena{{position:absolute;inset:0;padding:270px 72px 0;opacity:0}}h1{{font-size:134px}}ol{{gap:18px}}
li{{grid-template-columns:200px 1fr auto;height:164px}}.tela{{padding:0}}
.centro{{display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:0 90px 160px}}
</style><div class="tela" style="height:1920px">
<section class="cena centro" data-de="0" data-ate="2350"><img id="sombra" src="{top['uri']}" style="width:820px;height:520px;object-fit:contain;filter:brightness(0) drop-shadow(0 0 26px rgba(255,255,255,.34))">
<h1 style="margin-top:40px">Qual skin subiu<br><span class="sobe" style="font:700 190px/1.1 G;letter-spacing:-.045em">{top['pct']}%</span><br>em 7 dias?</h1></section>
<section class="cena" data-de="2350" data-ate="8400"><h1 style="margin-bottom:54px"><span class="sobe">Mais subiram</span><br>na semana</h1><ol>{altas}</ol></section>
<section class="cena" data-de="8400" data-ate="12300"><h1 style="margin-bottom:54px"><span class="cai">Mais caíram</span><br>na semana</h1><ol>{quedas}</ol></section>
<section class="cena centro" data-de="12300" data-ate="99999"><img src="{caixa}" style="width:330px"><img src="{logo}" style="height:96px;margin:36px 0 54px">
<h1 style="font-size:104px">A lista completa<br>é de graça</h1><p style="font:600 64px N;margin:40px 0 30px">lodout.com</p>
<p class="apoio">Mercado da Steam, 7 dias até {d['ate']}.<br>A partir de R$ 10. Não é previsão.</p></section></div><script>
const s=[],q={{fill:'both',easing:'cubic-bezier(.2,.8,.2,1)'}};
document.querySelectorAll('.cena').forEach(c=>{{const de=+c.dataset.de,ate=+c.dataset.ate;c.style.opacity=0;s.push(t=>{{c.style.opacity=t>=de&&t<ate?1:0}});
 if(de)s.push(a(c.querySelector('h1'),[{{opacity:0,transform:'translateY(46px)'}},{{opacity:1,transform:'none'}}],420,de))}});
function a(el,k,dur,delay){{const x=el.animate(k,{{...q,duration:dur,delay}});x.pause();return t=>{{x.currentTime=t}}}}
document.querySelectorAll('.entra').forEach(l=>{{const t=+l.dataset.t;s.push(a(l,[{{opacity:0,transform:'translateX(-90px)'}},{{opacity:1,transform:'none'}}],460,t))}});
const p=document.querySelector('.entra');s.push(a(p,[{{boxShadow:'0 0 0 0 rgba(61,220,132,0)'}},{{boxShadow:'0 0 0 5px rgba(61,220,132,.9)'}}],420,6750));
s.push(a(document.querySelector('#sombra'),[{{transform:'scale(.9)'}},{{transform:'scale(1.06)'}}],2350,0));
window.ir=t=>s.forEach(f=>f(t));ir(0);</script>"""


def _quadros(arquivo: str, pasta: str, quais: "list[int]") -> None:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        nav = p.chromium.launch(executable_path=_CHROMIUM)
        g = nav.new_page(viewport={"width": 1080, "height": 1920})
        g.goto(Path(arquivo).as_uri(), wait_until="load")
        g.evaluate("document.fonts.ready.then(()=>1)")
        for n in quais:
            g.evaluate("t=>ir(t)", n * 1000 / QPS)
            g.screenshot(path=f"{pasta}/{n:04d}.jpg", type="jpeg", quality=93)
        nav.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("pasta", type=Path)
    ap.add_argument("--so-imagens", action="store_true")
    args = ap.parse_args()
    d = ler(_baixar("/mercado").decode("utf-8"))
    motivo = problema(d, dt.datetime.now(dt.timezone(dt.timedelta(hours=-3))).date())
    if motivo:
        print("SEM POST:", motivo)
        return 1
    for i in d["altas"] + d["quedas"]:
        i["uri"] = _uri(_sem_margem(_baixar(i["imagem"])), "image/png")
    args.pasta.mkdir(parents=True, exist_ok=True)
    for nome, corpo in textos(d).items():
        (args.pasta / nome).write_text(corpo, encoding="utf-8")
    logo = _uri((_ESTATICO / "logo-relevo-96.webp").read_bytes(), "image/webp")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        nav = p.chromium.launch(executable_path=_CHROMIUM)
        g = nav.new_page(viewport={"width": 1080, "height": 1350})
        for n, alta in ((1, True), (2, False)):
            g.set_content(_pagina_imagem(d, alta, logo), wait_until="load")
            g.evaluate("document.fonts.ready.then(()=>1)")
            g.screenshot(path=str(args.pasta / f"imagem-{n}.png"))
        nav.close()
    if not args.so_imagens:
        quadros = args.pasta / "quadros"
        quadros.mkdir(exist_ok=True)
        arq = quadros / "video.html"
        arq.write_text("<!doctype html><meta charset=utf-8>" + _pagina_video(
            d, logo, _uri((_ESTATICO / "icon-512.png").read_bytes(), "image/png")), encoding="utf-8")
        total = QPS * DURACAO_MS // 1000
        with ProcessPoolExecutor(3) as ex:
            list(ex.map(_quadros, [str(arq)] * 3, [str(quadros)] * 3, [list(range(k, total, 3)) for k in range(3)]))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(QPS), "-i", str(quadros / "%04d.jpg"),
                        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-shortest", "-c:v", "libx264", "-crf", "18",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", str(args.pasta / "video.mp4")],
                       check=True)
        for f in quadros.iterdir():
            f.unlink()
        quadros.rmdir()
    print("PRONTO", args.pasta, "| até", d["ate"], "| altas", [(i["nome"], i["pct"]) for i in d["altas"]])
    return 0


if __name__ == "__main__":
    sys.exit(main())
