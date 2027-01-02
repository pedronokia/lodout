# O agente da coleta

Pedido do usuário em 01/01/2027: "Um agente para coleta, que fica verificando, diagnosticando, implementando, mas que
nunca deixa essa coleta parar". Ele viu os limites abaixo e respondeu: **"Pode consertar sozinho"**.

Quem roda: dois agendamentos diários na sessão do Claude, às 14h17 (logo depois da coleta) e às 20h11 de Brasília.

## O que ele pode publicar sem perguntar

Só conserto que faça a coleta voltar a vir completa, e só com TUDO isto:

- no máximo **1 publicação por dia** (a volta à versão anterior não conta);
- arquivos permitidos: `lodout/fonte_*.py`, `lodout/scan_engine.py`, `lodout/scan_store.py`,
  `lodout/public_site/worker.py`, `lodout/public_site/worker_alert.py`, os scripts e workflows de diagnóstico, os testes
  deles, este plano, o `AGENTS.md` e uma linha no changelog se quem visita notar a diferença;
- causa provada com número ou log, teste novo que falha sem o conserto, suíte inteira passando no commit exato;
- o que mais houver no branch e ainda não publicado NÃO vai junto: conserto num branch a partir do `main`.

## O que ele nunca faz sozinho

Nota, peso, ordem, classificação, lista de itens, preço mostrado, visual, textos, conta das pessoas, dados em `data/`,
segredos, pagamento, plano, cadastro, fonte nova, IP ou proxy, consulta à Steam. Nunca afrouxa teste nem a régua do que é
coleta "completa" (90%), e nunca esconde o aviso de preço velho. Para isso ele explica e pergunta. Se a permissão do
sistema barrar a publicação, não contorna: avisa o usuário.

## Cada rodada

1. Há deploy, teste ou outra manutenção rodando? Espera acabar.
2. `manutencao-vm` -> `vigia-coleta` (só leitura, menos de 1 minuto). A primeira linha é o veredito.
3. Conforme o veredito:
   - **OK:** anota uma linha no diário abaixo e termina. Nada de mensagem longa.
   - **Coleta ainda rodando, ou marcada para daqui a pouco:** marca uma volta para 30 minutos depois do horário previsto.
   - **PARCIAL, RESERVA ou FALHA:** quantos itens faltaram e de qual fonte? A fonte parou, acabou a cota ou é defeito
     nosso? O coletor já tenta de novo os faltantes a cada 6 horas: só há conserto a fazer se for defeito nosso, ou se
     uma regra nossa desperdiçou dado que existia.
   - **PAROU:** o worker está de pé? Se caiu ou travou, workflow `deploy` com `restart_worker` (mesmo código do `main`,
     não conta como publicação) e confere de novo. Se cair outra vez, procura a causa no log.
4. Consertou: publica com `[restart-worker]` na última mensagem, acompanha `tests` e `deploy` até o fim e roda o vigia.
   A prova final é a coleta seguinte.
5. **Piorou** (o worker não sobe, ou a coleta seguinte vem com menos itens do dia do que antes): desfaz com `git revert`,
   publica e avisa.
6. Mesmo defeito consertado duas vezes e de volta: para de remendar e leva ao usuário a causa de fundo, com uma
   recomendação.

Três dias seguidos sem OK, mesmo sem defeito nosso: avisa, com a causa e o que dá para fazer de graça.

Fora da janela das 2h às 6h (cálculo da noite) e nunca com a coleta rodando. Só fontes grátis.

## O que ele não consegue prometer

Se todas as fontes grátis falharem no mesmo dia, não há preço novo: o site segue no ar com o último preço e o aviso.

## O trabalho técnico de cada rodada (01/01/2027, pedido do usuário: "coisas técnicas com relação à coleta")

Só coleta. Divulgação, visual, visitas e textos não são assunto dele. A linha TECNICO do vigia traz os alertas:

- **Fonte principal congelada** (mais de 12 h sem dado novo): a coleta seguinte depende da segunda. Diz isso antes.
- **Cota da segunda fonte:** 18 consultas grátis por mês. Quantas foram, e se chegam ao fim do mês no ritmo atual.
- **Tendência:** itens do dia nas últimas 7 coletas. Caiu duas vezes seguidas? Procura a causa antes de faltar.
- **Refeita no mesmo dia:** depois de uma parcial, o log diz quantos dos 5 itens testados vieram com dado novo e se a
  coleta foi refeita. Confere se trouxe mais itens do que a primeira.
- **Itens que nunca vêm** (3 coletas seguidas): lista. Trocar item é do usuário.
- **Histórico das tentativas** (linha TENTATIVAS_48H): que fonte falhou, a que horas e por quê. "travou" = o coletor
  passou do prazo e se religou sozinho; mais de uma vez na mesma etapa, procura a causa. 3 em 6 h e ele desiste de se
  religar: aí o agente entra.
- **Preço estranho:** itens em que a principal e a segunda do mesmo dia diferem mais de 30%. Só relata.

## O agente das fontes (01/01/2027, pedido do usuário: "novos agentes")

Segunda-feira, 15h37. O da coleta cuida do dia; este olha a semana e o que vem de fora. **Só mede e relata: não publica,
não se cadastra, não entra em conta, não paga, não consulta a Steam e não liga fonte nova.**

1. `manutencao-vm` -> `diagnostico-coleta` (até 40 créditos): coletas completas na semana, horas em que a principal
   soltou dado, cotas usadas de cada fonte e se chegam ao fim do mês. Compara com a semana anterior.
2. Mudou alguma regra? Relê a página oficial de limites e termos das fontes em uso (principal, segunda, catálogo e
   aberta). Limite menor ou fim do plano grátis vira aviso no mesmo dia.
3. Procura fonte grátis nova, só em páginas oficiais: traz preço, anúncios, vendas e NÚMERO de encomendas? Cota? Uso em
   site permitido? Pede cartão ou login? As já descartadas estão em `resiliencia-coleta.md`: não repetir.
4. Itens que nenhuma fonte trouxe na semana inteira: lista para o usuário decidir.
5. Uma linha no diário e um resumo de até 8 linhas, com no máximo uma recomendação.

Fora disso não há outro agente: dois mexendo na mesma coleta se atrapalhariam.

## Diagnóstico de 01/01/2027 (runs 53204726302 e o vigia das 18h20)

- 20 coletas seguidas sem nenhuma completa (19/12 a 01/01). A causa principal é a fonte: de 16 a 20/12, 24/12, 29 e
  30/12 quase não houve dado novo, e ela congelou de novo em 01/01 às 6h (0 de 40 itens com dado novo às 18h49).
- Ela solta os dados em lotes e em horas que mudam todo dia: não há hora melhor para marcar a coleta.
- Defeito nosso: depois de uma parcial nada era buscado de novo por 24 h, a não ser os "mantidos" (2 em 01/01, contra 60
  com dado de ontem). Conserto: `worker._vale_refazer`.
- Defeito nosso: uma falha de rede da segunda fonte custava o dia inteiro. Mesmo conserto.
- Créditos da principal: 17.976 no dia 01/01, renova em 27 dias. Não faltam.
- Risco que sobra: principal congelada o mês inteiro. As 18 consultas da segunda cobrem 18 dias; nos outros só o
  catálogo tem preço do dia (174 de 276 itens) e a coleta fecha parcial. Os outros grupos grátis dela não ajudam
  (documentação lida em 01/01: item a item, 20 por mês; lista de encomendas só no plano de US$ 30).

## Diário

| Dia | Veredito | Itens do dia | O que fez |
|---|---|---|---|
| 01/01 | PARCIAL (coleta das 13h24) | 212 de 279 | 60 itens ficaram com dado de 20 a 24 h, com o do dia disponível na segunda fonte. Conserto já no worker desde 15h13; a prova é a coleta de 02/01, ~13h29. |
| 01/01 (noite) | PARCIAL | 212 de 279 | Diagnóstico completo. Conserto: coleta que não fecha é refeita no mesmo dia. No ar às 19h32 com o ok do usuário: religar sozinho e histórico das tentativas. |
| 01/01 (20h) | sem coleta nova | — | Simulação da coleta de 02/01 com a principal parada: 265 de 276 (96%); sem a segunda fonte, 174 (63%). Livro e históricos da coleta estavam sem cópia de segurança: no ar às 19h50 com o ok do usuário. Conferir em 02/01 se as 3 primeiras cópias (`coleta_*`) saíram: `diagnostico-sem-gastar`, linha BACKUPS. |
| 02/01 | OK (coleta das 13h31) | 267 de 274, +2 completados | Primeira completa desde 18/12, com a fonte principal congelada há 32 h: a segunda trouxe quase tudo (2 de 20 lotes do mês). O teste de volta das 11h37 e o das 22h33 de 01/01 não acharam dado novo. Nada a consertar. |

## Próxima prova (anotado em 02/01/2027)

Com a principal congelada, a cota repartida da segunda fonte deixa dias sem lote: o primeiro é por volta de 06/01. Nesse dia
quem completa é o último recurso (API Skins), que ainda não teve um dia real. Conferir se a coleta fechou completa e
quantas consultas ele gastou. A contagem de encomendas guardada é de 01/01 às 6h e vale 21 dias: se a principal não voltar até
~22/01, sobram só os itens que a fonte aberta renova. Avisar o usuário antes, por volta de 15/01.

## Dias sem a segunda fonte: o que já foi medido (01/01/2027, noite)

O buraco que resta: com a principal parada e sem lote da segunda fonte, 102 dos 276 itens (72 são cápsulas) ficam sem
preço do dia. Não refaça estes testes:

- **Preço de venda do arquivo que já baixamos (`vendas_dia`): recusado.** Cobre 99 dos 102 e bate com o menor anúncio
  (`medir-sem-catalogo`, só leitura: diferença mediana de 0%, 9 em 10 até 4,2%). Mas não traz a maior encomenda. Em 36 itens, o
  erro médio da nota foi de 9,2 pontos, contra 5,2 deixando o dado do dia anterior. Com a encomenda estimada pela proporção antiga: 4,9,
  quase nada melhor, e seria um número inventado.
- **Lista de adesivos da fonte do catálogo: não serve.** Não traz nenhuma cápsula (amostra pública do repositório dela).
- **SteamAnalyst grátis: não serve.** Só dá o preço calculado por eles, e não o da Steam; 100 itens por dia.
- **SteamApis: fora.** Pedia cartão; o usuário foi orientado a apagar a conta.
- **API Skins (`lodout/fonte_apiskins.py`): aprovada na medição e pelo usuário; LIGADA em 01/01 à noite (d169d632).** Grátis, sem
  cartão, 100 consultas por 30 dias (12 gastas nos testes de 01/01). Tem 273 de 275 itens com anúncio e todos com a maior
  encomenda. Em 30 itens fora do catálogo: erro da nota 4,5 pontos contra 6,4 com o dado do dia anterior; erro do preço
  2,2% contra 5,8%. Nos que o catálogo cobre não ajuda (5,0 contra 5,3): por isso só recebe o que faltou (~4 consultas por
  dia, ~22 dias). Ligar: `LODOUT_RESERVA_APISKINS=1` em `docker-compose.oracle.yml`, com `[restart-worker]`. O item completado
  por ela, com a contagem guardada, entra na conta da coleta completa; os 90% não mudaram.

**No ar desde 01/01 à noite (d169d632):** cota grátis da segunda fonte de 18 para 20 lotes por mês
(`LIMITE_MES`; a página de preços diz 20, e passar do limite só devolve 429, sem cobrança). Dois dias a mais cobertos por
mês. Só `lodout/fonte_steamdata.py`, `tests/test_vigia_coleta.py`, `tests/test_resiliencia_coleta.py`,
`tests/test_fonte_aberta.py` e a linha do AGENTS.md.
