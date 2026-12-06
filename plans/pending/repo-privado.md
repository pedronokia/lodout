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

## Registro de decisões
| Decisão | Escolha | Por quê |
| --- | --- | --- |
| Como a VM recebe o código | Deploy key só de leitura, criada na VM | A chave privada nunca sai da VM; o `deploy.yml` não muda. O `git bundle` foi descartado: mexia no deploy e no rollback. |
| Testes continuam no GitHub | Sim, num job só | Em 7 dias houve 71 falhas no `main`: tirar o teste do caminho do deploy sem o executor próprio é arriscado. |
| Executor próprio (self-hosted) | Não agora | A VM atual é pequena e roda o site; com a Ampere (4 núcleos, 24 GB), vale reconsiderar e zerar os minutos. |

| Publicações por dia | Juntar, até ~6/dia (portão, 05/12) | O que mais pesa nos minutos é a quantidade de pushes no `main`. |
| `criar-ampere` | 1x por dia (portão, 05/12) | Cada rodada ~4 min; dá para rodar à mão. |
| Links para o GitHub | Tirar os três (portão, 05/12) | Rodapé "Sugerir melhoria" e "Código aberto", Sobre; o FAQ também citava o código aberto. |

## Ainda em aberto
- Fase 4: o GitHub dispara os crons de repositório privado com a mesma
  irregularidade dos públicos? Só dá para medir depois da troca (passo 4.3).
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
| 4 | artefatos antigos apagados (06/12: 103 restantes, 382 MB). A troca para privado é do usuário: o proxy da sessão recusa mudar configurações do repositório (Settings -> General -> Danger Zone -> Change visibility). Depois: um deploy de conferência e uma semana medindo os minutos. |
