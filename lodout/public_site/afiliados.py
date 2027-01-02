"""Links de afiliados para lojas parceiras e contador anônimo de cliques.

Cada loja parceira só aparece no site quando a variável de ambiente
correspondente (`LODOUT_AFILIADO_*`) está preenchida. Sem nenhuma variável
definida, o bloco não é renderizado e a rota `/ir/<slug>` responde 404.

O contador de cliques segue a mesma filosofia de `buscas.py` e `visits.py`:
nenhum dado pessoal por visitante, apenas totais agregados por parceiro,
por dia (últimos 90 dias) e por item (até 200 itens mais clicados), gravados
com escrita atômica em `DATA_DIR/afiliados_cliques_pessoas.json`.

O arquivo antigo (`afiliados_cliques.json`, 05 a 28/12) fica guardado e não
soma mais: os 116.972 cliques dele eram quase todos de robô (quatro lojas com
o mesmo total e o item mais clicado com 25). Robô levado à loja com o código
de afiliado parece clique falso, então `/ir/<slug>` só segue direto com
`clique_de_pessoa`; o resto vê a página com o botão "Continuar para a loja".
"""
from __future__ import annotations

import contextlib
import json
import re
import threading
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, quote, urlencode, urlparse

from lodout import _paths
from lodout._ambiente import ambiente
from lodout._paths import atomic_write_text, load_json_record
from lodout.public_site import visits

try:
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None

_CAP_ITENS = 200
_CAP_DIAS = 90
_MAX_CODIGO = 64
_MAX_ITEM = 160
_LOCK = threading.Lock()
_RE_CONTROLE = re.compile(r"[\x00-\x1f\x7f]")

# Lista fixa de lojas parceiras aceitas (allowlist fechada — impede open
# redirect em `/ir/<slug>`). Ordem de exibição na página do item.
PARCEIROS: tuple[dict, ...] = (
    {
        "slug": "dashskins",
        "nome": "DashSkins",
        "env": "AFILIADO_DASHSKINS",
        "env_cupom": "AFILIADO_DASHSKINS_CUPOM",
        "resumo": "Loja brasileira com pagamento via PIX",
        "base_url": "https://dashskins.com.br/",
        "param_item": "search",
        "param_ref": "ref",
        "params_fixos": {},
    },
    {
        "slug": "neshastore",
        "nome": "NeshaStore",
        "env": "AFILIADO_NESHASTORE",
        "env_cupom": "AFILIADO_NESHASTORE_CUPOM",
        "resumo": "Loja brasileira com pagamento via PIX",
        "base_url": "https://neshastore.com/",
        "param_item": "search",
        "param_ref": "ref",
        "params_fixos": {},
    },
    {
        "slug": "csfloat",
        # Símbolo oficial que a própria loja usa como ícone do site (07/12).
        "logo": "lojas/csfloat.png",
        "nome": "CSFloat",
        "env": "AFILIADO_CSFLOAT",
        "env_cupom": None,
        "resumo": "Mercado entre jogadores, com taxa reduzida",
        "base_url": "https://csfloat.com/search",
        "param_item": "market_hash_name",
        "param_ref": "ref",
        "params_fixos": {"sort_by": "lowest_price", "type": "buy_now"},
    },
    {
        "slug": "skinport",
        # Símbolo oficial que a própria loja usa como ícone do site (07/12).
        "logo": "lojas/skinport.svg",
        "nome": "Skinport",
        "env": "AFILIADO_SKINPORT",
        "env_cupom": None,
        "resumo": "Sem taxa para quem compra",
        "base_url": "https://skinport.com/market",
        "param_item": "search",
        "param_ref": "r",
        "params_fixos": {},
    },
    {
        "slug": "tradeit",
        # Símbolo oficial que a própria loja usa como ícone do site (07/12).
        "logo": "lojas/tradeit.svg",
        "nome": "Tradeit",
        "env": "AFILIADO_TRADEIT",
        "env_cupom": None,
        "resumo": "Compra e troca com entrega imediata",
        "base_url": "https://tradeit.gg/csgo/store",
        # Lida em 02/01/2027: bônus e comissão só valem na página de trocas.
        "url_trocas": "https://tradeit.gg/csgo/trade",
        "param_item": "search",
        "param_ref": "aff",
        "params_fixos": {},
    },
    {
        "slug": "dmarket",
        # Símbolo oficial que a própria loja usa como ícone do site (07/12).
        "logo": "lojas/dmarket.svg",
        "nome": "DMarket",
        "env": "AFILIADO_DMARKET",
        "env_cupom": None,
        "resumo": "Mercado global de skins",
        "base_url": "https://dmarket.com/ingame-items/item-list/csgo-skins",
        "param_item": "title",
        "param_ref": "ref",
        "params_fixos": {},
    },
    {
        # 29/12, pedido do usuário. A comissão vem só da venda na hora (painel
        # dele) e a loja não divulga a porcentagem. O link de indicação abre a
        # página inicial: não achamos como juntar o código e a skin.
        "slug": "skinscom",
        "logo": "lojas/skinscom.svg",
        "nome": "Skins.com",
        "env": "AFILIADO_SKINSCOM",
        "env_cupom": None,
        "resumo": "Compra e vende skins, com venda na hora",
        "base_url": "https://skins.com/",
        "url_codigo": "https://skins.com/r/{codigo}",
        "param_item": "",
        "param_ref": "ref",
        "params_fixos": {},
        "abre_inicio": True,
        "compra_de_voce": True,
    },
    # Site de abertura de caixas NÃO entra (Key-Drop saiu em 28/12, com o ok do
    # usuário): é jogo de azar, e a Transparência diz que parceira vende skins.
)

_PARCEIROS_POR_SLUG: dict[str, dict] = {p["slug"]: p for p in PARCEIROS}


def _caminho_padrao() -> Path:
    return Path(_paths.DATA_DIR) / "afiliados_cliques_pessoas.json"


def clique_de_pessoa(cabecalhos) -> bool:
    """True se o pedido tem os sinais que o navegador põe num clique em link
    do próprio site. Nenhuma página consegue forjar os `Sec-Fetch-*`; um
    programa consegue, mas o robô comum que só segue links não os manda.

    Fonte (MDN browser-compat-data, lida em 28/12): Chrome 76+ e Firefox 90+
    mandam `Sec-Fetch-Site` e `Sec-Fetch-User: ?1`; o Safari manda só o
    primeiro (16.4+), e por isso não se exige o segundo dele (nem dos
    navegadores do iPhone, que são Safari por dentro)."""
    if (cabecalhos.get("Sec-Fetch-Site") != "same-origin"
            or cabecalhos.get("Sec-Fetch-Mode") != "navigate"):
        return False
    ua = cabecalhos.get("User-Agent") or ""
    if visits.eh_robo(ua):
        return False
    if cabecalhos.get("Sec-Fetch-User") == "?1":
        return True
    # Clique refeito pelo service worker antigo do próprio site (visto no
    # Chromium em 28/12): sem o User e com `Sec-Fetch-Dest: empty`.
    if cabecalhos.get("Sec-Fetch-Dest") == "empty":
        return True
    return "AppleWebKit" in ua and not re.search(r"Chrom(e|ium)/|Firefox/", ua)


def _limpar_texto(valor: "str | None", limite: int) -> str:
    if not valor:
        return ""
    limpo = _RE_CONTROLE.sub("", str(valor)).strip()
    return limpo[:limite]


def _extrair_codigo(valor: "str | None", param_ref: str) -> str:
    """Aceita tanto o código puro (`nokia`) quanto a URL inteira copiada do
    painel do parceiro (`https://tradeit.gg/?aff=nokia`,
    `https://dmarket.com?ref=ABC`, `https://skinport.com/r/abc`)."""
    bruto = _limpar_texto(valor, 256)
    if not bruto:
        return ""
    if bruto.lower().startswith(("http://", "https://")):
        parsed = urlparse(bruto)
        qs = parse_qs(parsed.query)
        candidatos = (param_ref, "ref", "aff", "r", "code", "cupom")
        for chave in candidatos:
            valores = qs.get(chave)
            if valores and valores[0].strip():
                return _limpar_texto(valores[0], _MAX_CODIGO)
        # Formato curto com código no caminho (ex.: https://skinport.com/r/abc)
        partes = [p for p in parsed.path.split("/") if p]
        if len(partes) == 2 and partes[0].lower() in ("r", "ref", "aff"):
            return _limpar_texto(partes[1], _MAX_CODIGO)
        return ""
    return bruto[:_MAX_CODIGO]


def _config_parceiro(spec: dict) -> "dict | None":
    """Devolve o parceiro pronto se tiver código de afiliado ou cupom ativo."""
    codigo = _extrair_codigo(ambiente(spec["env"]), spec["param_ref"])
    cupom = (
        _limpar_texto(ambiente(spec["env_cupom"]), _MAX_CODIGO)
        if spec.get("env_cupom")
        else ""
    )
    if not codigo and not cupom:
        return None
    return {
        "slug": spec["slug"],
        "nome": spec["nome"],
        "resumo": spec["resumo"],
        "logo": spec.get("logo", ""),
        "codigo": codigo,
        "cupom": cupom,
        "env": "LODOUT_" + spec["env"],
        "abre_inicio": bool(spec.get("abre_inicio")),
        "compra_de_voce": bool(spec.get("compra_de_voce")),
    }


def ativos() -> list[dict]:
    """Parceiros configurados no ambiente atual (na ordem de exibição)."""
    saida = []
    for spec in PARCEIROS:
        cfg = _config_parceiro(spec)
        if cfg is not None:
            saida.append(cfg)
    return saida


def com_busca_por_item() -> list[dict]:
    """Parceiros cujo link abre a busca do item. Quem só abre a página inicial
    fica fora dos atalhos "Ver a skin X na loja Y" (Comparar, Favoritos)."""
    return [p for p in ativos() if not p.get("abre_inicio")]


def loja_que_compra() -> "dict | None":
    """Parceiro que compra a skin na hora (bloco da conta, 29/12)."""
    return next((p for p in ativos() if p.get("compra_de_voce")), None)


def links_do_item(item_name: str) -> list[dict]:
    """Lista de parceiros ativos para exibir na página de um item."""
    nome_limpo = _limpar_texto(item_name, _MAX_ITEM)
    if not nome_limpo:
        return []
    return ativos()


def nome_da_loja(slug: str) -> str:
    return _PARCEIROS_POR_SLUG[(slug or "").strip().lower()]["nome"]


def destino_parceiro(slug: str, item_name: str = "", pagina: str = "") -> "str | None":
    """Monta a URL final de redirecionamento de um parceiro ativo.

    Retorna None se o slug não estiver na allowlist ou não estiver ativado
    no ambiente — evita qualquer possibilidade de open redirect.
    """
    spec = _PARCEIROS_POR_SLUG.get((slug or "").strip().lower())
    if spec is None:
        return None
    cfg = _config_parceiro(spec)
    if cfg is None:
        return None
    if spec.get("url_codigo") and cfg["codigo"]:
        return spec["url_codigo"].format(codigo=quote(cfg["codigo"], safe=""))
    if pagina == "trocas" and spec.get("url_trocas") and cfg["codigo"]:
        return f"{spec['url_trocas']}?{urlencode({spec['param_ref']: cfg['codigo']})}"
    params: dict[str, str] = dict(spec.get("params_fixos") or {})
    nome_limpo = _limpar_texto(item_name, _MAX_ITEM)
    if nome_limpo and spec.get("param_item"):
        params[spec["param_item"]] = nome_limpo
    if cfg["codigo"]:
        params[spec["param_ref"]] = cfg["codigo"]
    if not params:
        return spec["base_url"]
    return f"{spec['base_url']}?{urlencode(params)}"


@contextlib.contextmanager
def _lock_arquivo(alvo: Path):
    """Serializa leitura-modificação-escrita entre threads e workers."""
    with _LOCK:
        if fcntl is None:  # pragma: no cover
            yield
            return
        lock_path = Path(f"{alvo}.lock")
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        with open(lock_path, "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)


def _carregar_dados(p: Path) -> dict:
    bruto = load_json_record(p, {})
    if not isinstance(bruto, dict):
        bruto = {}
    return {
        "total": int(bruto.get("total", 0) or 0),
        "por_parceiro": dict(bruto.get("por_parceiro") or {})
        if isinstance(bruto.get("por_parceiro"), dict) else {},
        "por_dia": dict(bruto.get("por_dia") or {})
        if isinstance(bruto.get("por_dia"), dict) else {},
        "por_item": dict(bruto.get("por_item") or {})
        if isinstance(bruto.get("por_item"), dict) else {},
        "barrados": int(bruto.get("barrados", 0) or 0),
        "pelo_botao": int(bruto.get("pelo_botao", 0) or 0),
    }


def registrar_barrado(path: "Path | str | None" = None) -> None:
    """Soma 1 pedido que parou na página do botão (só o total)."""
    p = Path(path) if path is not None else _caminho_padrao()
    with _lock_arquivo(p):
        dados = _carregar_dados(p)
        dados["barrados"] += 1
        try:
            atomic_write_text(p, json.dumps(dados, ensure_ascii=False))
        except OSError:
            pass


def registrar_clique(
    slug: str,
    item_name: str = "",
    path: "Path | str | None" = None,
    hoje: "date | None" = None,
    pelo_botao: bool = False,
) -> None:
    """Soma 1 clique anônimo para um parceiro conhecido."""
    slug_limpo = (slug or "").strip().lower()
    if slug_limpo not in _PARCEIROS_POR_SLUG:
        return
    p = Path(path) if path is not None else _caminho_padrao()
    dia_iso = (hoje or date.today()).isoformat()
    nome_limpo = _limpar_texto(item_name, _MAX_ITEM)
    with _lock_arquivo(p):
        dados = _carregar_dados(p)
        dados["total"] = int(dados["total"]) + 1
        dados["pelo_botao"] += int(pelo_botao)
        dados["por_parceiro"][slug_limpo] = int(
            dados["por_parceiro"].get(slug_limpo, 0)
        ) + 1
        dados["por_dia"][dia_iso] = int(dados["por_dia"].get(dia_iso, 0)) + 1
        if len(dados["por_dia"]) > _CAP_DIAS:
            dias_recentes = sorted(dados["por_dia"].keys())[-_CAP_DIAS:]
            dados["por_dia"] = {d: dados["por_dia"][d] for d in dias_recentes}
        if nome_limpo:
            dados["por_item"][nome_limpo] = int(
                dados["por_item"].get(nome_limpo, 0)
            ) + 1
            if len(dados["por_item"]) > _CAP_ITENS:
                topo = sorted(
                    dados["por_item"].items(), key=lambda kv: (-kv[1], kv[0])
                )[:_CAP_ITENS]
                dados["por_item"] = dict(topo)
        try:
            atomic_write_text(p, json.dumps(dados, ensure_ascii=False))
        except OSError:
            pass


def resumo_admin(
    path: "Path | str | None" = None,
    hoje: "date | None" = None,
    limite_itens: int = 10,
) -> dict:
    """Resumo agregado de parceiros ativos e cliques para o `/admin`."""
    p = Path(path) if path is not None else _caminho_padrao()
    dados = _carregar_dados(p)
    ref_hoje = hoje or date.today()
    corte_7d = (ref_hoje - timedelta(days=6)).isoformat()
    corte_30d = (ref_hoje - timedelta(days=29)).isoformat()
    ultimos_7d = 0
    ultimos_30d = 0
    for dia_iso, qtd in dados["por_dia"].items():
        if not isinstance(dia_iso, str):
            continue
        q = int(qtd or 0)
        if dia_iso >= corte_30d:
            ultimos_30d += q
        if dia_iso >= corte_7d:
            ultimos_7d += q
    por_parceiro = sorted(
        (
            (
                _PARCEIROS_POR_SLUG[s]["nome"]
                if s in _PARCEIROS_POR_SLUG else s,
                int(q or 0),
            )
            for s, q in dados["por_parceiro"].items()
            if int(q or 0) > 0
        ),
        key=lambda kv: (-kv[1], kv[0]),
    )
    por_item = sorted(
        (
            (nome, int(q or 0))
            for nome, q in dados["por_item"].items()
            if int(q or 0) > 0
        ),
        key=lambda kv: (-kv[1], kv[0]),
    )[:limite_itens]
    return {
        "ativos": ativos(),
        "envs_disponiveis": ["LODOUT_" + spec["env"] for spec in PARCEIROS],
        "total": int(dados["total"]),
        "ultimos_7d": ultimos_7d,
        "ultimos_30d": ultimos_30d,
        "por_parceiro": por_parceiro,
        "por_item": por_item,
        "barrados": dados["barrados"],
        "pelo_botao": dados["pelo_botao"],
    }
