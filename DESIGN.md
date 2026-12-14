---
name: MediaTagger
description: Mesa de luz clara, grafite nas barras e âmbar só onde há seleção ou foco, para rever milhares de fotos sem cansar.
colors:
  mesa: "#f4f5f2"
  mesa-clara: "#fdfdfb"
  papel: "#ffffff"
  grafite: "#16191c"
  grafite-2: "#23282c"
  neblina: "#e9ebe7"
  filete: "#dcdfda"
  cinza-texto: "#5a6168"
  cinza-barra: "#9aa1a7"
  barra-texto: "#f1f2ee"
  ambar: "#e3a008"
  ambar-tinta: "#fdf3d6"
  ambar-texto: "#5a3d00"
  ambar-aviso: "#b97f00"
  verde: "#22825a"
  verde-tinta: "#e1f2ea"
  verde-texto: "#1b6b49"
  vermelho: "#c2412d"
typography:
  heading:
    fontFamily: "Figtree Variable, system-ui, sans-serif"
    fontSize: "1.25rem"
    fontWeight: 600
  title:
    fontFamily: "Figtree Variable, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 500
    lineHeight: 1.375
  body:
    fontFamily: "Figtree Variable, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
  label:
    fontFamily: "Figtree Variable, system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 500
rounded:
  sm: "4.2px"
  md: "5.6px"
  lg: "7px"
  xl: "9.8px"
  pill: "18.2px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
components:
  button-primary:
    backgroundColor: "{colors.grafite}"
    textColor: "{colors.papel}"
    rounded: "{rounded.lg}"
    height: "32px"
    padding: "0 10px"
  button-outline:
    backgroundColor: "{colors.mesa}"
    textColor: "{colors.grafite}"
    rounded: "{rounded.lg}"
    height: "32px"
  button-destructive:
    textColor: "{colors.vermelho}"
    rounded: "{rounded.lg}"
    height: "32px"
  badge-success:
    backgroundColor: "{colors.verde-tinta}"
    textColor: "{colors.verde-texto}"
    rounded: "{rounded.pill}"
    height: "20px"
  badge-warning:
    backgroundColor: "{colors.ambar-tinta}"
    textColor: "{colors.ambar-texto}"
    rounded: "{rounded.pill}"
    height: "20px"
  photo-mount:
    backgroundColor: "{colors.papel}"
    rounded: "{rounded.sm}"
    padding: "6px 6px 0"
  photo-mount-selected:
    backgroundColor: "{colors.ambar-tinta}"
  selection-bar:
    backgroundColor: "{colors.grafite}"
    textColor: "{colors.barra-texto}"
    rounded: "{rounded.lg}"
    padding: "8px 12px"
  kbd:
    backgroundColor: "{colors.papel}"
    textColor: "{colors.grafite}"
    rounded: "4px"
    padding: "0 6px"
---

# Design System: MediaTagger

## Overview

**Creative North Star: "A Mesa de luz"**

Uma mesa de luz onde as fotos são lidas como slides: o fundo é uma superfície clara e neutra, com o centro um pouco mais iluminado; cada foto fica numa moldura branca com sombra leve e uma legenda embaixo; as barras de ação são grafite, como a lateral da mesa. A interface recua para a grade ser lida (princípio 1 do `PRODUCT.md`) e fala em frases curtas e calmas.

A cor é escassa por decisão. O grafite carrega o botão principal e as barras; o âmbar aparece só onde algo está selecionado ou com o foco do teclado; o verde marca o que já foi aprovado e o vermelho, só o erro. Quem passa horas na Revisão não vê cor decorativa.

**Key Characteristics:**
- Fundo claro neutro com leve vinheta radial, sem imagem e sem textura.
- Molduras brancas de foto com sombra leve; a foto é o único elemento que ganha relevo em repouso.
- Âmbar reservado à seleção e ao foco; o botão principal é grafite, não colorido.
- Números em `tabular-nums` no corpo inteiro.
- Atalho de teclado visível ao lado da ação (`Kbd`).
- Densidade alta, sem cansar: controles de 32 px, texto de corpo em 14 px, piso de 12 px.

## Colors

Neutros frios com um fio esverdeado, grafite nas barras e um único acento âmbar. Todos os valores moram em variáveis CSS em `frontend/index.css`.

### Primary
- **Grafite** (`#16191c`, `--primary`, `--foreground`, `--bar`): texto, botão principal e as barras escuras (hoje a barra de seleção; o token de menu lateral `--sidebar` já aponta para ela).
- **Grafite 2** (`#23282c`, `--bar-2`): relevo dentro da barra (bordas e fundo de controles dentro da barra).

### Secondary (acento)
- **Âmbar de seleção** (`#e3a008`, `--selection`, `--ring`): contorno da moldura selecionada, anel de foco, passo atual do fluxo.
- **Âmbar tinta** (`#fdf3d6`, `--accent`, `--selection-tint`, `--warning-tint`): fundo da moldura selecionada, selo de aviso, `::selection`.
- **Âmbar texto** (`#5a3d00`, `--accent-foreground`, `--warning-foreground`): texto sobre o âmbar tinta.
- **Âmbar aviso** (`#b97f00`, `--warning`): ícone e traço de aviso.

### Tertiary (estado)
- **Verde aprovado** (`#22825a`, `--success`), **verde tinta** (`#e1f2ea`, `--success-tint`) e **verde texto** (`#1b6b49`, `--success-ink`, 5,6:1 sobre a tinta): o que já foi aprovado; o texto do selo usa o verde texto.
- **Vermelho de erro** (`#c2412d`, `--destructive`): só erro e ação destrutiva. Sobre a barra escura, vira uma mistura mais clara (`--bar-destructive`).

### Neutral
- **Mesa** (`#f4f5f2`, `--background`) e **Mesa clara** (`#fdfdfb`, `--background-hi`): o fundo e o centro iluminado do gradiente radial do `body`.
- **Papel** (`#ffffff`, `--card`, `--popover`): molduras, cartões, menus.
- **Neblina** (`#e9ebe7`, `--secondary`, `--muted`): fundos de apoio, selo secundário.
- **Filete** (`#dcdfda`, `--border`, `--input`): bordas, e o fundo do quadro da miniatura enquanto ela carrega.
- **Cinza de texto** (`#5a6168`, `--muted-foreground`): texto secundário e legendas.
- **Barra texto** (`#f1f2ee`, `--bar-foreground`) e **Cinza de barra** (`#9aa1a7`, `--bar-muted`): texto e texto de apoio sobre o grafite.

### Named Rules
**A Regra do Âmbar.** O âmbar marca seleção e foco e o passo atual. Não colore botão, título nem enfeite.

**A Regra das Variáveis.** Cores e fontes só existem como variáveis CSS (`:root` e `@theme inline` em `frontend/index.css`); componentes usam os tokens (`bg-card`, `text-muted-foreground`, `ring-selection`) e nunca um valor literal. Um tema alternativo é outro conjunto das mesmas variáveis num seletor `[data-theme="..."]`, sem tocar nos componentes.

**A Regra da Barra.** Dentro de uma superfície escura, aplique o utilitário `surface-bar`: ele reatribui `--background`, `--foreground`, `--muted`, `--primary`, `--border`, `--input` e `--destructive` aos tokens da barra, e botões, checkbox e texto filhos se ajustam sozinhos.

## Typography

**Fonte única:** Figtree Variable (com `system-ui, sans-serif` de reserva), empacotada com o app via `@fontsource-variable/figtree`; nenhuma fonte vem da internet. `--font-heading` aponta para a mesma família.

**Character:** geométrica e amigável, legível em tamanho pequeno; os números alinham em coluna porque o `body` usa `tabular-nums`.

### Hierarchy
- **Heading** (600, 1.25rem / 20 px): título de cada tela (`h1`).
- **Title** (500, 1rem / 16 px, entrelinha 1.375): título de cartão; 0.875rem nos cartões pequenos.
- **Body** (400, 0.875rem / 14 px): corpo, botões, campos em telas largas.
- **Label** (500, 0.75rem / 12 px): selos, `Kbd`, legenda da moldura, botão `xs`.

### Named Rules
**O Piso de 12 px.** Nenhum texto fica abaixo de 12 px (`text-xs`). Botão `sm` usa 0.8rem (12,8 px). Para hierarquia, varie peso e cor, não encolha o texto.

## Layout

Janela única do app, em monitor Full HD maximizado, e precisa caber em 1366 px de largura. A grade da Revisão é fluida: `grid-cols-[repeat(auto-fill,minmax(8rem,1fr))]` com `gap-3` (12 px); a moldura de miniatura tem 8 rem (128 px) de largura. O ritmo usa a escala de 4 px do Tailwind (gap 1, 1.5, 2, 3, 4). Cartões usam `--card-spacing` de 16 px (12 px no tamanho pequeno). O conteúdo fica numa coluna central de até 56 rem (`max-w-4xl`, 16 px de margem); os tokens `--sidebar-*` apontam para os da barra.

## Elevation & Depth

Híbrido: planos em repouso, com relevo só no que é foto e no que flutua.

### Shadow Vocabulary
- **Moldura** (`--shadow-mount`: `0 1px 2px` a 8% + `0 4px 10px` a 6% do grafite): a moldura de foto em repouso.
- **Moldura em hover** (`--shadow-mount-hover`: `0 2px 4px` a 10% + `0 8px 18px` a 9%): a moldura sob o ponteiro.
- **Barra** (`--shadow-bar`: `0 8px 24px` a 30% + `0 2px 6px` a 20%): reservada à barra escura quando ela flutuar sobre a grade.

Cartões não têm sombra; usam um anel de 1 px (`ring-foreground/10`).

### Named Rules
**A Regra da Foto em Relevo.** Em repouso, só a moldura da foto tem sombra. Cartões, campos e botões ficam planos.

## Shapes

Cantos suaves, base `--radius` de 0,4375 rem (7 px), derivada em `sm` 4,2 px, `md` 5,6 px, `lg` 7 px, `xl` 9,8 px e `4xl` 18,2 px. Botões e campos usam `lg`; cartões, `xl`; selos, a pílula; a moldura de foto, `sm`, quase reta como um slide. O quadro da miniatura dentro da moldura é reto e quadrado (`aspect-square`). Contornos de seleção e foco são anéis (`ring-2` na seleção, `ring-3` no foco do teclado), não bordas.

## Components

### Buttons
- **Shape:** cantos `lg` (7 px); altura 32 px (`default`), 28 (`sm`), 24 (`xs`), 36 (`lg`); versões `icon`, `icon-xs`, `icon-sm`, `icon-lg`.
- **Primary (`default`):** fundo grafite, texto branco; hover a 80%.
- **Outline:** borda filete, fundo `--background`; hover em neblina.
- **Secondary / Ghost / Link:** neblina; sem fundo até o hover; texto sublinhado no hover.
- **Destructive:** vermelho a 10% de fundo, texto vermelho.
- **Foco:** borda e anel de 3 px na cor `--ring` (âmbar) a 50%; ao clicar, desce 1 px.

### Selos (Badge)
Pílula de 20 px, 12 px de texto. Variantes: `default` (grafite), `secondary`, `destructive`, `success` (verde sobre verde tinta, aprovado), `warning` (âmbar texto sobre âmbar tinta), `outline`, `ghost`, `link`.

### Moldura de foto (PhotoMount)
A foto como um slide: `figure` branca com 6 px de margem lateral e superior, quadro quadrado da miniatura sobre `--border`, legenda de 12 px em cinza de texto embaixo (`figcaption`, opcional). Sombra `mount`, que cresce no hover. Selecionada (`data-selected`): fundo âmbar tinta e anel âmbar de 2 px; com foco do teclado, o anel passa a 3 px.

### Barra de seleção (SelectionBar)
Faixa grafite com cantos `lg`, padding 12 x 8 px, texto de 14 px, que aplica `surface-bar`. Hoje está embutida no cartão do grupo da Revisão, com as ações em lote.

### Atalho (Kbd)
Tecla de 12 px, peso 500, fundo branco, borda filete com base de 2 px, cantos de 4 px; vai ao lado do rótulo da ação.

### Campos, caixas e diálogos
Campo com 32 px, cantos `lg`, borda `--input`, anel de foco âmbar; `Select`, `Combobox`, `Checkbox`, `Textarea`, `Field` e `Dialog` seguem os mesmos tokens e estados.

## Do's and Don'ts

### Do:
- **Do** usar só tokens: `bg-card`, `text-muted-foreground`, `ring-selection`, `shadow-mount`; valor literal de cor ou de fonte fica fora dos componentes.
- **Do** criar uma variante no componente do design system (`Badge`, `Button`) quando faltar uma; não sobrescrever com `className`.
- **Do** mostrar o atalho com `Kbd` ao lado da ação que ele dispara.
- **Do** usar `surface-bar` ao pôr conteúdo sobre o grafite.
- **Do** manter o texto em 12 px ou mais.

### Don't:
- **Don't** usar âmbar como cor de marca em botão, título ou enfeite.
- **Don't** pôr sombra em cartão, campo ou botão em repouso.
- **Don't** carregar fonte da internet; a Figtree vai com o app.
- **Don't** redefinir uma cor num tema fora do conjunto de variáveis do seletor `[data-theme="..."]`.

## Direção para as telas redesenhadas

O desenho da Mesa de luz traz peças que ainda não estão no app. Quando as telas forem redesenhadas, elas seguem o desenho:

- a barra escura de passos do fluxo no topo, com o passo atual em âmbar;
- a lupa da Revisão: painel lateral com a foto grande, as tags e os atalhos;
- a legenda de hora embaixo de cada moldura;
- a barra de seleção flutuante sobre a grade (hoje ela fica dentro do cartão do grupo), com a sombra `--shadow-bar` já definida.

## Divergências registradas

O menu de hoje é uma faixa clara no topo, com os botões `ghost` e `secondary` (tela atual); a barra escura de passos a substitui quando entrar. A legenda da moldura (`caption`) hoje leva o caminho relativo, o tamanho ou um rótulo, não a hora.
