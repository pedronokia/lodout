# Pente fino do site (01/01/2027)

Pedido: passar as melhores skills no site inteiro, olhar o que os outros fazem e dizer o que mudar,
tirar e acrescentar, para o site começar a dar dinheiro em 2027. Só investigação: nada foi publicado.

## 1. O problema é gente, não layout

| Medido na VM em 01/01 | Valor |
|---|---|
| Pessoas de verdade em dezembro (contagem ligada só em 28/12: ficou 10 s e mexeu na página) | 7 |
| Pessoas por dia desde 28/12 | 2 a 6 |
| Contas criadas (total) | 2, nenhuma nova em 7 dias |
| Cliques de pessoa em loja parceira desde 28/12 | 5 |
| Cliques barrados (quase todos de robô) | 15.839 |
| "Pessoas únicas" do contador antigo em dezembro | 61.099 (inflado por robô, não usar) |

O Google já conhece as páginas de item (a busca `site:lodout.com` devolveu 30 de 30 pedidos, todos itens).
Falta aparecer no que as pessoas procuram.

## 2. O que o brasileiro busca por mês (Google Ads, média de 12 meses, lido em 01/01)

| Busca | Por mês | Temos página? |
|---|---|---|
| dashskins / neshastore (marcas) | 60.500 / 27.100 | As duas não são parceiras ativas |
| skins cs2 | 8.100 | Sim, mas sem a palavra "CS2" |
| vender skins cs2 | 2.900 | **Não** |
| comprar skins cs2 | 1.900 | Parcial (guia fora da Steam) |
| awp dragon lore | 1.600 | Uma página por desgaste, nenhuma da skin inteira |
| caixas cs2 | 1.000 | Sim, sem "CS2" |
| atualização cs2 | 880 | Sim (/novidades), sem "CS2" |
| float cs2 | 720 | Só um verbete do glossário |
| contrato de troca cs2 | 390 | Sim, mas chamada de "trade-up" |
| melhor site para comprar / vender skins cs2 | 320 / 260 | **Não** |
| dashskins / csfloat é confiável | 260 / 260 | **Não** |
| counter strike 2 skins / skins counter strike 2 | 320 / 480 | Sim |
| valor inventario cs2 | 40 | Sim (bloqueada para o Google) |
| encomenda steam / melhores skins para investir | 10 / 10 | Sim |

São estimativas do Google. Nomes com "AK-47" vêm sem número.

## 3. O que mudar

1. **Página "Onde vender skins de CS2"**: quanto sobra em cada loja depois das taxas, com Pix, prazo e saque,
   fontes oficiais e data. Na busca brasileira quase todos os resultados são das próprias lojas.
   Correção (01/01): já existe comparação independente, a da Fast Skins (fastskins.gg), atualizada em 24/12.
   Publicada em 01/01: `/onde-vender-skins`. Depois, a irmã "Onde comprar" e "X é confiável?".
2. **Títulos para o Google.** A home tem só "Lodout" no título; Ranking, Sobre e Status, uma palavra. A regra
   "nunca CS2" (20/11) esconde o site: quase toda busca usa "CS2". Proposta: liberar "CS2" no título e na
   descrição que o Google mostra, e manter "Counter-Strike 2" por extenso no corpo.
3. **Uma página por skin, com todos os desgastes.** O catálogo tem ~30 mil páginas, uma por desgaste, com pouco
   conteúdo próprio. Os que aparecem na frente (SkinsMonkey, csgoskins.gg) usam uma por skin. O Google pune
   páginas em massa sem valor próprio (Spam Policies, "Scaled content abuse", lida em 01/01).
4. **Inglês com endereço próprio.** Hoje o idioma é um cookie, e o Google não enxerga a versão em inglês
   (o guia dele pede um endereço por idioma e `hreflang`, lido em 01/01).
5. **Página pulando ao carregar** (limite recomendado: 0,1): FAQ 0,23; Ranking 0,15; Status 0,12; guia fora da
   Steam 0,11. Causa: a troca de fonte. Arrumar a fonte reserva.
6. **Peso.** O arquivo de estilo tem 958 KB (167 KB comprimido) e só 33% foi usado nas 10 páginas públicas
   medidas. Ranking: 1,3 MB e 3,6 s até o item principal; as outras, de 1,3 a 2,3 s.

## 4. O que tirar ou congelar

- **Parar de polir visual e de criar função para a conta**: são 2 contas. Recompensas, bordas e patentes são
  candidatas a sair do menu.
- **Não investir agora** em nota nova, mais itens na coleta, avaliar inventário ou encomenda como chamariz:
  quase ninguém busca por isso.
- **Não cobrar assinatura**: a Pricempire deixou grátis as ferramentas de trader e ganha com API (página de
  planos lida em 01/01). Nós não podemos revender o dado das fontes.

## 5. Dinheiro: a conta honesta

| Loja | Comissão | Compras indicadas para dar R$ 1.000 |
|---|---|---|
| CSFloat (não somos) | 45% da taxa de 2% = ~0,9%. Pede 2.000 usuários ativos por mês | ~R$ 111 mil |
| DMarket | 20% da taxa, que costuma ser 2% em CS2 = ~0,4% | ~R$ 250 mil |
| Skinport | Parte da receita, porcentagem não publicada. Pede 5.000 acessos no site | - |
| DashSkins | Comissão sobre depósito com o cupom, em fase de testes (post da loja); porcentagem a confirmar | - |
| NeshaStore | Usa cupom de criadores; condições a confirmar | - |

Com 7 pessoas não há receita possível. A primeira meta é 2.000 pessoas de verdade por mês, que também abre a
porta da CSFloat. Quem clica para **vender** ou compra em loja brasileira com Pix vale mais que quem só olha preço.

## 6. O que os outros fizeram

- **Skinory** (set/2026, dezenas de milhares de páginas automáticas): subiu no ranking de sites, mas tinha 448 usuários. Página
  em massa sozinha não traz gente.
- **Site novo de troca** (relato no Reddit): 420 usuários em um mês; foi banido de fóruns por divulgar.
- **Extensões de navegador** têm público próprio no nicho (Steam Inventory Helper, 1 milhão+; BetterFloat). Caro
  de manter para uma pessoa: fica para depois.
- **YouTube e Instagram** dominam "melhores caixas para investir". Conteúdo curto com os números do Mercado
  (altas e quedas da semana) é o caminho mais barato de divulgação, e depende do dono.

## 7. Skills usadas

Repositórios mais usados no GitHub (estrelas em 01/01), lidos sem instalar nada: `coreyhaines31/marketingskills`
(70 mil: seo-audit, programmatic-seo), `vercel-labs/web-interface-guidelines`. Das que já estavam na sessão:
marketing, first-customers, information-architecture, audit-as-ux, audit-as-prod-readiness,
make-interfaces-feel-better. Todas concordam num ponto: se a pessoa não chega na página, pare de mexer na página.
Checagem de interface nas 24 páginas: 0 imagem sem descrição, 0 campo sem rótulo, 0 erro de script.

**Não coberto:** varredura de segurança do código, a área logada e os dados do Search Console (só o dono vê).
O GitHub avisa 1 alerta de dependência que esta sessão não tem permissão de ler.

## 8. Ordem proposta

1. Semana 1: "Onde vender", títulos e a troca de fonte. O dono: cadastro na DashSkins e na NeshaStore e um
   print do Search Console.
2. Semanas 2 e 3: "Onde comprar", "é confiável?" e a página por skin das 100 mais buscadas.
3. Semana 4: medir pessoas e cliques; só então inglês, redução do estilo e extensão.

## Estado em 01/01/2027 (tarde)

Semanas 2 e 3 prontas: `/onde-comprar-skins`, `/lojas/<loja>` (7 lojas), `/skins` e `/skin/<endereço>` (123 skins,
escolhidas pela busca real no Google no Brasil). Fica para a semana 4, depois de medir as visitas: inglês com
endereço próprio, corte do CSS e extensão.

## Segunda passada (01/01/2027, noite)

Medido no ar, em 23 páginas (celular simulado): página pulando ao carregar, resolvida (0 a 0,01); item principal em
1,5 a 2,2 s; todas com um título principal. Bibliotecas: nenhum aviso que nos afete (o da Pillow é no ImageMath, que o site não usa).
Achados: (1) a página de um desgaste no catálogo não levava à página única da skin: corrigido; (2) faltava página de
float: `/float`; (3) home, Ranking, Catálogo e Caixas não têm link para "Skins mais procuradas", "Onde comprar" nem
"Onde vender" (só /guias): os três entraram no rodapé com o ok do dono.

## Terceira passada (01/01/2027, noite): o que faltava cobrir

- **Segurança do código:** um defeito real, corrigido: `/preferencias?voltar=/%09/outro.site` levava a pessoa para outro
  site (serve para golpe com link do Lodout). O resto conferido está certo: CSRF e limite nas ações da conta, login da
  Steam, endereço do Discord, SQL, arquivos internos (`/.env`, `/.git`, `/data` dão 404) e cabeçalhos.
- **Links:** 838 endereços internos diferentes em 32 páginas; testados 82 (até 22 de cada tipo) e 28 dos dois mapas do
  site: nenhum quebrado.
- **Acessibilidade (axe-core):** 18 páginas do ar e a conta de exemplo (390 e 1280 px, PT e EN). Corrigidos o botão de
  copiar e o link "conferir na Steam" do Ranking e um nome repetido no Ranking em inglês. Fica um aviso leve no painel da conta.
- **Google:** título e descrição novos em /faq, /metodo, /status, /sobre e /como-usar.
- **Estilo:** só 6,5% das regras não têm uso certo (~10 KB na rede de 170 KB). Não vale o risco agora.
- **Ainda fora:** Search Console (só o dono vê) e o alerta de dependência do GitHub.

## Quarta passada (01/01/2027, noite): o caminho de quem visita

- **Uso real (`manutencao-vm` -> `visitas`):** 7 pessoas de verdade em dezembro e 3 hoje, todas já conhecidas; 5 cliques
  em loja desde 28/12. As "8.890 pessoas" do contador antigo são robôs. O que falta é divulgação, e não conserto.
- **Busca:** 50 termos testados. Corrigidos: skin famosa sem anúncio, "ak" dentro de outras palavras e "azimov".
- **Google:** o site aparece (30 páginas de item numa amostra, quase todas de skins pouco procuradas). Em "onde vender
  skins cs2" ele não está entre os 15 primeiros: a página é de hoje, e ali só há lojas grandes.
- **Prévia de link e dados estruturados:** 22 páginas certas.
- **Ideia, não feita:** entender "awp barata" e "skins até 10 reais" (ordenar por preço).

## Quinta passada (01/01/2027, 22h): os números batem entre as páginas?

- **Preço e nota:** iguais na API e na página nos 20 itens do Top 20; 8 listas e 56 páginas de item abrem (200).
- **Variação em 7 dias:** /mercado x página da skin divergiam em quase todos os 36 itens abertos (P250 Verdigris: 56,2% x
  15,2%). Causa: a página contava de agora, e não do último preço. Conserto em `claude/numeros-que-batem`.
- **30 dias:** o alto da página (67,8%) e o alerta (21%) diziam o mesmo período. O alerta passa a dizer a regra.
- **Ranking:** "1 skins" no singular.
- **Em aberto (muda a nota, só com ok):** o alerta de alta usa vendas com até uma semana de atraso e pode demorar a
  aparecer. Entra na conversa da leitura de 14-15/01, junto com a nota estável.

## Sexta passada (01/01/2027, 23h): filtros, contas, inglês e endereços esquisitos

- **Certo:** 34 endereços com valores inválidos, nenhum erro 500; filtros de preço, desgaste, versão, raridade e arma; 39
  páginas em inglês sem texto em português; 12 preços iguais na página única da skin e na do item; dólar da calculadora
  a 0,6% do Banco Central (fica como está).
- **Consertos em `claude/guias-e-calculadora` (publicado em 01/01, 23h46):** (1) número com vírgula ou ponto preso no idioma do 1º
  visitante depois de cada publicação (exemplo do trade-up); (2) 4 guias com "Abrir no catálogo filtrado" que abria sem
  filtro, e o de skins baratas que abria com caixas; (3) "Só skins" e categorias com as notas fora de ordem; (4) filtro
  "Abaixo da média" que levava a uma lista vazia; (5) calculadora no centavo: item de R$ 0,05 empatava em R$ 0,06, e o
  certo é R$ 0,07.
- **Em aberto:** "Muito líquida" vale para 1 item (estoque que gira em menos de 1 dia); nenhuma caixa entra. Mudar a faixa
  muda a nota: conversa de 14-15/01.

## Sétima passada (02/01/2027, madrugada) — no ar às 00h42

Conferido: 28 páginas em 7 larguras, RSS, mapas do site, conta de exemplo de ponta a ponta (valor pago, anúncio,
venda, histórico, planilhas, favoritos, exclusão), textos do Método, FAQ, Glossário, Privacidade e Transparência
contra o código, e a virada do ano.

- Lista do Catálogo passava da tela quando a janela encolhia (coluna automática guardava 1160 px).
- Método dizia que a idade das caixas conta; o fator está desligado desde 29/07.
- FAQ e Privacidade citavam "Atualizar agora" e "Está anunciado"; o Glossário dizia "Desde 22/11".

Sem mudar nota, peso, ordem nem preço. Ramo `claude/textos-e-janela`, 537f03d0, 3072 testes.

## Oitava passada (02/01/2027, madrugada) — pronta, esperando o ok para publicar

Conferido: 110 páginas de item e de skin sorteadas (nenhum erro, título ou descrição repetidos, JSON-LD válido, mediana
de 0,8 s), 14 páginas na ferramenta de acessibilidade em 2 larguras (nada), contraste medido à parte em 20 páginas
(nada; o medidor reprova as 40 telas quando a cor é estragada), site em dólar e site sem JavaScript.

- Endereço oficial das páginas de item diferente do mapa do site ("|", "★" e "™" sem codificar).
- Simulador sem JavaScript: "Lucro hoje R$ 0,00" e venda mínima do preço de hoje, e não da oferta.
- Botão "Filtrar", que só aparece sem JavaScript: letra branca no dourado.

Sem mudar nota, peso, ordem nem preço. Ramo `claude/oitava-passada`, a5eccb1a, 3086 testes.
