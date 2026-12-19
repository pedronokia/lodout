# Franquia do GitHub Actions em janeiro de 2027

Status: **aprovado pelo usuário em 19/12** (cortes A–E, com A ajustado para
2x por semana; teto de 25 publicações; F como regra do mês). Os cortes
estão prontos no branch `claude/magical-bardeen-yppq5x` e vão ao ar no
mesmo push da publicação 1 de janeiro. Repositório segue privado, sem
cartão.

## Como os números foram medidos (19/12)

- Fonte: API de rodadas do repositório (`actions/runs` + `jobs` de cada
  rodada), 1.039 rodadas de 01 a 19/12. Minuto cobrado = duração de cada
  job arredondada para cima ao minuto (regra de cobrança do GitHub, Linux 1x).
- O repositório virou privado em 06/12: antes disso os minutos eram grátis.
  Somando de 06/12, a conta chega a 2.000 min em **15/12 03:24 UTC**, e o
  bloqueio apareceu às 15:09 do mesmo dia. O método bate com a cobrança com
  folga de poucas horas e serve para acompanhar janeiro.
- Total de 06 a 15/12: **2.111 min em 10 dias** (211 min/dia).

## 1. Quanto cada workflow custou (06-15/12)

| Workflow | Tipo | Rodadas | Min/rodada | Total |
|---|---|---:|---:|---:|
| tests | publicação (push no main 189, branch 45, PR 5, agendado 2) | 242 | 6,8 média (completa 8–12, só visual 2) | **1.640** |
| deploy | publicação (88 "pulados" custam 0) | 197 | 1–2 (até 5 com worker) | 207 |
| manutencao-vm | manual | 48 | 1,7 | 83 |
| imagens-base | publicação | 40 | 2 | 81 |
| criar-ampere | agendado (1x/dia) | 10 | 4,4 | 44 |
| dependabot (atualizações) | automático | 10 | 1,5 | 15 |
| health-check | agendado (a cada 6 h) | 14 | 1 | 14 |
| backup-offsite | agendado (1x/dia) | 9 | 1 | 9 |
| tls-check | agendado (1x/dia) | 9 | 1 | 9 |
| teste-csmarketapi | manual | 8 | 1,1 | 9 |
| **Total** | | **627** | | **2.111** |

- Publicação (tests + deploy + imagens-base): **1.928 min (91%)**.
- Agendado automático: **76 min (4%)**. Manual: **92 min (4%)**.
- Ritmo de dezembro: 186 pushes no `main` em 10 dias (~19/dia, 3x a regra
  de ~6/dia). Rodadas do `tests` que falharam: 82, **451 min (27% do tests)**
  — 27 na comparação visual, 27 no pytest, 28 sem passo marcado.
- Rodada completa do `tests` hoje: pytest com cobertura **8 a 11,5 min**
  (o mesmo pytest sem cobertura leva ~1,8 min aqui), Chromium + telas ~1 min.

## 2. Agendados em janeiro, sem nenhuma publicação

| Item | Conta | Min/mês |
|---|---|---:|
| health-check | 4/dia × 31 × 1 | 124 |
| criar-ampere | 31 × 4,4 | 136 |
| backup-offsite | 31 × 1 | 31 |
| tls-check | 31 × 1 | 31 |
| tests agendado (segunda) | ~4 × 1–2 | ~10 |
| **Subtotal agendado** | | **~332 (17%)** |
| PRs do Dependabot (tests de pull request, segundas) | observado 44 min em 10 dias | ~135 |
| **Automático total** | | **~467 (23%)** |

Sobra para publicar e manutenção: **~1.530 min**.

## 3. Orçamento de janeiro

| Fatia | Min |
|---|---:|
| Franquia | 2.000 |
| Automático (sem cortes) | −467 |
| Reserva de segurança (20%) | −400 |
| Manutenção manual (manutencao-vm, testes de fonte) | −150 |
| **Para publicar** | **~980** |

Custo de 1 publicação: imagens-base 2 + tests completo no main ~12 +
deploy ~2 = **~16 min**; planejado com **20 min** (falha ocasional, push só
de imagens). Cabem **~49 publicações**; o teto proposto é bem menor:

- **25 publicações no mês (~500 min), no máximo 6 por semana e 2 por dia.**
- Com isso o mês fecha em ~1.120 min (56%) sem cortes. **Com os cortes
  aprovados (A em 2x por semana + B, C, D, E), fecha em ~840 min, ~42% da
  franquia.**

## 4. Cortes sem perda real (aprovados em 19/12, prontos no branch)

| # | Corte | Economia/mês | O que se perde |
|---|---|---:|---|
| A | criar-ampere: 2x/semana (aprovado; parar economizaria 136) | ~96 | Menos tentativas de pegar a VM Ampere (as rodadas de dez. levam ~4,4 min, sinal de que ainda tentam criar). Dá para disparar à mão quando quiser. |
| B | health-check: 6 h → 12 h | 62 | Queda do site percebida em até 12 h (em vez de 6). O `/status` e o Discord do worker seguem. |
| C | tls-check: diário → semanal | 27 | Aviso de certificado até 7 dias depois; o Caddy renova sozinho 30 dias antes. |
| D | Dependabot: semanal → mensal (atualizações de segurança continuam imediatas, são separadas) | ~100 | Atualizações de versão chegam 1x por mês. |
| E | Cobertura mais rápida: `COVERAGE_CORE=sysmon` (Python 3.12) no passo do pytest | ~3–5 min por publicação, ~100 em 25 | Nada no resultado. **Medido em 19/12** (suíte inteira, `-n 2`, local): 219 s → 143 s (−35%), relatório de cobertura idêntico arquivo por arquivo (16.705 linhas, 92%). Na CI o pytest leva 8–11,5 min; −35% dá ~3–4 min por publicação. |
| F | Disciplina, sem mudar workflow: suíte local e imagens-base ANTES do push (regras 1 e 2) | até ~400 (em dez. foram 451 em falhas) | Nada. |
| G | backup-offsite | 0 — **manter diário** | — |

Economias que já existem e estão funcionando (conferido nas rodadas):
`paths-ignore` de `*.md`/`plans/**`/`docs/**`; push só de imagens-base roda
só a parte visual (~2 min, 47 rodadas em dez.); `cancel-in-progress` no
tests e no imagens-base (5 rodadas substituídas, 26 min); deploy "pulado"
não cobra. Não achei economia quebrada. O que custou caro foi o volume de
pushes e as falhas, não um mecanismo desligado.

Com A (parar) + B + C + D + E o automático cairia para ~142 min/mês.
**Decisão do usuário (19/12): A fica em 2x por semana (segunda e quinta,
~40 min/mês, economia de ~96 em vez de 136) para manter a chance de pegar
capacidade da Ampere em São Paulo.** Com isso o automático fica em
**~182 min/mês** e cada publicação em ~12 min (com E). Previsão do mês:
~42% da franquia.

No tls-check semanal o aviso passou de 14 para 21 dias antes do
vencimento, para chegar com pelo menos 14 dias de folga.

**F é regra do mês, sem exceção:** suíte local e imagens-base antes de
cada push no `main`.

## 5. Ordem das publicações de janeiro

1. **Publicação 1 (01-02/01): rodada de verdade de rótulo.** No branch:
   `imagens-base` (2 min), commitar os PNGs que mudaram, trazer o `main`,
   suíte local, **1 push no main** (tests ~12 + deploy ~2, sem
   `[restart-worker]`: tudo é exibição). Conferir no ar a AWP | Hyper Beast
   e a Sport Gloves | Vice. Os cortes aprovados (A–E) entram **no mesmo
   push**: mudança em `.github/` roda o tests de qualquer jeito, e a
   economia começa no dia 1. Custo: ~16 min.
2. **Leitura do para-frente (~31/12) e da régua de 15/12 (~14/01):** só
   leitura, sem publicação. Se o usuário decidir mudar peso, isso vira UMA
   publicação com `[restart-worker]` (~18 min).
3. **Depois:** juntar no branch por semana (correções de texto, ajustes de
   tela, changelog) e publicar em lote, no máximo 6 por semana. Regerar
   imagens-base 1x por publicação. Manutenção na VM (`manutencao-vm`) em
   modos agrupados, não um por vez.

## 6. Regra prática para o mês

- **Teto (aprovado em 19/12):** 25 publicações no mês, no máximo 6 por
  semana e 2 por dia.
- **Marcos de consumo (aprovados)**, contando de 01/01: 25% até 08/01, 50% até 15/01,
  75% até 23/01.
- **Passou de 50% antes do dia 15:** congelar publicações que não são
  correção, aplicar os cortes ainda não aplicados (A, B, C), juntar tudo
  numa publicação semanal e parar testes manuais de fonte.
- **Passou de 85%:** só correção urgente; agendados no mínimo (backup
  continua).
- **Acompanhar sem a página de cobrança** (opções, escolha do usuário):
  1. Na sessão, a pedido: soma das rodadas pela API (o mesmo método deste
     plano, que bateu com o bloqueio de 15/12), sem custo de Actions.
  2. Uma tarefa agendada desta sessão 1x por semana (segunda) que faz a
     soma e traz o número e o marco da semana.
  3. Um passo dentro do `tests` agendado de segunda que soma e avisa no
     Discord do admin acima de 50% (custa ~0 min a mais, mas mexe em
     workflow).
