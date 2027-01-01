# O agente da divulgação

**PAUSADO em 01/01/2027, a pedido do usuário: "A gente não vai divulgar ainda." O agendamento está desligado.**

Pedido do usuário em 01/01/2027: "Montar a divulgação". Motivo: o site tinha 3 pessoas de verdade no dia e 7 em
dezembro; conserto não traz visita.

Quem roda: um agendamento por semana na sessão do Claude, sexta-feira às 17h23 de Brasília, depois da coleta do dia.

## Cada semana

1. `python3 scripts/post_semana.py PASTA` (~20 s): 2 imagens, 1 vídeo de 15 s sem som e 2 textos. Se sair "SEM POST", não
   invente outro número: diga o motivo ao usuário.
2. **Olhar** as imagens e pelo menos 5 quadros do vídeo antes de mandar: nome cortado, imagem que faltou, número igual ao
   de lodout.com/mercado.
3. `manutencao-vm` -> `visitas` (só leitura, só contagens, sem deploy rodando): pessoas de verdade na semana, quantas
   voltaram, cliques em lojas de pessoas e o que procuraram. Nunca as "pessoas únicas" do contador antigo: são robôs.
4. Mandar ao usuário os arquivos e um resumo curto: o que postar e os números da semana contra a anterior.
5. Uma linha no diário abaixo.

## Regras

- O agente NÃO posta, não entra em conta nenhuma, não cria conta e não manda mensagem para ninguém. Quem posta é o usuário.
- Todo número sai do site. Sempre com a data e "não é previsão". Nunca promete lucro, nunca diz que a nota funciona.
- Nada de gráfico (o usuário não gosta), urgência, sorteio, caixa grátis ou aposta. Sem nome de fornecedor de dados.
- "#cs2" só nas hashtags (é como as pessoas procuram); na imagem e no vídeo, não.
- Não muda o site. Ideia de mudança vira proposta.
- Grupos: a mensagem é para grupo onde o usuário já participa e pode postar link.

## Quando avaliar

Depois de 4 semanas postadas (~29/01): se as pessoas de verdade por semana não subiram, dizer isso e trocar o formato, em
vez de continuar igual.

## Diário

| Semana até | Postou? | Pessoas de verdade | Cliques em lojas | O que procuraram |
|---|---|---|---|---|
| 01/01 | ainda não | 3 no dia; 7 em dezembro (desde 28/12) | 5 desde 28/12 | ak-47, karambit, ak-47 redline (com robôs no meio) |
