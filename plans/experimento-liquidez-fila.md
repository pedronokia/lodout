# Experimento: venda mínima para os pontos de liquidez da fila (spread + book)

Desenhado em 01/12/2026, aprovado pelo usuário para desenho (não para aplicação).
**Nada aqui está aplicado. Nenhum peso muda antes do baseline de 17/12.**

## 1. O problema, medido ao vivo (01/12)

Com o CSMarketAPI, o livro de ofertas voltou completo para quase todos os
itens (`order_book_approx=False`). Efeito colateral: os fatores de fila
disparam para quase todo mundo e a nota virou "quem tem fila boa".

- `spread` (+25) em **137** dos ~281 itens; `book` (+20) em **251**;
  `supply_demand` em 140; `liquidity` em 23.
- Top 20 ao vivo: **média 93,5**, 4 itens com nota 100, 11 com 95+.
- Só 3 itens têm `nota_soma` > 100 (107/105/105): **o problema não é o teto**,
  é a combinação base 50 + spread 25 + book 20 = 95 antes de qualquer outro
  fator.

Caso didático (real, 01/12):

> **Desert Eagle | Blaze (Factory New)** — R$ 3.332,58.
> 39 à venda, **1 venda em 24 h**, **1.399 encomendas** a R$ 3.329,13
> (spread de R$ 3,45).
> Fatores: spread +25, book +20, momentum +5 → **nota 100**.
> A fila diz "muito procurada"; a venda diz que quase ninguém compra.

**Diagnóstico:** `spread_verdict` e `book_verdict` medem a *fila* (intenção),
não a *negociação* (execução). Com a fonte cobrindo todos os itens, isso
infla a nota de itens caros com fila grande e poucas vendas.

## 2. Hipótese

Exigir um mínimo de **vendas reais** para os pontos de liquidez da fila
(`spread` +25 e `book` +20) **melhora a ordenação** da nota — não a deixa
"mais alta", e sim mais útil para separar o que é negócio de verdade.

Métrica de sucesso é ordenação do futuro, nunca a média da nota: o backtest
diário já mostrou Spearman ~0,03 e a faixa 85-100 com a pior mediana a 365
dias (AGENTS.md, "Evidência histórica do modelo").

## 3. Variantes (só em calibração)

| Variante | Regra para dar spread/book |
|---|---|
| **V0** | controle: como está hoje (`_extra_verdict`) |
| **V1** | só se `volume_24h >= 5` |
| **V2** | só se `volume_24h >= 1` (zera o caso "nenhuma venda") |
| **V3** | spread/book × `min(1, volume_24h / 10)` (fila com poucas vendas pesa menos) |
| **V4** | como V2, mas usando `liquidity_depth.avg_volume` (média diária, menos sensível a um dia atípico) |

Observação de escala: o `volume_24h` do CSMarketAPI mede ~**0,89×** o da
Steam (mediana das razões, 275 itens). Os cortes precisam ser calibrados
**nessa escala**, não na da Steam.

## 4. Métricas

**Principal (para frente, ao vivo)** — `backtest.para_frente` em
`/api/health`:
- Spearman entre a nota exibida e o retorno a 30 dias, geral e por categoria
  (skins × caixas/cápsulas);
- **mediana do retorno a 30 dias dos itens que entraram no Top 20** (é onde a
  nota é consumida).

**Secundárias (saúde da nota):**
- distribuição: quantos itens em 100, em 95+;
- concentração por skin no Top 20 (a apresentação já tem dedup; aqui medimos
  o fenômeno, não a vitrine);
- **cobertura**: quantos itens ficam com 0 fatores positivos após o corte
  (o corte duro pode zerar fatores no rabo longo).

**Limitação importante:** o backtest histórico **não mede spread/book**
(não existe livro de ofertas histórico). Por isso a avaliação principal é o
**para-frente**, começando em 17/12. O histórico serve para os fatores de
preço, não para estes.

## 5. Desenho experimental

1. **Até 17/12 — congelar.** Nenhuma mudança de peso/fator. O baseline (V0) é
   o que o site vem exibindo; `notas_historico` guarda a foto diária.
2. **Em 18/12 — ler o baseline.** Apresentar o primeiro resultado do
   para-frente: Spearman geral e por categoria, retorno mediano do Top 20 e
   os casos extremos (DE Blaze e similares) a 30 dias.
3. **Replay em vez de esperar 30 dias por variante.** As notas são
   determinísticas a partir dos dados gravados. **Implementado em 01/12:**
   `preparar` passa a gravar o livro de ofertas por item por dia em
   `data/csmarket/livro_diario.sqlite3` (tabela `livro`), e
   `lodout/replay_liquidez.notas_do_dia(dia, nomes)` recalcula a nota de
   um dia pelo mesmo `scan_engine.scan_item(fonte="csmarket")`, alimentado
   por `contexto_do_dia(dia)` — sem rede e sem tocar no scan publicado.
   Antes disso só existia a listagem mais recente, então o replay era
   impossível. **Avaliador implementado em 01/12:**
   `replay_liquidez.avaliar` (Spearman nota × retorno a 30 dias, por
   skins/containers, e a mediana do retorno do Top 20) e
   `avaliar_variantes(dias, nomes, split_seed=...)` (V0–V4 com split por
   item). O gancho `signals._REGUA_LIQUIDEZ` fica `None` em produção e só é
   usado pelo replay (com restauração ao sair). Resta: rodar a avaliação em
   18/12, com o baseline do para-frente, e apresentar a confirmação.
4. **Split por item** (`score_backtest.split_itens`, seed `_FATORES_SEED`,
   70/30, estratificado por `is_container`): variantes são calibradas em
   calibração; a escolhida é avaliada **uma única vez** em confirmação.
   **O número reportado é o da confirmação.** Se reprovar, não se ajusta e
   não se roda de novo (regra do docstring de `split_itens`).
5. **Critério de decisão:** adotar a variante se, em confirmação, ela
   melhorar a métrica principal **sem** (a) deixar uma fatia grande dos
   itens com 0 fatores positivos e **sem** (b) piorar a diversidade do Top
   20. Caso contrário, fica V0.

## 6. O que apresento em 18/12

1. Baseline V0 com números (o que a nota atual acertou/errou a 30 dias).
2. Replay das variantes V1–V4, com a métrica principal e a cobertura.
3. Recomendação clara: adotar ou não, e por quê — **com a confirmação, não
   com a calibração**.

## 7. O que não fazer

- Mudar pesos, tetos ou fatores antes do baseline de 17/12.
- Ajustar a variante depois de ver a confirmação.
- Apresentar o resultado como promessa de retorno (a nota descreve o
  passado; não prevê o futuro).
- Mexer em mais de um fator por vez.

## 8. Estado em 01/12

Desenho aprovado pelo usuário. Auditoria de acessibilidade das páginas
(/ranking, /item, /comparar, /metodo, /faq, /glossario, /conta e
/conta/historico) feita no mesmo dia: **0 violações**; 2 incompletos de ARIA
corrigidos (`role="img"` nos spans de pontos do item e remoção do
`role="rowgroup"` redundante no corpo vazio da conta).

## 9. Wave 17, Lote 1 (05/12): o teste de 17/12 pronto para ler

O teste para a frente teria saído vazio em 17/12: o preço 30 dias depois vinha
só das cópias da Steam, paradas desde ~27/11. Corrigido para a série diária
em dólar do CSMarketAPI (detalhes no AGENTS.md). O resultado já sai separado
em: todos, skins x caixas, Top 20 do dia x todos, régua em vigor no dia da
nota e calibração x confirmação (mesma semente dos fatores).

**Cuidado na leitura de 17/12:** os primeiros pares são notas de 17/11 a
30/11, dadas com o livro de ofertas da STEAM (aproximado, de um só desgaste).
O baseline V0 desta régua do CSMarketAPI (livro completo) só tem pares a 30
dias a partir de ~31/12; o replay das variantes V1-V4
(`replay_liquidez.avaliar_variantes`) também. Então em 18/12 dá para
apresentar o resultado da régua antiga e o calendário, não a decisão das
variantes.
