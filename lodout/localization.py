"""Localizacao de nomes de skins/itens do CS2 para pt-BR.

Steam Community Market API sempre retorna `market_hash_name` em ingles
(contrato fixo da API). Pra exibir bonito no UI, aplicamos
transformacoes rule-based aqui — sem mexer nos dados persistidos
ou no que e enviado pra Steam.

Regras:
- Wear conditions (Field-Tested -> Testada em Campo etc.)
- Prefixos de tipo (Sticker | -> Adesivo |, Music Kit | -> ...)
- Sufixo de caixa ("X Case" -> "Caixa X")
- Caixas populares tem traducao curada em _CASE_NAMES

Nomes proprios (armas: AK-47, AWP; skins: Redline, Asiimov;
eventos: Berlin 2019; jogadores: chelo) nao sao traduzidos.
"""
from __future__ import annotations

import json
import re
from pathlib import Path


# ── Wear conditions (vem no final do nome) ────────────────────
_WEARS = [
    ("(Factory New)", "(Nova de Fábrica)"),
    ("(Minimal Wear)", "(Pouco Usada)"),
    ("(Field-Tested)", "(Testada em Campo)"),
    ("(Well-Worn)", "(Bem Desgastada)"),  # nome da Steam em pt-BR (era "Bastante Usada" até 17/11)
    ("(Battle-Scarred)", "(Veterana de Guerra)"),
]


# ── Prefixos de tipo ──────────────────────────────────────────
# Ordem importa: prefixos mais especificos primeiro.
_PREFIXES = [
    ("Sealed Graffiti | ", "Grafite Lacrado | "),
    ("Sticker | ", "Adesivo | "),
    ("Music Kit | ", "Trilha Sonora | "),
    ("Graffiti | ", "Grafite | "),
    ("Patch | ", "Emblema | "),
]


# ── Caixas, terminais e coleções: nomes oficiais do jogo ──────
# Vêm de `nomes_ptbr.json` (scripts/gerar_nomes_ptbr.py), tirados dos
# arquivos do jogo. Até 24/12 eram escritos à mão e quase todos estavam
# errados. Nunca escreva tradução aqui: sem nome oficial, fica o inglês.
_NOMES = json.loads(
    (Path(__file__).with_name("nomes_ptbr.json")).read_text(encoding="utf-8"))
_CASE_NAMES: "dict[str, str]" = _NOMES["caixas"]
_COLECOES: "dict[str, str]" = _NOMES["colecoes"]


def nome_colecao(nome_en: str) -> str:
    """"The Recoil Collection" -> "Coleção do Coice"; sem nome oficial, só o
    formato muda ("Coleção X")."""
    if nome_en in _COLECOES:
        return _COLECOES[nome_en]
    meio = re.sub(r"^The\s+", "", nome_en or "")
    meio = re.sub(r"\s+Collection$", "", meio).strip()
    return f"Coleção {meio}" if meio else nome_en


_CASE_SUFFIX_RE = re.compile(r" Case$")


def _localize_wear(s: str) -> str:
    for en, pt in _WEARS:
        if s.endswith(en):
            return s[: -len(en)].rstrip() + " " + pt
    return s


def _localize_prefix(s: str) -> str:
    for en, pt in _PREFIXES:
        if s.startswith(en):
            return pt + s[len(en):]
    return s


def localize_name(name: str) -> str:
    """Aplica localizacao pt-BR ao market_hash_name pra exibicao.

    Nao muda o nome original; apenas retorna uma string nova para o UI.
    """
    if not name:
        return ""

    # Caixa com nome curado tem precedencia (match exato)
    if name in _CASE_NAMES:
        return _CASE_NAMES[name]

    s = _localize_wear(name)
    s = _localize_prefix(s)

    # Caixa generica: "X Case" -> "Caixa X" (so se nao casou wear nem prefix)
    if s == name and _CASE_SUFFIX_RE.search(s):
        s = "Caixa " + _CASE_SUFFIX_RE.sub("", s)

    return s
