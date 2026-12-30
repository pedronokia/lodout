# Venda sugerida de item de drop (30/12, pedido do usuário; pesquisa e opção no branch, sem publicar)

Pergunta: por quanto vender o que veio no drop semanal, sem preço pago?

**Fontes lidas em 30/12.** Steam (FAQ 61F0-72B7-9A18-C70B): taxa de 5% + 10%, mínimo de US$ 0,01
em cada; o anúncio mais barato vende antes. Drop: 3 caixas, 2 terminais e 5 coleções (tradeit.gg/blog/cs2-drop-pool,
shattered.io, `set_timed_drops_*` nos arquivos do jogo); troca na quarta, 01:00 UTC (três listas da
comunidade; a Valve não publica a hora). Não achei regra oficial sobre prazo para vender um drop.

**Medido** (`manutencao-vm` -> `simular-drop`, run 52652996060; vendas diárias em dólar, último ano,
semanas com o preço abaixo do típico de 30 dias, espera de até 30 dias, contra vender hoje):

| regra | caixas e terminais (128 casos) | skins das coleções (281) | outras caixas (758) |
|---|---|---|---|
| preço de hoje | vendeu 70%, média -9,4% | 70%, -6,8% | 79%, -3,1% |
| mediana de 7 dias | 34%, -12,7% | 56%, -8,0% | 56%, -4,0% |
| mediana de 30 dias (regra atual) | 12%, -15,1% | 13%, -13,2% | 23%, -6,0% |
| maior de 30 dias | 5%, -15,1% | 2%, -14,6% | 6%, -6,8% |

"Vendeu" exige que metade das vendas de um dia saia pelo valor ou mais; é critério duro. No ano
anterior a diferença nas caixas do drop era pequena (-1,9% x -0,8%). Os casos se sobrepõem: o último
ano é quase uma queda só. Dia da semana (contra a média de 7 dias): quarta -3,5%, quinta -2,8%,
domingo e segunda +1,8%. Sem histórico: Sealed Genesis Terminal e quase todas as skins do drop.

**Correção:** custo 0 já valia como "de graça" nos itens lidos hoje (`source == "steam"`); só a origem
antiga `steam_sync` o ignora. Nenhum dado novo é gravado.

**Proposta:** a pessoa marca "Veio de graça"; sugestão = preço de hoje, com o que ela recebe; a mediana de
30 dias fica só como referência. Preparado em 30/12 com o ok do usuário; publicar espera outro ok.

## Vale esperar? (30/12, run 52655695256, até 4 anos de vendas; média contra vender no dia)

| no último ano | 30 dias | 90 dias | 180 dias | anunciar +10% por 90 dias |
|---|---|---|---|---|
| skins das coleções do drop (9 itens) | -13% | -34% (1% dos casos rendeu mais) | -56% | -28% |
| caixas e terminais do drop (4) | -13% | -28% (21%) | -46% | -25% |
| outras skins (97) | -4% | -12% (17%) | -23% | -7% |
| outras caixas (34) | -4% | -9% (27%) | -21% | -11% |

Nos anos anteriores muda: caixas do drop, 1 ano guardadas: -41%, +44%, -34% (do mais novo ao mais
antigo); skins do drop, -76% (só um ano medido); outras skins, +48%, +54%, -18%; outras caixas, +19%, +87%, +25%.
**Leitura:** item que ainda cai no drop, vender logo; item que não cai mais, não há resposta única.
Limites: poucos itens do drop com histórico, casos sobrepostos, e a lista é a dos itens acompanhados hoje.

**Separação (30/12, preparada com o ok do usuário; publicar espera outro ok):** no que ainda cai no drop,
só o preço de hoje; no resto, também "Se preferir esperar", com o típico de 30 dias, quando ele está acima.
