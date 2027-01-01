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

## Primeira tarefa

Coleta que fecha PARCIAL espera 24 horas pela próxima completa; no meio, só os itens mantidos de antes são buscados, até
60 por rodada, e nada disso acontece com a fonte principal parada. Medir se uma segunda coleta completa no mesmo dia
traria mais itens (créditos do mês incluídos) antes de mudar.

## Diário

| Dia | Veredito | Itens do dia | O que fez |
|---|---|---|---|
| 01/01 | PARCIAL (coleta das 13h24) | 212 de 279 | 60 itens ficaram com dado de 20 a 24 h, com o do dia disponível na segunda fonte. Conserto já no worker desde 15h13; a prova é a coleta de 02/01, ~13h29. |
