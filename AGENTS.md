# Lodout — contexto para agentes

Este repositório mantém **um único produto: o site público Lodout**.
Não recrie o app desktop nem a UI web paralela. O preview local do próprio
site (`scripts/dev_public_site.py`) e o worker de coleta continuam necessários.

## Stack e estrutura

- Python 3.12 (piso subiu de 3.9 em 2026-11-05 -- Pillow 11.3.0, última
  da série 11.x, tinha 73 CVEs sem patch retroativo; o fix exige
  Python >=3.10, e 3.12 já era testado na CI), Flask, SQLite e `httpx`;
  dependências em `requirements-public-site.txt`.
- `lodout/public_site/`: rotas, templates, CSS, JavaScript, autenticação,
  persistência, testes operacionais e worker do site.
- Alguns módulos de domínio em `lodout/` são dependências diretas do site
  ou do worker (Steam pública, catálogo, coleta, recomendações, sinais,
  aposentadorias e trades). Antes de remover um módulo, confira imports diretos
  e dinâmicos e rode os testes.
- `scripts/dev_public_site.py`: preview local. Produção usa
  `Dockerfile.public-site`, `docker-compose.public-site.yml`,
  `docker-compose.oracle.yml` e `.github/workflows/`.
- `tests/`: testes do site e dos módulos compartilhados que ele usa.

## Pesquisar antes de decidir (regra do usuário, 24/12)

"Antes de decidir alguma coisa, pesquisa antes." Vale para todo fato do jogo,
da Steam ou do mercado que vire texto, nome, cálculo, filtro ou peso:

1. Procure ANTES a fonte oficial: ajuda da Steam, posts da Valve e arquivos do
   jogo. Memória e "parece óbvio" não são fonte.
2. Só achou fonte da comunidade? Confira em mais de uma, com data, e diga isso
   no código. Não achou? O site não afirma.
3. Registre no código ou aqui a fonte e o dia em que foi lida.
4. Nome em português só vem de `lodout/nomes_ptbr.json`
   (`scripts/gerar_nomes_ptbr.py`, arquivos do jogo). Nada de tradução à mão.
5. A pesquisa não libera mudança de nota, peso, ordem ou publicação: isso
   continua precisando do ok do usuário.

**Auditoria de 24/12 (o que estava errado):** encomenda tratada como diária;
~40 nomes de caixas inventados sob o título "tradução oficial" ("Caixa Recuo"
em vez de "Caixa do Coice"), além de "Remendo", "Pacote de Música" e "Grafite
Selado"; Recoil como drop ativo (saiu em 11-12/03/2026: só listas da
comunidade, a Valve não anunciou a saída); Fever como drop semanal (é do
Arsenal, `cases.entrada_no_jogo`); terminais lacrados fora do drop semanal;
Glossário sem os 5 Ocultos e sem o Souvenir criado na loja do Major.
**Conferido e certo:** taxa de 5% + 10% com mínimo de R$ 0,01 cada, trava de 7
dias, 5 Ocultos viram faca/luva, Souvenir no contrato normal, fim das cápsulas
de Major, desgastes e raridades em português. A chance por coleção e o float
do trade-up são fórmula da comunidade (a Valve não publica).

## Produto e segurança

- A fonte de dados do mercado é a Steam Community Market pública. Nunca peça,
  leia ou armazene senha, cookie de sessão ou chave privada da Steam.
- A autenticação opcional do site usa Steam OpenID; não automatize ações na
  conta Steam.
- Visitar páginas públicas não inicia scans. O processo `worker` é o único
  responsável pela coleta de preços e respeita os limites da Steam.
- Consultas de rede em telas do visitante só acontecem por ação explícita,
  fora do carregamento automático da página.
  O inventário da conta (`public_site/inventario.py`) sincroniza no login
  (a ação da pessoa), em segundo plano, e 1x por dia pelo worker
  (`LODOUT_INVENTARIO_DIARIO=1`); abrir `/conta` nunca consulta a Steam.
  O preço pago é sempre digitado pela pessoa: ele só existe no histórico
  privado do Mercado, e o site nunca pede chave de API nem sessão.
  Quem pagou valores diferentes pelo mesmo item separa as unidades em
  lotes (`user_portfolio.separar`/`juntar`, campo `lote`); a sincronização
  (`inventario._acertar_lotes`) trata os lotes do mesmo nome juntos. Mudou
  a mesclagem? O worker também sincroniza: publique com `[restart-worker]`,
  senão o worker antigo apaga os lotes extras.
  Anunciar no Mercado tira o item do inventário público até vender, então
  "sumiu" não prova venda (relato de 2026-11-16: a sincronização apagava o
  valor pago). Item com valor pago que some fica na conta com `fora_desde`;
  a pessoa marca "Está anunciado" (`anunciado`, fica até ela tirar) ou
  "Vendi" (sai da lista e vai para `user_vendidos`, mostrado no Histórico;
  "Meus trades" são as TROCAS entre jogadores, `user_trocas.py`, desde
  2026-11-17: deu x recebeu, valor de cada lado no dia; os registros
  antigos de compra e venda migram para `user_vendidos` com source
  "trades" e no Histórico só podem ser apagados, não "desfeitos"). Volta sem as marcas se
  reaparecer no inventário. Só o sem valor pago sai sozinho. Vendas e
  trocas da Steam não são públicas: o site não tem como saber sozinho. Valores apagados antes disso:
  `python -m lodout.public_site.recuperar_posicoes STEAMID|--todos
  [--aplicar]`, lendo os backups diários (7 dias) — o quadro temporário no topo
  de `/conta` venceu em 23/11 e foi retirado em 27/11. Item vendido ou removido
  entra em `preferencias.recuperar_ignorar` e não volta;
  "desfazer venda" no Histórico devolve o lote e tira o nome dessa lista.
- O site descreve dados observados; não promete retorno nem faz previsão.
- Mantenha validação, CSRF, limites de tentativas e codificação de saída nas
  rotas que recebem dados.
- Não adicione segredos, arquivos `.env`, chaves, bancos locais ou dados
  pessoais ao Git.

## Dados locais e persistência

- `data/` é armazenamento local e pode conter banco de contas, chave de sessão,
  caches e logs. **Nunca o apague em uma limpeza de código**.
- Use `lodout._paths.atomic_write_text` / `atomic_write_bytes` para arquivos
  persistentes, não `Path.write_text` diretamente.
- Para registros JSON, use `load_json_record`; JSON malformado é colocado em
  quarentena em vez de ser tratado como registro vazio.
- Backups do site e do banco têm regras próprias em `public_site/db_backup.py`.
- Evite defaults de caminho capturados na definição de funções; resolva o
  caminho atual dentro da função para que testes possam isolá-lo.

## Steam e análise

- `steam_api.RATE_LIMIT_DELAY_S` é a fonte única dos intervalos. Consulte o
  valor no momento da chamada; não o copie para constantes ou defaults.
- Respeite o disjuntor de rate limit da Steam. Não faça requisições extras de
  diagnóstico nem retry imediato após 429.
- Uma listing page sem histórico pode ser throttle silencioso. Em varreduras,
  várias respostas vazias em sequência são suspeita de bloqueio, não prova de
  que cada item não tem histórico.
- Em `_find_query`, priorize nome exato, depois substring, e só então
  correspondência aproximada explicitamente permitida. Não retorne o primeiro
  resultado do laço.
- Datas da Steam sem ano referem-se ao ano corrente; normalize-as antes de
  gerar chaves persistentes.
- Percentuais internos usam escala de **0 a 100**. Não multiplique por 100
  uma segunda vez.
- Evidência histórica do modelo: momentum reverte à média em skins; a inversão
  não se aplica a caixas, cujo comportamento de longo prazo é diferente.
  O preço absoluto também foi um sinal forte. Não use resultados contaminados
  por lookahead nem transforme resultados passados em promessa de lucro.
- Registros de aposentadoria de caixas exigem fonte factual. Não invente data
  de saída do drop pool; consulte `retirements.py` e os dados persistidos.
- O catálogo amplo (`public_site/catalogo.py`, plano em
  `plans/archive/catalogo-grande.md`) varre a busca do Mercado no tempo livre
  do worker, com pausa de `RATE_LIMIT_DELAY_S` × `LODOUT_CATALOGO_FATOR_PAUSA`
  e parando no primeiro 429 (2 h sem tentar). A busca é a consulta mais
  vigiada da Steam: não acelere a varredura sem medir os bloqueios em
  `/api/health` → `catalogo`. Liga com `LODOUT_CATALOGO=1` (só produção).
  Medido em 15/11: a busca sem login devolve 10 itens por página (não 100);
  o mercado inteiro leva ~15 h, então a rodada completa é 1x por dia.
  404 não é 429 e não aciona o disjuntor (25/11: `start=2664` em Rifles travou
  a varredura): `steam_api` devolve `SEARCH_NOT_FOUND` e loga um trecho da
  resposta; `catalogo` conta 3 falhas no MESMO `start` e encerra a fatia para
  liberar as próximas, registrando `erros_404_fatias` no `/api/health`.
  Rodada com fatia pulada por 404 NÃO é completa (25/11: 10 fatias, só 2960
  itens e `motivo="completa"` no ar): não renova `ultima_completa_ts`, expõe
  `erros_404_fatias_rodada` e `fim_ultima_rodada_ts`, espera 24 h antes de
  tentar de novo e avisa o Discord com 3+ fatias puladas. Desde 26/11 o estado
  guarda `fatias_puladas` (fatia/tag/start/hora, até 20) e `retomar`: a rodada
  seguinte começa na PRIMEIRA fatia pulada, no `start` em que ela falhou, em vez
  de refazer a fatia já coletada (24-25/11 foram 22 h só em Rifles e as outras
  9 fatias nunca eram alcançadas). Estados antigos sem `retomar` são migrados
  usando o `total` da primeira fatia em `totais`. Ambos aparecem no `/api/health`.
  Desde 26/11 `fatias_puladas` também guarda o `total` conhecido da fatia e um
  trecho curto do body do 404 (`steam_api.ultimo_404_busca()`); sem isso, depois
  de um restart do worker, só a posição da falha sobrevivia e não dava para
  distinguir manutenção/WAF de 404 legítimo. **Desde 01/12 o `/api/health`
  público redige isso** (`catalogo._detalhe_404_publico`): devolve só
  `start`, `fatia`, `nome`, `tag`, `ts` e `total`, sem `url` nem `body`,
  para não expor a estratégia de coleta em detalhe. O estado interno segue
  com o body para depuração; o `backtest` continua público por decisão do
  usuário (a nota é explicável e auditável).
  **Teste de 26/11 (pedido do usuário): catálogo DESLIGADO por ~3 dias**
  (`LODOUT_CATALOGO=0` em `docker-compose.oracle.yml`). Diagnóstico: desde
  23/11 a busca deu 404 nas 10 fatias, inclusive em `start=0` (sinal de
  recusa da busca, não de posição errada), e só 3 das 20 últimas coletas
  fecharam sem pausa 429, mesmo depois de os extras caírem para 100; a rodada
  de 26/11 começou no mesmo minuto em que a coleta terminou por 429 (404 não
  aciona o disjuntor). Se a coleta voltar a fechar completa e sem pausa, o
  catálogo era o gasto que marcava o IP: religar mais devagar e com freio
  também para 404 em `start=0`. Se não voltar, o problema é o IP da VM
  (a mudança para a Ampere, `migrar-vm.yml`, troca o IP). Os extras não
  dependem do catálogo ligado (`itens_extras` lê o banco já guardado).
  Em 27/11 entraram no código (prontos para o worker quando ele reiniciar após
  o teste): freio após 3 fatias seguidas com 404 em `start=0` (`freio_404_start0`),
  backoff limitado (até 4×) para 404/página curta, detecção de página curta
  (`paginas_curta`, pausa após 3 seguidas) e contador de ordem instável
  (`ordem_instavel`), todos expostos em `/api/health` → `catalogo`.
  **A busca ignora `currency=7`: `sell_price` vem em centavos de DÓLAR.**
  O banco do catálogo guarda dólar; toda leitura (`precos`, `consultar`,
  `item`, filtro de preço) converte com `catalogo.cambio()`, medida pela
  mediana reais (coleta) ÷ dólar (catálogo) dos itens nos dois. Não leia
  a coluna `preco` direto como reais.
  **Estado medido em 01/12 (varredura segue DESLIGADA):** `itens_no_banco` =
  32.542; o Skinstrack atualiza o preço de **15.161 (47%)**
  (`manutencao-vm` -> `skinstrack-estado` -> `catalogo_itens`); os outros
  **17.381 (53%)** ficam com preço/anúncios de 23-27/11, e item lançado
  depois de 23/11 não entra (a última rodada completa foi 23/11; a de 26/11
  deu 404 nas 10 fatias e inseriu 0). **CSMarketAPI NÃO paga o catálogo
  inteiro:** 1 crédito/item/dia × 32.542 = ~32,5 mil créditos/DIA contra 20
  mil/MÊS do plano grátis. **Achado de apresentação (01/12):** com busca ou
  filtro (`usa_catalogo` no index), `catalogo.consultar` não filtra frescor
  e os macros `cartao_catalogo`/`linha_catalogo` (index.html) mostram
  **"Preço do dia"** para TODO item, sem usar `atualizado_em` -- item
  parado desde 27/11 aparece como preço do dia. O destino do catálogo
  (A: assumir o tamanho que a fonte cobre; B: reduzir aos ~15 mil com preço
  fresco; C: terceira fonte de metadados) foi apresentado ao usuário em
  01/12 e segue sem escolha. **Rótulo corrigido em 01/12:**
  `_cartao_do_catalogo` devolve `preco_rotulo` ("Preço do dia" só se
  `atualizado_em` < 36 h; senão "Preço atualizado {idade_txt}") e os macros
  mostram a idade também na lista (`.preco-catalogo-idade`) e no título do
  selo "sem nota ainda".
  **Itens novos entram pelo Skinstrack desde 01/12** (deploy com
  `[restart-worker]`): `catalogo.inserir_novos`, chamado em
  `fonte_skinstrack.atualizar_catalogo` com o mesmo dicionário de preços.
  Só entra o que o NOME classifica -- caixas/cápsulas pelo próprio nome
  (`categoria_do_item("Caixas e cápsulas", nome)`); o resto só se já constar
  em `scan_targets.SCAN_BY_CATEGORY`, passando pelo mapa
  `_CATEGORIA_DA_COLETA` (as 4 categorias de adesivo da coleta viram a aba
  única "Adesivos" do catálogo). Desconhecido fica de fora e é contado em
  `sem_categoria`, em vez de errar a aba; imagem e cor de raridade ficam
  para quando houver fonte de metadados. Isto NÃO decide o destino dos
  17.381 itens parados (A/B/C continua aberto): só impede o catálogo de
  congelar no tempo.
  **Validade de 30 dias na busca (escolha A, aprovada pelo usuário em
  01/12):** `_where(..., validade_dias=_VALIDADE_DIAS)` aplicado em
  `consultar` e `contar_por_categoria`. Item com `atualizado_em` mais velho
  que 30 dias SAI da busca (não é apagado) e volta sozinho quando a fonte
  cobrir de novo; `item()` e `parecidos` NÃO filtram, então a página do
  item continua abrindo com a data real do preço. O divisor da busca avisa
  a regra. **Efeito prático se nenhuma fonte nova aparecer: os 17.381
  parados desde 23-27/11 saem da busca entre 23 e 27/12.** Revisão da
  cobertura agendada para 18/12, antes do 1º corte, para confirmar ou
  adiar; o prazo pode ser mudado em `_VALIDADE_DIAS`.
  **Painel da idade dos preços (Wave 18, 05/12):** `/api/health` ->
  `catalogo` -> `cobertura_precos` (`catalogo.cobertura_precos`, só
  contagens, cache de 5 min): `por_idade`, `por_categoria`
  (frescos/parados e anúncios), parados por anúncios e por preço em reais,
  e `saem_da_busca` (quantos saem em cada dia). Medido no sitemap em
  05/12: 17.146 parados (16.330 com preço de 23/11; ~340 de 15 a 22/11, que
  saem da busca já entre 15 e 22/12), 10.279 deles adesivos.
  **CSGOTrader LIGADO no catálogo (aprovado pelo usuário em 05/12):**
  `lodout/fonte_csgotrader.py` baixa o arquivo público
  `prices.csgotrader.app/latest/steam.json` (extensão CSGOTrader, ~8 h de
  atualização, ~5,5 MB, ~49 mil itens, `last_24h/7d/30d/90d` em dólar), no
  máximo 1x a cada 20 h, e `catalogo.atualizar_parados` usa o `last_24h`
  (preço de VENDA, não o menor anúncio) só no item com preço de mais de 36 h
  ou que já veio daqui (`fonte_preco = 'csgotrader'`, coluna nova migrada em
  `conectar`). Nunca passa por cima do Skinstrack (`atualizar_precos` volta
  `fonte_preco` a NULL); salto > 4x contra o preço guardado é descartado e
  contado; os anúncios (`a_venda`) ficam os antigos. Liga com
  `LODOUT_CSGOTRADER=1` no worker (`docker-compose.oracle.yml`), chamado em
  `worker._catalogo_csgotrader` ao subir e a cada ciclo. Medido antes de
  ligar: 17.145 dos 17.146 parados pelo nome, 13.543 com `last_24h`, razão
  reais ÷ dólar 5,69 contra o menor anúncio (80% entre 5,38 e 6,04). O site
  diz a fonte (item do catálogo, título do selo, Método via `em_uso()`) e
  NÃO publica `Offer` com esse preço. Painel: `/api/health` -> `catalogo` ->
  `csgotrader` e `cobertura_precos` -> `por_fonte`. Nenhuma nota usa esse
  preço. O arquivo não tem termos publicados: o site cita a fonte.
- **Preço de venda de cada dia (27/12, ok do usuário; `lodout/vendas_dia.py`,
  `tests/test_vendas_dia.py`).** O arquivo que o CSGOTrader já nos dá 1x por
  dia vira 1 ponto por item com nota por dia (`last_24h`, dólar, 400 dias,
  `data/csgotrader/vendas_dia.sqlite3`), sem rede nova e FORA da nota: é para
  testar as notas parciais depois de 31/12 e 14/01. Sem quantidade vendida.
  Arquivo repetido (90% dos preços iguais ao dia anterior) não vira ponto. Preço
  que destoa mais de 30% (24 h x 7 dias, ou o nosso x a venda) aparece só no
  `/admin` ("Preços a conferir") e no `/admin/saude` -> `vendas_dia`.
- **Conta, tablet e inglês (31/12, pedido do usuário; seção "72." do `style.css`,
  `tests/test_diagnostico_tablet.py`).** Mudou o bloco de lojas do item? Confira de 641 a 1100 px, e não
  só 390 e 1280: a linha única por loja cobria o botão da vizinha no tablet. Regra de celular ou tablet
  nunca por `[data-label="..."]` em português (não vale em inglês): use a posição da célula. Favoritos
  acima de 640 px: lojas só com o símbolo e SEM o preço delas (pedido do usuário, 31/12), e o motivo do
  alerta só ao clicar nele (`data-so-clique` no `ajuda.js`: o mouse em cima não abre); sem "Exportar CSV" ali
  nem no Histórico (não recolocar); de 641 a 960 px, cada item em duas linhas.
- **Resumo do item num padrão só (31/12, pedido do usuário: "ajeitar essa parte toda").** Nota, preço,
  loja mais barata (ou caixa), risco e liquidez: rótulo em cima, valor de 24 px e uma linha de apoio
  (classes `res-*`, só ali). Risco e liquidez são blocos separados; o preço não é mais o maior número.
  "Mais barato fora da Steam" é o gatilho de afiliado (pedido do usuário): o bloco abre `/ir/<loja>`, em
  botão claro (o dourado é o do Mercado da Steam), com "24% abaixo" pequeno dentro.
  "Link de afiliado" saiu dali a pedido dele: fica no `title` e, à vista, em cada loja do bloco de lojas (não tire de lá).
- **Diagnóstico visual (31/12, ok do usuário; seção "71." do `style.css`).** Catálogo: a variação à
  vista é a de 7 dias (`var_7d`), com o período dito uma vez; a da última coleta fica só no Comparar,
  com o rótulo dela. A linha do histórico tem a cor do próprio desenho (`linha_direcao`). Coleta: verde
  completa, âmbar parcial, vermelho sem preços novos, em toda página (substitui o cinza de 24/12 e o
  âmbar de 11/12). Seta de abrir texto: só o chevron à direita.
- **Enxugamento de texto (31/12, pedido do usuário: "verdade curta na superfície, prova atrás
  de um toque, detalhe operacional no painel interno"; seção "70." do `style.css`,
  `tests/test_enxugamento.py`).** Vale sobre as descrições antigas deste arquivo. À vista, em
  uma linha: preço velho, nota parcial, link de afiliado e taxa da Steam. Aviso de coleta =
  "Coleta parcial hoje" + "Saiba mais", sem número à vista; ponto do rodapé âmbar em coleta não
  completa. Item: "Detalhes do preço" (como foi escolhido, menor e maior com datas) e "O que são
  estes números", fechados; saíram três perguntas que repetiam o alto. Explicação não se repete
  por linha (Ranking) nem por cartão (Caixas, Cápsulas). Idade ("há 3 h") onde a decisão é "está
  velho ou não" (`_idade_do_preco`); data só onde ela é o dado (histórico, changelog, lançamento). A conta inteira de cada coleta, por origem, fica no
  `/admin` ("Últimos ciclos do worker"): a soma das origens é o total buscado.
- **Estado único da coleta e Ranking sem mistura (31/12, pedido do usuário;
  `reserva.estado`, `scan_store.contas_do_ciclo`, `partials/_contas_coleta.html`,
  `tests/test_resiliencia_coleta.py`, `test_reserva_exibicao.py`).** Topo e tabela do
  /status, home e Ranking leem só `reserva.estado()`: "Tudo funcionando" e "Coleta
  completa" exigem `resultado_do_ciclo` = "ok" (90% com dado do dia da fonte principal;
  a regra não mudou). A conta de cada coleta (novos, completados, véspera, preço de antes,
  sem preço) é a exceção que ele pediu à regra de 30/12 de não dizer quantos itens há. A
  nova busca de faltantes não muda o estado: o aviso diz quantos voltaram. Na média do
  Ranking não entram as coletas da reserva inteira nem as da reserva por item (10% ou
  mais); as com menos entram e são declaradas, com a quantidade em
  `data/csmarket/completados.json` (400 dias, gravado pelo worker). `top_estavel`, desligado,
  ainda não faz isso. Item: "Na última leitura", nunca "Agora": a fonte só informa a hora do
  preço.
- **Top 20 pela nota média de 5 dias, DESLIGADO (28/12;
  `public_site/top_estavel.py`, `tests/test_top_estavel.py`).** Medido: ~54% do
  Top 20 troca por dia; pela média, ~28%, sem perda clara em 7 dias (amostra
  pequena). `LODOUT_TOP_ESTAVEL=1` no web E no worker, com `[restart-worker]`:
  muda só a ordem das 20 primeiras vagas (home, API, Comparar, Top 20 gravado).
  Só com o ok do usuário (31/12, junto com `nota_estavel`). No dia em que ligar,
  "O que mudou no Top 20" compara duas regras: avise no changelog.
- **Medição da nota dia a dia (27/12, ok do usuário; `public_site/medicao_nota.py`,
  `tests/test_medicao_nota.py`).** O para-frente junta todos os dias, e a alta ou
  queda geral do mercado entra na conta. `para_frente` -> "7"/"30" ->
  `dia_a_dia` mede cada dia sozinho: acerto médio, vantagem dos 20 de maior nota
  contra o item do meio do dia, as mesmas 20 vagas por regras simples (mais
  vendidos, mais baratos...) e a troca do Top 20. Só no `/admin` e no
  `/admin/saude` (`server._backtest_publico` tira do `/api/health`). Não muda
  nota, peso nem ordem. `janelas` = períodos independentes: com menos de ~6, não
  conclua nada. Conferir na VM: `manutencao-vm` -> `medicao-nota-teste` (só
  leitura). Roda no worker: publique com `[restart-worker]`.
- **A busca antiga do Mercado foi DESATIVADA pela Steam (lido em 27/12).**
  `/market/search/render` responde 404 desde a reforma do Mercado, no ar para
  todos em 23/11 (cs2.sh/guides/steam-community-market-api, 18/12; PR 106 do
  woctezuma/steam-market, 14/12). É a causa mais provável dos 404 de 23/11 (mesma data e
  mesmo endereço), e não recusa do nosso IP: `LODOUT_CATALOGO=1` não volta a funcionar com aquele endereço, nem
  em outra VM. O 429 desde 28/11 é outro problema. O contrato da Steam proíbe
  robôs: não migre para os endereços novos.
- **Ficha do item novo (27/12, ok do usuário; `lodout/fichas_itens.py`,
  `tests/test_fichas_itens.py`).** O item novo da lista de preços do dia ganha
  aba, raridade e imagem do ByMykel/CSGO-API (MIT, arquivos do jogo); antes
  ficava de fora (738 nomes/dia em 27/12). Liga com `LODOUT_FICHAS_ITENS=1` no
  worker, chamado em `fonte_skinstrack.atualizar_catalogo`; só baixa se houver
  nome sem ficha, lendo um objeto por vez. Conferido na VM (`manutencao-vm` ->
  `catalogo-sem-ficha`, só leitura): 26.577 itens do banco com aba e raridade
  100% iguais; 6 s, pico de 84-90 MB; 134 skins novas. Zeus (63), agentes,
  chaveiros, emblemas, músicas, broches e destaques (541) não têm aba: seguem
  fora. Não muda a conta da nota.
- **Coleta resistente (24/12, pedido do usuário; plano em
  `plans/pending/resiliencia-coleta.md`, `tests/test_resiliencia_coleta.py`).**
  (1) Volta antecipada: com `fonte_parada`, `worker._fonte_voltou` chama
  `fonte_csmarket.sondar_volta` a cada passo da rodada rápida (6 h, 5
  créditos); 3 de 5 frescas (itens líquidos do livro das últimas semanas)
  limpam a marca e a coleta completa roda na hora. (2)
  `worker.rodada_faltantes`: em coleta parcial, a cada 6 h busca de novo até
  60 itens `mantido_do_ciclo_anterior` (`preparar(..., com_freio=False)`:
  a falta deles não prova que a fonte parou), só com a sobra do mês
  (`precos_lojas.sobra_do_mes`), e troca só esses no scan; a
  conta da nota não muda. (3) `scan_store.resultado_do_ciclo`: "ok",
  "parcial" (menos de 90% dos alvos com dado da FONTE de menos de 20 h,
  `do_dia`: em 16/12 a coleta fechou "Sucesso" só com dado de 15/12), "reserva" ou "falha"; o /status só
  conta "ok" como sucesso, e `reserva.parcial()` liga o aviso na home e no
  Ranking. (4) **Reserva por item LIGADA em
  25/12 com o ok do usuário** (`LODOUT_RESERVA_POR_ITEM=1` no worker): completa só o item sem
  listagem fresca com o preço do dia do Skinstrack, a última contagem de
  encomendas do livro (até 72 h) e a média de vendas de 7 dias. Muda a nota
  desses itens; não cobre parada de mais de 3 dias (volta a reserva
  inteira). A página do item avisa (`fila_guardada_ts`). Foto
  com 10%+ de itens completados vai para a régua `reserva_por_item`. Medido em 24/12
  (`manutencao-vm` -> `simular-reserva-item`, só leitura, 265 itens): com a
  fila de 2 dias antes, 263 notas iguais, nenhuma a mais de 5 pontos e o
  mesmo Top 20; sem a fila (reserva de hoje), erro médio de 8,9 pontos.
  **Faltantes que não eram buscados (27/12, corrigido, ok do usuário):** (a)
  depois de uma coleta de reserva, o item mantido vinha com `fonte`
  "skinstrack" e virava `fora_da_fonte` (sem nova busca e com o aviso de
  "última coleta na Steam"); agora, se a fonte o trouxe nos últimos 7 dias
  (`fonte_csmarket.itens_cobertos`), ganha `fonte_atrasada`, é buscado de
  novo e o aviso é o comum. Segue fora do Top 20 e do histórico (outra
  régua). (b) `precos_lojas` gastava a sobra inteira logo após a coleta;
  agora deixa 180 consultas (`_PARA_FALTANTES`, 3 rodadas de 60).
  **Buraco de 24 a 36 h (26/12, corrigido):** o dado tinha 25 h; não contava
  como útil (24 h) nem era completado (o corte era 36 h), e a coleta caiu na
  reserva inteira. As duas contas usam agora `_UTIL_H`.
  **Dia parcial seguido de fonte parada (corrigido em 24/12):** 4 coletas
  fecharam com 0 itens porque as listagens de ontem contavam como
  utilizáveis (a reserva não entrava) e os 10 primeiros da fila, os
  faltantes de ontem, encerravam o ciclo. A reserva agora olha
  `fonte_csmarket.uteis_no_ciclo` (dado da fonte de menos de 24 h), e fonte
  externa só encerra cedo se o resto da lista também não tem dado
  (`scan_engine._fonte_tem_dado`).
  **Volta em menos de 20 h (28/12, corrigido).** A coleta antecipada pela volta
  da fonte pulou 275 de 288 itens: a regra das 20 h olhava a hora da consulta,
  e não a do dado. `_precisa_buscar`: no ciclo completo, dado parado
  (`_UTIL_H`) consultado há 3 h ou mais é buscado de novo.
  **`available: false` é atraso, não falta de anúncio (24/12, ok do
  usuário).** A API marca assim todo item que o mercado não atualiza há 6 h
  e manda o corpo completo; o código jogava isso fora (07, 22 e 24/12
  perderam a fila com dado de 7 a 24 h). Agora vale a hora do dado:
  `fonte_csmarket.tem_preco` (marcado com dado de menos de 6 h = sem anúncio
  de verdade) e `_UTIL_H` (24 h), a mesma régua dos dois freios, da reserva
  e de `pagina_e_overview`; `sondar_volta` segue pedindo 12 h. Nunca filtre
  por `disponivel` direto. Os freios testam primeiro a amostra de itens que
  a fonte costuma trazer (`_ordem_com_teste`), e não os que faltaram ontem.
  Parada longa (17-20/12, dado de mais de 36 h) segue indo para a reserva.
  Pricempire (plano grátis) testado em 24/12: só Buff163 e Skins, sem
  Mercado da Steam nem número de encomendas; não serve de reserva.
- **Troca de 9 itens da coleta (01/01, pedido do usuário; `scan_targets.A_FONTE_NAO_TRAZ` e `NO_LUGAR`,
  `worker._trocar_itens`, `tests/test_troca_de_itens.py`).** Medido (`manutencao-vm` -> `itens-que-faltam`, só
  leitura): 9 alvos não vieram nenhum dia desde 02/12 (3% da lista; não explicam a coleta parcial). São tentados no
  dia 15 e voltam sozinhos se vierem. No lugar, 30 skins de R$ 1 a R$ 5 com 200+ vendas em
  24 h, uma versão por skin e sem caixas (pedidos do usuário); com a fonte parada elas esperam, com a nota parcial de
  antes. Medido (`medir-baratos`): no mercado inteiro em dezembro, a skin de R$ 1 a 5 subiu 8% (mediana) e a de R$ 100
  a 500, 24%; dobrar foi raro em todas (1 a 3%). Em 1 ano a lista guardada é enviesada: não diga que a barata rende mais. Os 44 com menos de 3 vendas por dia: decisão do usuário, depois de 14/01.
- **Segunda fonte da reserva por item, LIGADA (29/12, com o ok do
  usuário; `lodout/fonte_steamdata.py`, `tests/test_fonte_steamdata.py`).** Steam
  Data API, plano grátis (20 consultas em lote por mês; docs e termos lidos em 29/12).
  Com `LODOUT_RESERVA_STEAMDATA=1` no worker, `completar_com_reserva` usa primeiro o
  preço e as vendas de 24 h dela, e depois a fonte do catálogo. Só consulta quando
  10% ou mais dos alvos estão sem dado fresco; teto de 15 por mês, contado antes de
  pedir. **Número de encomendas (30/12, pedido do usuário):** e o de anúncios
  vêm item a item (`_encomendas`, plano Dev para cima, ~3 min só em dia de parada); no
  grátis para no primeiro "sem cota" (~2 itens). Sem ele, vale a contagem mais nova,
  do nosso livro ou dela, até 72 h. Com ele, a parada de mais de 3 dias também mantém a
  fila: o preço é conferido contra a nossa última listagem (até 30 dias) e os anúncios
  velhos saem. Com os quatro dados de hoje, a página do item não mostra aviso. Guarda só os itens pedidos
  (os termos proíbem redistribuir a base). Muda a nota desses itens. Desligar: 1 por 0
  em `docker-compose.oracle.yml`, com `[restart-worker]`. Medido em 29/12 (244 itens):
  completa 213, contra 133 sem ela. De 17 a 20/12, com a nossa fonte parada, ela tinha
  dado novo todos os dias. Medir: `manutencao-vm` -> `simular-segunda-fonte` (só leitura,
  gasta 1 consulta). Painel: `/admin/saude` -> `cobertura` -> `segunda_fonte`.
- **Duas fontes principais (01/01, pedido do usuário: "resolver a coleta"; `fonte_steamdata.principal`,
  `LODOUT_STEAMDATA_PRINCIPAL=1`, `tests/test_fonte_steamdata.py`).** O item com os QUATRO dados do dia da Steam
  Data API (preço, anúncios, encomendas e vendas) conta como dado do dia: a coleta fecha "completa", a foto entra
  na média do Ranking e na régua normal, o livro diário o guarda (`origem: "segunda"`) e o Top 20 atualiza de 6 em
  6 horas mesmo com a outra parada (`rapida`, item a item). Substitui a regra de 31/12 ("só a fonte principal").
  Com contagem de encomendas guardada, segue reserva e "parcial". Sem plano para a contagem (o grátis só dá preço e
  vendas), tudo volta sozinho ao de antes. Teto: 15 lotes por mês no grátis, 60 com plano.
- **Coleta só com o que é grátis, sem conserto à mão (01/01, pedido do usuário: "de graça" e "de vez";
  `lodout/fonte_aberta.py`, `LODOUT_FONTE_ABERTA=1`, `fonte_csmarket.inteiros`, `tests/test_fonte_aberta.py`).** Não
  proponha plano pago de novo: ele recusou. A contagem de encomendas guardada vale 21 dias, e não mais 72 h: a nota só
  a usa num corte grosso (encomendas ÷ anúncios acima de 5 ou abaixo de 0,2), e trocar a do dia pela antiga muda o
  ponto em 0,5% dos casos com 3 dias, 1,2% com 14 e 2,2% com 21 (`manutencao-vm` -> `medir-contagem`). Quem renova:
  a fonte principal, a Steam Data API (enquanto houver cota) e a OpenSkin (grátis, sem chave; contagem igual à nossa,
  mas de 4 dias na metade dos itens: preço dela só com menos de 20 h). "Completa" agora = 90% com o preço do dia e todos
  os dados da nota; a página do item diz de quando é a contagem. Substitui "contagem guardada segue parcial". Cota
  grátis da Steam Data API: 20 lotes por mês, repartidos pelos dias (`_adiantada`). Simulado
  (`simular-sem-principal`, só leitura): principal parada, sem plano e contagem de 14 dias = 273 de 276 itens
  inteiros, 34 de 40 notas iguais. Limite: no dia sem lote, o catálogo só tem preço de 174 dos 276 (64%): parcial.
- **Último recurso grátis, LIGADO com o ok do usuário (01/01; `lodout/fonte_apiskins.py`, `worker._terceira_fonte`,
  `tests/test_fonte_apiskins.py`).** API Skins (100 consultas por 30 dias, sem cartão; termos lidos em 01/01): menor anúncio e
  maior encomenda só do item que ninguém trouxe no dia, e só se a coleta não fecharia completa. Sem quantidade: vem do que
  já guardamos. Se quase nada mudou de preço em 24 h, a resposta é descartada. Medição no `agente-da-coleta.md`. Ligar
  ou desligar: `LODOUT_RESERVA_APISKINS` no `docker-compose.oracle.yml`, com `[restart-worker]`.
- **Dado de 20 a 24 h cede ao do dia (01/01; `completar_com_reserva`, `tests/test_fonte_steamdata.py`).** "Do dia" é
  menos de 20 h, mas a segunda fonte só entrava acima de 24 h: 60 itens ficaram no meio e a coleta fechou parcial com o
  dado de hoje na mão. Agora o dado do dia e inteiro dela substitui o da faixa; o do catálogo, não. A falta que faz
  consultar a segunda é medida por `do_dia`, a régua da coleta completa.
- **Item sem anúncio sai da coleta sozinho (01/01, pedido do usuário: "se não tem no mercado, tem que parar de
  puxar"; `worker._sem_anuncio_ha_dias`, `tests/test_item_sem_anuncio.py`).** A fonte repete todo dia a última listagem
  de quem ficou sem anúncio (Karambit Fade: "1 anúncio" num dado de 22 dias). Sai quem tem, em toda fonte, dado de mais
  de 7 dias NA HORA DA CONSULTA (listagem que ninguém pediu de novo não prova nada), ou que nenhuma fonte trouxe e não
  está no catálogo. Domingo todos são tentados de novo e voltam sozinhos. Mais de 10% de uma vez = fonte parada:
  ninguém sai. Conferir: `manutencao-vm` -> `itens-que-faltam`.
- **Coleta que não fecha completa é refeita no mesmo dia (01/01; `worker._vale_refazer`,
  `fonte_csmarket.sondar_faltantes`, `tests/test_resiliencia_coleta.py`).** Medido (`manutencao-vm` ->
  `diagnostico-coleta`, só leitura): a fonte principal solta os dados em lotes, em horas soltas, e congela por dias. Em
  28/12 a coleta das 12h25 achou 13 itens do dia, 240 saíram das 15h às 19h e nada olhou de novo por 24 h; igual em 21 e
  26/12. Agora, a cada passo de 6 h, 5 dos itens que faltaram são testados; 3 com dado novo = coleta completa na hora,
  1 por dia e só com sobra do mês. Falha de rede da segunda fonte também repete a coleta. A nota e os 90% não mudam.
- **Reiniciar não zera a contagem do teste da fonte (01/01; `worker._ate_o_primeiro_passo`,
  `tests/test_resiliencia_coleta.py`).** As 6 h até a rodada do Top 20 e o teste da fonte contavam da subida do worker: em
  01/01 ele subiu 4 vezes depois de uma coleta parcial e o teste não aconteceu. Agora contam do último passo
  (`data/coleta_passo.json`, gravado antes de ele começar) ou da última coleta, com 5 min de folga ao subir.
- **Worker que trava ligado e histórico das tentativas (01/01, pedido do usuário; `public_site/prazo_worker.py`,
  `lodout/tentativas.py`, `tests/test_prazo_e_tentativas.py`).** O Docker só religa o processo que cai. Cada etapa da
  coleta tem prazo (60 min a coleta e a subida, 45 as rodadas; o normal é de 5 a 10): passou, o worker sai, sobe de novo
  e retoma do checkpoint; 3 religadas em 6 h é o teto. Etapa nova no worker entra em `_com_prazo`. Cada tentativa (fonte,
  hora, quantos itens, motivo da falha) fica em `data/coleta_tentativas.json`, porque o log some a cada reinício: só
  contagens, nunca endereço nem chave.
- **Cópia de segurança dos dados da coleta (01/01; `db_backup.fazer_backup_coleta_se_necessario`).** O livro de
  encomendas, o histórico do mercado e a venda de cada dia não tinham cópia, e nenhuma fonte os devolve. Agora entram na
  mesma rotina diária, 7 cópias de cada, na própria VM. Banco novo da coleta que não dá para baixar de novo entra em
  `_DA_COLETA`.
- **Nota mais estável, DESLIGADA (24/12; `lodout/nota_estavel.py`, plano
  em `plans/pending/resiliencia-coleta.md`, Etapa 5).** Medido: a nota usa um
  histórico de vendas de até 7+ dias de atraso (erro médio de ~13 pontos em
  15/12) e o spread de um instante só. `LODOUT_NOTA_ESTAVEL=1` (spread mediano
  de 3 dias, histórico completado pela listagem diária, tendência por médias)
  e `LODOUT_CSMARKET_HIST_DIAS=2` (histórico a cada 2 dias, só com a sobra do
  mês). Nenhum peso muda, mas as notas e o Top 20 mudam muito: só com o ok do
  usuário, depois da leitura de ~31/12. Fotos na régua `nota_estavel`.
- **Textos curtos (25/12, pedido do usuário: "os textos do site em geral
  estão muito extensos").** ~280 textos resumidos (~7.000 -> ~4.000
  palavras), PT e EN; onde este arquivo cita a redação antiga, vale a do
  site. Texto novo: uma ideia por frase, no máximo ~2 frases por bloco,
  detalhe no Método/Glossário. NÃO corte: "não é previsão", a comissão das
  lojas, o que é guardado (Privacidade), "a encomenda não vence no fim do
  dia" e o aviso de dado faltando. FAQ e Glossário: o JSON-LD repete o texto.
- **Variação do preço e faixa de desgaste (26/12, pedido do usuário: ver outros
  sites e aplicar; `public_site/variacao.py`, `partials/_variacao.html`,
  `tests/test_variacao.py`).** Visto em 26/12: TradingView (porcentagem dentro
  do botão de cada período), CoinMarketCap (minigráfico de 7 dias na linha),
  Pricempire e CSFloat (faixa de float), StockX. Item: variação de 7 dias junto
  do preço e em cada botão 7/30/90; Ranking: coluna "Preço em 7 dias" (some de
  641 a 1099 px; no celular fica ao lado da encomenda). Tudo sai de
  `_historico_do_item` (cache em memória, sem rede) e não entra na nota. Sem
  histórico que cubra o período, não há porcentagem (nunca 0%). A faixa vem de
  `tradeup_base.json` e, para faca e luva, de `tradeup_raros.json`; fases com
  faixas diferentes ou item fora da base: não aparece.
- **Filtros da home em painel lateral (26/12, pedido do usuário: ver outros
  sites e aplicar; `tests/test_filtros_painel.py`).** `.filtros-mais-corpo`
  vira `popover` nativo pelo `busca_topo.js` (à direita no computador, folha
  que sobe no celular); não abre sozinho com filtro aplicado (os chips já
  mostram). Liquidez, desgaste, raridade e versão são rádios com cara de
  botão (macro `opcoes`): mesmos nomes e valores na URL. No painel nada é
  enviado ao marcar, só em "Mostrar resultados"; o toque que fecha não abre o que
  está atrás. Sem JavaScript, ou sem popover, segue o bloco aberto na página.
  **Palavras (26/12, lidas em CS.MONEY, DashSkins, Tradeit e Skinport em
  português):** "Exterior", "Raridade", "Float" e "Limpar filtros" já eram as
  mesmas; trocadas "Desconto curto" -> "Abaixo da média", "Aplicar filtros" ->
  "Mostrar resultados" (Tradeit) e "Qualquer desgaste/raridade..." ->
  "Qualquer". Skinport está em português de Portugal: não serve de modelo. O
  motivo "Desconto curto em skin líquida" é reescrito só na exibição
  (`i18n._JARGAO`); `signals` e a nota não mudam.
- **Conteúdo e chances das caixas (26/12, pedido do usuário: comparar com outros
  sites; `public_site/caixa_conteudo.py`, `partials/_caixa_conteudo.html`,
  `tests/test_caixa_conteudo.py`).** Vistos em 26/12: CSROI, CS2Hype, CaseCalculator,
  SteamAnalyst, TradeUpSpy. Chances = comunicado oficial da operadora do jogo na
  China (csgo.com.cn/news/gamebroad/20170911/206155.shtml, lido em 26/12): 79,923 /
  15,985 / 3,197 / 0,639 / 0,256%, mesma raridade = chance igual, StatTrak™ 1 em
  10. Só caixas de armas (42): terminais e pacotes têm outra tabela no mesmo
  comunicado. NÃO publicamos "retorno médio de abrir" como os outros: a divisão
  por desgaste e o preço da chave em reais não têm fonte oficial. Preços do
  catálogo (até 30 dias), sem rede e fora da nota. `/caixas`
  perdeu o quadro de números (repetia as abas; `/capsulas` mantém o dela, protegido
  por teste); a variação de 7 dias só sai em
  caixas de armas e terminais (custo na VM). `/comparar` sem item mostra
  `_comparacoes_prontas`.
- **Folha aberta (26/12, pedido do usuário: "mais moderno e minimalista, uma
  mudança grande"; ele explicou que o site precisa se parecer com o mercado
  financeiro de skins; `tests/test_folha_aberta.py`).** Vistos em 26/12:
  Pricempire (lista em linhas), CSFloat (linha da raridade sob a imagem),
  Linear (botão sem moldura). É a última camada do `style.css` ("40. Folha
  aberta"), em CSS aninhado sob `html body:not(#_)...` para vencer as regras
  antigas; tokens `--fio`, `--toque` e `--toque-forte`. Sem caixa: separação
  por fio de 1 px; botão e aba ativa em fundo neutro; nota em número grande nas
  listas (o anel fica no item e nos cartões); preço do item é o maior número do
  resumo. Peça nova entra nessa camada. Até 999 px o pódio do Ranking some (os
  três já abrem a lista) e até 640 px também a coluna "No Top 20". Só visual:
  dado, nota, ordem e textos não mudam.
- **Leitura de cotação (26/12, "mais melhorias visuais inspecionando outros
  sites"; `tests/test_leitura_de_cotacao.py`).** Vistos em 26/12: CoinGecko e
  TradingView (gráfico alto com o último preço marcado no eixo; dados em
  linhas ao lado), Pricempire e CSGOSKINS.GG. Item: `.item-lateral` ao lado do
  gráfico = porquê, contas do preço e movimento do dia; o aviso de dado
  faltando segue logo abaixo da nota (11/12). Home: o destaque mostra preço
  grande e variação de 7 dias (`destaque_var_7d`, histórico guardado, uma
  leitura). Só visual.
- **Vitrine em cartão e botão com relevo (26/12, pedido do usuário: "eu gosto do
  csgoempire, compare"; `tests/test_vitrine_cartao.py`).** Visto no dia: o
  mercado do CSGOEmpire (cartão numa superfície só, selos fora da arte,
  variação em etiqueta, botão com degrau). Vale para a vitrine acima de 640 px
  e o "Veja também": `--cartao`, `--cartao-alto`, `--degrau`. Listas seguem em
  linha (folha aberta). "Comparar" aparece com mouse, foco ou marcado; sem
  mouse fica sempre à vista. NÃO se copia de lá: caixa grátis, sorteio, moeda
  própria, apostas ao vivo (o site é de análise, não de aposta).
  Mesma superfície em `/guias` (`server._amostra_do_guia`: até 3 itens da
  própria lista, sem repetir entre guias quando dá; só imagem), nas
  comparações prontas e na faixa `skins-coleta`; imagem sempre inteira
  (`--ampliar` por formato). `/caixas`: atalhos numa linha.
- **Página Mercado (26/12, pedido do usuário: "o que os outros sites usam e a
  gente está de fora"; `public_site/mercado.py`, `/mercado`,
  `tests/test_mercado.py`).** Vistos em 26/12: Pricempire, SteamAnalyst e
  Skinpock (visão geral, mapa por categoria, altas e quedas). Variação em 1, 7
  e 30 dias (30 só com 30 dias guardados), quanto subiu e caiu.
  **SEM gráfico (31/12, pedido do usuário: "eu não gosto de gráfico"; seção "75." do `style.css`): não
  recolocar.** No título, só a porcentagem, sem "Variação média em 7 dias" à vista (fica para leitor de tela); altas e
  quedas em evidência; as categorias só na aba "Por categoria" (`?categoria=`), que filtra as listas
  (`altas`/`quedas` dentro de cada categoria do resumo; resumo sem elas é refeito sozinho). Conta: média sem os 5% extremos de cada lado, os
  MESMOS itens nas duas pontas, a partir de R$ 10 e 10 anúncios; listas com
  50+ anúncios, teto por período e confirmação num 2º dia (regras publicadas
  pela SteamAnalyst, lidas no dia). NÃO publicamos "valor total do mercado"
  (ninguém sabe quantas unidades existem) nem "medo e ganância" (soa como
  previsão). Medido na VM (`manutencao-vm` -> `simular-mercado`, só leitura):
  6.941 itens, 7 s, 43 MB. Quem calcula é o site, 1x por dia de dado novo
  (`wsgi.vigiar_coleta` -> `mercado.atualizar`, grava
  `data/mercado/resumo.json`); a página só lê o resumo. Nada entra na nota. A
  linha "Mercado em 7 dias" da home some com dado de mais de 3 dias; não é o
  bloco de mudanças de nota que ele mandou tirar. No topo, o FAQ (e, de 881 a
  1099 px, o Status) sai do menu onde ele quebraria em duas linhas. `/status`:
  um aviso só ("Tudo funcionando"), sem "Sistema operacional". O rodapé não
  ganhou o link (a lista enxuta de 11/12 é decisão dele, protegida por teste):
  no celular entra-se pela home e por `/guias`.
- **Filtro de preço nas altas e quedas (01/01/2027, pedido do usuário; `mercado.FAIXAS`, `/mercado?preco=ate10|100`,
  seção "88." do `style.css`, `tests/test_mercado.py`).** As listas só mostravam item de R$ 10 para cima. Agora: "Até R$ 10"
  (de R$ 1 a 10), "Acima de R$ 10" (a de sempre, ao abrir) e "Acima de R$ 100", pelo preço de hoje; só na aba Geral. A
  porcentagem do mercado NÃO muda: os baratos entram só na lista deles. Home: link "Só as de até R$ 10". Não diga que
  barato rende mais (bullet da troca de 9 itens). Conferir: `manutencao-vm` -> `simular-mercado` (só leitura, 8 s).
- **Altas e quedas na abertura da home (NO AR desde 28/12, ideia do usuário: "a home ficou
  bem confusa com esse top20"; `partials/_home_movimento.html`,
  `tests/test_home_movimento.py`).** O Top 20 saía partido em dois grupos (skins
  a partir da posição 7). No lugar: variação do mercado em 7 dias, 5 que mais
  subiram e 5 que mais caíram (3 no celular), e a chamada para o Ranking. Mesmos
  números de `/mercado` (`server._mercado_na_home`, só leitura). Fica "não é
  previsão". Sem dado de até 3 dias, ou com menos de 3 itens de um lado, volta o
  Top 20. É mudança de PREÇO; as mudanças de NOTA seguem fora da home (21/11).
  2ª rodada (28/12): ferramentas como botões ao lado da promessa e a lista de
  novo com título e o atalho "Só skins" (filtro que já existia; a ordem não
  muda). O gráfico do mercado e a linha de preço de cada item foram mostrados e
  ele não gostou ("só com a %"): não recolocar na home.
  Tablet (641 a 1099 px): a skin em destaque fica ao lado do título (duas colunas).
- **Foco no mercado (28/12, pedido do usuário: "quem entra quer ver o que
  valorizou e desvalorizou"; o inventário e a calculadora "não são a parte mais
  importante").** Home: um botão só, "Entrar com Steam" (dourado; some com a conta
  aberta), no lugar de "Avaliar inventário" e da calculadora ("apenas um botão, o de
  login"); busca e filtros ficam sem botão no topo. "Avaliar" saiu do topo e da barra de
  baixo (no celular entrou Mercado, ícone `mercado`); as páginas seguem no rodapé
  e no FAQ. Substitui os pedidos de 11/12 e 22/12 sobre o destaque delas. FAQ e
  Status seguem fora do topo de 881 a 1099 px (com a conta aberta ele quebraria em
  duas linhas). Não há bloco "o que
  tende a subir": só depois das leituras de 31/12 e 14/01, com sinais que passarem
  no teste e com o ok dele.
- **Menos rolagem no celular (28/12, "mais melhorias visuais";
  `tests/test_faixas_celular.py`).** Seção "45." do `style.css` (quatro
  `:not(#_)`): até 640 px, atalhos, abas, ordenação e anos de Caixas e Cápsulas
  e os termos do Glossário correm de lado, com o fim esmaecido. A barra da
  lista da home é uma linha só: a legenda das cores vira três bolinhas (nunca
  "?" sozinho; o texto segue no HTML). Confira em 320, 360 e 390. Guias: 4
  colunas a partir de 1200 px. Itens "sem imagem" numa captura feita em
  sequência são o limite de acessos do `/icone/`, e não falta de dado.
- **Explicação na própria frase (25/12, pedido do usuário; o "?" ao lado
  ele achou feio; `partials/_ajuda.html`, `static/ajuda.js`,
  `tests/test_ajuda.py`).** Ranking, Comparar, Caixas, Cápsulas e item:
  `ajuda(id, frase, titulo, frases)` faz da frase um botão com
  setinha (26/12: o pontilhado ele achou genérico; pesquisa: CSFloat e
  CoinGecko usam "ⓘ", o guia Carbon da IBM usa o pontilhado) que abre um `popover` nativo (o painel do selo "Nota parcial");
  o JS só acrescenta o mouse em cima e a posição no computador. Explicação
  nova vai aí, não em `title` (não aparece no celular). NÃO se esconde: "não
  é previsão", comissão das lojas, alerta de alta, dado faltando e o aviso do
  trade-up. O id é único na página e o botão nunca fica dentro de link. Em
  Caixas, a frase é o preço; no celular, Empate e Ref. global só ficam na
  linha na ordem "Perto da ref. global". No celular o painel é uma folha que
  sobe de baixo (`@starting-style`); `ajuda-chip` dá fundo à frase. Item: a
  barra do preço usa `server._posicao_na_faixa` (mesmos pontos do gráfico,
  sem consulta nova) e as contas do preço ficam em `dl.item-contas`.
- **502 em envios (25/12).** O gunicorn fechava a conexão ociosa em 2 s e o
  Caddy a guarda por 2 min: um POST que pegava a conexão fechando voltava 502
  (GET ele refaz). `--keep-alive 130` no `docker-compose.oracle.yml`; mantenha
  maior que o `keepalive` do Caddy.
- **Imagens dos itens e o limite de acessos (24/12, print do usuário).** O
  limite de 120/min por IP da rota `/icone/` contava toda imagem: 3 páginas
  seguidas passavam dele e o 429 deixava a página sem imagem (reproduzido no
  ar). Agora só conta a imagem que ainda não está em disco
  (`icon_cache.guardado`); acima do limite o navegador vai direto à Steam, sem
  gravar nada aqui.
- **Encomenda pelo histórico (28/12, pedido do usuário, com vídeo: "tá
  parecendo que não compensa encomendar nenhum item"; `encomenda.sugestao`,
  `precos_recentes`, `explicacao`, `tests/test_encomenda.py`).** Substitui a
  regra de 17/11 e 24/12 (maior encomenda + R$ 0,01, "Não compensa hoje",
  filtro "Só com encomenda"). Valor = mediana de 30 dias (ou o preço de hoje,
  se estiver abaixo), menos a taxa, deixando 5% de sobra; a fila NÃO muda o
  valor. Menos de 10 dias com preço: não sugere. À vista: valor, Copiar e "X%
  abaixo do preço de hoje"; na frase: a conta, em quantos dias o preço chegou
  lá e quanto já oferecem. Segue valendo "precisa ser vantajoso" e "não é
  diária" (bullet abaixo). Medido (`manutencao-vm` -> `simular-encomenda`, só
  leitura): atendida em ~3 de 10 casos em 90 dias; depois disso o preço voltou
  ao que paga tudo em 83% das vezes nas caixas e 49% nas skins (perto do preço
  do dia: 47% e 63%). Não prometa que será atendida. Nada entra na nota.
- **Venda sugerida na conta (28/12, pedido do usuário: "quero que na aba conta
  ele me recomende um valor para que eu venda"; `encomenda.sugestao_venda`,
  `account._venda_sugerida`, `tests/test_venda_sugerida.py`).** Valor = mediana de
  30 dias, ou o preço de hoje se já estiver acima. Se não cobre o pago e a taxa,
  sobe até o empate só quando o item chegou a ele em 30 dias; senão fica no típico
  e diz a perda. Menos de 10 dias com preço: não sugere. A Steam vende primeiro o
  anúncio mais barato e tem teto de ~US$ 1.800 (FAQ 61F0-72B7-9A18-C70B, lida em
  28/12). Medido (`simular-encomenda`, bloco VENDA, período recente): com o preço
  abaixo do típico, anunciar pelo típico vendeu em 30 dias em ~50% das vezes; pelo
  maior preço do mês, ~20%; com o preço já no típico, 80 a 88%. Não prometa venda.
  Está no painel do item, na tabela e na planilha; muda junto com o valor pago.
  No mesmo dia, a encomenda sugerida foi para a lista de contas da página do item
  (antes só dentro do simulador) no lugar do "Empate na encomenda", e o Comparar
  perdeu o "Encomenda:" do empate (dois valores de encomenda confundiam).
- **Catálogo em aba própria (30/12, pedido do usuário: "é muita informação para a
  página principal"; `server.catalogo_page` e `index`, os dois em `_pagina_de_itens`,
  modelo `index.html` com `inicial`, seção "65." do `style.css`, `tests/test_catalogo_aba.py`).**
  A home só tem a abertura, altas e quedas (ou o Top 20, sem dado recente) e o caminho para o
  Ranking. Abas, filtros, busca, ordem e páginas ficam em `/catalogo`; **onde este arquivo diz
  "lista da home", "vitrine da home" ou `/?q=`, leia `/catalogo`**. Endereço antigo com esses
  parâmetros (`_PARAMS_DO_CATALOGO`) leva para lá. Na barra de baixo, Catálogo entrou no lugar
  do Status, que segue no rodapé. De 641 a 760 px o FAQ e o Status saem do topo.
  **Nota do destaque da home (30/12, pedido do usuário):** selo de metal (seção "68."), nunca o texto "nota 84 forte". Desde 31/12 ele tem 28 px e fica na linha do "Maior nota", como na Faceit e no Metacritic: não voltar para baixo do preço. O título
  "Mercado em 7 dias" saiu da vista (pedido do usuário; segue para leitor de tela): não recolocar.
  **A busca mora no Catálogo (30/12, pedido do usuário: "tirar do topo"; seção "67."):** barra larga no
  cabeçalho dele; os Filtros ficam só na barra da lista. Ctrl K segue abrindo a busca em toda página.
- **Alto do Catálogo em linhas únicas (31/12, pedido do usuário: "corrigir o espaçamento"; seção "79." do
  `style.css`, `tests/test_catalogo_aba.py`).** Estado da coleta e próxima atualização (`.catalogo-estado`),
  categorias e "Incluir itens sem nota" (`.catalogo-abas`), ordem, período e botões (`.barra-visao`): uma linha
  cada no computador, controles de 36 px. Peça nova ali entra numa dessas linhas, e não solta. Confira em 320 px
  com um favorito marcado (o número aperta a barra).
- **Mesma altura em toda página (31/12, "outra rodada de melhorias visuais"; seção "80." do `style.css`,
  `tests/test_altura_das_paginas.py`).** O título começava de 20 a 94 px abaixo do topo, conforme a página: agora
  são 40 px (28 no celular), e as páginas com o caminho de volta acima seguem entre si. Página
  nova: use `.cabecalho-pagina`, sem espaço próprio no alto. Lista do Catálogo: os botões do mouse ficam sobre a
  coluna "Caixa" (62% da linha), porque cobriam o nome; mudou a largura das colunas, mude ali.
- **Parte de baixo das páginas (31/12, "outra rodada de melhorias visuais"; seção "81." do `style.css`,
  `tests/test_parte_de_baixo.py`).** Nome na cor da raridade também nos guias, no Comparar, em "Skins com as maiores
  notas" e nos cartões da conta (listas da seção "77."). No celular, uma linha só por dado: nada de risco entre o item
  e o preço dele. Gaveta nova fora da página do item: dê `display: flex` ao título, senão aparece o triângulo do navegador.
- **Sem linha ao passar o mouse (31/12, pedido do usuário; seção "77." do `style.css`).** O texto
  muda de cor e não ganha sublinhado. O nome da skin fica SEMPRE na cor da raridade dela (`--nome-rar`,
  clareada: 5,2:1 ou mais) e, com o mouse, acende de leve (`--texto-mouse` e um halo só, a 35%, em
  `--nome-luz`; o brilho de duas camadas o usuário achou forte, 31/12); as três vêm da caixa do item, por `:has(.raridade-*)`. Sem raridade conhecida, nome claro e,
  com o mouse, branco. Lista nova com nome de skin: acrescente a caixa e o nome na seção 77. Em branco: "Ver ranking", links
  do rodapé. "Status" e "Saiba mais" em cinza e sem linha. Só link no meio de um texto corrido segue
  sublinhado. Ranking: medalha de 18 px (com 24 pesava mais que o número) e a nota é só o número; "forte",
  "neutra" e "fraca" ficam ali para leitor de tela. Nas outras listas a palavra continua à vista.
- **Topo alinhado como o do Better Stack (30/12, pedido do usuário; seção "66." do
  `style.css`, `tests/test_topo_alinhado.py`).** Medido no betterstack.com em 30/12: letra de
  13 px, logo de 13,65 px de altura, 32 px da logo ao menu, 28 px entre os itens. Aqui: logo de
  18 px (as hastes sobem mais; desde 31/12 com o metal mais claro, `luz` no gerador, e o menu em `--text-muted`,
  para a logo ser a parte mais clara do topo), menu colado nela e não mais no centro, botões da direita com
  32 px de altura e 8 px entre si, bordas na mesma linha do conteúdo. Substitui os 26 px da logo. Menu em 12 px
  e títulos das colunas do rodapé 1 px maiores que os links (31/12, pedidos do usuário).
- **"Veio de graça" na conta (30/12, pedido do usuário: item do drop semanal;
  `encomenda.sugestao_venda`, `tests/test_venda_sugerida.py`).** Custo 0 = de graça, sem
  campo novo; a venda sugerida é o preço de hoje, e não o típico, mesmo com histórico curto.
  Medido (`manutencao-vm` -> `simular-drop`, só leitura, último ano, preço abaixo do típico):
  pelo de hoje vendeu em 30 dias em 70% das vezes; pelo típico, em 12% (caixas) e 13% (skins).
  O inventário não diz o que veio do drop: quem marca é a pessoa. O lucro em reais inclui o
  item de graça; a porcentagem, só os comprados. **Dois casos (30/12, ok do usuário):**
  o que ainda cai no drop (`cases.cai_no_drop`, lista escrita à mão com a data: confira
  quando a Valve mudar o drop) mostra só o preço de hoje; o resto mostra também "Se preferir
  esperar", com o típico de 30 dias, se estiver acima do de hoje. `False` ali inclui o que
  não sabemos: não escreva "não cai mais". Fontes em
  `plans/pending/venda-item-de-drop.md`.
- **Acabamento de toque (01/01, pedido do usuário: "polir tudo"; seção "82." do `style.css`,
  `tests/test_acabamento_de_toque.py`).** Feito com a skill `make-interfaces-feel-better`. Nada de `transition: all`:
  diga as propriedades. Botão novo entra na lista que encolhe ao apertar (`scale`, e não `transform`). No celular, alvo
  de toque de 40 px. Botões de uma lista começam sempre na mesma coluna, qualquer que seja o preço.
- **Venda sugerida com dois valores (01/01, pedido do usuário: "é o mesmo valor do último preço, pô";
  `encomenda._para_esperar_mais`, `tests/test_venda_sugerida.py`).** Quando a sugestão é o próprio preço de hoje, ela
  diz "Para vender logo" e vem um segundo, 5% acima, em "Se preferir esperar". Medido (`manutencao-vm` ->
  `medir-venda`, só leitura): cerca de metade vendeu em 30 dias; caixa do drop semanal, só 1 em 4, e por isso ela só
  ganha o segundo valor 10% ou mais acima do típico. Na média, esperar não rendeu mais: não prometa.
- **Preço de outro dia e centavos na conta (30/12, print do usuário;
  `portfolio.recebe`, `account._preco_antigo`, `tests/test_portfolio.py`).** A conta usa a
  hora do preço do ITEM (`coletado_em`), e não a da coleta; preço de outro dia: o painel diz
  "Último preço", nunca "hoje" e NUNCA a data (a data chegou a ir ao `main` e o usuário
  reclamou: "o site tá cheio de data"). Lucro da conta e venda sugerida usam `portfolio.recebe`
  (cada taxa arredondada para baixo, mínimo de 1 centavo, fontes no código). A encomenda
  sugerida, a sobra na página do item e a calculadora ainda usam a conta aproximada
  (1 a 2 centavos de diferença): mudar ali espera o ok do usuário.
- **Encomenda sempre com a taxa (24/12, pedido do usuário: "precisa ser
  vantajoso essa revenda, levando em consideração as taxas da Steam
  sempre"; substitui a escolha de 17/11).** `encomenda.sugestao` só devolve
  valor quando `liquido(preço de hoje)` − (maior encomenda + R$ 0,01) > 0,
  com `sobra`/`sobra_pct`; `encomenda.sem_vantagem` dá o limite sem
  prejuízo quando a fila já passou dele (nunca os dois ao mesmo tempo).
  `liquido` = 15% com o mínimo da Steam de R$ 0,01 por taxa. Medido em
  24/12: a sugestão antiga dava prejuízo nos 20 itens do Top 20. Nota e
  ordem não usam nada disso; é conta com o preço de hoje, não previsão.
  Desde 25/12 (pedido do usuário) o Ranking e o Comparar dizem "Não compensa
  hoje" + "pague no máximo X. Já oferecem Y." (o "até X" sozinho parecia
  recomendação); o botão da Steam fica nos dois casos, "Copiar" só com sobra.
  **A encomenda NÃO é diária (24/12, aviso do usuário, conferido na ajuda
  oficial da Steam, 61F0-72B7-9A18-C70B):** fica aberta até ser atendida ou
  cancelada (pela pessoa ou pela Steam, ex.: falta de saldo); a Steam não
  informa prazo; o valor é o máximo pago; total aberto até 10x o saldo; entre
  as que servem para um anúncio vale a MAIS ANTIGA, não a maior. Não escreva
  "encomendas do dia", "na frente da fila" nem "as maiores primeiro".
  `pedidos` é estoque acumulado, e as vendas são fluxo do dia: comparar os dois
  só como descrição. `sugestao["rever_abaixo"]` (`venda_minima`) é o preço de
  venda abaixo do qual a encomenda aberta deixa de compensar.
- Itens a mais com nota (`public_site/itens_extras.py`, 2026-11-16; degrau 2 em
  2026-11-19; volta a 100 em 2026-11-25): os mais anunciados do catálogo (sem
  adesivos, a partir de R$ 1) somam-se aos alvos da coleta;
  `LODOUT_ITENS_EXTRAS` (padrão 200, máx. 400; em produção 100 desde 25/11:
  com 200, 4 dos últimos 5 ciclos ficaram incompletos e 3 tiveram pausas 429;
  com 350, metade das coletas parava por 429).
  Cada item custa ~50 s/dia que saem da volta do catálogo. Suba em degraus de +100 só
  com `/api/health` -> `ultimo_ciclo_worker.pausas_429` limpo por 2–3 dias;
  desde 26/11 o mesmo objeto traz `ciclo_completo`, `ciclo_sem_pausa` e
  `encerrou_por_429` (use `ciclo_completo and ciclo_sem_pausa`), e o health
  traz `top20_falhas_recentes`/`ultimas_rodadas_top` (12 rodadas) pra medir
  falha recorrente do Top 20 sem SSH. Pausas/flags também sobrevivem a
  restart no meio do ciclo: `scan_parcial.json` guarda o relatório e o worker
  soma os trechos ao retomar (`_mesclar_relatorios`). Acima de ~500 a volta
  do catálogo passa de 1,5 dia. O rodízio (histórico 1x/dia) foi medido e
  descartado: a nota muda demais com cópia velha.
- **Preços pelo Skinstrack de 30/11 a 01/12** (`lodout/fonte_skinstrack.py`;
  foi `LODOUT_FONTE_PRECOS=skinstrack` em `docker-compose.oracle.yml`,
  aprovado pelo usuário; **desde 01/12 a nota vem do CSMarketAPI, bullet
  seguinte, e o Skinstrack segue só no preço do catálogo inteiro**).
  Desde 28/11 a Steam responde 429 a TODA consulta do Mercado
  que sai de rede de servidor (VM, IP novo, Cloudflare); `api.steampowered.com`
  segue ok e o navegador de casa também. Não tente contornar com proxy
  público nem com a internet do usuário (ele joga; recusado). O plano grátis
  (`/v2/free/items`, chave no segredo SKINSTRACK_API_KEY -> worker como
  `LODOUT_SKINSTRACK_KEY`) dá 50 chamadas/mês: 1 por dia, ciclo de 24 h, sem
  rodada rápida do Top 20; `estado.json` conta as chamadas e para em 45.
  A chamada é em DÓLAR (a encomenda vem sempre em dólar) e a cotação foi
  medida uma vez contra a última coleta da Steam (5,58) e segue a PTAX do
  Banco Central; a encomenda tem fator próprio medido do mesmo jeito (~5%).
  Sem volume nem NÚMERO de encomendas: book, supply_demand e liquidity saem
  da nota (média caiu de 53,5 para 41,9; só 3 do Top 20 iguais; usuário viu
  e aprovou). Histórico = cópia guardada da Steam (até 27/11) + 1 ponto/dia
  (SQLite, abaixo) vezes `ajuste` = mediana/menor
  preço da última coleta. 106 itens (cápsulas de adesivo, algumas facas e
  luvas) não vêm: ficam com o preço da Steam por até 30 dias, `fora_da_fonte`,
  fora do Top 20 e do histórico da nota. A mesma chamada atualiza o preço
  (dólar) e os anúncios dos itens que o catálogo já tem
  (`catalogo.atualizar_precos`, 1x por download) e grava 1 ponto/dia do
  mercado INTEIRO em `data/skinstrack/historico.sqlite3` (~15.700 itens/dia,
  400 dias; JSON não caberia nos 512 MB do worker). Item sem cópia da Steam
  entra na coleta com 30 dias de pontos (`alvos_com_historico`, os mais
  anunciados do catálogo, até `LODOUT_SKINSTRACK_NOVOS`, padrão 200).
  Comparar/ver estado sem mexer no site:
  workflow `manutencao-vm` -> `skinstrack-comparar` / `skinstrack-estado`.
  Termos: pode usar em projeto que agrega valor; não revender dado cru nem
  montar API concorrente.
- **CSMarketAPI (`lodout/fonte_csmarket.py`), LIGADO desde 01/12** (aprovado
  pelo usuário em 01/12, após a comparação; `LODOUT_FONTE_PRECOS=csmarket` no
  worker em `docker-compose.oracle.yml`, deploy com `[restart-worker]`).
  Traz o que o Skinstrack não traz: NÚMERO de encomendas (`bid_volume` =
  `cBuyOrders`), vendas 24 h, cápsulas e histórico diário de vendas desde
  2013 (teste `teste-csmarketapi`, 30/11). Plano grátis: 20 mil
  créditos/mês, 1 por item por consulta (~10.500/mês para ~300 itens, reserva
  de 1.000); segredo CSMARKETAPI_KEY -> `LODOUT_CSMARKET_KEY`.
  A chave vai na URL: httpx fica em WARNING.
  Listagem renova a cada 20 h e histórico 1x/semana; câmbio = PTAX (a
  calibração pelo histórico de vendas deu 5,89 com a PTAX em 5,55 e deixava
  os preços ~7% altos, então ficou a PTAX). O Skinstrack segue só no preço
  do catálogo inteiro: com `fonte == "csmarket"` o worker chama
  `fonte_skinstrack.preparar()` + `atualizar_catalogo` antes do scan.
  **Comparação de 01/12 (`manutencao-vm` -> `csmarket-comparar`, run
  46672485530; a de 30/11, 46497976384, morreu no timeout SSH de 10 min e
  virou 35 min no commit c002e26):** 273/281 itens com dado; nota média
  53,6 (Steam 27/11: 54,4; Skinstrack: 44,4); encomendas com razão mediana
  1,00 sobre a Steam (volume 24 h 0,89x; oferta 1,05x); book em 251 itens,
  supply_demand 140, liquidity 23, spread 137 (Skinstrack: 0/0/0 e spread
  59); `order_book_approx=False` (na Steam era aproximado, de um só wear).
  **Ressalvas registradas, não resolvidas:** (a) o topo satura -- 4 itens
  com nota 100 e vários 95-97, quase todos base 50 + spread 25 + book 20;
  (b) o Top 20 fica concentrado (8 AK-47, sendo 4 o MESMO skin em 4
  desgastes; só 1 caixa; 4/20 em comum com a Steam de 27/11); (c) contra
  27/11 a mediana do desvio é 0, mas só 76/270 ficam a ±5 e 106/270 desviam
  >15 (3 dias de mercado entre as fotos); (d) 8 itens sem dado (6 facas e
  luvas ★, M4A4 Howl, EMS Katowice 2014 Challengers), mantidos do ciclo
  anterior com `fora_da_fonte` e fora do Top 20. **Não mexer em pesos por
  causa disso antes do teste para a frente de 17/12** (`/api/health` ->
  backtest -> para_frente), que mede justamente spread+book; se depois disso
  fizer sentido (teto de nota, dedup por skin), calibrar e confirmar com
  `score_backtest.split_itens()` e mostrar ao usuário antes.
  **Rodada rápida do Top 20 voltou em 01/12 (6 h):** `worker.rodada_top`
  chama `fonte_csmarket.preparar(nomes, renovar_h=5.0, com_historico=False,
  registrar_em="ultima_rodada_top")` e `run_full_scan(fonte="csmarket")`;
  `_dormir_com_rodadas_top` usa `_TOP_RAPIDO_HORAS_CSMARKET = 6.0` quando o
  CSMarketAPI está ligado (`TOP_RAPIDO_HORAS` continua mandando se
  definido). Custo ~20 créditos por rodada × 4/dia ≈ 2.400/mês, somados aos
  ~10.500 do ciclo diário (plano de 20 mil). O gasto da rodada fica em
  `ultima_rodada_top` no estado, SEM apagar o `ultimo_ciclo` do painel.
  **Painel de cobertura (01/12):** `/api/health` -> `cobertura` e o
  parágrafo no /status (`_cobertura_coleta`): alvos, itens com preço novo,
  mantidos, falhas, cobertura %, créditos do último ciclo e projeção de 30
  dias contra os 20 mil do plano, com aviso abaixo de 97% ou acima do
  plano.
  **Livro de ofertas diário (01/12, base do experimento de liquidez):**
  `preparar` grava `livro_diario.sqlite3` (tabela `livro(dia, nome, dados,
  ts)`, um registro por item por dia, idempotente -- a rodada rápida só
  enriquece). Sem ele só existia a listagem mais recente e o replay era
  impossível. `contexto_do_dia(dia)` devolve {ts, cambio, listagens} no
  formato de `preparar`, e `lodout/replay_liquidez.notas_do_dia(dia, nomes)`
  recalcula a nota pelo mesmo `scan_engine.scan_item(fonte="csmarket")`,
  sem rede. Detalhe: `busca_ts` é a hora em que a API forneceu o dado, não
  a da gravação.
  **Avaliador do experimento (01/12):** `replay_liquidez.avaliar`
  (Spearman nota × retorno a 30 dias, geral e por skins/containers, e a
  mediana do retorno do Top 20) e `avaliar_variantes(dias, nomes,
  split_seed=...)` (V0..V4, com split por item calibração/confirmação).
  O gancho `signals._REGUA_LIQUIDEZ` (None por padrão) só é usado pelo
  replay para testar as réguas V1-V4: produção inalterada, e `notas_do_dia`
  restaura a régua ao sair (teste cobre isso).
  **Diagnóstico das 14 falhas (02/12, workflow teste-csmarketapi, run
  46922045163):** 13 itens com `404 {"detail": "No listings found"}` (a API
  não tem o item na base) e 2 com `available: false` (★ Karambit Fade e ★
  Moto Gloves Spearmint: o item EXISTE na API, mas está sem anúncio ativo
  agora). Não é bug nosso nem erro de nome: o `market_hash_name` precisa do
  ★ (sem ele, Karambit também dá 404). As cápsulas Singapore 2026 ainda não
  estão na base do CSMarketAPI, mas chegam ao catálogo pelo Skinstrack. A
  página do item já avisa "A fonte de preços atual não traz este item;
  valores da última coleta na Steam" (item.html:124), então nenhuma mensagem
  nova é necessária.
  **Reserva quando a fonte para (08/12, escolha do usuário):** em 07/12 às
  05:30 UTC o CSMarketAPI parou de atualizar; seguia respondendo 200 (e
  cobrando), mas com `available: false` em TODO item (até Glove Case com 21
  mil anúncios), e os ciclos fechavam com 0 itens ("Steam fora do ar?") --
  o site passou de 29 h sem preço novo. Agora, se menos de
  `fonte_csmarket.RESERVA_FRACAO_MIN` (50%) dos alvos tem preço utilizável,
  o ciclo roda pelo Skinstrack (`fonte="skinstrack"`, sem fila de
  encomendas, como em 30/11), registra `reserva: true` no ciclo e grava a
  hora da foto em `data/csmarket/reserva.json`; o para-frente põe essas
  fotos na régua `reserva_sem_livro` (pública: `dias_sem_fila`), fora da
  `csmarket_livro_completo`. Sem Skinstrack fresco, o ciclo não roda (como
  antes). Diagnóstico sem SSH: workflow `teste-csmarketapi` modo `csmarket`
  (~5 créditos) mostra `available` e `timestamp` crus.
  **O que quem visita vê na reserva (11/12, pedido do usuário):**
  `public_site/reserva.py` responde `ativa()` (último ciclo com
  `reserva: true`, cache de 60 s), `foi_reserva(ts)` e `mesma_regua(a, b)`
  (horas de `reserva.json`, folga de 15 min). Com a reserva ativa, a home e
  o Ranking mostram `partials/_aviso_reserva.html` (sem nome de fonte). Foto
  da reserva contra foto normal não compara nota: o "O que mudou no Top 20"
  esconde a nota de antes e explica (`reserva_na_comparacao`), as novidades
  dos favoritos guardam `r`/`an` por item e ignoram nota e alerta de nota
  entre réguas, o resumo da semana não usa a nota de 7 dias de outra régua,
  e `alertas_favoritos.verificar_e_enviar(..., reserva=True)` não avalia o
  alerta de nota e mantém o estado dele (senão reavisava na volta da fila).
  **Sondagem antes de gastar (08/12, ok do usuário):** em 07/12 o ciclo
  pagou ~600 créditos em dado parado. Agora as `_SONDA_N` (5) primeiras
  listagens pagas de `preparar` (ciclo e rodada do Top 20) são o teste: se
  nenhuma vier com preço e `timestamp` da fonte de menos de
  `_SONDA_FRESCO_H` (12 h, `listagem_fresca`), o resto não é consultado, o
  estado ganha `fonte_parada` {desde, detectado_em, ultima_sonda} e o
  `ultimo_ciclo` leva `fonte_parada: true`; uma sonda fresca limpa a marca.
  Custo de um ciclo com a fonte parada: 5 créditos. **2º freio (22/12):** a
  fonte pode parar só em parte (22/12: 35 de 287 listagens com preço, 252
  `available: false`; 1 das 5 sondas fresca e o ciclo pagava ~518 créditos
  para cair na reserva, em 17-20/12 e 22/12). Depois de `_CORTE_N` (30)
  listagens pagas, se menos de `RESERVA_FRACAO_MIN` vier fresca, o resto não
  é consultado e `fonte_parada` ganha `parcial` {frescas, consultadas}.
  Diagnóstico só de leitura: `manutencao-vm` -> `csmarket-disponivel`. A rodada rápida do Top
  20 (sem reserva) não consulta nada enquanto houver `fonte_parada`. Aparece no `/admin`
  ("Fonte principal parada") e em `cobertura.fonte_parada`. Os preços da
  DMarket (mesma API, `precos_lojas`) também param: nada de consulta com
  `fonte_parada`, e a loja para sozinha após 5 respostas sem preço fresco.
  **1ª coleta real (01/12 18:43 UTC, 4,6 min, 0 pausas 429):** 274 com dado
  novo + 8 mantidos = 282 no ar; 14 falhas (as 8 previstas + 6 novas: as 3
  cápsulas Singapore 2026, EMS Katowice 2014 Legends, ★ Hand Wraps Cobalt
  Skull e MAC-10 Neon Rider BS -- as Singapore são itens novos que a fonte
  ainda não cobre). Top 20 ao vivo: média 93,5, 4 itens em 100, 11 com 95+,
  8 AK-47 (4 o mesmo skin Elite Build), 3 M4A1-S, 1 caixa. **O problema não
  é o teto**: só 3 itens têm `nota_soma` > 100 (107/105/105); é spread+book
  (+45) disparando para quase todos. Exemplo didático: Desert Eagle Blaze
  FN (R$ 3.332) com **1 venda em 24 h** e **1.399 encomendas** a R$ 3.329
  (spread de R$ 3,45) recebe +45 de liquidez -- a fila diz "muito
  procurada", a venda diz o contrário. **Dedup por skin (apresentação, não
  muda a nota) simulado com o dado ao vivo:** sairiam 4 variantes repetidas
  e entrariam ★ M9 Bayonet Doppler (85), Prisma Case (85), MP7 Neon Ply
  (82) e AK-47 Safari Mesh (80); média 93,5 -> 91,0. **Dedup APLICADO em
  01/12** (`_candidatos_filtrados(..., dedup_skin=True)` + `_skin_base`:
  tira StatTrak/Souvenir/★ e o desgaste), só no ranking por nota da home e
  em `/api/recommendations`; busca, `exterior`, `versao` e `ordenar=preco`
  seguem mostrando todas as variantes, e o sitemap/RSS não mudam. O peso de
  spread+book continua intocado até a leitura do para-frente.
  `/api/recommendations` devolve só o Top
  20 (`_LIMIT_CANDIDATOS`); a lista (`/?ver=lista`) traz
  `data-nome`/`data-nota` por linha, útil para simulações assim.
- Cache de variantes SSR (2026-11-19, Pilar 1): cada página de listagem traz o
  SSR de até 10 variantes irmãs do mesmo skin (wears x Normal/StatTrak/Souvenir).
  O worker semeia `_PAGE_CACHE` em `steam_api` (TTL 2 h, limpo no início de cada
  ciclo); variantes irmãs do mesmo skin no ciclo são avaliadas diretamente do
  cache sem consultas HTTP adicionais à Steam e sem risco de 429.
- Modo 1 requisição por item (`worker._fonte_do_ciclo`, `LODOUT_SCAN_FONTE=pagina`):
  em 27/11 o critério foi atualizado para validar diretamente `nota_com_pagina`
  (`itens >= 50`, `mais_de_5_pontos == 0`, `diferenca_media <= 0.5`) enquanto a
  mediana estiver fora da nota (`signals._MEDIANA_PESO == 0`), mantendo a trava
  de mediana caso o peso volte. Pronto no código para testar/ativar depois do
  teste de 3 dias do catálogo (sem reiniciar o worker antes disso).

### Evidência histórica do modelo

- O backtest de 2026-07-28 encontrou reversão à média em skins em todos os
  horizontes medidos. A inversão de momentum e multi-período melhorou o
  ranking de skins, mas piorou caixas a 365 dias; por isso a reversão não
  é aplicada a containers.
- O preço absoluto foi um sinal forte a 365 dias (IC −0,2635 no geral,
  −0,3036 em caixas e −0,0415 em skins). O ajuste de nível de preço fica
  restrito a containers porque os testes em skins não justificaram ativá-lo.
- No estudo de coortes, caixas recém-aposentadas tiveram retorno histórico
  maior que caixas ativas, mas a amostra era pequena e o efeito decaiu com o
  tempo. Sem data registrada, usar o status atual numa amostra histórica é
  lookahead; `case_status(..., as_of=...)` corrige apenas caixas com data.
- O contexto de topo deve evitar pontos horários isolados: uma compra atípica
  pode distorcer o máximo. Sinais descrevem essas medições passadas; não
  constituem previsão ou promessa de retorno.
- Os experimentos acima (e os de `signals.py`: vintage bonus V1-V6, pump
  risk V1-V3B etc.) foram calibrados e validados na MESMA amostra --
  achado de auditoria (backtesting-frameworks, 2026-11-05): risco de
  overfitting por tentativa repetida. Ao calibrar um fator NOVO, use
  `score_backtest.split_itens()` pra separar calibração de confirmação
  por item antes de decidir -- ver o docstring da função pra disciplina
  de uso (resultado de confirmação é o que se reporta, não se ajusta
  o fator depois de ver esse número).
- Backtest diário (2026-11-17): a nota quase não ordena o resultado
  (Spearman ~0,03), e a faixa 85-100 teve a pior mediana a 365 dias. O
  backtest só replaya os fatores de preço (sem livro de ofertas, que dá
  os +25/+20 de liquidez da nota ao vivo). `/api/health` -> `backtest`
  -> `horizontes` -> `fatores` traz cada fator "com x sem", em skins e
  caixas, com split por item (`backtest_diario._FATORES_SEED`): tire
  hipóteses da calibração, reporte a confirmação, e mostre ao usuário
  antes de mudar qualquer peso.
- Mudança de pesos de 2026-11-22 (com o ok do usuário, a partir do
  backtest diário, confirmação a 1 ano): o fator "mediana" ("Preço X%
  abaixo/acima do típico", até ±35) saiu da nota (`signals._MEDIANA_PESO
  = 0.0`) porque errou o sentido em skins e caixas; "multi_period"
  ("Subindo/Caindo em todos os períodos") ficou só em caixas e cápsulas
  (`_MULTI_PERIOD_EM_SKINS = False`). Os fatores do livro de ofertas
  (spread +25, book +20), que mais pesam no Top 20, não têm histórico:
  o teste "para a frente" (`backtest_diario.teste_para_frente`, em
  `/api/health` -> backtest -> para_frente) compara a nota que o site
  mostrou (notas_historico) com o preço 30 dias depois; primeiro
  resultado por volta de 17/12. Notas antes e depois de 22/11 usam
  réguas diferentes.
- **Pesos de 15/12 MANTIDOS E CONGELADOS (decisão do usuário, 18/12).**
  A sessão de 15/12 recalibrou `signals.enhanced_score` (commits 9a4effd4
  e 637392fc): spread tight +25 -> +14 e wide -15 -> -12; book
  buyer_dominant +20 -> +10 e seller_dominant -15 -> -10; tendência em
  skins +15 -> +8 e -10 -> -8 (caixas seguem +15/-10); "Perto do maior
  preço recente e subindo (+5)" só em caixas; fatores novos
  `liquidity_depth` (+4/-6/-10) e `desconto_curto` (+5). Isso entrou NO AR
  sem aprovação, por atualização manual da pasta da VM fora do Actions
  (mudou ~1.512 de 2.070 notas, medido pelo "Por quê" público em 18/12).
  O usuário decidiu mantê-los como estão: **sem reverter e sem recalibrar
  nada até as leituras do para-frente da régua da fila completa (~31/12)
  e da régua de 15/12 (~14/01)**. Os testes que esperavam os pesos antigos
  (`test_replay_liquidez`, `test_pacote_d`) foram atualizados para esses
  valores em 18/12. **Nunca atualize a pasta da VM à mão**: publique só
  pelo caminho normal (testes -> deploy).
  1ª leitura do para-frente a 30 dias (18/12, notas de 17-18/11, régua da
  Steam): 488 pares / 245 itens, Spearman -0,066 (confirmação -0,034),
  skins -0,060, caixas -0,097; mediana -10,8% (mercado inteiro caiu); a
  faixa 85-100 caiu 13,5% contra 9,9% da 0-49. Dentro do ruído: não
  sustenta nem derruba peso nenhum.
- **Alerta de alta: "perto do maior preço" só com 30+ dias (ajuste B,
  12/12, ok do usuário):** `signals.pump_risk` só conta o sinal de
  `relative_to_ath` (at_ath = 2 sinais, near_ath = 1) quando a série tem
  `PUMP_ATH_MIN_DIAS` (30) dias UTC distintos (`_dias_de_historico`; série
  sem hora conta os pontos). Diagnóstico de 12/12 (`manutencao-vm` ->
  `diagnostico-risco`): 1.329 de 2.082 itens escondidos, 1.323 só pelo
  maior preço, 1.320 da expansão com 10-29 dias. Rally e volume não
  mudaram; itens de histórico longo seguem com a regra validada. Roda no
  worker (scan): mudança aqui só vale com `[restart-worker]`.
- **"Maior preço recente" pela série diária (08/12, ok do usuário):** o
  fator drawdown pegava como topo dos 90 dias um ponto HORÁRIO com 1-3
  compras (Desert Eagle Heat Treated FT: R$ 77,63 num item de ~R$ 10,
  "92% abaixo"). `signals._DRAWDOWN_DIARIO` usa a série diária ponderada
  por volume, como o rel_ath. Medido ao vivo: 24 de 282 itens mudam 5
  pontos (1 do Top 20). As caixas seguem "fundas" porque a queda delas é
  real (Fracture Case R$ 4,20 -> 1,74 de agosto a novembro, ~25 mil
  vendas/dia, confirmada pelas vendas diárias em dólar).
- **Teste para a frente corrigido (Wave 17, 05/12):** ele lia o preço 30
  dias depois só das cópias da Steam, que pararam em ~27/11 (com fonte
  externa o scan não as renova) -- em 17/12 sairia com 0 pares. Agora o
  retorno vem de `fonte_csmarket.series_diarias` (mediana diária de vendas
  em DÓLAR; o livro do dia completa os dias que a venda ainda não tem),
  base e alvo da mesma série, então o câmbio fica de fora; sem série, usa
  a cópia da Steam. Cada ponto leva a hora do FIM do dia UTC: a nota nunca
  usa o preço do próprio dia como base. O resultado (`/api/health` ->
  backtest -> para_frente -> "30") traz `todos`, `por_tipo`, `top20` (o
  Top 20 gravado no `rankings.json` do dia; sem ele, as 20 maiores notas
  da foto do dia), `por_regua` (`steam_pesos_antigos` até 21/11,
  `steam_pesos_novos` 22-29/11, `skinstrack_sem_livro` 30/11,
  `csmarket_livro_completo` desde 01/12) e `split` (calibração x
  confirmação por item, semente `_FATORES_SEED`). **Leitura de 17/12 =
  notas de 17/11, régua da Steam; a régua do CSMarketAPI (livro completo,
  o assunto de `plans/experimento-liquidez-fila.md`) só tem resultado a
  30 dias a partir de ~31/12.** O backtest roda no worker: mudança aqui
  só vale com `[restart-worker]`.

## Interface pública

- **Bastidores da coleta fora do público (05/12, pedido do usuário: "as
  outras empresas vão querer fazer o que entregamos").** O `/api/health`
  público só traz `ok`, `api_version` (2), `scan`, `no_ar_desde`,
  `intervalo_horas_configurado` (lido por `scripts/check_site_health.py`) e
  o `backtest` (público por decisão anterior dele), com as réguas sem o
  nome da fonte (`server._REGUA_PUBLICA`). Tudo o que antes estava ali
  (`ultimo_ciclo_worker`, `cobertura`, `catalogo`, rodadas do Top 20,
  `backups`, `visitas_total`) está em `/admin/saude` (sessão de admin) e em
  `python -m lodout.public_site.saude` (workflow `manutencao-vm` -> `saude`):
  **onde este arquivo diz "/api/health -> X", leia esses dois.** O `/status`
  não diz mais a fonte dos preços, os créditos do plano, o bloqueio da Steam,
  o ritmo da coleta nem o das rodadas do Top 20 (isto substitui a
  confirmação de 22/11 sobre o ritmo); ficam a hora da última e da próxima
  coleta, a hora do Top 20, a tira de sucesso, a tabela (sem duração) e as
  listas de itens sem preço e em espera. **06/12 (pedido do usuário, "retirar
  essas informações"):** saíram também a frase da próxima coleta, o "X de Y
  coletas com sucesso", o "N de M itens com preço novo" e a lista de itens
  sem preço novo e a de itens em espera; ficam só a tira (o resumo vai no
  `aria-label`) e a tabela. O gráfico de visitas por dia foi para o `/admin`. Cobertura e créditos aparecem no
  `/admin` ("Bastidores da coleta"). Desde 05/12 (mesmo pedido) o Método
  também não cita mais as fontes (a seção "De onde vêm os preços agora"
  saiu), a página do item não diz o nome da fonte do preço e o changelog
  público não nomeia CSMarketAPI/Skinstrack/CSGOTrader nem créditos.
  **O repositório é PRIVADO desde 06/12** (o usuário trocou em Settings;
  o proxy da sessão não deixa mudar configurações do repositório). O deploy
  de conferência passou na mesma hora: a VM busca o código pela chave de
  deploy (`~/.ssh/lodout_deploy`, workflow `manutencao-vm` ->
  `chave-deploy`). O Actions passa a ter 2.000 min/mês: vale a regra 9.

- Preserve o tema existente e o vocabulário em português para usuários
  iniciantes. Explique termos e estados em vez de exibir códigos internos.
- Mantenha navegação por teclado, foco visível, rótulos acessíveis e layouts
  utilizáveis em celular e desktop.
- O CSP não permite estilos inline. Prefira classes e regras em `style.css`.
- As telas que exibem preços carregam primeiro os valores já guardados; não
  faça fetch automático ao abrir a página.
- Não há conexão SSE (a anotação antiga estava errada). O único sinal
  periódico é o `static/online.js` do rodapé ("N pessoas no site agora",
  2026-11-17): 1 POST por minuto por aba visível a `/api/online`, com um
  código aleatório do sessionStorage, sem cookie; `online.py` guarda só
  código e hora por 10 min. Não use esse código para rastrear ninguém.
- Pessoas únicas por mês (08/12, pedido do usuário para a candidatura de
  afiliado do CSFloat: "2.000 usuários ativos por mês", visualizações não
  contam; `tests/test_pessoas_unicas.py`): `visits.registrar_unico`, chamado
  no `after_request` de toda página HTML 200 fora do `/admin`, grava
  HMAC(sal do mês, IP + navegador) por dia; o sal é aleatório, vive no banco
  só durante o mês e, na virada, sal e códigos são apagados e ficam só
  `unicos_dia`/`unicos_mes`. Sem cookie e sem IP guardado; robôs
  (`visits.eh_robo`) ficam fora. Aparece só no `/admin` ("Pessoas únicas") e
  a Privacidade explica. O contador antigo (`visits.registrar`, 21 mil em
  08/12) soma cada abertura da home: é visualização, não pessoa.
- **Pessoas de verdade, com cookie (28/12, pedido do usuário: "com cookie, o
  contador deve aparecer apenas para o admin"; `tests/test_contagem_pessoas.py`).**
  `unicos_*` (bullet acima) é inflado por robô que se passa por navegador:
  27/12 deu 8.665 "pessoas" com 1.814 aberturas da home, e 96% dos códigos de
  dezembro apareceram num dia só. Não use como número de usuários (nem na
  candidatura ao CSFloat). `static/contagem.js` + `POST /api/visita` só contam
  quem ficou 10 s com a página à vista e rolou, tocou, clicou ou teclou; o
  cookie `lodout_visita` (código aleatório + dia da 1ª visita, httponly, 13
  meses sem renovar) reconhece quem volta. O banco guarda HMAC(sal do mês),
  apagado na virada. Fonte lida em 28/12: guia de cookies da ANPD (legítimo
  interesse para medição de audiência, com aviso, prazo e recusa) e ficha 16
  da CNIL. NÃO ligue o código à conta, não o use para mais nada e não tire o
  aviso nem a recusa. O número nunca sai do `/admin`; quem está logado no
  admin não conta.
- **Bloco de lojas e Key-Drop (29/12, ok do usuário; `partials/_onde_comprar.html`,
  seção "47." do `style.css`, `tests/test_precos_lojas.py`, `test_afiliados.py`).**
  À vista em cada loja: "N% abaixo/acima da Steam" (nunca só "−N%"), "visto há N h"
  e "link de afiliado". A Key-Drop (abertura de caixas, jogo de azar) saiu de
  `afiliados.PARCEIROS`; site assim não volta. O nome dela segue só nos arquivos
  de publicação (variável sem efeito).
- **Skins.com parceira (29/12, pedido do usuário; `afiliados.PARCEIROS`,
  `.conta-insp-loja`, `tests/test_afiliados.py`).** O painel dela paga só pela
  venda na hora e não mostra a porcentagem; é loja, sem abertura de caixa. O link
  (`/r/lodout`) abre a página inicial: por isso "Abrir a loja", sem preço e fora dos
  atalhos por item (`com_busca_por_item`). Aparece no bloco de lojas e no painel da
  conta, sempre com "costuma pagar menos do que anunciar". A Transparência deixou de
  exigir "regras públicas" e diz de onde vem essa comissão. Código no
  `docker-compose.public-site.yml` (é público).
- **O preço do cartão abre as lojas (29/12, ideia do usuário no plano;
  `partials/_lojas_no_preco.html`, `server._lojas_por_item`, seção "48." do
  `style.css`, `tests/test_lojas_no_preco.py`).** Na home (vitrine e lista), o
  preço é o botão, com o painel e o `ajuda.js` das explicações: mouse, toque ou
  Enter. Nenhum selo de desconto volta ao cartão (home enxuta, 14/12). A Steam
  entra na lista por preço, com a idade dela; ordem sempre pelo menor preço, nunca
  por comissão. Uma leitura do banco por página, sem rede. Sem preço de loja de
  até 36 h, ou sem anúncio na Steam, o preço fica como antes.
- **Versões da nota no Método (29/12, plano do usuário; `public_site/versoes_nota.py`,
  `/metodo#versoes`, `tests/test_versoes_nota.py`).** Mudou a conta da nota? Versão
  nova no início de `VERSOES`, com a data no ar, e a antiga fica: um teste guarda a
  marca da conta e falha sem isso. A 1ª versão registrada é a de 15/12. O texto "A
  nota já foi provada?" só muda com o ok do usuário, e nunca diz que a nota funciona;
  a data de 14/01 precisa ser trocada depois da leitura.
- **Compartilhar no WhatsApp (29/12, plano do usuário; `server._texto_para_compartilhar`,
  painel `#compartilhar-item` em `item.html`, seção "50." do `style.css`,
  `tests/test_compartilhar.py`).** O botão "Compartilhar" abre a mensagem pronta (nome,
  nota, preço com a data e link), com "Enviar no WhatsApp" e "Copiar texto". O preço
  sempre leva a data, também na imagem de prévia (`og_cards`, "preço de 29/12/2026").
  Sem emoji nem "lucro", e o clique não é contado.
- **Uma fonte e uma cor por tipo de informação (29/12, pedido do usuário: "parece que é
  tudo uma mesma informação"; seção "54." do `style.css`, `tests/test_fontes_e_datas.py`).**
  Barlow em três larguras (seção "55.",
  como a Flama do CSGOEmpire, lida em 29/12; ela é paga, a Barlow é OFL): título estreito em
  maiúsculas (`--font-titulo`), nome de skin e número grande no meio (`--font-display`), texto,
  botão e etiqueta na largura normal (`--font-sans`). Nome de skin e pergunta do FAQ nunca em
  maiúsculas. **SÓ o topo** (com a barra
  de baixo do celular) e, desde 30/12, o rodapé (pedido do usuário, seção "64."; 11 px no computador, "bota 2 a menos", 12 px no celular; "nokia" sem sublinhado; "Última atualização há N h", sem dizer de qual coleta): a pilha da Apple (`--font-topo`; ela foi para o site inteiro e o
  usuário reclamou: "eu pedi para mudar a fonte do topo"; a apple.com usa a SF Pro, lida em 29/12, e a licença proíbe
  hospedá-la: no Windows e no Android entra a Inter). Preço, % e nota em lista: Geist
  (`--font-num`), nunca em palavra. A Geist Mono saiu no mesmo dia: o zero cortado não
  agrada ao usuário e ela não tem outro desenho de zero (já tinha saído em 26/11).
  Do claro ao cinza: `--text-bright`, `--cor-nome`, `--text`, `--cor-leitura`,
  `--text-muted`; branco puro não. Vistos no dia: Pricempire (uma fonte de texto e outra
  de número) e CSFloat (texto cinza).
  Topo no estilo medido na apple.com em 29/12 (12 px, peso 400, -0,01em): aqui 13 px,
  peso 400 em links e botões.
- **Cartão no desenho do CSGOEmpire (29/12, pedido do usuário: "o mais próximo possível";
  seção "56." do `style.css`, `tests/test_vitrine_cartao.py`).** Quadro da arte escuro e
  recuado, etiqueta de 11 px em maiúsculas, linha de apoio cinza, nome e preço em destaque,
  rodapé discreto. Nota: só o número colorido, sem anel e sem palavra (14/12). Alerta
  escrito ("Risco médio", "Nota parcial"), nunca "!" ou "?". Imagem de 384 px no computador
  (a de 192 era esticada). O destaque da home diz só "Maior nota".
- **Polimento geral (30/12, pedido do usuário; seção "57." do `style.css`,
  `tests/test_polimento_geral.py`).** Confira a busca TAMBÉM em `ver=lista` (a escolha fica
  guardada e o padrão são os cartões) e as páginas com o navegador em inglês: o aviso
  `.sugestao-idioma` é mais um filho do `main` e desmontava a grade de `/entrar`. O ícone
  "alerta" usa o desenho de "aviso" (o anterior não era da Framework7 e saía torto).
- **Ano da caixa é o de LANÇAMENTO (29/12; `server._situacao_da_caixa`).** `cases.py` guarda
  o ano em que ela foi lançada: "Descontinuada · 2015" dizia que saiu do jogo em 2015.
  Na home (29/12, pedido do usuário) ela vem ABAIXO do nome, em letra pequena e cinza
  (`.cartao-item-situacao`), nunca acima nem com destaque. Na página da caixa, no lugar da
  frase corrida ("genérica"), uma ficha com um dado por coluna: nível, situação, lançamento
  e, com registro, a saída (`_ficha_da_caixa`, `.caixa-ficha`); não repita ali embaixo.
  Toda caixa: "Descontinuada · lançada em 2015". O dia da saída (`retirements.py`, só com
  fonte) fica na página do item.
- **Período do Ranking dito uma vez (29/12, pedido do usuário: "está muito redundante").**
  Só o botão do topo diz o período; pódio, título da tabela e linhas não o repetem. A
  variação do preço segue o período escolhido (`var_periodo`, antes sempre 7 dias) e some
  sem histórico que o cubra. "Média de N coletas desde DD/MM" fica no painel "Como a
  média é feita". "X% abaixo do preço", sem "de hoje": o preço pode ser de outro dia.
  Mesmo pedido na home (29/12: "tem muita informação de data no site"): o destaque diz só
  "Skin de maior nota" e a %, sem "hoje" nem "em 7 dias" (o período segue para leitor de
  tela); o único período à vista ali é o título "Mercado em 7 dias".
  Item e Caixas (mesmo dia): um período por quadro. No item, a variação junto do preço e o
  "Venceu a taxa" seguem o período do gráfico (30 dias ao abrir), e as datas do menor e do
  maior preço ficam na explicação; em Caixas, "Variação em 7 dias" uma vez, no alto.
- **Sem dizer quantos itens o site acompanha (30/12, pedido do usuário: "como a gente não
  escaneia todos os itens, a gente não deve informar quantos").** Saíram o título "Itens com
  nota" e as contagens da home, os números e a coluna de itens do /status, o "de N itens" do
  Mercado e o "N de M skins acompanhadas" de Caixas (substitui 11/12, 14/12 e 22/12). O total só
  aparece com busca ou filtro da pessoa (`com_filtro` em `index.html`). Não recolocar.
  **Ranking, no mesmo pedido** (seção "59.", `tests/test_variacao.py`): moeda
  de ouro, prata e bronze (`gerar_marca_svg.medalha`) onde ficavam o 1, 2 e 3 (formato do ranking da FACEIT, visto em 30/12;
  dentro vai o NOSSO monograma: a marca deles nunca entra no site); sem a coluna "Preço no período" (a % segue
  só no pódio); Steam em branco (`logo_steam`; o azul de 30/12 virava mancha, pedido do usuário de 31/12), num botão neutro sem fio, nos links do Mercado; imagem de 144 ou 384 px,
  nunca mais 48 ou 96, que o zoom da arte embaçava.
- **Ícone = caixa em 3D; logo em branco metalizado (30/12, pedidos do usuário).** Ideia da esposa dele:
  o risco amarelo do "t" é o amarelo da caixa do jogo. Aba, favoritos e app: a caixa com o monograma "do"
  na frente, desenho nosso (nada da arte da Valve), em `scripts/gerar_icone_caixa.py` (numpy e Pillow, só
  para gerar, ~25 s). "No maior tamanho que der": encosta nas bordas, com o fundo transparente
  (só o `apple-touch-icon.png` tem fundo: o iPhone pinta de preto o que é transparente). Desde
  31/12 (pedidos do usuário: "magra", "pro lado", "apagada", "uma imagem virada de frente") a caixa é larga, DE FRENTE e em
  amarelo mais vivo: a câmera um pouco acima mostra o tampo, a fresta, os fechos e as nervuras, e por isso parece caixa. De
  lado (duas versões) ele achou que não ficou legal na aba. 16, 24, 32 e 48 px têm medidas próprias
  (`_na_grade`): cada borda num pixel inteiro, que é o que tira o embaçado; 32 e 48 são o de 16 vezes 2 e 3, porque a barra
  de favoritos encolhe o de 32 (print dele, 31/12), e sem fechos, que ali pareciam olhos.
  Ali o corpo tem a largura da tampa e a logo fica no centro exato (31/12, pedido do usuário: "mais gordinha"). Confira no tamanho real. Logo do topo
  (`_logo_relevo.html`, `gerar_icone_relevo.py`): mesmo desenho, branco metalizado, "t" no amarelo da caixa.
  No alto do rodapé, no lugar da palavra "lodout" (30/12, pedido do usuário; 72 px), a caixa viva
  (`static/caixa3d.js`, WebGL sem biblioteca, `tests/test_caixa3d.py`): gira sozinha e, segurando, cresce e gira em
  todos os ângulos. O canvas tem os pixels reais da
  tela e cada um é a média de k x k pontos (31/12: maior e encolhido pelo navegador, a borda serrilhava). Só trabalha com o rodapé na tela; com "reduzir movimento" fica parada até alguém segurar.
  Desde 31/12 (pedidos do usuário, seção "76."): apresentação em cinza, títulos das colunas em negrito, e-mail em
  `--text-bright` e a última atualização numa linha só, separada do texto. Embaixo fica só "Feito por nokia" (nome em `--caixa`), o e-mail e a Doação (coração em relevo), com os links
  legais à direita. Mudou a caixa no gerador? Mude também as medidas no `caixa3d.js`.
  Recusados: dourado, cores Fade (roxo), preto metalizado (some no topo), acabamento liso da apple.com e só a
  frente da caixa num quadrado. `_logo_svg.html`, branca e chapada, segue só no cartão de compartilhamento.
- **Lugar no Ranking em pílula (01/01/2027, pedido do usuário, com o print da FACEIT; seção "85." do `style.css`,
  `gerar_marca_svg.medalha`, `tests/test_variacao.py`).** Substitui a medalha solta de 18 px. Lido em
  faceit.com/en/cs2/rank em 01/01: TODO lugar tem a pílula "#N" com a medalha escura à direita; amarelo, prata e laranja
  nos três primeiros e vermelho do 4º em diante. Aqui, do 4º em diante é um
  cinza claro simples, com fundo a 14% (pedido do usuário: cor só no pódio; não voltar ao vermelho). Mesmas medidas e cores no pódio, mas com o fundo a 35% e o número na
  cor do lugar: a cor cheia ele achou "muito destacado" (não voltar); dentro da medalha vai o NOSSO monograma, nunca o desenho deles. Selo de 20 px com medalha de 16 e
  imagem do item de 96 px (76 no celular): o selo não pode competir com o item (pedido do usuário, 01/01). Mudou a cor? Mude no gerador e no `:root`.
- **Selos de metal na conta (30/12, pedido do usuário: "olha a medalha que tu fez").** Seção
  "61." do `style.css`: moeda de ouro no anúncio, prata na quantidade e em "Fora", aro da cor da
  nota na nota (`currentColor`, sem cor nova). Desde 31/12 (pedido do usuário, seção "74."): anúncio e "Fora"
  SEM texto à vista (fica no `title` e para leitor de tela), símbolo de 14 px em moeda de 28 (medidas pares:
  com ímpar sobra meio pixel de lado), fundo ESCURO e sem aro (opção C dele; o miolo
  claro ele achou "muito feio": não voltar). Só a nota tem aro.
- **"Quero lucrar" é de cada item (30/12, pedido do usuário; `user_portfolio.update_position_meta`,
  campo `meta_pct` da posição, rota `/conta/posicoes/<nome>/meta`, `conta.js` evento
  `conta:meta`).** Substitui a barra da conta (17/11). Sem escolha, vale a meta antiga da conta
  (`meta_lucro_pct`) ou 20%. NÃO recolocar na conta: a barra, "Lucro hoje" (cartão do topo,
  porcentagem no cartão do item, painel), "Preços coletados há..." (também nos Favoritos) e o
  aviso do próximo login (ficou só o botão "Buscar inventário agora"). Texto da venda sugerida:
  frases curtas em `encomenda.explicacao_venda`, sempre com "Não é previsão".
- **Mesmo item, valores pagos diferentes (31/12, pedido do usuário; `user_portfolio.dividir`, rota
  `/conta/posicoes/<nome>/dividir`, `conta.js` `prepararDividir`, seção "78." do `style.css`,
  `tests/test_inventario.py`).** O "separar" só existia na tabela da conta, escondida desde 15/12: ninguém o
  alcançava. Agora está no painel do item ("Pagou valores diferentes?"): até 10 unidades, um campo para cada;
  acima, quantidade e valor. Valores iguais ficam num lote só; a soma precisa bater com o total. Cartão de item
  separado mostra "pagou X". "Juntar num cartão só" pede um segundo toque (troca os valores pela média). Ação
  nova da conta: confira se ela aparece no painel, e não só na tabela.
- **"Já anunciei" em todo item da conta (30/12, relato do usuário: "não consigo anunciar
  alguns itens"; `user_portfolio.anunciar_do_inventario`, `inventario._descontar_recem_marcados`,
  `tests/test_ja_anunciei.py`).** O botão só existia depois de a leitura do inventário (1x por
  dia) ver o item sair. Agora vale para qualquer item, com a quantidade; as unidades viram um lote
  com `marcado_em`. A leitura feita 1 h ou mais depois decide: item fora = confirmado; ainda no
  inventário = volta ao lote de onde saiu (`lote_origem`). Item sem valor pago marcado não some.
  Mexe na mesclagem: publique com `[restart-worker]`. No ar desde 30/12.
- **Venda pelo valor recebido (30/12, pedido do usuário: "só aparece o valor que eu
  recebi"; `conta.js` `ligarValores`, `tests/test_valor_recebido.py`).** O histórico do
  Mercado mostra, na venda, o que o vendedor recebeu (print do usuário e guia da forcebuy.net,
  lidos em 30/12). "Vendi" e "Anunciado por quanto?" têm os dois valores ligados: digitar um
  preenche o outro (`pagaPara`/`recebeDe`, a mesma conta de `portfolio.recebe`, no centavo). O
  servidor segue recebendo só o que o comprador pagou, e `user_vendidos.adicionar` grava com `recebe`:
  R$ 2,13 digitado aparece como R$ 2,13 no Histórico. Vendas antigas não mudam. O preço do
  anúncio pode ficar em branco.
- **Como o preço foi escolhido (29/12, plano do usuário;
  `partials/_preco_como.html`, `tests/test_preco_como.py`).** A frase "Preço na
  Steam" (e "Preço" no item sem nota) abre até três linhas: menor anúncio e não a
  última venda, a data, e que taxas de pagamento das lojas ficam de fora. Parte do
  catálogo usa o preço das vendas de 24 h (`preco_venda_24h`): ali o texto muda. Não
  diga que a taxa da Steam já está no preço: a ajuda oficial (61F0-72B7-9A18-C70B,
  lida em 29/12) não afirma isso. Sem anúncio na Steam, não há explicação (o aviso já diz).
- **Dia do menor e do maior preço (29/12, plano do usuário; `variacao.extremos`,
  `tests/test_menor_maior.py`).** Na barra do preço do item, na explicação do período
  (até 29/12 as datas ficavam à vista em cada ponta). Um preço por dia, os mesmos pontos do gráfico. Se o
  histórico guardado começa depois do período pedido, o texto é "desde 13/11", e
  nunca "90 dias". Só exibição: não entra na nota. A foto do dia repete o último
  preço quando a coleta não traz um novo: o dia mostrado é o primeiro da sequência
  e nunca passa de `coletado_em` (`visto_em`; a Redline dizia 28/12 num preço de
  27/12). Nas perguntas do item, a data do preço, e nunca "hoje".
- **Perguntas do item (29/12, plano do usuário; `partials/_perguntas_item.html`,
  seção "53." do `style.css`, `tests/test_perguntas_item.py`).** Até seis, fechadas,
  só na página do item com nota, com os mesmos números da página; sem dado, a
  pergunta some. "Variou pouco" quando o maior preço passa do menor em menos de 5%.
  Sem `FAQPage` no JSON-LD: o Google parou de mostrar esse destaque em maio de 2026
  (lido em 29/12). Não há pergunta de Pix: falta fonte oficial de cada loja. Espera de
  7 dias: ajuda da Steam 451E-96B3-D194-50FC e 365F-4BEE-2AE2-7BDD, lidas em 29/12.
- **O que o Lodout nunca faz (29/12, plano do usuário; `/sobre#nunca-faz`,
  `tests/test_identidade.py`).** Substitui a lista "O que não é". Cinco frases, só
  com o que o código cumpre: mudou o produto (vender, guardar item, pedir chave)?
  Mude a lista antes. A parte de golpes mora em `/transparencia#golpes`.
- **Exemplo da taxa em reais (29/12, plano do usuário; `server._sobra_de_100`,
  `tests/test_exemplo_taxa.py`).** Venda de R$ 100 deixa ~R$ 87 (100 ÷ 1,15), e não
  R$ 85; o número sai de `portfolio.STEAM_FEE`. Está no Glossário (texto e JSON-LD), na
  calculadora e, com o preço do item, em "Empate com a taxa". O saldo da Steam não
  pode ser sacado (ajuda oficial 61F0-72B7-9A18-C70B, lida em 29/12).
- **Política de cookies (28/12, pedido do usuário: ver outros sites de skins e
  aplicar; `/cookies`, `tests/test_cookies.py`).** Lidos em 28/12: Skinport
  (aceitar tudo / recusar os não essenciais), CS.MONEY (gerenciar / aceitar),
  DashSkins (só "Got it"), Tradeit e Swap.gg (página própria por tipo, com
  duração), e o guia de cookies da ANPD (recusa fácil no 1º aviso, tipos
  explicados, política em português). O aviso aparece na 1ª visita, antes da
  contagem, e fica até a resposta; dois botões de mesmo peso. A contagem segue
  ligada por padrão (interesse legítimo para medir audiência, previsto no
  guia): por isso o botão é "Entendi", e não "Aceitar". Cookie novo no código:
  entra em `/cookies` com a data. Cookie de anúncio ou de outra empresa mudaria
  a regra: só com o "sim" da pessoa antes. O rodapé não ganhou o link (lista
  enxuta, decisão do usuário): chega-se pelo aviso e pela Privacidade.
- **Robô fora dos links das lojas (28/12, pedido do usuário;
  `afiliados.clique_de_pessoa`, `templates/ir_loja.html`,
  `tests/test_afiliados.py`).** Os 116.972 cliques de 05 a 28/12 eram quase
  todos de robô (4 lojas com o mesmo total), e cada um chegava à loja com o
  código de afiliado. Agora `/ir/<slug>` só segue direto com os sinais de
  clique do navegador (`Sec-Fetch-*`); o Safari não manda `Sec-Fetch-User`
  (MDN, lido em 28/12), então não o exija dele. O `sw.js` não toca em `/ir/`:
  refeito por ele, o pedido perde esse sinal. O resto vê "Continuar para a
  loja" (POST). O CSP `form-action 'self'` proíbe o POST redirecionar para
  fora: ele responde uma página com `meta refresh`. Contagem nova em
  `afiliados_cliques_pessoas.json`; a antiga fica guardada. No `/admin`,
  muitos cliques pelo botão = o bloqueio está pegando gente.
- Ações destrutivas pedem confirmação antes de enviar a requisição.
- A busca da home (`/?q=`) mostra primeiro os itens com nota (por nota) e depois
  o bloco do catálogo ("sem nota ainda"). Com busca e sem a escolha de ordenar
  por preço, esse bloco do catálogo vai por **relevância** (`ordenar=
  "relevancia"`): o nome exato digitado vem antes dos itens mais anunciados
  (`a_venda`). É a mesma ordem das sugestões (`/api/sugestoes`), completada em
  01/12 (item #2 do plano de aprimoramento da busca). A ordem por preço
  escolhida pela pessoa continua mandando.

- Dados estruturados e sitemap (Wave 13, 04/12): todo JSON-LD do site passa
  pelo teste `tests/test_wave13_seo.py` (JSON válido, `@context`/`@type`,
  breadcrumb em ordem, nenhuma entidade HTML dentro do JSON). **Endereço ou
  texto dentro de JSON-LD sempre com `|tojson`**, nunca `"{{ ... }}"`: o
  escape de HTML virava `&amp;` no endereço (bug do breadcrumb com "&" no
  nome, corrigido em 04/12). Já em atributo HTML (`canonical`, `og:url`) o
  certo é o escape de HTML. Item do catálogo: `Product` + breadcrumb, com
  `Offer` só se `preco_fresco` (até 36 h). `/sitemap.xml` (páginas + itens
  com nota) não muda de formato -- testes exigem `urlset`; o catálogo vai em
  `/sitemap-catalogo.xml` (`catalogo.nomes_para_sitemap`, mesma validade de
  30 dias da busca, `lastmod` = data do preço, teto de 50 mil), listado no
  `robots.txt` antes do principal. Wave 14 (04/12): a home tem UM `<h1>` (a
  tese); o destaque do dia é `<h2 class="hero-title">`, mesmo visual. Item
  com nota: `Offer` só com `preco_fresco` (`_preco_fresco`: até 36 h e nunca
  `fora_da_fonte`). Item do catálogo: linha "Nos últimos 7 dias, o menor
  anúncio subiu X%" (`_variacao_do_catalogo`, histórico do Skinstrack; texto,
  não gráfico, pela página enxuta de 21/11). Ícones de 40 px: `srcset` com
  1x (`icone_1x`, 48 px), 2x (`icone_mini`, 96) e 3x; o 48 sai da cópia em
  disco, sem rede. Em server.py, data com `datetime`, não `time.strftime`: a
  regressão visual troca `server.time` por um relógio que só tem `time()`.
- Wave 15 (04/12, testes em `tests/test_wave15.py`): a ficha do item traz
  "Nas últimas 24 h: N vendas. Agora: X encomendas esperando e Y à venda."
  (`server._negociacao_do_dia`, de `volume`/`supply` do item e `pedidos` da
  fila); com 100+ encomendas e 10x ou mais as vendas do dia, abre com
  "Fila grande e pouca venda.". Só descreve: a nota NÃO muda (pesos travados
  até o para-frente de 17/12; ver `plans/experimento-liquidez-fila.md`). Sem
  `volume` (fonte sem vendas), a linha some. Busca: `catalogo.NOMES_PT_BUSCA`
  (palavra em português -> trecho do nome da Steam: "borboleta" -> "butterfly
  knife") entra no texto pesquisável e, em `_where`, também procura o trecho
  em inglês, para achar linhas antigas do banco sem migração;
  `palavras_da_busca` ignora "de/do/da/dos/das" quando há outras palavras
  ("luvas de motorista"). `/mudancas` -> 301 `/changelog`. No celular, a
  linha inteira de "O que mudou" é o alvo do link (`::after` com `inset: 0`).
  A seção pública "Como a nota se saiu" no Método (resultado do para-frente)
  ficou de fora por decisão do usuário: ver o resultado de 17/12 antes.
  **Rascunho pronto (Wave 17, Lote 2, 05/12):** `public_site/resultado_nota.py`
  + bloco `#como-se-saiu` em `metodo.html`, testes em
  `tests/test_resultado_nota.py`. DESLIGADO: só aparece com
  `LODOUT_METODO_RESULTADO=1`, que só se liga com o ok do usuário depois de
  ele ver o resultado de 17/12. Faixas sem o teto da escala ("85 ou mais").
- Wave 16 (04/12, `tests/test_wave16.py`): `NOMES_PT_BUSCA` ganhou caça,
  esporte, holográfico/dourado/ouro/brilhante/metalizado (-> "(holo)",
  "(gold)", "(foil)"), dragão, música e os erros "estatrak"/"stattrack".
  Não entram agente, grafite nem chaveiro: no catálogo, "agent" e "charm" só
  acham adesivos. Busca que não acha nada é contada à parte, anônima, em
  `data/buscas_sem_resultado.json` (`buscas.registrar_sem_resultado`, até
  200 termos) e listada no /admin: é a fonte para novas palavras.
  `_negociacao_do_dia` devolve também `partes` [(trecho, termo)] e o item
  liga "encomendas" e "Fila grande e pouca venda" ao Glossário
  (`#termo-fila-grande`; todo `<dt>` do Glossário precisa do DefinedTerm no
  JSON-LD). **Id de título vem de `|id_html`**, nunca do título cru: o
  título traz spans (pipe colado, desgaste) e as aspas fechavam o atributo,
  vazando HTML na home e no item (corrigido em 04/12; a imagem-base da home
  tinha gravado o bug). Foco atrás da barra de baixo no celular: medido com
  Tab real, o Chromium já rola respeitando `scroll-padding-bottom`; nada a
  fazer (um script de rolagem extra atrapalhava a rolagem suave).

- **Conserto geral do visual (27/12, pedido do usuário: "todos os detalhes";
  `tests/test_conserto_visual.py`).** Fim da camada "40. Folha aberta". Uma
  borda esquerda só (`--largura-conteudo`, a da marca): caixas, cápsulas,
  guias, comparar, avaliar, status e conta; ficam centradas só as de leitura e
  /entrar. Nota "fraca": número, anel e palavra na mesma cor
  (`--danger-selo`); o item diz a palavra. O brilho da imagem do item some aos
  poucos (`mask`), nunca `overflow: visible` (a imagem cobria o título).
  `.popover-legenda` precisa de pai sem `overflow: hidden`. Busca com nota no
  bloco do catálogo: "Mais resultados.", e não "Sem nota ainda.".
  Segunda volta (27/12): celular de 320 a 379 px tem bloco próprio (confira
  em 320 e 360); "Veja também" é lista no celular e, como `skins-coleta`,
  mostra a palavra da nota; /novidades segue a borda da marca.
- Área da conta (27/12; `tests/test_conta_visual.py`): bloco "Conta (27/12)" no
  fim da camada 40. Dourado só na ação principal (filtros, abas e barras de
  progresso são neutros); sem caixa dentro de caixa. Histórico mostra a imagem
  do item vendido (`raridade.completar_com_catalogo`, sem rede; some de 641 a
  900 px para a tabela caber) e não repete o lucro que já está no quadro. No
  celular, "Abrir na Steam" só no Inventário, e "remover" fica na linha de
  "Editar alertas" (margem negativa em `.linha-regras`). Em inglês,
  `nome_curto` tira o desgaste do Mercado.
  2ª rodada (28/12): seção "42." do `style.css`, com quatro `:not(#_)` (menos
  que isso perde para a camada 40). Cada item da lista traz "Vender por"
  (`[data-tile-venda]`, atualizado junto com o valor pago). As bordas Cobalto e
  Safira têm azul próprio: com `var(--accent)` ficaram douradas.
  3ª rodada (28/12): seção "43.", mesma regra dos quatro `:not(#_)`. Favoritos:
  o Discord fica depois da lista e o aviso vazio de novidades é uma linha só.
  Nome de item na conta usa `|titulo_com_desgaste` (desgaste na linha de baixo).
  "Alerta disparado" é neutro com ponto âmbar: vermelho é só perda. No tablet, a
  nota dos Favoritos é número + palavra, sem anel. Confira também em 641 px.
  4ª rodada (28/12): seção "46.". Até 960 px, o painel do item
  (`[data-conta-inspector]`) é um `popover` que o `conta.js` abre ao tocar no item;
  antes ficava depois da lista inteira. A tabela da conta está escondida desde
  15/12: botão que levava o foco a uma linha dela não fazia nada ("Preencher
  agora"); use o evento `conta:selecionar`.
  5ª rodada (30/12): seção "58.", com oito `:not(#_)`. A última linha do cartão nunca fica
  vazia: "Anunciado por", "Vender por", "Falta quanto pagou" ou "Empate", nessa ordem
  (`[data-tile-venda]`; `conta.js` refaz ao salvar o valor pago). Lucro positivo leva "+".
  Etiqueta do cartão acima da imagem, nunca sobre ela.
  Seção "44.": a linha da raridade é reta em todo o site (pedido do usuário):
  imagem com essa linha não arredonda os cantos de baixo.
- Apelidos na busca (27/12, pedido do usuário; `catalogo.APELIDOS_BUSCA`,
  `tests/test_apelidos_busca.py`): scout, deagle, krieg, dualies, bfk e as
  siglas FN, MW, FT, WW e BS. Troca só a palavra inteira pelo trecho do nome
  ("ft" achava "Drift"). Apelido novo: duas fontes, registradas ali.

- Ícones e fonte (05/12, `tests/test_icones.py`): pedido do usuário, "a
  tipografia e os ícones da Apple". SF Pro e SF Symbols NÃO podem ir para o
  site (a licença da Apple só permite em apps para os aparelhos dela), então:
  fonte = Barlow (14/12); no topo, a do sistema no iPhone/iPad/Mac (`data-so="apple"` no `<html>`,
  pelo User-Agent) e Inter auto-hospedada no resto. **Nunca ponha
  `BlinkMacSystemFont`/`-apple-system` na pilha geral** (29/12): no Windows e no
  Android o Chrome desenha a fonte do sistema e a Inter não aparece; ícones =
  Framework7 Icons (MIT, estilo SF Symbols, forma cheia no quadro de 56,
  classe `icone-ph`; licença em `partials/LICENSE-framework7-icons.txt`).
  Antes disso o usuário viu Phosphor, Lucide, Hugeicons, Solar, Tabler e
  MingCute e pediu "os melhores". Os que têm `-fill` trazem `.ic-l`/`.ic-c`:
  a cheia aparece na página atual (`aria-current`) e na estrela marcada.
  Armas, faca, luva, "dados limitados" e Steam seguem com o desenho próprio
  em traço (quadro de 24). Ícone novo: copie o `body` de `@iconify-json/f7`
  (e o `-fill`), sem misturar outra biblioteca. Nada de `fill: none`/`stroke`
  em `.icone-ui` nas regras novas: apaga o desenho cheio.

- Wave 19, motivo para voltar (05/12, `tests/test_favoritos_novidades.py`,
  `tests/test_alertas_favoritos.py`): (1) `favoritos_novidades.py` guarda a
  nota, o preço e os alertas de cada favorito a cada visita a
  `/conta/favoritos` (`user_data`, kind `favoritos_visto`) e mostra o que
  mudou desde a anterior (nota ±5, preço ±5%, alerta novo); F5 na mesma hora
  mantém a lista (`_JANELA_S`). O menu da conta mostra um ponto e o número
  (`novidades_favoritos`, context processor, cache de 5 min); classes
  `fav-mudou-*` (`.novidade*` já é da página Novidades). (2)
  `favoritos_semana.py`: nota de 7 dias atrás (`notas_historico.serie`) e
  variação do menor anúncio na semana (`fonte_skinstrack.serie`, percentual
  da própria série). (3) `alertas_favoritos.py`: o worker, ao fim da coleta
  completa, manda no Discord de quem cadastrou os alertas que PASSARAM a
  disparar (por borda, kind `alerta_worker`; a 1ª avaliação só registra).
  Antes o alerta só saía ao abrir a página. Nada disso consulta a Steam.
- Topo (05/12, `tests/test_topo_menu_conta.py`): logado, a pílula
  [foto nome ▾] é o `<summary>` de `details.menu-conta` (abre sem JS) com
  Inventário, Favoritos, Histórico, Recompensas e "Sair" por último; não
  há mais botão "Sair" solto. `busca_topo.js` só fecha o menu (clique
  fora, Esc devolvendo o foco, abrir a busca) e troca "Ctrl K" por "⌘ K"
  no Mac. Páginas novas da conta: acrescente no menu e em
  `_paginas_conta` (`_conta_link.html`), além do `_subnav_conta.html`.
  O fundo do topo é sólido (`--chrome-fundo`): sem o desfoque (wave-23b),
  fundo translúcido deixava o texto aparecer por trás. A sombra ao rolar é
  só CSS (`animation-timeline: scroll()`), sem script. Entre 641 e 880 px
  o topo é UMA linha (filtros só com ícone, "Buscar" só de 760 px para
  cima, foto sem nome); até 640 o menu vai para a barra de baixo. No
  computador o nome da conta é cortado em 140 px (112 px entre 881 e
  1023): com 200 px, um nome de 32 caracteres derrubava a conta para a
  2ª linha a 1440 px. Nome inteiro no `title` da pílula e no menu.
  O topo é sticky em TODA largura desde 05/12 (era static até 760 px,
  herança do topo de várias linhas: rolando, a busca e a conta sumiam).
  Até 640 px `busca_topo.js` põe `topo-recolhido` ao descer e tira ao
  subir (fica visível antes de 120 px, com o menu aberto e com foco no
  topo); a `.nav-inferior` mora dentro do header, então nada de
  `transform`/`filter`/`backdrop-filter` no header: viraria bloco de
  contenção e a barra de baixo deixaria o rodapé da tela.
  Até 640 px (06/12, "diminuir os ícones e não aumentar o espaçamento"): a
  busca e a pílula da conta têm 32 px, ícones de 13 px e foto de 20 px,
  com a barra presa em 44 px (sem a marca, ela encolhia até os controles). As regras ficam DENTRO do último bloco
  `@media (max-width: 640px)` (testes de posição o exigem), com `html body`
  para vencer as regras do topo que vêm depois.
- Vitrine (06/12, "corrigir", prints do celular): `.grade-cards` voltou a
  `align-items: stretch` (era `start`, para "ver mais" não esticar os
  vizinhos) e `.cartao-item-selos` tem `margin-top: auto`: cartões da mesma
  fileira com a mesma altura e o rodapé alinhado; com "ver mais" aberto, a
  folga do vizinho fica acima da linha do rodapé. Até 640 px o rodapé tem
  sempre 2 linhas (coleção em cima, "Steam" embaixo à direita), dentro do
  último bloco 640. A lista aberta do cartão usa `--fs-2xs`, igual ao motivo.
- Status (06/12, "Operacional acho feio"; depois "deixar só a bolinha"): o
  selo do topo é só o ponto (halo que pulsa só em dia e para com reduzir
  movimento; âmbar quando atrasado). "Preços em dia" / "Preços atrasados"
  fica num balão (`.cabecalho-status-balao`; NÃO `.cabecalho-status-texto`,
  que é de uma regra antiga com `min-width: 260px`) que aparece com mouse,
  foco ou toque (`tabindex="0"`); o texto segue no HTML para leitor de tela.
  No celular o ponto fica à direita do título (regra no último bloco 640). Ranking: nomes passam por `|titulo_com_desgaste`,
  igual à vitrine.
- Item (06/12): "Fila grande e pouca venda" exige também menos de 50
  vendas no dia (`server._POUCA_VENDA_MAX`); a Caixa de Luvas, com 1.482
  vendas e 441 mil encomendas, ganhava o aviso só pela razão de 10x. O "N
  online" do rodapé ficou sem caixa (só ponto e texto), como o selo do Status.
- Polimento de 06/12 (tarde): na tabela, "sem nota ainda" é texto e não
  pílula (a coluna Nota tem 62 px úteis). O extrato "Por quê"
  (`.lista-breakdown.lista-motivos`, item e Método) é só cartões por linha:
  a moldura de fora (regra "132") sai, porque cortava a borda da última
  linha. No celular, a imagem do item cabe inteira (160 px, quadro de 160;
  o quadro é grid e altura em % não funciona ali), e a do destaque da home
  desce 28 px (ela vaza 40 px do quadro e cobria o motivo). "Counter-Strike
  2" em texto visível vai em `<span class="sem-quebra">` (quebrava no
  hífen); metadados, JSON-LD e o `<h1>` da home ficam sem o span (um teste
  confere o `<h1>` literal).
  Changelog: as 6 entradas mais recentes seguem à vista (decisão de 20/11,
  protegida por teste), mas cada dia mostra só os 5 primeiros itens; o resto
  vai em `details.changelog-mais` ("Mais N mudanças neste dia"). Escreva o
  item mais importante do dia primeiro.

- Noite de 06/12 (a parte da API foi ao ar em 06/12, 3f6948b; o resto em
  07/12): **a API pública não diz
  a fonte do preço** -- `/api/recommendations` passa cada item por
  `server._item_para_api` (tira `fonte`, também nas `variantes`) e o
  `_sem_nome_de_fonte` do `/api/health` troca a chave `csmarket` de
  `para_frente.fontes` por `vendas_diarias` e apaga nome de fornecedor em
  texto (`_NOME_FONTE_EM_TEXTO`). Campo novo com bastidor da coleta no
  item? Acrescente em `_CAMPOS_FORA_DA_API`. Ícones de 40 px: 1x = 48,
  2x = 96, 3x = **144** (`icone_3x`; antes o 3x baixava o de 192);
  `icon_cache.TAMANHOS_PERMITIDOS` ganhou 144 e o teto do cache subiu para
  7500 arquivos. O ícone de 50 px da lista da home usa 96/144/192. iPhone,
  iPad e Mac não recebem o preload da Inter (`fonte_do_sistema_apple`, pelo
  User-Agent): lá vale `-apple-system`. Novidades: "Arquivos conferidos"
  lê `checked_at` (gravado a cada conferência em `gamedata.check_for_updates`,
  mesmo sem mudança); antes só andava quando o arquivo mudava e mostrava
  "há 18 dias". **O inventário da conta recebe 429 da Steam desde o
  bloqueio de 28/11** (log do worker: "Inventários: bloqueio (429)"); a
  /conta agora diz a última leitura boa (`ultimo_ok_ts`) e aponta o
  "Adicionar um item à mão". Sem saída de rede permitida para isso (nada de
  proxy público nem internet do usuário).
  Na página do item, o "Por quê" vem logo depois da nota e do link do
  Método; "Na sua conta", o simulador e "Onde comprar" ficam depois dele.
  Item do catálogo (`item_catalogo.html`, `.hero-item-imagem`): a moldura é
  quadrada (160 no celular, 200 no computador). As regras genéricas de
  `.hero-item .hero-item-quadro` (200x160 e 180x136) são do item com nota e
  cortavam a imagem quadrada do adesivo.
- **Preço das lojas parceiras (07/12, pedido do usuário: "no preço do item
  já precisa aparecer o preço de outras lojas"; "só parceiras").**
  `lodout/precos_lojas.py` + `server._parceiros_com_preco` +
  `partials/_onde_comprar.html` ("Preço em outras lojas", do mais barato ao
  mais caro, preço da Steam ao lado, "visto há N h", aviso de câmbio e taxa).
  Só aparece loja PARCEIRA ativa (`LODOUT_AFILIADO_*`) com preço de até
  36 h; a página só lê `data/lojas/precos.sqlite3`. Fontes, testadas no
  workflow `teste-csmarketapi` modo `lojas` (runs 47720221263/47720325676):
  **DMarket** pela API de preços (`markets=DMARKET`, 1 crédito por loja por
  item; o parâmetro se repete, vírgula dá 422; 404 e erro não cobram),
  depois da coleta e só com a sobra (`precos_lojas.orcamento`: guarda
  `_RESERVA` + 400 créditos por dia que falta no mês para a nota). Desde
  08/12 a linha guarda a hora do DADO na fonte (`timestamp`, nunca no
  futuro), não a da busca: o "visto há N h" diz a idade real, e dado de
  mais de 36 h não vira preço;
  **Skinport/CSFloat** pelos arquivos públicos por loja (1 download a cada
  20 h, ~49 mil e ~41 mil itens; não há arquivo de DMarket nem Tradeit).
  Skinport e CSFloat só aparecem quando o usuário se cadastrar como
  afiliado (em 07/12 só Tradeit e DMarket tinham código). **Tradeit fica só
  com o link** (decisão do usuário: o preço dela era quase o dobro). A
  consulta pública da própria DMarket pede login. Liga com
  `LODOUT_PRECOS_LOJAS=1` no worker (`docker-compose.oracle.yml`); estado no
  `/admin/saude` -> `lojas`. Nada disso entra na nota nem na API pública, e
  o site não diz de onde vem o preço (só o nome da loja, destino do link).
  **Símbolo de cada loja (07/12, pedido do usuário):** `static/lojas/`
  guarda o ícone que a própria loja usa no site (Skinport: o peixe
  `fish-adult` do sprite; Tradeit: só a parte colorida de
  `logo-full.svg`; DMarket: o "D" verde do cabeçalho; CSFloat: o "f",
  `logo.png` reduzido a 64 px), com as cores originais (os quatro são para
  fundo escuro, como o site). O campo `logo` de `afiliados.PARCEIROS` aponta
  para o arquivo; a macro `partials/_logo_loja.html` desenha a imagem com
  `alt=""` ao lado do nome em texto. Loja nova: baixe o ícone pelo workflow
  `teste-csmarketapi` modo `logos` (o proxy da sessão não alcança esses
  sites) e não redesenhe a marca.
- **Troca de moeda (07/12, pedido do usuário: "o site precisa da opção pra
  trocar de moeda e idioma"; escolheu real/dólar/euro, inglês e "por
  partes": 1ª parte = moeda, 2ª = topo, rodapé, home, item e ranking em
  inglês, depois o resto).** Preços seguem guardados em REAIS.
  `fmt.brl()` mostra na moeda da visita (contextvar `fmt.usar_moeda`, posto
  por `server._moeda_da_visita` em `before_request`); `fmt.reais()` é
  SEMPRE real e vale para tudo que se digita ou copia na Steam (encomenda,
  `encomenda.py`, ponto de empate do simulador) e `fmt.usd()` é o dólar
  original da loja (sem ida e volta pelo real). Ficam em reais: as rotas
  dos blueprints (conta, favoritos, histórico, recompensas, trocas) e os
  prefixos de `_ROTAS_SEMPRE_REAIS` (`/api/`, `/og/`, feeds, sitemap,
  admin...), porque API e imagem são cacheadas em público. Escolha:
  `GET /preferencias/moeda?moeda=USD&voltar=/...` grava o cookie
  `pref_moeda` (1 ano; real apaga) -- visitante anônimo não tem sessão.
  Cotação: `lodout/cotacoes.py`, PTAX de venda do Banco Central (Olinda),
  só pelo worker, a cada 12 h, em `data/cotacoes.json`; falha mantém a
  anterior, e cotação com mais de 10 dias some do seletor (o site volta
  a reais). A escolha (idioma e moeda) fica SÓ no botão do topo
  (`partials/_menu_exibicao.html`); saiu do rodapé a pedido do usuário
  (07/12), que guarda só a nota da cotação. Desenho (07/12, "outros sites
  de skins têm botões mais bonitos"): pílula [PT | bandeira BRL ⌄] com a
  borda e o fundo da busca e do "Entrar com Steam"; no celular, só a
  bandeira (32 px). Bandeiras em SVG próprio (`partials/_bandeira.html`,
  sem emoji, que vira letras no Windows). Moeda SEMPRE pelo código (BRL,
  USD, EUR), nunca pelo símbolo, no botão e no painel (pedido do usuário:
  "R$ trocar para BRL, os demais também").
  A moeda só aparece com cotação válida.
  JSON-LD (`priceCurrency: BRL`) não muda.
- **Inglês (07/12, partes 1 a 5 do pedido acima; `tests/test_idioma.py`).**
  O texto em português é a CHAVE: nos modelos, `t('...')`, `tn(sing, plur,
  n)` e `th('...')` (com HTML) são globais do Jinja; as traduções ficam em
  `public_site/i18n_en.py` (`TEXTOS` exatos, depois `PADROES` regex). Texto
  que nasce no servidor/worker (motivos da nota, "há 3 h", datas) passa
  por `|trad` na hora de mostrar (`i18n.traduzir`; mantém os pontos do fim,
  "(+8)" ou "· +5 pts"); `motivo_fmt`, `liquidez_label` e `risco_label` já
  traduzem. Sem tradução, o português fica (nunca quebra). O idioma vem do
  cookie `pref_idioma` (mesma rota `GET /preferencias?idioma=en&voltar=`
  da moeda; `pt` também grava, por causa da sugestão abaixo) e vale só na requisição: API, worker, Discord, OG,
  feeds e JSON-LD ficam em português. `i18n.PAGINAS_TRADUZIDAS` (endpoints:
  `index`, `item_detail`, `ranking_page`; o 404 se marca sozinho no topo
  do modelo) decide `html_lang`; as outras páginas mostram topo e rodapé
  em inglês com `lang="en"` (`lang_cromo`) e o aviso "only in Portuguese".
  Página nova traduzida: converta o modelo, acrescente o endpoint e as
  chaves (um teste exige EN para toda chave literal de `t`/`tn`/`th`).
  JavaScript: `lodoutT()` em `app.js` (dicionário `LODOUT_TEXTOS_EN`) e
  `T()` em `copiar_preco.js`; número em inglês "1,234.56", mas o campo
  que se copia/digita na Steam segue com vírgula. O seletor volta para a
  mesma página por `voltar_pref` (só home e ranking guardam a busca, sem
  utm_*/fbclid/gclid). Sugestão do inglês (07/12): sem cookie
  `pref_idioma` e com o Accept-Language pondo inglês antes de português, a
  página traduzida mostra no topo do conteúdo (`partials/_aviso_idioma.html`,
  `sugerir_ingles`) "Lodout is also available in English" com "Switch to
  English" e "Continuar em português"; as duas gravam o cookie e a sugestão
  some. Sem o cabeçalho (robôs de busca) nada muda; essas respostas levam
  `Vary: Accept-Language`. Todas as páginas públicas e as da conta estão
  traduzidas; só o admin e as anotações do changelog (com `lang="pt-BR"`)
  ficam em português. Parágrafos inteiros (com o HTML) são uma chave só,
  com `{v1}`...: ficam em `public_site/i18n_en_paginas.py`, somado ao
  `TEXTOS`. Páginas de erro (403/404/429/500) põem `html_lang`,
  `lang_cromo` e `aviso_idioma` no topo do próprio modelo. Na conta, o
  nome do item vem de `i18n.nome_item` (nome do Mercado em inglês) e as
  mensagens depois de uma ação (flash), os alertas, as novidades e a
  semana dos favoritos, as bordas e as patentes nascem em português (são
  comparados e gravados assim) e passam por `|trad` ao mostrar; o
  `conta.js` tem o próprio `T()`. Em inglês, o botão de copiar preço da
  conta troca "1,234.56" por "1234,56" antes de copiar (a Steam usa
  vírgula).

- **Leituras de inventário (11/12, `public_site/leituras_inventario.py`):**
  toda leitura (/avaliar, login e worker) passa por `ler(steamid, origem)`,
  que loga 1 linha com origem e resultado (sem SteamID) e soma num placar
  diário (`data/leituras_inventario.sqlite3`, 30 dias, só contagens). O
  mesmo banco guarda o bloqueio compartilhado entre web e worker: começa
  no 1º 429 e acaba na 1ª resposta sem 429 (ok, vazio ou privado); durante
  ele, só 1 leitura real a cada 30 min (`INTERVALO_SONDA_S`, web e worker
  somados), as outras respondem bloqueado sem consultar (`sem_consulta`).
  O /avaliar avisa o bloqueio antes do formulário e mantém o exemplo à
  vista. Placar em `/admin/saude` -> `inventarios`. O web só configura o
  log sob o Gunicorn (`wsgi.configurar_log`), e o modo `logs` do
  `manutencao-vm` lê também o container web. O `_AVALIAR_CACHE` apaga
  cada entrada aos 5 min (timer + limpeza a cada avaliação). Mudança no
  worker só vale com `[restart-worker]`.
  **Endereço com nome no /avaliar (11/12, `public_site/perfil_steam.py`):**
  `/id/seu-nome` vira SteamID64 pelo ResolveVanityURL da API oficial
  (api.steampowered.com segue respondendo do servidor). A chave é o
  segredo STEAM_WEB_API_KEY -> `LODOUT_STEAM_WEB_API_KEY`, injetada só no
  web pelo `deploy.yml` (deploy e rollback), como a senha do admin: não
  vai para `.env`; um `--force-recreate web` fora do deploy a apaga (regra
  10) e o /avaliar volta a pedir o link com número. A chave vai na URL da
  chamada: o log diz só o resultado, sem URL, nome nem SteamID. Nada é
  guardado (sem cache da resolução). Nome fora do formato da Steam
  (2-32 caracteres de letras, números, `_`, `-`) responde "não achamos
  esse perfil" sem chamada; com a leitura bloqueada a resolução continua,
  porque só ela separa o nome inexistente (erro de perfil) do válido
  (aviso de bloqueio), e não gasta a sonda de 30 min. Teste de 11/12
  (workflow `teste-csmarketapi` modo `steamwebapi`, no branch): a chave
  comum NÃO lê inventário de CS2 pela API oficial
  (`GetInventoryItemsWithDescriptions` devolve `{}`).
- Melhorias de front-end de 11/12 (pedido do usuário, lista P1-P4):
  "Avaliar" é o 6º link do topo e da barra de baixo (rótulo visível curto,
  "inventário" só no nome acessível, para o topo caber numa linha a 1280 px);
  o Ranking esconde a coluna "Encomenda sugerida" quando nenhum item tem a
  fila; o "maior preço" da nota é reescrito SÓ na exibição
  (`server._janela_do_preco_maximo`: "histórico" para o rel_ath, com o valor
  em R$ quando a série guardada dá o mesmo %, e "dos últimos 90 dias" para o
  drawdown) -- `signals` e a nota não mudam; o gráfico duplo para a linha nos
  dias sem coleta (`charts.lacunas_de_coleta`); o /status mostra data e hora
  exatas e "Sem preços novos" em âmbar. A "próxima coleta em ~X" e a taxa de
  sucesso de 7/30 dias NÃO voltaram ao /status: contrariam o pedido de 06/12
  e esperam a decisão do usuário.

- **Top 20 só com nota completa e selo recalibrado (11/12, pedido do
  usuário).** A expansão (`expansao_skinstrack`, ~1.800 itens sem fila de
  encomendas com contagem e sem vendas do dia, histórico diário desde
  ~30/11) ocupava 10 das 20 primeiras vagas: com menos fatores, sobram
  menos negativos. `recommendations.faltas_da_nota` lista o que o
  resultado da coleta traz VAZIO ("fila" = `book` vazio ou aproximado,
  "vendas" = `volume`, "oferta" = `supply`, "sem_historico"/
  "historico_curto" = `data_quality.n` 0 ou < `HIST_MIN_PONTOS` (30, o
  corte do drawdown), "historico_velho" = último ponto há 30+ dias);
  campo ausente não conta. `completos_primeiro` põe os completos antes,
  cada grupo na ordem da nota, e só se o scan inteiro tiver 20+
  completos (ciclo de reserva: ordem pura da nota). Na lista da home e na
  API (`vagas=20`, ajuste aprovado pelo usuário em 11/12) só as 20
  primeiras vagas são dos completos; da 21ª em diante volta a ordem da
  nota para todos (`server._candidatos_filtrados` reordena pela posição
  na nota depois da vaga por skin, que segue escolhendo o desgaste
  completo da skin). Aplicado na lista
  padrão da home (`dedup_ativo`), em `/api/recommendations`, no top 3 do
  Comparar e no Top 20 que o worker grava (`ranking.save_snapshot`, que
  alimenta "O que mudou no Top 20", a rodada rápida e o para-frente --
  por isso a publicação precisa de `[restart-worker]`); busca, filtros de
  desgaste/versão/arma, Ranking, guias, caixas e cápsulas não mudam. O
  critério é o dado, não a data. Selo (`recommendations.selo_do_dado`):
  "Dado limitado" só com histórico de menos de `SELO_MIN_PONTOS` (10, o
  mínimo da média de 15 dias e do "maior preço já registrado"), nenhum
  ou parado; qualquer outra falta vira "Nota parcial" (borda tracejada,
  sem ícone). A régua antiga (`data_quality.level`, 200 pontos) foi
  feita para a série por hora da Steam e marcava 73% da lista até
  ~março/2027; `level` segue calculado, mas nenhuma tela usa. O texto
  (`server._frases_do_dado`) tem uma frase por falta, traduzida uma a
  uma (`dado_frases|map('trad')`), diz dias e a 1ª data
  (`data_quality.dias`/`desde_ts`, novos: só aparecem depois do
  `[restart-worker]`; antes disso o texto diz os pontos) e nunca o nome
  da fonte nem "da Steam". Testes em `tests/test_completude_nota.py`.
  **Texto à vista (11/12, pedido do usuário):** na página do item vai
  num bloco `#dado-da-nota` logo abaixo do resumo da nota (o selo vira
  link para ele); na lista, nos cartões e no Comparar o selo é um
  `<button popovertarget>` que abre `partials/_selo_dado.html`
  (`popover` nativo, sem JS: fecha ao tocar fora, com Esc e com
  "Fechar"). Não troque por balão absoluto: o cartão tem
  `overflow: hidden` e a linha da tabela `content-visibility: auto`,
  que cortam o que passa da borda.

- **Identidade e confiança (11/12, pedido do usuário; `tests/test_identidade.py`).**
  O site é de pessoa física: assina como **nokia** (nick; o nome real NÃO
  aparece, nada de empresa nem CNPJ). Contato público: `contato@lodout.com`.
  Rodapé de toda página: "Lodout — feito por nokia" (link do perfil da
  Steam), o e-mail, os links Sobre/Método/FAQ (grupo "Entenda") e
  Privacidade/Termos de uso/Transparência ("Mais") e a frase de
  não-afiliação à Valve (`rodape-marca`). **O link de "nokia" para o perfil
  da Steam fica (decisão do usuário, 22/12):** é escolha dele, gera
  confiança e não expõe o nome real. Não é pendência; não tire nem
  questione de novo. `/sobre` apresenta em prosa ("Sou
  o nokia, jogo Counter-Strike 2 e fiz o Lodout pensando na comunidade
  trader — pra decidir compra e venda de skin com dado, não no escuro.",
  frase exata do usuário), o que o
  Lodout é e não é e como se mantém (links de afiliado). `/termos` é
  datado ("Em vigor desde 11 de dezembro de 2026"): mudou o texto, mude a
  data e registre no changelog. `/transparencia`: como funcionam os links
  de afiliado, os critérios para uma loja entrar (proposta de 11/12,
  aguardando o ok da redação) e o antifraude (nunca senha, código do Steam
  Guard nem API key; confira lodout.com). Nenhuma dessas páginas nomeia
  fornecedor de dados. Regra de 20/11 mantida: "Counter-Strike 2" por
  extenso, nunca "CS2", também na assinatura.

- **Rodapé compacto (11/12, pedido do usuário; `test_identidade.py::
  test_rodape_compacto`).** Dois grupos: Explorar (Ranking, Avaliar
  inventário, Guias, Caixas, Cápsulas, Calculadora, "Novidades e mudanças"
  -> /novidades, que liga para /changelog e vice-versa) em duas colunas
  internas, e Entenda (Como usar, Método, FAQ, Glossário, Sobre). Início e
  Status saíram (topo e linha de frescor). Privacidade, Termos de uso,
  Transparência, API e RSS ficam em `nav.rodape-legal` na barra de baixo
  (`--fs-2xs`), com assinatura, contato, Doação e visitas. A descrição da
  marca são duas frases, uma por linha, com a não-afiliação à Valve.
  2ª rodada (11/12, "sobrou vazio"): marca em 440 px e as colunas logo
  depois dela (`justify-content: start`, não `end`), Explorar numa coluna
  só e menos padding; no celular a barra de baixo alinha à esquerda.
- **FAQ, busca vazia e rodapé largo (12/12, `tests/test_faq_busca_rodape.py`).**
  (1) `/faq` reescrita e datada ("Atualizada em 12 de dezembro de 2026",
  `<time>` + `dateModified` no JSON-LD): mudou uma resposta, mude a data.
  Respostas só repetem o que Sobre, Método, Privacidade, Transparência e
  Termos já dizem (preços "de fontes públicas, como o Mercado da Steam e
  lojas de skins", sem nome de fornecedor); o JSON-LD tem as MESMAS
  perguntas dos `<h2>`, na mesma ordem (teste). (2) Busca sem resultado:
  `partials/_busca_vazia.html` (3 exemplos: skin, caixa, cápsula; dica;
  link do Ranking). A busca NÃO procura nome de coleção (só o nome do
  item, em PT e EN): não escreva dica que prometa isso. (3) Rodapé
  ≥ 901 px: nav em flex `space-between` com um `::before` vazio, para
  marca, Explorar e Entenda ficarem com o mesmo espaço entre si e Entenda
  terminar na borda direita. "online · visitas" mora na coluna da marca (na barra
  de baixo, com a largura do conteúdo, ela quebrava em 2 linhas).
  4ª rodada (12/12, "ainda sobra vão entre a marca e Explorar"): a coluna da
  marca é `fit-content(440px)` (largura do próprio texto, não 440 fixos) e,
  só ≥ 901 px, Explorar tem duas colunas internas (grid no próprio grupo,
  sem wrapper `.rodape-nav-links`); espaços iguais medidos do texto e
  rodapé de 280 px. A busca rápida do topo (Spotlight) sem resultado copia
  o mesmo `_busca_vazia.html` de um `<template id="spotlight-ensina">`
  (id do título `titulo-busca-vazia-spotlight`, para não repetir o da
  página).
- **Raridade completada pelos arquivos do jogo (23/12, decisão do
  usuário; `tests/test_public_site.py::test_raridade_sem_cor_da_coleta_vem_dos_arquivos_do_jogo`).**
  A classe `raridade-*` vem primeiro da cor que a coleta traz
  (`raridade.raridade_classe`); sem ela, `server._raridade_classe` usa a
  raridade da skin em `tradeup_base.json` (mesma base da calculadora) e
  faca/luva (★) vira "dourado". Vale para a lista e os cartões da home, o
  Ranking, o "Veja também", a busca rápida e o item do catálogo. Só
  exibição: dado, nota, ordem e o que o worker grava não mudam. Item fora
  da base (caixa, cápsula, adesivo, nome desconhecido) e sem cor segue sem
  etiqueta -- nunca palpite. Antes a regra era "sem cor da coleta, sem
  etiqueta", e a expansão e parte do "Veja também" ficavam sem raridade.
- **Caixa e coleção pelos arquivos do jogo (18/12, verdade de rótulo,
  Etapa 1; `tests/test_origem_item.py`).** A coleta deduz a caixa por
  TRECHO do nome (`cases.case_status`: "Sport Gloves" -> Glove Case) e a
  página mostrava a Caixa de Luvas em luvas de outras caixas. Agora
  `server._formatar_candidato` chama `_corrigir_caixa_pela_origem`, que
  troca `case_label`/`case`/`case_retired_at` (só exibição; a nota e o
  worker não mudam) pela origem de `_origem_bruta` (`tradeup_base.json`
  para armas -> coleção -> caixas; `tradeup_raros.json` para faca/luva ->
  caixas cujo sorteio raro a traz; os "Sealed ... Terminal" contam como
  caixa). Uma caixa: rótulo dela; várias, ou coleção sem caixa: rótulo
  vazio ("—"), e a página do item (`#origem-do-item`) lista coleção e TODAS
  as caixas, da mais antiga para a mais nova (mesmo critério do /caixas),
  com link quando a caixa tem página. Arma/faca/luva fora da base: "—",
  nunca palpite. "Veja também" usa a coleção do jogo e diz o nome ("Mesma
  coleção · Coleção Falchion"); faca e luva não têm coleção. Auditoria de
  18/12 nos 2.071 itens com nota do sitemap: 1.348 armas, 295 facas e 157
  luvas, TODAS com origem; 464 armas de coleção sem caixa (mapas e
  Souvenir) mostram só a coleção. Caixas, cápsulas, pacotes e adesivos
  ficam com o rótulo da coleta.
- **Página do item, item 17 do checklist (11/12, `tests/test_item_checklist17.py`).**
  (1) "Outros desgastes desta skin" virou tabela desgaste x versão
  (`server._tabela_desgastes`): Normal, StatTrak™ e Souvenir lado a lado;
  coluna só com algum preço, célula sem item = "—". (2) "Itens parecidos"
  (`_itens_parecidos`): até 4 com nota, mesma coleção (`case_label` antes
  de " (") primeiro e depois mesma arma, uma versão por skin, fora a
  própria skin e o que `buy_candidates` esconde (risco alto). A comparação
  "na mesma faixa de preço" continua para caixas. (3) "Vendas por dia"
  (`_vendas_por_dia`): 14 dias até o último dia de `fonte_csmarket.vendas`
  (SQLite do worker, renovado 1x/semana, sem rede na página), mediana em
  dólar x PTAX de `cotacoes.ler()` (sem cotação, fica em US$); dia que falta
  = "sem dado"; sem dado ou último dia com mais de 30 dias, a seção some.
  (4) Item do catálogo: "preço de 11/12, 14h30" (`atualizado_data`, horário
  de Brasília) no cartão do preço.
- **Apresentação da home e números coerentes (11/12, auditoria de
  confiança; `tests/test_apresentacao_home.py`).** Acima da lista, no
  `header.home-tese`: a promessa ("Nota explicada pra cada skin de
  Counter-Strike 2: preço, histórico e o porquê da nota, pra decidir compra
  e venda com dado, não no escuro."), três números em `dl.home-numeros`
  (itens com nota na lista; "Todo dia" + a idade da coleta completa; "Cada
  ponto" da nota tem o motivo) e "Como funciona" em 3 passos
  (`ol.home-passos`; o link "busca" abre o spotlight por `data-abrir-busca`
  em `busca_topo.js`). No celular os números são linhas, não cartões, para
  a lista começar antes do que começava. **Os números vêm de
  `server._numeros_do_site` e a idade de `server._frescor_coleta`, com a
  MESMA redação na home e no /status** (`partials/_numeros_coleta.html`:
  `rotulo_frescor`, `explica_numeros`): `na_lista` = aba "Todas" (uma versão
  por skin), `coleta_completa` = alvos do último ciclo (preço, encomendas,
  vendas do dia), `acompanhados` = catálogo + itens com nota. Número novo
  numa das duas páginas? Defina-o ali, com o que ele conta. O rótulo de
  frescor é só a idade ("Coleta completa de preços há X", de `scan["ts"]`,
  sem "atrasada": o atraso é dito uma vez, regra de 28/11, e aparece na cor
  âmbar); "Preços em dia" saiu do selo do /status. O rodapé segue com
  "Dados atualizados" (mtime do arquivo, que inclui a rodada do Top 20).
  "EMA" sai do texto do visitante em `i18n.sem_jargao` (dentro de
  `traduzir`, nos dois idiomas); o rótulo em `signals` não muda. O
  percentual da tendência diz "na última coleta". Também em 11/12: o passo
  2 do /avaliar aceita os mesmos formatos da ajuda do campo; a lista de
  fatores e o FAQ (JSON-LD) do Método foram conferidos contra
  `signals.py` (sem "preço em relação ao habitual" nem "vendas perto do
  preço anunciado", que eram o fator da mediana); a Privacidade promete só
  o que é feito (IP do limite de acessos só na memória, contagem mensal
  com código embaralhado, buscas sem resultado contadas, `pref_idioma`
  grava também o português).

- **Identidade "terminal de trader" (13/12, pedido do usuário;
  `tests/test_identidade_visual.py`, DESIGN.md).** Substitui o azul da
  reforma de 12/12 (as peças dela seguem: botão primário único, rótulo de
  seção, avisos, nota com nome). Quase preto neutro (`--bg #0A0A0C`,
  folha `#141417`) e dourado `--ouro #F5C318` SÓ na marca e na ação
  principal (`.botao-primario`, foco, item ativo). **Fundo dourado leva
  sempre `color: var(--texto-sobre-ouro)` (#0A0A0C)**: branco no dourado
  dá ~1,7:1; peça nova com fundo `--ouro`/`--accent` entra na lista desse
  bloco. `--accent-bright` virou o claro neutro dos links de leitura
  (sublinhados, dourado só no hover), então não use `--accent-bright`
  como FUNDO. Números em mono do sistema (`--font-num`, sem fonte
  baixada); rótulos de texto (risco, liquidez, tendência) ficam em sans.
  Home: `partials/_faixa_cotacoes.html` (faixa no topo, só com os itens da
  PÁGINA já enriquecidos -- `faixa_top = candidatos_pagina`; o teste de
  leituras de histórico da home proíbe ler mais), anima só em
  `prefers-reduced-motion: no-preference`, pausa no hover/foco/botão
  "Pausar" (`app.js`), 2ª cópia `aria-hidden` e fora do Tab. Destaque
  grande (`.home-abertura-com-destaque`): `hero_base(..., classes_extra=
  raridade_classe, extra_content=painel)` com preço mono, variação,
  sparkline e etiqueta de raridade. Raridade: filtro `|raridade_curta`
  (`raridade.raridade_curta`, PT/EN próprios -- "Secreto"/"Oculto" do
  dicionário geral são das recompensas), cor `--rar-cor` das classes
  `.raridade-*`, que vêm da cor real do item (`name_color`); sem dado,
  sem etiqueta. Cartão: fio de cima + etiqueta + brilho; item: classe na
  seção do `hero_side`; Ranking: fio na 1ª célula da linha. Todo token
  novo vai no `:root` do TOPO (teste de custom properties lê só ele) e
  todo tamanho de letra na escala `--fs-*`.
  **Rodada de escala (13/12, pedido do usuário; mesmos testes + o
  `test_index_logo_no_topo` reescrito):** a etiqueta "lodout" voltou ao
  topo (`partials/_conta_link.html`, `a.logo.logo-topo` antes da
  `nav-principal`) com o gradiente metálico num `<svg class="defs-marca">`
  (`#lodout-ouro-metal`, uma vez por página; a marca do rodapé usa o mesmo
  id) e um fio dourado de 1 px em `header.topo::after`. A faixa de cotações
  saiu do `main`: vai logo depois do `</header>` do topo, largura inteira,
  sem caixa e sem cortar nome. `--largura-conteudo` sobe para 1200 px a
  partir de 1100 px e 1320 px a partir de 1440 px (o 980 do `:root` segue,
  um teste o fixa), com medida de 75ch no texto corrido de
  `main.pagina-texto`. Destaque do dia: quadro 16/9 de até 640 px, brilho
  em dois gradientes com núcleo de 62% da `--rar-cor` (34% sobre o preto
  virava violeta no Secreto). `.botao-primario` em gradiente de ouro com
  texto escuro; **`.aviso-atencao` agora é caixa escura neutra com borda
  clara** (o dourado é só marca e ação); `.aviso-alerta` segue vermelho.
  Cartão: faixa de 5 px e fundo tingido pela raridade; `|raridade_basico`
  acrescenta `raridade-basico` (cinza neutro) na caixa/cápsula cinza,
  separando-a da arma "Consumidor". Chip de pontos e rótulo "forte"
  discretos. A home perdeu "Todo dia" e "Cada ponto": os números do topo
  são `na_lista` e `coleta_completa` (com o frescor). Preço grande em mono
  passa por `|preco_mono` (`span.num-sep` estreita vírgula e ponto).
  **Rodada de assinatura (13/12, pedido do usuário;
  `tests/test_identidade_visual.py`):** (1) chanfro nos cantos de cima à
  esquerda e de baixo à direita (o gesto da etiqueta) em cartões, botões e
  painéis: lista única no fim de `style.css`, `corner-shape: bevel` com
  `--chanfro` (12 px) / `--chanfro-p` (8 px) e, sem suporte, o mesmo corte
  por `clip-path` com o foco em `outline-offset: -3px` (o clip cortaria o
  anel). Componente novo com cara de cartão/botão: acrescente na lista.
  (2) Grade do fundo em `body` (dois gradientes de 1 px a cada
  `--grade-passo`, `--grade-linha` 2,8% de branco). (3) Home vitrine:
  `.home-vitrine` + a classe de raridade do destaque no container (do
  dado do item), `::before` de borda a borda (o `html` tem
  `overflow-x: clip`); a partir de 1100 px o `section.hero-destaque` usa
  `subgrid` e os painéis flutuam sobre a imagem; abaixo disso empilha na
  ordem do HTML (botões antes do destaque). Nada de `transform: scale` na
  imagem: conta como largura extra da página. (4) Espectro das raridades
  em `footer.rodape::before` (3 px, cores do jogo). (5) Marca do topo com
  40 px (30 no celular, barra de 44).
  **Polimento (13/12, pedido do usuário; substitui (1), (4) e parte de
  (3) acima):** chanfro SÓ na etiqueta da marca; cartões, botões, painéis,
  tabela e caixas usam `--raio` (8 px) numa lista única no fim de
  `style.css` ("1. Raio único"), sem `corner-shape` nem `clip-path`
  (componente novo com cara de cartão/botão: acrescente na lista). Menu:
  `nav-destaque`/`rodape-destaque` saíram; só `aria-current` acende em
  dourado (topo, barra de baixo, rodapé). Hero no computador: imagem na
  1ª linha da coluna 2, preço+gráfico e nota na 2ª linha, alinhados com o
  "Destaque do dia". Números da home: 2 cartões iguais, `|preco_mono` no
  valor; `i18n.tn` põe o separador de milhar em `n` >= 1.000 (paginação
  com `|milhar` em a/b). Faixa: nome sem caixa alta, 55% da raridade com
  branco, máscara de 72 px nas pontas. Largura: os `max-width` de 860/692
  da home, da calculadora e das Caixas saíram (regra
  `main.pagina-texto > section` de 75ch vence por especificidade: use
  `:not(#_)`). Rodapé ≥ 901 px em grade fixa (5fr/7fr; Explorar 2
  colunas), fio neutro de 1 px no lugar do espectro, "online" sem caixa.
  Legenda forte/neutra/fraca só em "Como ler a nota". Item: quadro do topo
  sem o 940 px, botões numa fileira (grade de 2 no celular), eixo do
  gráfico com fonte em unidades do desenho por faixa de largura (o SVG tem
  640 e escala). Etiqueta de raridade com 58% da cor (> 5,5:1 sobre o
  brilho tingido). **Caixas:** "Drop ativo" só com `case_status` =
  `active`; pacotes de lembrança, música, grafite, patches e sem registro
  vão para `outra` ("Outros pacotes", aba e contagem; eram 133 de 170).

- **Logo nova e topo limpo (14/12, aprovada pelo usuário; substitui a
  etiqueta dourada e a faixa de cotações descritas acima).** A marca é a
  palavra "lodout" em minúsculas, TODA BRANCA, geométrica e bem grossa, com
  o bojo do "d" e o "o" seguinte ligados por um traço contínuo (a diagonal
  passa por cima; o anel do "o" passa por baixo, com um vão): sem pingo,
  sem dourado, sem etiqueta. O favicon e os ícones do app são só "odo"
  ligados do mesmo jeito, brancos sobre `#0A0A0C` (aba: quadrado de canto
  arredondado; app: quadrado inteiro). É geometria pura em
  `scripts/gerar_marca_svg.py` (anéis, hastes e a tangente interna entre
  dois anéis), sem fonte; não use as imagens de referência como arquivo.
  Topo: a logo (32 px; 24 no celular) leva à página inicial, então o
  `.nav-principal` não tem mais "Início" (a barra de baixo do celular
  mantém o seu, porque o topo some ao rolar); `_logo.html` (403/429/500,
  admin) também mostra a logo. A faixa de cotações saiu de todas as
  páginas, com o partial, o CSS, o JS e os testes; a cor da variação do
  destaque do dia é `.destaque-painel-var-alta/-baixa`. Entre 641 e 800 px
  o topo passava da tela (já antes): ali o "Entrar" fica só com o símbolo
  da Steam e o botão de idioma e moeda só com a bandeira. Manifest com
  `?v=5`. Changelog: uma entrada pode trazer `titulo_en`/`itens_en` e
  então aparece em inglês (as antigas seguem em português, `lang="pt-BR"`).
- **Item e celular (13/12, pedido do usuário).** Gráfico do item
  (`charts.dual_history_chart_svg`): rótulos dos eixos Y nas calhas, fora
  da área do desenho (largura da calha pelo maior rótulo, `fonte_eixo`),
  em cinza; a nota só com um toque de verde. Duas versões no HTML: a larga
  (`grafico-duplo-largo`, 640) e a compacta (`grafico_duplo_compacto`,
  360x230, 3 datas, `id_grad` próprio para o gradiente não depender de
  um SVG escondido); o CSS mostra uma por largura. Linhas com
  `vector-effect: non-scaling-stroke`. Topo do item: botões em grade
  (principal "Ver no Mercado da Steam" cheia em tom claro, sem dourado; 4
  contornadas em 4 colunas, 2x2 com container query abaixo de 520 px e no
  celular, uma fileira a partir de 1100 px); raridade como texto com ponto
  na cor do jogo (sem pílula); no celular nome na largura toda e imagem
  pequena ao lado da raridade (nota e preço na primeira dobra). Resumo do
  item em grade com divisórias de 1 px (Risco em cima de Liquidez; o bloco
  antigo "Ficha Técnica" usa `!important`, por isso o novo também).
  Seções do item: rótulo em todas (Ferramenta no simulador, Conta em "Na
  sua conta", Mercado em parecidos e comparar, Jogo em mudanças), título à
  esquerda e a ação do bloco na mesma linha. /avaliar: o formulário vem
  ANTES dos 3 passos (DOM); /entrar: segurança e botão antes da lista do
  que a conta libera (DOM). Toque no celular: >= 40-44 px em abas,
  seletores, pílulas, rodapé e botões do item; os controles do topo seguem
  com 32 px visíveis (pedido de 06/12) e ganham área de toque por
  `::before`. Faixa de cotações no celular: 13 px, "Pausar" à direita,
  esmaecimento de 40 px. /caixas: desde 14/12 mostra "N de M skins
  acompanhadas": M = conteúdo REAL da caixa pelos arquivos do jogo
  (`server._skins_da_caixa`: skins de arma da coleção em
  `tradeup_base.json` + facas/luvas da lista rara em `tradeup_raros.json`,
  normalizadas por `server._skin_distinta`, que tira desgaste, StatTrak™,
  Souvenir e ★), N = quantas delas estão na coleta. Caixa fora da base
  não mostra número. Antes contava cada anúncio (até 12/12) e depois o
  campo `case` do item (13/12), que vem de busca por TRECHO em
  `cases.case_status` ("Sport Gloves" -> Glove Case juntava luvas da
  Hydra etc.: Caixa de Luvas 75). Esse trecho segue no rótulo "Caixa" da
  página de algumas luvas de outras caixas (roda no worker; não mexido).
  Teste `test_skins_acompanhadas_conta_o_conteudo_real_da_caixa` impede o
  rótulo sem o "de M".
- **Conta (13/12, pedido do usuário; `tests/test_account_routes.py`).**
  `/entrar` (`account.entrar`, `templates/entrar.html`, no padrão do
  /avaliar): o que a conta libera, a frase de segurança e o botão dourado
  "Entrar com Steam", que leva ao `/login` de sempre (o login NÃO mudou).
  `login_required` manda para `/entrar` (antes `/login`); quem já entrou
  vai direto para `/conta`. O "Entrar" do topo aponta para `/entrar` e
  ganhou presença sem dourado (claro e contornado). "Minha conta" está no
  Explorar do rodapé para todos e vira link no FAQ e na Privacidade
  (placeholder `{vc}`). Favoritos sem login (home, `#msg-sem-favoritos`):
  título e o aviso de que ficam SÓ no navegador e não passam sozinhos
  para a conta (não há sincronização; não prometa). Interior da conta
  (`body.pagina-conta` também em favoritos, histórico e excluir):
  dourado só na ação principal ("Preencher agora", "+ Favoritar"), o
  quadro do item tingido pela `--rar-cor` e estados vazios em
  `.conta-vazio-bloco` (título + texto + próximo passo). FAQ, Privacidade,
  Termos, Sobre e Transparência têm `main.pagina-leitura`: coluna de
  leitura centrada (46rem), com o divisor do cabeçalho do mesmo tamanho.
  Ícone `cadeado` (Framework7 `lock`) entrou em `_icons.html`.

- **Item sem anúncio na Steam (25/12, pedido do usuário; `tests/test_sem_anuncio.py`).**
  Faca rara pode ficar sem nenhum anúncio (25/12: 462 de 3.842 facas e luvas),
  e a Steam limita o preço do anúncio (ajuda oficial 61F0-72B7-9A18-C70B, lida
  em 25/12). `server._sem_anuncio` só vale com contagem ZERO (None = não
  sabemos): `partials/_sem_anuncio.html` dá a data da conferência, as lojas
  sobem, e somem o simulador e o "% contra a Steam" (preço antigo).
  `_linha_de_item_oculto` usa a hora do preço do item (`coletado_em`), não a
  da coleta. Limite: a contagem do catálogo só é diária onde a fonte cobre.

- **Reforma visual (12/12, pedido do usuário; modelo: a página /avaliar).**
  Peças novas no fim de `style.css` (blocos "Reforma visual"), em
  `partials/_ui.html` (`rotulo(texto)`, `aviso(tipo)`) e em `server.py`
  (`nota_rotulo` / `nota_rotulo_html`). (1) **Botão primário único**:
  `.botao-primario` (azul cheio) só na ação principal da tela -- home
  "Avaliar inventário", trade-up "Buscar" (e "Calcular" quando o contrato
  está cheio), item "Salvar alerta" e a loja mais barata em "Preço em
  outras lojas"; o resto é `.botao-contorno`. A aba ativa da home não é
  mais azul cheia (fundo neutro + linha azul). Link azul = navegação.
  (2) **Rótulo de seção** `.secao-rotulo` (caixa alta, pequeno) ANTES do
  `<h2>`, fora dele: Mercado, Ferramenta, Entenda. O craft-floor do
  impeccable proíbe "kicker", mas o pedido do usuário vence. (3) **Avisos**:
  `.aviso-caixa` + `.aviso-atencao` (âmbar) ou `.aviso-alerta` (vermelho),
  com `.aviso-caixa-icone` e o texto num `<span>` (o pai é flex: texto
  solto viraria colunas). Texto de honestidade igual, só a caixa muda.
  (4) **Nota com nome**: `nota_rotulo_html(score)` = forte (>= 70), neutra
  (45-69), fraca (< 45), mesmas faixas de `_nota_classe`; toda lista com
  nota mostra a palavra, e a home tem a "Como ler a nota" (a `.legenda-nota`
  saiu em 13/12: repetia a legenda). O desconto de loja no cartão (`.cartao-item-desconto-loja`) é
  neutro: não compete com a nota. Ranking: média = anel + palavra; hoje =
  `.nota-hoje-num` (número simples, mesmo `aria-label`); a encomenda mostra
  "Copiar" visível (`.copiar-preco-rotulo`). Home: os `<li>` de
  `ol.home-passos` continuam `<li>` puros (teste conta `<li>`), o desenho
  de cartão é só CSS; o motivo do cartão é `.selo-pts` + `.texto-motivo-
  frase`. Trade-up: ferramenta primeiro, grade `.tradeup-espacos`, exemplo
  `.tradeup-exemplo` SEMPRE com o selo "Exemplo ilustrativo, com números
  inventados" (nunca preço real), resultado em `.tradeup-resumo-cards`,
  regras completas no fim. **Regras de 640 px novas usam
  `@media screen and (max-width: 640px)`**: os testes leem o ÚLTIMO bloco
  `@media (max-width: 640px)`, e um bloco novo no fim o trocaria.

### Arquitetura da informação (revisão 2026-11-14)

- Tese do site, numa frase: o Lodout analisa o mercado de skins de CS2
  com dados públicos da Steam; cada skin tem uma nota com o porquê, além de
  preços e encomendas, sem prometer lucro. Título da home (20/11): "Entenda
  o mercado de skins de Counter-Strike 2"; desde 08/12 (pedido do usuário,
  "o atrativo do site": a nota com o porquê) é "Antes de comprar uma skin
  de Counter-Strike 2, entenda o preço dela", e o destaque do dia mostra os
  3 motivos da nota (`hero_base(reasons=...)`, filtro `motivo_pontos`),
  como a imagem de compartilhamento do item (`og_cards.cartao_item(...,
  motivos)`). No texto do site, sempre
  "Counter-Strike 2" por extenso, nunca "CS2" (pedido do usuário, 20/11). A escala da nota (0 a 100) NÃO aparece no
  texto do site, nem como "/100" (pedido do usuário, 20/11).
  Público: iniciantes em skins de CS2 (tom baixo-médio, termos explicados).
- Função de cada página: Home = ver as notas de hoje e achar um item;
  Item = entender a nota daquele item; Ranking = os melhores de forma
  CONSISTENTE (nota média em 7d/30d/90d/1 ano, `notas_historico.
  ranking_consistente`, desde 17/11; antes repetia a home na mesma ordem)
  e, embaixo, o que mudou no Top 20 desde ontem (4 blocos, 5 linhas
  cada + "Ver mais"; `static/copiar_preco.js` (Ranking e item) só copia a "Encomenda sugerida" = maior encomenda + R$ 0,01, e só quando sobra depois da taxa da Steam (24/12), `encomenda.sugestao`; a barra de meta fica só na conta); Método = a explicação completa da nota (única fonte; as outras
  páginas resumem e linkam); Glossário = termos pra iniciante; Status =
  transparência da coleta; Mudanças = o que mudou no site, na linguagem
  de quem usa (sem jargão técnico interno).
- Home SEM os cartões "Maiores mudanças de nota hoje" (pedido do usuário,
  21/11; não recolocar). O Ranking mantém o "O que mudou no Top 20 desde
  ontem" e o aviso de que a encomenda sugerida não é previsão de lucro;
  o Status mantém a tira e a tabela das coletas (as listas de itens
  sem preço novo e em espera e o ritmo saíram em 05-06/12, a pedido dele).
- A home tem `<h1>` descritivo (oculto) e `<h2>` por seção; a frase-guia
  da nota leva a "Como a nota é calculada" (Método) e ao Glossário. O
  "Por quê" do item também leva ao Método.
- Marca no texto visível é "Lodout"; minúsculo só em URLs e domínios.
- Histórico da nota (`public_site/notas_historico.py`, 2026-11-17): o
  worker grava a nota de TODOS os itens a cada coleta (`completo=1`);
  35 dias inteiros, depois 1 foto por dia, até 400 dias. As fotos do
  `rankings.json` (só Top 20) entram como `completo=0`: servem para a
  comparação do Ranking, nunca para o gráfico de um item.
  **Foto diária (`diario`, 22/12):** quem grava é o SITE, na 1ª abertura da
  home ou de um item depois de cada coleta (`registrar_snapshot_diario`).
  Em 22/12 às 07:52 UTC duas gravações deram "database is locked": o
  gunicorn recicla o processo a cada ~3000 requisições, a marca em memória
  some e várias linhas regravavam as ~2.080 linhas ao mesmo tempo. Agora
  uma linha grava por vez (`_DIARIO_LOCK`, as outras seguem sem esperar),
  a foto que já está no banco (mesmo dia e mesma hora de coleta) não é
  regravada, e banco ocupado repete 2x (`_DIARIO_ESPERAS_S`). A chave
  (day, name) impede linha repetida. Conferência só de leitura:
  `manutencao-vm` -> `notas-diario`. Dia sem coleta terminada no horário
  de Brasília (11/12) não tem foto, e não é falha.
  **Pendente (publicado em 22/12, 6a91f078):** conferir com
  `manutencao-vm` -> `notas-diario` a 1ª foto diária gravada com o código
  novo, a da coleta de 23/12: o dia 2026-12-23 precisa aparecer com o
  mesmo número de itens da coleta (~2.080, uma linha por item, sem
  duplicar) e sem "database is locked" nem "falha ao gravar snapshot" no
  log do web.

- **VM de 1 GB no limite (12/12, `manutencao-vm` -> `memoria`, só leitura).**
  O web em produção roda com 1 processo e 8 linhas (`command:` em
  `docker-compose.oracle.yml`, sem rebuild da imagem; o Dockerfile segue com
  2x4 para uso local) e `wsgi.aquecer` abre `/` e `/ranking` por HEAD ao
  subir (HEAD não conta visita). Desde 12/12 quem chama é `wsgi.vigiar_coleta`
  (linha do Gunicorn): um `stat` do `scanner_last.json` a cada 10 s e novo
  aquecimento quando ele muda (coleta nova ou rodada do Top 20), em vez de o
  1º visitante pagar a recarga (27,9 s medidos na VM). Medido antes: carga 5,4, roubo de CPU do
  hipervisor 50-76%, swap 1,1 GB, worker com ~480 MB (quase tudo em swap).
  Teto da VM: 1/8 de núcleo e 945 MB; o que passa disso só a Ampere resolve.
  **Corte 1 de memória do worker (12/12, `manutencao-vm` -> `memoria-worker`):**
  o vilão era `backtest_diario.montar_itens`, que abre o histórico das ~536
  cópias da Steam de uma vez (~380 MB) e, dentro do worker, não devolvia a
  memória. Agora o worker chama `backtest_diario.rodar_em_processo_filho()`
  (`python -m lodout.public_site.backtest_diario`, mesmo ambiente, timeout de
  10 h; o backtest leva ~5,2 h na VM): a conta é a mesma função e o filho termina, então a memória volta ao
  sistema. Conferência na VM: modo `backtest-equivalencia` (roda dos dois
  jeitos em /tmp, `LODOUT_BACKTEST_SAIDA`, e compara); memória: `memoria-leve`.
- **Lentidão de 26/12 (relato do usuário; `tests/test_velocidade.py`).** Medido
  no ar, já sem a conexão: base 0,2 s, home 0,7 s, `/caixas` 1,5 s, `/guias`
  2,4 s, busca 3,7 s, com picos de 10 s; roubo de CPU de 45-50% e o backtest
  com ~460 MB no horário de visita. Agora: `/guias` e `/caixas` guardam a
  lista pronta por até 15 min (`server._lista_pronta`; quem recebe só lê),
  a busca guarda as últimas consultas (`catalogo._guardar_consulta`, até o
  banco mudar) e o texto de cada item; tudo preso a `scan_store.versao`
  (a rodada do Top 20 regrava a coleta com o MESMO `ts`: nunca use só o `ts`
  como chave). O backtest começa só entre 2h e 6h de Brasília
  (`backtest_diario.JANELA_BR`, intervalo de 20 h) e o web tem
  `cpu_shares: 4096`. Só velocidade: dado, nota e ordem não mudam.
  Mudou a janela do backtest? Roda no worker: publique com `[restart-worker]`.
  **1ª busca de um termo (26/12, ok do usuário):** índice `idx_itens_busca`
  com tudo o que o filtro e a ordem leem (~8 MB; o SQLite nem abre a tabela;
  coluna nova no `_where` ou na ordem entra nele). O site o cria ao subir
  (`server.aquecer_busca`), sem reiniciar o worker. `_base_guardada` devolve
  os itens guardados SEM cópia: só leitura; `_candidatos_filtrados` copia só
  quem passa no filtro. Busca vazia: as palavras do "Você quis dizer" ficam
  guardadas por coleta e idioma (`_palavras_da_coleta`).
- **Onde vender skins e títulos do Google (01/01, ok do usuário; `public_site/onde_vender.py`,
  `/onde-vender-skins`, seção "83." do `style.css`, `tests/test_onde_vender.py`).** Taxa e prazo só da página da
  PRÓPRIA loja (o endereço fica em `fonte`); a data da leitura vai só no JSON-LD, nunca à vista. Ordem por quanto
  sobra, nunca por comissão. Sem "melhor site" e sem dizer que loja de fora paga no Brasil (não achamos a
  confirmação nelas). Diagnóstico em `plans/pending/pente-fino-2027.md`. **"CS2" vale só no `<head>`** (título e
  descrição do Google e da prévia do link): as pessoas buscam "skins cs2" 8.100 vezes por mês e "skins counter
  strike 2", 480. No corpo da página segue "Counter-Strike 2" por extenso. Letra: cada largura da Barlow tem a
  reserva com a medida dela (`Barlow ... Fallback`); trocou a fonte? Refaça as medidas, senão a página pula.
- **Onde comprar, "é confiável?" e página única da skin (01/01, pedido do usuário: terminar o plano;
  `public_site/lojas_info.py`, `skins_paginas.py`, seção "84." do `style.css`, `tests/test_paginas_de_busca.py`).**
  `/lojas/<loja>` responde "X é confiável?" só com o que a PRÓPRIA loja publica (empresa, CNPJ, pagamento, entrega,
  reembolso) e links para conferir: sem veredito, sem a nota do Reclame Aqui e sem "melhor site". Ordem alfabética.
  Mudou uma regra? Releia a fonte. `/skin/<endereço>` existe só para as 123 skins mais buscadas no Google no Brasil
  (lista e fonte no arquivo): não crie página para todas. Lê só a coleta, o catálogo e o banco das lojas; item com
  alerta de alta fica sem nota, e sem anúncio na Steam não mostra preço.
- **Auditoria de segurança (01/01; `tests/test_auditoria_seguranca.py`).** Destino vindo do endereço (`voltar=`) passa
  sempre por `server._destino_seguro`: além de `//` e `\\`, ele recusa TAB e quebra de linha, que o navegador apaga
  (`/<TAB>/outro.site` virava outro site). Conferido no mesmo dia e certo: CSRF e limite em toda ação da conta, login da
  Steam, endereço do Discord, arquivos internos fora do ar, 838 links internos sem quebra. Botão com texto à vista: o
  `aria-label` começa pelo mesmo texto.
- **Agente da divulgação (01/01/2027, pedido do usuário; `plans/pending/agente-da-divulgacao.md`,
  `scripts/post_semana.py`, `tests/test_post_semana.py`).** Toda sexta gera 2 imagens, 1 vídeo de 15 s e os textos com as
  altas e quedas de `/mercado`, e resume as visitas de verdade. Não posta nem entra em conta: quem posta é o usuário. O
  script lê o HTML de `/mercado`: mudou a página, rode `tests/test_mercado.py`.
- **Agente da coleta (01/01/2027, pedido do usuário: "nunca deixa essa coleta parar"; "Pode consertar sozinho";
  `plans/pending/agente-da-coleta.md`, `scripts/vigia_coleta.py`, `tests/test_vigia_coleta.py`).** Duas rodadas por dia
  leem `manutencao-vm` -> `vigia-coleta` (só leitura; a 1ª linha é o veredito). É a ÚNICA publicação sem o ok do usuário:
  só conserto da coleta, 1 por dia, com a suíte passando e os limites do plano. Nota, peso, ordem, lista de itens, visual,
  textos e dinheiro seguem só com o ok dele. Outra sessão não usa essa permissão.
- **Os mesmos dias, o mesmo número (01/01; `tests/test_numeros_que_batem.py`).** Variação em N dias conta do ÚLTIMO
  preço, nunca de `time.time()`: contando de agora, à noite o começo pulava um dia e a mesma skin tinha 56% em /mercado e
  15% na página dela. O alerta de alta mede as vendas, que chegam com até uma semana de atraso: na tela ele diz a regra
  ("20% ou mais"), sem número (`i18n._ALTA_DO_ALERTA`). `signals` e a nota não mudaram. Em aberto: por esse atraso, um
  item pode subir muito e ainda não ter o alerta (01/01: Spectrum 2, +54%); mudar isso muda a nota, só com o ok do usuário.
- **Texto do modelo que ficava preso no 1º visitante (01/01; `server._a_cada_visita`, `tests/test_sexta_passada.py`).**
  O Jinja calcula na compilação o filtro sobre um valor fixo (`{{ 120.0|reais }}`): valia para todos o idioma de quem
  abrisse a página primeiro. Filtro novo que depende do idioma ou da moeda entra naquela lista. Calculadora: a conta é
  `portfolio.recebe`, no centavo (a da página do item e a da encomenda seguem aproximadas). Catálogo em "Só skins" ou
  numa categoria: as 20 vagas dos completos são da lista à vista; com menos de 20 completos, só a ordem da nota.
- **Textos citam só o que existe (02/01/2027; `tests/test_setima_passada.py`).** Tirou ou renomeou um botão da conta?
  Procure o nome dele no FAQ e na Privacidade. O Método não diz que a idade da caixa conta: o fator está desligado
  (`signals._VINTAGE_BONUS_ENABLED`), e o teste cobra o texto de volta se ele for ligado. Tabela que vira cartão no
  celular: `tbody` em grade sempre com `grid-template-columns: minmax(0, 1fr)`.
- **Endereço oficial e site sem JavaScript (02/01/2027; `tests/test_oitava_passada.py`).** Página com nome de item no
  endereço usa `url_canonica()` no canonical, na prévia do link e no JSON-LD, e não `request.base_url` (que deixa "|" e
  "★" sem codificar, diferente do mapa do site). Número que o JavaScript preenche já sai certo do servidor: as contas
  do simulador vêm de `encomenda.simulacao`, igual ao `app.js` (um teste compara as duas). Mudou uma? Mude a outra.
- **Busca leva à página única da skin (01/01; `server._paginas_da_busca`, seção "87." do `style.css`,
  `tests/test_busca_paginas.py`).** "dragon lore" só mostrava adesivos e "m4a4 howl", nada: sem anúncio na Steam, não
  estão no catálogo, mas têm `/skin/<endereço>`. Aparece no alto do Catálogo e na busca rápida (`paginas=1`; os
  formulários da conta não mandam isso, porque lá vale só o nome exato do item). Mais de 4 skins = busca ampla, nenhuma
  página. "ak" virou apelido de AK-47. Termos reais: `manutencao-vm` -> `visitas` (só leitura).
- **Float das skins (01/01, pente-fino: "float cs2" tem 720 buscas por mês; `public_site/float_info.py`, `/float`,
  seção "86." do `style.css`, `tests/test_float.py`).** Faixa mínima e máxima de cada skin pelos arquivos do jogo, sem
  rede. "O float não muda com o uso" e a tabela dos desgastes: só fontes da comunidade, citadas no código. A página de
  desgaste do catálogo leva à página única da skin. Rodapé (ok do usuário): "Skins mais procuradas" em Explorar; "Onde
  comprar skins" e "Onde vender skins" em Ferramentas. Títulos das colunas do Ranking (pedido do usuário): "Média",
  "Nota" e "Encomenda sugerida + taxa", numa linha só.
- **Cálculo da madrugada em pedaços (01/01; `backtest_diario.ligar_pausas`,
  `tests/test_ritmo_do_calculo.py`).** Em 01/01 o backtest rodou das 2h às 3h16 gastando 0,39 de um
  processador virtual; a VM garante 0,25 (1/8 de OCPU, documentação da Oracle lida no dia), e o site levou 7 s
  por página. `nice` e `cpu_shares` não protegem: valem só na disputa dentro da VM, e a Oracle freia a máquina
  inteira. Agora ele para a cada 0,1 s de processador para ficar em 0,17: ~3 h, mesmo resultado.
  `LODOUT_BACKTEST_CPU=0` no worker desliga as pausas. Passadas 4 h de pausas, termina sem elas, para não
  alcançar a coleta. Medir: `manutencao-vm` -> `lentidao` (só leitura). Cálculo pesado novo no worker: mesmo ritmo.
- **Pontos de preço impossíveis em quarentena (12/12,
  `lodout/quarentena_precos.py`, `tests/test_quarentena_precos.py`).** Facas
  e luvas ★ tinham dias com 1 venda a centavos num item de milhares (ex.: ★
  Butterfly Knife | Fade FN a R$ 0,03 em 21/11/2020), nas vendas diárias e
  nas cópias da Steam. Critério ESTRITO, o único que tira ponto: isolado,
  100x ou mais ABAIXO da mediana dos 3 vizinhos de cada lado (vizinhos
  coerentes, maior/menor <= 3), no máximo 1 venda no dia. Saíram 13 pontos
  das vendas diárias e 15 das cópias (modo `limpar-pontos-podres`, backup em
  `data/backups/pontos_podres-*`). `data/quarentena_precos.json` lista cada
  ponto (fonte, item, dia, valor, mediana dos vizinhos, motivo) e
  `fonte_csmarket.gravar_vendas` pula esses dias na renovação semanal, para
  não voltarem. Cópias da Steam não são renovadas desde 28/11; se voltarem a
  ser, rode a varredura de novo (`python -m lodout.quarentena_precos`).
- **Item escondido por alerta de alta (12/12, `tests/test_catalogo.py`).**
  A busca rápida e `/api/sugestoes` mostram a coleta inteira, inclusive o
  que `buy_candidates` esconde (risco acima de médio). A página desses itens
  respondia 404; agora `_linha_de_item_oculto` abre `item_catalogo.html`
  com o preço (catálogo, ou o da coleta), SEM nota nem motivos, "Nota fora
  da lista" e o aviso `#alerta-alta`. A lista com nota continua sem eles.
- **Base da calculadora de trade-up (12/12; usada pela calculadora no mesmo dia).**
  `lodout/tradeup_base.json` (~118 KB; ~2,1 MB de memória ao carregar, sob
  demanda e 1x por processo) traz, por skin de arma ("Arma | Skin"), a
  coleção, a raridade dentro dela (índice 0 Consumer ... 6 Contraband) e a
  faixa de float, mais os containers de cada coleção. Leitor:
  `lodout/tradeup_base.py` (`skin`, `saidas`, `versao`; Souvenir nunca é
  elegível, StatTrak sai do nome). Testes: `tests/test_tradeup_base.py`.
  **Regenerar quando o jogo atualizar, FORA da VM** (o parser lê o
  items_game inteiro, ~115 MB de pico): `python scripts/gerar_base_tradeup.py`
  (baixa `items_game.txt` e `csgo_english.txt` do GameTracking-CS2, o mesmo
  caminho do `gamedata.py`; ou `--items-game`/`--english`/`--commit` com os
  arquivos já baixados). `--nomes arquivo` (um nome de mercado por linha,
  por exemplo os itens dos dois sitemaps) imprime a cobertura. Confira o
  diagnóstico impresso, rode a suíte e commite o JSON; deploy só do site.
  Regras da extração (`lodout/tradeup_extrair.py`): raridade SÓ das listas
  de sorteio (`client_loot_lists` com sufixo de raridade); a de
  `paint_kits_rarity` não serve (difere em ~30% das skins); skin fora de
  toda lista fica sem raridade (as 5 retiradas da Huntsman, P250 X-Ray,
  MP5-SD Lab Rats). Float: `wear_remap_min`/`max` do paint kit, cada limite
  sozinho (o Fire Serpent só traz o máximo); o que faltar vem do paint kit
  "0" e fica marcado em `fp` ("ambos", "min", "max"). Facas e luvas ficam de
  fora. Mesmo nome com kits diferentes (fases da Gamma Doppler da Glock) só
  fica se os dados baterem. Medido em 12/12 contra 32.550 nomes do catálogo
  (sitemaps + itens escondidos por alerta): 12.497 skins de arma, 12.496 com
  coleção e faixa (falta só a M4A4 | Howl, que saiu de toda coleção nos
  arquivos), 12.434 com raridade. Conferido contra um conjunto comunitário
  independente: 1.455 skins, 0 divergências de coleção, raridade e float.
  **Caixas corrigidas pela base (12/12):** as 12 skins na caixa errada de
  `cases._SKIN_TO_CASE` e os nomes "The Operation Hydra Collection" e "The
  Operation Broken Fang Collection" em `_COLLECTION_TO_CASE` seguem os
  arquivos do jogo; `test_mapa_manual_de_caixas_bate_com_os_arquivos_do_jogo`
  confere o mapa inteiro. Skin de coleção sem caixa aponta para a coleção
  (Eye of Horus -> Anubis, The Prince -> Canals, Jet Set -> Baggage; as duas
  últimas entraram em `_CASES` sem ano, que os arquivos não trazem).
- **Calculadora de trade-up (`/trade-up`, 12/12, `tests/test_tradeup_calc.py`).**
  Conta em `public_site/tradeup.py` (regras de out/2025: cada coleção leva
  n/10 da chance, dividida igualmente entre as saídas dela; float da saída =
  mín + média dos floats normalizados x (máx - mín)); a rota só lê o
  catálogo (`catalogo.precos_datados`) e a base, sem rede. Tudo pela URL
  (GET `n`/`f`/`p` na ordem; `acao`/`add` redirecionam 303 para o endereço
  limpo, que é o link de compartilhar). O 1º item define raridade e versão;
  desde a versão 2 (12/12, pedido do usuário; regra do jogo de 21/05/2026) Souvenir entra no contrato
  NORMAL (conta a coleção dele, saída normal; `souvenir` no item aceito) e
  não mistura com StatTrak (motivo próprio em `montar`). Oculto virando
  faca/luva entrou em 12/12 (bullet seguinte). Em StatTrak, só entra
  a saída cuja versão StatTrak existe no catálogo. Valor esperado e lucro já
  descontam a taxa (`portfolio.net_proceeds`); saída sem preço some da soma
  e o valor esperado vira "parcial". Página sempre em reais (fora da troca
  de moeda, mas com inglês): o preço é digitado em reais. Raridade em
  inglês vem de `tradeup.RARIDADES_EN`, não do dicionário geral (lá
  "Secreto" é o selo das recompensas). O 1º botão do formulário é um
  "Calcular" oculto: o Enter num campo usava o "Duplicar" do 1º item.
- **Float máximo no trade-up (27/12, ok do usuário; `tradeup.tetos_de_float`,
  `tests/test_tradeup_tetos.py`).** Cada saída diz até que float dos itens ela
  vem num desgaste melhor e até quanto não piora: a mesma conta ao contrário,
  sem dado novo. Uma skin só = limite do float médio; várias = limite por item
  (basta todos abaixo). Ideia do cs2-tradeup-calculator (MIT, lido em 27/12); o
  exemplo publicado lá é um dos testes. No mesmo dia, axe-core em 10 páginas do
  ar: link do Status no rodapé voltou a ter sublinhado e a frase da encomenda
  no Ranking ganhou 24 px de altura.
- **Oculto -> faca/luva na calculadora (12/12, pedido do usuário;
  `tests/test_tradeup_ocultos.py`).** 5 Ocultos (Covert), não 10
  (`tradeup.MAX_OCULTOS`, `maximo_para`/`maximo_do_primeiro`); cada coleção
  leva n/5 da chance, dividida igualmente entre as entradas do sorteio raro
  dela, e **cada fase (Doppler, Gamma Doppler...) é uma entrada própria**.
  Float = mesma conta da base; faca "vanilla" (`★ Karambit`) não tem float
  nem desgaste no nome. StatTrak: só facas (`st` da lista; não existe luva
  StatTrak); coleção só de luvas recusa o StatTrak com motivo. Souvenir
  Oculto entra como normal e vale a coleção dele (desde maio de 2026 a loja
  do Major cria Souvenir de qualquer arma, então pode ter sorteio raro). Coleção sem sorteio raro
  (ex.: Cobblestone, a do Dragon Lore) é recusada com motivo, sem inventar
  saída. **Fase sem preço próprio: "sem preço por fase"** (escolha mais
  honesta): a saída fica fora do valor esperado, que vira parcial, e o
  menor anúncio do nome (qualquer fase) aparece só como referência
  (`preco_referencia`). Os preços das saídas são buscados no catálogo na
  hora (`_precos_saidas`), sem rede.
  **Base do sorteio raro: `lodout/tradeup_raros.json`** (41,6 KB, 4,6 KB
  gzip; ~0,3 MB de pico ao carregar, sob demanda e 1x por processo;
  leitor `lodout/tradeup_raros.py`). Fonte do CONTEÚDO das listas: o
  conjunto comunitário **ByMykel/CSGO-API (licença MIT)**,
  `public/api/en/crates.json` (`contains_rare`) e `skins.json` (fase,
  float), porque os arquivos do jogo trazem só o NOME da lista, não as
  facas e luvas dentro dela. Conferido contra o jogo (`item_sets` ->
  `unusuals` {unique, strange} no items_game): 43 coleções com lista de
  raros, 20 listas distintas; lista "strange" ausente = coleção só de
  luvas (8). Medido em 12/12: 1.873 pares coleção -> raro, 670 nome+fase
  (522 nomes, 176 com fase, 94 luvas), **0 divergências** (coleção sem
  caixa, caixa sem coleção, lista dividida diferente, luva em lista
  StatTrak, float diferente do paint kit do jogo -- o do jogo vence e a
  divergência é registrada --, fase no meio do nome, raro sem dados); 650
  dos 670 floats conferidos no paint kit (os 20 sem float são as vanilla).
  O site NÃO nomeia a fonte. **Regenerar FORA da VM, depois de
  `gerar_base_tradeup.py`:** `python scripts/gerar_raros_tradeup.py`
  (baixa items_game e os dois JSON; ou `--items-game`/`--crates`/`--skins`
  com os arquivos já baixados e `--commit`). Confira o diagnóstico
  impresso (divergências aparecem ali, não são sobrescritas em silêncio),
  rode a suíte e commite o JSON; deploy só do site.

- **Domínio antigo (galaseca.com) também aponta para a VM (02/01/2027; `check_site_health.verificar_desvio`,
  `tests/test_desvio_dominio_antigo.py`).** O IP mudou em 29/11 e só o lodout.com foi acertado: o desvio ficou um mês
  morto, e o Google escolheu o galaseca.com como página oficial (a inicial do lodout.com saiu da busca). Mudou o IP?
  Acerte os registros A dos dois domínios, com o www. O `health-check` confere e avisa no Discord. A "Mudança de endereço" foi
  confirmada no Search Console em 02/01/2027: não cancelar, e manter o galaseca.com pago e desviando.

- **Caixa do dia (02/01/2027, ideia do usuário: "o brasileiro adora um cupom"; `public_site/caixa_do_dia.py`,
  `/caixa-do-dia`, seção "92." do `style.css`, `tests/test_caixa_do_dia.py`).** Chamada na home e página com a caixa que abre:
  bônus REAL da Tradeit (5% da 1ª troca, até US$ 5; fonte no arquivo: releia), uma skin mais barata numa parceira e uma de
  até R$ 10 com nota boa. NUNCA sorteio nem prêmio nosso: a Lei 5.768/1971 pede autorização, que só sai para empresa. A
  mesma caixa para todos no dia; a escolha não olha comissão. `/ir/tradeit?pagina=trocas`: bônus e comissão só valem ali.
- **Marca (02/01/2027, escolhas do usuário; seção "91." do `style.css`, `tests/test_marca.py`).** Vale sobre o bullet
  "Ícone = caixa em 3D" de 30/12. Topo: só a caixa, de frente e em vetor (`logo-caixa.svg`, 48 x 36, com uma alça de cada lado.
  Todas as caixas têm as mesmas peças, lugares e cores (a de referência é a 3D de `gerar_icone_caixa.py`; alça e
  fechos no mesmo aço, `#4E5158`): mudou uma, mude as outras. Nome do rodapé com as letras a 50%; a
  imagem 3D virada ficava "meio borrada", e o nome em 3D é visto reto, senão as letras parecem tombar).
  Rodapé e imagem de compartilhar: o nome em 3D (`gerar_nome_3d.py`), amarelo, com o infinito em preto numa caixa no meio, da altura das letras
  (ideia dele). "t" simples, sem o ponto dourado ("rouba a cena": não voltar). Letra de bloco em maiúsculas: recusada ("muito feia"). Aba: caixa de frente,
  ponto a ponto, com o "do" bem grande (`gerar_icone_caixa.aba`): sem ele, a caixa "não dá referência nenhuma ao site". App e iPhone seguem de frente, com
  o "do". A caixa que girava no rodapé e a palavra em metal saíram do código (estão no histórico do Git).
- **Alto da conta (02/01/2027, pedido do usuário; seção "90." do `style.css`).** Título "Conta" (o maior texto da
  página), abas só com a palavra em maiúsculas (ícones ali "parecem feitos por IA": não recolocar). Saíram: "seus itens,
  quanto valem", "Inventário lido há N h", a contagem dos que saíram, a "Ref. global", "valem R$ X hoje" e os filtros
  "Sem valor pago" (fica o "Preencher agora") e "Na meta". "Fora do inventário", no filtro, virou "Anunciados".
- **Sem a etiqueta "link de afiliado" (02/01/2027, pedido do usuário: "onde tiver no site escrito link de afiliado,
  retira").** Saiu de todos os links de loja e vale sobre as regras antigas deste arquivo que a mandavam ficar à vista.
  Seguem a Transparência, o FAQ, os Termos, o aviso de `ir_loja.html`, as notas de parceiros e o `rel="sponsored"`.
  Avisado a ele: o CDC (art. 36) e o guia do Conar de 2026 pedem a identificação à vista.
- **Adesivos colados na venda sugerida (02/01/2027, pedido do usuário; `lodout/adesivos_colados.py`, fontes e contas no
  arquivo; `account._juntar_adesivos`, seção "89." do `style.css`, `tests/test_adesivos_colados.py`).** O inventário traz
  os nomes e o nível de raspagem (propriedade 4). Ficam à parte das posições (`user_data`, kind `adesivos_colados`), sem
  mexer na mesclagem. Soma só a parte que volta na venda (5 a 25% do preço solto, por valor, tipo e raspagem), nunca o
  preço cheio, e diz "Estimativa". Souvenir fica de fora: o preço já inclui. Lucro e valor total da conta não mudam.
  Lê no worker também: publique com `[restart-worker]`.

## Testes e comandos

O pytest isola `DATA_DIR` e bloqueia chamadas de rede. Testes que simulam rede
devem substituir o ponto de acesso por mock. A suíte é:

```bash
python -m pip install -r requirements-public-site.txt pytest
python -m pytest -q
```

O CI mede a cobertura (`pytest-cov`, mínimo 90% de `lodout/`; estava em
92% em 2026-11-17) com `pytest -n 2` (`pytest-xdist`, desde 13/12: os 2
núcleos do runner; mesma contagem e mesma cobertura total conferidas no
Actions; localmente `-n 2` também funciona) e roda a regressão visual (`tests/visual/`): home,
ranking e item, mais a `/conta` de uma conta de exemplo e as janelas
"Vendi" e "Está anunciado". Mudou o visual de propósito? Regere a base com
o workflow `imagens-base` (só a parte visual, ~2 min; até 13/12 era o input
`atualizar_baselines` do `tests`) e commite os PNGs.

Para validar a página no navegador, use o preview local e confira desktop,
celular, console e fluxo de teclado. O deploy automático atualiza `web` depois
que o workflow de testes passa. O `worker` não recarrega código sozinho: só
recebe o build novo com `[restart-worker]` na mensagem do commit. Ao subir ele
espera o próximo ciclo contado do último registrado, então reiniciar fora de um
scan não gera requisição à Steam. Reiniciar no meio de um scan não perde mais a
coleta: o worker grava um checkpoint (`data/scan_parcial.json`) a cada 5 itens e
no SIGTERM, e ao subir retoma do ponto se o checkpoint tiver menos de 3 h.

`tests/test_js_sintaxe.py` (11/12) roda `node --check` em todo JS de
`static/`, no fonte e na versão minificada: em 09/12 um `"...[tabindex="-1"]"`
quebrou o app.js inteiro no ar por dois dias. A ajuda de atalhos de teclado
(`#atalhos-ajuda`, botão `.botao-atalhos-ajuda`) está estacionada: sem CSS,
o botão fica escondido e o JS só abre a janela com `data-pronta`.

## Publicar no `main` (várias sessões ao mesmo tempo)

Mais de uma sessão publica no `main` no mesmo dia. Em 21/11, uma publicação
sem rodar os testes deixou dois testes quebrados e as imagens visuais
desatualizadas. Regras para toda sessão:

1. **Antes de publicar**, traga o `main` atual (`git fetch origin main` e
   merge) e rode a suíte inteira **depois do merge**:
   `python -m pytest -q`. Só publique com tudo passando.
2. **Mudou o visual?** Na mesma rodada, regere as imagens-base (workflow
   `imagens-base`, rodado no branch da sessão), confira as diferenças e
   commite só os PNGs que mudaram **antes** de publicar no `main`. Publicar
   o visual sem a base nova faz o `tests` do `main` falhar e obriga um 2º
   push (foram 46 rodadas com falha na semana de 06-13/12, ~325 min). Push
   no `main` só com PNG de `tests/visual/baseline/` não roda o pytest de
   novo se ele já passou no commit anterior (mesmo código); a comparação
   visual roda sempre.
3. **Arquivos gerados não se editam à mão.** `static/og-image.png` sai de
   `scripts/gerar_og_image.py`, e um teste compara os dois. O nome do cartão
   (`logo-escura-og.png`) e o do rodapé saem de `scripts/gerar_nome_3d.py`, e a reserva
   `logo-L.png`, de `scripts/gerar_assets_marca.py`; os ícones da aba e do
   app (PNG e ICO) saem de `scripts/gerar_icone_caixa.py` (30/12).
   Não recompile raster à mão. Desde 05/12 esses quatro SVGs também são
   gerados, por `scripts/gerar_marca_svg.py` (desde 14/12, a logo nova em
   geometria pura); um
   teste confere que estão em dia. Ordem: `gerar_marca_svg.py`,
   `gerar_assets_marca.py`, `gerar_nome_3d.py`, `gerar_og_image.py`.
4. **Teste falhou?** Não apague nem afrouxe o teste para passar. Se ele
   protege uma decisão registrada (DESIGN.md, PRODUCT.md, este arquivo) e a
   mudança nova a contraria, pare e pergunte ao usuário qual vale.
5. **Nada de force-push ou amend no `main`.** Corrija com um commit novo.
6. **Changelog:** acrescente itens na entrada do dia. Não reescreva os itens
   de outra sessão.
7. **Depois do push**, acompanhe os workflows `tests` e `deploy` até o fim e
   confira a página mudada no ar (lodout.com).
8. **`[restart-worker]` pode se perder.** O `tests` cancela a rodada anterior
   quando chega outro push no `main` (concurrency), e o `deploy` só olha a
   mensagem do último commit. Se outro push passou na frente do seu, rode o
   workflow `deploy` à mão com `restart_worker` marcado (aconteceu em 22/11).
9. **No máximo ~6 publicações por dia no `main`, somando todas as sessões**
   (05/12, plano `plans/pending/repo-privado.md`, aprovado pelo usuário).
   Com o repositório privado, o Actions tem 2.000 min/mês grátis e cada
   rodada do `tests` custa minutos (na semana de 28/11 foram ~32 pushes por
   dia, 4x o limite). Junte as mudanças no branch da sessão, rode a suíte
   localmente (regra 1) e publique em lote; regere as imagens-base uma vez
   por publicação. Push que só muda `*.md`, `plans/**` ou `docs/**` não roda
   teste nem deploy. Os artefatos do Actions ficam 2 dias: baixe as
   imagens-base logo depois da rodada. `criar-ampere` roda 1x por dia e o
   `health-check` a cada 6 h (rode à mão se precisar antes).
10. **Na VM, não recrie `web` com `--force-recreate` fora do `deploy.yml`.**
    Os segredos (`LODOUT_ADMIN_PASSWORD`, `LODOUT_ADMIN_DISCORD_WEBHOOK`) só
    são injetados pelo workflow `deploy.yml`; rodar `docker compose up -d
    --force-recreate web` direto no shell da VM limpa essas variáveis e deixa
    `/admin` em 404. Para recarregar código pelo bind mount direto na VM, use
    `docker compose restart web` (preserva o ambiente do container). Os
    códigos públicos de afiliados (`LODOUT_AFILIADO_*`) são persistidos em
    `~/skinvault/.env` (ignorado pelo Git) pelo `deploy.yml`.
