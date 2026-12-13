<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../../assets/brand/grifo-horizontal-negativo.svg">
    <img src="../../assets/brand/grifo-horizontal.svg" alt="Grifo" width="204">
  </picture>
</p>

# Marca do Grifo

O Diário Oficial é uma parede de texto. O Grifo marca **o ato que é seu**.

O nome vem do gesto de quem lê documento oficial com caneta na mão: grifar o trecho que importa.

A marca inteira sai desse gesto. O símbolo são seis linhas de texto corrido que desenham
a letra D de Diário; a curva do D é meio disco de radar. Uma das linhas está grifada em
urucum: é o ato que bateu com o interesse de alguém.

As raízes são brasileiras, sem bandeira: a forma feita de texto vem da poesia concreta,
o monograma segue a linha de Aloísio Magalhães e Alexandre Wollner, e as cores têm nome
nosso (urucum, azulejo, papel-jornal).

Visual completo, com todas as peças lado a lado: abra [guia.html](guia.html) no navegador.
O brief que originou a marca está em [PROMPT.md](PROMPT.md).

## Arquivos

Todos em [`assets/brand/`](../../assets/brand). Os SVG não dependem de fonte: o texto está em curvas.

| Peça | Arquivo | Uso |
|---|---|---|
| Assinatura horizontal | `grifo-horizontal.svg` · `-negativo` · `-mono` | README, documentação, cabeçalho |
| Assinatura vertical | `grifo-vertical.svg` · `-negativo` | Capa, slides, espaços quadrados |
| Símbolo | `grifo-simbolo.svg` · `-negativo` · `-mono` | Avatar, marca d'água, espaços pequenos |
| Favicon | `favicon.svg`, `favicon.ico` | Aba do navegador |
| Ícone de app | `app-icon.svg`, `app-icon-512.png`, `apple-touch-icon.png` | Avatar da organização, PWA |
| Prévia social | `social-preview.png` (1280×640) | GitHub → Settings → Social preview |
| Tokens | `tokens.css`, `tokens.json` | Cores, fontes, espaço e movimento |

Para regerar tudo depois de mudar uma cor ou medida:

```bash
python3 scripts/brand/build_assets.py
```

## Símbolo

- Desenhado numa grade de 64. Linhas de 4 de altura com 4 de intervalo.
- As linhas começam retas em x = 10 (a haste do D) e terminam no arco de raio 24 centrado em (30, 32).
- A quarta linha é sempre a grifada. Nunca mude qual linha recebe a cor.
- Abaixo de 24px use o favicon: o mesmo D com quatro linhas em grade de 16, sobre fundo tinta.

**Área de proteção:** em volta da assinatura, deixe livre a altura de duas linhas do símbolo
(1/4 da altura do símbolo).

**Tamanho mínimo:** assinatura horizontal com 120px de largura na tela ou 30mm impressa.
Símbolo sozinho com 16px (favicon) ou 24px (versão completa).

## Cores

| Nome | Hex | Papel | Contraste |
|---|---|---|---|
| Papel-jornal | `#F3EFE6` | Fundo | — |
| Papel-jornal claro | `#FAF8F3` | Superfícies, cartões | — |
| Fio | `#D8D1C3` | Linhas divisórias, bordas | — |
| Tinta | `#16181C` | Texto e símbolo | 15.5:1 no papel |
| Tinta 2 | `#45484F` | Texto de apoio | 8.0:1 |
| Tinta 3 | `#686A71` | Legendas, metadados | 4.7:1 |
| Urucum | `#C4471B` | A linha grifada, destaque gráfico, texto ≥ 24px | 4.3:1 |
| Urucum texto | `#A63615` | Destaque em texto pequeno | 5.8:1 |
| Azulejo | `#1F3B5E` | Links e ações secundárias | 9.9:1 |

Modo escuro: fundo `#111317`, superfície `#1A1D22`, fio `#2D3138`, texto `#ECE6DA` (15.0:1),
apoio `#A9A59C` (7.6:1), urucum `#EF7A4A` (6.7:1), azulejo `#9DB7D6`.

**Regra do urucum:** ele marca o que foi encontrado. Um uso por tela, no máximo dois.
Nunca como fundo de página, nunca em botão de ação genérica, nunca em gradiente.

## Tipografia

| Função | Fonte | Peso |
|---|---|---|
| Títulos e assinatura | Source Serif 4 | 600 (títulos), 400 (citações) |
| Texto corrido e interface | IBM Plex Sans | 400 e 500 |
| Dados, código, datas, seções do DOU | IBM Plex Mono | 400 e 500 |

As três são livres (SIL Open Font License) e estão no Google Fonts. O `tokens.css` já as importa.

## Forma

- Cantos retos. Raio máximo de 2px em campos e botões.
- Fio de 1px no lugar de caixa com sombra.
- Datas, seções e números do DOU em mono: `seção 3 · 12/12/2026 · pág. 41`.
- Movimento curto: 160ms, `cubic-bezier(0.23, 1, 0.32, 1)`, sem bounce.

## Usos errados

- Trocar a cor da linha grifada ou grifar mais de uma linha.
- Arredondar as pontas das linhas ou somar brilho, sombra, gradiente.
- Girar o símbolo ou espelhar o D.
- Usar verde e amarelo, brasão ou qualquer elemento que sugira órgão do governo.
  O Grifo é um projeto independente.
- Recompor o nome em outra fonte. Use sempre os arquivos prontos.
- Colocar a assinatura positiva sobre fundo escuro (use a negativa).

## Tom de voz

Direto, exato, sem exagero. O Grifo fala como um bom revisor: diz o que achou e onde está.

| Assim | Não assim |
|---|---|
| Saiu 1 ato que bate com “licitações de software”. | Encontramos oportunidades incríveis para você! |
| Seção 3, 12/12/2026, Ministério da Educação. | Confira as novidades do dia. |
| O INLABS não respondeu. Tentamos de novo às 7h. | Ops! Algo deu errado. |
