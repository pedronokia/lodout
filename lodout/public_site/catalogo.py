"""Catálogo amplo: todo o mercado de CS2 com o preço do dia, sem nota.

Plano: `plans/archive/catalogo-grande.md` (2026-11-14). O site dá nota a
~180 itens (precisa do histórico de cada um, 2 consultas por item). O
catálogo cobre o resto -- skins em todos os desgastes, caixas, cápsulas e
adesivos -- pela busca do Mercado da Steam, que traz até 100 itens por
consulta com menor preço, quantidade à venda, imagem, cor de raridade e
tipo. Quem visita acha qualquer item; a nota continua só onde há histórico.

Quem consulta a Steam é só o worker (`varrer`), no tempo livre entre as
rodadas, devagar e parando no primeiro bloqueio. O site só lê o SQLite.

Também concentra as regras de nome que o site e o catálogo dividem:
desgaste ("exterior"), versão (StatTrak™/Souvenir) e o texto de busca
(inglês + português, sem acento, com sinônimos).
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
import threading
import time
import unicodedata
from collections import OrderedDict
from pathlib import Path

from lodout import _paths
from lodout.localization import localize_name

_logger = logging.getLogger(__name__)

# ── Regras de nome (compartilhadas com server.py) ────────────────────

# Valor curto na URL -> (texto no nome de mercado, rótulo no site).
EXTERIORES = {
    "fn": ("(Factory New)", "Nova de Fábrica"),
    "mw": ("(Minimal Wear)", "Pouco Usada"),
    "ft": ("(Field-Tested)", "Testada em Campo"),
    "ww": ("(Well-Worn)", "Bem Desgastada"),
    "bs": ("(Battle-Scarred)", "Veterana de Guerra"),
}
VERSOES = {
    "normal": "Normal",
    "stattrak": "StatTrak™",
    "souvenir": "Souvenir",
}


def exterior_do_item(nome: str) -> "str | None":
    for chave, (sufixo, _rotulo) in EXTERIORES.items():
        if nome.endswith(sufixo):
            return chave
    return None


def versao_do_item(nome: str) -> str:
    if "StatTrak" in nome:
        return "stattrak"
    if nome.startswith("Souvenir "):
        return "souvenir"
    return "normal"


def texto_busca(texto: str) -> str:
    """Minúsculo, sem acento e sem hífen: "Cápsula" casa com "capsula" e
    "AK-47" com "ak47"."""
    if texto.isascii():
        return texto.lower().replace("-", "")
    sem_acento = "".join(
        ch for ch in unicodedata.normalize("NFKD", texto)
        if not unicodedata.combining(ch))
    return sem_acento.lower().replace("-", "")


# Palavras dos nomes em inglês que ficam sem tradução no site (cápsulas,
# adesivos, facas e luvas aparecem com o nome original): quem digita em
# português também acha ("capsula copenhagen" -> "Copenhagen 2024 Legends
# Sticker Capsule", "faca karambit" -> "★ Karambit | ...").
SINONIMOS_BUSCA = {
    "capsule": "capsula",
    "sticker": "adesivo",
    "autograph": "autografo",
    "case": "caixa",
    "gloves": "luvas",
    "hand wraps": "luvas faixas",
    "knife": "facas",
    "karambit": "facas",
    "bayonet": "facas",
    "shadow daggers": "facas adagas",
}


# Nomes em português dos tipos de faca e luva (bloco 86, 04/12): "faca
# borboleta" dava zero resultado, porque o nome fica em inglês no site.
# Palavra digitada (sem acento) -> trecho do nome da Steam. Vale nos dois
# sentidos: entra no texto pesquisável (itens com nota e itens novos do
# catálogo) e, na consulta, procura também o trecho em inglês -- assim os
# itens já gravados no banco, com o texto antigo, também aparecem.
NOMES_PT_BUSCA = {
    "borboleta": "butterfly knife",
    "baioneta": "bayonet",
    "canivete": "flip knife",
    "cacador": "huntsman knife",
    "estilete": "stiletto knife",
    "garra": "talon knife",
    "navalha": "navaja knife",
    "classica": "classic knife",
    "sobrevivencia": "survival knife",
    "nomade": "nomad knife",
    "esqueleto": "skeleton knife",
    "adaga": "shadow daggers",
    "adagas": "shadow daggers",
    "esportiva": "sport gloves",
    "esportivas": "sport gloves",
    "motorista": "driver gloves",
    "especialista": "specialist gloves",
    "hidra": "hydra gloves",
    "faixa": "hand wraps",
    "faixas": "hand wraps",
    # Parte 2 (bloco 90, 04/12): buscas medidas no ar que davam zero.
    "caca": "huntsman",
    "esporte": "sport gloves",
    "esportivo": "sport gloves",
    "holografico": "(holo)",
    "holografica": "(holo)",
    "dourado": "(gold)",
    "dourada": "(gold)",
    "ouro": "(gold)",
    "brilhante": "(foil)",
    "metalizado": "(foil)",
    "dragao": "dragon",
    "musica": "music kit",
    # Caixas (24/12): o nome oficial do jogo e o que o site usava antes.
    "recuo": "recoil",
    "coice": "recoil",
    "fratura": "fracture",
    "fraturada": "fracture",
    "fraturado": "fracture",
    "febril": "fever",
    "febre": "fever",
    "galeria": "gallery",
    "aperto": "clutch",
    "decisiva": "clutch",
    "picada": "snakebite",
    "ofidico": "snakebite",
    "prismatica": "prisma",
    "cromatica": "chroma",
    "croma": "chroma",
    "espectro": "spectrum",
    "espectral": "spectrum",
    "cimitarra": "falchion",
    "sombria": "shadow case",
    "sombra": "shadow case",
    "horizonte": "horizon",
    "quilowatt": "kilowatt",
    "kilowatt": "kilowatt",
    "correnteza": "riptide",
    "libertacao": "breakout",
    "teia": "shattered web",
    "sonhos": "dreams",
    "pesadelos": "nightmares",
    "genese": "genesis",
    "vanguarda": "vanguard",
    "fenix": "phoenix",
    # Erros de digitação comuns de "StatTrak".
    "azimov": "asiimov",
    "estatrak": "stattrak",
    "stattrack": "stattrak",
    "statrak": "stattrak",
}


# "luvas de motorista", "faca de caçador": em português o "de" vem junto, mas
# não está no nome do item e a busca exige todas as palavras (bloco 86).
# Com outras palavras na busca, as de ligação são ignoradas; sozinhas, valem.
PALAVRAS_LIGACAO = frozenset({"de", "do", "da", "dos", "das"})


# Apelidos (27/12, pedido do usuário): a palavra digitada INTEIRA vira o
# trecho do nome da Steam (já em `texto_busca`: sem hífen). Antes "scout" não
# achava nada, "deagle" só achava a The Daily Deagle e "ft" achava "Drift".
# A Valve não publica apelidos: só entrou o que está em duas fontes da
# comunidade, lidas em 27/12/2026. Fora por ter uma só: "p2k", "mata-pombo".
APELIDOS_BUSCA = {
    # liquipedia.net/counterstrike/Definitions + counterstrike.fandom.com
    "scout": "ssg 08",
    "deagle": "desert eagle",
    "dualies": "dual berettas",
    # Nome da arma nos jogos antigos (fandom Krieg_552), que os jogadores
    # seguem usando (reddit r/GlobalOffensive 1c9a254).
    "krieg": "sg 553",
    # reddit r/ohnePixel 1f0zjgm e r/csgomarketforum fdouiw
    "bfk": "butterfly knife",
    # buff.market "CS2 Trading Slang" (11/09/2026) + blast.tv (06/07/2023)
    "fn": "factory new",
    "mw": "minimal wear",
    "ft": "fieldtested",
    "ww": "wellworn",
    "bs": "battlescarred",
    # 01/01/2027: começo do nome oficial. Solto, "ak" achava "Snakebite" e
    # "StatTrak" (foi buscado 73 vezes).
    "ak": "ak47",
}


def palavras_da_busca(grupo: str) -> "list[str]":
    """Palavras de um grupo da busca já normalizado (`texto_busca`): só as
    que têm letra ou número, sem as de ligação quando há outras. Apelido
    vira o trecho do nome (`APELIDOS_BUSCA`), então pode vir com espaço."""
    palavras = [p for p in grupo.split() if any(ch.isalnum() for ch in p)]
    uteis = [p for p in palavras if p not in PALAVRAS_LIGACAO]
    return [APELIDOS_BUSCA.get(p.strip("()"), p) for p in uteis or palavras]


def nome_para_busca(nome_original: str, nome_pt: str) -> str:
    """Nome em português e original (inglês, como na Steam) juntos, mais
    a tradução das palavras de tipo que ficam em inglês no nome."""
    baixo = nome_original.lower()
    extras = list(dict.fromkeys(
        [pt for en, pt in SINONIMOS_BUSCA.items() if en in baixo]
        + [pt for pt, en in NOMES_PT_BUSCA.items() if en in baixo]
    ))
    # Facas da Steam começam com ★ e às vezes não trazem "Knife" no nome.
    if (nome_original.startswith("★")
            and "gloves" not in baixo
            and "hand wraps" not in baixo
            and "facas" not in extras):
        extras.append("facas")
    return " ".join([nome_pt, nome_original, *extras])


# ── Fatias da varredura ──────────────────────────────────────────────

# (rótulo, tag de tipo da Steam). A ordem é a da varredura: armas e
# facas/luvas primeiro, depois caixas/cápsulas, por último os adesivos
# (a fatia maior). Ordenadas por nome na Steam: paginação estável mesmo
# que a quantidade à venda mude no meio da varredura.
FATIAS = (
    ("Rifles", "CSGO_Type_Rifle"),
    ("Rifles de precisão", "CSGO_Type_SniperRifle"),
    ("Pistolas", "CSGO_Type_Pistol"),
    ("SMGs", "CSGO_Type_SMG"),
    ("Escopetas", "CSGO_Type_Shotgun"),
    ("Metralhadoras", "CSGO_Type_Machinegun"),
    ("Facas", "CSGO_Type_Knife"),
    ("Luvas", "Type_Hands"),
    ("Caixas e cápsulas", "CSGO_Type_WeaponCase"),
    ("Adesivos", "CSGO_Tool_Sticker"),
)


def categoria_do_item(fatia: str, nome: str) -> str:
    """Categoria do site para um item do catálogo (as mesmas abas)."""
    if fatia == "Rifles de precisão":
        return "Rifles"
    if fatia == "Caixas e cápsulas":
        if "Autograph" in nome:
            return "Cápsulas de autógrafo"
        if "Capsule" in nome:
            return "Cápsulas"
        return "Caixas"
    return fatia


def _raridade_do_item(nome: str, name_color: "str | None") -> str:
    # Mesma regra de raridade.py: faca/luva (★) é dourada mesmo com a cor
    # de Covert. Importado aqui dentro porque raridade.py importa o Flask.
    from lodout.public_site import raridade
    return raridade.raridade_suffix({
        "name_color": name_color,
        "quality_id": "unusual" if nome.startswith("★") else None,
    })


# ── Banco ────────────────────────────────────────────────────────────

def _caminho_banco() -> Path:
    return _paths.DATA_DIR / "catalogo.sqlite3"


def _caminho_estado() -> Path:
    return _paths.DATA_DIR / "catalogo_estado.json"


_ESQUEMA = """
CREATE TABLE IF NOT EXISTS itens (
    nome TEXT PRIMARY KEY,
    nome_pt TEXT NOT NULL,
    busca TEXT NOT NULL,
    preco REAL,
    a_venda INTEGER NOT NULL DEFAULT 0,
    categoria TEXT NOT NULL,
    raridade TEXT NOT NULL DEFAULT '',
    exterior TEXT,
    versao TEXT NOT NULL,
    icon TEXT,
    atualizado_em REAL NOT NULL,
    fonte_preco TEXT
);
CREATE INDEX IF NOT EXISTS idx_itens_categoria ON itens (categoria);
CREATE INDEX IF NOT EXISTS idx_itens_a_venda ON itens (a_venda DESC);
"""


def conectar(caminho: "Path | None" = None) -> sqlite3.Connection:
    """Conexão com o banco do catálogo, criando o esquema se faltar.

    WAL: o site (outro processo) lê enquanto o worker grava."""
    caminho = caminho or _caminho_banco()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(caminho), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=10000")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.executescript(_ESQUEMA)
    _migrar(conn)
    return conn


# Índice enxuto da busca (26/12): tudo o que o filtro e a ordem da busca leem.
# Sem ele, contar e listar buscavam as ~32 mil linhas inteiras no disco, com
# imagem e motivos da nota junto; com ele, o SQLite lê só o índice.
_INDICE_BUSCA = "idx_itens_busca"
_SQL_INDICE_BUSCA = (
    f"CREATE INDEX IF NOT EXISTS {_INDICE_BUSCA} ON itens"
    " (categoria, busca, atualizado_em, preco, a_venda, nome, nome_pt,"
    " raridade, exterior, versao)"
)


def preparar_busca() -> bool:
    """Cria o índice da busca se o banco ainda não o tem. Chamado pelo site ao
    subir, depois do "pronto": nenhuma visita espera por isto."""
    conn = _conectar_leitura()
    if conn is None:
        return False
    try:
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'index' AND name = ?",
                        (_INDICE_BUSCA,)).fetchone():
            return False
    finally:
        conn.close()
    conectar().close()  # `_migrar` cria
    return True


def _migrar(conn: sqlite3.Connection) -> None:
    """Migrações incrementais do catálogo (Wave 18 `fonte_preco`;
    Wave 63 colunas indexadas de nota para todos os ~32k itens)."""
    colunas = {r[1] for r in conn.execute("PRAGMA table_info(itens)")}
    novas = (
        ("fonte_preco", "TEXT"),
        ("nota", "INTEGER"),
        ("risco", "TEXT"),
        ("motivo", "TEXT"),
        ("breakdown_json", "TEXT"),
        ("encomenda_brl", "REAL"),
        ("nota_atualizada_em", "REAL"),
    )
    faltando = [(c, t) for c, t in novas if c not in colunas]
    if faltando:
        with conn:
            for col, tipo in faltando:
                conn.execute(f"ALTER TABLE itens ADD COLUMN {col} {tipo}")
    with conn:
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_itens_cat_nota"
            " ON itens (categoria, nota DESC, a_venda DESC)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_itens_nota"
            " ON itens (nota DESC, a_venda DESC)"
        )
        conn.execute(_SQL_INDICE_BUSCA)


def gravar_notas(
    registros: "list[tuple]",
    agora: "float | None" = None,
    caminho: "Path | None" = None,
) -> int:
    """Grava notas em lote em `catalogo.sqlite3` numa única transação.
    Cada tupla: `(nota, risco, motivo, breakdown_json, encomenda_brl, nome)`."""
    if not registros:
        return 0
    agora = time.time() if agora is None else agora
    conn = conectar(caminho)
    try:
        lote = [
            (nota, risco, motivo, bd_json, enc_brl, agora, nome)
            for (nota, risco, motivo, bd_json, enc_brl, nome) in registros
        ]
        with conn:
            cur = conn.executemany(
                "UPDATE itens SET nota = ?, risco = ?, motivo = ?,"
                " breakdown_json = ?, encomenda_brl = ?, nota_atualizada_em = ?"
                " WHERE nome = ?",
                lote,
            )
            return int(cur.rowcount or 0)
    finally:
        conn.close()


def gravar(conn: sqlite3.Connection, fatia: str, itens: "list[dict]",
           agora: "float | None" = None) -> int:
    """Grava (insere ou atualiza) uma página da busca, numa transação."""
    agora = time.time() if agora is None else agora
    linhas = []
    for it in itens:
        nome = it.get("hash_name") or it.get("name")
        if not nome:
            continue
        nome_pt = localize_name(nome)
        linhas.append((
            nome, nome_pt, texto_busca(nome_para_busca(nome, nome_pt)),
            it.get("price"), int(it.get("listings") or 0),
            categoria_do_item(fatia, nome),
            _raridade_do_item(nome, it.get("name_color")),
            exterior_do_item(nome), versao_do_item(nome),
            it.get("icon"), agora,
        ))
    with conn:
        conn.executemany(
            """INSERT INTO itens (nome, nome_pt, busca, preco, a_venda,
                   categoria, raridade, exterior, versao, icon, atualizado_em)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(nome) DO UPDATE SET
                   nome_pt=excluded.nome_pt, busca=excluded.busca,
                   preco=excluded.preco, a_venda=excluded.a_venda,
                   categoria=excluded.categoria, raridade=excluded.raridade,
                   exterior=excluded.exterior, versao=excluded.versao,
                   icon=COALESCE(excluded.icon, itens.icon),
                   atualizado_em=excluded.atualizado_em,
                   fonte_preco=NULL""",
            linhas)
    if linhas:
        _tem_dados_cache_invalidar()
    return len(linhas)


def atualizar_precos(precos: "dict[str, tuple]",
                     agora: "float | None" = None) -> int:
    """{nome: (preço em dólar, anúncios[, hora do preço])} -> só os itens
    que o catálogo já tem (categoria e nome em português vêm da busca da
    Steam). Usado com os preços do Skinstrack desde 30/11, sem consulta
    nenhuma à Steam. Sem hora do preço, vale `agora`."""
    agora = time.time() if agora is None else agora
    linhas = []
    for nome, valores in precos.items():
        usd, anuncios = valores[0], valores[1]
        hora = valores[2] if len(valores) > 2 and isinstance(valores[2], (int, float)) else agora
        if isinstance(usd, (int, float)) and usd > 0:
            linhas.append((usd, anuncios, hora, nome))
    conn = conectar()
    try:
        antes = conn.total_changes
        with conn:
            conn.executemany(
                "UPDATE itens SET preco = ?, a_venda = COALESCE(?, a_venda),"
                " atualizado_em = ?, fonte_preco = NULL WHERE nome = ?", linhas)
        alterados = conn.total_changes - antes
        if alterados:
            _tem_dados_cache_invalidar()
        return alterados
    finally:
        conn.close()


# Wave 18 (05/12, aprovado pelo usuário): preço de venda das últimas 24 h do
# CSGOTrader para o item cujo menor anúncio parou (o Skinstrack não cobre).
# Nunca passa por cima de preço fresco do Skinstrack: só renova o que tem
# mais de `idade_min_h` ou que já veio desta fonte. Salto de mais de
# `salto_max` vezes (para cima ou para baixo) contra o preço guardado é
# descartado e contado: nome trocado ou venda atípica não vira preço.
def atualizar_parados(precos_usd: "dict[str, float]", agora: "float | None" = None,
                      fonte: str = "csgotrader", idade_min_h: float = 36.0,
                      salto_max: float = 4.0) -> dict:
    agora = time.time() if agora is None else agora
    limite = agora - idade_min_h * 3600
    res = {"atualizados": 0, "frescos_mantidos": 0, "sem_preco_na_fonte": 0,
           "salto_descartado": 0}
    conn = conectar()
    try:
        linhas = []
        for nome, preco, ts, origem in conn.execute(
                "SELECT nome, preco, atualizado_em, fonte_preco FROM itens"):
            if float(ts or 0) >= limite and origem != fonte:
                res["frescos_mantidos"] += 1
                continue
            novo_preco = precos_usd.get(nome)
            if not novo_preco or novo_preco <= 0:
                res["sem_preco_na_fonte"] += 1
                continue
            if preco and preco > 0 and not (
                    preco / salto_max <= novo_preco <= preco * salto_max):
                res["salto_descartado"] += 1
                continue
            linhas.append((float(novo_preco), agora, fonte, nome))
        with conn:
            conn.executemany(
                "UPDATE itens SET preco = ?, atualizado_em = ?, fonte_preco = ?"
                " WHERE nome = ?", linhas)
        res["atualizados"] = len(linhas)
        if linhas:
            _tem_dados_cache_invalidar()
        return res
    finally:
        conn.close()


def contar(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM itens").fetchone()[0]


# Abas do catálogo x categorias da coleta (`scan_targets`): as abas juntam
# todos os adesivos numa só ("Adesivos"), e a coleta separa em 4. Sem esse
# mapa, um item novo criaria uma aba que não existe no site.
_CATEGORIA_DA_COLETA = {
    "Rifles": "Rifles", "Pistolas": "Pistolas", "Facas": "Facas",
    "Luvas": "Luvas", "SMGs": "SMGs", "Caixas": "Caixas",
    "Cápsulas": "Cápsulas", "Cápsulas de autógrafo": "Cápsulas de autógrafo",
    "Adesivos de torneio": "Adesivos", "Adesivos de autógrafo": "Adesivos",
    "Adesivos da comunidade": "Adesivos", "Adesivos de evento": "Adesivos",
}
_INDICE_COLETA: "dict[str, str] | None" = None


def _categoria_sem_varredura(nome: str) -> "str | None":
    """Categoria derivada do NOME, sem a faceta da busca da Steam.

    Caixas/cápsulas o nome resolve ("... Case", "... Capsule", autógrafos);
    o resto só entra se for um nome que a coleta já conhece
    (`scan_targets.SCAN_BY_CATEGORY`). Desconhecido volta None: melhor
    deixar de fora do que mostrar o item na aba errada."""
    if "Capsule" in nome or "Autograph" in nome or nome.endswith(" Case"):
        return categoria_do_item("Caixas e cápsulas", nome)
    global _INDICE_COLETA
    if _INDICE_COLETA is None:
        from lodout import scan_targets
        _INDICE_COLETA = {
            n: _CATEGORIA_DA_COLETA[cat]
            for cat, nomes in scan_targets.SCAN_BY_CATEGORY.items()
            if cat in _CATEGORIA_DA_COLETA
            for n in nomes
        }
    return _INDICE_COLETA.get(nome)


def nomes_sem_ficha(precos: "dict[str, tuple]") -> "set[str]":
    """Nomes que precisam de ficha (`fichas_itens`): os da lista do dia que
    ainda não estão no banco e os do banco que ficaram sem imagem."""
    conn = conectar()
    try:
        tem = {r[0]: r[1] for r in conn.execute("SELECT nome, icon FROM itens")}
    finally:
        conn.close()
    return {n for n in precos if n not in tem} | {n for n, i in tem.items() if not i}


def completar_imagens(fichas: "dict[str, dict]") -> int:
    """Põe imagem (e raridade, se faltar) no item do banco que não tem.
    Nunca troca o que já existe."""
    linhas = [(f["icon"], _raridade_do_item(n, f.get("cor")), n)
              for n, f in fichas.items() if f.get("icon")]
    if not linhas:
        return 0
    conn = conectar()
    try:
        with conn:
            n = conn.executemany(
                "UPDATE itens SET icon = ?,"
                " raridade = CASE WHEN raridade = '' THEN ? ELSE raridade END"
                " WHERE nome = ? AND (icon IS NULL OR icon = '')", linhas).rowcount
        return max(0, n)
    finally:
        conn.close()


def inserir_novos(precos: "dict[str, tuple]",
                  agora: "float | None" = None,
                  fichas: "dict[str, dict] | None" = None) -> dict:
    """Insere os itens que a fonte traz e o banco ainda NÃO tem.

    Com a varredura da Steam parada desde 26/11, o catálogo só envelhecia:
    item lançado depois de 23/11 não entrava (01/12: as cápsulas Singapore
    2026). A fonte traz o mercado inteiro 1x/dia, então os novos chegam por
    ela, no MESMO formato de `atualizar_precos` (preço em dólar). Sem
    inventar: a aba vem do nome ou da ficha (`fichas_itens`, 27/12), que
    também traz a imagem e a cor da raridade; sem nenhum dos dois, fica fora."""
    fichas = fichas or {}
    agora = time.time() if agora is None else agora
    conn = conectar()
    try:
        existentes = {r[0] for r in conn.execute("SELECT nome FROM itens")}
        linhas, sem_categoria = [], 0
        for nome, valores in precos.items():
            if nome in existentes:
                continue
            usd = valores[0]
            anuncios = valores[1] if len(valores) > 1 else None
            hora = (valores[2] if len(valores) > 2
                    and isinstance(valores[2], (int, float)) else agora)
            if not (isinstance(usd, (int, float)) and usd > 0):
                continue
            ficha = fichas.get(nome) or {}
            categoria = _categoria_sem_varredura(nome) or ficha.get("categoria")
            if not categoria:
                sem_categoria += 1
                continue
            nome_pt = localize_name(nome)
            linhas.append((
                nome, nome_pt, texto_busca(nome_para_busca(nome, nome_pt)),
                usd, int(anuncios or 0), categoria,
                _raridade_do_item(nome, ficha.get("cor")), exterior_do_item(nome),
                versao_do_item(nome), ficha.get("icon"), hora,
            ))
        if linhas:
            with conn:
                conn.executemany(
                    """INSERT INTO itens (nome, nome_pt, busca, preco, a_venda,
                           categoria, raridade, exterior, versao, icon,
                           atualizado_em)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(nome) DO NOTHING""", linhas)
            _tem_dados_cache_invalidar()
        return {"inseridos": len(linhas), "sem_categoria": sem_categoria}
    finally:
        conn.close()


# ── Estado da varredura ──────────────────────────────────────────────

def ler_estado() -> dict:
    estado = _paths.load_json_record(_caminho_estado(), {})
    return estado if isinstance(estado, dict) else {}


def _salvar_estado(estado: dict) -> None:
    _paths.atomic_write_text(
        _caminho_estado(), json.dumps(estado, ensure_ascii=False))


# ── Varredura (só o worker chama) ────────────────────────────────────

# A busca da Steam é muito mais vigiada que as outras consultas (medido em
# 2026-07-28, ver discovery.py: dezenas de minutos de bloqueio depois de
# poucas dezenas de chamadas seguidas). Por isso a pausa entre páginas é um
# múltiplo de `steam_api.RATE_LIMIT_DELAY_S`, lido na hora de cada pausa.
_FATOR_PAUSA_PADRAO = 5.0
# Depois de um bloqueio, a varredura não volta antes disto, mesmo que o
# disjuntor da Steam já tenha liberado (sem retry logo depois de 429).
_ESPERA_APOS_BLOQUEIO_S = 2 * 3600
# 1 rodada completa por dia (decisão do usuário, 2026-11-15): a busca sem
# login devolve 10 itens por página, não 100 -- o mercado inteiro são
# ~2.700 páginas, ~15 h no ritmo atual (0 bloqueio em 365 páginas
# seguidas). A cada 6 h não cabe.
_INTERVALO_RODADA_H_PADRAO = 24.0
_SOBREPOSICAO = 1
# 404 na busca nao e' bloqueio (429), mas repetir a mesma posicao para
# sempre travava a rodada (25/11: start=2664 em Rifles). Depois destas
# tentativas no MESMO start, a fatia e' encerrada e as proximas andam.
_MAX_404_MESMO_START = 3
# Uma rodada em que fatias foram puladas por 404 NAO e' completa (25/11:
# 10 fatias puladas e o estado marcava "completa" com 2960 itens). Nao renova
# ultima_completa_ts e só tenta de novo depois desta espera, pra nao queimar
# requisicoes a cada ciclo do worker enquanto a Steam devolver 404.
_ESPERA_APOS_404_S = 24 * 3600
# A rodada seguinte recomeça na PRIMEIRA fatia pulada, no start em que ela
# falhou (26/11): refazer Rifles inteiro custava ~22 h e deixava as outras
# fatias sem volta. `fatias_puladas` guarda as 20 últimas só pra diagnóstico.
_MAX_FATIAS_PULADAS = 20
# Páginas curtas (menos itens que o tamanho cheio da rodada antes do fim da
# fatia) são indício de throttle silencioso: após N seguidas, pausa a volta.
_MAX_PAGINAS_CURTAS_SEGUIDAS = 3
# Escalonamento limitado de pausa em 404 / página curta (sem mexer no valor
# base de steam_api.RATE_LIMIT_DELAY_S).
_BACKOFF_MAX_MULT = 4
# Freio contra recusa geral da busca (23-26/11: 404 em start=0 em todas as
# categorias): após N fatias seguidas falhando já na posição 0, encerra a
# rodada sem queimar requisições no restante das categorias.
_MAX_404_START0_FATIAS = 3


def ligado() -> bool:
    from lodout._ambiente import ambiente
    return (ambiente("CATALOGO") or "").strip().lower() in ("1", "true", "sim")


def _fator_pausa() -> float:
    from lodout._ambiente import ambiente
    try:
        return max(1.0, float(ambiente("CATALOGO_FATOR_PAUSA",
                                       str(_FATOR_PAUSA_PADRAO))))
    except (TypeError, ValueError):
        return _FATOR_PAUSA_PADRAO


def _pausa_entre_paginas(estado: dict) -> float:
    """Pausa entre páginas com backoff limitado para 404 ou página curta."""
    from lodout import steam_api
    base = steam_api.RATE_LIMIT_DELAY_S * _fator_pausa()
    falhas = max(
        int(estado.get("erro_404_seguidos") or 0),
        int(estado.get("paginas_curta_seguidas") or 0),
    )
    if falhas <= 0:
        return base
    return base * min(2 ** falhas, _BACKOFF_MAX_MULT)


def _intervalo_rodada_s() -> float:
    from lodout._ambiente import ambiente
    try:
        horas = float(ambiente("CATALOGO_INTERVALO_HORAS",
                               str(_INTERVALO_RODADA_H_PADRAO)))
    except (TypeError, ValueError):
        horas = _INTERVALO_RODADA_H_PADRAO
    return max(1.0, horas) * 3600


def _proxima_fatia(estado: dict) -> bool:
    """Passa para a proxima fatia. True se a rodada terminou."""
    estado["fatia"] = int(estado["fatia"]) + 1
    estado["start"] = 0
    estado["erro_404_seguidos"] = 0
    estado["erro_404_start"] = -1
    estado["paginas_curta_seguidas"] = 0
    estado.pop("ultimos_nomes_fatia", None)
    estado.pop("ultimo_avanco_sobreposto", None)
    if estado["fatia"] < len(FATIAS):
        return False
    estado["fatia"] = None
    return True


def _finalizar_rodada(estado: dict) -> str:
    """Fecha a rodada sem fingir que foi completa quando houve 404.

    `ultima_completa_ts` continua com a última volta REAL: é o que o alerta
    de 72h usa. Uma rodada pulada por 404 registra `fim_ultima_rodada_ts`
    e `itens_ultima`, mas não renova o relógio da volta completa.
    """
    fim = time.time()
    puladas = int(estado.get("erros_404_fatias_rodada") or 0)
    estado.update({
        "fatia": None,
        "fim_ultima_rodada_ts": fim,
        "duracao_ultima_min": round(
            (fim - float(estado.get("inicio_ts") or fim)) / 60, 1),
        "itens_ultima": estado.get("itens_rodada"),
        "paginas_ultima": estado.get("paginas_rodada"),
    })
    estado.pop("ultimos_nomes_fatia", None)
    estado.pop("ultimo_avanco_sobreposto", None)
    if puladas:
        _logger.warning(
            "Catálogo: rodada terminou com %s fatia(s) pulada(s) por 404 "
            "(%s itens); não conta como volta completa",
            puladas, estado["itens_ultima"])
        # `retomar` aponta a PRIMEIRA fatia pulada desta rodada. Ela fica
        # no estado até uma rodada sem puladas (26/11): sem isso a volta
        # seguinte recomeçava em Rifles e gastava ~22 h antes de chegar
        # nas categorias que realmente faltaram.
        puladas_info = estado.get("fatias_puladas")
        estado["retomar"] = (puladas_info[0]
                             if isinstance(puladas_info, list) and puladas_info
                             else None)
        return "incompleta_404"
    estado["retomar"] = None
    estado["fatias_puladas"] = []
    estado["ultima_completa_ts"] = fim
    _logger.info("Catálogo completo: %s itens em %s páginas",
                 estado["itens_ultima"], estado["paginas_ultima"])
    return "completa"


def _dormir(segundos: float, ate_ts: float, deve_parar) -> bool:
    """Dorme em passos curtos. False se a janela acabou ou mandaram parar."""
    fim = min(time.time() + segundos, ate_ts)
    while time.time() < fim:
        if deve_parar():
            return False
        time.sleep(min(1.0, max(0.0, fim - time.time())))
    return time.time() < ate_ts and not deve_parar()


def _retomar_legado(estado: dict) -> "dict | None":
    """Recupera um ponto de retomada de estados gravados antes de 26/11.

    Na rodada de 24-25/11 as 10 fatias foram puladas por 404 e o estado
    antigo não guardava qual era o `start` da falha. `totais` diz quais
    fatias chegaram a responder: recomeçar no `total` da primeira delas
    pula as páginas já coletadas sem refazer a varredura inteira. Se a
    Steam devolver 200 vazio (ou 404) nessa posição, o laço normal já
    avança para a próxima fatia.
    """
    if (estado.get("motivo") != "incompleta_404"
            or not int(estado.get("erros_404_fatias_rodada") or 0)):
        return None
    totais = estado.get("totais")
    if not isinstance(totais, dict):
        return None
    for indice, (nome, tag) in enumerate(FATIAS):
        if nome not in totais:
            continue
        try:
            start = max(0, int(totais[nome]))
        except (TypeError, ValueError):
            continue
        return {"fatia": indice, "nome": nome, "tag": tag, "start": start,
                "ts": float(estado.get("fim_ultima_rodada_ts") or 0),
                "origem": "legado"}
    return None


def varrer(ate_ts: float, deve_parar=lambda: False) -> dict:
    """Avança a varredura do catálogo até `ate_ts` e devolve o estado.

    Continua de onde parou (fatia + posição ficam em
    `data/catalogo_estado.json`). Uma rodada nova só começa quando a
    última completa tem mais de `CATALOGO_INTERVALO_HORAS` (padrão 24 h).
    Para no primeiro bloqueio (429), em erro, em página vazia antes do
    fim (pode ser bloqueio silencioso) e quando a janela acaba. Fatias
    encerradas por 404 não contam como volta completa (nem renovam o
    relógio dela) e só são tentadas de novo após `_ESPERA_APOS_404_S`.
    A rodada seguinte retoma na primeira fatia pulada, no `start` da falha,
    em vez de recomeçar do zero (`retomar`/`fatias_puladas` no estado)."""
    from lodout import steam_api

    estado = ler_estado()
    agora = time.time()
    ultimo_bloqueio = float(estado.get("ultimo_bloqueio_ts") or 0)
    if agora - ultimo_bloqueio < _ESPERA_APOS_BLOQUEIO_S:
        estado["motivo"] = "esperando_apos_bloqueio"
        return estado
    if steam_api.em_cooldown("search"):
        estado["motivo"] = "cooldown"
        return estado
    if estado.get("fatia") is None:
        ultima = float(estado.get("ultima_completa_ts") or 0)
        if agora - ultima < _intervalo_rodada_s():
            estado["motivo"] = "em_dia"
            return estado
        if (estado.get("motivo") == "incompleta_404"
                and agora - float(estado.get("fim_ultima_rodada_ts") or 0)
                < _ESPERA_APOS_404_S):
            estado["motivo"] = "esperando_apos_404"
            return estado
        retomar = estado.get("retomar")
        if not isinstance(retomar, dict):
            retomar = _retomar_legado(estado)
            if retomar is not None:
                estado["retomar"] = retomar
        indice = 0
        inicio = 0
        if isinstance(retomar, dict):
            try:
                candidato = int(retomar.get("fatia"))
                if 0 <= candidato < len(FATIAS):
                    indice = candidato
                    inicio = max(0, int(retomar.get("start") or 0))
            except (TypeError, ValueError):
                pass
        estado.update({
            "fatia": indice, "start": inicio, "inicio_ts": agora,
            "paginas_rodada": 0, "itens_rodada": 0, "totais": {},
            "erro_404_seguidos": 0, "erro_404_start": -1,
            "erros_404_fatias": int(estado.get("erros_404_fatias") or 0),
            "erros_404_fatias_rodada": 0,
            "erro_404_start0_fatias": 0,
            "freio_404_start0": False,
            "paginas_curta": int(estado.get("paginas_curta") or 0),
            "paginas_curta_rodada": 0,
            "paginas_curta_seguidas": 0,
            "tamanho_cheio": 0,
            "ordem_instavel": int(estado.get("ordem_instavel") or 0),
            "ordem_instavel_rodada": 0,
            "fatias_puladas": [],
        })
        estado.pop("ultimos_nomes_fatia", None)
        estado.pop("ultimo_avanco_sobreposto", None)
        if indice or inicio:
            _logger.info("Catálogo: retomando na fatia %s (%s) a partir de %s",
                         indice, FATIAS[indice][0], inicio)

    conn = conectar()
    motivo = "janela"
    try:
        while True:
            if deve_parar() or time.time() >= ate_ts:
                break
            nome_fatia, tag = FATIAS[estado["fatia"]]
            status, pagina, total = steam_api.search_market(
                facets={"type": tag}, sort="name", descending=False,
                start=int(estado["start"]), count=100)
            estado["paginas_rodada"] = int(estado.get("paginas_rodada") or 0) + 1
            estado["paginas_total"] = int(estado.get("paginas_total") or 0) + 1
            estado["ultima_pagina_ts"] = time.time()
            if status == steam_api.SEARCH_RATE_LIMITED:
                estado["bloqueios"] = int(estado.get("bloqueios") or 0) + 1
                estado["ultimo_bloqueio_ts"] = time.time()
                motivo = "bloqueio"
                _logger.warning("Catálogo: bloqueio (429) em %s, posição %s",
                                nome_fatia, estado["start"])
                break
            if status == steam_api.SEARCH_NOT_FOUND:
                atual = int(estado["start"])
                seguidos = (int(estado.get("erro_404_seguidos") or 0) + 1
                            if int(estado.get("erro_404_start", -1)) == atual
                            else 1)
                estado["erro_404_seguidos"] = seguidos
                estado["erro_404_start"] = atual
                estado["erros"] = int(estado.get("erros") or 0) + 1
                motivo = "erro_404"
                if seguidos >= _MAX_404_MESMO_START:
                    _logger.warning(
                        "Catálogo: %s 404 seguidos em %s na posição %s; "
                        "encerrando a fatia para não travar as próximas",
                        seguidos, nome_fatia, atual)
                    estado["erros_404_fatias"] = (
                        int(estado.get("erros_404_fatias") or 0) + 1)
                    estado["erros_404_fatias_rodada"] = (
                        int(estado.get("erros_404_fatias_rodada") or 0) + 1)
                    # Guarda QUAL fatia/tag/start falhou, não só quantas:
                    # sem isso a próxima rodada não sabe onde retomar (26/11).
                    totais = estado.get("totais")
                    total_fatia = (int(totais.get(nome_fatia) or 0)
                                   if isinstance(totais, dict) else 0)
                    pulada = {"fatia": int(estado["fatia"]), "nome": nome_fatia,
                              "tag": tag, "start": atual, "total": total_fatia,
                              "detalhe_404": steam_api.ultimo_404_busca(),
                              "ts": round(time.time(), 3)}
                    historico = estado.setdefault("fatias_puladas", [])
                    if not isinstance(historico, list):
                        historico = estado["fatias_puladas"] = []
                    historico.append(pulada)
                    if len(historico) > _MAX_FATIAS_PULADAS:
                        del historico[:-_MAX_FATIAS_PULADAS]
                    if len(historico) == 1:
                        estado["retomar"] = dict(pulada)
                    if atual == 0:
                        s0 = int(estado.get("erro_404_start0_fatias") or 0) + 1
                        estado["erro_404_start0_fatias"] = s0
                        if s0 >= _MAX_404_START0_FATIAS:
                            estado["freio_404_start0"] = True
                            _logger.warning(
                                "Catálogo: %s fatias seguidas com 404 em start=0; "
                                "acionando freio e encerrando a rodada", s0)
                            motivo = _finalizar_rodada(estado)
                            break
                    else:
                        estado["erro_404_start0_fatias"] = 0
                    if _proxima_fatia(estado):
                        motivo = _finalizar_rodada(estado)
                        break
                else:
                    _logger.warning(
                        "Catálogo: 404 em %s na posição %s (%s/%s)",
                        nome_fatia, atual, seguidos, _MAX_404_MESMO_START)
                # Não para aqui: depois da pausa (com backoff) tenta de novo
                # (ou já segue com a próxima fatia se o limite de 404 foi atingido).
            elif status != steam_api.SEARCH_OK:
                estado["erros"] = int(estado.get("erros") or 0) + 1
                motivo = "erro"
                break
            else:
                motivo = "janela"
                estado["erro_404_seguidos"] = 0
                estado["erro_404_start"] = -1
                estado["erro_404_start0_fatias"] = 0
                # Preserva o total conhecido mesmo se a página vier vazia:
                # é o que permite retomar a fatia sem refazê-la (26/11).
                totais = estado.setdefault("totais", {})
                if total:
                    totais[nome_fatia] = total
                else:
                    totais.setdefault(nome_fatia, 0)
                total_efetivo = total or int(totais.get(nome_fatia) or 0)
                atual_start = int(estado["start"])
                if not pagina and (atual_start < total_efetivo
                                   or (atual_start > 0 and total == 0)):
                    # Página vazia antes do fim (ou total=0 no meio da fatia):
                    # pode ser bloqueio silencioso (AGENTS.md). Não avança.
                    estado["vazias"] = int(estado.get("vazias") or 0) + 1
                    motivo = "pagina_vazia"
                    break
                # Diagnóstico de ordem instável (#6): compara sobreposição
                # observada entre páginas consecutivas da mesma fatia.
                nomes_pagina = [
                    it.get("hash_name") or it.get("name")
                    for it in pagina
                    if it.get("hash_name") or it.get("name")
                ]
                anteriores = estado.get("ultimos_nomes_fatia")
                if nomes_pagina and isinstance(anteriores, list) and anteriores:
                    sobrep = len(set(nomes_pagina) & set(anteriores))
                    esperado_sobrep = (
                        min(_SOBREPOSICAO, len(anteriores))
                        if estado.get("ultimo_avanco_sobreposto") else 0
                    )
                    if sobrep != esperado_sobrep:
                        estado["ordem_instavel"] = (
                            int(estado.get("ordem_instavel") or 0) + 1)
                        estado["ordem_instavel_rodada"] = (
                            int(estado.get("ordem_instavel_rodada") or 0) + 1)
                        _logger.warning(
                            "Catálogo: ordem instável em %s na posição %s "
                            "(sobreposição %d, esperada %d)",
                            nome_fatia, estado["start"], sobrep, esperado_sobrep)
                ultima = atual_start + len(pagina) >= total_efetivo
                cheio = int(estado.get("tamanho_cheio") or 0)
                pagina_curta = bool(
                    pagina and not ultima and cheio > 0 and len(pagina) < cheio)
                if pagina_curta:
                    estado["paginas_curta"] = (
                        int(estado.get("paginas_curta") or 0) + 1)
                    estado["paginas_curta_rodada"] = (
                        int(estado.get("paginas_curta_rodada") or 0) + 1)
                    estado["paginas_curta_seguidas"] = (
                        int(estado.get("paginas_curta_seguidas") or 0) + 1)
                    _logger.warning(
                        "Catálogo: página curta em %s na posição %s "
                        "(%d itens, esperado %d; %d seguida(s))",
                        nome_fatia, estado["start"], len(pagina), cheio,
                        estado["paginas_curta_seguidas"])
                else:
                    if pagina and not ultima:
                        estado["tamanho_cheio"] = max(cheio, len(pagina))
                    estado["paginas_curta_seguidas"] = 0
                estado["itens_rodada"] = (int(estado.get("itens_rodada") or 0)
                                          + gravar(conn, nome_fatia, pagina))
                if pagina:
                    estado["tamanho_pagina"] = len(pagina)
                # Sobreposição de 1 item entre páginas (2026-11-15): itens entram
                # e saem do Mercado durante a varredura e a lista "escorrega"; na
                # 1a volta vieram 642 repetidos e um tanto parecido foi pulado
                # (~3,5%, a AWP | Dragon Lore entre eles). Repetido é inofensivo
                # (grava por cima); pulado só voltava numa próxima volta.
                usou_sobrep = bool(
                    _SOBREPOSICAO > 0
                    and not ultima
                    and len(pagina) > _SOBREPOSICAO)
                avanco = (len(pagina) - _SOBREPOSICAO if usou_sobrep
                          else len(pagina))
                estado["start"] = atual_start + avanco
                estado["ultimos_nomes_fatia"] = nomes_pagina
                estado["ultimo_avanco_sobreposto"] = usou_sobrep
                if not pagina or estado["start"] >= total_efetivo:
                    if _proxima_fatia(estado):
                        motivo = _finalizar_rodada(estado)
                        break
                elif (int(estado.get("paginas_curta_seguidas") or 0)
                      >= _MAX_PAGINAS_CURTAS_SEGUIDAS):
                    motivo = "pagina_curta"
                    break
            _salvar_estado(estado)
            pausa = _pausa_entre_paginas(estado)
            if not _dormir(pausa, ate_ts, deve_parar):
                break
        estado["itens_no_banco"] = contar(conn)
    finally:
        conn.close()
        estado["motivo"] = motivo
        _salvar_estado(estado)
    return estado


def _detalhe_404_publico(detalhe) -> dict:
    """O necessário para localizar a falha, sem a URL nem o HTML da Steam.

    O estado guarda `url` e um trecho do `body` para depuração interna
    (26/11), mas isso descreve nossa estratégia de coleta em detalhe e não
    precisa sair no /api/health público (revisão de 01/12)."""
    if not isinstance(detalhe, dict):
        return detalhe
    # Só as chaves presentes (o detalhe guardado pela varredura tem só
    # body/url/start/ts): sem inventar nulls no JSON público.
    return {k: detalhe[k] for k in ("start", "fatia", "nome", "tag", "ts", "total")
            if k in detalhe}


def resumo() -> dict:
    """O que o /api/health mostra do catálogo (só leitura, sem rede)."""
    estado = ler_estado()
    chaves = ("fatia", "start", "paginas_rodada", "itens_rodada",
              "ultima_completa_ts", "duracao_ultima_min", "itens_ultima",
              "paginas_ultima", "tamanho_pagina", "bloqueios",
              "ultimo_bloqueio_ts", "erros", "vazias", "itens_no_banco",
              "totais", "motivo", "ultima_pagina_ts", "erro_404_seguidos",
              "erro_404_start", "erros_404_fatias",
              "erros_404_fatias_rodada", "fim_ultima_rodada_ts",
              "inicio_ts", "retomar", "fatias_puladas",
              "paginas_curta", "paginas_curta_rodada", "paginas_curta_seguidas",
              "ordem_instavel", "ordem_instavel_rodada", "freio_404_start0")
    saida = {k: estado.get(k) for k in chaves if k in estado}
    # Estado de 25/11 não tem estes campos: mostra desde já o ponto que a
    # próxima rodada vai usar, sem precisar esperar ela começar (26/11).
    if not isinstance(estado.get("retomar"), dict):
        legado = _retomar_legado(estado)
        if legado is not None:
            saida["retomar"] = legado
    saida.setdefault("retomar", None)
    saida.setdefault("fatias_puladas", [])
    # Cotação usada para converter os preços (dólar → reais), com quantos
    # itens a mediram -- pra acompanhar se ela sair do normal (2026-11-15).
    taxa = cambio() if saida else None  # sem catálogo, sem cotação
    if taxa:
        saida["cotacao_brl_por_usd"] = round(taxa, 4)
        try:
            salvo = json.loads(_caminho_cambio().read_text(encoding="utf-8"))
            saida["cotacao_pares"] = salvo.get("pares")
            saida["cotacao_ts"] = salvo.get("ts")
        except Exception:
            pass
    try:
        cob = cobertura_precos()
    except Exception:  # painel não pode derrubar o health
        cob = None
    if cob:
        saida["cobertura_precos"] = cob
    try:
        from lodout import fonte_csgotrader
        # A variável que liga fica só no worker; o site lê o estado salvo.
        saida["csgotrader"] = {"em_uso": fonte_csgotrader.em_uso(),
                               **fonte_csgotrader.resumo()}
    except Exception:
        pass
    # 01/12: sem URL nem body da Steam no endpoint público.
    saida["fatias_puladas"] = [
        {**f, "detalhe_404": _detalhe_404_publico(f.get("detalhe_404"))}
        for f in saida["fatias_puladas"]]
    if isinstance(saida.get("retomar"), dict):
        saida["retomar"] = {
            **saida["retomar"],
            "detalhe_404": _detalhe_404_publico(
                saida["retomar"].get("detalhe_404")),
        }
    return saida


# Wave 18 (05/12): painel da idade dos preços do catálogo. A busca esconde
# o item cujo preço passa de `_VALIDADE_DIAS` (escolha A de 01/12); sem fonte
# nova, os ~17 mil parados desde 23-27/11 saem entre 23 e 27/12. Isto mede
# quantos são, de que categoria, quanto são anunciados e quando saem, para a
# revisão de 18/12. Só contagens, sem nomes; cache de 5 min.
_COBERTURA_CACHE: dict = {"ts": 0.0, "dados": None}
_COBERTURA_TTL_S = 300.0
_FAIXAS_ANUNCIOS = ((0, 0, "0"), (1, 9, "1-9"), (10, 99, "10-99"), (100, None, "100+"))
_FAIXAS_PRECO_BRL = ((0, 1, "ate_1"), (1, 10, "1-10"), (10, 100, "10-100"), (100, None, "100+"))


def cobertura_precos(agora: "float | None" = None) -> "dict | None":
    usar_cache = agora is None
    agora = time.time() if agora is None else agora
    try:
        st = _caminho_banco().stat()
        chave = (str(_caminho_banco()), st.st_mtime_ns)
    except OSError:
        chave = None
    if (usar_cache and chave and _COBERTURA_CACHE.get("chave") == chave
            and agora - _COBERTURA_CACHE["ts"] < _COBERTURA_TTL_S):
        return _COBERTURA_CACHE["dados"]
    conn = _conectar_leitura()
    if conn is None:
        return None
    try:
        colunas = {r[1] for r in conn.execute("PRAGMA table_info(itens)")}
        col_fonte = "fonte_preco" if "fonte_preco" in colunas else "NULL"
        linhas = conn.execute(
            "SELECT categoria, preco, a_venda, atualizado_em, "
            f"{col_fonte} FROM itens").fetchall()
    finally:
        conn.close()
    taxa = cambio()
    dia = 86400.0
    out = {"total": len(linhas), "validade_dias": _VALIDADE_DIAS,
           "por_idade": {"ate_36h": 0, "ate_7d": 0, "ate_30d": 0, "mais_30d": 0},
           "por_categoria": {}, "parados_por_anuncios": {}, "parados_por_preco_brl": {},
           "saem_da_busca": {}, "por_fonte": {}}
    for f in _FAIXAS_ANUNCIOS:
        out["parados_por_anuncios"][f[2]] = 0
    for f in _FAIXAS_PRECO_BRL:
        out["parados_por_preco_brl"][f[2]] = 0
    out["parados_por_preco_brl"]["sem_preco"] = 0
    fuso_br = -3 * 3600
    for cat, preco, a_venda, ts, origem in linhas:
        chave_fonte = origem or "steam_ou_skinstrack"
        out["por_fonte"][chave_fonte] = out["por_fonte"].get(chave_fonte, 0) + 1
        idade = agora - float(ts or 0)
        faixa = ("ate_36h" if idade <= 1.5 * dia else "ate_7d" if idade <= 7 * dia
                 else "ate_30d" if idade <= _VALIDADE_DIAS * dia else "mais_30d")
        out["por_idade"][faixa] += 1
        c = out["por_categoria"].setdefault(cat or "?", {
            "total": 0, "frescos": 0, "parados": 0,
            "anuncios_frescos": 0, "anuncios_parados": 0})
        c["total"] += 1
        anuncios = int(a_venda or 0)
        if idade <= 7 * dia:
            c["frescos"] += 1
            c["anuncios_frescos"] += anuncios
            continue
        c["parados"] += 1
        c["anuncios_parados"] += anuncios
        for ini, fim, rot in _FAIXAS_ANUNCIOS:
            if anuncios >= ini and (fim is None or anuncios <= fim):
                out["parados_por_anuncios"][rot] += 1
                break
        if preco and taxa:
            brl = float(preco) * taxa
            for ini, fim, rot in _FAIXAS_PRECO_BRL:
                if brl >= ini and (fim is None or brl < fim):
                    out["parados_por_preco_brl"][rot] += 1
                    break
        else:
            out["parados_por_preco_brl"]["sem_preco"] += 1
        sai = float(ts or 0) + _VALIDADE_DIAS * dia
        if sai > agora:
            d = time.strftime("%Y-%m-%d", time.gmtime(sai + fuso_br))
            out["saem_da_busca"][d] = out["saem_da_busca"].get(d, 0) + 1
    out["saem_da_busca"] = dict(sorted(out["saem_da_busca"].items()))
    out["ts"] = agora
    if usar_cache:
        _COBERTURA_CACHE.update(ts=agora, dados=out, chave=chave)
    return out


# ── Leitura (o site) ─────────────────────────────────────────────────
# Só SQLite local: nenhuma consulta à Steam. Sem banco (dev, testes, ou
# antes da 1a varredura), tudo volta vazio e o site segue como antes.

def _conectar_leitura() -> "sqlite3.Connection | None":
    caminho = _caminho_banco()
    if not caminho.exists():
        return None
    conn = sqlite3.connect(f"file:{caminho}?mode=ro", uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA query_only=ON")
    return conn


# Palavras em português cuja categoria no catálogo cobre também itens
# gravados antes dos novos sinônimos (ex.: Karambit, Bayonet, Hand Wraps).
_PALAVRA_CATEGORIA = {
    "faca": "Facas",
    "facas": "Facas",
    "luva": "Luvas",
    "luvas": "Luvas",
}


def _escapar_like(termo: str) -> str:
    """Escapa os coringas do LIKE do SQLite para busca literal."""
    return termo.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _sem_estrela(texto_norm: str) -> str:
    return texto_norm.lstrip("★ ").strip()


def _termos_busca_or(busca: str) -> "list[str]":
    """Grupos normalizados separados por OR com ao menos 1 alfanumérico."""
    limpo = " ".join(texto_busca(busca).split())
    if not limpo:
        return []
    termos = []
    for grupo in limpo.split(" or "):
        if any(ch.isalnum() for ch in grupo):
            t = _sem_estrela(grupo.strip())
            if t:
                termos.append(t)
    return termos


def relevancia_busca(nome: str, nome_pt: str, busca: str) -> int:
    """0 = nome exato, 1 = prefixo do nome, 2 = outro casamento.

    Considera o nome original da Steam e o traduzido, ignorando acentos,
    hífens e a estrela ★ inicial."""
    termos = _termos_busca_or(busca)
    if not termos:
        return 2
    alvos = []
    for bruto in (nome, nome_pt):
        norm = " ".join(texto_busca(bruto).split())
        if norm:
            alvos.append(norm)
            sem = _sem_estrela(norm)
            if sem and sem != norm:
                alvos.append(sem)
    melhor = 2
    for t in termos:
        for alvo in alvos:
            if alvo == t:
                return 0
            if alvo.startswith(t):
                melhor = 1
    return melhor


def _ordem_relevancia(busca: str) -> "tuple[str, list]":
    """ORDER BY que coloca nome exato e prefixo antes de a_venda."""
    termos = _termos_busca_or(busca)[:6]
    if not termos:
        return "a_venda DESC, nome", []
    exatos, prefixos, args_ex, args_pr = [], [], [], []
    norm_en = "REPLACE(LOWER(LTRIM(nome, '★ ')), '-', '')"
    norm_pt = "REPLACE(LOWER(LTRIM(nome_pt, '★ ')), '-', '')"
    len_pt = "LENGTH(REPLACE(LTRIM(nome_pt, '★ '), '-', ''))"
    for t in termos:
        esc = _escapar_like(t)
        # busca começa por texto_busca(nome_pt), já sem acento: prefixo + mesmo
        # comprimento pega match exato em português mesmo sem acento ("revolucao").
        exatos.append(
            f"{norm_en} = ? OR {norm_pt} = ? "
            f"OR ((busca LIKE ? ESCAPE '\\' OR busca LIKE ? ESCAPE '\\') "
            f"AND {len_pt} = ?)"
        )
        args_ex.extend([t, t, f"{esc}%", f"★ {esc}%", len(t)])
        prefixos.append(
            f"{norm_en} LIKE ? ESCAPE '\\' OR busca LIKE ? ESCAPE '\\' "
            "OR busca LIKE ? ESCAPE '\\'"
        )
        args_pr.extend([f"{esc}%", f"{esc}%", f"★ {esc}%"])
    sql = (
        f"CASE WHEN {' OR '.join(exatos)} THEN 0 "
        f"WHEN {' OR '.join(prefixos)} THEN 1 "
        "ELSE 2 END, a_venda DESC, nome"
    )
    return sql, args_ex + args_pr


# Validade do preço no catálogo (01/12, aprovado pelo usuário): com a
# varredura da Steam parada, ~53% do banco ficou sem atualização. Item sem
# preço novo há mais de 30 dias SAI da busca (não é apagado) e volta sozinho
# quando a fonte cobrir de novo. A página do item continua abrindo, com a
# data real do preço. Revisão da cobertura agendada para 18/12, antes do 1º
# corte (23-27/12).
_VALIDADE_DIAS = 30


# Teto do protocolo de sitemap: 50 mil endereços por arquivo.
SITEMAP_MAX = 50_000


def nomes_para_sitemap(excluir: "set[str] | None" = None,
                       validade_dias: int = _VALIDADE_DIAS) -> "list[tuple[str, float]]":
    """[(nome, atualizado_em)] dos itens com preço dentro da validade da
    busca (bloco 76, 04/12): a mesma regra que tira da busca o item parado
    também o tira do sitemap. Mais anunciados primeiro, até `SITEMAP_MAX`."""
    conn = _conectar_leitura()
    if conn is None:
        return []
    excluir = excluir or set()
    try:
        linhas = conn.execute(
            "SELECT nome, atualizado_em FROM itens WHERE preco IS NOT NULL"
            " AND atualizado_em >= ? ORDER BY a_venda DESC, nome",
            (time.time() - validade_dias * 86400,)).fetchall()
    except sqlite3.Error:
        return []
    finally:
        conn.close()
    return [(n, float(t)) for n, t in linhas if n not in excluir][:SITEMAP_MAX]


def _where(filtros: dict, excluir: "list[str]",
           validade_dias: "int | None" = None) -> "tuple[str, list]":
    """Cláusula WHERE para os filtros da busca (mesma regra de busca do
    site: palavras em qualquer ordem, sem acento; "a OR b"). Com
    `validade_dias`, só itens com preço atualizado dentro desse prazo."""
    partes, args = [], []
    busca = (filtros.get("busca") or "").strip()
    if busca:
        grupos = []
        limpo = " ".join(texto_busca(busca).split())
        for grupo in limpo.split(" or "):
            palavras = palavras_da_busca(grupo)
            if palavras:
                conds = []
                for p in palavras:
                    like = f"%{_escapar_like(p)}%"
                    cat = _PALAVRA_CATEGORIA.get(p)
                    en = NOMES_PT_BUSCA.get(p)
                    if cat:
                        conds.append("(busca LIKE ? ESCAPE '\\' OR categoria = ?)")
                        args.extend([like, cat])
                    elif en:
                        # Linha gravada antes do bloco 86 não tem a palavra
                        # em português: procura também o nome em inglês.
                        conds.append("(busca LIKE ? ESCAPE '\\' OR busca LIKE ? ESCAPE '\\')")
                        args.extend([like, f"%{_escapar_like(texto_busca(en))}%"])
                    else:
                        conds.append("busca LIKE ? ESCAPE '\\'")
                        args.append(like)
                grupos.append("(" + " AND ".join(conds) + ")")
        if grupos:
            partes.append("(" + " OR ".join(grupos) + ")")
    for coluna, chave in (("categoria", "categoria"), ("exterior", "exterior"),
                          ("raridade", "raridade"), ("versao", "versao")):
        if filtros.get(chave):
            partes.append(f"{coluna} = ?")
            args.append(filtros[chave])
    if filtros.get("preco_min") is not None:
        taxa = cambio()
        partes.append("preco >= ?")
        args.append(float(filtros["preco_min"]) / taxa if taxa else 1e12)
    if filtros.get("preco_max") is not None:
        taxa = cambio()
        partes.append("preco <= ?")
        # O banco está em dólar; o filtro chega em reais.
        args.append(float(filtros["preco_max"]) / taxa if taxa else -1.0)
    if filtros.get("arma"):
        arma_esc = _escapar_like(str(filtros["arma"]).strip())
        partes.append(
            "(nome LIKE ? ESCAPE '\\' OR nome LIKE ? ESCAPE '\\' "
            "OR nome LIKE ? ESCAPE '\\' OR nome LIKE ? ESCAPE '\\')"
        )
        args.extend([
            f"{arma_esc} | %",
            f"StatTrak™ {arma_esc} | %",
            f"Souvenir {arma_esc} | %",
            f"★ {arma_esc} | %",
        ])
    if validade_dias is not None:
        partes.append("atualizado_em >= ?")
        args.append(time.time() - validade_dias * 86400)
    partes.append("preco IS NOT NULL")
    if excluir:
        partes.append(f"nome NOT IN ({','.join('?' * len(excluir))})")
        args.extend(excluir)
    return " AND ".join(partes), args


# Últimas consultas da busca (26/12). Cada busca varria as ~32 mil linhas do
# banco duas vezes (contar e listar), e o mesmo endereço repetia tudo: 2 a 9 s
# na VM. Guarda poucas, só enquanto o banco não muda, por até 10 min.
_CONSULTAS_MAX = 48
_CONSULTAS_TTL_S = 600
_consultas: "OrderedDict" = OrderedDict()
_consultas_trava = threading.Lock()


def _versao_banco() -> tuple:
    """Muda a cada gravação do worker (banco e WAL)."""
    caminho = _caminho_banco()
    partes: list = [str(caminho)]
    for arq in (caminho, Path(f"{caminho}-wal")):
        try:
            st = arq.stat()
            # WAL vazio nasce a cada leitura: não é gravação.
            partes.append((st.st_mtime_ns, st.st_size) if st.st_size else None)
        except OSError:
            partes.append(None)
    return tuple(partes)


def _chave_consulta(tipo: str, filtros: dict, excluir, *resto) -> tuple:
    return (tipo, _versao_banco(), tuple(sorted((k, str(v)) for k, v in filtros.items()
                                                if v is not None)),
            len(excluir), hash(tuple(excluir)), *resto)


def _guardar_consulta(chave: tuple, consultar_banco):
    """Resultado guardado de `chave`, ou o de agora. Falha (None) não fica."""
    agora = time.time()
    with _consultas_trava:
        guardada = _consultas.get(chave)
        if guardada and 0 <= agora - guardada[0] < _CONSULTAS_TTL_S:
            _consultas.move_to_end(chave)
            return guardada[1]
    dados = consultar_banco()
    if dados is None:
        return {} if chave[0] == "contar" else None
    with _consultas_trava:
        _consultas[chave] = (agora, dados)
        while len(_consultas) > _CONSULTAS_MAX:
            _consultas.popitem(last=False)
    return dados


def consultar(filtros: dict, excluir: "list[str]" = (), ordenar: str = "a_venda",
              limite: int = 12, offset: int = 0,
              contar: bool = True) -> "tuple[int, list[dict]]":
    """(total, itens) do catálogo que batem com os filtros, sem os
    `excluir` (os itens com nota, que a lista já mostra antes). Com
    `contar=False` não conta (o total volta 0): a home já tem o total
    de `contar_por_categoria`."""
    chave = _chave_consulta("consultar", filtros, excluir, ordenar, limite,
                            offset, contar, cambio())
    total, linhas = _guardar_consulta(
        chave, lambda: _consultar(filtros, excluir, ordenar, limite, offset, contar)
    ) or (0, [])
    return total, [dict(r) for r in linhas]


def _consultar(filtros: dict, excluir: "list[str]", ordenar: str, limite: int,
               offset: int, contar: bool) -> "tuple[int, list[dict]] | None":
    conn = _conectar_leitura()
    if conn is None:
        return 0, []
    try:
        where, args = _where(filtros, list(excluir),
                             validade_dias=_VALIDADE_DIAS)
        total = conn.execute(f"SELECT COUNT(*) FROM itens WHERE {where}",
                             args).fetchone()[0] if contar else 0
        ordem_args: list = []
        if ordenar == "preco":
            ordem = "preco ASC, nome"
        elif ordenar == "relevancia" and (filtros.get("busca") or "").strip():
            ordem, ordem_args = _ordem_relevancia(filtros["busca"])
        elif ordenar == "nota":
            ordem = "nota DESC, a_venda DESC, nome"
        else:
            ordem = "a_venda DESC, nome"
        # Primeiro só os nomes (saem do índice), depois a linha inteira dos
        # poucos que aparecem.
        nomes = [r[0] for r in conn.execute(
            f"SELECT nome FROM itens WHERE {where} ORDER BY {ordem} "
            "LIMIT ? OFFSET ?",
            [*args, *ordem_args, max(0, int(limite)), max(0, int(offset))]
        )] if limite > 0 else []
        linhas: dict = {}
        for i in range(0, len(nomes), 500):
            lote = nomes[i:i + 500]
            linhas.update((r["nome"], r) for r in conn.execute(
                f"SELECT * FROM itens WHERE nome IN ({','.join('?' * len(lote))})", lote))
        taxa = cambio()
        return total, [_em_reais(dict(linhas[n]), taxa) for n in nomes if n in linhas]
    except sqlite3.Error:
        _logger.warning("leitura do catálogo falhou", exc_info=True)
        return None
    finally:
        conn.close()


def parecidos(nome: str, limite: int = 6) -> "list[dict]":
    """Itens de nome parecido, para a página de item não encontrado
    (revisão 17/11: nome digitado errado ou link antigo caía num "essa
    página não existe" sem saída). Usa as palavras do nome, sem o
    desgaste entre parênteses, e tira uma do fim por vez até achar algo:
    "AK-47 | Redlin" acha os AK-47 | Redline."""
    base = re.sub(r"\([^)]*\)", " ", nome or "")
    palavras = [p for p in re.split(r"[\s|★™]+", texto_busca(base))
                if len(p) >= 2 and p != "or" and any(ch.isalnum() for ch in p)][:6]
    while palavras:
        _total, linhas = consultar({"busca": " ".join(palavras)}, [],
                                   limite=limite, contar=False)
        if linhas:
            return linhas
        palavras = palavras[:-1]
    return []


# Palavras dos nomes do catálogo, para "você quis dizer" (auditoria 29/11:
# "asimov" não achava "Asiimov"). Refeito quando o banco muda.
_VOCAB: dict = {"chave": None, "palavras": frozenset()}


def _palavras(texto: str) -> "list[str]":
    return [p for p in re.split(r"[^0-9a-z]+", texto_busca(texto or "")) if len(p) >= 3]


def _vocabulario() -> frozenset:
    try:
        chave = _caminho_banco().stat().st_mtime
    except OSError:
        return frozenset()
    if _VOCAB["chave"] == chave:
        return _VOCAB["palavras"]
    conn = _conectar_leitura()
    if conn is None:
        return frozenset()
    palavras: set = set()
    try:
        for (busca,) in conn.execute("SELECT busca FROM itens"):
            palavras.update(_palavras(busca))
    except sqlite3.Error:
        return frozenset()
    finally:
        conn.close()
    _VOCAB.update(chave=chave, palavras=frozenset(palavras))
    return _VOCAB["palavras"]


def palavras_de(textos) -> frozenset:
    """Palavras (sem repetir) destes textos, para `sugerir_busca`."""
    return frozenset(p for texto in textos for p in _palavras(texto))


def sugerir_busca(busca: str, extras: "frozenset[str]" = frozenset()) -> "str | None":
    """Busca sem resultado com erro de digitação: troca cada palavra que
    não aparece em nenhum nome pela mais parecida ("asimov" -> "asiimov",
    "redlin" já acha "redline" sozinho). None quando não há o que trocar.
    Só roda quando a busca volta vazia: o difflib percorre o vocabulário.
    `extras`: palavras a mais que o site conhece, já de `palavras_de`."""
    import difflib
    if not busca or len(busca) > 60 or len(_termos_busca_or(busca)) != 1:
        return None
    vocab = _vocabulario() | extras
    if not vocab:
        return None
    palavras = [p for p in re.split(r"\s+", texto_busca(busca).strip()) if p]
    if not palavras or len(palavras) > 5:
        return None
    saida, trocou = [], False
    for p in palavras:
        if len(p) < 4 or p in APELIDOS_BUSCA or any(p in v for v in vocab):
            saida.append(p)
            continue
        parecida = difflib.get_close_matches(p, vocab, n=1, cutoff=0.8)
        if parecida:
            saida.append(parecida[0])
            trocou = True
        else:
            saida.append(p)
    return " ".join(saida) if trocou else None


def contar_por_categoria(filtros: dict, excluir: "list[str]" = ()) -> dict:
    """{categoria: quantos} do catálogo com esses filtros (guardado)."""
    chave = _chave_consulta("contar", filtros, excluir)
    return dict(_guardar_consulta(chave, lambda: _contar_por_categoria(filtros, excluir)))


def _contar_por_categoria(filtros: dict, excluir: "list[str]") -> "dict | None":
    conn = _conectar_leitura()
    if conn is None:
        return {}
    try:
        where, args = _where({**filtros, "categoria": None}, list(excluir),
                             validade_dias=_VALIDADE_DIAS)
        return {r[0]: r[1] for r in conn.execute(
            f"SELECT categoria, COUNT(*) FROM itens WHERE {where} "
            "GROUP BY categoria", args)}
    except sqlite3.Error:
        return None
    finally:
        conn.close()


def item(nome: str) -> "dict | None":
    conn = _conectar_leitura()
    if conn is None:
        return None
    try:
        r = conn.execute("SELECT * FROM itens WHERE nome = ?", (nome,)).fetchone()
        return _em_reais(dict(r), cambio()) if r else None
    except sqlite3.Error:
        return None
    finally:
        conn.close()


def itens(nomes: "list[str]") -> "dict[str, dict]":
    """`item` de vários nomes numa leitura só: {nome: linha em reais}."""
    nomes = list(dict.fromkeys(n for n in nomes if n))
    conn = _conectar_leitura() if nomes else None
    if conn is None:
        return {}
    try:
        taxa = cambio()
        return {r["nome"]: _em_reais(dict(r), taxa)
                for i in range(0, len(nomes), 500)
                for r in conn.execute(
                    f"SELECT * FROM itens WHERE nome IN ({','.join('?' * len(nomes[i:i + 500]))})",
                    nomes[i:i + 500])}
    except sqlite3.Error:
        return {}
    finally:
        conn.close()


def metadados(nomes: "list[str]") -> "dict[str, dict]":
    """{nome: {"icon", "raridade"}} do catálogo, para completar item da
    coleta que chegou sem imagem (worker). Só leitura local, sem rede."""
    nomes = [n for n in nomes if n]
    conn = _conectar_leitura()
    if conn is None or not nomes:
        if conn is not None:
            conn.close()
        return {}
    try:
        saida: dict = {}
        for i in range(0, len(nomes), 500):
            lote = nomes[i:i + 500]
            marcas = ",".join("?" * len(lote))
            for r in conn.execute(
                    f"SELECT nome, icon, raridade, atualizado_em FROM itens WHERE nome IN ({marcas})",
                    lote):
                saida[r["nome"]] = {"icon": r["icon"], "raridade": r["raridade"],
                                    "atualizado_em": r["atualizado_em"]}
        return saida
    except sqlite3.Error:
        return {}
    finally:
        conn.close()


# ── Moeda (achado 2026-11-15) ─────────────────────────────────────────
# A busca do Mercado (/market/search/render) IGNORA o currency=7: sem
# login, `sell_price` vem sempre em centavos de DÓLAR ("$5.19"). O banco
# guarda o valor como veio (dólar) e toda leitura converte para reais com
# a cotação que a própria Steam usa, medida sem consulta nova: a mediana
# de preço em reais (coleta com nota, priceoverview com currency=7) ÷
# preço em dólar (catálogo) dos itens que estão nos dois. Sem cotação
# confiável, o catálogo não mostra preço (melhor que um número errado).
_CAMBIO_TTL_S = 600
_CAMBIO_MIN_PARES = 10
_CAMBIO_FAIXA = (2.0, 15.0)
_cambio_cache: dict = {"ts": 0.0, "valor": None}
_TEM_DADOS_TTL_S = 60.0
_tem_dados_cache: dict = {"ts": 0.0, "valor": False}


def _tem_dados_cache_invalidar() -> None:
    _tem_dados_cache.update(ts=0.0, valor=False)


# Testes fixam a cotação (conftest); em produção fica None.
CAMBIO_FIXO: "float | None" = None


def _caminho_cambio() -> Path:
    return _paths.DATA_DIR / "catalogo_cambio.json"


def _precos_usd(nomes: "list[str]") -> "dict[str, float]":
    """Preço como a Steam mandou (dólar), sem converter."""
    nomes = [n for n in nomes if n]
    conn = _conectar_leitura()
    if conn is None or not nomes:
        if conn is not None:
            conn.close()
        return {}
    try:
        out = {}
        for i in range(0, len(nomes), 500):
            lote = nomes[i:i + 500]
            for r in conn.execute(
                    f"SELECT nome, preco FROM itens WHERE nome IN "
                    f"({','.join('?' * len(lote))}) AND preco IS NOT NULL", lote):
                out[r[0]] = r[1]
        return out
    except sqlite3.Error:
        return {}
    finally:
        conn.close()


def medir_cambio(precos_brl: "dict[str, float]") -> "tuple[float | None, int]":
    """(cotação BRL por USD, pares usados) a partir de {nome: preço em
    reais}. Só itens de pelo menos US$ 1 (abaixo disso o arredondamento
    em centavos distorce a razão)."""
    usd = _precos_usd(list(precos_brl))
    razoes = sorted(precos_brl[n] / v for n, v in usd.items()
                    if v and v >= 1.0 and precos_brl.get(n))
    if len(razoes) < _CAMBIO_MIN_PARES:
        return None, len(razoes)
    meio = len(razoes) // 2
    mediana = razoes[meio] if len(razoes) % 2 else (razoes[meio - 1] + razoes[meio]) / 2
    if not _CAMBIO_FAIXA[0] <= mediana <= _CAMBIO_FAIXA[1]:
        return None, len(razoes)
    return mediana, len(razoes)


def cambio() -> "float | None":
    """Reais por dólar para os preços do catálogo (cache de 10 min; a
    última medida boa fica salva como reserva)."""
    if CAMBIO_FIXO is not None:
        return CAMBIO_FIXO
    agora = time.time()
    if agora - _cambio_cache["ts"] < _CAMBIO_TTL_S:
        return _cambio_cache["valor"]
    valor = None
    try:
        from lodout import scan_store
        scan = scan_store.load_last_scan() or {}
        brl = {r["name"]: float(r["price"]) for r in scan.get("results") or []
               if r.get("name") and isinstance(r.get("price"), (int, float)) and r["price"] > 0}
        valor, pares = medir_cambio(brl)
        if valor is not None:
            _paths.atomic_write_text(_caminho_cambio(), json.dumps(
                {"cambio": valor, "pares": pares, "ts": agora}))
    except Exception:
        _logger.warning("cotação do catálogo: medida falhou", exc_info=True)
    if valor is None:
        try:
            salvo = json.loads(_caminho_cambio().read_text(encoding="utf-8"))
            v = float(salvo.get("cambio"))
            valor = v if _CAMBIO_FAIXA[0] <= v <= _CAMBIO_FAIXA[1] else None
        except Exception:
            valor = None
    _cambio_cache.update(ts=agora, valor=valor)
    return valor


def _em_reais(linha: dict, taxa: "float | None") -> dict:
    """Linha do banco com o preço convertido para reais (None sem cotação)."""
    if linha.get("preco") is not None:
        linha["preco"] = round(linha["preco"] * taxa, 2) if taxa else None
    return linha


def precos(nomes: "list[str]") -> "dict[str, float]":
    """{nome: preço do dia em reais} para os nomes que o catálogo tem."""
    taxa = cambio()
    if not taxa:
        return {}
    return {n: round(v * taxa, 2) for n, v in _precos_usd(nomes).items()}


def precos_datados(nomes: "list[str]") -> "dict[str, dict]":
    """{nome: {"preco": reais|None, "ts": atualizado_em, "icon": hash}} de
    todos os nomes que o catálogo tem (com ou sem preço), para a
    calculadora de trade-up: a página mostra a data de cada preço e
    precisa saber se a versão StatTrak de uma saída existe. Só leitura."""
    nomes = list(dict.fromkeys(n for n in nomes if n))
    conn = _conectar_leitura()
    if conn is None or not nomes:
        if conn is not None:
            conn.close()
        return {}
    taxa = cambio()
    try:
        out: dict = {}
        for i in range(0, len(nomes), 500):
            lote = nomes[i:i + 500]
            for r in conn.execute(
                    "SELECT nome, preco, atualizado_em, icon FROM itens WHERE nome IN "
                    f"({','.join('?' * len(lote))})", lote):
                preco = (round(r["preco"] * taxa, 2)
                         if r["preco"] is not None and taxa else None)
                out[r["nome"]] = {"preco": preco, "ts": r["atualizado_em"],
                                  "icon": r["icon"]}
        return out
    except sqlite3.Error:
        return {}
    finally:
        conn.close()


def tem_dados() -> bool:
    agora = time.time()
    if agora - _tem_dados_cache["ts"] < _TEM_DADOS_TTL_S:
        return bool(_tem_dados_cache["valor"])
    conn = _conectar_leitura()
    if conn is None:
        return False
    try:
        valor = conn.execute("SELECT 1 FROM itens LIMIT 1").fetchone() is not None
    except sqlite3.Error:
        return bool(_tem_dados_cache["valor"])
    finally:
        conn.close()
    _tem_dados_cache.update(ts=agora, valor=valor)
    return valor
