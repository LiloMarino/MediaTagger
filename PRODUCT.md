# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Quem organiza as próprias fotos e vídeos no digiKam com uma árvore de tags e quer que a mídia nova (do celular, de um HD antigo) chegue ao acervo rotulada do mesmo jeito. Usa o MediaTagger de tempos em tempos, em sessões longas: a mídia acumula na pasta de entrada e, numa sentada, passa por centenas ou milhares de fotos de uma vez. A Revisão, a grade onde se aprova o que o modelo sugeriu, é onde se passa a maior parte do tempo; Entrada, Aplicar e Histórico são passagens rápidas.

## Product Purpose

Levar a mídia nova da pasta de entrada até a Biblioteca do digiKam já com as tags, sugeridas por um modelo de visão que roda na própria máquina e aprovadas na tela. Sucesso é a mídia chegar ao digiKam com as tags certas, sem nenhum arquivo perdido nem editado, e com menos tempo de revisão do que rotular à mão.

## Positioning

O modelo escolhe só entre as tags que o acervo já usa, e mede o próprio acerto nas fotos já rotuladas antes de quem usa confiar nele. Nenhuma foto sai do computador. Nenhum arquivo muda sem uma prévia confirmada, e toda execução se desfaz pelo Histórico.

## Operating Context

- App local para Windows, numa janela própria (`pywebview`), em monitor Full HD com a janela maximizada; precisa caber também numa janela de 1366 px de largura.
- O fluxo: celular → pasta de entrada → MediaTagger (Entrada, Duplicatas, Limpeza, Classificação, Revisão, Aplicar) → Biblioteca, uma pasta por ano → digiKam, que importa as tags e cuida de rostos, buscas e do resto do acervo.
- O modelo roda num servidor local compatível com a API da OpenAI (LM Studio, Ollama); um lote leva horas e roda em segundo plano, numa fila.
- As tags vão para sidecars XMP; a mídia original é só lida.

## Capabilities and Constraints

- Telas: Início, Entrada, Duplicatas, Limpeza, Classificação (Lote, Uma foto, Medir acerto), Revisão, Aplicar, Lixeira, Histórico, Configuração, Diagnóstico, mais o assistente de primeiro uso e o painel de tarefas.
- A Revisão mostra milhares de miniaturas, agrupadas por evento (grupos pelo tempo) e por tag, com uma decisão por grupo: aceitar a sugestão, trocar pela alternativa ou deixar sem tag.
- Toda ação que muda arquivo tem prévia e confirmação; o que sai do fluxo vai para a lixeira do app até ela ser esvaziada.
- Interface em pt-BR. Stack do frontend: React, Vite, Tailwind, shadcn/ui (sobre `@base-ui/react`) e TanStack Query.
- Termos do produto: Entrada (pasta de entrada), Biblioteca (a coleção do digiKam), evento, tag, sidecar, lixeira do app.

## Brand Commitments

- Nome: MediaTagger.
- Ícone: a tag do Lucide, branca, num quadrado escuro.
- Voz direta e calma: frases curtas, sem jargão, dizendo o que vai acontecer com os arquivos antes de acontecer. Ex.: "42 fotos vão para Biblioteca/2024. Nada é apagado."

## Evidence on Hand

As telas e os testes usam só fotos sintéticas, geradas com Pillow. Não há depoimentos, números de uso nem capturas de acervo real, e nenhum deles deve ser inventado.

## Product Principles

1. As fotos são o conteúdo: a interface recua e deixa a grade ser lida.
2. Nada acontece com um arquivo sem que a tela tenha dito antes o que vai acontecer.
3. Sessões longas pedem conforto: densidade alta sem cansar, ações em lote, teclado.
4. O modelo sugere, quem usa decide: a sugestão aparece como sugestão, com o acerto medido ao lado.
