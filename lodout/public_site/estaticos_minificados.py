"""Entrega CSS e JS do site minificados em tempo de execução.

O Dockerfile também minifica esses arquivos no build (scripts/minify_static.py,
que reutiliza este módulo como fonte única), mas em produção a pasta `lodout/`
do servidor é montada por cima da imagem (`./lodout:/app/lodout:ro`, deploy
rápido de 19/11). Por isso o próprio site minifica na hora (uma vez por versão
do arquivo, guardado em memória) e entrega com o mesmo cache longo.

O fonte no repositório continua legível e comentado.
"""
from __future__ import annotations

import hashlib
import re
import threading
from pathlib import Path

ARQUIVOS = {
    "style.css": "text/css",
    "app.js": "text/javascript",
    "ajuda.js": "text/javascript",
    "avaliar.js": "text/javascript",
    "calculadora.js": "text/javascript",
    "caixa_do_dia.js": "text/javascript",
    "caixas.js": "text/javascript",
    "busca_topo.js": "text/javascript",
    "conta.js": "text/javascript",
    "copiar_preco.js": "text/javascript",
    "online.js": "text/javascript",
    "contagem.js": "text/javascript",
    "popover.js": "text/javascript",
}

_cache: "dict[tuple[str, str], tuple[tuple[int, int], bytes, str]]" = {}
_trava = threading.Lock()

# Tokenizador único para CSS: casa strings ("...", '...') e comentários /*...*/
# na mesma passagem para nunca remover /*...*/ de dentro de content: "..." ou url().
_TOKEN_CSS = re.compile(
    r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|/\*.*?\*/',
    re.DOTALL,
)

# Palavras-chave JS depois das quais `/` abre expressão regular (não divisão).
_PALAVRAS_ANTES_REGEX = frozenset((
    "return", "case", "typeof", "void", "delete", "in", "of", "new",
    "else", "do", "throw", "yield", "await",
))
_PONTUACAO_ANTES_REGEX = frozenset("([{,;:!=?&|^~+-*%<>")


def _compactar_fora_de_strings(trecho: str) -> str:
    trecho = re.sub(r"\s+", " ", trecho)
    # Espaço em volta de { } ; , > não muda nada no CSS. Remove espaço
    # depois de ":" (seguro em declarações e pseudo-seletores), mas NÃO
    # antes de ":" para não colar descendentes/pseudo-seletores de forma
    # ambígua em padrões raros. "+" e "~" ficam, por causa do calc().
    trecho = re.sub(r"\s*([{};,>])\s*", r"\1", trecho)
    trecho = re.sub(r":\s+", ":", trecho)
    trecho = re.sub(r"\s+!", "!", trecho)
    return trecho.replace(";}", "}")


def minificar_css(texto: str) -> str:
    """Tira comentários, quebras de linha e espaços que o navegador
    ignora, sem nunca mexer dentro de aspas."""
    partes: list[str] = []
    fora: list[str] = []
    pos = 0
    for m in _TOKEN_CSS.finditer(texto):
        fora.append(texto[pos:m.start()])
        tok = m.group(0)
        if tok.startswith("/*"):
            fora.append(" ")
        else:
            if fora:
                partes.append(_compactar_fora_de_strings("".join(fora)))
                fora.clear()
            partes.append(tok)
        pos = m.end()
    fora.append(texto[pos:])
    if fora:
        partes.append(_compactar_fora_de_strings("".join(fora)))
    return "".join(partes).strip() + "\n"


def _pode_abrir_regex(anterior_char: str, anterior_palavra: str) -> bool:
    if not anterior_char:
        return True
    if anterior_char in _PONTUACAO_ANTES_REGEX or anterior_char == "\n":
        return True
    return anterior_palavra in _PALAVRAS_ANTES_REGEX


def _remover_comentarios_js(texto: str) -> str:
    """Remove comentários `/* ... */` e linhas puras `// ...` preservando
    strings (`"`, `'`, `` ` ``) e literais de regex (`/.../`)."""
    out: list[str] = []
    n = len(texto)
    i = 0
    ultimo_sig = ""
    ultima_palavra = ""
    while i < n:
        c = texto[i]
        # Strings simples, duplas e template literals
        if c in ('"', "'", "`"):
            inicio = i
            aspas = c
            i += 1
            while i < n:
                ch = texto[i]
                if ch == "\\":
                    i += 2
                    continue
                if ch == aspas:
                    i += 1
                    break
                i += 1
            out.append(texto[inicio:i])
            ultimo_sig = aspas
            ultima_palavra = ""
            continue
        if c == "/" and i + 1 < n:
            prox = texto[i + 1]
            # Comentário de bloco /* ... */
            if prox == "*":
                fim = texto.find("*/", i + 2)
                bloco = texto[i:n if fim == -1 else fim + 2]
                out.append("\n" if "\n" in bloco else " ")
                i = n if fim == -1 else fim + 2
                continue
            # Comentário de linha // ...
            if prox == "/":
                fim = texto.find("\n", i + 2)
                if fim == -1:
                    break
                i = fim
                continue
            # Literal de expressão regular /.../flags
            if _pode_abrir_regex(ultimo_sig, ultima_palavra):
                inicio = i
                i += 1
                em_classe = False
                while i < n:
                    ch = texto[i]
                    if ch == "\\":
                        i += 2
                        continue
                    if ch == "[":
                        em_classe = True
                    elif ch == "]":
                        em_classe = False
                    elif ch == "/" and not em_classe:
                        i += 1
                        while i < n and texto[i].isalpha():
                            i += 1
                        break
                    elif ch == "\n":
                        break
                    i += 1
                out.append(texto[inicio:i])
                ultimo_sig = "/"
                ultima_palavra = ""
                continue
        # Identificador (para reconhecer return/case/... antes de regex)
        if c.isalpha() or c in ("_", "$"):
            inicio = i
            i += 1
            while i < n and (texto[i].isalnum() or texto[i] in ("_", "$")):
                i += 1
            palavra = texto[inicio:i]
            out.append(palavra)
            ultimo_sig = palavra[-1]
            ultima_palavra = palavra
            continue
        out.append(c)
        if c == "\n":
            if ultimo_sig not in _PONTUACAO_ANTES_REGEX:
                ultimo_sig = "\n"
                ultima_palavra = ""
        elif not c.isspace():
            ultimo_sig = c
            ultima_palavra = ""
        i += 1
    return "".join(out)


def _strip_indent_js(texto: str) -> str:
    """Remove indentação inicial de linhas fora de template literals (`...`),
    preservando quebras de linha (seguro para ASI e regex)."""
    linhas_out: list[str] = []
    em_template = False
    for linha in texto.splitlines():
        if not em_template:
            linha = linha.strip()
            if not linha:
                continue
        else:
            linha = linha.rstrip()
        linhas_out.append(linha)
        i = 0
        n = len(linha)
        aspas = None
        while i < n:
            ch = linha[i]
            if ch == "\\":
                i += 2
                continue
            if em_template:
                if ch == "`":
                    em_template = False
            elif aspas:
                if ch == aspas:
                    aspas = None
            else:
                if ch in ('"', "'"):
                    aspas = ch
                elif ch == "`":
                    em_template = True
            i += 1
    return "\n".join(linhas_out) + "\n"


def minificar_js(texto: str) -> str:
    limpo = _remover_comentarios_js(texto)
    return _strip_indent_js(limpo)


def conteudo(pasta: Path, nome: str) -> "tuple[bytes, str] | None":
    """(bytes minificados, etag) do arquivo, ou None se não existir.
    Refaz só quando o arquivo muda (mtime/tamanho)."""
    if nome not in ARQUIVOS:
        return None
    pasta_res = Path(pasta).resolve()
    caminho = pasta_res / nome
    try:
        st = caminho.stat()
    except OSError:
        return None
    chave_arquivo = (st.st_mtime_ns, st.st_size)
    chave_cache = (str(pasta_res), nome)
    guardado = _cache.get(chave_cache)
    if guardado and guardado[0] == chave_arquivo:
        return guardado[1], guardado[2]
    with _trava:
        guardado = _cache.get(chave_cache)
        if guardado and guardado[0] == chave_arquivo:
            return guardado[1], guardado[2]
        texto = caminho.read_text(encoding="utf-8")
        mini = minificar_css(texto) if nome.endswith(".css") else minificar_js(texto)
        dados = mini.encode("utf-8")
        etag = hashlib.sha1(dados, usedforsecurity=False).hexdigest()[:20]
        _cache[chave_cache] = (chave_arquivo, dados, etag)
    return dados, etag
