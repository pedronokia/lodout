"""Changelog público do site -- mantido manualmente, não gerado do git.

Cada entrada: {data, titulo, itens}. Mais recente primeiro. Existe
porque "Status" (scan_historico) mostra SE o site está saudável, mas não
O QUE mudou -- esta página é sobre produto, não operação.
"""
from __future__ import annotations

ENTRADAS = [
    {
        "data": "2026-12-22",
        "titulo": "Caixas e cápsulas em cartões compactos",
        "itens": [
            "As páginas de Caixas e de Cápsulas ganharam o cartão compacto da página inicial: imagem, nome, selo e ano, preço e a nota com o número e o nome dela (forte, neutra ou fraca) juntos.",
            "As listas aparecem em blocos de 30, com “Mostrar mais”. Abas, busca, ordem e contagens no topo continuam iguais.",
            "Uma linha acima da lista explica “Empate” (o menor preço de revenda na Steam que cobre a taxa) e “Ref. global” (preço de referência fora da Steam).",
            "Na página inicial, a primeira aba da lista se chama “Com nota” e a seção, “Itens com nota”: a contagem é só dos itens com nota. O catálogo inteiro continua no link “Explorar todo o catálogo”.",
            "O Top 20 da página inicial aparece em dois grupos, Skins e Caixas e cápsulas, com os mesmos itens, na mesma ordem e com a posição real de cada um. Abaixo das skins do Top vêm as próximas skins da lista, com a posição delas.",
            "O Ranking diz quantas caixas e cápsulas e quantas skins há na lista, com um atalho para ver só as skins.",
            "No celular, os cartões de Caixas e de Cápsulas ficaram mais baixos: “Empate” e “Ref. global” numa linha só, sem tirar número nem texto.",
            "Em Novidades, a data e a hora da última conferência dos arquivos do jogo ficam à vista, com a última mudança encontrada. Lista sem item novo quer dizer que a conferência rodou e não achou nada novo.",
            "Nenhuma nota, ordem, peso ou preço mudou nesta publicação.",
        ],
        "titulo_en": "Cases and capsules in compact cards",
        "itens_en": [
            "The Cases and Capsules pages got the home page's compact card: image, name, seal and year, price, and the score with its number and name (strong, neutral or weak) together.",
            "The lists come in blocks of 30, with “Show more”. Tabs, search, sorting and the counts at the top stay the same.",
            "A line above the list explains “Break-even” (the lowest Steam resale price that covers the fee) and “Global ref.” (a reference price outside Steam).",
            "On the home page, the list's first tab is now “With a score” and the section is “Scored items”: the count only covers items with a score. The full catalog is still behind “Explore the whole catalog”.",
            "The home page's Top 20 comes in two groups, Skins and Cases & capsules, with the same items, in the same order and with each one's real position. Below the Top's skins come the next skins on the list, with their positions.",
            "The Ranking says how many cases and capsules and how many skins are on the list, with a shortcut to show skins only.",
            "On phones, the Cases and Capsules cards got shorter: “Break-even” and “Global ref.” share one line, with no number or text removed.",
            "In News, the date and time of the last check of the game files are in plain view, along with the last change found. No new entry means the check ran and found nothing new.",
            "No score, order, weight or price changed in this release.",
        ],
    },
    {
        "data": "2026-12-21",
        "titulo": "Página inicial de entrada e Ranking no celular",
        "itens": [
            "A página inicial abre com a promessa do Lodout e duas ferramentas à vista, sem abrir menu: Avaliar inventário (sem login, valor bruto e líquido) e a Calculadora de trade-up (contrato de 10 itens ou de 5 Ocultos para faca ou luva).",
            "Logo abaixo vem o Top 20 de hoje em cartões compactos, com a nota, o nome dela (forte, neutra ou fraca), os selos de dado e a hora da última coleta completa. Depois vem “Todos os itens”, com busca, categorias, ordem e filtros como antes.",
            "No celular, o pódio do Ranking virou um cartão horizontal (imagem, nome, preço e nota), o resumo do topo ficou em lista, sem colunas espremidas, e as 20 linhas ficaram mais fáceis de ler.",
            "No celular, a página inicial ficou com cartões compactos, o rodapé em uma coluna só, e “Só skins” e “Desconto curto” lado a lado no painel de filtros.",
            "Nenhuma nota, ordem, peso, preço ou histórico gravado mudou nesta publicação.",
        ],
        "titulo_en": "Home page as an entry point, and the Ranking on phones",
        "itens_en": [
            "The home page opens with what Lodout promises and two tools in plain view, no menu needed: Inventory value (no login, gross and net value) and the Trade-up calculator (10-item contract, or 5 Coverts for a knife or gloves).",
            "Right below comes today's Top 20 in compact cards, with the score, its name (strong, neutral or weak), the data seals and the time of the last complete collection. Then comes “All items”, with search, categories, sorting and filters as before.",
            "On phones, the Ranking podium became a horizontal card (image, name, price and score), the summary at the top became a list instead of squeezed columns, and the 20 rows are easier to read.",
            "On phones, the home page got compact cards, a single-column footer, and “Skins only” and “Short-term dip” side by side in the filters panel.",
            "No score, order, weight, price or recorded history changed in this release.",
        ],
    },
    {
        "data": "2026-12-21",
        "titulo": "Coleta incompleta dita com clareza",
        "itens": [
            "O aviso de coleta incompleta agora diz a verdade: quando a coleta não traz a fila de encomendas nem as vendas do dia, as notas estão incompletas e não se comparam direto com as de dias completos.",
            "Dias de coleta incompleta ficaram fora da média do Ranking de consistência, e a página diz quantos dias foram excluídos. Nenhum número é inventado.",
            "No gráfico do item, dias de coleta incompleta ganham uma marca discreta, com legenda.",
            "No Ranking, a nota de hoje e a média mostram forte, neutra ou fraca, e cada linha traz o selo de dado (Dado limitado ou Nota parcial), igual ao da página inicial.",
            "Nenhum peso, nota, preço ou histórico gravado mudou nesta publicação.",
        ],
        "titulo_en": "Incomplete collections, said plainly",
        "itens_en": [
            "The incomplete-collection notice now says it plainly: when a collection brings neither the buy order queue nor the day's sales, scores are incomplete and are not directly comparable with complete days.",
            "Incomplete-collection days are now left out of the consistency Ranking average, and the page says how many days were excluded. No number is made up.",
            "On the item chart, incomplete-collection days get a discreet mark, with a legend.",
            "On the Ranking, today's score and the average now show strong, neutral or weak, and each row carries the data seal (Limited data or Partial score), the same as on the home page.",
            "No weight, score, price or recorded history changed in this release.",
        ],
    },
    {
        "data": "2026-12-18",
        "titulo": "Rótulos que dizem a verdade",
        "itens": [
            "Página do item: a coleção e a caixa de origem agora vêm dos arquivos do jogo, com link para a caixa. Item que sai de várias caixas mostra todas, da mais antiga para a mais nova. Antes, algumas luvas apareciam como da Caixa de Luvas sem ser dela; item fora dos arquivos mostra “—”, nunca um palpite.",
            "“Veja também” diz o nome da coleção (“Mesma coleção · Coleção Falchion”), também pelos arquivos do jogo.",
            "O rodapé diz de onde vem o horário (“da coleta diária ou do Top 20”), e o Status, o FAQ e o Como usar dizem quantos itens têm a coleta completa todo dia (preço, encomendas e vendas): nos outros a nota é parcial e cada item mostra a hora do próprio preço. No Status, novos, mantidos e sem preço agora somam o total de cada coleta.",
            "Novidades: os anúncios da Valve aparecem sem endereços de imagem soltos; em português, a página mostra o título e o link, com a marca “em inglês”, em vez de um parágrafo em inglês. Cápsula e pacote são chamados pelo tipo (não mais “caixa nova”), e a seção diz a data da última mudança encontrada nos arquivos.",
            "Cápsulas: o filtro de ano mostra os anos que existem na lista (2023 e 2020 entraram) e “sem ano registrado” quando não há ano. Item com nota fraca mostra o fator que mais tirou pontos, não um “+10”.",
            "Caixas: a aba da página inicial virou “Caixas e pacotes”, e o total de /caixas diz quantas são caixas de armas e quantas são outros pacotes.",
            "Avaliar e Trade-up: a taxa da Steam aparece como “15% sobre o líquido”, que é como ela é cobrada. Nenhum valor mudou.",
            "O guia “Mais baratos fora da Steam” avisa no topo que as lojas são parceiras, e a página Transparência lista as lojas parceiras pelo nome.",
            "Textos do site sem a sigla: sempre “Counter-Strike 2” por extenso.",
        ],
        "titulo_en": "Labels that tell the truth",
        "itens_en": [
            "Item page: the collection and source case now come from the game files, with a link to the case. An item that drops from several cases shows all of them, oldest first. Before, some gloves appeared as Glove Case items when they were not; an item missing from the files shows “—”, never a guess.",
            "“See also” names the collection (“Same collection · The Falchion Collection”), also from the game files.",
            "The footer says where its time comes from (“by the daily collection or the Top 20 update”), and Status, FAQ and How to use say how many items get the full daily collection (price, buy orders and sales): for the others the score is partial and each item shows when its own price was collected. On Status, new, kept and without-a-price items now add up to each collection's total.",
            "News: Valve announcements no longer show loose image addresses; in Portuguese the page shows the title and link, marked “in English”, instead of an English paragraph. Capsules and packages are called by their type (no longer “new case”), and the section says the date of the last change found in the files.",
            "Capsules: the year filter shows the years that exist in the list (2023 and 2020 were added) and “no year on record” when there is no year. An item with a weak score shows the factor that took the most points, not a “+10”.",
            "Cases: the home tab is now “Cases and packages”, and the /caixas total says how many are weapon cases and how many are other packages.",
            "Inventory value and Trade-up: the Steam fee now reads “15% on the net amount”, which is how it is charged. No value changed.",
            "The “Cheapest outside Steam” guide says at the top that the stores are partners, and the Transparency page lists the partner stores by name.",
            "Site text without the abbreviation: always “Counter-Strike 2” in full.",
        ],
    },
    {
        "data": "2026-12-15",
        "titulo": "Nota com novo equilíbrio e páginas mais enxutas",
        "itens": [
            "A nota passou a pesar menos três coisas: a liquidez (a diferença entre o menor anúncio e a maior encomenda), o tamanho da fila de encomendas e, só nas skins, a tendência recente do preço. Caixas e cápsulas seguem com o mesmo peso de tendência. Por isso, cerca de 7 em cada 10 notas mudaram de valor a partir de 15/12; notas de antes e de depois dessa data não se comparam diretamente. Entraram também dois fatores novos: a profundidade da liquidez (quantos dias os anúncios à venda levariam para acabar no ritmo atual de vendas) e o desconto curto (skin muito negociada com preço bem abaixo do que costumou valer nos últimos 30 dias).",
            "Ranking com pódio dos 3 primeiros, tabela mais limpa e o que mudou no Top 20 em 4 colunas.",
            "Página do item reorganizada em 5 blocos, e o Status em 3 blocos mais curtos.",
            "Avaliar inventário, Trade-up, Método e Conta com layout enxuto: menos caixas, números principais no topo e as regras completas numa gaveta.",
            "Rodapé em 3 colunas (Explorar, Ferramentas e Entenda); o contador de visitas saiu do rodapé público.",
            "Logo com o “d” e o “o” ligados e um corte diagonal dourado no “t”; nova tipografia Barlow Semi Condensed nos cartões.",
        ],
        "titulo_en": "A rebalanced score and leaner pages",
        "itens_en": [
            "The score now gives less weight to three things: liquidity (the gap between the lowest listing and the highest buy order), the size of the buy order queue and, for skins only, the recent price trend. Cases and capsules keep the same trend weight. Because of this, about 7 in 10 scores changed value from December 15; scores from before and after that date are not directly comparable. Two new factors also came in: liquidity depth (how many days the current listings would take to sell out at today's sales pace) and the short discount (a heavily traded skin priced well below what it usually sold for in the last 30 days).",
            "Ranking with a podium for the top 3, a cleaner table and the Top 20 changes in 4 columns.",
            "Item page reorganized into 5 blocks, and Status into 3 shorter blocks.",
            "Inventory value, Trade-up, Method and Account with a leaner layout: fewer boxes, key numbers at the top and the full rules in a drawer.",
            "Footer in 3 columns (Explore, Tools and Learn); the visit counter left the public footer.",
            "Logo with the “d” and the “o” joined and a gold diagonal cut on the “t”; new Barlow Semi Condensed type on the cards.",
        ],
    },
    {
        "data": "2026-12-14",
        "titulo": "Logo nova e topo mais limpo",
        "itens": [
            "Página inicial reorganizada com foco na vitrine: saíram da abertura o Destaque do dia, os cartões de contagem e os blocos Como funciona / Como ler a nota (que seguem em Método, Como usar e Status) para as skins já aparecerem na primeira dobra. Os cartões da vitrine ficaram mais compactos e limpos: desgaste/raridade no topo esquerdo, apenas o anel da nota no topo direito, nome em 2 níveis (arma/skin), preço e variação curta, e rodapé fino com favoritar e “Mais informações ›” (o porquê da nota e os descontos das lojas ficam dentro da página do item).",
            "Abertura da página inicial mais limpa: retirada a caixa de aviso redundante logo abaixo dos botões (o aviso segue no rodapé).",
            "Blocos “Como funciona” e “Como ler a nota” na página inicial mais minimalistas: títulos contidos, cartões enxutos e menor espaçamento vertical.",
            "Cartões da vitrine mais limpos: retirado o rótulo “forte / neutra / fraca” de cima da imagem do item, deixando apenas o anel com a nota (a explicação das faixas segue em “Como ler a nota”).",
            "Proporção da logo ajustada no topo (21 px no computador, 18 px no celular) e no rodapé (26 px) para conversar com o tamanho dos links e botões; no celular, os seletores Vitrine e Ordenar agora envolvem inteiramente as opções ativas dentro do trilho.",
            "Nova roupagem visual em todo o site: superfícies em grafite-carvão (#111217 / #191B22 / #262833), botões principais em ouro quente (#F0B90B) com borda inferior tátil e secundários em grafite elevado, pílulas de variação em verde (#16C75E) e vermelho coral (#FF6B68), cartões da vitrine com quadro interno escuro e brilho contido da raridade, painel de filtros com campos fundos e a fonte geométrica Chakra Petch (auto-hospedada) em títulos, botões, navegação e números, com espaçamento natural nos preços.",
            "Acabamento em várias telas: na página inicial, os cartões de preço e nota do destaque têm a mesma altura e alinham no topo e na base, e os motivos da vitrine fecham em até 2 linhas; no item, o preço grande perdeu o vão em volta da vírgula; no Ranking, a coluna do nome ficou mais larga e o 3º lugar ganhou bronze; no Comparar, o cabeçalho não cobre os preços no celular, “Remover” alinha em todas as colunas e “Outras lojas” vira uma grade 2×2; em Caixas, saíram os pontos soltos no celular; e no rodapé do celular os links legais (com RSS) cabem numa linha.",
            "Logo nova: “lodout” em branco, com o “d” e o “o” ligados num traço só; o ícone da aba virou “odo”. O topo ficou mais limpo: sem o “Início” (a logo leva à página inicial) e sem a faixa de preços que rolava embaixo dele.",
            "Caixas: o número de cada caixa agora diz quantas das skins que ela pode dar (pelos arquivos do jogo, com facas e luvas) o Lodout acompanha, como “12 de 41 skins acompanhadas”. Antes a conta seguia um mapa de nomes que juntava luvas de outras caixas na Caixa de Luvas.",
        ],
        # Desde 14/12 uma entrada pode trazer a versão em inglês (pedido do
        # usuário); sem ela, a entrada aparece em português, com lang="pt-BR".
        "titulo_en": "New logo and a cleaner header",
        "itens_en": [
            "Home page reorganized around the showcase: removed the Spotlight, counter cards, and How it works / How to read the score blocks from the opening (they remain on Method, How to use, and Status) so skins appear above the fold. Showcase cards are now more compact and cleaner: wear/rarity top-left, score ring only top-right, 2-level weapon/skin title, price with compact variation pill, and a slim footer with favorite and “More info ›” (score breakdown and store discounts live inside the item page).",
            "Cleaner home page opening: removed the redundant disclaimer box right below the action buttons (the disclaimer remains in the footer).",
            "More minimalist “How it works” and “How to read the score” blocks on the home page: restrained headings, compact cards, and tighter vertical spacing.",
            "Cleaner showcase cards: removed the “strong / neutral / weak” label overlaid on item images, leaving only the score ring (the tier explanation remains in “How to read the score”).",
            "Adjusted logo proportions in the header (21 px desktop, 18 px mobile) and footer (26 px) to match the navigation links and buttons; on mobile, the View and Sort segmented tracks now cleanly contain their active pills.",
            "Refreshed visual look across the site: charcoal-graphite surfaces (#111217 / #191B22 / #262833), warm gold primary buttons (#F0B90B) with a tactile bottom bevel and elevated graphite secondary buttons, green (#16C75E) and coral-red (#FF6B68) variation pills, showcase cards with a recessed dark image frame and subtle rarity glow, recessed filter inputs and self-hosted Chakra Petch geometric type on headings, buttons, navigation and numbers, with natural spacing in prices.",
            "Polish across several pages: on the home page, the spotlight price and score cards share the same height and align top and bottom, and showcase reasons stay within 2 lines; on item pages, the large price lost the gap around the decimal separator; on Ranking, the name column is wider and 3rd place got a bronze tone; on Compare, the header no longer covers prices on mobile, “Remove” aligns across columns and “Other stores” is a 2×2 grid; on Cases, stray dots on mobile are gone; and in the mobile footer the legal links (with RSS) fit on one line.",
            "New logo: “lodout” in white, with the “d” and the “o” joined in one stroke; the tab icon is now “odo”. The header is cleaner: no “Home” link (the logo takes you to the home page) and no price ticker scrolling under it.",
            "Cases: each case’s number now says how many of the skins it can drop (from the game files, knives and gloves included) Lodout tracks, like “12 of 41 skins tracked”. Before, the count followed a name map that put gloves from other cases in the Glove Case.",
        ],
    },
    {
        "data": "2026-12-13",
        "titulo": "Visual novo: preto e dourado, números alinhados e a raridade de cada item",
        "itens": [
            "Fundo mais limpo em todo o site: saiu o quadriculado fino do fundo preto, ficando um fundo escuro liso com iluminação bem suave no topo; no Ranking, o 2º e o 3º lugar ganharam acabamento mais nítido sem brilho borrado.",
            "Polimento em /trade-up, /guias, /mudancas e /api: o resumo do trade-up abre em 3 colunas por linha no computador (sem quebrar “R$” em duas linhas), os nomes das skins em Melhor/Pior saída e a busca voltaram para a fonte de texto, e Float e Preço ficam lado a lado no celular; em /guias os links do cabeçalho ficam agrupados e as primeiras miniaturas carregam de imediato; em /mudancas sumiu a linha vertical duplicada na linha do tempo; e em /api o botão “Copiar URL” usa fonte de texto e os blocos de código e avisos perderam as últimas bordas douradas indevidas.",
            "Polimento geral em todo o site: sumiram os últimos fundos azul-marinho em Calculadora, Caixas, Cápsulas, Guias e menus suspensos; todos os preços, notas e contadores usam fonte de largura fixa (e “Copiar oferta” voltou para a fonte de texto); a borda de “Lucro hoje” no simulador fica verde no lucro, vermelha no prejuízo e neutra sem sinal, sem dourado indevido; na Conta, o valor de referência global não cola mais no preço; e no celular a barra fixa de baixo não cobre mais o rodapé, Cápsulas alinha os 3 resumos numa fileira, Status não quebra o botão em duas linhas e o simulador não corta a frase de baixo.",
            "Página do item: o gráfico de preço e nota tem os valores nas laterais, em tamanho de rótulo e em cinza, sem a nota encostar na linha tracejada; no celular ele ganhou um desenho próprio, mais alto e com 3 datas. O resumo (nota, preço, caixa, risco e liquidez) virou uma grade sem vãos, os botões ficam numa fileira ou numa grade sem botão sozinho, e o nome não tem mais a pílula solta: a raridade aparece como um ponto na cor do jogo.",
            "Todas as seções do item seguem o mesmo ritmo, com o rótulo pequeno em cima, o título à esquerda e a mesma distância até o conteúdo; as linhas do “Por quê” ficaram do tamanho do que dizem, e os preços das outras lojas ficaram em texto claro.",
            "Celular: no item, a nota e o preço aparecem sem rolar; no Avaliar, o campo e o botão vêm logo depois da apresentação; no Entrar, o “Entrar com Steam” e o lembrete de segurança vêm antes da lista do que a conta libera. Abas, seletores, pílulas e links do rodapé ficaram mais fáceis de tocar, a tabela de desgastes cabe na tela e a faixa de cotações tem letra maior, o “Pausar” na ponta e as bordas esmaecidas.",
            "Caixas: o número de “skins acompanhadas” agora conta cada skin uma vez. Antes cada desgaste e cada versão StatTrak™ ou Souvenir contava separado, e a Caixa de Luvas aparecia com 131.",
            "Conta: “Entrar” agora abre uma página do Lodout antes da Steam, com o que a conta libera (inventário acompanhado, favoritos e alertas, histórico) e o lembrete de segurança: você entra no site da Steam, nunca digita sua senha aqui, e o Lodout recebe só o seu SteamID64 público. O login em si não mudou, e quem já entrou continua indo direto para a conta.",
            "“Minha conta” aparece no rodapé também para quem não entrou, e as menções a ela no FAQ e na Privacidade viraram link. O botão de entrar no topo ficou mais visível, sem tirar o lugar da ação principal de cada página.",
            "Favoritos sem login: a lista vazia agora tem título, explica que os favoritos ficam só neste navegador e convida a entrar para guardá-los na conta. As contagens das abas da página inicial usam ponto no milhar.",
            "Dentro da conta, o dourado ficou só na ação principal de cada tela, o quadro de cada item ganhou a cor da raridade e as listas vazias de inventário, favoritos e histórico têm título e o próximo passo. FAQ, Privacidade, Termos, Sobre e Transparência viraram uma coluna de leitura centrada.",
            "Caixas: “Drop ativo” agora conta só as caixas que estão de fato no sorteio semanal. Pacotes de lembrança de campeonato, caixas de música e de grafite, patches e itens sem registro do drop entravam ali por engano e passaram para “Outros pacotes”, com aba e contagem próprias.",
            "Polimento do visual: cartões, botões, painéis, tabelas e caixas com um só canto arredondado e a borda inteira; o corte em diagonal ficou só na etiqueta da marca. No menu do topo, na barra de baixo do celular e no rodapé, só a página em que você está fica acesa.",
            "Página inicial: o preço, o gráfico e a nota do destaque do dia ficam logo abaixo da skin, alinhados com o nome dela, sem o vão no meio. Os números do topo têm o mesmo tamanho e a mesma largura, e todo número com milhar usa ponto (“1.116 itens”), também na contagem de páginas.",
            "Faixa de preços mais fácil de ler: nomes em letra normal, na cor da raridade mais clara, e as pontas esmaecem em vez de cortar o nome no meio. A legenda forte, neutra e fraca aparece uma vez só, em “Como ler a nota”.",
            "Mesma largura de conteúdo na página inicial, no Ranking, no item, no Avaliar, na calculadora de trade-up e nas Caixas, e a grade do fundo ficou mais fraca. Na página do item, o quadro do topo usa a largura toda, os botões cabem numa fileira e o gráfico tem rótulos em tamanho de rótulo. Rodapé com um fio discreto no lugar das cores, colunas alinhadas e o “online” e as visitas em texto simples.",
            "Página inicial em vitrine: o destaque do dia atravessa a tela, com a skin grande no brilho da cor da raridade, o título e a promessa ao lado, e o preço, o gráfico e a nota logo abaixo da imagem. No celular tudo fica empilhado, com o botão “Avaliar inventário” logo depois da promessa.",
            "O fundo preto ganhou uma grade fina, quase invisível, e a marca no topo ficou maior.",
            "O visual ficou mais forte: a marca dourada do Lodout voltou ao topo de todas as páginas, com um fio dourado fino embaixo, e o destaque do dia ganhou a skin bem maior, com o brilho exatamente na cor da raridade dela. Em telas largas o conteúdo usa mais da largura, e os textos longos seguem com linhas de leitura confortável.",
            "A faixa de preços da página inicial atravessa a tela inteira logo abaixo do topo, sem caixa em volta e com os nomes inteiros. Ela continua parando com o mouse, com o foco do teclado e no botão “Pausar”, e fica parada para quem pediu menos movimento.",
            "O dourado agora é só da marca e da ação principal (com um acabamento metálico): os avisos, como o de que o Lodout não vende skins e a nota não é promessa de lucro, passaram para uma caixa escura com borda clara. O texto dos avisos é o mesmo.",
            "Cartões com a raridade mais visível (faixa mais grossa e fundo levemente na cor dela; caixas “Básico” num cinza diferente do “Consumidor”) e com os pontos e o nome da nota mais discretos. Títulos de seção mais fortes, todos os números em fonte de largura fixa, e a vírgula do preço grande sem o vão que sobrava.",
            "Página inicial: os números do topo são só números de verdade (itens com nota na lista e itens na coleta completa, com a hora da última coleta).",
            "Visual novo em todo o site: fundo quase preto e dourado só na marca e na ação principal de cada tela (o botão dourado tem texto escuro, para ler bem). Os links dentro dos textos ficam claros e sublinhados, sem competir com o botão.",
            "Preços, variações, notas e contadores em fonte de largura fixa, do próprio aparelho: os números ficam alinhados coluna a coluna e não se mexem quando mudam. Subida em verde e queda em vermelho, mais fáceis de ver.",
            "Página inicial: uma faixa no topo com o preço e a variação dos itens do começo da lista. Ela rola devagar, para com o mouse, com o foco do teclado ou no botão “Pausar”, e fica parada para quem pediu menos movimento no aparelho.",
            "O título da página inicial ficou maior e mais pesado, com “o preço dela” em dourado, e o destaque do dia ficou maior: imagem com o brilho da cor da raridade, o preço grande, a variação na última coleta, o gráfico das últimas coletas e a nota com o nome da faixa.",
            "Cada item mostra a raridade (Consumidor, Industrial, Militar, Restrito, Secreto, Oculto ou Especial; caixas, cápsulas e pacotes aparecem como Básico, o nome que o jogo dá a esse cinza) nos cartões, com o fio do cartão na cor dela, e na página do item, no fio e no brilho atrás da imagem. A raridade vem do próprio item; item sem raridade conhecida fica sem etiqueta.",
            "Ranking, Avaliar inventário e calculadora de trade-up no mesmo visual: posição e valores em fonte de largura fixa, e a linha do Ranking com um fio na cor da raridade. A nota, os preços e os textos de aviso não mudaram.",
        ],
    },
    {
        "data": "2026-12-12",
        "titulo": "Visual mais claro: uma ação por tela, avisos e nota com nome",
        "itens": [
            "Cada nota agora tem o nome da faixa ao lado do número: forte (70 ou mais), neutra (45 a 69) ou fraca (abaixo de 45), na lista, nos cartões, no item, no Ranking e nas outras páginas. A cor deixa de ser a única pista, e nota fraca não se confunde com item sem dado, que segue com o selo próprio. A página inicial explica as três faixas em “Como ler a nota”.",
            "Um botão principal por tela, azul e cheio: “Avaliar inventário” na página inicial, “Buscar” na calculadora de trade-up, “Salvar alerta” e o botão da loja mais barata na página do item. As outras ações ficam com contorno, e o azul de texto fica só para links.",
            "Calculadora de trade-up reorganizada: a ferramenta vem primeiro, com os espaços do contrato à vista quando ainda está vazio, e um exemplo com números inventados mostra como aparecem o custo, o valor esperado e a chance de lucro. O resultado mostra esses números grandes, e a explicação virou três cartões curtos, com as regras completas logo abaixo.",
            "Avisos parecem avisos: o lembrete de que o Lodout não vende skins e de que a nota não é promessa de lucro, as notas do Ranking e da calculadora e o “Fila grande e pouca venda” ganharam caixa âmbar com ícone; o alerta de alta rápida demais ficou em vermelho. O texto é o mesmo.",
            "Página inicial: “Como funciona” em três cartões, e o motivo de cada cartão de item virou uma frase com os pontos num selo. O selo de desconto em outra loja ficou mais discreto que a nota.",
            "Ranking: os 3 primeiros ganham destaque também no celular, a nota de hoje aparece como número simples (a média do período segue com o círculo e o nome da faixa) e a encomenda sugerida mostra o botão “Copiar”.",
            "Seções com um rótulo pequeno acima do título (Mercado, Ferramenta, Entenda), para separar o que é dado do mercado, o que é ferramenta e o que é explicação.",
        ],
    },
    {
        "data": "2026-12-12",
        "titulo": "Calculadora de trade-up",
        "itens": [
            "Calculadora de trade-up com faca e luva: 5 skins Ocultas (Covert) viram uma faca ou luva do sorteio raro da coleção delas. A tela mostra cada faca e luva possível com a chance, o float estimado e o desgaste que sai, e o preço nesse desgaste com a data; o resumo traz o custo dos 5, o valor esperado, a chance de sair no lucro e a melhor e a pior saída, já descontando a taxa de 15% da Steam.",
            "No contrato de Ocultos, cada fase de Doppler, Gamma Doppler e afins conta como uma saída separada, com a mesma chance. O preço do catálogo não separa as fases, então essas saídas aparecem “sem preço por fase”, com o menor anúncio do nome (qualquer fase) só como referência, e o valor esperado fica marcado como parcial. 5 Ocultos StatTrak™ só dão faca StatTrak™ (não existe luva StatTrak™), e Oculto de coleção sem faca nem luva no sorteio é recusado com o motivo na tela.",
            "Corrigido: no resultado do Avaliar inventário, as miniaturas da tabela “Seus itens” apareciam quebradas. Agora cada item mostra a própria imagem, com a cor da raridade quando ela é conhecida; item sem imagem conhecida fica com o quadro vazio, sem foto trocada.",
            "Calculadora de trade-up: itens Souvenir agora entram misturados com itens normais da mesma raridade, como o jogo permite desde maio de 2026. A coleção do Souvenir conta na chance como a de qualquer item, e a skin que sai é normal. Souvenir continua sem misturar com StatTrak™, e a tela avisa quando isso acontece.",
            "Histórico de preço sem pontos impossíveis: 28 registros de facas, luvas e da M4A4 | Howl com uma única venda a centavos num item de milhares (por exemplo, R$ 0,03 numa faca de R$ 7.000) saíram das séries de preço. O critério é estrito: só sai o ponto isolado, cem vezes ou mais abaixo dos dias vizinhos, com no máximo uma venda no dia; tudo o mais fica como estava, e a lista do que saiu está guardada.",
            "Páginas mais rápidas logo depois de cada atualização dos preços: a página inicial e o Ranking já ficam prontos assim que a coleta nova chega, em vez de o primeiro visitante esperar o carregamento.",
            "Cerca de 1.300 itens voltaram para a lista com nota. O alerta de alta rápida demais tratava como risco qualquer item no maior preço já registrado, e nos itens com poucos dias de histórico esse “maior preço” era só o de 10 ou 20 dias: o alerta disparava sem o preço ter subido. Agora esse sinal só conta com 30 dias ou mais de histórico; a alta de 20% em 30 dias e as vendas acima do normal continuam valendo como antes. O Top 20 segue só com itens de nota completa.",
            "Nova calculadora de trade-up: monte um contrato de 10 skins e veja as saídas possíveis, a chance de cada uma, o float estimado e o desgaste que sai, e o preço da saída nesse desgaste. O resumo traz o custo dos 10, o valor esperado, a chance de sair no lucro e a melhor e a pior saída, tudo já descontando a taxa de 15% da Steam na revenda. Fica no rodapé, em Explorar.",
            "Na calculadora, o primeiro item define a raridade e se o contrato é StatTrak™ ou normal; a busca mostra só as skins que podem entrar. Cada item tem o float e o preço editáveis, com a data do preço à vista, e dá para duplicar um item ou completar os 10 com ele. Saída sem preço conhecido aparece sem valor, e o valor esperado avisa que é parcial.",
            "O link da calculadora guarda os 10 itens, os floats e os preços digitados, para compartilhar o contrato.",
            "Corrigida a caixa de 12 skins que apareciam na caixa errada, conferidas nos arquivos do jogo (por exemplo, AK-47 | Frontside Misty é da Shadow Case, não da Glove Case, e P90 | Asiimov é da Operation Breakout, não da Winter Offensive). Skins das coleções Operation Hydra e Operation Broken Fang agora também mostram a caixa delas.",
        ],
    },
    {
        "data": "2026-12-12",
        "titulo": "Perguntas frequentes revistas e busca que ensina",
        "itens": [
            "Corrigido: alguns itens apareciam na busca rápida do topo, mas a página deles abria “Não achamos esse item” (por exemplo, AK-47 | Frontside Misty (Testada em Campo)). Eram itens com alerta de alta rápida demais, que ficam fora da lista com nota. Agora a página abre com o preço e explica por que a nota não aparece por enquanto.",
            "Perguntas frequentes reescritas e com data: o que a nota é e o que ela não é, de onde vêm os preços e com que frequência atualizam, se o link de loja parceira muda a nota (não muda), se o Lodout vende skins (não vende), se precisa de login, o que fica guardado de quem visita, como avaliar o inventário e como falar com o Lodout.",
            "Busca sem resultado agora mostra exemplos para clicar (uma skin, uma caixa e uma cápsula), a dica de buscar pelo nome da arma ou da skin e um link para o Ranking, tanto na página de resultados quanto na busca rápida do topo, logo abaixo de “Nenhum item encontrado”.",
            "Rodapé em tela larga: a marca e as colunas Explorar e Entenda dividem a largura com o mesmo espaço entre elas, sem o vão no meio; no computador, Explorar ganhou duas colunas e o rodapé ficou mais baixo.",
            "Páginas mais leves para o servidor: logo depois de cada atualização do site, a página inicial e o Ranking já abrem com os dados carregados, em vez de o primeiro visitante esperar o carregamento.",
        ],
    },
    {
        "data": "2026-12-11",
        "titulo": "Aviso quando a nota sai sem a fila de encomendas",
        "itens": [
            "Página do item com três partes novas: vendas por dia nos últimos 14 dias (o preço do meio e quantas vendas houve em cada dia; dia sem dado aparece como “sem dado”), até 4 itens parecidos da mesma coleção ou da mesma arma, com preço e nota, e os preços por desgaste com StatTrak™ e Souvenir lado a lado com a versão normal.",
            "Itens sem nota mostram a data e a hora do preço ao lado dele, além de há quanto tempo foi coletado.",
            "Rodapé mais junto: as colunas ficam ao lado da marca, Explorar numa coluna só e menos espaço entre as linhas. Em Novidades, endereços longos nos anúncios agora quebram a linha em vez de sair cortados no celular.",
            "Celular: na página do item, \"Comparar na mesma faixa de preço\" não passa mais da borda da tela quando o nome é longo; o nome quebra em duas linhas e o preço e a nota ficam inteiros.",
            "Rodapé mais curto: Explorar com Ranking, Avaliar inventário, Guias, Caixas, Cápsulas, Calculadora e um link só para Novidades e mudanças (as duas páginas agora se ligam); Entenda igual; Privacidade, Termos de uso, Transparência, API e RSS na barra de baixo, em letra menor.",
            "Página inicial com apresentação: o que o Lodout entrega numa frase, três números (itens com nota na lista, coleta de preços todo dia com a idade da última, e o motivo de cada ponto da nota) e “Como funciona” em 3 passos. O percentual ao lado da seta diz que é a variação na última coleta, e os motivos da nota dizem “média dos últimos 15 dias” em vez de “EMA”.",
            "Os números da página inicial e do Status agora têm a mesma redação e dizem o que contam: itens com nota na lista, itens da coleta completa (preço, encomendas e vendas do dia) e itens acompanhados no catálogo. A idade dos preços aparece igual nas duas páginas (“Coleta completa de preços há X”), e o selo do Status troca “Preços em dia” por essa idade real.",
            "Correções de texto: o passo 2 do Avaliar inventário dizia que só valia o link com número (o nome do perfil também vale); o Método citava um fator que saiu da nota em 22/11 (o preço em relação ao típico); e a Privacidade agora diz exatamente o que o servidor guarda de quem não entra com a Steam.",
            "O que falta na nota (“Dado limitado” ou “Nota parcial”) agora aparece à vista na página do item, logo abaixo da nota, e abre ao tocar no selo na lista, nos cartões e no Comparar. Antes só aparecia ao passar o mouse, então não dava para ler no celular.",
            "Top 20 da página inicial só com itens cuja nota teve todos os fatores: a fila de encomendas, as vendas do dia, a quantidade à venda e pelo menos 30 dias de histórico de preço. Da 21ª posição em diante, a lista volta à ordem da nota para todos. Os itens sem algum desses dados continuam com nota na busca, no Ranking, na página deles e nessa parte da lista, e voltam a disputar o Top 20 quando o dado chegar.",
            "Novas páginas Termos de uso e Transparência: o que a nota e o simulador não são, como funcionam os links de lojas parceiras, como uma loja entra na lista e como se proteger de golpes (o Lodout nunca pede senha, código do Steam Guard nem chave de API). A página Sobre diz quem faz o site e como ele se mantém, e o rodapé traz o contato, contato@lodout.com.",
            "O selo \"Dado limitado\" agora só aparece quando o histórico de preço tem menos de 10 dias (ou nenhum, ou está parado há mais de um mês), e diz desde quando há preço. Quando só falta algum fator, o item mostra \"Nota parcial\", e passar o mouse diz o que falta.",
            "Corrigido um erro que, desde 09/12, desligava os botões que dependem do navegador, como favoritar e comparar itens.",
            "Skinport em \"Preço em outras lojas\" na página do item, com o menor anúncio de lá ao lado do Mercado da Steam.",
            "Quando a coleta não consegue trazer a fila de encomendas, as notas saem mais baixas sem o mercado ter mudado. Agora a página inicial e o Ranking avisam disso, e o aviso some na primeira coleta normal.",
            "Nesses dias, o \"O que mudou no Top 20\" do Ranking não mostra a nota de antes, porque as duas não se comparam, e explica que parte das entradas e saídas vem da falta da fila. Nos favoritos, a novidade \"nota caiu\" e o resumo da semana também ignoram essa diferença, e o alerta de nota no Discord não volta a disparar quando a fila retorna.",
            "Acentos corrigidos no selo da página Status (\"Preços em dia\"). Sai do topo, por enquanto, o botão \"?\" de atalhos do teclado, que aparecia como um quadrado cinza e não abria nada.",
            "\"Avaliar inventário\" entrou no menu do topo, na barra de baixo do celular e no rodapé. A página explica em 3 passos como deixar o inventário público, colar o link e ver o valor total, e mostra um exemplo do resultado antes de você colar o seu.",
            "Ranking: o título diz o critério (\"Ranking por nota média — 7 dias\"), há um link para o Top 20 de hoje, e o preço e a referência da Buff ficam em duas linhas fixas. Quando a coleta não traz a fila de encomendas, a coluna \"Encomenda sugerida\" some e um aviso explica por quê, em vez de uma coluna vazia.",
            "Página inicial: os números do topo dizem quantos itens têm nota e quantos o site acompanha. A busca sem resultado sugere buscas comuns, e com filtros ligados aparece quantos itens sobraram e um botão \"Limpar filtros\". O filtro de favoritos fica marcado quando está ligado, e a caixinha de comparar aparece em todos os cartões, com a barra \"Comparar (n)\".",
            "Página do item: o motivo \"Está em X% do maior preço histórico\" mostra o valor desse maior preço, e o outro motivo passa a dizer \"maior preço dos últimos 90 dias\", para os dois não parecerem se contradizer. O gráfico marca os dias sem coleta (a linha para ali, sem inventar valor) e lembra que a nota varia alguns pontos de um dia para o outro.",
            "Simulador e alerta do item: sem fila de encomendas, um botão testa um valor de exemplo; o \"Copiar oferta\" explica quando liga; o aviso da taxa da Steam ficou mais curto. No alerta, cada campo diz de onde vem o exemplo, e depois de salvar o quadro fica marcado como ativo.",
            "\"Preço em outras lojas\" mostra quanto cada loja está abaixo ou acima da Steam, e os cartões do catálogo dizem \"a partir de\" antes do menor anúncio.",
            "Status: cada coleta mostra dia e hora exatos, a barra ganhou legenda (mais antiga à esquerda) e \"Sem preços novos\" aparece em amarelo, com a explicação de que o site seguiu com os preços guardados. A tabela explica o que são os itens \"mantidos\".",
            "Avaliar inventário: quando a Steam não está deixando o site ler inventários, a página avisa antes de você colar o link e mostra o exemplo do resultado. Enquanto dura o bloqueio, o site só tenta de novo de tempos em tempos, em vez de a cada pedido.",
            "Avaliar inventário aceita o endereço com nome do perfil (steamcommunity.com/id/seu-nome, com ou sem /inventory no fim), além do endereço com número e do SteamID64. Se o nome não existir na Steam, a página diz que não achou esse perfil. Nada é guardado.",
        ],
    },
    {
        "data": "2026-12-08",
        "titulo": "O porquê da nota logo de cara",
        "itens": [
            "Página inicial: título novo, “Antes de comprar uma skin de Counter-Strike 2, entenda o preço dela”, e o destaque do dia mostra os 3 motivos que mais somaram pontos na nota, com um link para o porquê completo.",
            "Ao compartilhar o link de um item no Discord, WhatsApp ou X, a imagem de prévia mostra, além da nota e do preço, os 3 motivos da nota com os pontos de cada um. O desgaste do item fica numa linha própria, para o nome não ser cortado.",
            "Gráfico de preço e nota do item: no celular, os valores dos eixos ficaram do tamanho do texto (antes quase ilegíveis) e o gráfico usa a largura toda, sem faixas vazias em cima e embaixo.",
            "Página inicial no celular: a legenda “Cores da borda” abre dentro da tela (abria pela metade para fora). Numa busca com uma página só, somem os botões apagados de “Anterior” e “Próxima”.",
            "Guias: no celular, preço e nota ficam um sobre o outro e o nome do item cabe numa linha; a nota ganhou o anel colorido, como no resto do site. No alerta do item, o exemplo de preço usa vírgula.",
            "Nota mais justa em skins pouco negociadas: o motivo “abaixo do maior preço recente” usa o preço médio de cada dia, e não mais uma única compra fora da curva (a Desert Eagle Heat Treated aparecia “92% abaixo” por causa de 3 compras a R$ 77 num item de R$ 10). Muda 5 pontos em 24 itens.",
            "Quando os preços atrasam, o aviso da página inicial diz de que dia são os valores, sem adivinhar o motivo.",
            "Em \"Preço em outras lojas\", o \"visto há\" passa a contar da hora em que a loja mostrou o preço, e preço com mais de um dia e meio não aparece.",
            "A página de Privacidade explica a nova contagem de quantas pessoas diferentes usam o site por mês: sem cookie, sem guardar o endereço de internet, e tudo apagado na virada do mês, ficando só o número.",
        ],
    },
    {
        "data": "2026-12-07",
        "titulo": "Site em inglês e preços em dólar ou euro",
        "itens": [
            "Inglês: no botão de idioma e moeda do topo dá para trocar o idioma para English. O site inteiro já está em inglês, inclusive o “Por quê” da nota, o Método, o Glossário e as páginas da sua conta; só as anotações desta página “O que mudou” seguem em português. O site lembra a escolha.",
            "Preços em dólar ou euro, além de reais, escolhidos no mesmo botão do topo. A conversão usa a cotação do Banco Central e o site lembra a escolha. Encomenda, simulador e sua conta seguem em reais, como no Mercado da Steam no Brasil.",
            "Ícone novo na aba do navegador: o mesmo “lod out” em preto no branco, agora num quadrado de cantos retos.",
            "Botão de idioma e moeda redesenhado: mostra o idioma e a moeda com a bandeira (PT | BRL), no mesmo estilo da busca e do “Entrar com Steam”. As moedas aparecem pelo código (BRL, USD, EUR) em vez do símbolo. No celular, fica só a bandeira da moeda.",
            "Idioma e moeda ficam só no topo, também no celular; o rodapé ficou mais limpo.",
            "Quem usa o navegador em inglês vê, no alto da página, um aviso de que o site também está em inglês, com um botão para trocar e outro para continuar em português. Depois da escolha, o aviso não aparece mais.",
            "Em inglês, o desgaste (Field-Tested, Minimal Wear...) desce para a linha menor embaixo do nome, como em português, e o título da página inicial não corta mais “Counter-Strike 2” no hífen. No Ranking, “Rose” e “Fell” viraram “Moved up” e “Moved down”.",
            "Status no celular: some o aviso “deslize a tabela”, que aparecia mesmo com a tabela já em cartões.",
            "Mais contraste no número da aba de categoria escolhida e nos filtros de Recompensas. No teclado, o botão de idioma e moeda e o menu da conta fecham quando o foco sai deles com Tab.",
            "Página do item: quando uma loja parceira tem o item mais barato que o Mercado da Steam, o cartão do preço mostra esse valor logo abaixo, e um toque leva à comparação completa.",
            "Favoritos: quando uma loja parceira tem o item mais barato que o Mercado da Steam, o valor aparece embaixo do preço de hoje, com o link direto para a loja.",
            "Preço das lojas parceiras: junto do valor em reais aparece o preço original em dólar, que é como a loja cobra (na página do item, no cartão do preço e nos favoritos).",
            "Lojas parceiras: cada botão agora traz o símbolo da própria loja (o peixe da Skinport, o “D” verde da DMarket, o aperto de mão da Tradeit), na página do item, nos favoritos, no comparador e em Recompensas.",
            "Favoritos no celular: o “encomendar por” não passa mais por cima da coluna dos alertas e ficou do mesmo tamanho do texto ao redor.",
        ],
    },
    {
        "data": "2026-12-06",
        "titulo": "Preço em outras lojas",
        "itens": [
            "Página do item: o bloco das lojas parceiras agora mostra o menor anúncio visto em cada loja, já em reais e do mais barato ao mais caro, com o preço do Mercado da Steam ao lado para comparar.",
            "Página do item: o “Por quê” agora vem logo depois da nota. “Na sua conta”, o simulador e “Onde comprar” ficam depois da explicação.",
            "Itens sem nota ainda (adesivos e outros do catálogo): a imagem aparece inteira, numa moldura quadrada, em vez de sair cortada embaixo.",
            "Sua conta: quando a Steam não deixa ler o inventário, a página diz quando foi a última leitura que deu certo e lembra que dá para adicionar um item à mão.",
            "Novidades: “Arquivos conferidos” mostra a última vez que o site conferiu os arquivos do jogo, e não só a última vez em que algo mudou.",
            "Comparar: nome comprido quebra dentro da coluna em vez de passar da borda, e as imagens ficaram mais nítidas.",
            "Ícones das listas mais leves em telas de alta densidade, sem perder nitidez.",
            "No iPhone, iPad e Mac, o site usa a fonte do próprio sistema sem baixar outra, e as páginas abrem um pouco mais rápido.",
            "Como usar: a frequência de atualização dos preços foi corrigida, e no Mac o atalho da busca aparece como ⌘ K.",
            "Botão “Copiar oferta” com a mesma letra dos outros botões da página.",
            "Na sua conta, item anunciado mostra “Está anunciado” e “mudar preço” lado a lado, numa linha a menos.",
            "Com nome comprido, a nota do item fica junto da última palavra em vez de descer sozinha para a linha de baixo.",
            "Nos cartões da vitrine, a cor da raridade passou para a borda de baixo, e avisos como Risco médio ficam sobre a imagem para todos os cartões da fileira continuarem alinhados.",
            "Topo mais limpo e discreto: sem a marca no cabeçalho e com texto em cinza mais suave, sem brilho excessivo.",
            "Na página Status, a seção de últimas coletas mostra direto a barra visual, sem os textos extras em volta dela.",
            "No celular, a busca, o filtro e a sua foto no topo ficaram menores, com mais folga dentro da barra.",
            "Na vitrine, os cartões da mesma fileira têm a mesma altura: a linha de baixo, a coleção e o link da Steam ficam alinhados entre vizinhos.",
            "Ao abrir “ver mais” num cartão, a lista de motivos usa o mesmo tamanho de letra e não passa mais da borda no celular.",
            "Na página Status, o selo do topo virou só uma bolinha (verde quando os preços estão em dia, âmbar quando atrasados), no lugar da caixa verde “Operacional”. Passe o mouse ou toque nela para ler “Preços em dia” ou “Preços atrasados”.",
            "No Ranking, o nome do item segue o mesmo estilo da vitrine: separador fino e o desgaste numa linha mais clara embaixo.",
            "Página do item: o aviso “Fila grande e pouca venda” não aparece mais em item que vende muito (com 50 vendas ou mais no dia, não é pouca venda, mesmo com uma fila enorme).",
            "Simulador do item: “Na frente da fila” e a explicação ao lado agora têm um separador, em vez de parecerem uma frase só.",
            "Rodapé: o “N online” perdeu a caixinha e ficou só com o ponto verde e o número, no mesmo jeito do selo do Status.",
            "Busca em modo lista: “sem nota ainda” não invade mais a coluna ao lado; virou um texto discreto que cabe na coluna Nota.",
            "Celular: no destaque do dia, a imagem do item não cobre mais o motivo da nota quando ele ocupa duas linhas.",
            "Celular: “Counter-Strike 2” não quebra mais no meio (“Counter-” numa linha e “Strike 2” na outra) no Sobre, nas Perguntas frequentes, nas Novidades e no rodapé.",
            "Método: “Dois achados do histórico” perdeu a moldura que deixava o título fora do cartão e um espaço vazio em cima; a lista “O que a nota mede” usa a largura toda do cartão no celular.",
            "“Por quê” da nota (no item e no exemplo do Método): sem a moldura dupla em volta das linhas, e a linha da nota final não fica mais cortada embaixo.",
            "Celular: na página do item, a imagem aparece inteira (antes a base da caixa ou da arma saía cortada) e ganhou um respiro abaixo dos botões.",
            "Nesta página: cada dia mostra as 5 primeiras mudanças, e o resto abre em “Mais N mudanças neste dia”. No celular ela ficou quase 4 vezes mais curta.",
        ],
    },
    {
        "data": "2026-12-05",
        "titulo": "Menu da conta no topo",
        "itens": [
            "Quem entrou com a Steam agora tem um menu na foto do topo: Inventário, Favoritos, Histórico, Recompensas e, por último, Sair. O botão de sair separado, ao lado da foto, saiu, para ninguém sair sem querer.",
            "No Mac, o botão Buscar mostra o atalho certo (⌘ K) em vez de Ctrl K.",
            "A página Status ficou mais curta: menos texto sobre a coleta e sem o gráfico de visitas.",
            "Os links para o código do site (Sugerir melhoria e Código aberto) saíram do rodapé, do Sobre e das perguntas frequentes.",
            "Ao rolar a página, o topo ganha uma sombra leve e um fundo sólido; antes o texto da página aparecia fraco por trás dele.",
            "No tablet (iPad em pé, celular deitado ou janela estreita), o topo cabe numa linha só: o menu deixou de ficar sozinho numa segunda linha embaixo. Para caber, os filtros mostram só o ícone, e a busca também quando a tela é mais estreita.",
            "No celular, o topo não fica mais para trás quando você rola a página: ele sai da frente ao descer e volta ao subir, com a busca e a conta à mão. No tablet, ele fica sempre visível.",
            "Nome de conta comprido não empurra mais a conta para uma segunda linha no topo: o nome é cortado com reticências e aparece inteiro ao passar o mouse e no menu da conta.",
            "O menu da conta mostra no alto com qual conta você está conectado, útil no celular, onde aparece só a foto. Nome comprido aparece inteiro ali, em até duas linhas.",
            "Ícones novos em todo o site, no estilo dos ícones do iPhone. Na barra de baixo do celular e no menu da conta, o ícone da página aberta aparece cheio, e a estrela fica cheia quando o item está nos favoritos.",
            "No iPhone, iPad e Mac, o texto do site agora usa a fonte do próprio aparelho, a mesma dos apps da Apple. No Windows e no Android continua a fonte de antes, a mais parecida com ela.",
            "Marca nova: a etiqueta branca com \"lodout\", desenhada pelo criador do site. Ela aparece no topo, no rodapé, na prévia ao compartilhar um link e no ícone da aba e do celular, onde vira \"lod\" em cima e \"out\" embaixo para dar para ler mesmo pequena.",
            "Topo no computador mais arejado: mais espaço em volta da marca, menu no estilo do topo do site da Apple (letra fina, mais espaço entre os itens e, em vez do fundo cinza, as letras da página atual e do item sob o mouse brilham) e busca e conta mais separadas.",
            "A aba da página inicial agora mostra só \"Lodout\".",
            "Topo no computador mais baixo, da altura do topo do site da Apple, com a marca e os botões um pouco menores.",
            "O Método não tem mais a seção sobre de onde vêm os preços.",
            "Os números das abas, das datas e dos pontos da nota agora usam a mesma fonte do resto do texto, em vez da fonte de máquina de escrever.",
            "Na sua conta, todos os botões da linha do item têm a mesma cara: \"Está anunciado\" fica azul quando marcado, \"remover\" fica em vermelho e o preço para lucrar a sua meta ganha destaque azul.",
            "A sua foto da Steam no topo e na conta ficou nítida: o site agora a reduz ao tamanho certo antes de mostrar.",
            "Status mais simples: mostra quando os preços foram e serão atualizados, se a última coleta deu certo e quais itens ficaram sem preço, sem os detalhes técnicos de como a coleta funciona.",
            "Ícone da aba e dos favoritos do navegador: a etiqueta com \"lod\" e \"out\" agora ocupa o ícone inteiro, mais quadrada e com letras maiores, igual ao avatar do grupo do Lodout na Steam, e fica mais fácil de ler no tamanho pequeno.",
            "Mais de 13 mil itens ainda sem nota, com preço parado desde o fim de novembro, voltam a ter preço atualizado todo dia: o preço de venda das últimas 24 horas. A página do item diz quando é esse o preço. As notas não mudam.",
            "Favoritos: no alto da página aparece o que mudou desde a sua última visita (nota que andou 5 pontos ou mais, preço que andou 5% ou mais e alerta que disparou). Enquanto você não abre a página, o menu da conta mostra um ponto azul e o número de favoritos com novidade. Funciona sem Discord.",
            "Favoritos: novo quadro “Seus favoritos nos últimos 7 dias”, com a nota de uma semana atrás ao lado da de hoje e quanto o menor anúncio subiu ou caiu, os que mais mudaram primeiro.",
            "Alertas no Discord: agora chegam depois de cada coleta, mesmo sem você abrir o site (antes só saíam quando você abria Favoritos). Cada alerta avisa uma vez, quando passa a disparar, e não se repete enquanto continuar disparado.",
            "Minha conta e Recompensas: a patente da conta aparece ao lado do nome em Minha conta com atalho direto para as bordas, a aba Recompensas usa o ícone de presente igual ao menu e as abas da conta no celular ficam alinhadas nas quatro telas.",
            "Recompensas: o resumo agora indica qual é a próxima patente e quantas bordas faltam, os cartões bloqueados trazem atalho direto para a página que desbloqueia cada conquista e há filtro rápido entre Todas, Desbloqueadas e Bloqueadas.",
            "Comparar, Como usar e FAQ: o rodapé fica ancorado na base da tela mesmo em páginas curtas, o estado vazio de Comparar explica como adicionar itens pela ficha do item, o guia Como usar passou a incluir Recompensas e as respostas do FAQ aproveitam melhor a largura dos cartões.",
            "Comparar: agora dá para buscar e adicionar até 3 itens direto na própria página de comparação, além do atalho de um clique “Comparar Top 3 de hoje” quando ainda não há nenhum item selecionado.",
            "Polimento geral: foto da conta no topo carrega sem piscar na troca de página, a linha total do extrato “Por quê” na ficha do item alinha com os demais fatores e parâmetros técnicos em /api e /privacidade não quebram no meio no celular.",
            "Recompensas e Histórico: o cartão de Recompensas agora exibe a trilha completa das 6 patentes (de Recruta até Elite Lodout), e o Histórico de vendas ganhou uma faixa de resumo com lucro líquido, total recebido, total pago e vendas no lucro.",
            "Histórico e Favoritos: o Histórico de vendas agora permite buscar por nome, ordenar por data, lucro ou valor recebido e filtrar entre vendas no lucro ou no prejuízo; nos Favoritos, quem acompanha dois ou mais itens com nota ganhou um atalho direto para compará-los lado a lado.",
            "Destaque do dia: ajustado o tamanho do título e o separador “|” para nomes mais longos caberem limpos sem derrubar a barra vertical em cima do desgaste.",
        ],
    },
    {
        "data": "2026-12-04",
        "titulo": "Mais fácil de achar no Google",
        "itens": [
            "Os itens do Mercado que ainda não têm nota, com preço dos últimos 30 dias, agora aparecem para os buscadores, com a data do preço. Item com preço parado há mais tempo fica de fora.",
            "Nos resultados de busca, a página de um item pode mostrar o preço do Mercado da Steam, mas só quando o preço é do dia.",
            "Corrigido: o endereço de itens com “&” no nome (como a Dreams & Nightmares Case) saía errado para os buscadores.",
            "Página de um item ainda sem nota: diz quanto o menor anúncio subiu ou caiu na última semana.",
            "Os ícones das listas carregam numa versão menor em telas comuns, deixando o Ranking mais leve.",
            "Para buscadores, o preço só aparece como oferta quando é do dia; itens com preço guardado de outra fonte não aparecem como oferta.",
            "Minha conta: a coluna “Venda por” voltou a mostrar “Sem prejuízo” e “Lucrar X%” um embaixo do outro, dentro da tabela (o segundo preço saía para fora e os textos se sobrepunham). No celular, o resumo volta a ficar em 2 × 2, sem valores um em cima do outro.",
            "Cartões da página inicial: o motivo da nota ganhou espaço dentro da moldura (o texto encostava na borda).",
            "Página inicial: “Próxima atualização” usa a mesma fonte do resto da linha de status.",
            "Status: “Última atualização do Top 20” passou a contar também a coleta completa (dizia “há 13 h” com a coleta de 7 h atrás); saíram os textos da época em que a coleta era direto na Steam (“andou mais devagar… pausas da Steam”), a cobertura não aparece mais repetida e as frases usam a fonte do texto.",
            "Barra do topo: “Buscar” e “Filtros” voltaram a ficar dentro de uma só moldura, alinhados (os botões vazavam acima e abaixo, com borda dupla).",
            "Cartões e Lista: o “ver mais” dos motivos abre como uma lista simples, sem uma caixa dentro da outra.",
            "Ranking, Lista e Minha conta: os ícones pequenos ganharam um fundo mais claro no centro, e as armas escuras não somem mais no quadro.",
            "Página do item: uma linha nova mostra quantas vendas houve nas últimas 24 h, ao lado de quantas encomendas estão esperando e quantos anúncios existem agora. Quando a fila é grande e quase ninguém vende, aparece o aviso “Fila grande e pouca venda”. A nota não mudou.",
            "Busca: nomes em português de facas e luvas funcionam, como “faca borboleta”, “baioneta”, “canivete”, “luvas esportivas” e “luvas de motorista”. O “de” no meio da busca não atrapalha mais.",
            "Celular: no Ranking, a linha inteira de “O que mudou no Top 20” abre o item (antes, só o nome); os rótulos Caixa/Cápsula, Risco e Liquidez do item ficaram mais fáceis de tocar. O endereço /mudancas leva a esta página.",
            "Corrigido: na página inicial e na página do item, o nome do item em destaque às vezes aparecia com pedaços de código na frente (como “| death-by-kitty-(pouco-usada)-titulo”).",
            "Busca: mais palavras em português funcionam, como “adesivo holográfico”, “adesivo dourado”, “brilhante”, “faca de caça”, “luvas de esporte”, “AWP dragão” e “kit de música”. Escrever “estatrak” ou “stattrack” também acha os itens StatTrak™.",
            "Página do item: na linha de vendas do dia, “encomendas” e o aviso “Fila grande e pouca venda” levam ao Glossário, que ganhou uma explicação desse aviso.",
            "Minha conta: no computador, o preço de hoje fica numa linha só (“R$ 43,50 cada”), e as ações de um item fora do inventário seguem sempre a mesma ordem: “Está anunciado” em cima, “Vendi” e “remover” embaixo.",
            "Barra do topo: “Conta” não encosta mais na borda quando não há foto da Steam, e “Conta”, “Sair” e “Entrar com Steam” têm a mesma altura e os mesmos cantos de “Buscar” e “Filtros”.",
            "Minha conta: no celular, sumiu o espaço vazio enorme entre “Minha conta” e “Abrir na Steam”; no computador, as abas Inventário, Favoritos e Histórico ficaram mais perto do título.",
            "Página inicial: “Ordenar por” fica ao lado de Vitrine e Lista, e “Cores da borda” tem a mesma altura e o mesmo formato desses botões.",
            "Menu do topo: a página atual aparece num botão do mesmo formato da busca, em vez de um bloco que encostava no alto da tela. No destaque do dia, passar o mouse no nome não sublinha mais o título inteiro.",
            "Topo do site, mais arrumado: o menu começa logo depois da marca, com as palavras mais próximas, e fica no mesmo lugar com ou sem login. Busca, conta, “Entrar” e “Sair” têm o mesmo fundo, a mesma letra e, no celular, a mesma altura; a busca fica junto da conta em vez de solta no meio. Em telas médias (entre tablet e notebook) o “Status” não cai mais sozinho para uma segunda linha, e no celular estreito a conta não desce para baixo da marca. Navegando pelo teclado, o destaque do item do menu segue o formato dele.",
        ],
    },
    {
        "data": "2026-12-01",
        "titulo": "Preços completos de novo, e um site mais fácil de usar",
        "itens": [
            "Os dados do Mercado voltam a chegar completos: quantas encomendas existem e quantas vendas houve no dia. “Mais gente querendo comprar”, “Vende muito perto do que tem à venda” e “Muito negociado” voltam para a nota, e as cápsulas de adesivo voltam a ter preço novo.",
            "As notas ficam, em média, mais altas que as de 30/11 e o Top 20 muda bastante: vários itens chegam perto da nota máxima e aparecem desgastes diferentes do mesmo skin. A fórmula da nota não mudou; estamos medindo se o topo está exagerado antes de mexer nela.",
            "Alguns itens raros (algumas facas e luvas, e a M4A4 Howl) não vêm nessa fonte: ficam com o último preço, marcado, e fora do Top 20.",
            "No celular, os alvos de toque ficaram maiores: as abas de categoria da página inicial, o “recolher” do porquê da nota e o botão de fechar a busca rápida agora têm pelo menos 44 pixels de altura, o tamanho recomendado para o dedo.",
            "Leitores de tela e comandos de voz: o botão de busca do topo se chama “Buscar skin ou caixa” (o “Ctrl K” não entra mais no nome), o botão de filtros se chama “Filtros”, sem o número de filtros ativos no nome, e os botões “recolher” da lista têm nome próprio. Antes, o nome anunciado não correspondia ao texto que aparece na tela.",
            "Página inicial: no ranking por nota, cada skin aparece uma vez só, na sua melhor variante — quatro desgastes da mesma AK-47 não ocupam mais quatro vagas do Top 20. A nota de cada item não mudou. Busca, filtros de desgaste ou versão e ordem por preço continuam mostrando todas as variantes.",
            "Leitores de tela: a conta da nota na página do item passa a anunciar os pontos com a marcação ARIA correta, e o aviso de “nenhum item com esse filtro” na conta não confunde mais a estrutura da tabela.",
            "O Top 20 volta a ficar fresco entre as coletas diárias: a cada 6 horas, os preços e as encomendas dos 20 itens são renovados.",
            "Status: a página agora mostra quantos itens vieram com preço novo na última coleta e quantos ficaram de fora.",
            "Busca: item sem nota que passa de 30 dias sem atualização de preço deixa de aparecer nos resultados, em vez de ficar com preço velho para sempre. Ele volta sozinho quando a fonte voltar a cobri-lo, e a página dele continua abrindo, com a data do preço.",
            "Itens novos voltam a entrar na busca: como a varredura da Steam continua bloqueada, o catálogo agora recebe itens novos pelo mesmo serviço que traz os preços do dia. Eles chegam com a data do preço e, por enquanto, sem imagem; o que não tiver como saber a categoria fica de fora em vez de aparecer na aba errada.",
            "Busca e filtros: os itens sem nota agora dizem de quando é o preço (“Preço do dia” ou “Preço atualizado há 5 dias”), em vez de sempre “Preço do dia”. Parte do catálogo está sem atualização desde 27/11, porque a Steam bloqueia a varredura que o alimentava.",
            "Filtros aplicados: cada chip (“Preço máximo: R$ 100,00 ×”) agora se chama pelo texto que aparece na tela, seguido de “remover filtro”. Antes o leitor de tela anunciava outro nome (“Remover preço máximo”), e quem usa comando de voz não conseguia mirar o chip pelo texto visível.",
            "Endereços antigos continuam funcionando: /pricing e /como-funciona levam ao Método, e /simulador leva à página inicial.",
            "Busca na página inicial: quando você digita o nome de um item, os itens “sem nota ainda” agora começam pelo nome exato que você digitou, e não pelo item com mais anúncios.",
        ],
    },
    {
        "data": "2026-11-30",
        "titulo": "Preços voltam a atualizar, por outra fonte",
        "itens": [
            "Desde 28/11, a Steam recusa as consultas vindas do servidor do Lodout, e os preços pararam. Agora eles chegam do Mercado da Steam por outra fonte, uma vez por dia e com algumas horas de atraso.",
            "Essa fonte não traz quantas encomendas existem nem quantas vendas houve: “Mais gente querendo comprar”, “Vende muito perto do que tem à venda” e “Muito negociado” ficam fora da nota por enquanto. As notas ficaram mais baixas em média, e o Top 20 mudou bastante; não compare uma nota de hoje com uma de antes de 30/11. O Método explica.",
            "Cápsulas de adesivo e alguns itens raros não vêm nessa fonte: ficam com o último preço da Steam, marcado como “Preço anterior”, e fora do Top 20.",
            "Busca do Mercado inteiro: os preços dos itens sem nota, parados desde 23/11, voltam a ser atualizados uma vez por dia, pela mesma fonte.",
            "Mais itens com nota com o tempo: o site passou a guardar o preço diário de todo o Mercado. Um item que ainda não tem nota ganha uma quando junta 30 dias de histórico.",
            "Página do item: “coletado há…” passou a dizer quando o preço foi pego na Steam (algumas horas antes), e não quando o site o recebeu.",
            "Nova logomarca e ícone da aba: um anel cobalto em volta do L branco (como o anel das notas do site) ao lado de “Lodout” no topo, no rodapé, no ícone do celular e na imagem de compartilhamento.",
        ],
    },
    {
        "data": "2026-11-29",
        "titulo": "Termos explicados na página do item",
        "itens": [
            "Página do item: “Caixa/Cápsula”, “Risco” e “Liquidez” levam à explicação no Glossário; no simulador, “encomenda” e “Taxa da Steam” também, e “Venda mínima” diz o que é (o preço para vender sem prejuízo, já com a taxa).",
            "Página inicial: com a coleta atrasada, a linha de status não promete mais “Próxima atualização: a qualquer momento”; a faixa amarela explica o atraso.",
            "Busca com erro de digitação: quando nada aparece, o site sugere a palavra certa (“asimov” → “Você quis dizer “asiimov”?”), e a busca rápida (Ctrl+K) já mostra os itens da palavra corrigida.",
            "Minha conta: ao adicionar um item à mão com um nome que não existe no Mercado, o site avisa na hora que ele vai ficar sem preço e sugere o nome certo (por exemplo, “AWP | Asimov” → “AWP | Asiimov”, no mesmo desgaste).",
            "Minha conta → Baixar meus dados: a cópia (.json) passou a trazer também o endereço do alerta do Discord que você cadastrou, os alertas já enviados e a última atualização do inventário, como a página de Privacidade promete (“tudo o que guardamos”).",
            "Glossário: “Preço típico” agora avisa que, desde 22/11, não entra mais na nota.",
            "Simular compra: a sugestão de encomenda diz de quando é a fila (“há 1 dia”) e, com a coleta atrasada, avisa para conferir a maior encomenda na Steam antes de encomendar. Comparar também diz de quando são os dados.",
            "Minha conta e Favoritos: dizem de quando são os preços (“Preços coletados há 1 dia”) e avisam quando a coleta está atrasada — antes, sem o inventário lido, “Vale hoje” aparecia sem data.",
            "Alertas dos Favoritos (no site e no Discord): preços com ponto de milhar (“R$ 1.307,33”) e a queda escrita como “Caiu 12,8% desde que você começou a acompanhar (era R$ 1.500,00)” — antes saía “Caiu -12.8% … (1500.00)”.",
            "Página de caixa aposentada: “Aposentada há 2,3 anos” com vírgula (saía “2.3 anos”), contando o dia pelo horário do Brasil.",
            "Minha conta: digitar um valor pago com ponto decimal (como “10.50”) não vira mais “1050,00” ao salvar, o atalho “/” foca o filtro do inventário sem abrir a busca do topo ao mesmo tempo, e clicar duas vezes em “desfazer venda” no Histórico não duplica o item na conta.",
            "Minha conta: ao anunciar ou receber de volta apenas parte das unidades de um item com valor pago, a sincronização mantém o que ficou no inventário separado do que está fora; itens adicionados à mão também não escondem mais os lotes sincronizados da Steam.",
            "Favoritos e alertas no Discord: vários alertas disparados ao mesmo tempo chegam agrupados em uma única mensagem, sem atrasar o carregamento da página.",
            "Página inicial e notas: navegar entre páginas ou filtros não apaga mais as notas lembradas da sua última visita; o cálculo da diferença entre compra e venda e o aviso de subida rápida em 30 dias ficaram mais precisos e alinhados entre o selo de risco e a nota.",
            "Página do item: o “Por quê” mostra a conta inteira da nota — ponto de partida 50, os pontos de cada fator e o total que dá a nota de hoje. O Método explica a mesma conta.",
            "Simular compra: quando a última coleta não trouxe a fila de encomendas, o campo começa vazio e o lucro só aparece depois que você digita uma oferta (antes vinha um valor inventado e o lucro em verde).",
            "Ranking: no lugar de “sem dado”, a coluna da encomenda diz o motivo e leva à fila na Steam (“conferir na Steam”), ou avisa quando a maior encomenda já chega ao preço de hoje. “0 dias” no Top 20 virou “nenhum dia”, e “O que mudou no Top 20” mostra as datas comparadas quando o Top 20 não foi atualizado hoje.",
            "Comparar: a linha “Tendência” virou “Preço desde a coleta anterior” e mostra quanto subiu ou caiu, para não parecer que contradiz a tendência de 7 dias da página do item.",
            "Página inicial mais enxuta: sem a etiqueta em cima do título, a abertura em duas frases e o “Destaque do dia” embaixo do nome do item. Nas categorias, ficam à vista “Todas” e as três maiores; as outras estão em “Mais categorias”. No celular, a vitrine volta a mostrar dois cartões por linha.",
            "Acabamento: a busca rápida (Ctrl+K) mostra a nota no mesmo anel do resto do site (era uma pílula “Nota 82”) e “Sem nota” no lugar de “Catálogo”; a primeira linha da lista, a linha do histórico sem tendência e o destaque do Comparar deixaram de usar o azul dos botões; o selo “Descontinuada” quebra a linha em vez de ser cortado; na página do item, o botão que copia o nome diz “Copiar nome”.",
            "Página do item: o medidor de Liquidez voltou a acender as barras (“Líquida” aparecia com as quatro apagadas); quando nenhum fator mexe na nota, o “Por quê” mostra a conta mesmo assim e diz o motivo (normalmente, a coleta não trouxe a fila de encomendas).",
            "Ranking: quando a nota de hoje ficou só no ponto de partida, a coluna diz “sem fatores”; “O que mudou no Top 20” mostra a hora quando as duas atualizações comparadas são do mesmo dia, e explica por que um item pode estar nessa lista e não na de cima.",
            "Página inicial: com a coleta atrasada, o destaque diz de que dia é a nota (“Destaque de 27/11, a última coleta”). Títulos não quebram mais palavras com hífen no celular.",
            "Status: abre com uma frase que conta a situação (“Os preços do site foram atualizados pela última vez há 2 dias. Na última tentativa, a Steam recusou as consultas…”), mostra a coleta antes das visitas (agora em cinza), conta certo os itens sem preço novo (a lista mostra os primeiros 40) e explica o ritmo em palavras (“andou 2 vezes mais devagar que o normal”).",
            "Simular compra sem fila: o controle deslizante só aparece depois que você digita um valor, e o exemplo do campo fica na faixa do preço do item.",
            "Celular: o botão de voltar ao topo aparece só quando você rola para cima (rolando para baixo, ele cobria a estrela dos cartões); no Ranking, “sem nota hoje” fica no canto do cartão sem desmontar a linha; “Copiar nome” cabe numa linha; o selo “Descontinuada” quebra entre palavras, nunca no meio.",
            "Ranking com a coleta bloqueada: “sem fatores” aparece também no computador (só aparecia no celular, e lá passava da borda do cartão), e quando a maioria das saídas do Top 20 vem de itens sem fatores, um aviso diz que essas mudanças vêm da falta de dado, não do mercado. As datas comparadas ficam na mesma ordem no título e no texto.",
            "Lista da página inicial: a tabela cabe na coluna (passava 100 px e, em telas de 1024 px, rolava a página de lado); o nome da caixa fica em texto comum e o selo só diz “Descontinuada · 2019”, sem partir a palavra.",
            "Página do item: quando a fila de encomendas veio de outro desgaste do mesmo skin, o “Por quê” diz isso ao lado do fator, e o simulador também.",
            "Idade dos dados com as horas até 3 dias (“há 1 dia e 23 h”, em vez de “há 1 dia” para 47 h). Itens de risco alto ficam “fora da lista” (dizia “ocultos”, que é também o nome de uma raridade); na busca rápida, “Sem nota hoje”. Em Novidades, item sem nome público não mostra mais o código interno do jogo.",
            "Novidades: os resumos das notas da Steam não colam mais o fim de um item no começo do próximo (“updatesStability” vira “updates · Stability”), e “improvements:Added” ganha espaço depois dos dois-pontos.",
            "Leitura: a abertura da página inicial, o exemplo do Método e os resumos de Novidades ficam com no máximo ~75 letras por linha, e itens curtos (Como usar, FAQ) não terminam com uma palavra sozinha na última linha.",
            "Página não encontrada: a busca virou um campo com o botão ao lado, sem o cartão vazio e o “Buscar” repetido. Minha conta com a letra ampliada (200%): os cartões do topo crescem junto e não cortam mais os valores nem as frases de apoio.",
            "Novo visual Cobalto & Grafite: fundo grafite-aço escuro e acento azul-cobalto em todo o site (incluindo cartões de compartilhamento e barra do aplicativo), pensados para leitura mais limpa de tabelas, notas e preços.",
        ],
    },
    {
        "data": "2026-11-28",
        "titulo": "Imagens dos itens na Minha conta",
        "itens": [
            "Minha conta e Favoritos: a imagem das armas não aparece mais com um losango (◇) por cima; ele só aparece quando o item está sem imagem.",
            "Ranking: a nota média em períodos longos (90 dias e 1 ano) agora dá o mesmo peso para cada dia do calendário, evitando que dias mais recentes com mais coletas puxem o resultado.",
            "Minha conta e Favoritos: itens cujo nome tem barra (“/”) agora podem ser editados, separados, juntados e removidos normalmente; salvar vários valores pagos em sequência ou durante a atualização do inventário não perde mais edições, e o botão “Atualizar agora” não fica travado se uma atualização anterior for interrompida.",
            "Ranking: o nome do item aparece inteiro, quebrando em duas linhas quando é longo, para dar para ver o desgaste (antes era cortado com reticências).",
            "Ranking no celular: o anel do canto de cada cartão agora diz “hoje”, para não confundir com a nota média; sem nota na última coleta, aparece “sem nota hoje” em vez de um traço.",
            "Página inicial: na primeira visita, o texto não pula mais de lugar quando as letras do site terminam de carregar, e as páginas carregam um arquivo de fonte a menos.",
            "Página inicial: com a coleta atrasada, o ponto de status para de piscar (piscar dava a ideia de dado ao vivo), e o texto “desde a última coleta” ficou mais legível.",
            "Página inicial: o aviso de atraso aparece uma vez só (na faixa amarela), em vez de três. A linha de cima agora diz “coleta completa há X h” e o rodapé, “última atualização”: o rodapé conta também a atualização rápida do Top 20, por isso pode mostrar um horário mais recente.",
            "Filtros: quem abre os filtros pelo teclado agora cai direto no painel (antes precisava passar por cerca de 15 links); ao fechar com Esc, volta para o botão.",
            "Simular compra: com um valor que não dá para calcular (vazio, zero ou letras), aparece “Valor inválido” e o botão de copiar fica desligado, em vez de continuar mostrando o resultado do valor anterior.",
            "Ranking: em “O que mudou”, o nome do item aparece inteiro também em celulares pequenos.",
            "Compartilhar: Ranking, Método, FAQ, Glossário e as outras páginas agora têm título e descrição próprios na prévia do WhatsApp e das redes.",
            "Leitores de tela: os links “Steam” da vitrine dizem de qual item são, e os avisos de comparar usam “para” em vez de “pra”.",
            "Novidades: as notas de atualização da Valve apareciam com os itens colados (“…out of reachFixed some…”); agora cada item vem separado por “·”.",
            "Ranking, lista, Minha conta e Favoritos: as imagens pequenas dos itens carregam numa versão menor, do tamanho em que aparecem (o Ranking baixa cerca de 270 KB a menos).",
            "Alto contraste do Windows: a categoria, o período e a visualização escolhidos ficam marcados (antes pareciam iguais aos outros), e o botão “Ver no Mercado da Steam” ganhou contorno.",
            "Tablet e janela estreita do computador: o topo não quebra mais em três linhas (o “Status” ficava sozinho embaixo); agora são duas linhas arrumadas, e de 881 px em diante uma só.",
            "Status: o selo do topo diz “Coleta atrasada”, em amarelo, quando os preços estão atrasados (antes dizia “Operacional” sempre).",
            "App instalado sem internet: em vez do erro do navegador, aparece uma página do Lodout explicando que os preços precisam de conexão (o site continua sem guardar preços no aparelho, para não mostrar valor antigo).",
            "Leitores de tela: os anúncios da Valve em Novidades, que vêm em inglês, agora são lidos com a pronúncia do inglês.",
            "Mudanças: os itens antigos desta página passaram a seguir as regras de escrita do site (“para” em vez de “pra”, “Counter-Strike 2” por extenso). Citações de títulos e nomes antigos ficaram como eram.",
        ],
    },
    {
        "data": "2026-11-27",
        "titulo": "Letras mais uniformes",
        "itens": [
            "Minha conta no computador: a tabela do inventário não passa mais da borda dos outros quadros quando um item tem nome longo; o nome do item aparece sempre inteiro, quebrando em duas linhas quando é longo.",
            "Busca rápida (Ctrl+K ou /) e o botão Filtros no topo agora funcionam em todas as páginas do site (Ranking, Método, Status, FAQ, Minha conta etc.), com cores por faixa de nota e sem interferir em atalhos do navegador como Ctrl+F.",
            "Minha conta e Favoritos agora usam primeiro o preço mais recente em reais da coleta; editar ou apagar o preço-alvo de um favorito passa a atualizar o alerta na hora, limpar um valor pago não preenche mais “0,00” por engano e a barra “Quero lucrar” calcula o percentual considerando a quantidade de unidades.",
            "Busca do site mais precisa: as sugestões enquanto você digita agora aceitam “OR” (como na página inicial), mostram primeiro o item de nome exato mesmo quando ele está só no catálogo, encontram facas e luvas como Karambit, Bayonet, Shadow Daggers e Hand Wraps ao buscar por “faca” ou “luva”, e tratam símbolos como “%” e “_” como texto normal.",
            "Página inicial um pouco mais leve: no computador, as imagens dos cartões vêm no tamanho em que aparecem (cerca de metade do peso), e o arquivo de estilos do site ficou menor.",
            "Busca no celular: os botões de fechar (agora um “×”) e de Filtros não ficam mais fora da tela, o nome do item aparece em até duas linhas e os atalhos de teclado só aparecem no computador. No teclado, o Tab fica dentro da busca aberta. Textos claros demais sobre fundo laranja ou escuro (página atual da lista, aba ativa, “recebe R$ … depois da taxa”) ficaram mais legíveis.",
            "Celular: a página da API não arrasta mais para o lado em telas pequenas, o link “API” do rodapé ficou mais fácil de tocar e as barras de arrastar (oferta no Simular compra e “Quero lucrar” na conta) ganharam uma área de toque maior.",
            "Os últimos textos pequenos que sobravam (rótulos dos Filtros, título da Minha conta, aviso “informe quanto pagou” no celular) também entraram na escala, e o site agora confere sozinho que nenhum tamanho novo fuja dela.",
            "Minha conta na mesma escala de letras: botões das linhas, etiquetas, cabeçalhos da tabela e contadores dos filtros ficaram um pouco maiores e mais fáceis de ler (nada ficou abaixo de 12px).",
            "Método, FAQ e Glossário com o texto no tamanho normal do site, mais fácil de ler; no Status, rótulos e tabela um pouco mais legíveis, e o gráfico de visitas não encavala mais as duas últimas datas.",
            "Ranking e página do item na mesma escala de letras: os valores do topo do item (preço, caixa, risco, liquidez), os títulos dos blocos do Ranking e a descrição embaixo do título das páginas ficaram um pouco maiores; os rótulos pequenos, um pouco mais legíveis.",
            "Tamanhos de letra mais uniformes na página inicial: os textos pequenos (contagem das abas, “ver mais”, coleção, “Destaque do dia”) seguem a mesma escala do resto do site, e o texto de apresentação ficou do tamanho do texto normal, mais fácil de ler.",
        ],
    },
    {
        "data": "2026-11-26",
        "titulo": "Coleta mais transparente",
        "itens": [
            "A imagem que aparece ao compartilhar um link do Lodout (WhatsApp, Discord etc.) também saiu da fonte de código: nota, preço e endereço usam a mesma fonte do site.",
            "Tabela de “Minha conta” mais limpa: a nota agora fica ao lado do nome do item, os botões de cada linha (Está anunciado, mudar preço, Vendi, juntar lotes e remover) seguem o mesmo desenho e altura, os campos de “Você pagou” têm a mesma largura e “Venda por” destaca o preço da meta mantendo o preço sem prejuízo mais discreto.",
            "Ranking no celular: a lista cabia mal na tela e os cartões cortavam na direita (a nota de hoje ficava escondida). Agora cada cartão cabe inteiro na tela, com a nota de hoje à vista, e o que não cabe desce de linha.",
            "Números mais fáceis de ler: preços, notas e variações saíram da fonte de código (de letras todas da mesma largura) e passaram para a fonte do texto, com os algarismos alinhados em coluna. Textos como o nome da caixa, o risco e a liquidez também voltaram para a fonte normal.",
            "Nova página Como usar o Lodout: em 4 passos, como achar um item, ler a nota e o porquê, usar a encomenda sugerida e acompanhar o seu inventário. Ela aparece no topo da página inicial (“Novo aqui? Veja como usar o Lodout”) e no rodapé, em Entenda.",
            "Status: agora diz quantas coletas terminaram com todos os itens e sem pausa da Steam, além da contagem de coletas que trouxeram preço novo. Antes as duas situações apareciam juntas.",
            "Status e dados de saúde do site: passam a mostrar quando uma coleta foi interrompida por bloqueio da Steam e quantas das últimas rodadas do Top 20 não completaram.",
            "Se o site precisar reiniciar no meio de uma coleta, as pausas da Steam já contadas continuam valendo na contagem daquela coleta.",
            "Quando uma atualização do catálogo pula categorias por falha na busca, a próxima recomeça justamente onde parou, em vez de refazer as categorias que já tinham sido coletadas.",
            "As falhas de busca no catálogo agora guardam um trecho da resposta da Steam e a quantidade de itens esperada na categoria, para diagnosticar o problema mesmo depois de reiniciar o site.",
            "Os dados de saúde do site passam a informar quando começou a última atualização do catálogo, para acompanhar a volta em andamento sem confundir com a anterior.",
            "O ícone do aplicativo passa a usar a logomarca completa em todos os tamanhos; o ícone da aba continua com a letra inicial.",
            "Na “Minha conta”, os quatro cartões do topo ficam com a mesma altura, os valores passam a usar a mesma fonte de números dos preços e as linhas de apoio ficam mais curtas.",
            "A lista do inventário ficou mais compacta: o nome do item vai numa linha só (o nome completo aparece ao passar o mouse), os detalhes ficam juntos e os números não quebram. Os filtros ganharam pílulas mais enxutas, com destaque só para o filtro escolhido.",
            "A imagem que aparece ao compartilhar o site agora usa a logomarca oficial escura, sem o símbolo de marca registrada, com título em Outfit e dados em Geist Mono sobre o fundo escuro.",
            "Os cartões da vitrine ganharam a mesma régua de espaçamento entre a imagem, o nome, o motivo, o preço e a nota; a etiqueta de baixo não encosta na borda e o preço não quebra no meio.",
        ],
    },
    {
        "data": "2026-11-25",
        "titulo": "Coleta com menos itens extras",
        "itens": [
            "A coleta de preços voltou a acompanhar menos itens extras (cerca de 283 no total, antes 383). Nos últimos dias a Steam pediu pausa em várias coletas: alguns preços ficaram da coleta anterior e uma rodada do Top 20 ficou incompleta. Vamos acompanhar se a coleta completa passa a terminar mais vezes.",
            "Quando a busca do catálogo não encontra mais itens numa posição, o site para de insistir nela e segue com as outras categorias. Antes, essa posição podia travar a atualização do catálogo inteiro.",
            "Se várias categorias ficam sem acesso na mesma atualização, o site não conta essa rodada como concluída e avisa quem cuida do Lodout. Antes, uma rodada em que quase nada foi coletado aparecia como se tivesse dado certo.",
            "O Lodout ganhou outra logomarca: o nome em branco, em letras minúsculas, sobre um bloco preto inclinado, com o ® no fim. O ícone da aba, do celular e do app e a imagem que aparece ao compartilhar o site usam o mesmo desenho.",
            "Os títulos passaram a usar Outfit, o texto corrido usa Geist e os números (preços, variações, desgaste e nota) usam Geist Mono, com algarismos alinhados. As três fontes são servidas pelo próprio site, sem depender de outro serviço.",
            "A logomarca do topo e do rodapé foi trocada pela versão oficial escura de alto contraste: o nome em branco sobre um bloco escuro chanfrado, com contorno claro e sem o símbolo de marca registrada. O layout das páginas, as cores e a lógica dos dados não mudaram.",
            "O ícone da aba e do app também usa a nova marca: nas abas e marcadores vai o monograma em um bloco chanfrado, e no celular vai o nome completo com uma margem para não ser cortado. As imagens do site e a coleta de dados ficaram como estavam.",
        ],
    },
    {
        "data": "2026-11-24",
        "titulo": "Status mais claro",
        "itens": [
            "Status: o cartão do topo agora diz “Última atualização do Top 20”. Antes dizia só “Última coleta” e parecia a mesma medição da coleta de preços da tabela abaixo.",
            "Rodapé: a linha de horário agora diz “Dados atualizados” em vez de “Preços atualizados”. A rodada do Top 20 também atualiza esse horário, então “preços” dava a entender que a coleta completa tinha acabado de rodar.",
            "O Lodout ganhou uma marca nova: o nome em laranja com um furo de tiro prata no fim, sem a barra de desgaste de antes. O ícone da aba, do celular e do app e a imagem que aparece ao compartilhar o site usam a mesma marca.",
        ],
    },
    # Reorganizado em 2026-11-16: os itens de 15 e 16/11 tinham ido todos
    # para 15/11 (60 itens, alguns já substituídos no mesmo dia). Cada
    # entrada descreve como as coisas ficaram, na linguagem de quem usa.
    {
        "data": "2026-11-23",
        "titulo": "Logomarca nova e apresentação mais direta",
        "itens": [
            "Início: o selo acima do título agora diz de onde vêm os dados: “Dados públicos da Steam”.",
            "O Lodout ganhou logomarca: o nome, na mesma letra do site, com a barra de desgaste das skins embaixo, em tons de laranja, no topo e no rodapé. O ícone da aba, do celular e do app virou o L do logo sobre a mesma barra, e a imagem que aparece ao compartilhar o site também usa o logo novo. No celular, para caber, o botão de filtros mostra só o ícone e “Entrar com Steam” virou “Entrar”.",
            "No menu do topo, a página em que você está aparece com as letras acesas, sem o traço laranja embaixo.",
        ],
    },
    {
        "data": "2026-11-22",
        "titulo": "Acabamento no celular e na conta",
        "itens": [
            "Voltou ao Ranking o quadro “O que mudou no Top 20 desde ontem”: quem entrou, quem saiu, quem subiu e quem caiu, com “Ver mais” quando a lista é longa. Tinha saído por engano em 21/11.",
            "Status: voltaram as listas de itens que ficaram sem preço novo na última coleta e dos itens em espera, a explicação de quando a coleta anda mais devagar e o horário da última atualização do Top 20. No Ranking, voltou o aviso de que a encomenda sugerida não é previsão de lucro.",
            "Minha conta no celular: cada item aparece como um cartão só (sem a moldura em volta da lista), e os botões “Baixar” não se partem mais no meio da frase.",
            "Minha conta: o botão “remover” ficou maior e mais fácil de ler e de tocar, “separar” (valores diferentes) usa o botão laranja do site, e em Favoritos o campo do Discord não fica mais gigante no celular. Listas vazias de Favoritos e Histórico dizem como começar, com link.",
            "Histórico: “desfazer venda” virou um botão discreto, igual ao “remover”. Antes era o texto mais chamativo da página e quebrava em duas linhas.",
            "Favoritos: ao abrir “Receber os alertas no Discord”, a explicação e o campo do webhook ficam num cartão só, e o botão mostra “−” para fechar. No Histórico, o título “Itens vendidos” fica mais perto das abas.",
            "Minha conta: itens anunciados ou fora do inventário não têm mais uma caixinha com borda em volta das ações. Em todos, a ordem é a mesma: “Está anunciado” (e “mudar preço”) em cima, “Vendi” e “remover” embaixo.",
            "Minha conta no computador: na coluna “Venda por”, “Sem prejuízo” e “Lucrar X%” ficam alinhados de uma linha para a outra, e o ícone de copiar aparece ao lado de cada preço (antes só com o mouse em cima). O rodapé não repete mais a idade dos preços, e “Não quero de volta” virou link como os outros.",
            "Minha conta: a linha do inventário ficou mais curta (“9 itens fora do inventário (anunciados ou vendidos)”), e no computador o “informe quanto pagou” dos itens sem valor virou um link discreto, já que o campo fica na mesma linha.",
            "Minha conta no celular: os quadros do resumo (Vale hoje, Você pagou, Lucro hoje, Sem valor pago) ficam dois a dois, e o inventário começa bem mais acima na tela.",
            "Minha conta no celular, com 8 itens ou mais: a busca ocupa a largura toda, “Ordenar” fica ao lado de “Como ler esta tabela” e os filtros (Todos, Sem valor pago, Na meta…) ficam numa linha só que desliza para o lado.",
            "A nota mudou. Saiu o fator “preço abaixo ou acima do típico”: no histórico de preços, os itens “baratos” continuaram caindo em vez de se recuperar, e os “caros” se saíram melhor. “Subindo/Caindo em todos os períodos” agora conta só em caixas e cápsulas, onde acertou. Algumas notas devem mudar a partir da próxima coleta.",
            "O Lodout começou a medir a própria nota “para a frente”: compara a nota que o site mostrou em cada dia com o preço 30 dias depois. O primeiro resultado sai por volta de 17/12.",
            "Cartões da página inicial no celular: a estrela de favoritar fica sempre ao lado do preço; antes ela descia de linha quando o preço vinha com a variação do dia.",
            "Página do item: os títulos do resumo (Nota, Preço, Caixa, Risco) ficam na mesma altura, o nome da caixa aparece inteiro, e a idade do preço aparece uma vez só, embaixo dele.",
            "Favoritos e “Adicionar um item à mão” no celular: os campos ocupam a largura toda (antes ficavam empurrados para a direita, com um vão grande embaixo do primeiro).",
            "O botão “+ Adicionar” da conta ficou igual aos outros botões principais do site, e a linha que divide cada item da conta no celular não tem mais um vão no meio.",
            "Privacidade e “Excluir conta” agora falam em “favoritos”, o novo nome da antiga watchlist.",
            "No celular, a faixa da coleta no topo da página inicial mostra uma informação por linha, com a bolinha de status na primeira, e os botões Copiar, Compartilhar e Favoritar do item não encostam mais na borda.",
            "No celular, o “Destaque do dia” mostra a imagem do item maior, ao lado da nota. As perguntas do FAQ não quebram mais a linha no meio de uma frase curta, e a página “não encontrada” tem um botão principal só (Buscar).",
            "Coleta de preços com menos itens extras (cerca de 383 no total, antes 533): com a lista maior, a Steam pedia pausa em cerca de metade das coletas e muitos preços ficavam de uma coleta anterior.",
        ],
    },
    {
        "data": "2026-11-21",
        "titulo": "Vitrine mais limpa e conta reorganizada",
        "itens": [
            "Fotos das skins sem filtro nem brilho colorido em volta: aparecem como na Steam, sobre o fundo escuro.",
            "Rodapé dos cartões mais curto: o nome da caixa ou coleção aparece resumido (como “Croma 2 · 2015”) e o link para a Steam virou só “Steam →”.",
            "Cartões da página inicial todos com a mesma altura: o quadro de encomenda, que aparecia só em alguns, saiu do cartão. O valor sugerido continua na página do item e no Ranking.",
            "Paginação da página inicial numa barra compacta, com os números e “Anterior” e “Próxima” alinhados. O selo “Destaque do dia” ficou menor, com um ponto laranja.",
            "Busca e filtros juntos no topo do site, em todas as páginas.",
            "Ranking e Status mais limpos: saíram avisos repetidos e quadros de diagnóstico. Corrigida uma linha colorida que atravessava os cartões.",
            "Minha conta: as abas agora são Inventário, Favoritos e Histórico, e o Histórico mostra só as vendas que você confirmou.",
        ],
    },
    {
        "data": "2026-11-21",
        "titulo": "Página do item mais enxuta",
        "itens": [
            "A página de cada item ficou com o essencial: nome, nota, preço, risco, simulador de compra e o porquê da nota. Saíram os gráficos de preço e de nota, as outras versões da skin, o histórico no ranking e os itens parecidos. No celular, a página ficou cerca de 40% mais curta.",
            "Encomenda e simulador viraram um quadro só, “Simular compra”: já vem com a sugestão de R$ 0,01 acima da maior encomenda, que você pode ajustar, copiar e comparar com a venda mínima e o lucro de hoje.",
            "Botões do topo numa linha só (Copiar, Compartilhar e Favoritar) e resumo da nota em duas colunas no celular.",
            "Itens que ainda não têm nota ganharam o mesmo simulador e o mesmo topo. Os botões de copiar dessa página voltaram a funcionar.",
            "O simulador agora diz “Na frente da fila” quando a oferta é a sugerida (R$ 0,01 acima da maior encomenda); antes aparecia “Empatado no topo”.",
            "Site mais leve: saiu o estilo e o script das partes retiradas e das regras que nunca valiam. O arquivo de estilo ficou cerca de 16% menor.",
        ],
    },
    {
        "data": "2026-11-20",
        "titulo": "Preço certo nos desgastes, textos mais simples e site mais leve no celular",
        "itens": [
            "Quando a coleta aproveita a página de um item para os outros desgastes dele, agora busca também o preço de agora de cada um (antes vinha do último ponto do histórico).",
            "Simulador da encomenda, na página do item: aceita vírgula (“58,95”), mostra prejuízo como “−R$ 2,82”, igual ao resto do site, e fala em português simples.",
            "Ranking: textos cinza com contraste suficiente para ler e a posição (1, 2, 3…) centralizada na linha.",
            "Página inicial: textos sem jargão, preços na mesma fonte do site, sem repetir o item da nota mais alta no Termômetro e com menos efeito de vidro, que deixava a rolagem pesada no celular.",
            "No celular, o botão de busca não mostra mais o atalho de teclado “Ctrl K”.",
            "Visual mais limpo: sem brilho laranja em volta de botões e ícones, título da página inicial sem degradê, selos e preço da encomenda nos cartões com letra maior, e o simulador sem quadros dentro de quadros.",
            "Glossário: os atalhos para cada termo não ficam mais encavalados, e cada termo virou um cartão inteiro. O rodapé ganhou margem nos lados, a lupa da busca voltou para o lugar, e as páginas de texto (Método, FAQ, Mudanças) ficaram alinhadas à esquerda, sem palavras partidas no fim da linha.",
            "Mudanças: data por extenso embaixo de cada título e as mais antigas recolhidas em “Ver mudanças mais antigas”. Status: as visitas por dia viraram barras com a data e o número.",
            "Minha conta no celular: as quatro abas (Meus Itens, Watchlist, Trades e Histórico) cabem na tela, sem o Histórico escondido, e Trades ganhou um ícone de troca. Em cada troca, o saldo e o “apagar” ficam na mesma linha.",
            "Página de item que ainda não tem nota: o quadro “Comprar por encomenda” mostrava um botão vazio e uma frase incompleta; agora mostra só o valor para lucrar a sua meta. Comparar itens: no celular, a tabela desliza dentro do quadro em vez de arrastar a página toda para o lado.",
            "O balão “Cores da borda” do Ranking agora fecha com Esc ou tocando fora, como na página inicial. Com a letra do celular ampliada, os cartões da página inicial passam a uma coluna e o preço da encomenda não some mais. Na janela “Vendi”, a dica diz “corrija se vendeu por outro valor” (antes falava em anúncio).",
            "Cores de volta ao cinza do Lodout: quadros, cartões, tabelas e painéis tinham ganhado um fundo azul-marinho; agora são cinza neutro, com o laranja como única cor de destaque. O botão “Entrar com Steam” continua com o azul da Steam.",
            "Um verde, um vermelho e um amarelo só: o site usava quatro tons de verde, três de vermelho e dois de amarelo; agora todos são os da casa. O texto de apoio da página inicial, os subtítulos das páginas e o seletor de período do Ranking deixaram um cinza puxado para o azul. Link com o mouse em cima fica laranja claro, mais fácil de ler.",
            "Sem azul-céu: o selo “Mais negociado” e a etiqueta “anunciado” da sua conta ficaram cinza claro, a barrinha de liquidez do item ficou laranja e o quadro “Subiram” do Ranking ganhou o verde de alta. O único azul do site é o botão “Entrar com Steam”.",
            "Site mais leve: o estilo e o script das páginas chegam sem os comentários internos do código (o estilo comprimido caiu de cerca de 72 KB para 43 KB), então a primeira página abre mais rápido, principalmente no celular. A aba da página inicial agora diz o que o site é: “Lodout — notas de 0 a 100 para skins de Counter-Strike 2”.",
            "A imagem que aparece ao compartilhar o Lodout no WhatsApp, Discord ou X agora mostra as aspas do logo como no topo do site (antes eram dois traços retos). O mesmo vale para a imagem de item que ainda não tem foto.",
            "Textos revisados no site inteiro: mais curtos e diretos, sem gírias, com as mesmas informações. O Método ficou cerca de 30% menor, e o Glossário e as Perguntas frequentes, uns 15% a 20%. A Privacidade agora descreve as trocas como elas são hoje (o que você deu e recebeu), e a página de excluir conta lista também os itens vendidos entre o que é apagado.",
            "Novo título na página inicial: “Entenda o mercado de skins de Counter-Strike 2”. A expressão “de 0 a 100” saiu do site inteiro, inclusive do “/100” ao lado da nota nas imagens de compartilhamento.",
            "Topo da página inicial em uma frase só, linha da coleta mais curta (“37 itens, atualizados há 2 h”) e links para a Steam em português: “Ver na Steam” e “Ver no Mercado da Steam”. A queda no Termômetro aparece como “−6,8%”.",
            "O nome do jogo aparece por extenso no site inteiro: “Counter-Strike 2”, em vez da sigla.",
            "Mais uma revisão dos textos: o site tem cerca de 27% menos palavras que antes desta rodada. Método, Glossário, Perguntas frequentes, página do item, Minha conta e Status ficaram mais diretos, com as mesmas informações e os mesmos avisos.",
            "Privacidade reescrita em um terço do tamanho, com os mesmos compromissos: o que guardamos, por quanto tempo, como exportar e como apagar.",
        ],
    },
    {
        "data": "2026-11-18",
        "titulo": "Letra grande no celular e menu que mostra onde você está",
        "itens": [
            "Com a letra do celular ampliada (até o dobro), nenhuma página rola mais para o lado: títulos, cartões do Ranking, quadros do item e links do rodapé quebram a linha, e a figurinha da nota cresce junto com a letra.",
            "No computador, o menu do topo marca a página em que você está, com o texto mais forte e um traço laranja embaixo.",
            "“Cores da borda”, na frase que explica a nota, ficou mais fácil de tocar no celular.",
        ],
    },
    {
        "data": "2026-11-17",
        "titulo": "Página inicial mais clara, textos revisados e ícone novo",
        "itens": [
            "A página inicial diz logo no topo o que é o Lodout (notas para skins de Counter-Strike 2, com o porquê de cada uma) e leva a “Como funciona”. O resumo do Top 20 ficou mais simples (“3 itens entraram no Top 20 desde ontem”) e o preço do destaque diz desde quando mudou.",
            "“Meus trades” agora guarda as suas trocas com outros jogadores: o que você deu, o que recebeu e quanto valia cada lado, com o saldo no dia da troca e com os preços de hoje. Vendas ficam em “Itens vendidos”, no Histórico; os registros de compra e venda que estavam em “Meus trades” foram para lá.",
            "Ao digitar o nome de um item (Watchlist, trocas e “Adicionar um item à mão”), aparecem sugestões em português ou inglês com o preço de hoje; não é mais preciso saber o nome exato do Mercado.",
            "Ranking novo: os itens que se mantêm com as melhores notas, pela nota média em 7 dias, 30 dias, 90 dias ou 1 ano (e não só pela nota de hoje, que muda bastante de uma coleta para outra). Embaixo, o que mudou no Top 20 desde ontem: quem entrou, saiu, subiu ou caiu, com “Ver mais” quando a lista é longa. Cada item do Ranking sugere um valor de encomenda: um centavo acima da maior encomenda que já existe na Steam, que é atendida primeiro. Um clique copia o valor, e o ícone da Steam ao lado abre o item no Mercado para colar; mudar o valor fica a seu critério. A página de cada item e a Watchlist mostram a mesma sugestão, também copiável, e os cartões da página inicial dizem “Encomendar por”.",
            "Em “Minha conta”, a meta de lucro virou uma barra de arrastar (de 1% a 100%): o preço de venda de cada item muda enquanto você arrasta.",
            "A página de cada item ganhou o histórico da nota (7 dias, 30 dias, 90 dias ou 1 ano), guardado a cada coleta a partir de hoje.",
            "O rodapé mostra quantas pessoas estão no site agora. A contagem usa só um código aleatório de cada aba aberta, sem cookie e sem ligação com a sua conta, apagado em minutos (detalhes em Privacidade).",
            "A página “Como funciona a nota” lista os fatores que mais pesam (inclusive a facilidade de comprar e vender), explica por que, nas skins, uma queda em todos os períodos soma pontos, e corrige que o nível do preço só conta para caixas e cápsulas.",
            "Abriu um item que não existe (nome digitado errado ou link antigo)? A página diz qual item não foi achado, sugere os de nome parecido e já deixa o nome na busca.",
            "O desgaste “Well-Worn” aparece com o nome da Steam em português, “Bem Desgastada” (era “Bastante Usada”). O Glossário ganhou “Taxa da Steam” e “Encomenda”.",
            "O ícone do site (na aba do navegador e ao instalar no celular) voltou a ser as aspas laranja do topo da página, desenhadas na grade de pixels para ficarem nítidas na aba.",
            "A página de Privacidade conta que o banco tem uma cópia de segurança por dia, guardada por 7 dias: depois de excluir a conta, os dados ainda ficam nessas cópias por até uma semana e então somem sozinhos.",
            "Filtrar o catálogo inteiro do Mercado (desgaste, preço) ficou de 4 a 6 vezes mais rápido.",
            "No celular, as listas pesam menos: os ícones pequenos (conta, watchlist, trades, ranking e “itens parecidos”) não baixam mais a versão grande da imagem, sem perder nitidez.",
            "No Ranking, “Comparado com o ranking salvo há 1 dia” virou “Comparado com o Top 20 de ontem”; no Status, “Visitas ao dashboard” virou “Visitas ao site”.",
            "Links no meio do texto (Glossário e Histórico) ficaram sublinhados, para quem não distingue bem as cores, e a lista do Glossário ficou mais fácil para leitores de tela.",
        ],
    },
    {
        "data": "2026-11-16",
        "titulo": "Mais itens com nota, conta mais rápida e login mais longo",
        "itens": [
            "Comprar por encomenda: a página de cada item mostra até quanto pagar numa encomenda da Steam para lucrar a sua meta (20% sem login) revendendo pelo preço de hoje, já com a taxa, e qual é a maior encomenda que já existe; os cartões do início e a watchlist mostram o “encomenda até”.",
            "Mais itens com nota: a coleta passou a avaliar também os cerca de 100 itens mais anunciados do Mercado que ainda não tinham nota (armas, facas, luvas, caixas e cápsulas, a partir de R$ 1). Se a Steam não reclamar, mais itens entram aos poucos.",
            "O login com a Steam dura 30 dias (ou até você clicar em “Sair”); antes acabava toda vez que o navegador era fechado. Em computador compartilhado, lembre de clicar em “Sair”.",
            "Conta mais rápida com inventário grande: com 500 itens, num celular intermediário, a página abre em cerca de 1 segundo (eram 5), e buscar e ordenar ficaram até 6 vezes mais rápidos.",
            "No cartão “Vale hoje”, a variação é “desde ontem” (ou “nos últimos N dias”), comparando com o valor de cerca de 24 horas atrás. “Lucro hoje” diz de quantos itens a conta é de verdade: item com valor pago mas sem preço hoje fica de fora.",
            "Preencher muitos valores pagos seguidos não esbarra mais no limite de segurança do site. Enquanto o inventário da Steam é atualizado, a página não se recarrega no meio da digitação e, se a busca demorar, oferece “Recarregar a página”.",
            "Na página de um item que você tem, “Na sua conta” mostra como você está hoje (“Se vender hoje: lucro de R$ 2,09 (+9%)”, já sem a taxa) e “Informar quanto pagou” abre a conta já nesse item, com o cursor no campo. A explicação da taxa ficou exata: 15% sobre o que você recebe, cerca de 13% do que o comprador paga.",
            "Watchlist e trades no mesmo padrão da conta: cada campo tem o nome em cima, os alertas falam português simples (os de vendas e anúncios ficam em “Mais opções”, explicados), o alvo escolhido ao adicionar aparece como alerta e o alerta no Discord ficou recolhido.",
            "Excluir a conta ficou separado dos links de baixar a planilha e a cópia dos dados. A página de excluir explica o que é apagado, diz que a sua conta e os seus itens na Steam não são afetados e sugere baixar uma cópia antes; depois, a página inicial confirma.",
            "A página de Privacidade foi corrigida: ela dizia que o Lodout nunca lia o seu inventário, mas a conta lê o seu inventário público da Steam (o mesmo que qualquer pessoa vê no seu perfil). Agora ela lista tudo o que é guardado e o que fica só no seu navegador. A FAQ ganhou “O Lodout vê o meu inventário da Steam?”.",
            "Se algo der errado do nosso lado, a página de erro oferece “Tentar de novo” (volta para onde você estava), sem termos técnicos; a página de “não existe” também deixou de falar em “dashboard”.",
            "Os avisos “Para revender sem prejuízo” (página do item) e de inventário privado (conta) trocaram a faixa grossa na lateral por uma borda fina, como os outros quadros.",
            "Depois de “Sair”, o botão Voltar do navegador não mostra mais a sua conta (útil em computador compartilhado). Uma aba aberta antes de você sair e entrar de novo agora avisa que ficou desatualizada e oferece “Recarregar a página”, em vez de dizer que o login expirou ou mostrar um erro em inglês.",
            "Com a internet lenta, digitar dois valores pagos seguidos (ou trocar duas vezes o “Quero lucrar”) podia guardar o primeiro, embora a tela mostrasse o segundo; agora vale sempre o último. Trocar o “Quero lucrar” numa conta grande também deixou de travar a página por alguns segundos.",
            "No cartão “Vale hoje”, a variação “desde ontem” agora avisa quando inclui itens que entraram ou saíram da sua conta (“contando itens que entraram”), para não parecer que o mercado subiu. E separar um item em lotes (“valores diferentes?”) não muda mais a contagem de itens nos cartões.",
            "Na lista da conta, os lotes do mesmo item ficam juntos em qualquer ordem, “Nome (A–Z)” põe “2” antes de “10”, e a busca acha o tipo do item em português (“cápsula”, “caixa”, “faca”, “luva”) mesmo quando a Steam só tem o nome em inglês.",
            "Corrigido: anunciar um item no Mercado da Steam fazia ele sumir da sua conta junto com o valor pago (a Steam tira do inventário público o que está anunciado). Agora o item com valor pago fica na conta e pergunta o que aconteceu: marque “Está anunciado” (ele fica até você tirar) ou “Vendi”, que abre uma janela para informar por quanto vendeu, já mostra quanto você recebe e o lucro e pede uma segunda confirmação (“Sim, vendi”) antes de mover o item; a venda vai para “Itens vendidos”, na página Histórico, com o lucro já sem a taxa. Se o anúncio for cancelado, o item volta ao normal sozinho.",
            "Ao marcar “Está anunciado”, a conta pergunta por quanto você anunciou (já vem o preço para lucrar a sua meta) e mostra o preço na etiqueta, na página do item e na planilha; o “Vendi” já vem com esse valor. Dá para mudar o preço depois. Item que você trocou ou deu (não vendeu) sai da lista pelo “remover”, que agora aparece em todo item fora do inventário.",
            "Até 23/11, quem teve itens apagados ao anunciar no Mercado pode recuperá-los com o valor pago pelo quadro que aparece no topo de “Minha conta” (só para quem perdeu algo): ele lista os itens e o valor pago de cada um antes de devolver, e depois destaca esses itens na lista para você marcar “Está anunciado” ou “Vendi”. Não quer algum de volta? “Não quero de volta” esconde o aviso. Item que você vendeu ou removeu não é oferecido de novo.",
            "Itens anunciados e vendidos em todas as telas: a página do item avisa quando ele está anunciado ou fora do inventário e mostra as suas vendas dele; a conta ganhou a aba “Fora do inventário” (o aviso “N itens não aparecem” leva até ela); a planilha baixada tem a coluna “Situação”; no Histórico, cada item vendido leva à página dele e “desfazer venda” devolve o item à conta, com o valor pago, se você marcou “Vendi” por engano; e a FAQ explica o que acontece ao anunciar um item.",
        ],
    },
    {
        "data": "2026-11-15",
        "titulo": "Sua conta mais fácil de ler e de preencher",
        "itens": [
            "A lista da conta mostra, para cada item, quanto você pagou, quanto vale hoje, o lucro se vender hoje e “Venda por”, do mais valioso para o menos valioso. No celular cada item é um cartão compacto que mostra só o que existe (sem valor pago: o nome, o campo e o preço).",
            "No topo, quatro cartões: “Vale hoje” (com quanto você recebe vendendo tudo, depois da taxa), “Você pagou” (com quanto já foi preenchido), “Lucro hoje” e “Sem valor pago”, com o botão “Preencher agora” que mostra só esses itens e põe o cursor no primeiro.",
            "Preencher o valor pago ficou como numa planilha: digite e aperte Enter para salvar e ir ao próximo item sem valor. Aceita “35,10” e “R$ 1.234,56”, dá para desfazer logo depois e, se salvar falhar (login expirado, internet), o valor fica no campo com um aviso ao lado.",
            "“Venda por” é o preço que o comprador paga: na tela de venda da Steam, cole em “O comprador paga” (não em “Você recebe”). Tocar no preço copia o número, e “Quero lucrar” muda os preços na hora.",
            "Pagou valores diferentes pelo mesmo item? “valores diferentes?” separa as unidades em lotes, cada um com o seu valor pago; “juntar lotes” volta a uma linha só, com o valor médio.",
            "Inventário grande: busca pelo nome, filtros (sem valor pago, no lucro, no prejuízo), ordem e o título da tabela fixo ao rolar. No celular, um botão “Buscar” volta até a busca quando você rola para cima.",
            "Correções importantes: preços de itens sem nota apareciam em dólar como se fossem reais (agora são convertidos pela cotação da própria Steam); ao preencher com Enter, a lista podia se reorganizar no meio da digitação; no celular, a busca e os filtros não escondiam nenhum item; e sair da conta agora limpa os avisos que ainda não tinham aparecido.",
            "Mais fácil de ler e de usar por qualquer pessoa: letras pequenas mais legíveis, a conta funciona pelo teclado, com leitor de tela, no alto contraste do Windows e com o texto do navegador maior; a idade dos preços aparece na tela e tocar em “confira” explica o aviso.",
            "A página de um item que você tem mostra “Na sua conta”: quantas unidades, quanto pagou e por quanto vender, lote por lote.",
            "Watchlist, trades e histórico com o mesmo acabamento: números alinhados, “remover” com confirmação, campos que aceitam vírgula; a watchlist mostra preço e imagem também dos itens sem nota.",
            "As raridades aparecem com os nomes da Steam em português (Nível Consumidor, Nível Industrial, Nível Militar, Restrito, Secreto e Oculto), e itens sem foto pegam a imagem do catálogo do Mercado.",
        ],
    },
    {
        "data": "2026-11-14",
        "titulo": "Cartões alinhados e páginas de item e ranking revistas",
        "itens": [
            "Na lista de itens, preço, estrela e rodapé ficam na mesma altura em todos os cartões de uma fileira — antes um selo a mais empurrava só o preço daquele cartão.",
            "A linha de status da página inicial diz quantos itens coletados ficam fora da lista por risco alto de alta artificial (era por isso que o total coletado e o da aba “Todas” não batiam).",
            "Paginação numa linha só, com “Anterior” e “Próxima”; abas de categoria numa linha, rolando de lado no celular.",
            "O botão “Só favoritos” ficou do tamanho da busca e ganhou a estrela dourada dos favoritos.",
            "Na página do item, o “Por quê” vem logo abaixo da nota, a imagem ficou maior e as ações (SteamDB, Copiar nome, Favoritar) ficam numa linha só.",
            "No ranking, “↑ +1” e “=” viraram “↑ 1 posição” e “mesma posição”.",
            "Itens não perdem mais a imagem quando a Steam devolve o preço por um caminho mais curto, sem a foto: o site reaproveita a da coleta anterior.",
            "A busca e os filtros agora procuram em todo o Mercado de Counter-Strike 2 (skins, facas, luvas, caixas, cápsulas e adesivos): primeiro os itens com nota, depois os outros com o preço do dia, marcados “sem nota ainda”. Cada um tem sua página com o preço e a conta da revenda.",
            "Na sua conta, itens do inventário fora dos acompanhados também ganham o preço do dia.",
            "A conta da revenda avisa que não dá para revender na hora: item comprado no Mercado só pode ser vendido depois da data que aparece nele, e item recebido por troca fica 7 dias protegido (regras oficiais da Steam).",
            "A página Status mostra o catálogo do Mercado: quantos itens, quando foi a última volta e se a Steam pediu pausa. O Glossário explica o que é “sem nota ainda”.",
            "Na conta, salvar quanto você pagou num item atualiza só aquela linha, sem recarregar a página; aceita vírgula (35,10) e os itens ainda sem valor ficam destacados.",
            "Sua conta traz os itens do seu inventário da Steam sozinha, a cada login e uma vez por dia: é só informar quanto pagou em cada um. Itens vendidos ou trocados saem da lista. O inventário precisa estar público na Steam.",
            "Na sua conta, cada item mostra por quanto vender para não ter prejuízo e para lucrar a meta que você escolher (começa em 20%), já com a taxa da Steam.",
            "Também na página do item: “Isso já aconteceu antes?” — em quantas vezes, no último ano, quem comprou o item e vendeu 30 dias, 90 dias ou 1 ano depois recuperou o que pagou, já com a taxa da Steam.",
            "Na página de cada item, a conta da revenda: por quanto o item precisa ser vendido para você receber de volta o que pagou, já que a Steam fica com cerca de 15% de cada venda.",
            "Em “Mais filtros”, os mesmos filtros do Mercado da Steam: Exterior (Nova de Fábrica, Testada em Campo…), Raridade (a cor da borda).",
            "A busca funciona como a do Mercado da Steam: aceita o nome em inglês (“Field-Tested”, “Snakebite Case”) ou em português, não liga para acento e aceita as palavras em qualquer ordem (“redline ak”).",
            "O fator “subindo/caindo em todos os períodos” da nota passa a olhar o preço médio de cada dia, e não uma venda solta. Antes, uma única venda fora do normal podia tirar ou dar 10 pontos a um item; na medição feita antes da troca, 27 de 172 itens mudavam, para os dois lados.",
        ],
    },
    {
        "data": "2026-11-14",
        "titulo": "Mais fácil de ler, de achar e de usar",
        "itens": [
            "A tendência de preço (subindo/caindo) agora compara 7 dias de verdade. Antes, por uma mudança no formato dos dados da Steam, olhava só as últimas horas — e a nota de um item podia subir ou cair até 25 pontos de uma coleta para outra por uma oscilação pequena.",
            "Verde, vermelho e laranja do site ficaram mais claros: no fundo escuro, os tons antigos eram difíceis de ler em letra pequena.",
            "Na página do item, o painel de preço, nota e caixa cabe numa linha (o nome da caixa aparecia enorme e o preço quebrava em duas linhas) e o “Por quê” mostra os pontos de cada fator numa etiqueta ao lado do texto.",
            "Busca sem resultado diz o que foi buscado e como acertar; as abas de categoria passam a contar só o que a busca encontra.",
            "Ao tentar comparar mais de 3 itens, a barra de comparação avisa o limite (antes a caixinha só não marcava).",
            "A página inicial ganhou atalhos para “Como a nota é calculada” e para o Glossário, e a home mostra 12 itens por página, fechando a grade.",
            "Ícones das skins preenchem o quadro em vez de aparecer em miniatura, e o cartão de “Maiores mudanças” inteiro leva ao item.",
        ],
    },
    {
        "data": "2026-11-14",
        "titulo": "Top 20 com preço mais fresco",
        "itens": [
            "Os 20 primeiros do ranking passam a ter o preço atualizado a cada 2 horas, entre as coletas completas de 6 em 6 horas. A página Status mostra quando foi a última atualização.",
            "Ao compartilhar o link de um item (Discord, WhatsApp, X…), aparece um cartão com o ícone, a nota, o preço e a cor da raridade. As demais páginas ganharam a imagem padrão do Lodout.",
        ],
    },
    {
        "data": "2026-11-13",
        "titulo": "Acessibilidade e acabamento (auditoria de interface)",
        "itens": [
            "Navegando com Tab, o item em foco não fica mais escondido atrás do cabeçalho ou da barra de baixo do celular.",
            "Leitores de tela passam a ouvir “Copiado” e quantos itens estão selecionados para comparar.",
            "Barra do navegador no celular e tela de abertura do app instalado agora são escuras, como o site.",
            "Campos de formulário que só mudavam a borda ganharam o mesmo destaque laranja dos demais ao receber foco.",
            "Nomes de itens não são mais “traduzidos” pelo tradutor automático do navegador.",
            "Toque mais limpo no celular, sem o flash cinza nos botões.",
            "No celular, abas, seletores, paginação e links pequenos ganharam área de toque de ~40px sem mudar o desenho.",
            "Botões dão uma leve encolhida ao serem apertados; títulos e parágrafos não terminam mais com uma palavra sozinha na última linha.",
        ],
    },
    {
        "data": "2026-11-13",
        "titulo": "Novo nome e endereço: Lodout",
        "itens": [
            "O site agora se chama Lodout e passa a ficar em lodout.com.",
            "O endereço antigo (galaseca.com) continua funcionando e vai passar a levar direto para o novo.",
            "Favoritos, notas e comparações salvos no navegador ficam guardados por endereço: quem estava usando o endereço antigo começa do zero no novo.",
        ],
    },
    {
        "data": "2026-11-13",
        "titulo": "Ranking por período, novidades do jogo e preços mais confiáveis",
        "itens": [
            "Ranking: escolha comparar com a coleta anterior, 24 horas, 7 dias ou 30 dias. Setas, variação de nota e o resumo usam a mesma comparação.",
            "Ranking: lista de quem saiu do Top 20 no período escolhido.",
            "Página do item: presença no Top 20 dia a dia nos últimos 30 dias, com a melhor posição.",
            "Página do item: outras versões da mesma skin (desgaste, StatTrak™, Souvenir), com preço mediano e vendas em 24 horas.",
            "Nova página Novidades: mudanças nos arquivos do Counter-Strike 2 (drop semanal, Armory, caixas novas) e os anúncios oficiais da Valve.",
            "Caixa que sai do Armory passa a ser marcada como aposentada sozinha, com a data da mudança nos arquivos do jogo; caixas e cápsulas novas entram na lista acompanhada sem precisar de ajuste manual.",
            "Coleta de preços: quando a Steam pede uma pausa, a coleta espera e continua, em vez de pular itens. O item que estava sendo buscado na hora é tentado de novo no fim.",
            "Coleta de preços: item que mesmo assim fica sem preço continua no site com o preço anterior, com um aviso, em vez de sumir por 6 horas.",
            "Coleta de preços: se a Steam pausou muito numa coleta, a seguinte anda mais devagar e volta ao normal sozinha. Itens que ficam dias sem ninguém vendendo passam a ser tentados uma vez por dia.",
            "Coleta de preços: quando a Steam devolve páginas vazias em sequência (um bloqueio disfarçado), a coleta pausa e tenta de novo, em vez de calcular a nota sem o histórico.",
            "Coleta de preços: se o site for atualizado no meio de uma coleta, ela continua de onde parou. Se a Steam estiver fora do ar, a coleta para cedo e tenta de novo em 1 hora, em vez de 6.",
            "Status: barra de progresso da coleta em andamento e quantos itens vieram com preço novo na última.",
            "Início: item com o preço da coleta anterior ganha um selo no card e na lista, com a hora em que o preço foi coletado.",
        ],
    },
    {
        "data": "2026-11-12",
        "titulo": "Tema escuro",
        "itens": [
            "Site inteiro no tema escuro: fundo quase preto #0a0a0a, texto #e5e5e5, texto secundário #9ca3af e bordas #3f3f46.",
            "Tiles elevadas em #171717 e caixas de destaque no preto #0a0a0a, mantendo o laranja da casa nos botões e foco.",
        ],
    },
    {
        "data": "2026-11-12",
        "titulo": "Cores do site com o laranja da marca",
        "itens": [
            "Cores do site ajustadas à nova identidade, com o laranja como cor principal:",
            "Fundo branco puro #ffffff, texto #1F1F1F (Ink), texto secundário #626262 (Ink 70%), bordas #D2D2D2 (Ink 20%).",
            "Rodapé, cartas e caixas de destaque no mesmo esquema monocromático.",
        ],
    },
    {
        "data": "2026-11-12",
        "titulo": "Polimentos de consistência visual nas páginas de erro, admin e conta",
        "itens": [
            "Páginas 404, 429 e 500 ganharam cabeçalho de página (título + descrição), card com CTA e o rodapé padrão com grupos de links.",
            "Painel admin e login de admin ganharam descrição no cabeçalho, card ao redor do formulário e rodapé padrão.",
            "Os botões de ação dessas páginas ganharam o mesmo formato arredondado e laranja do resto do site.",
            "Minha watchlist envolve os formulários 'Adicionar item' e 'Alerta no Discord' em cards, igual às demais páginas de conta.",
            "Minha histórico envolve gráfico e tabela em card dentro de .resumo-cards, igual ao resto das páginas de conta.",
            "Excluir conta ganha descrição no cabeçalho e envolve o aviso em .resumo-cards.",
            "Sobre ganha descrição mais completa no cabeçalho da página.",
            "Formulários 'Adicionar item' (Minha conta) e 'Registrar trade' (Meus trades) envolvidos em .resumo-cards > .card, igual aos demais formulários de conta (watchlist, admin login).",
        ],
    },
    {
        "data": "2026-11-12",
        "titulo": "Correções de acessibilidade (teclado e leitor de tela)",
        "itens": [
            "Removido tabindex='-1' dos termos do glossário: todos agora são alcançáveis com a tecla Tab (violação de WCAG 2.1.1 corrigida).",
            "Páginas 404, 429 e 500 passam a ter um único <h1> (o título da página); o logo deixa de ser h1 nessas páginas.",
            "O menu das páginas da sua conta (Trades, Watchlist, Histórico) passa a ser anunciado pelo leitor de tela como “Minhas páginas”.",
            "Quando um campo do login de admin ou do alerta da watchlist tem erro, o leitor de tela avisa na hora e indica qual campo precisa de correção.",
        ],
    },
    {
        "data": "2026-11-12",
        "titulo": "Páginas abrem mais rápido",
        "itens": [
            "A letra do site começa a carregar junto com a página, em vez de esperar o resto: o texto aparece mais cedo.",
            "As imagens das skins que vêm direto da Steam começam a carregar mais cedo.",
        ],
    },
    {
        "data": "2026-11-11",
        "titulo": "Páginas de erro e de conta no mesmo padrão do site",
        "itens": [
            "Páginas 404, 429 e 500 ganharam cabeçalho de página (título + descrição), card com CTA e o rodapé padrão com grupos de links.",
            "Painel admin e login de admin ganharam descrição no cabeçalho, card ao redor do formulário e rodapé padrão.",
            "Os botões de ação dessas páginas ganharam o mesmo formato arredondado e laranja do resto do site.",
            "Minha watchlist envolve os formulários 'Adicionar item' e 'Alerta no Discord' em cards, igual às demais páginas de conta.",
        ],
    },
    {
        "data": "2026-11-11",
        "titulo": "Texto, botões e rodapé redesenhados",
        "itens": [
            "O texto ficou maior e mais espaçado, com títulos bem maiores que o corpo do texto",
            "Os botões viraram pílulas coloridas e os links de texto perderam a caixa em volta",
            "Os cards e as caixas de destaque ganharam o raio de 18px, fio "
            "de 1px e nenhuma sombra -- o bloco do topo da home virou um "
            "painel quase preto com o número da nota em branco",
            "O rodapé virou um bloco cinza de ponta a ponta, com letra menor",
            "As abas de categoria, o seletor Vitrine/Lista, os campos de "
            "filtro e a barra do celular foram todos refeitos no mesmo "
            "vocabulário visual",
        ],
    },
    {
        "data": "2026-11-11",
        "titulo": "A marca virou aspas e o nome ganhou forma de nome",
        "itens": [
            "O cabeçalho agora mostra só as aspas da marca, que acendem ao passar o mouse",
            "O nome do site nos títulos das páginas passou a ser "
            "“Galaseca”, com G maiúsculo -- o resto do texto continua "
            "“galaseca”",
            "O ícone da aba do navegador e o do celular (instalar na tela "
            "de início) passaram a ser as mesmas aspas da barra, sem a "
            "vela vermelha da marca antiga",
        ],
    },
    {
        "data": "2026-11-11",
        "titulo": "Categorias só com nome e contagem",
        "itens": [
            "Os desenhos que ficavam na frente do nome de cada categoria "
            "saíram: a barra de filtros ficou só com o nome e a quantidade "
            "de itens, mais limpa e sem repetir a mesma figura em várias "
            "abas",
            "O seletor Vitrine/Lista também ficou só com as palavras, sem "
            "os desenhos de grade e de lista",
        ],
    },
    {
        "data": "2026-11-11",
        "titulo": "Cabeçalho mais fino",
        "itens": [
            "A barra do topo ficou mais fina e o conteúdo começa mais cedo na tela",
            "A barra ganhou fundo escuro, com o menu em texto claro",
            "Os links do menu ficam juntos, com o mesmo respiro entre "
            "eles, em vez de se espalharem até as pontas da barra",
            "A marca virou um símbolo redondo com aspas, no lugar do "
            "nome escrito: a barra fica leve e sobra espaço para o menu",
            "O botão de entrar virou um item discreto da barra, sem a "
            "pílula azul; o símbolo da Steam continua ao lado do texto",
            "No celular, a barra de baixo acompanha a do topo no mesmo "
            "fundo escuro, para as duas parecerem o mesmo sistema",
            "A página aberta não ganha mais um risco embaixo do nome no "
            "menu -- quem usa leitor de tela continua sabendo em qual "
            "página está",
            "A frase de apoio ao lado do botão de entrar saiu da barra; "
            "o que o login desbloqueia continua explicado no FAQ",
        ],
    },
    {
        "data": "2026-11-10",
        "titulo": "Nova identidade visual: tema claro e tranquilo",
        "itens": [
            "A paleta de cores foi refeita: fundo branco e cinza-claro, "
            "com azul só em links e botões, no lugar da mistura de azul, "
            "verde-limão e várias cores de raridade competindo entre si",
            "Cantos recortados, brilho ao redor da raridade, listra "
            "diagonal e a inclinação 3D dos cards ao passar o mouse "
            "saíram -- a hierarquia agora vem do tamanho, peso e espaço, "
            "não de efeitos",
            "Home, item, ranking, comparar, status e as páginas de "
            "leitura (método, FAQ, glossário) passaram a falar a mesma "
            "língua visual",
            "O rodapé se organizou em três grupos de links e o botão de "
            "entrar com a Steam ganhou o ícone da marca",
        ],
    },
    {
        "data": "2026-11-08",
        "titulo": "Gráficos com tooltip e portfólio com mais destaque",
        "itens": [
            "Ícones de itens em resolução mais nítida nas telas de alta "
            "densidade, em vez da mesma imagem pequena esticada",
            "Comparar: o ícone do item voltou ao mesmo tamanho grande "
            "usado no resto do site",
            "Minha conta e Meus trades: o card de lucro ganhou o mesmo "
            "destaque visual que a Nota já tinha na página do item",
            "Meu histórico: o gráfico de valor da carteira agora mostra "
            "data e valor exato ao passar o mouse, com a cor indicando "
            "se subiu ou caiu",
            "A home voltou a mostrar quantos itens novos entraram no "
            "Top 20 desde a última comparação",
            "Status: o gráfico de visitas por dia também ganhou essa "
            "informação ao passar o mouse",
        ],
    },
    {
        "data": "2026-10-29",
        "titulo": "Novo nome e endereço: GalaSeca",
        "itens": [
            "O site agora se chama GalaSeca e fica em galaseca.com",
            "Facas e luvas entraram na coleta (o nome usado na Steam não "
            "batia e esses itens voltavam vazios)",
            "O Ranking passou a mostrar as 20 maiores notas de toda a coleta",
            "No celular, cada item vira um cartão com os rótulos de cada dado",
            "\"Só favoritos\" avisa quando o favorito está em outra página "
            "da lista, com link para ele",
        ],
    },
    {
        "data": "2026-10-29",
        "titulo": "Tabela mais clara e ações organizadas",
        "itens": [
            "Texto e espaçamento das linhas ficaram mais confortáveis de ler",
            "A tabela destaca um motivo por item; os demais fatores continuam "
            "disponíveis ao expandir a explicação",
            "Favoritar e comparar ficam visíveis; as outras ações foram "
            "agrupadas em um menu",
            "O espaço da miniatura fica reservado mesmo quando a imagem "
            "ainda não está disponível",
            "A etiqueta de caixa descontinuada ficou mais discreta",
        ],
    },
    {
        "data": "2026-10-29",
        "titulo": "Miniaturas das skins e nomes mais fáceis de ler",
        "itens": [
            "A tabela volta a mostrar as imagens das skins assim que a coleta as recebe da página pública da Steam",
            "O nome do item não fica mais espremido entre os controles; "
            "ações e links ganharam uma linha própria",
        ],
    },
    {
        "data": "2026-10-29",
        "titulo": "Mais clareza na página de recomendações",
        "itens": [
            "O estado dos dados deixa mais claro quando a coleta está atrasada",
            "Filtros ativos podem ser removidos separadamente sem perder os demais",
            "Preços ficam alinhados e a tendência também aparece por escrito",
            "A nota e o risco ganharam explicações visíveis",
            "O cabeçalho da tabela acompanha a rolagem em telas grandes",
        ],
    },
    {
        "data": "2026-10-29",
        "titulo": "Filtros mais compactos no celular",
        "itens": [
            "Nota mínima e preço máximo agora aparecem lado a lado "
            "em telas pequenas",
            "Uma indicação mostra que a tabela pode ser deslizada "
            "para ver as outras colunas",
            "A paginação informa quantos itens estão visíveis e o total "
            "encontrado nos filtros",
        ],
    },
    {
        "data": "2026-10-29",
        "titulo": "Formulários e documentação mais claros",
        "itens": [
            "Formulários de carteira, trades e watchlist agora avisam "
            "quando os dados informados são inválidos",
            "Regras já salvas continuam preservadas quando uma nova "
            "regra é inválida",
            "Login Steam agora confirma que o retorno pertence à sessão "
            "que iniciou o acesso",
            "Documentação da API atualizada com o limite de consultas "
            "e um exemplo fiel à resposta atual",
            "Tabela mais larga em telas grandes; a coluna 'Por quê' "
            "resume os dois primeiros fatores e permite abrir o restante",
        ],
    },
    {
        "data": "2026-10-27",
        "titulo": "Tabela mais leve e o login explicado",
        "itens": [
            "Página principal mostra 10 itens por vez em vez de 20 -- "
            "rola menos para achar o botão \"Ver mais\"",
            "A nota pessoal por item some atrás de um ícone até você "
            "clicar nele, em vez de ocupar espaço em toda linha",
            "O selo de \"mudou desde sua última visita\" agora tem uma "
            "forma diferente do ▲/▼ de preço, para não confundir os dois",
            "\"Entrar com Steam\" ganhou uma frase explicando o que você "
            "ganha ao logar (portfólio, trades e watchlist)",
            "Mais acessível para quem usa leitor de tela nos formulários "
            "de conta, trades, watchlist e login do painel interno",
        ],
    },
    {
        "data": "2026-10-26",
        "titulo": "Página de cada item, login, app no celular e uma correção na coleta",
        "itens": [
            "Página de detalhe por item, comparador lado a lado, "
            "favoritos, buscas salvas, exportar CSV",
            "Dá para instalar o site como app no celular, e o painel interno passou a pedir senha de verdade",
            "Corrigido um erro que travava a coleta inteira quando um item não tinha preço médio",
            "Perguntas frequentes, exportar os seus próprios dados, e mais de 50 ajustes de acessibilidade, busca no Google e segurança",
        ],
    },
    {
        "data": "2026-10-25",
        "titulo": "Ajustes de bastidores",
        "itens": [
            "Copiar nome do item com um clique, agrupar por categoria, "
            "atalho de teclado \"/\" para buscar",
            "Expandir qualquer linha para ver o cálculo completo da nota, "
            "não só os 3 motivos principais",
            "Páginas mais leves e rápidas de carregar, mapa do site para o Google e uma página própria para link quebrado",
            "Esta página de mudanças e a documentação da API pública (para quem quer usar os dados em outro programa)",
        ],
    },
    {
        "data": "2026-10-24",
        "titulo": "Visual novo e correção no limite de consultas à Steam",
        "itens": [
            "Visual novo (paleta azul escuro, inspirada na Steam)",
            "Busca por nome, ordenar clicando na coluna, filtros "
            "(categoria/nota/preço), paginação",
            "Ícone de cada item, nome linkado para o Mercado da Steam, "
            "selo para caixa descontinuada",
            "Página /status com histórico de scans (inclusive os que "
            "falharam) e contador de visitas",
            "Corrigido um erro em que a coleta seguia consultando a Steam por ~26 min mesmo depois de bloqueada, em vez de parar cedo",
        ],
    },
    {
        "data": "2026-10-23",
        "titulo": "Site público no ar",
        "itens": [
            "O site foi ao ar num servidor gratuito da Oracle, com conexão segura (HTTPS) automática",
            "Login com Steam, portfólio/trades/watchlist/histórico "
            "pessoais, proteção contra abuso",
            "Página de privacidade e exclusão de conta",
        ],
    },
]


def entradas_com_ancora(entradas: "list[dict] | None" = None) -> "list[dict]":
    """Devolve cópias das entradas com `ancora` (id HTML único) e `guid`
    (identificador único para o RSS).

    Datas repetidas recebem sufixo cronológico (-2, -3...) contando da
    entrada mais antiga do dia para a mais nova, assim acrescentar uma
    entrada no topo não muda a âncora nem o guid das anteriores.
    """
    lista = ENTRADAS if entradas is None else entradas
    vistos: dict[str, int] = {}
    out_rev: list[dict] = []
    for e in reversed(lista):
        data = str(e["data"])
        n = vistos.get(data, 0) + 1
        vistos[data] = n
        sufixo = "" if n == 1 else f"-{n}"
        out_rev.append({**e, "ancora": f"em-{data}{sufixo}", "guid": f"{data}{sufixo}"})
    out_rev.reverse()
    return out_rev
