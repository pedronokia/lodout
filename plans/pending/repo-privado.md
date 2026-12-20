# Deixar o repositório privado

Pedido do usuário (05/12): "Eu acho que temos que nos proteger, as outras
empresas vão querer fazer o que entregamos" → "sim, planeja deixar privado".

## O que a pesquisa achou (05/12)

- **Minutos do Actions.** Repositório público não paga minutos; privado no
  plano grátis tem **2.000 min/mês** e cada job é cobrado arredondado para
  cima, por job. Na última semana (28/11 a 05/12):
  - `tests`: 291 rodadas (224 de push no `main`, ~32 por dia; 71 falharam,
    28 foram canceladas). Cada rodada tem 3 jobs: `test` ~5 min,
    `visual` ~2 min e `pip-audit` ~1 min, ou seja, **~8 min cobrados por
    rodada**.
  - `deploy`: 126 rodadas reais (~1-2 min) e 119 puladas (job pulado não
    é cobrado).
  - `criar-ampere`: o cron pede a cada 10 min, mas o GitHub só disparou
    18 vezes na semana, com ~4 min cada. Em repositório privado não há
    garantia de que continue raro.
  - Resto (health-check, tls-check, backup, manutencao-vm): ~300 min/mês.
  - **Projeção se virasse privado hoje: ~8.000 a 9.000 min/mês, 4x o
    limite.** O que mais pesa é a quantidade de publicações no `main`.
- **O deploy quebra.** A VM faz `git fetch origin` por HTTPS sem senha
  (`deploy.yml`, `migrar-vm.yml`). Com o repositório privado, o fetch falha
  e nenhum deploy sobe.
- **Artefatos: 2,8 GB** em 1.798 artefatos (as imagens-base e os diffs
  visuais de cada rodada, guardados por 90 dias). Repositório privado grátis
  tem **500 MB** de armazenamento para Actions. Acima disso, os uploads
  falham.
- **O site aponta para o GitHub.** O rodapé tem "Sugerir melhoria"
  (`/issues/new`) e "Código aberto", e `sobre.html` tem um link "GitHub".
  Com o repositório privado, esses links levam a uma página 404 para o
  visitante.
- Não há forks, rulesets nem GitHub Pages. O repositório tem 3 estrelas.
  Temos permissão de admin pela API.
- **O que já foi público continua público.** Qualquer pessoa pode ter
  clonado o código e o histórico, o AGENTS.md e os logs. Fechar o
  repositório protege só o que vier depois.
- Ao virar privado, perde-se o secret scanning e a push protection
  gratuitos, que valem só para repositórios públicos. Os alertas do
  Dependabot continuam funcionando.

## Fases

### Fase 1: deploy sem depender do GitHub público
Verificado quando: um deploy normal sobe com a VM sem fazer `git fetch` do
GitHub.

#### Passo 1.1: a VM busca o código com uma deploy key (Tamanho: S)
- Critério: `manutencao-vm` -> `chave-deploy` cria `~/.ssh/lodout_deploy`
  só na VM, fixa a chave pública oficial do GitHub no `known_hosts` e mostra
  a parte pública. Ela é cadastrada como deploy key SÓ DE LEITURA
  (`POST repos/pedronokia/lodout/keys`, `read_only=true`). Rodando a ação
  de novo, a VM troca a origem do `~/skinvault` para SSH com
  `core.sshCommand` apontando para a chave; o `deploy.yml` continua com o
  mesmo `git fetch origin`, sem mudança.
- Critério: `migrar-vm.yml` copia a chave da VM antiga para a nova e clona
  por SSH quando ela existe (HTTPS se não existir).
- Comando de verificação: `chave-deploy` termina com "fetch ok" e um deploy
  normal sobe com o `/readyz` respondendo, ainda com o repositório público.
- Arquivos: `.github/workflows/manutencao-vm.yml`, `.github/workflows/migrar-vm.yml`
- Bloqueado por: nada

### Fase 2: cortar os minutos para caber em 2.000/mês
Verificado quando: a semana seguinte, medida com o script de contagem por
rodada, projeta menos de 1.700 min/mês, com folga.

#### Passo 2.1: um job só no `tests` (Tamanho: M)
- Critério: `test`, `visual` e `pip-audit` viram passos de um único job
  (o arredondamento passa a ser 1 por rodada, não 3). O `pip-audit` só roda
  quando `requirements*.txt` mudou ou 1x por semana. A captura visual pula
  quando o push não mexe em `lodout/public_site/` nem em `tests/visual/`.
  O cache do pip e do Chromium continua.
- Critério: `paths-ignore` para pushes que só mudam `*.md`, `plans/**` e
  `docs/**` (sem teste nem deploy).
- Critério: os artefatos ficam por **2 dias** (`retention-days: 2`) e o
  `visual-diff` só sobe quando a comparação falha.
- Comando de verificação: 3 rodadas seguidas medidas pela API (jobs e
  duração) com ~4-5 min cobrados por rodada.
- Arquivos: `.github/workflows/tests.yml`
- Bloqueado por: nada

#### Passo 2.2: agendamentos mais raros (Tamanho: S)
- Critério: `criar-ampere` com a frequência escolhida no portão (abaixo);
  `health-check` a cada 6 h (o worker já avisa o Discord quando a coleta
  falha); `tls-check` e `backup-offsite` continuam 1x por dia.
- Comando de verificação: `gh api .../actions/workflows` e os crons no
  diff.
- Arquivos: `criar-ampere.yml`, `health-check.yml`
- Bloqueado por: nada

#### Passo 2.3: regra de publicação no AGENTS.md (Tamanho: XS)
- Critério: nova regra em "Publicar no `main`": juntar as mudanças no
  branch da sessão e publicar no `main` no máximo ~6 vezes por dia, no
  total de todas as sessões; rodar a suíte localmente antes, como já pede
  a regra 1; regerar as imagens-base só uma vez por publicação.
- Arquivos: `AGENTS.md`
- Bloqueado por: nada

### Fase 3: o site para de apontar para o GitHub
Verificado quando: o rodapé e `/sobre` não têm link para
`github.com/pedronokia/lodout`, e os testes protegem isso.

#### Passo 3.1: links do rodapé e do Sobre (Tamanho: S)
- Critério: conforme a escolha do portão.
- Arquivos: `templates/partials/_rodape_links.html`, `templates/sobre.html`,
  testes que verificam esses links, changelog.
- Bloqueado por: nada

### Fase 4: limpar e virar a chave
Verificado quando: `visibility: private`, deploy depois da troca
funcionando, e o armazenamento do Actions abaixo de 500 MB.

#### Passo 4.1: apagar os artefatos antigos (Tamanho: S)
- Critério: apagar pela API os 1.798 artefatos, exceto os das últimas 24 h.
- Bloqueado por: 2.1 (senão eles voltam a acumular)

#### Passo 4.2: trocar a visibilidade (Tamanho: XS)
- Critério: `visibility=private` (pela API ou pelo usuário em Settings,
  conforme o portão). Depois, um deploy manual de conferência e o site no
  ar.
- Bloqueado por: 1.1, 2.1, 2.2, 3.1, 4.1

#### Passo 4.3: uma semana medindo (Tamanho: XS)
- Critério: 7 dias depois, contar os minutos da semana (script por job) e
  comparar com 2.000/mês. Se passar de 1.700, levar os números ao usuário.
- Bloqueado por: 4.2

#### Medição da semana (13/12, passo 4.3)
Método: todas as rodadas criadas de 06/12 a 13/12 15:00 UTC (365 rodadas,
381 jobs; `actions/runs` + `runs/{id}/jobs`), cada job arredondado para o
minuto de cima, como o GitHub cobra. O campo `billable` de `runs/{id}/timing`
veio zerado em todas, e a API de cobrança da conta não é alcançável desta
sessão: o número é a soma dos jobs, não a fatura.

| Workflow | Jobs | Minutos |
| --- | --- | --- |
| tests | 155 | 964 |
| deploy | 67 | 139 |
| manutencao-vm | 45 | 83 |
| criar-ampere | 7 | 34 |
| health-check, tls-check, backup-offsite, teste-csmarketapi, Dependabot | 39 | 39 |
| **Total** | **313 com tempo** | **1.260** |

Por dia: 06/12 107, 07/12 181, 08/12 233, 09/12 59, 10/12 119, 11/12 169,
12/12 305, 13/12 87 (até 15:00). Média ~158 min/dia, **~4.700 min em 30
dias, 2,4x os 2.000**. O `tests` é 77% do total: 155 rodadas em 8 dias
(~19/dia, contra a regra de ~6 publicações), sendo 45 por `workflow_dispatch`
(regerar imagens-base) e 46 com falha (08-10/12). Cada rodada leva ~6,2 min
(o plano previa ~5,5). Crons: o health-check rodou 11 vezes em 8 dias (o
agendamento pede a cada 6 h, ~32): o GitHub pula disparos de cron também no
privado.

#### Conserto estrutural (13/12, pedido do usuário)
O usuário pediu os itens (1)-(4) abaixo, sem afrouxar nenhum teste e com o
deploy ainda exigindo `tests` verde no `main`. Commits ffaf9ef9 e 3dcd7800.

| Item | O que já existia | O que mudou | Economia estimada |
| --- | --- | --- | --- |
| 1. Workflow só de imagens-base | O `workflow_dispatch` do `tests` com `atualizar_baselines` já pulava o pytest: as 45 rodadas da semana custaram **89 min** (~1,4 min reais, 2 cobrados), não 45 x 6 | `imagens-base.yml` separado (só Playwright + captura, run 49128301731: 71 s); o input saiu do `tests` | ~0-10 min/semana; o ganho é não confundir as duas coisas |
| 2. Cancelar rodada superada | `concurrency` com `cancel-in-progress` no `tests` desde 05/12 (por workflow + ref + evento) | nada (comentário sobre a regra 8 do AGENTS) | 0 nova (4 rodadas canceladas, 25 min, na semana) |
| 3. Só texto não roda suíte | `paths-ignore` de `**.md`, `plans/**`, `docs/**` desde 05/12; o changelog é `changelog.py`, então segue o caminho normal | nada; conferido: nenhum teste lê `.md`, e o push 471e2de8 (só `.md`) não disparou rodada | 0 nova |
| Novo: push só de PNG de `tests/visual/baseline/` | rodava o pytest inteiro (~11,5 min) | se o pytest já passou no commit anterior (mesmo código, conferido pela API do Actions), roda só a comparação visual; se a consulta falhar, roda tudo | 19 desses pushes na semana: **~200 min/semana** |
| AGENTS regra 2 | | regerar as imagens-base ANTES de publicar o visual | as 46 rodadas com falha da semana (325 min) eram visual sem base nova |

Projeção depois do conserto, com o mesmo volume de pushes: ~1.260 - 200 =
~1.060 min/semana, **~4.500/mês**: ainda acima dos 2.000. A maior fatia
continua sendo o pytest de cada push de código no `main` (77 de 100 pushes;
~11,5 min por rodada). Corte proposto, sem tirar teste: `pytest-xdist -n 2`
(o runner tem 2 núcleos). Medido nesta sessão: suíte inteira 216 s em série,
108 s com `-n 2`, 2.291 testes passando nos dois. Falta conferir no CI a
cobertura combinada (`pytest-cov` soma os workers) e testes que dependem de
ordem (um desses apareceu e foi corrigido em 13/12). Depois disso, o que
sobra é volume: ~13 publicações/dia contra as ~6 da regra 9.

**Testes em paralelo LIGADOS (13/12, ok do usuário):** `pytest -n 2`
(`pytest-xdist==3.9.0`) no passo "python -m pytest -q" do `tests`; mesmo
`--cov=lodout`, mesmo mínimo de 90%. Conferido no Actions antes de valer,
no branch, contra a rodada em série do push 3dcd7800 (run 49129765532):

| Rodada | pytest | Testes | Cobertura total | Job (cobrado) |
| --- | --- | --- | --- | --- |
| Série, 3dcd7800 | 796 s | 2.291 passed | 16.440 / 1.235 / 92,49% | 14:29 (15 min) |
| Paralelo 1 (run 49153262166) | 434 s | 2.291 passed | 16.440 / 1.235 / 92,49% | 9:01 (10 min) |
| Paralelo 2 (run 49154249669) | 535 s | 2.291 passed | 16.440 / 1.235 / 92,49% | 10:14 (11 min) |

Por arquivo, as duas rodadas em paralelo diferem da série só em 1 linha
que troca de arquivo (`account.py` 42 -> 43 sem teste, `server.py` 173 ->
172): efeito da ordem dos testes, total igual. Nenhum teste instável nas
duas rodadas. Economia medida: ~4-5 min por rodada com pytest (15 -> 10-11
cobrados). Com os 77 pushes de código da semana passada, **~300-380
min/semana**. Projeção somando os dois cortes: ~1.260 - 200 - 340 = ~720
min/semana, **~3.100 min/mês**: ainda ~1,5x os 2.000. O que sobra é volume
(~13 publicações/dia contra ~6 da regra 9) e o próprio pytest (~7-9 min por
rodada). Próximo corte sem afrouxar teste: cumprir a regra 9 (com ~6/dia e
~11 min por publicação + deploy, dá ~2.300/mês, perto do limite); depois,
executor próprio na Ampere.

Remedição: semana de 13/12 ~16:00 UTC a 20/12, mesmo método, agendada
(o paralelo vale a partir desta publicação, ~20:00 UTC de 13/12).

#### Remedição (20/12, semana de 13/12 16:00 a 20/12 16:00 UTC)
Mesmo método (rodadas por `created`, `runs/{id}/jobs`, cada job arredondado
para o minuto de cima, jobs sem tempo pulados): 250 rodadas, **842 min**.

| Workflow | Rodadas | Minutos |
| --- | --- | --- |
| tests | 83 | 640 |
| imagens-base | 39 | 79 |
| deploy | 81 | 66 |
| health-check | 17 | 17 |
| criar-ampere | 8 | 15 |
| backup-offsite, tls-check, Dependabot | 23 | 25 |
| **Total** | **250** | **842** |

Por evento: push 592, workflow_dispatch 102, workflow_run 65, schedule 48,
pull_request 25, dynamic 10. Por dia: 13/12 (desde 16:00) 107, **14/12 460,
15/12 242**, 16/12 8, 17/12 6, 18/12 6, 19/12 9, 20/12 4.

**Leitura: a semana não é comparável aos 1.260 da anterior.** A franquia
de dezembro acabou em 15/12: de 16 a 20/12 as rodadas falham sem rodar
(70 falhas na semana, 37 do `tests`, e todos os crons). Os 842 min são
quase todos de 2,3 dias (13/12 16:00 a 15/12): **~350 min/dia, ~10.500 em
30 dias, ~5x os 2.000** -- pior que a semana anterior (~158/dia), porque o
volume subiu (14/12: 460 min).

- `tests` por push no `main`: 77 rodadas. 72 de código: 534 min, mediana
  9 min (o `-n 2` baixou de ~11,5 para ~9).
- Pushes só de PNG: 5 (58 min). **Só 1 usou o atalho "Só imagens-base"
  (2 min)**; os outros 4 rodaram tudo (13-15 min), porque o pytest do
  commit anterior não tinha passado (cancelado ou com falha), e o atalho só
  vale com o anterior verde.
- `imagens-base`: 39 rodadas, 79 min (~2 min cada): barato.

Próxima maior fatia: o pytest de cada push de código no `main` (~63% do
total). O `-n 2` já está ligado. Cortes seguintes, todos no plano de janeiro
(`plans/pending/actions-janeiro-2027.md`, aprovado em 19/12): (1) volume --
teto de 25 publicações no mês, no máximo 6 por semana e 2 por dia;
(2) `COVERAGE_CORE=sysmon` no passo do pytest (corte E, medido 219 s -> 143
s local, mesma cobertura); (3) crons mais espaçados (cortes A-D). Projeção
com o plano: ~42% da franquia. Nada pago, nenhum cartão.


| Decisão | Escolha | Por quê |
| --- | --- | --- |
| Como a VM recebe o código | Deploy key só de leitura, criada na VM | A chave privada nunca sai da VM; o `deploy.yml` não muda. O `git bundle` foi descartado: mexia no deploy e no rollback. |
| Testes continuam no GitHub | Sim, num job só | Em 7 dias houve 71 falhas no `main`: tirar o teste do caminho do deploy sem o executor próprio é arriscado. |
| Executor próprio (self-hosted) | Não agora | A VM atual é pequena e roda o site; com a Ampere (4 núcleos, 24 GB), vale reconsiderar e zerar os minutos. |

| Publicações por dia | Juntar, até ~6/dia (portão, 05/12) | O que mais pesa nos minutos é a quantidade de pushes no `main`. |
| `criar-ampere` | 1x por dia (portão, 05/12) | Cada rodada ~4 min; dá para rodar à mão. |
| Links para o GitHub | Tirar os três (portão, 05/12) | Rodapé "Sugerir melhoria" e "Código aberto", Sobre; o FAQ também citava o código aberto. |

## Ainda em aberto
- Fase 4 respondida (13/12): sim, os crons seguem irregulares no privado.
- Minutos acima do plano (13/12): (b) feito em 13/12 (acima); (d) recusado
  pelo usuário. Seguem (a) cumprir a regra de ~6 publicações/dia, (c)
  executor próprio quando a Ampere existir e o próximo corte, `pytest-xdist`.
- Executor próprio na Ampere: fog até a VM existir.

## Sempre / Nunca
- Sempre: deploy funcionando antes e depois da troca; os testes continuam
  travando o deploy.
- Nunca: apagar o `data/` da VM, mudar segredos, desligar testes para
  economizar minutos sem o ok do usuário, ou pagar planos.

## Progresso
| Fase | Status |
| --- | --- |
| 1 | feito (06/12): chave cadastrada pelo usuário e testada na VM (fetch ok) |
| 2 | feito (05-06/12): tests num job (~5,5 min), crons, regra no AGENTS.md |
| 3 | feito (05/12) |
| 4 | feito (06/12): artefatos antigos apagados (103 restantes, 382 MB), repositório privado pelo usuário e deploy de conferência ok (run 47673382426). Semana medida em 13/12 (abaixo): **passou do limite**, números levados ao usuário. |
