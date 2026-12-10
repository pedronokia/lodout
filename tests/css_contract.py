"""Helpers para testar CSS minificado sem depender de espaços de formatação."""
from __future__ import annotations

from bisect import bisect_left
from pathlib import Path


def _compactar(texto: str) -> "tuple[str, list[int]]":
    """Remove espaços/comentários e devolve o mapa para posições do texto bruto."""
    out: list[str] = []
    mapa: list[int] = []
    aspas = ""
    escapada = False
    comentario = False
    i = 0
    while i < len(texto):
        ch = texto[i]
        if comentario:
            if ch == "*" and i + 1 < len(texto) and texto[i + 1] == "/":
                comentario = False
                i += 2
            else:
                i += 1
            continue
        if aspas:
            out.append(ch)
            mapa.append(i)
            if escapada:
                escapada = False
            elif ch == "\\":
                escapada = True
            elif ch == aspas:
                aspas = ""
            i += 1
            continue
        if ch in "\"'":
            aspas = ch
            out.append(ch)
            mapa.append(i)
            i += 1
            continue
        if ch == "/" and i + 1 < len(texto) and texto[i + 1] == "*":
            comentario = True
            i += 2
            continue
        if not ch.isspace() and ch != ";":
            out.append(ch)
            mapa.append(i)
        i += 1
    return "".join(out), mapa


class CssText(str):
    """Texto CSS cujo ``in``, ``find`` e ``index`` ignoram formatação."""

    def __new__(cls, texto: str):
        return super().__new__(cls, texto)

    def _compacto(self) -> "tuple[str, list[int]]":
        return _compactar(str(self))

    def __contains__(self, item: object) -> bool:
        if not isinstance(item, str):
            return False
        compacto, _ = self._compacto()
        esperado, _ = _compactar(item)
        return esperado in compacto

    def find(self, sub: str, start: int = 0, end: int = -1) -> int:
        compacto, mapa = self._compacto()
        esperado, _ = _compactar(sub)
        if not esperado:
            return start
        inicio = bisect_left(mapa, start)
        fim = len(compacto) if end < 0 else bisect_left(mapa, end)
        pos = compacto.find(esperado, inicio, fim)
        return mapa[pos] if pos >= 0 else -1

    def rfind(self, sub: str, start: int = 0, end: int = -1) -> int:
        compacto, mapa = self._compacto()
        esperado, _ = _compactar(sub)
        if not esperado:
            return start
        inicio = bisect_left(mapa, start)
        fim = len(compacto) if end < 0 else bisect_left(mapa, end)
        pos = compacto.rfind(esperado, inicio, fim)
        return mapa[pos] if pos >= 0 else -1

    def index(self, sub: str, start: int = 0, end: int = -1) -> int:
        pos = self.find(sub, start, end)
        if pos < 0:
            raise ValueError(f"substring not found: {sub!r}")
        return pos

    def rindex(self, sub: str, start: int = 0, end: int = -1) -> int:
        pos = self.rfind(sub, start, end)
        if pos < 0:
            raise ValueError(f"substring not found: {sub!r}")
        return pos

    def count(self, sub: str, start: int = 0, end: int = -1) -> int:
        compacto, mapa = self._compacto()
        esperado, _ = _compactar(sub)
        if not esperado:
            return 0
        inicio = bisect_left(mapa, start)
        fim = len(compacto) if end < 0 else bisect_left(mapa, end)
        return compacto.count(esperado, inicio, fim)

    def __getitem__(self, chave):
        valor = super().__getitem__(chave)
        if isinstance(chave, slice):
            return CssText(valor)
        return valor

    def lower(self) -> "CssText":
        return CssText(super().lower())

    def upper(self) -> "CssText":
        return CssText(super().upper())

    def strip(self, chars: str | None = None) -> "CssText":
        return CssText(super().strip(chars))

    def lstrip(self, chars: str | None = None) -> "CssText":
        return CssText(super().lstrip(chars))

    def rstrip(self, chars: str | None = None) -> "CssText":
        return CssText(super().rstrip(chars))

    def replace(self, velho: str, novo: str, count: int = -1) -> "CssText":
        return CssText(super().replace(velho, novo, count))


def css_text(caminho: str | Path) -> CssText:
    return CssText(Path(caminho).read_text(encoding="utf-8"))


def css_rule(css: str | CssText, seletor: str) -> CssText:
    """Última regra do seletor, sem depender de espaços ou quebras."""
    texto = css if isinstance(css, CssText) else CssText(css)
    inicio = texto.rfind(seletor)
    if inicio < 0:
        raise ValueError(f"regra não encontrada: {seletor}")
    abre = texto.find("{", inicio)
    fecha = texto.find("}", abre)
    if abre < 0 or fecha < 0:
        raise ValueError(f"bloco incompleto: {seletor}")
    return texto[abre + 1:fecha]


def css_block(
    css: str | CssText,
    inicio: str,
    ultima: bool = True,
) -> CssText:
    """Conteúdo do bloco iniciado por `inicio`, incluindo mídia aninhada."""
    texto = css if isinstance(css, CssText) else CssText(css)
    pos = texto.rindex(inicio) if ultima else texto.index(inicio)
    abre = texto.find("{", pos)
    if abre < 0:
        raise ValueError(f"bloco não encontrado: {inicio}")
    profundidade = 1
    aspas = ""
    escapada = False
    for i in range(abre + 1, len(texto)):
        ch = texto[i]
        if aspas:
            if escapada:
                escapada = False
            elif ch == "\\":
                escapada = True
            elif ch == aspas:
                aspas = ""
            continue
        if ch in "\"'":
            aspas = ch
        elif ch == "{":
            profundidade += 1
        elif ch == "}":
            profundidade -= 1
            if profundidade == 0:
                return texto[abre + 1:i]
    raise ValueError(f"bloco incompleto: {inicio}")


def css_rule_containing(
    css: str | CssText,
    seletor: str,
    declaracao: str,
) -> CssText:
    """Última regra do seletor que contém a declaração indicada."""
    texto = css if isinstance(css, CssText) else CssText(css)
    pos = texto.rfind(seletor)
    while pos >= 0:
        abre = texto.find("{", pos)
        fecha = texto.find("}", abre)
        bloco = texto[abre + 1:fecha]
        if declaracao in bloco:
            return bloco
        pos = texto.rfind(seletor, 0, pos)
    raise ValueError(f"regra não encontrada: {seletor} com {declaracao}")
