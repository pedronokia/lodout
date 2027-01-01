# Resiliência da coleta: mapa, alternativas e plano B

Pedido do Pedro em 24/12/2026: "Frente de resiliência da coleta". Este
documento é **só diagnóstico e proposta**: nada aqui mudou código,
nota, peso ou preço. Nenhum cartão nem serviço pago foi cadastrado. O site
não nomeia fornecedor no texto visível. Os nomes técnicos aparecem só aqui,
num documento interno.

Fontes do diagnóstico:

- Código no commit `9a4ecb51`.
- Workflow `manutencao-vm`, só leitura:
  - modo `csmarket-disponivel`, run 51509128872;
  - modo `saude`, run 51509138412.
- Tabela pública do `/status` (horários de Brasília).

---

## Etapa 1 — Mapa: de onde vem cada dado e o que acontece quando a fonte para

### 1.1 Quem traz o quê hoje

| Dado | Fonte principal (diária, por item) | Reserva 1 (1 arquivo/dia, mercado inteiro) | Reserva 2 (arquivo público) | Último recurso |
|---|---|---|---|---|
| Menor anúncio (preço) | CSMarketAPI `listings/latest`: 1 crédito por item; renova a cada 20 h, e o Top 20 a cada 6 h | Skinstrack `/v2/free/items`: até 4 h de atraso; 50 chamadas/mês, usa 1/dia | CSGOTrader `steam.json`: `last_24h` é preço de VENDA, não de anúncio | Item do ciclo anterior: 48 h, ou 30 dias se veio de outra régua |
| Maior encomenda (preço) | CSMarketAPI `bid` | Skinstrack `meta.buy_order` (sempre em dólar) | — | anterior |
| **Número de encomendas (fila)** | CSMarketAPI `bid_volume` | **nenhuma** | **nenhuma** | anterior |
| Anúncios à venda | CSMarketAPI `listings` | Skinstrack `count` | — | anterior |
| **Vendas nas últimas 24 h** | CSMarketAPI `volume_24h` | **nenhuma** (o `volume` vem 0) | **nenhuma** | anterior |
| Vendas por dia (histórico) | CSMarketAPI `/sales`, 1x/semana, SQLite `vendas` | cópia da Steam até 27/11 e 1 ponto/dia do menor anúncio | — | — |
| Preço do catálogo amplo (~32 mil itens) | Skinstrack | CSGOTrader (só item com preço de mais de 36 h) | — | — |

O que já fica guardado e pode ser reaproveitado, sem rede:

- `data/csmarket/livro_diario.sqlite3`: um registro por item por dia, desde
  01/12, com menor anúncio, maior encomenda, **encomendas**, anúncios,
  **vendas 24 h**, mediana e a hora do dado na fonte.
- `data/csmarket/historico.sqlite3` (tabela `vendas`): mediana e **número
  de vendas por dia**. É renovado 1x por semana, então chega a 7 dias de
  atraso.
- `data/skinstrack/historico.sqlite3`: 1 ponto por dia, mercado inteiro
  (menor anúncio, anúncios, maior encomenda).

### 1.2 Fatores da nota que dependem da fila e das vendas do dia

Os pesos são os de 15/12, congelados. Esta tabela só descreve o que entra
e o que sai.

| Fator | Pontos | Precisa de | Na reserva (Skinstrack) |
|---|---|---|---|
| `spread` | +14 / -12 | maior encomenda e menor anúncio | **fica** (a encomenda vem em dólar) |
| `book` (quem domina a fila) | +10 / -10 | **nº de encomendas** e de anúncios | **sai** |
| `supply_demand` | +15 / +10 / -10 | **vendas 24 h** e anúncios | **sai** |
| `liquidity` ("Muito negociado") | +5 | **vendas 24 h** | **sai** |
| `desconto_curto` | +5 | **vendas 24 h** (≥ 20) | **sai** |
| `liquidity_depth` | +4 / -6 / -10 | anúncios e vendas por dia do histórico | sai na maior parte (sem vendas por dia novas) |
| tendência, momentum, drawdown, maior preço, caixa | — | preço e histórico | ficam |

Na reserva 2 (só CSGOTrader) sai também o `spread`, porque esse arquivo não
traz a maior encomenda.

### 1.3 O que acontece em cada tipo de parada

Regras em `fonte_csmarket.preparar`, `worker.run_once` e
`_manter_do_ciclo_anterior`.

**A. A fonte principal para por inteiro.** Aconteceu em 07/12: a resposta
vinha 200, com crédito cobrado, mas `available: false` em todo item.

- As 5 primeiras listagens pagas são a sonda. Sem nenhuma fresca (menos de
  12 h), o ciclo para de consultar e custa só 5 créditos.
- Com menos de 50% dos alvos utilizáveis, o ciclo **inteiro** roda pela
  reserva 1, registra `reserva: true` e grava a hora em `reserva.json`.
- A rodada rápida do Top 20 (a cada 6 h) fica suspensa enquanto houver
  `fonte_parada`.
- **Duração mínima: 24 h.** O ciclo de reserva conta como sucesso, e o
  próximo só vem no intervalo normal (24 h). Se a fonte voltar 1 h depois,
  ninguém percebe até o dia seguinte. Não existe uma nova sonda mais cedo.

**B. A fonte para em grande parte.** Em 22/12, só 35 de 287 listagens
vieram com preço.

- Depois das 30 primeiras listagens, se menos de 15 estão frescas, o ciclo
  para de consultar e cai na reserva, como em A.
- É **tudo ou nada**: os itens que vieram com fila de hoje também perdem a
  fila no site, porque o ciclo inteiro passa a ser da reserva.

**C. A fonte para em parte**, com 50% ou mais dos itens úteis: foi o que
aconteceu em 21/12 e 23/12.

- O ciclo é normal e **não aparece aviso nenhum** (`reserva.ativa()` é
  falso).
- Item sem listagem nesse ciclo fica com o resultado do ciclo anterior:
  - por 48 h, se esse resultado veio da mesma fonte;
  - por **30 dias**, se veio da reserva (outra régua). Nesse caso fica
    marcado `fora_da_fonte` e sai da disputa do Top 20.
- Uma listagem com `available` e preço conta como útil mesmo com a hora do
  dado na fonte antiga. Na foto de hoje:
  - 210 de 288 tinham preço;
  - pela hora do dado na fonte: 183 com menos de 24 h, 55 com menos de
    72 h e 31 com mais de 72 h;
  - esses itens entram na nota como se fossem do dia, com a data da fonte
    em `coletado_em`.
- A rodada do Top 20 roda e termina com "faltaram itens" (13, 16 e 19 de
  20 nas três últimas).

**D. A fonte principal e a reserva 1 param juntas.** O ciclo roda só com o
CSGOTrader, a reserva 2: só preço, sem encomenda, anúncios, fila nem
vendas.

**E. Tudo para.** O ciclo não grava nada e o site segue com a coleta
anterior inteira. Tenta de novo em 1 h, 2 h e 4 h. O `/status` mostra "Sem
preços novos".

### 1.4 O que aconteceu de fato (medido em 24/12)

As datas são de Brasília.

| Dia | Coleta | Tipo |
|---|---|---|
| 14 a 16/12 | 274/275 de 288 (+7) | normal |
| 17, 18, 19, 20/12 | 274/275 de 288 | **reserva** (sem fila nem vendas) |
| 21/12 | 165 de 288 (+117 mantidos) | **parcial C**, sem aviso |
| 22/12 03h39 | 0 de 288 | E: "Sem preços novos" |
| 22/12 04h56 | 275 de 288 | **reserva** |
| 23/12 05h34 | 205 de 288 (+77 mantidos) | **parcial C**, sem aviso (cobertura 71,2%) |

- Ciclos de reserva registrados: 08, 09 e 10/12 e 17, 18, 19, 20 e 22/12.
- **Desde 17/12 não houve nenhuma coleta completa normal.** O último dia
  inteiro com fila ao vivo para quase todos os itens foi 16/12.
- No dia 23, os 77 mantidos vieram do ciclo de reserva do dia 22. Ficam no
  site com a régua da reserva e fora do Top 20 por até 30 dias.
- Gasto: 257 créditos no último ciclo, com estimativa de 7.710 por mês
  contra os 20 mil do plano.

Achado lateral. A leitura de **inventário** na Steam, que vai a
`steamcommunity.com`, não leva 429 desde 11/12. O placar de 18 a 24/12 deu
100% "ok", e o último 429 foi em 11/12 às 14h12 UTC. O Mercado é mais
vigiado que o inventário, então isso não prova que ele voltou. Mesmo assim,
é o primeiro sinal de que o bloqueio de 28/11 pode ter afrouxado.

### 1.5 O que o visitante vê em cada caso

| Caso | Home e Ranking | Item | /status |
|---|---|---|---|
| Normal | sem aviso | nota completa; "Nas últimas 24 h: N vendas. Agora: X encomendas…" | "Sucesso" |
| A/B (reserva) | caixa "A última coleta não trouxe a fila de encomendas nem as vendas do dia…" | selo "Nota parcial" e bloco `#dado-da-nota`; a linha de vendas/encomendas some; Ranking e favoritos não comparam nota entre réguas | **"Sucesso"**, igual ao dia normal |
| C (parcial) | **sem aviso** | itens novos completos; os mantidos com preço e nota do ciclo anterior (data em `coletado_em`); os que vieram da reserva ficam "Nota parcial" e fora do Top 20 | "Sucesso — 205 de 288 (+77 mantidos)" |
| D | aviso da reserva | sem spread também | "Sucesso" |
| E | nada muda; o rodapé mostra a idade crescendo | igual ao anterior | "Sem preços novos" |

Lacunas de honestidade encontradas:

1. O `/status` chama de "Sucesso" um dia inteiro sem fila.
2. A parada parcial (C) não avisa ninguém, mesmo com 27% dos itens
   parados.
3. Uma listagem antiga da fonte (72 h ou mais) entra na nota como do dia.

---

## Etapa 2 — Alternativas para a fila de encomendas e as vendas do dia

Critérios usados para cada alternativa:

- **Custo**: dinheiro e créditos.
- **Limite de uso**.
- **Risco de bloqueio**: de a fonte cortar ou de a Steam marcar o IP.
- **Esforço**: o que muda no código.
- **Efeito na nota**: só que fatores entram ou saem. Nenhum peso muda.

### 2.1 Reaproveitar dado já guardado, com a idade declarada

**R1. Fila guardada (livro diário).** Para o item sem listagem fresca,
usar o último registro bom de `livro_diario.sqlite3` (encomendas, maior
encomenda, anúncios) com até N dias. Sugestão: 3 dias para a fila.

- Custo: 0. Sem rede. Sem risco de bloqueio.
- Limite: só serve para item que já teve um dia bom desde 01/12. Hoje,
  quase todos os 288 alvos têm.
- Esforço: baixo a médio.
  - `pagina_e_overview` passa a ler o livro quando a listagem do dia não
    serve.
  - O resultado leva `idade_fila_h` e `origem_fila = "guardada"`.
  - Testes do recorte de idade.
- Na nota: `book` volta, com a fila de N dias atrás comparada aos anúncios.
  Os anúncios podem ser os de hoje, que vêm da reserva 1. Mistura idades,
  e por isso precisa de régua própria no para-frente: `fila_guardada`, fora
  de `csmarket_livro_completo`.

**R2. Vendas do dia pela média recente.** No lugar das "vendas 24 h", usar
a média de vendas por dia dos últimos 7 dias. Vem da tabela `vendas`, que
já existe e é renovada 1x por semana, ou do próprio livro diário (`vendas
24 h` de cada dia).

- Custo: 0. Sem rede.
- Limite: chega a 7 dias de atraso pela tabela semanal; pelo livro diário,
  só do último dia bom.
- Esforço: baixo. É uma função de leitura e o campo `origem_vendas =
  "media_7d"`.
- Na nota: `supply_demand`, `liquidity` e `desconto_curto` voltam com um
  dia típico, não com o dia de hoje. Fica mais estável e menos sensível a
  pico, então também precisa de régua própria.

**R3. Reserva por item, em vez de tudo ou nada.** Hoje, com menos de 50%
de itens úteis, o ciclo inteiro vira reserva. A troca: cada item usa o
melhor dado que tem.

- Item com listagem fresca: fica com a fila de hoje.
- Item sem listagem fresca: preço da reserva 1, mais R1 e R2.

Ficha:

- Custo: 0.
- Esforço: médio. Mexe no `run_once`, que passa a montar o contexto por
  item, no `scan_engine` com `fonte` por item, e em testes.
- Na nota: os itens que vieram frescos não perdem fila e vendas. Em 22/12
  seriam 35 itens com a nota completa, em vez de nenhum.

**R4. Sair cedo da reserva.** Com `fonte_parada`, refazer a sonda de 5
créditos a cada 6 h, no lugar da rodada do Top 20. Se ela voltar fresca,
roda um ciclo normal na hora, sem esperar as 24 h.

- Custo: até 20 créditos/dia (cerca de 600/mês), dentro da folga: o mês
  está em ~7,7 mil de 20 mil.
- Esforço: baixo, no `_dormir_com_rodadas_top`.
- Na nota: nada muda. O dia em reserva fica mais curto.

**R5. Listagem velha não conta como do dia.** Em `disponiveis` e
`pagina_e_overview`, só aceitar como "de hoje" a listagem com dado da fonte
de menos de 36 h. A mais velha cai em R1 e R2, com a idade dita.

- Custo: 0. Esforço: baixo.
- Na nota: os ~31 itens com dado de 72 h ou mais deixam de passar por dado
  do dia.

### 2.2 Outras fontes

**F1. Pricempire, plano "Trader" grátis, que já está ligado.**

- A chave já está no segredo `PRICEMPIRE_API_KEY`, e o código
  (`precos_lojas.atualizar_pricempire`) baixa 1 arquivo por dia com a
  referência Buff163.
- O cliente oficial mostra `provider_key: 'steam'` com `price` e `count`
  (anúncios) no mesmo endpoint. A doc paga cita a fonte `steam_buy`, a
  maior encomenda.
- **Não está confirmado** se o plano grátis entrega `steam_buy` e se traz o
  NÚMERO de encomendas. Vendas 24 h ficam em `getItemMetas`, que é pago.

Ficha:

- Custo: 0. São 1.000 requisições por mês; hoje usa ~30.
- Limite: 1 chamada por dia já traz o mercado inteiro.
- Risco: o plano grátis pode mudar (já mudou: "Trader plan is now free").
- Esforço: baixo. O leitor já existe; é só outro `provider_key`.
- Na nota:
  - Se trouxer o preço e os anúncios da Steam: vira uma segunda fonte ao
    vivo para preço e anúncios, independente da primeira.
  - Se trouxer `steam_buy` com contagem: `book` volta ao vivo.
  - Vendas 24 h não voltam.
- Para saber: 1 chamada de teste pelo workflow `teste-csmarketapi`, gasto
  grátis, mostrando só os nomes de campos e as contagens.

**F2. Mercado da Steam direto, dentro dos limites dela.**

Endpoints que entram aqui:

- `priceoverview`: menor anúncio, mediana e **vendas 24 h**, 1 por item.
- A página do item (modo `pagina`, que já existe em
  `worker._fonte_do_ciclo`): preço, fila aproximada e histórico, também 1
  por item.
- Com `RATE_LIMIT_DELAY_S` = 4 s, 288 itens levam ~20 min.

Ficha:

- Custo: 0. Esforço: baixo, porque o código e o disjuntor já existem.
- Risco: **alto e desconhecido**. Desde 28/11 a Steam respondia 429 a toda
  consulta do Mercado vinda de servidor. O inventário voltar sem 429 desde
  11/12 é o único sinal a favor.
- As regras do projeto proíbem requisição extra de diagnóstico, e
  contornar por proxy ou pela internet do Pedro é vetado.
- O caminho seria uma **sonda controlada, aprovada por ele**: 1 chamada
  `priceoverview` por dia pelo worker, dentro do disjuntor, parando no
  primeiro 429. Só depois de 7 dias limpos subir para o Top 20, e depois
  para todos.
- Na nota:
  - As vendas 24 h voltam da própria Steam, então `supply_demand`,
    `liquidity` e `desconto_curto` voltam.
  - A fila exata (`itemordershistogram`) precisa do `item_nameid`, tirado
    da página do item: é mais uma requisição por item.
  - A fila aproximada da página já serviu antes (`order_book_approx`).

**F3. Skinport, API pública grátis.**

- `/v1/sales/history` dá as vendas de 24 h, 7 dias e 30 dias, mas da
  **Skinport**, não da Steam. Limite: 8 requisições a cada 5 min, com
  resposta guardada por 5 min.
- Sem fila de encomendas.
- Custo: 0. Risco: baixo.
- Na nota: muda o significado ("vendas" de outra loja) e daria outra régua.
  **Não recomendado para a nota**. No máximo, como informação à parte.

**F4. CSGOTrader e Skinstrack.** Já usados. Nenhum traz o número de
encomendas nem as vendas 24 h, o que já foi medido em 30/11 e 05/12.

### 2.3 Fora por custo ou regra

| Opção | Por que fica fora |
|---|---|
| cs2.sh | traz `bid_volume` da Steam a cada ~5 min, mas só nos planos pagos: Developer a US$ 75/mês, Scale a US$ 200/mês |
| steamwebapi.com | traz `buyordervolume`, mas o plano grátis "não inclui itens"; o pago começa em 25 €/mês |
| Pricempire pago (`getItemMetas`, histórico) | assinatura paga |
| Plano pago de uma das fontes atuais | vetado (sem serviço pago) |
| Ler a Steam pelos runners do GitHub Actions | é contornar o bloqueio de IP, o que equivale a proxy e é vetado; também gasta os 2.000 min/mês |

### 2.4 Comparação

| # | Alternativa | Custo | Limite | Risco de bloqueio | Esforço | O que volta na nota |
|---|---|---|---|---|---|---|
| R4 | Sair cedo da reserva | ~600 créditos/mês | — | nenhum | baixo | nada (dia em reserva mais curto) |
| R5 | Listagem velha não é "de hoje" | 0 | — | nenhum | baixo | nada novo; corrige idade |
| R3 | Reserva por item | 0 | — | nenhum | médio | fila e vendas dos itens frescos |
| R1 | Fila guardada ≤ 3 dias | 0 | só item com dia bom | nenhum | baixo-médio | `book` (com idade) |
| R2 | Vendas pela média de 7 dias | 0 | atraso ≤ 7 dias | nenhum | baixo | `supply_demand`, `liquidity`, `desconto_curto` (dia típico) |
| F1 | Pricempire grátis (já ligado) | 0 | 1.000 req/mês | baixo | baixo | preço e anúncios ao vivo; `book` só se vier a contagem |
| F2 | Steam direto, sonda controlada | 0 | 4 s/req | **alto** | baixo | vendas 24 h oficiais; fila aproximada |
| F3 | Skinport (vendas da loja) | 0 | 8 req/5 min | baixo | baixo | nada (outra régua) |

---

## Etapa 3 — Plano B recomendado (para o Pedro decidir; nada implementado)

### 3.1 Ordem por custo-benefício

1. **Honestidade sem mudar a nota**, a 1ª publicação, só no site.
   - O `/status` passa a mostrar "Sem fila (reserva)" e "Parcial (N de M
     com dado de hoje)" no lugar de "Sucesso".
   - Com a parada parcial C abaixo de 90% de cobertura, a home e o Ranking
     ganham um aviso curto ("X de Y itens com preço de hoje").
   - Custo 0, esforço baixo. Não toca o worker, a nota nem o para-frente.
2. **R4 + R5**, no worker, com `[restart-worker]`.
   - R4: nova sonda a cada 6 h com a fonte parada, e ciclo normal na hora
     se ela voltar.
   - R5: listagem com mais de 36 h deixa de contar como do dia.
   - R4 não muda nota nenhuma. R5 só tira dado velho que hoje passa por
     novo.
3. **F1, teste grátis**: 1 chamada do Pricempire Trader, para ver se vem
   `steam` e `steam_buy` com contagem.
   - Se vier o preço e os anúncios da Steam, vira a 2ª fonte ao vivo de
     preço e anúncios, antes do Skinstrack na cascata.
   - Se vier a contagem da fila, `book` volta ao vivo na reserva.
4. **R3 + R1 + R2**: reserva por item, com fila guardada e vendas pela
   média.
   - É o maior ganho: um dia como 22/12 teria nota completa para os itens
     frescos e `book`/`supply_demand` com idade declarada para o resto.
   - **Muda a nota dos dias de reserva**: os fatores que hoje saem voltam
     com dado de dias atrás. Os pesos não mudam.
   - Proposta: só ligar **depois da leitura do para-frente de ~31/12**, a
     régua da fila completa, para não contaminar a régua que está sendo
     medida. E com a régua nova `fila_guardada` separada desde o primeiro
     dia.
5. **F2, sonda da Steam**, só com ok explícito: 1 `priceoverview` por dia,
   dentro do disjuntor.
   - Com 7 dias sem 429, vale propor o Top 20 (vendas 24 h oficiais).
   - Com 429, desliga e fica registrado.

### 3.2 Desenho da troca automática (itens 2 a 4 juntos)

Cada **campo de cada item** escolhe a melhor origem disponível, na ordem
abaixo, e guarda a origem e a idade:

```
preço / anúncios / maior encomenda
  1. fonte principal com dado da fonte < 12 h            -> "ao_vivo"
  2. fonte principal 12-36 h                             -> "ao_vivo" com idade
  3. 2ª fonte ao vivo (F1, se o teste confirmar)         -> "ao_vivo"
  4. arquivo diário do mercado (Skinstrack)              -> "do_dia"
  5. arquivo público (CSGOTrader; só preço)              -> "do_dia"
  6. ciclo anterior (48 h)                               -> "anterior"

nº de encomendas (fila)
  1. fonte principal < 36 h                              -> "ao_vivo"
  2. (F1 steam_buy com contagem, se existir)             -> "ao_vivo"
  3. livro diário, último dia bom <= 3 dias              -> "guardada" + idade
  4. nada (fator book sai)                               -> "sem_dado"

vendas do dia
  1. fonte principal < 36 h (24 h)                       -> "24h"
  2. média dos últimos 7 dias (livro diário / vendas)    -> "media_7d" + até quando
  3. nada (supply_demand, liquidity, desconto_curto saem)
```

Classificação do ciclo, que substitui o atual "50% ou tudo vira reserva":

| Ciclo | Critério | O que acontece |
|---|---|---|
| completo | ≥ 90% dos itens com fila "ao_vivo" | normal |
| parcial | entre 50% e 90% | cada item usa sua cascata; aviso curto |
| reserva | < 50% | cada item usa sua cascata; aviso da reserva |

Regras que seguem valendo, e as que mudam:

- **Sondas**: a de 5 listagens e o corte em 30 continuam valendo para
  **parar de gastar crédito**. Não decidem mais o destino do ciclo inteiro.
  Item já consultado e fresco fica com a fila de hoje.
- **Top 20**:
  - Fila "guardada" com 1 dia ou menos e vendas "media_7d" contam como
    nota completa em `completos_primeiro`.
  - Com mais de 1 dia, vira "Nota parcial", como hoje.
  - Esses limites são propostas; o Pedro escolhe.
- **Para-frente**:
  - Toda nota calculada com algum campo "guardada" ou "media_7d" vai para
    a régua `fila_guardada`.
  - A régua `csmarket_livro_completo` só recebe nota 100% "ao_vivo".
  - O `reserva.json` passa a guardar a fração de itens ao vivo do ciclo.
- **Volta da fonte**: R4 faz a nova sonda a cada 6 h. Ao voltar, roda um
  ciclo normal e o aviso some.

### 3.3 Como o site declara idade e origem, sem nomear fornecedor

As palavras usadas são sempre sobre a **coleta**, nunca sobre a empresa:
"coleta de hoje", "última coleta com esse dado", "média dos últimos 7
dias".

- **Página do item** (bloco `#dado-da-nota`, uma frase por campo que não é
  de hoje):
  - "Fila de encomendas da coleta de 22/12 (há 2 dias): a de hoje não
    trouxe esse dado."
  - "Vendas: média de 312 por dia nos 7 dias até 20/12."
  - A linha "Nas últimas 24 h: N vendas…" vira "Em média, N vendas por dia
    (7 dias até 20/12). Fila de 22/12: X encomendas."
- **Home e Ranking** (aviso, só em parcial ou reserva):
  - "A coleta de hoje trouxe a fila de encomendas de 35 de 288 itens. Os
    outros usam a última fila guardada (até 3 dias) e a média de vendas da
    semana."
  - O "Saiba mais" diz que a nota desses itens não se compara direto com a
    de dias completos.
- **Selo da lista**: o "Nota parcial" de hoje, com a frase da idade no
  popover (`partials/_selo_dado.html`).
- **/status**: "Completa", "Parcial — 205 de 288 com dado de hoje" ou "Sem
  fila (reserva)".
- **API pública**: os campos novos `origem_*` e `idade_*_h` entram em
  `_CAMPOS_FORA_DA_API`, para não expor a estratégia. Só sai a data
  (`coletado_em`), como hoje.

Todo texto novo passa pelo inglês (`i18n_en.py`) e pelos testes de
tradução.

### 3.4 O que foi feito em 24/12

O Pedro pediu para implementar. No branch, com testes:

- **R4** (volta antecipada): `fonte_csmarket.sondar_volta`.
- **Novo: rodada dos faltantes** para o dia parcial: `worker.rodada_faltantes`.
- **/status honesto e aviso de coleta parcial.**
- **R1 + R2 + R3 + R5 juntos, DESLIGADOS** (`LODOUT_RESERVA_POR_ITEM`).
  Correção: R5 também muda nota (o item de dado velho passa a ser
  completado), então ficou atrás da mesma chave, não junto do R4.
- **F1 (Pricempire): descartado.** Uma chamada de teste: 49.709 itens, só
  os fornecedores `buff163` e `skins`. Sem Mercado da Steam.
- **F2 (sonda na Steam): não feita**, não autorizada.

**Medição da reserva por item** (`manutencao-vm` -> `simular-reserva-item`,
24/12, só leitura, 265 itens do livro de 16/12 com nota recalculada):

| Cenário | Notas iguais | Erro médio | Top 20 em comum |
|---|---|---|---|
| Sem a fila (reserva de hoje) | 25 de 265 | 8,9 pontos | 18 de 20 |
| Fila e vendas de 14/12 (1 dia antes) | 263 de 265 | 0,0 | 20 de 20 |
| Fila e vendas de 13/12 (2 dias antes) | 263 de 265 | 0,0 | 20 de 20 |

A contagem de encomendas muda pouco: mediana de 0,3% em 2 dias, 2,9% no
percentil 90. Limites da medição: um dia só; preço e anúncios do próprio
dia; o livro de "16/12" era o dado de 15/12 05:15 (a fonte já estava
parada), por isso 13/12 está a 2 dias e não a 3. O limite de 3 dias não
foi medido.

### 3.5 O que fica com o Pedro

Publicado em 24/12, com o ok do Pedro e `[restart-worker]`.

1. ~~Ligar a reserva por item, depois da leitura de ~31/12.~~ Ligada em
   25/12, com o ok do Pedro, antes da leitura; as fotos vão para régua própria.

---

## Etapa 4 — Investigação de 24/12 (tarde): dado bom jogado fora

Só leitura (`manutencao-vm` -> `csmarket-investigar`, rodado pelo branch) e
documentação da API. Nada mudou no site.

- A documentação do CSMarketAPI diz: "A row the market has not reported for
  6 hours is returned with `available: false`". Ou seja, é idade, não
  "sem anúncio". O corpo vem completo: 77 de 77 listagens guardadas com
  `available: false` têm preço, encomendas, anúncios e vendas 24 h.
- `listagem_fresca`, `preparar`, `entradas` e a fila guardada exigem
  `disponivel`. O limite real virou 6 h, e não as 12/24/36/72 h escritas.
- Itens consultados no dia com dado de até 24 h, aceitos hoje x se valesse a
  hora do dado: 07/12 0 x 275 de 276; 22/12 24 x 206 de 260; 23/12 205 x 228
  de 277; 24/12 17 x 66 de 70 (só 70 consultados).
- Não resolve parada longa: de 17 a 20/12 as 5 listagens de teste tinham
  mais de 36 h (dado de 15/12); em 21/12, 111 itens com mais de 72 h.
- Contra o arquivo da reserva, diferença mediana dos marcados indisponíveis
  (menos de 48 h, 32 itens): preço 1,3%, encomenda 0,8%; dos disponíveis:
  2,5% e 1,2%. Amostra pequena.
- Proposta: valer a hora do dado (`ts`), até 24 h. Muda a nota nos dias que
  iriam para a reserva (fila e vendas voltam), então precisa do ok do Pedro.

### 4.1 Feito em 24/12 (ok do Pedro) e medido na VM

Regra nova: `tem_preco` + `_UTIL_H` (ver AGENTS.md). Simulação só de leitura
(`simular-atraso`), mesma conta da nota, contra o dia normal anterior:

| Dia | Itens aproveitados antes -> agora | Diferença média com o dado atrasado | Sem a fila (reserva) | Top 20 em comum |
|---|---|---|---|---|
| 07/12 | 0 -> 275 | 4,1 pontos (192 de 275 iguais) | 10,4 pontos (16 iguais) | 16 e 16 |
| 22/12 | 37 -> 223 | 0,4 ponto (158 de 162 iguais) | 8,8 pontos (18 iguais) | 19 e 19 |

- Média da nota em 07/12: 48,4 (dia normal 48,5; sem a fila 39,4).
- 82 notas de 07/12 mudaram mais de 10 pontos. O spread cruzou a faixa de 5%
  em 56 itens; entre dias normais cruza em 47 a 63. É a oscilação de sempre,
  não defeito do dado atrasado.
- 22/12 parece melhor do que é: o dado daquele dia era, na mediana, de 21/12
  10:15, quase o mesmo da véspera.

---

## Etapa 5 — Investigação de 24/12: o que ainda melhora na coleta e na nota

Só leitura (`manutencao-vm` -> `medir-nota`, pelo branch). Nada mudou.

1. **Spread de um instante só.** Em dias com fila, 77 a 79 de 252 notas
   pulam mais de 10 pontos de um dia para o outro; em 155 desses 156 saltos o
   spread mudou de faixa (até 2% = +14, mais de 10% = -12). Ex.: CS20 Case
   15,7% / 13,9% / 8,3% / 13,9% em 4 dias. Mudança de faixa por dia: 78, 89,
   81 e 67 itens com a foto do dia; 41, 39, 35 e 45 com a mediana de 3 dias
   (o livro diário já tem o dado, custo zero).
2. **Tendência com histórico atrasado.** `pagina_e_overview` usa só `vendas`,
   renovado 1x por semana (em 24/12 terminava em 20/12 ou antes). Contra o
   histórico em dia, a tendência de 7 dias sai diferente em 47% (3 dias de
   atraso), 55% (5) e 64% (7; 23% opostas). Completar com a mediana da
   listagem diária ajuda, sem resolver (3 ou 4 dias de atraso): erradas
   129-133 -> 66-67 de 242 em 06/12; 125-145 -> 94-96 em 14/12; 106-127 ->
   100 em 15/12.
3. **A própria conta da tendência é nervosa.** Mesmo com histórico em dia,
   muda em 33% dos itens por dia (4,3% viram ao contrário); com a média de 3
   dias em cada ponta, 19% e 0,3%.
4. **A nota não antecipa preço.** Para-frente a 30 dias: Spearman -0,074
   (1.784 pares, notas até ~24/11, régua da Steam). Os itens 1 a 3 deixam a
   nota estável e verdadeira; não provam que ela passe a prever.

Proposta: 1 e 2 + 3 no branch, atrás de chave desligada, com simulação de
notas e Top 20. Mudam a nota sem mudar peso, então ligar só com o ok do Pedro
e em régua própria no para-frente (pesos congelados até ~31/12 e ~14/01).
Renovar o histórico a cada 2 dias em vez de 7 custa ~3.100 créditos/mês.

### 5.1 — Correções prontas e DESLIGADAS (`LODOUT_NOTA_ESTAVEL`), simuladas em 24/12

`lodout/nota_estavel.py`, testes em `tests/test_nota_estavel.py`; nenhum peso
muda; régua própria `nota_estavel` no para-frente. Simulação com o código do
branch (`manutencao-vm` -> `simular-nota-estavel`), 274 itens, 13 a 15/12,
histórico parado em 09/12 como ao vivo. Referência = regras de hoje com o
histórico até a véspera.

| 15/12 | Distância média da referência | Top 20 em comum | Pulam >10 de 14 para 15/12 |
|---|---|---|---|
| atual | 13,5 | 7 | 66 |
| só spread | 14,8 | 5 | 40 |
| só histórico | 7,4 | 14 | 101 |
| as três | 7,9 | 13 | 79 |
| histórico em dia (referência) | 0 | 20 | 92 |
| histórico em dia + spread + tendência | 5,3 | 13 | 61 |

- O maior erro é o histórico velho, não o salto. A nota de hoje parece mais
  calma porque a tendência fica congelada entre as renovações semanais.
- Só o spread acalma, mas não aproxima a nota da referência.
- Melhor alvo: as três + histórico renovado a cada 2 dias (ainda não feito).
- Limites: três dias de dezembro; a referência é "histórico em dia", não
  "acertou o preço".

### 5.2 — Histórico a cada 2 dias (DESLIGADO) e replay corrigido (24/12)

- `LODOUT_CSMARKET_HIST_DIAS=2` renova o histórico a cada 2 dias, do mais
  velho para o mais novo, depois da coleta e só com `sobra_do_mes`: não tira
  crédito das listagens. Fonte parada ou 429: nada. Custo ~3.100 créditos/mês
  a mais, que saem da verba dos preços das lojas. Fotos na régua
  `nota_estavel`.
- `replay_liquidez.notas_do_dia` só lê vendas até a véspera e volume até o
  dia, e não grava nada. O histórico entra em dia (sem o atraso semanal).
- Para ligar, com o ok do usuário e depois da leitura de ~31/12:
  `LODOUT_NOTA_ESTAVEL=1` e `LODOUT_CSMARKET_HIST_DIAS=2` no worker
  (`docker-compose.oracle.yml`) + `[restart-worker]`. Ligar na virada do mês
  de créditos e conferir `sobra` no `/admin/saude`.

### 5.3 — Publicado em 24/12, ainda desligado

O código de 5.1 e 5.2 foi ao `main` junto com a correção dos fatos do jogo
(nomes oficiais, caixas, encomenda). As duas chaves seguem fora do
`docker-compose.oracle.yml`. A única mudança de nota dessa publicação é a
Caixa do Coice (Recoil) e as 17 skins dela, que passam a ter o fator já
existente "não sai mais no jogo" (+5).

## Outras APIs (pesquisa de 25/12, páginas oficiais; nada contratado nem ligado)

Critério: trazer o NÚMERO de encomendas da Steam e as vendas do dia.

- **OpenSkin** (openskin.dev, API v1): grátis, sem chave, "commercial use is
  allowed", sem limite fixo; até 500 itens por pedido. Traz `buy_order_count`,
  `sell_order_count` e `volume_24h`. Os termos publicados são um rascunho.
  Medido em 25/12 06:50 UTC nos 185 alvos fixos (sem os extras): 174 com
  preço, fila e vendas, 158 deles com menos de 12 h.
  **Não é independente da fonte atual, pelos indícios:** AK-47 Redline FT
  idêntica nos 6 números (47.948 encomendas), hora a 2 min; e poucos dados
  nos mesmos dias de parada (histórico diário quase vazio de 15 a 19/12;
  quase nada lido de 23/12 16h a 24/12 20h UTC). Voltou em 24/12 ~21h UTC;
  a sonda da fonte atual ainda a via parada em 25/12 03h UTC.
- **Steam Data API** (steamdataapi.com): `buyorderVolume` e `sold24h` na
  consulta por item (a consulta em lote não documenta o número da fila). Grátis
  só 20 itens/mês; US$ 10/mês ou US$ 12 por 30 dias sem renovação (60 mil
  itens/mês). Independência e qualidade NÃO testadas.
- **SteamWebAPI**: EUR 25 por 30 dias sem renovação. **cs2.sh**: US$ 75/mês,
  vendas só no de US$ 200. **csmarketcap**: US$ 49,99/mês. **CS2Cap**: US$ 19
  (encomendas), vendas só no de US$ 79. **SteamAnalyst**: a fila só no plano
  "em breve". **SteamApis**: ver "Histórico de vendas" no fim (a API v2 traz
  a Steam; a anotação anterior, de que não aceitava, estava errada).

## Simulação: dado de fora nos 1.800 itens com nota parcial (25/12)

Aprovada pelo usuário como simulação; NADA ligado. `manutencao-vm` ->
`simular-fila-externa` exporta a coleta (só leitura) e
`scripts/simular_fila_externa.py` faz a conta fora da VM. Coleta de 25/12.

- **Cobertura da OpenSkin:** tem os 1.800; 1.619 com menos de 24 h, 1.791 com
  menos de 72 h (e com fila).
- **Só fila e vendas (run 51795725081):** 1.637 sobem ~10 pontos e 162 ficam
  iguais (média 40,5 -> 49,6). É um degrau quase igual para todos, então quase
  não separa um item do outro. Prova nos 154 itens de coleta completa: erro
  médio de 11,7 sem a fila e 12,4 com ela. Não ajuda.
- **Tudo de fora (preço, fila, vendas e histórico):** média 40,5 -> 54,8; 1.234
  mudam mais de 10 pontos; 11 vagas do Top 20 trocam. Prova em 247 itens:
  fila, spread e oferta dão os MESMOS pontos em todos; todo o erro (11,2) vem
  do histórico de vendas.
- **O histórico recente de fora não serve:** faltam dias (15-19/12) e há preços
  soltos (AK-47 Redline FT, R$ 81 em 23/12; no nosso, R$ 157 a 164). Dias com salto
  de mais de 15%: ~1% até outubro, 3,3% em 1-15/12, 6,9% depois.
- A "nota certa" usada na prova tem histórico até 16-20/12, então o erro
  medido também inclui esse atraso.

**Conclusão:** não ligar. O que falta nos parciais é histórico de vendas
confiável, não a fila. Só reabrir depois da leitura de ~31/12, e com uma fonte
de histórico testada por esta mesma prova.

## Histórico de vendas: fontes procuradas em 25/12 (páginas oficiais)

- **SteamApis v2 (candidata, plano grátis; nada criado nem ligado).**
  `GET /v2/steam/items/730/list` = um arquivo com ~39 mil itens, refeito a
  cada ~30 min: mediana e número de vendas das últimas 24 h (48 h se não vendeu),
  `buyDepth`/`sellDepth`, maior encomenda, menor anúncio e a idade da fila.
  Grátis: só o dado atual, 500 consultas por mês (1 por dia basta). Janelas
  de 7/30 dias: EUR 4,99/mês; histórico inteiro: EUR 29,99/mês. Termos (29/05/2025):
  7.1 permite sites e ferramentas de análise; 3.3/8.3 proíbem redistribuir o
  dado bruto. v2 em beta público. Chave em `x-api-key`. Testar: idade, vendas
  contra as nossas, independência na próxima parada, memória (50 MB de JSON).
- **CSMarketAPI Pro:** US$ 9,99/mês, 20 milhões de créditos. Resolve a cota,
  não as paradas.
- **SteamWebAPI:** o grátis não inclui itens. **cs2.sh:** histórico só no plano
  caro. **CSPriceAPI:** sem histórico da Steam. **17mafo/cs-price-tracker**
  (GitHub): sem licença visível, histórico da Redline parado em 07-08/07/2026.
- **Consulta direta da Steam (`QueryPriceHistory`):** existe, mas a Steam não
  documenta, proíbe robôs no contrato e bloqueia o nosso servidor. Não usar.

### SteamApis testada em 25/12 (run 51800653079, só leitura; nada ligado)

- Conta grátis conferida pela API: saldo 0, cobrança extra desligada. A chave
  só saiu depois de verificar um cartão. Arquivo de 41.078 itens (52,7 MB).
- **Bom:** achou 1.800 de 1.800 parciais; fila com ~6 h; venda de menos de 48 h em
  1.727. Contra os 247 itens completos: menor anúncio a até 10% em 229; vendas
  do dia com razão mediana 0,99, mas a até 25% só em 154 de 231 (janelas de
  tempo diferentes); mediana de venda a até 10% do nosso menor anúncio em 208.
- **Ruim: não traz o NÚMERO certo da fila.** `buyDepth`/`sellDepth` somam
  quantidades que já são acumuladas (conferido em 14.097 de 14.097 itens com
  menos de 10 preços): "à venda" sai ~35x maior que o real. O arquivo só tem os
  10 primeiros preços, então não dá para corrigir. Não usar esses campos.
- Serve para: vendas e mediana do dia (guardar 1 ponto por dia) e reserva de preço.
  Não serve para completar a nota parcial sozinha. Cuidado com a memória da VM:
  ler o arquivo em processo filho ou aos pedaços.

## Etapa 6 — Lições de outros repositórios (27/12)

- **Feito:** histórico diário do preço de venda (`lodout/vendas_dia.py`), do
  arquivo que já baixávamos. Medido na VM (run 52166530223): 2.064 de 2.081
  itens com nota, 0,6 s; 31 preços a conferir (10 do nosso preço contra a venda
  e 21 da venda de 24 h contra 7 dias; 29 são da expansão).
- **Para depois de 31/12 e 14/01:** testar, com a mesma prova de 25/12, se esse
  histórico melhora a nota parcial. Nada entra na nota antes do ok do Pedro.
- **Não usar:** Asalio123/cs2-skins-daily-dataset (licença CC BY-NC e fim em
  24/08/2026); coletores com cookie de conta ou troca de IP; 17mafo (mesmo
  formato do arquivo que já temos, histórico por item parado em 08/07/2026).
- **Ganho pequeno, não feito:** ETag nos arquivos das lojas.

## Etapa 7 — Top 20 que troca demais (medido em 28/12, só leitura)

- Entre dias vizinhos sem reserva, desde 01/12, ~54% do Top 20 sai de um dia
  para o outro; cerca de 1 em cada 3 itens muda mais de 10 pontos num dia, com
  mediana 0 (a nota salta em degraus). `manutencao-vm` -> `simular-top-estavel`.
- Ordenar pela média da nota: 3 dias -> troca 36%; 5 dias -> 28%; 7 dias -> 24%.
  Vantagem a 7 dias (12-13 dias, 2 a 3 períodos independentes): 1,5 hoje, 1,4
  (3 dias), 1,5 (5 dias), 0,7 (7 dias): diferença dentro do ruído.
- Faixa de permanência (quem está na lista só sai abaixo da 40ª posição): troca
  40%, vantagem 0,9. É a regra dos índices (MSCI "buffer zones"; S&P 500 Top 20:
  quem já está fica até a 22ª posição; lidos em 28/12). Pior que a média aqui.
- Proposta: decidir em 31/12 junto com a nota estável. Muda a ORDEM: só com ok.
- Horário da fonte: buscas de 20h a 2h trouxeram dado de minutos, as das 17h de
  ~16 h. NÃO é conclusão: a coleta mudou de horário junto com a parada de
  17/12. Medir com poucas consultas em horários diferentes depois da renovação
  do plano, antes de mudar a hora.
- **Preparado em 28/12 (desligado):** `top_estavel.py`, média de 5 dias, ordem só
  das 20 primeiras vagas. Falta: rodar `simular-top-estavel` de novo em 31/12 e a
  escolha do usuário entre ela, a nota estável, as duas ou nenhuma.
- **Se a home com altas e quedas (28/12) for ao ar:** o bloco Top 20 some dali; a
  frase "Ordem pela nota média" precisa ir para a lista "Com nota".

## Etapa 8 — Procura ampla de alternativas (29/12/2026; nada contratado nem ligado)

Pedido do usuário. ~25 serviços e ~10 repositórios, pelas páginas oficiais lidas
em 29/12. Critério: preço, maior encomenda, NÚMERO de encomendas e vendas de 24 h da
Steam para os ~288 alvos, com uso permitido num site com links de afiliado.

**Candidatas (documentação lida; dado NÃO testado, independência desconhecida)**

- **Steam Data API (correção da nota de 25/12).** O grátis tem 20 consultas
  em LOTE por mês (10 por dia), separadas das 20 por item. `GET /items/all`
  devolve o jogo inteiro (~35 mil itens, ~1,3 MB comprimido) e conta como 1:
  menor anúncio, mediana, maior encomenda e `sold24h`. O NÚMERO de encomendas só
  aparece na consulta por item. Cobre ~20 dias por mês. Termos (16/09/2026):
  permitem site de preços; proíbem redistribuir a base. Não exige crédito visível.
- **Steam API Hub** (steamapihub.com). `GET /market-items/all`, até 25 mil itens
  por chamada: menor anúncio, maior encomenda, `buyOrderCount`,
  `sellOrderCount`, vendas de 24 h/7/30/90 dias e `updatedAt`. Pré-pago, sem
  assinatura, recarga mínima de US$ 5 (cartão, PayPal ou cripto), sem
  devolução. US$ 3,99/mês cobrados por HORA ligada (~US$ 0,006); liga e desliga
  no painel, à mão. Uma pessoa só opera, sem garantia. Termos (02/12/2026) não
  proíbem o nosso uso, mas também não o citam.

**Testado em 29/12**

- TastyRock (grátis, sem chave): tem os 2.047 itens com nota, mas só 12% com
  preço de menos de 24 h (mediana 107 h). Caixas e cápsulas: 80%. Sem encomenda
  nem venda, e pede crédito visível. Não usar.
- take.skin: histórico parado em 03/12. Não usar.
- OpenSkin: responde (Redline de 28/12 13:27 UTC, 30 h). Os mesmos 28,71 / 29,69 /
  47.972 encomendas / 1.054 anúncios que a fonte atual mostra na página dela:
  reforça a origem comum vista em 25/12. Segue descartada.

**Fora:** apiskins (100 consultas/30 dias; só o preço da encomenda; vendas não são da
Steam); skinpricer (proíbe serviço de análise concorrente e exige crédito);
skintick (só preço e anúncios); CS2Cap grátis (não comercial); CSMarketAPI Pro
US$ 9,99 (mesma fonte que para); cs2.sh US$ 75, cspriceapi US$ 50, tradeon US$ 39,
SteamWebAPI EUR 25, Pricempire US$ 119,90 (preço); raspadores Apify e RapidAPI
(usam troca de IP ou cota mínima).

**GitHub:** nenhum repositório substitui a fonte. Os coletores leem a Steam direto
(vetado) ou usam troca de IP. Asalio123/cs2-skins-daily-dataset (865 itens, mediana e
vendas por dia até 24/08/2026, licença indefinida) só serviria para estudo.

**Proposta:** testar a Steam Data API grátis em modo só leitura, 1 lote por dia, e
comparar com a nossa coleta até a próxima parada. Se parar junto, testar o Steam
API Hub. Nota, pesos e ordem não mudam; ligar como reserva precisa de novo ok.

### Teste da Steam Data API: preparado em 29/12 (ok do usuário; só leitura)

1. O usuário cria a conta grátis e salva a chave no segredo `STEAMDATAAPI_KEY`.
2. `teste-csmarketapi` -> `steamdata` no branch, 1x por dia (20 por mês).
3. `manutencao-vm` -> `exportar-listagens` no branch (sem rede, sem gravar).
4. `python scripts/comparar_steamdata.py comparar planilha.json.gz log.txt`.

Serve de reserva se: traz preço, encomenda e vendas de menos de 24 h em 90% dos
nossos itens; menor anúncio a até 10% do nosso em 90% dos pares de hora próxima;
e, na próxima parada da nossa fonte, continuar com dado novo. `mesma_leitura`
alto = provável origem comum. Ligar no site precisa de novo ok.

**1ª leitura (29/12, 20:16 UTC; runs 52604928833 e 52604933027).** Conta grátis, sem
custo. 33.263 itens num arquivo de 1,1 MB comprimido.

- Nossos 289 alvos: 289 achados, 285 completos com menos de 24 h; idade mediana
  0,2 h (a nossa, 23,5 h). Os 1.789 itens com nota e sem fila: todos achados.
- Contra o nosso dado de até 40 h (244 itens): anúncio e encomenda com razão
  mediana 1,00; a até 10% em 87% e 86%, a até 25% em 99% e 100%. Só 18 pares têm
  hora próxima (anúncio a até 10% nos 18): amostra pequena.
- Vendas de 24 h (20+ por dia): mediana 0,89, a até 25% só em 64%. São janelas de
  horas diferentes; ainda não prova erro nem acerto.
- Nenhuma leitura igual à nossa. Redline FT: 48.048 encomendas (consulta por item) contra
  47.972 no nosso dado de 22 h antes. Indício de origem própria, NÃO prova.
- O número de encomendas não vem no lote. `priceUpdatedAt` pode valer só para o
  preço: conferir se encomenda e vendas mudam de um dia para o outro.

Próximo: 1 leitura por dia até 05/01 e decidir; a prova final é uma parada da nossa.

### Etapa 8b — Preparada como segunda fonte da reserva por item (29/12; DESLIGADA)

Código no branch: `lodout/fonte_steamdata.py` (regras no AGENTS.md). Nada publicado.

**Simulação só de leitura (29/12, 22:25 UTC, run 52626716367; gastou 1 das 20
consultas).** 244 itens com dado da última coleta (idade mediana 24,6 h), como se a
fonte principal tivesse parado, com a fila de 2 dias antes:

| | itens completados | nota a até 5 pontos | mais de 10 | Top 20 em comum |
|---|---|---|---|---|
| como é hoje | 133 (55%) | 67 de 133 | 65 | 10 |
| com a segunda fonte | 213 (87%) | 129 de 213 | 83 | 13 |

- O ganho é a cobertura: 55% fica quase no corte de 50% que derruba a coleta
  inteira para a reserva sem fila.
- A nota segue instável: quase toda a diferença é do fator `spread`, e parte é
  mercado (a referência tinha um dia). Os dois grupos não têm os mesmos itens: não
  compare o erro médio direto (6,9 e 5,6).
- A linha "fila de 1 dia" saiu vazia pela janela de horas do script: não vale.
- O leitor levou 3,7 s e +1 MB na VM.

Falta: as leituras diárias até 05/01 e, para a prova final, uma parada da nossa.

**Decisões do usuário (29/12):** esperar, com a Steam Data API pronta e desligada. O
número de encomendas FICA na nota: falha da fonte não é motivo para tirá-lo. O teste
da nota sem ele foi recusado. Steam API Hub (paga) só se vier outra parada longa, e
com novo ok. `markzhdan/buff163-unofficial-api`: não serve (pede o cookie da conta e
lê o Buff163, não a Steam).

**Teste do plano Scale da Steam Data API, 1º dia (29/12, 23:40 UTC; 3 dias grátis,
liberados por eles; run 52638384716, só leitura, 582 consultas, nenhum erro).**
- Encomendas (`buyorderVolume`): 289 de 289. Contra a nossa última leitura (~27 h
  antes, 244 itens): mediana 1,001, 98% a ±10%. O lote `/buy-orders` traz o mesmo
  número da consulta item a item (289 de 289), então o Dev (item a item) basta.
- 16 a 20/12, nossa fonte sem nenhum dado: eles têm os 288-289 itens em todos os
  dias, com preço ou quantidade diferente da véspera em 94 a 99% deles.
- Histórico contra o nosso livro (3.587 pares): preço mediana 1,000, 91% a ±10%.
  Vendas por dia: 5.583 de 5.615 iguais (as duas repetem o histórico da Steam).
- Idade do dado deles: 98% com menos de 12 h, mediana 0,4 h. 5 itens raros velhos.
- **A nossa fonte está parada de novo:** nada de depois de 28/12 22h UTC (só 1 item),
  mesmo nas buscas de 29/12 15h e 21h. As duas não param juntas.
- **Ligada em produção em 29/12 com o ok do usuário ("Ligar a reserva").**
- Falta medir: a nota com os quatro dados deles, no mesmo horário da nossa coleta.

**Encomendas e anúncios da segunda fonte (30/12 UTC, pedido do usuário; publicado
no mesmo dia com o ok dele).** Item a item, 244 consultas em 161 s, +8 MB. Contra a nossa listagem de ~27 h
antes: encomendas 239 de 242 a ±10%; anúncios 235 de 242 a ±25%. Parada de mais de 3 dias
(livro vazio): completa 242 de 244; sem isso, 0. Erro médio da nota 5,4; 150 até 5 pontos,
91 a mais de 10; 13 do Top 20 em comum. Quase toda a diferença vem do `spread` (93 itens),
e parte dela é um dia de mercado: a referência é de ontem. `book` e `supply_demand` mudam
em 2 itens cada. Runs 52645917780 e 52647515915.

**Nota para (quase) todos os itens (30/12, pergunta do usuário; só leitura, nada mudou no site).**
- Hoje: 2.074 com nota (274 do núcleo + 1.800 parciais, `expansao_skinstrack.LIMITE_PADRAO`).
  Fora adesivos, o catálogo tem 16.554; 10.754 passam na regra atual das parciais.
- Limite em 5.000 (`manutencao-vm` -> `simular-mais-notas`, run 52795701114): +3.200 parciais,
  77% fracas, 618 skins novas na lista, 24 s, +4,9 MB no `scanner_last.json`. Falta medir a
  velocidade das páginas. Histórico deles: 27 dias; aos 30 (~02/01) entram o drawdown e o alerta
  "perto do maior preço", também nas 1.800 que já estão no ar. Repetir depois disso.
- Nota completa com o plano Scale da Steam Data API (`medir-nota-completa`, run 52797967856):
  14.520 com os quatro dados do dia; 10.515 com R$ 1+ e o mínimo de anúncios; 7.624 com 10+
  anúncios e 1+ venda no dia. Amostra sorteada de 400: 400 com nota completa, 20 escondidos por
  alta; das 380 visíveis, 54 fracas, 281 neutras, 45 fortes (3 com 85+). O Top 20 mudaria muito.
- Custo por dia no Scale (US$ 30/mês): 1 lista + 34 lotes de encomendas; histórico item a item.
  O Dev (US$ 10/mês) não tem o lote nem o histórico: 60 mil itens/mês, ~2.000 por dia.

**Leitura diária da reserva, 30/12 (coleta das 12h57 de Brasília).** 273 de 288 itens, todos pela reserva por item
(276 com preço, 276 de 276 com encomendas, 1 chamada em lote, 5 créditos nossos); sem reserva inteira. A nossa fonte
seguia parada desde 28/12 22h15 UTC na sonda das 12h44: sem dado nosso do dia, não há o que comparar, e o modo
`steamdata-escala` não foi gasto. Anúncios deles contra o nosso catálogo (60 itens): mediana 1,0, 59 a ±25%.

### 5.4 — Nota estável com dias recentes (30/12, só leitura, run 52806171934)

24 a 27/12, 219 a 250 itens por dia, contra as regras de hoje com o histórico até a véspera:

| Versão | Erro médio | Mais de 10 pontos | Top 20 em comum | Salto de um dia: média / mais de 10 |
|---|---|---|---|---|
| atual, histórico 3 dias atrás | 9,8 | 32% | 12,5 | 8,8 / 33% |
| atual, histórico 6 dias atrás | 12,9 | 41% | 9,8 | 8,5 / 31% |
| as três correções, 3 dias atrás | 7,2 | 28% | 14,0 | 8,0 / 33% |
| as três + histórico a cada 2 dias | 6,8 | 27% | 13,5 | 7,9 / 34% |
| histórico em dia (referência) | 0 | 0 | 20 | 7,1 / 30% |

- Critério atendido: com as correções a nota fica mais perto da certa. Mas quase não fica mais calma: os
  saltos grandes seguem em ~1 de cada 3 itens.
- Limites: 4 dias de feriado; "mais perto" é do histórico em dia, não prova que a nota acerta o preço; o histórico
  de 26 e 27/12 pode não chegar à véspera em todos os itens.
- Não ligar agora: a fonte do histórico está parada desde 28/12, e a leitura de 31/12 ainda usa a régua atual.
  Rever com o usuário depois dela e com a fonte de volta.
- Coletas de 25 a 30/12: nenhuma completa (267, 274 sem fila, 254, 260, 158, 263, 273 de 288). Créditos: 20.000.
- Cuidado: o SSH que estoura 35 min deixa o `python -` rodando no container (home a 6,5 s em 30/12).

### 5.5 — Leitura de 31/12: nota estável e Top 20 pela média (só leitura, runs 53024950162 e 53025008857)

- **30 dias, régua da fila completa (notas desde 01/12): 0 pares.** O 30º dia só fecha na noite de 31/12, e a
  fonte das vendas está parada desde 28/12. As leituras de 30 dias que existem são de réguas antigas (novembro).
- **7 dias, régua da fila completa:** 2.718 pares, 279 itens, 10 dias, 2 períodos independentes. Acerto 0,018 por
  dia; Top 20 com mediana de +2,0% contra 0,0% de todos; vantagem dos 20: 1,5 (os mais vendidos: 2,6).
- **7 dias, régua de 15/12:** 922 pares, 4 dias, 2 períodos. Acerto 0,163; Top 20 +5,9% contra +1,0% de todos;
  vantagem 3,1 (os mais vendidos: 4,2). Com menos de ~6 períodos, não conclui nada.
- **Confirmação (30 dias, réguas antigas):** acerto -0,029.
- **Troca diária do Top 20 / vantagem em 7 dias:** desde 01/12, nota do dia 52% / 2,07 e média de 5 dias 25% / 2,09
  (15 dias); desde 15/12, 48% / 3,31 e 22% / 2,71 (5 dias). A média corta a troca pela metade; o efeito no preço
  está dentro do ruído.
- **Recomendação: nenhuma das duas agora.** Nota estável: precisa do histórico da fonte parada. Média de 5 dias: é a
  candidata, mas `top_estavel` ainda mistura as coletas da reserva por item (28, 30 e 31/12), que o Ranking deixa de
  fora; e mudar o Top 20 gravado agora atrapalha a leitura da régua de 15/12 (~14/01). Antes de ligar: usar a mesma
  regra do Ranking (`_fotos_da_reserva`) e decidir o que fazer quando faltarem dias bons.
- Nova leitura agendada para 15/01, 16h10 de Brasília, já com a régua de 15/12.

### Provas da coleta de 30/12 (31/12, pedido do usuário; `manutencao-vm` -> `provas-coleta`, só leitura)

Runs 52965692997 e 52965889409; script `scripts/provas_coleta.py` (refaz a conta na memória com os arquivos da coleta).

- 288 alvos, 0 com dado da principal de menos de 20 h, 273 completados: 272 com os quatro dados da Steam Data API
  (idade no fim da coleta: mediana 0,7 h, p90 7,1 h, máximo 22,3 h) e 1 (UMP-45 Minotaur's Labyrinth FT) pelo
  catálogo, com a contagem de encomendas de 44 h. A contagem refeita bate com a publicada em 273 de 273.
- Sem ela, a mesma coleta completaria 153 (53%), logo acima do corte de 144. A partir de 01/01, 0: a contagem da
  principal (28/12) passa de 72 h e a coleta cai na reserva inteira.
- Sem contagem do dia (plano grátis), as contagens da última coleta valem até 72 h: buscadas em 01/01, já não valem
  na coleta de 04/01. É projeção, com a cobertura de 30/12 repetida.
- `fonte_parada.desde` (28/12 19h15 de Brasília) é o dado mais novo dos 5 itens da SONDA, não da fonte toda: 7 de 289
  listagens são mais novas, a última de 29/12 9h45. Sondas de 30/12 22h49 e 31/12 4h49: 0 de 5 frescas.
- Foto na régua `reserva_por_item` (26/12 17h18, 28/12 12h25, 30/12 12h56), fora da régua da fila completa; entra na
  média do Ranking (`reserva.tempos` só olha a lista `ts`).
- Resultados das 20 últimas coletas, 17 a 30/12: 0 completa, 8 parciais, 7 sem fila, 5 falhas.
- Preços lidos em 31/12 (steamdataapi.com/pricing e /tos): Dev US$ 10/mês com renovação automática, ou US$ 12 por 30
  dias sem renovação. O que acontece no fim do teste grátis NÃO está escrito lá.

### Provas pedidas em 31/12 (só leitura; nada mudou no site)

- **Ranking** (`provas-ranking`): `notas_historico.ranking_consistente` tira da média só a lista `ts` de `reserva.json`
  (10 dias em dezembro). As fotos `por_item` (26/12 17h18, 28/12, 30/12) entram. Coletas com menos de 10% de itens
  completados (25, 27 e 29/12) nem são marcadas. Corrigido em 31/12, com o ok do usuário: 10% ou mais sai da média; menos de 10% entra e é declarado.
- **Idade dos campos da segunda fonte:** o documento dela só dá `priceUpdatedAt`; encomendas, anúncios e vendas não têm hora
  própria. `encomendas_ts` = `priceUpdatedAt` é presunção nossa. A página do item dizia "Agora: N encomendas" sem idade; desde 31/12 diz "Na última leitura".
- **288 x 289:** 288 = itens buscados. 289 = listagens guardadas da principal: 276 dos 288 + 13 que saíram da lista.
- **OpenSkin, 25/12 (correção):** o buraco de 15 a 19/12 é no histórico DIÁRIO de 6 de 6 itens; o histórico por HORA dos
  mesmos itens tem esses dias, e falta também 12/12, quando a nossa funcionou. O indício forte é outro: nenhuma leitura
  entre 23/12 12h e 24/12 18h de Brasília, entre 472 itens. É indício de parada junto, não prova de origem comum.
- **SteamApis, 25/12:** `sellDepth` ÷ nossos anúncios: mediana 35,14 em 247 itens e 38,17 em 1.800.

### Coleta de 31/12 (leitura diária, só leitura; runs 52996827486 e 52997042842)

- Fechou 13h08, parcial: 272 de 288, todos completados pela reserva por item (269 com os quatro dados da Steam Data API, idade
  mediana 0,9 h, máximo 17,7 h; 3 pelo catálogo com contagem guardada), 2 mantidos, 0 com dado da principal. Reserva inteira evitada.
- Sem a segunda fonte seriam 0 completados. A principal segue parada desde 28/12 19h15 (sonda de 12h57: nenhuma de 5 fresca).
- Sem dado do dia da principal, não há com o que comparar: `steamdata-escala` e `exportar-listagens` não foram rodados.

## Etapa 9 — Duas fontes principais (01/01/2027, pedido do usuário: "resolver a coleta"; publicada no dia)

- Medido: 0 de 288 itens da principal em 30 e 31/12; 0 de 20 coletas completas. Em 31/12 a outra fonte trouxe 269 de
  288 (93%) com os quatro dados do dia, e mesmo assim: coleta "parcial", fora do Ranking, Top 20 sem atualizar e nada
  no livro. O código novo conserta os quatro (`LODOUT_STEAMDATA_PRINCIPAL`).
- O que o código não resolve: o número de encomendas de graça. Busca refeita em 01/01: nenhuma fonte nova grátis.
  Preços relidos no dia: Steam Data API Dev US$ 10/mês (ou US$ 12 por 30 dias, sem renovação; `steamdataapi.com/pricing`);
  Steam API Hub "Market items" US$ 3,99/mês, pré-pago, mínimo US$ 5, sem assinatura (`steamapihub.com/en/pricing`),
  dado NUNCA testado por nós.

## Etapa 10 — Só fontes grátis, em fila (01/01/2027, pedido do usuário)

- Medido (run `medir-contagem`): OpenSkin com contagem de 286 dos 289 alvos, mediana 1,00 contra a do dia e o ponto da
  nota igual em 273 de 273. Idade: mediana 99 h; 27 com menos de 24 h. Não cai junto com a principal desta vez (dado de
  31/12 com a principal parada desde 28/12), ao contrário do que se via em 25/12.
- Contagem antiga com os anúncios do dia, no livro de dezembro: muda o ponto em 0,2% (1 dia), 0,5% (3 e 7), 1,2% (14),
  2,2% (21) e 1,9% (28 dias, só 268 pares).
- A principal voltou em 01/01: 110 dos 276 com dado de menos de 24 h às 14h.
- Simulação (run 53168330414): principal parada + segunda no grátis = 99%; sem a segunda = 64% (o catálogo do dia só
  tem 174 dos 276), 12 de 30 notas a mais de 5 pontos, todas pelo spread.
- Se a principal ficar parada o mês inteiro: ~18 dias completos e os outros parciais. Candidata grátis para esses dias:
  API Skins (100 consultas por 30 dias, sem cartão, todos os itens numa consulta), que exige entrar com a Steam. Não
  testada, e o dado da Steam vem "de um parceiro".

## Etapa 11 — Faixa de 20 a 24 h (01/01/2027; no branch, falta o ok do usuário para publicar)

- Coleta de 01/01, 13h29: parcial, 212 de 279 do dia, 60 com dado de 20 a 24 h. A segunda fonte trouxe 275 de 275 com a
  contagem e não foi usada nesses 60: eles só cediam com mais de 24 h, e "do dia" exige menos de 20 h. O código das 14h
  não cobria. Agora o dado do dia e inteiro da segunda substitui o de 20 a 24 h, e a falta é medida pela régua de 20 h.
- A nossa fonte voltou (sem parada marcada). O teste pago e a exportação não rodaram: o usuário recusou qualquer plano
  pago, e cada consulta sai da cota grátis do mês (1 usada até agora).
