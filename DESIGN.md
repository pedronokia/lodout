---
name: Lodout
description: Notas explicadas para skins de Counter-Strike 2, em identidade de terminal de trader (preto e dourado).
colors:
  preto-marca: "#000000"
  branco-marca: "#ffffff"
  ouro: "#F0B90B"
  ouro-claro: "#F7C927"
  ouro-borda: "#B87B06"
  texto-sobre-ouro: "#111217"
  link-leitura: "#F3F4F6"
  azul-steam: "#66c0f4"
  verde-alta: "#16C75E"
  ambar-media: "#f0a030"
  vermelho-queda: "#FF6B68"
  fundo-caderno: "#111217"
  folha: "#191B22"
  folha-hover: "#222530"
  rebaixo: "#13141A"
  moldura: "#14151B"
  linha: "#262936"
  linha-forte: "#343848"
  texto: "#E5E7EB"
  texto-forte: "#ffffff"
  texto-apagado: "#9CA1B2"
typography:
  display:
    fontFamily: "Outfit, sans-serif"
    fontSize: "4rem"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.025em"
  headline:
    fontFamily: "Outfit, sans-serif"
    fontSize: "2rem"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.025em"
  title:
    fontFamily: "Outfit, sans-serif"
    fontSize: "clamp(1.6rem, 4.2vw, 2.4rem)"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.025em"
  lead:
    fontFamily: "Geist, sans-serif"
    fontSize: "1.3125rem"
    fontWeight: 450
    lineHeight: 1.43
  body:
    fontFamily: "Geist, sans-serif"
    fontSize: "1.0625rem"
    fontWeight: 450
    lineHeight: 1.47
  small:
    fontFamily: "Geist, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 450
    lineHeight: 1.47
  label:
    fontFamily: "Geist, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 700
    lineHeight: 1.47
    letterSpacing: "0.06em"
  numero:
    fontFamily: "Geist, sans-serif"
    fontSize: "2rem"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "-0.025em"
    fontFeature: "tnum"
rounded:
  xs: "8px"
  sm: "10px"
  md: "12px"
  pill: "980px"
spacing:
  sp-1: "4px"
  sp-2: "8px"
  sp-3: "12px"
  sp-4: "16px"
  sp-5: "20px"
  sp-6: "24px"
  sp-7: "32px"
  sp-8: "40px"
  sp-9: "48px"
  sp-10: "56px"
components:
  button-primary:
    backgroundColor: "{colors.ouro}"
    textColor: "{colors.texto-sobre-ouro}"
    typography: "{typography.small}"
    rounded: "{rounded.pill}"
    padding: "8px 20px"
    height: "44px"
  button-primary-hover:
    backgroundColor: "{colors.ouro-claro}"
  button-ghost:
    backgroundColor: "transparent"
    textColor: "{colors.texto-apagado}"
    rounded: "{rounded.pill}"
    padding: "4px 10px"
  segmented:
    backgroundColor: "{colors.rebaixo}"
    rounded: "{rounded.sm}"
    padding: "3px"
  segmented-item:
    textColor: "{colors.texto-apagado}"
    typography: "{typography.small}"
    rounded: "{rounded.xs}"
    padding: "5px 13px"
    height: "34px"
  segmented-item-active:
    backgroundColor: "{colors.ouro}"
    textColor: "{colors.texto-sobre-ouro}"
  card:
    backgroundColor: "{colors.folha}"
    rounded: "{rounded.md}"
    padding: "16px 18px"
  card-hero:
    backgroundColor: "{colors.folha}"
    rounded: "{rounded.md}"
    padding: "24px"
  input:
    backgroundColor: "{colors.fundo-caderno}"
    textColor: "{colors.texto}"
    rounded: "{rounded.xs}"
    padding: "5px 8px"
  table-header:
    backgroundColor: "{colors.rebaixo}"
    textColor: "{colors.texto-apagado}"
    typography: "{typography.label}"
    padding: "12px 16px"
  copy-price:
    backgroundColor: "transparent"
    textColor: "{colors.texto-forte}"
    rounded: "{rounded.xs}"
    padding: "2px 4px"
---

# Design System: Lodout

## Overview

**Creative North Star: "Terminal de trader — preto e dourado" (revisão 2026-12-13, pedido do usuário; substitui o Cobalto & Grafite de 29/11)**

O Lodout é uma plataforma independente e calma de leitura do mercado de skins: cada página mostra números observados e, ao lado de cada um, a conta de onde ele veio. Quem chega é iniciante e precisa decidir o que comprar e por quanto; o visual existe para que o número certo seja lido primeiro e a explicação esteja sempre a um olhar de distância.

O clima é de terminal de trader: fundo quase preto neutro (`#0A0A0C`), cartões em camadas (`#141417` / `#1C1C21`), números em mono do sistema e um único dourado (`#F5C318`) **só na marca e na ação principal** de cada tela, sempre com texto escuro (`#0A0A0C`) por cima. Links de leitura ficam claros e sublinhados (`#F3EFE6`), não dourados. Verde, âmbar e vermelho só dizem alto/médio/baixo ou subiu/caiu, e a cor da raridade do jogo (o dado do próprio item) colore cada item: fio de cima do cartão, etiqueta e brilho suave atrás da imagem. Nada pesado: sem fonte externa, sem desfoque, sem animação além da faixa de cotações, que respeita a redução de movimento.

Tipografia (29/12): Barlow em três larguras (topo e, desde 30/12, rodapé usam `--font-topo`): Barlow Condensed 700 em maiúsculas nos títulos (`--font-titulo`), Barlow Semi Condensed nos nomes de skin e números grandes (`--font-display`), Barlow no texto, botão e etiqueta (`--font-sans`); a fonte da Apple (SF Pro no iPhone/Mac, Inter auto-hospedada nos outros) só no topo; Geist (`--font-num`, zero sem corte) em preços, porcentagens e notas de lista. Cor por função, do claro ao cinza: `--text-bright`, `--cor-nome`, `--text`, `--cor-leitura`, `--text-muted`.

**Key Characteristics:**
- Quase preto neutro em camadas (`#060607` moldura, `#0A0A0C` fundo, `#141417` folha, `#1C1C21` hover, `#0F0F12` rebaixo), borda `#2A2A31`.
- Dourado `#F5C318` só na marca e no botão principal (`.botao-primario`, texto `--texto-sobre-ouro`); hover `#FFD54A`.
- Raridade do item (`--rar-cor`, das classes `.raridade-*`) nos cartões, no destaque da home, na página do item e na linha do Ranking.
- Números em mono do sistema; subida `#3DDC84`, queda `#FF5A5F`.
- Faixa de cotações no topo da home (itens da página, sem leitura extra).
- Explicação sempre ao lado do número, em português simples.

## Colors

Quase preto neutro com um único dourado de voz, três cores de significado e a cor da raridade de cada item (pedido do usuário em 12-13/12, substituindo o Cobalto & Grafite de 29/11).

### Primary
- **Preto da marca** (#000000): reservado a usos isolados de marca.
- **Branco da marca** (#ffffff): a etiqueta da logomarca e do ícone (as letras são `#07090D`, a cor do topo).
- **Dourado** (#F5C318) e **Dourado claro** (#FFD54A, hover e foco no topo): marca, botão principal, foco de teclado, item ativo e marcadores. Fundo dourado leva SEMPRE texto `#0A0A0C` (branco no dourado dá ~1,7:1). Nunca em texto corrido nem em fundo claro.
- **Link de leitura** (#F3EFE6, `--accent-bright`): links dentro de parágrafos, sublinhados (`--link-linha`), dourado só no hover.
- **Logomarca "lodout" com ligadura** (14/12, aprovada pelo usuário; substitui a "Etiqueta" abaixo): a palavra "lodout" em minúsculas, geométrica e bem grossa, TODA BRANCA (`#FFFFFF`) sobre o quase-preto, com o bojo do "d" e o "o" seguinte ligados por um traço contínuo, estilo infinito (a diagonal por cima, o anel por baixo com um vão). Sem pingo no "o", sem dourado, sem etiqueta. Favicon e app: só "odo" ligados do mesmo jeito, brancos sobre `#0A0A0C`. Geometria pura, gerada por `scripts/gerar_marca_svg.py`. No topo, 32 px de altura (24 no celular), e ela é o caminho para a página inicial: o menu não tem "Início". A faixa de cotações saiu (topo limpo).
- **Ícone da aba e do app: a caixa** (30/12, pedido do usuário; vale sobre os ícones chapados abaixo): caixa em 3D no amarelo das caixas do jogo, desenho nosso, com o monograma "do" preto em relevo na frente, ocupando o quadrado inteiro. Sem fundo, menos no iPhone, que não aceita transparência. Gerada por `scripts/gerar_icone_caixa.py`. A logo do topo e do rodapé é em branco metalizado (`scripts/gerar_icone_relevo.py`), com o risco do "t" no amarelo da caixa (`--caixa`), a mesma cor de "nokia" na assinatura do rodapé, onde a caixa gira em 3D e pode ser segurada.
- **Logomarca oficial "Etiqueta"** (05/12, desenho do próprio usuário, que pediu a versão branca para combinar com o site): etiqueta branca (`#FFFFFF`) com os cantos de cima à esquerda e de baixo à direita chanfrados a 45° (proporção 236x139) e "lodout" minúsculo em Outfit 700 escuro (`#07090D`, a cor do topo, então as letras parecem vazadas), embaixo à esquerda. Sem TM no site (o ™ do desenho original não se lê nos tamanhos de tela). As letras são contorno (fontTools), sem `<text>`: o desenho não depende da fonte carregada. O SVG está em `templates/partials/_logo_svg.html` e vai inline no topo (`_logo.html`, 40px; 34px no celular; 32px abaixo de 375px) e no rodapé (`_rodape_links.html`, 44px). O texto do site continua "Lodout" com maiúscula; o "lodout" minúsculo vale só dentro do desenho, e o `aria-label` lê "Lodout". O cartão de compartilhamento usa `logo-escura-og.png`, gerado do partial. A marca anterior ("Anel de Nota Vibrante", 30/11) saiu; `static/logo-lodout.svg` segue só como histórico. Não há versão 3D da marca: relevo, sombra, brilho e extrusão são usos proibidos.
- **Ícones da aba e do app** (05/12, escolha do usuário entre várias versões): "lod" em cima e "out" embaixo, no maior tamanho que cabe na etiqueta sem encostar nos chanfros. O usuário recusou "lo", "l", "ldt" e "lodout" numa linha (ilegível em 16 px). **Na aba e nos favoritos, desde 07/12** (`favicon.svg`, escolha do usuário: "quadrada igual a da Base"): quadrado branco cheio, de canto reto, com o mesmo "lod" / "out" escuro `#07090D`. Ele viu laranja `#F97316` e amarelo `#FFC72C` (o amarelo ficou no ar por algumas horas em 07/12) e preferiu o branco: "como está em branco, só muda o formato". Antes (05/12) a etiqueta ocupava o quadro inteiro, sem fundo, como o avatar do grupo na Steam, e com chanfro menor (14 em vez de 26) e letras ~20% maiores, para ficar "mais quadrado" e "ocupar mais espaço" (pedido do usuário): dentro do quadrado escuro as letras ficavam pequenas demais em 16 px ("fica estranho"), e as versões sem letras (etiqueta num círculo, etiqueta lisa com contorno) foram testadas e trocadas por esta no mesmo dia. **No app** (`logo-escura-app.svg`) a etiqueta fica em 64% de um quadrado inteiro escuro `#0B0E14`, dentro da zona segura da máscara. `favicon.svg` gera `favicon.ico` e `favicon-16/32/48.png`; `logo-escura-app.svg` gera `apple-touch-icon.png`, `icon-192.png` e `icon-512.png`; `logo-L.svg` é o símbolo de reserva do cartão de item. Os quatro SVGs saem de `scripts/gerar_marca_svg.py` (um teste confere que estão em dia) e os rasterizados de `scripts/gerar_assets_marca.py`; nada é editado à mão. No manifest, `?v=4` desde a troca.
- **Raridade** (`--rar-cor`, cores do jogo nas classes `.raridade-*`): só a partir do dado do item (`name_color`/raridade); item sem raridade conhecida fica neutro, sem etiqueta.

### Secondary
- **Azul Steam** (#66c0f4): reservado ao botão "Entrar com Steam" e referências diretas à própria Steam.

### Tertiary
- **Verde Alta** (#3DDC84): nota alta, item que entrou ou subiu, lucro, confirmação ("copiado").
- **Âmbar Média** (#f0a030): nota média. Desde 13/12 os avisos de atenção NÃO são âmbar (parecia dourado): caixa escura neutra (#111114) com borda clara.
- **Vermelho Queda** (#FF5A5F): nota baixa, item que caiu ou saiu, prejuízo e erros.

### Neutral
- **Moldura** (#060607): barra do topo e navegação do celular.
- **Fundo** (#0A0A0C): fundo da página e de campos de texto (13/12).
- **Folha** (#141417): cartões, quadros e a tabela.
- **Folha em Foco** (#1C1C21): hover de linhas e botões discretos; trilho de barras.
- **Rebaixo** (#0F0F12): cabeçalho de tabela, fundo do seletor de período e do rodapé.
- **Linha** (#2A2A31) e **Linha Forte** (#3D3D46): bordas de cartões, divisórias e campos.
- **Texto** (#E8E6E1), **Texto Forte** (#ffffff) e **Texto Apagado** (#A8A59E): corpo, títulos/números e legendas/rótulos.

### Named Rules
**The One Gold Rule.** O dourado (`#F5C318` / `#FFD54A`) é só ação principal, foco, item ativo e o fio de 1 px sob o topo; desde 14/12 a logo é branca. No botão principal ele é metálico (gradiente de #FFE38A a #D6A20D, 13/12); aviso nunca é dourado nem âmbar. Se algo dourado não é a marca, o botão principal ou um marcador ativo, troque a cor. Dourado cheio leva texto escuro.

**The Real Rarity Rule.** A cor e o nome da raridade vêm do dado do item; nunca se inventa raridade para enfeitar.

**The Scale Rule (13/12).** A identidade aparece em escala, não em detalhe: marca à esquerda do topo em toda página (branca desde 14/12), fio dourado de 1 px sob o topo (a faixa de cotações saiu em 14/12), skin do destaque do dia em quadro 16/9 de até 640 px com o brilho na cor exata da raridade, cartões com faixa de raridade de 5 px e fundo tingido por ela (caixa "Básico" num cinza neutro, #7d8088, distinto do "Consumidor" do jogo), títulos de seção com o peso do título principal e todo número em mono. Em tela larga o conteúdo vai a 1200 px (1320 px a partir de 1440), com texto corrido limitado a 75ch.

**The Bevel Rule (13/12, revista no mesmo dia).** O chanfro (cantos de cima à esquerda e de baixo à direita cortados em diagonal) é só da etiqueta "lodout", o desenho da marca. Cartões, painéis, tabelas, caixas e botões usam um único canto arredondado, `--raio` (8 px), com a borda inteira: o chanfro aplicado em tudo, com o recorte por `clip-path`, apagava a borda na diagonal (polimento de 13/12, pedido do usuário). O fundo preto é limpo e liso (a grade xadrez saiu a pedido do usuário em 13/12), com apenas uma luz ambiente ampla e muito suave no topo. Acima do rodapé corre um fio neutro de 1 px (o espectro das raridades saiu). A home abre como vitrine: a skin grande no brilho da sua raridade, e logo abaixo dela o preço com o gráfico e a nota, alinhados com o "Destaque do dia". Menu: só a página atual acende em dourado; nenhum link tem cor própria fora disso. Largura: home, Ranking, item, Avaliar, trade-up e Caixas usam a largura do conteúdo inteira; só o texto corrido fica na medida de leitura.

**The Meaning Colors Rule.** Verde, amarelo e vermelho só aparecem quando dizem alto/médio/baixo, subiu/caiu ou deu certo/errado. Nunca como decoração.

## Typography

**Display Font:** Outfit (600/700/800) — h1/h2/h3 e títulos de página.
**Body Font:** Geist (400/500/600/700) — texto corrido, rótulos e botões.
**Number Font:** mono do sistema (token `--font-num`: ui-monospace, SF Mono, Cascadia Mono, Roboto Mono, Menlo, Consolas; 13/12) — preços, variações, notas e contadores. Sem fonte baixada. Rótulos de texto (risco, liquidez) seguem na fonte do corpo.
**Mono Font:** Geist Mono (500/600/700) — só código (API, exemplos).

**Character:** três famílias auto-hospedadas; a hierarquia vem de tamanho, peso e da troca controlada entre título, corpo e número.

### Hierarchy
- **Display** (Outfit 700, 4rem, 1.15, -0.025em): o título de página ("Ranking"), um por página.
- **Headline** (Outfit 700, 2rem, 1.15, -0.025em): títulos de seção ("O que mudou no Top 20 desde ontem").
- **Title** (Outfit 700, clamp(1.6rem, 4.2vw, 2.4rem), 1.15, -0.025em): nome do item na página do item.
- **Lead** (450, 1.3125rem): a frase-guia logo abaixo do título de página, em Texto Apagado.
- **Body** (450, 1.0625rem = 17px, 1.47): texto corrido e explicações, em até ~75 letras por linha.
- **Small** (450, 0.875rem): células de tabela, botões, metadados ("Última coleta completa há 2 h").
- **Label** (700, 0.75rem, 0.06em, caixa alta): rótulos de dado ("NOTA", "FREQUÊNCIA") e cabeçalhos de cartão.
- **Número** (Geist 700, 2rem, `tnum`): o valor em destaque onde se decide (encomenda sugerida, preço do item).

### Named Rules
**The Tabular Numbers Rule.** Todo preço, nota, porcentagem e contagem usa algarismos tabulares, para que colunas se alinhem e números que mudam não pulem.

**The Reading Measure Rule.** Explicação longa nunca passa de ~75 letras por linha; avisos pequenos, menos ainda.

**The Scale Rule** (27/11, com o usuário). Todo tamanho de letra sai de um degrau da escala, os tokens `--fs-*` em `style.css`: 12 (`2xs`), 13 (`xs`), 14 (`sm`), 17 (`base`), 18 (`lead`), 19 (`lg`), 21 (`copy`), 24 (`titulo`), 32 (`xl`), 48 (`2xl`) e 64px (`display`). Nenhum texto fica abaixo de 12px. O texto corrido (apresentação da página inicial, descrição sob o título das páginas, Método, FAQ, Glossário) é 17px. Os títulos fluidos usam `clamp()`, e valores em `em` acompanham o texto ao redor. Exceções registradas: número dentro de moldura fixa (anéis de nota, contadores redondos dos filtros), teclas (`kbd`), legendas da barra de baixo do celular, ícones desenhados com texto, o campo de valor do simulador (16px, abaixo disso o iOS dá zoom) e o preço da vitrine (16px, pedido do usuário). O teste `test_tamanhos_de_letra_seguem_a_escala` falha com qualquer tamanho fora disso; exceção nova entra na lista do teste e aqui, com o motivo.

## Layout

Coluna única centrada de até 980px de largura de conteúdo (texto puro em até 692px), com espaçamento em degraus de 4px (4, 8, 12, 16, 20, 24, 32, 40, 48, 56, 64). Grupos relacionados ficam a 8–12px; seções separam-se por 48px. Barra de controles (período, ações, legenda) numa linha acima da tabela, quebrando no celular.

Páginas de leitura (FAQ, Privacidade, Termos, Sobre, Transparência, 13/12): uma coluna de leitura centrada de 46rem, com o divisor do cabeçalho acompanhando a coluna, em vez do texto à esquerda com metade da tela vazia. Dentro da conta, o mesmo padrão do resto do site: dourado só na ação principal da tela, a raridade tingindo o quadro do item, números em mono e estados vazios com título e próximo passo.

No celular (até 640px), tabelas viram cartões: o nome e a figurinha da nota em cima, e os valores numa linha de rótulo + número embaixo; a navegação principal desce para uma barra fixa no rodapé com ícone e texto. Abaixo de 375px, o que não cabe desce para uma linha própria em vez de espremer.

**Página do item e celular (13/12).** Cada seção do item: rótulo pequeno, título à esquerda e a ação do bloco na mesma linha, 24 px de respiro (20/16 no celular). Gráficos com rótulos de eixo nas calhas, fora do desenho, em cinza; no celular, um desenho próprio (360x230). Na primeira dobra do celular aparece a ação principal da página (item: nota e preço; Avaliar: campo e botão; Entrar: segurança e botão). Alvo de toque mínimo de 40-44 px fora do topo (o topo segue com 32 px visíveis e área de toque invisível maior).

## Elevation & Depth

O sistema é tonal com vidro: a profundidade vem de camadas de cinza (moldura → caderno → folha → rebaixo), bordas finas claras e um vidro escuro estilo Apple (cinza translúcido + desfoque leve) em cartões, abas, destaque do dia, FAQ, blocos do Ranking e cápsulas (decisão do usuário, 22/11, que substitui o "cinza sólido" de 21/11). O pódio do Ranking tem fundo dourado/prata/bronze bem suave. O vidro é escuro e discreto: o texto mantém contraste de pelo menos 4,5:1 e nada fica claro ou azulado.

### Shadow Vocabulary
- **Sutil** (`box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04)`): cartões do celular.
- **Média** (`box-shadow: 0 4px 16px rgba(0, 0, 0, 0.08)`): popovers e menus.
- **Alta** (`box-shadow: 0 12px 40px rgba(0, 0, 0, 0.12)`): janelas de diálogo.

### Named Rules
**The Border-Not-Shadow Rule.** Um quadro se separa do fundo pela borda e pelo tom, nunca por borda e sombra larga juntas.

**The Dark Glass Rule.** Vidro só escuro (cinza neutro translúcido, nunca azulado) e com desfoque leve. Em listas longas que rolam (linhas de tabela, itens repetidos às dezenas), prefira o fundo quase sólido: cada desfoque é uma camada que o celular recalcula ao rolar.

## Shapes

Cantos suaves e consistentes por escala: 8px em controles pequenos e campos, 12px em quadros de aviso e no seletor, 18px em cartões, 28px no quadro principal do item. Botões de ação, filtros e selos são pílulas. A nota é sempre um anel (círculo com progresso). Ícones de item ficam em quadrados de 40px com borda colorida pela raridade.

## Components

### Buttons
- **Shape:** pílula (980px).
- **Primary:** ouro metálico (gradiente #FFE38A → #F5C318 → #D6A20D, borda #B8860B) com texto escuro (#0A0A0C), peso 700, raio 6px; hover mais claro. Um por tela, só na ação principal (13/12).
- **Hover / Focus:** transição de cor em 200ms (cubic-bezier(0.4, 0, 0.2, 1)); foco com anel dourado (#F5C318) de 2px.
- **Ghost:** texto apagado sem fundo, borda fina em pílula ("Cores da borda"); ações de texto sublinhadas para ações secundárias ("Ver mais", "apagar").

### Chips
- **Style:** selos em pílula com borda da cor de significado e texto claro ("NOVO", "fora do inventário desde 16/11", raridade).
- **State:** só informativos; não são filtros clicáveis.

### Cards / Containers
- **Corner Style:** 18px (cartões), 12px (quadros de aviso e conta), 28px (quadro do item).
- **Background:** Folha (#1e1e1e).
- **Shadow Strategy:** nenhuma em repouso (ver Elevation & Depth).
- **Border:** 1px Linha (#4a4a4a); quadros de alerta usam a borda na cor de significado.
- **Internal Padding:** 16–18px; 24px no quadro do item.

### Inputs / Fields
- **Style:** fundo do caderno, borda 1px Linha, cantos de 8px, texto em 1.0625rem para não dar zoom no celular.
- **Focus:** anel dourado (#F5C318) visível; no topo escuro, o dourado claro (#FFD54A).
- **Error / Disabled:** mensagem em Vermelho Queda logo abaixo, dizendo o problema e como resolver.

### Navigation
- **Desktop:** barra Moldura (#080808) com a marca à esquerda, links centrais em texto translúcido e "Entrar com Steam" à direita. A página atual fica com o texto aceso: branco forte e um brilho leve, sem traço embaixo (pedido do usuário, 23/11) e sem negrito, para os vizinhos não mudarem de lugar; nos links da conta, o atual fica em texto forte.
- **Celular:** barra fixa no rodapé com cinco itens (ícone + texto), o atual em dourado.

### Segmented Control (seletor de período)
Trilho Rebaixo com borda fina e cantos de 12px; cada opção é um texto apagado de 34px de altura, e a escolhida ganha o fundo dourado com texto escuro. Usado para período do Ranking, do gráfico e da nota.

### A Figurinha da Nota (signature)
A nota de 0 a 100 é sempre um anel: trilho cinza e arco de progresso na cor de significado (verde ≥ alto, amarelo médio, cinza baixo), com o número em peso 600 no centro. 40px nas listas, 28–32px em linhas compactas, 72px no item. Nunca aparece como número solto quando é a nota do Lodout.

### Preço Copiável (signature)
Valor em texto forte e tabular que, ao clique, copia o número sem "R$" e sem ponto de milhar; um ícone de copiar discreto fica sempre à vista, e a confirmação "copiado" aparece em um selo verde por 2s. Ao lado, o ícone da Steam abre o item no Mercado.

### Ajustes de consistência (26/11)

Rodada de polimento aplicada só em `style.css` e nos templates, sem tocar em
dados, cálculo, workers, chamadas à Steam, CSP ou Caddyfile:

- **Fundo e superfícies:** `#0F1012` é o fundo da página; a folha segue em
  `#1e1e1e`, o hover em `#252525` e o rebaixo em `#131313`. Nenhum cinza
  avulso: cartões, tabelas e campos usam os mesmos tokens de borda (`#4a4a4a`),
  raio (`--radius-md` nos cartões, `--radius-xs` nos campos) e fundo.
- **Cartões de resumo (`/conta`):** os quatro cartões esticam para a mesma
  altura; o valor e as linhas de apoio ganham respiro lateral (`padding-inline`)
  e intervalo vertical igual no desktop e no celular.
- **Tabelas:** no inventário (Minha conta) o nome do item aparece inteiro,
  quebrando em mais linhas se precisar, e as colunas têm largura fixa no
  computador para a tabela não passar da borda dos outros quadros (pedido
  do usuário, 27/11: "o nome não pode ficar cortado"). No Ranking também
  (28/11): o nome inteiro, quebrando linha, porque o desgaste é o que separa
  itens do mesmo skin. No cartão do Ranking no celular, o anel do canto leva
  a legenda "hoje" e, sem nota na última coleta, aparece "sem nota hoje" em
  vez de um traço. As colunas de Custo, Valor,
  Lucro/Prejuízo e Venda usam Geist com `tabular-nums`, com
  o marcador "—" e as ações na mesma régua; valores compostos (R$ + %) não
  quebram no meio. No Ranking, a coluna ITEM tem largura fixa no computador.
- **Anéis de nota:** número centrado por `place-items: center`, `line-height: 1`
  e `text-align: center`, mono e tabular em desktop e celular.
- **Vitrine:** régua vertical de 8 px entre imagem, nome, motivo, preço e
  rodapé; nenhum filho acrescenta margem vertical a essa régua.
- **Filtros da conta:** busca, pílulas e ordenação alinhados na mesma faixa;
  só a pílula ativa recebe o dourado de ação.
- **Telas estreitas (390–640 px):** largura mínima zero e truncamento
  controlado em títulos, rótulos e contadores, sem rolagem horizontal.
- **Interação:** `:focus-visible` com contorno de 2 px em `#F5C318` e
  deslocamento de 3 px; `:hover` discreto em botões, links, abas e linhas,
  sem mudar a cor dos números.
- **Rodapé:** três colunas com o mesmo intervalo, marca oficial chanfrada sem
  TM e notas de dados públicos em largura de leitura.

A imagem de compartilhamento (`og-image.png`) continua gerada na CI a partir
da marca oficial, com fundo `#161616`; ela não faz parte da rampa da página.

### Folha aberta (26/12)
Vale sobre o que está acima quando houver conflito. As superfícies não têm
caixa: seções e listas se separam por fio de 1 px (`--fio`). Botão secundário e
aba ativa usam fundo neutro (`--toque`, `--toque-forte`), sem moldura. Selo é
texto com ponto. A raridade é uma linha de 2 px sob a imagem. Nas listas a nota
é número grande com a palavra; o anel fica na página do item e nos cartões. O
preço é o maior número do resumo do item. Dourado só na marca e na ação
principal.

Leitura de cotação: no item, o gráfico ocupa a coluna larga e marca o preço
mais recente numa etiqueta clara no eixo, com linha pontilhada; a coluna ao
lado traz porquê, contas e movimento do dia em linhas com fio.

Vitrine: acima de 640 px, cada item é um cartão numa superfície só
(`--cartao`), com fio na cor da raridade entre imagem e dados; selos ficam em
faixas próprias, nunca sobre a arte; a variação vai em etiqueta. Botões cheios
têm um degrau de 2 a 3 px embaixo, que some ao tocar.

## Do's and Don'ts

### Do:
- **Do** usar o anel colorido sempre que mostrar a nota do Lodout, do mesmo jeito em todas as páginas.
- **Do** manter um único dourado como voz de marca e ação (#F5C318 no botão principal, com texto escuro; foco e marcadores); links de leitura claros e sublinhados.
- **Do** separar quadros com borda fina (#4a4a4a) e tom (#1e1e1e sobre #0F1012).
- **Do** usar algarismos tabulares em preços, notas e porcentagens.
- **Do** transformar tabelas em cartões no celular, com rótulo em caixa alta acima de cada valor.
- **Do** mostrar a idade dos dados perto de qualquer número que dependa da coleta.

### Don't:
- **Don't** usar verde, amarelo ou vermelho como decoração; eles só dizem alto/médio/baixo ou certo/errado.
- **Don't** fazer algo piscar ou pulsar sem que um dado tenha mudado.
- **Don't** pôr etiqueta ou sobretítulo em cima de um título; informação extra vai abaixo dele.
- **Don't** juntar borda e sombra larga no mesmo quadro.
- **Don't** escrever explicação com mais de ~75 letras por linha.
- **Don't** usar fonte monoespaçada em preços, notas ou textos de dado (dá cara de terminal/IA genérica); números usam Geist com algarismos tabulares (`--font-num`), e a Geist Mono fica só para código.
- **Don't** usar cores fora do sistema para texto (ex.: cinza-azulado #64748b, que reprova contraste); texto apagado é #b3b3b3.
- **Don't** escrever jargão ("pontuação algorítmica", "giro", "retorno líquido"): o público é iniciante, ver PRODUCT.md.
- **Don't** usar brilho colorido em volta de botões, ícones ou números (sombra colorida sem deslocamento); sombra é sempre escura e com deslocamento. O anel de foco (`outline` de 2px em `#4D9CFF`) é a única exceção.
- **Don't** usar texto em degradê; destaque vem do peso e do tamanho.
- **Don't** pôr faixa colorida grossa (mais de 1px) na lateral de quadros, avisos ou itens de lista.
- **Don't** pôr um cartão dentro de outro; dentro de um quadro, separe partes com um fio de 1px.
- **Don't** justificar texto nem partir palavras com hífen automático; texto corrido é alinhado à esquerda.
- **Don't** usar dourado de fundo em quadros, cartões ou tabelas, nem dourado com texto branco; as superfícies são as do quase preto (#0A0A0C, #141417, #1C1C21, #060607). O dourado fica para a marca, a ação principal e marcadores ativos (One Gold Rule); selos e etiquetas usam neutro, as cores de significado ou a cor da raridade do item.
