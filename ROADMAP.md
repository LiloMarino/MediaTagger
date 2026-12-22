<!-- ARQUIVO GERADO POR scripts/roadmap.py (skill feature-roadmap) -- NÃO EDITAR À MÃO. -->

> ⚠️ **Este arquivo é gerado automaticamente — não edite manualmente.** Toda mudança (inserir/atualizar/concluir/descartar/remover um item, cadastrar ou atualizar uma necessidade/decisão/marco, o cabeçalho) passa por `scripts/roadmap.py` (ver `SKILL.md`); uma edição direta aqui é sobrescrita sem aviso na próxima regeneração.

# Roadmap do MediaTagger

> Kanban do projeto, segue a metodologia da skill `feature-roadmap`. Companion: [DECISIONS.md](DECISIONS.md) — lá está o "porquê" (necessidades `N#` e decisões `D#`); aqui fica só o "o quê construir, em que ordem e em que estado está".
>
> **Regra de sincronização:** os dois documentos usam os mesmos IDs (`N#`, `D#`) e devem sempre concordar sobre a decisão vigente de cada item.
>
> **Última mudança (2026-12-22):** Concluídos o inventário do HD (F15) e o modo sem digiKam (F21); a ferramenta de medição da descoberta de categorias (F16) está pronta para rodar no computador de quem usa.

## Glossário

> Descrição completa de cada `N#`/`D#` em `DECISIONS.md`; `F#` é espelho do kanban abaixo. "Condiciona" é derivado dos cards: as `F#` que citam aquele `N#`/`D#`.

| ID | Tipo | Resumo | Marco | Condiciona (F#) | Esforço | Custo-benefício | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **N1** | — | Mídia nova do celular entra na Biblioteca já rotulada | — | [F1](#f1), [F2](#f2), [F3](#f3), [F4](#f4), [F5](#f5), [F6](#f6), [F7](#f7), [F8](#f8), [F9](#f9), [F10](#f10), [F11](#f11), [F12](#f12), [F13](#f13), [F14](#f14), [F20](#f20), [F22](#f22), [F23](#f23), [F24](#f24), [F25](#f25), [F28](#f28), [F29](#f29), [F30](#f30), [F31](#f31), [F32](#f32), [F33](#f33), [F34](#f34), [F35](#f35), [F36](#f36), [F37](#f37), [F39](#f39), [F40](#f40), [F41](#f41), [F42](#f42), [F43](#f43), [F44](#f44), [F45](#f45), [F47](#f47), [F49](#f49), [F50](#f50), [F51](#f51), [F52](#f52), [F53](#f53), [F54](#f54), [F55](#f55), [F56](#f56), [F57](#f57), [F58](#f58), [F59](#f59), [F60](#f60), [F61](#f61), [F62](#f62), [F63](#f63), [F64](#f64), [F65](#f65), [F66](#f66), [F67](#f67), [F68](#f68) | — | — | — |
| **N2** | — | Organizar o HD bagunçado | — | [F6](#f6), [F14](#f14), [F15](#f15), [F16](#f16), [F18](#f18), [F22](#f22), [F33](#f33) | — | — | — |
| **N3** | — | Usar sem o digiKam | — | [F21](#f21) | — | — | — |
| [**F12**](#f12) | Spike | Teste do digiKam numa cópia | M2 | — | Baixo | Excelente | ⏳ |
| [**F16**](#f16) | Spike | Descoberta de categorias por embeddings: ferramenta de medição | M4 | — | Médio | Bom | ⏳ |
| [**F18**](#f18) | Feature | Documentos do HD | — | — | Alto | Incerto | 💤 |
| [**F40**](#f40) | Melhoria | Tema alternativo Fichário | — | — | Baixo | Médio | 💤 |
| [**F45**](#f45) | Spike | Meta-classificador da confiança | — | — | — | — | 🔍 |
| [**F47**](#f47) | Spike | Dono do evento pelos rostos | — | — | — | — | 🔍 |
| [**F49**](#f49) | Spike | Medir com repetição: autoconsistência e exemplos visuais | — | — | — | — | 🔍 |

<details>
<summary><strong>Concluído / decidido / descartado (77 itens — clique pra expandir)</strong></summary>

| ID | Tipo | Resumo | Marco | Condiciona (F#) | Esforço | Custo-benefício | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **D1** | — | Escopo: foto e vídeo, num projeto só | — | [F14](#f14), [F15](#f15), [F18](#f18) | — | — | ✅ |
| **D2** | — | Integração com o digiKam: sidecar antes do primeiro scan, banco só lido | — | [F2](#f2), [F12](#f12), [F13](#f13), [F21](#f21) | — | — | ✅ |
| **D3** | — | Formato do sidecar | — | [F1](#f1), [F10](#f10), [F11](#f11), [F12](#f12), [F14](#f14) | — | — | ✅ |
| **D4** | — | Taxonomia: a árvore do digiKam é a lista fechada | — | [F2](#f2), [F3](#f3), [F13](#f13), [F16](#f16), [F21](#f21), [F35](#f35), [F42](#f42), [F64](#f64), [F65](#f65) | — | — | ✅ |
| **D5** | — | Eventos: grupos pelo tempo, classificados com o contexto do acervo | — | [F8](#f8), [F14](#f14), [F35](#f35), [F41](#f41), [F42](#f42), [F62](#f62) | — | — | ✅ |
| **D6** | — | App local: interface web numa janela própria | — | [F1](#f1), [F5](#f5), [F9](#f9), [F20](#f20), [F23](#f23), [F24](#f24), [F25](#f25), [F26](#f26), [F52](#f52), [F56](#f56), [F66](#f66) | — | — | ✅ |
| **D7** | — | Operação: segundo plano, prévia e servidor só local | — | [F1](#f1), [F4](#f4), [F5](#f5), [F7](#f7), [F10](#f10), [F11](#f11), [F22](#f22), [F28](#f28), [F30](#f30), [F31](#f31), [F32](#f32), [F33](#f33), [F34](#f34), [F38](#f38), [F51](#f51), [F55](#f55), [F57](#f57) | — | — | ✅ |
| **D8** | — | Modelo de visão: servidor local e modelo à escolha de quem usa | — | [F1](#f1), [F3](#f3), [F4](#f4), [F29](#f29), [F35](#f35), [F39](#f39), [F42](#f42), [F44](#f44), [F67](#f67) | — | — | ✅ |
| **D9** | — | Arquivos: mover, nunca editar nem apagar | — | [F10](#f10), [F11](#f11), [F22](#f22) | — | — | 🔁 |
| **D10** | — | Embeddings só na descoberta de categorias do HD | — | — | — | — | 🔁 |
| **D11** | — | Re-rotular mídia que o digiKam já conhece fica com o digiKam | — | — | — | — | ✅ |
| **D12** | — | Arquivos: mover, e o que sai do fluxo vai para a lixeira do app | — | [F32](#f32), [F33](#f33), [F34](#f34), [F39](#f39), [F57](#f57), [F61](#f61) | — | — | ✅ |
| **D13** | — | Sugestão por evidências, com raciocínio do modelo e índice que aprende com a Revisão | — | [F16](#f16), [F41](#f41), [F42](#f42), [F43](#f43), [F44](#f44), [F45](#f45), [F47](#f47), [F49](#f49), [F62](#f62), [F63](#f63), [F65](#f65) | — | — | ✅ |
| **D14** | — | Classificação em cascata: do sinal barato ao modelo caro | — | [F62](#f62), [F63](#f63), [F64](#f64), [F65](#f65), [F67](#f67), [F68](#f68) | — | — | ✅ |
| **D15** | — | Revisão: uma decisão por grupo, sem ação destrutiva | — | [F66](#f66), [F67](#f67), [F68](#f68) | — | — | ✅ |
| **D16** | — | Papel do app: com o digiKam, só sugere; sem o digiKam, cuida das tags inteiras | — | [F21](#f21) | — | — | ✅ |
| [**F1**](#f1) | Feature | Esqueleto do app, configuração e diagnóstico | M1 | — | — | — | ✅ |
| [**F2**](#f2) | Feature | Leitor do banco do digiKam | M1 | — | — | — | ✅ |
| [**F3**](#f3) | Feature | Classificar uma mídia | M1 | — | — | — | ✅ |
| [**F4**](#f4) | Feature | Avaliação: o quanto confiar no modelo | M1 | — | — | — | ✅ |
| [**F5**](#f5) | Feature | Inventário com cache retomável | M2 | — | — | — | ✅ |
| [**F6**](#f6) | Feature | Duplicatas, exatas e perceptuais | M2 | — | — | — | ✅ |
| [**F7**](#f7) | Feature | Classificação em lote | M2 | — | — | — | ✅ |
| [**F8**](#f8) | Feature | Eventos pelo tempo, com nome sugerido | M2 | — | — | — | ✅ |
| [**F9**](#f9) | Feature | Tela de revisão | M2 | — | — | — | ✅ |
| [**F10**](#f10) | Feature | Gravar os sidecars | M2 | — | — | — | ✅ |
| [**F11**](#f11) | Feature | Levar para a Biblioteca e conferir | M2 | — | — | — | ✅ |
| [**F13**](#f13) | Docs | Guia de uso: da mídia sem organização à Biblioteca | M2 | — | — | — | ✅ |
| [**F14**](#f14) | Feature | Vídeo: quadros-chave, classificação e sidecar | M3 | — | — | — | ✅ |
| [**F15**](#f15) | Feature | Inventário do HD | M4 | — | — | — | ✅ |
| [**F17**](#f17) | Spike | Re-rotular mídia que o digiKam já conhece | — | — | — | — | 🚫 |
| [**F19**](#f19) | Spike | Classificador por vizinhança com embedding de imagem | — | — | — | — | 🚫 |
| [**F20**](#f20) | Feature | Executável para Windows | M2 | — | — | — | ✅ |
| [**F21**](#f21) | Feature | Modo sem digiKam: o app cuida das tags e organiza por ano e evento | — | — | — | — | ✅ |
| [**F22**](#f22) | Feature | Mover duplicatas, com o diário e o desfazer | M2 | — | — | — | ✅ |
| [**F23**](#f23) | Feature | Identidade visual e design system | M2 | — | — | — | ✅ |
| [**F24**](#f24) | Melhoria | Redesenho das telas restantes | M2 | — | — | — | ✅ |
| [**F25**](#f25) | Melhoria | Ícone na janela e no executável | M2 | — | — | — | ✅ |
| [**F26**](#f26) | Manutenção | Estrutura em backend/ e frontend/, com pnpm dev na raiz | M2 | — | — | — | ✅ |
| [**F27**](#f27) | Performance | Testes rápidos | M2 | — | — | — | ✅ |
| [**F28**](#f28) | Melhoria | Menu pelo fluxo, configuração na tela de cada etapa e salvamento automático | M2 | — | — | — | ✅ |
| [**F29**](#f29) | Melhoria | O modelo carregado no servidor, e a imagem a 1024 px | M2 | — | — | — | ✅ |
| [**F30**](#f30) | Feature | Assistente de primeiro uso | M2 | — | — | — | ✅ |
| [**F31**](#f31) | Feature | Painel de tarefas, com fila e tempo restante | M2 | — | — | — | ✅ |
| [**F32**](#f32) | Feature | Lixeira do app | M2 | — | — | — | ✅ |
| [**F33**](#f33) | Melhoria | Duplicatas como no digiKam: detectar só marca | M2 | — | — | — | ✅ |
| [**F34**](#f34) | Feature | Limpeza: descartar prints, fotos tremidas e o que não vai para o acervo | M2 | — | — | — | ✅ |
| [**F35**](#f35) | Melhoria | Classificação por grupo com o contexto do acervo, e o acerto medido por grupo | M2 | — | — | — | ✅ |
| [**F36**](#f36) | Correção | Correções da Revisão | M2 | — | — | — | ✅ |
| [**F37**](#f37) | Performance | Executável mais leve | M3 | — | — | — | ✅ |
| [**F38**](#f38) | Manutenção | Migrações num ponto de partida só | M3 | — | — | — | ✅ |
| [**F39**](#f39) | Spike | Ensaio de ponta a ponta com o modelo real | M3 | — | — | — | ✅ |
| [**F41**](#f41) | Melhoria | Medir acerto por nível e com evento inédito | M3 | — | — | — | ✅ |
| [**F42**](#f42) | Feature | Sugestão por evidências: calendário, fotos parecidas e origem | M3 | — | — | — | ✅ |
| [**F43**](#f43) | Feature | Índice que aprende com a Revisão | M3 | — | — | — | ✅ |
| [**F44**](#f44) | Spike | Testes rápidos do pedido ao modelo | M3 | — | — | — | ✅ |
| [**F46**](#f46) | Spike | Grupos e lugares por semelhança | — | — | — | — | 🚫 |
| [**F48**](#f48) | Feature | Lugar como evidência: GPS e nome da cidade | — | — | — | — | 🚫 |
| [**F50**](#f50) | Correção | Correções do playtest de 14/12 | M3 | — | — | — | ✅ |
| [**F51**](#f51) | Correção | Parecida desmarcada continua duplicata | M3 | — | — | — | ✅ |
| [**F52**](#f52) | Melhoria | Atalhos do cabeçalho, Duplicatas e Limpeza pela crítica da impeccable | M3 | — | — | — | ✅ |
| [**F53**](#f53) | Melhoria | Duplicatas: semelhança em %, marcar por corte e rolagem contínua | M3 | — | — | — | ✅ |
| [**F54**](#f54) | Melhoria | Limpeza: descarte automático à parte, resolução baixa, filtros por decisão e revisão uma a uma | M3 | — | — | — | ✅ |
| [**F55**](#f55) | Correção | Correções do playtest de 16/12 | M3 | — | — | — | ✅ |
| [**F56**](#f56) | Melhoria | Semelhança, Mantidas e a barra da Limpeza pela crítica da impeccable | M3 | — | — | — | ✅ |
| [**F57**](#f57) | Correção | Envio para a Lixeira: rótulo certo, Cancelar e Desfazer na hora | M3 | — | — | — | ✅ |
| [**F58**](#f58) | Correção | Abas de Duplicatas: seleção que sobrevive à troca e abas à mostra durante a tarefa | M3 | — | — | — | ✅ |
| [**F59**](#f59) | Melhoria | Limpeza: refazer as automáticas só quando um limite mudou | M3 | — | — | — | ✅ |
| [**F60**](#f60) | Melhoria | Limpeza: selecionar todas as fotos da aba | M3 | — | — | — | ✅ |
| [**F61**](#f61) | Melhoria | Lixeira: grade grande, com miniatura e player de vídeo | M3 | — | — | — | ✅ |
| [**F62**](#f62) | Melhoria | Grupos pela imagem e pelo tempo | M5 | — | — | — | ✅ |
| [**F63**](#f63) | Feature | Nível 0: a tag das fotos parecidas, sem o modelo de visão | M5 | — | — | — | ✅ |
| [**F64**](#f64) | Feature | Nível 1: o modelo de visão com a tag ideal | M5 | — | — | — | ✅ |
| [**F65**](#f65) | Feature | Tag nova aprovada vale para os grupos dela e reabre o nível 0 | M5 | — | — | — | ✅ |
| [**F66**](#f66) | Melhoria | Revisão em grade, uma decisão por grupo | M5 | — | — | — | ✅ |
| [**F67**](#f67) | Feature | Nível 2: modelo maior de madrugada ou sem tag | M5 | — | — | — | ✅ |
| [**F68**](#f68) | Docs | Fluxograma da classificação em cascata | M5 | — | — | — | ✅ |

</details>

---

## 🚦 Livre pra pegar

> Derivado do grafo de dependências: os itens que podem ser pegos agora, com toda dependência já ✅. A ordem segue o plano: primeiro os itens de cada versão (ou marco) na ordem dele, depois o resto pelo "Destrava", que é quantos itens em aberto esperam por aquele, direta ou indiretamente. 💤 (sem prioridade) e 🚫 não entram.

| ID | Tipo | Resumo | Marco | Destrava | Esforço | Custo-benefício | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [**F12**](#f12) | Spike | Teste do digiKam numa cópia | M2 · 7º | 0 | Baixo | Excelente | ⏳ |
| [**F16**](#f16) | Spike | Descoberta de categorias por embeddings: ferramenta de medição | M4 · 2º | 0 | Médio | Bom | ⏳ |
| [**F45**](#f45) | Spike | Meta-classificador da confiança | — | 0 | — | — | 🔍 |
| [**F47**](#f47) | Spike | Dono do evento pelos rostos | — | 0 | — | — | 🔍 |
| [**F49**](#f49) | Spike | Medir com repetição: autoconsistência e exemplos visuais | — | 0 | — | — | 🔍 |

---

## 🧭 Marcos

### M1 — Medição

> **Objetivo:** Saber, com números das próprias fotos, o quanto o modelo acerta as tags e quanto tempo leva.
>
> **Serve:** N1
>
> **Progresso:** 4/4 concluídos

| # | ID | Tipo | Resumo | Depende de | Status |
| --- | --- | --- | --- | --- | --- |
| 1 | [**F1**](#f1) | Feature | Esqueleto do app, configuração e diagnóstico | — | ✅ Concluído |
| 2 | [**F2**](#f2) | Feature | Leitor do banco do digiKam | — | ✅ Concluído |
| 3 | [**F3**](#f3) | Feature | Classificar uma mídia | — | ✅ Concluído |
| 4 | [**F4**](#f4) | Feature | Avaliação: o quanto confiar no modelo | — | ✅ Concluído |

### M2 — Entrada → Biblioteca

> **Objetivo:** A mídia nova do celular entra na Biblioteca rotulada e revisada, com volta para qualquer passo.
>
> **Serve:** N1
>
> **Progresso:** 24/25 concluídos

| # | ID | Tipo | Resumo | Depende de | Status |
| --- | --- | --- | --- | --- | --- |
| 1 | [**F5**](#f5) | Feature | Inventário com cache retomável | — | ✅ Concluído |
| 2 | [**F6**](#f6) | Feature | Duplicatas, exatas e perceptuais | — | ✅ Concluído |
| 3 | [**F22**](#f22) | Feature | Mover duplicatas, com o diário e o desfazer | — | ✅ Concluído |
| 4 | [**F7**](#f7) | Feature | Classificação em lote | — | ✅ Concluído |
| 5 | [**F8**](#f8) | Feature | Eventos pelo tempo, com nome sugerido | — | ✅ Concluído |
| 6 | [**F9**](#f9) | Feature | Tela de revisão | — | ✅ Concluído |
| 7 | [**F12**](#f12) | Spike | Teste do digiKam numa cópia | — | ⏳ Pendente |
| 8 | [**F10**](#f10) | Feature | Gravar os sidecars | — | ✅ Concluído |
| 9 | [**F11**](#f11) | Feature | Levar para a Biblioteca e conferir | — | ✅ Concluído |
| 10 | [**F13**](#f13) | Docs | Guia de uso: da mídia sem organização à Biblioteca | — | ✅ Concluído |
| 11 | [**F25**](#f25) | Melhoria | Ícone na janela e no executável | — | ✅ Concluído |
| 12 | [**F20**](#f20) | Feature | Executável para Windows | — | ✅ Concluído |
| 13 | [**F26**](#f26) | Manutenção | Estrutura em backend/ e frontend/, com pnpm dev na raiz | — | ✅ Concluído |
| 14 | [**F27**](#f27) | Performance | Testes rápidos | — | ✅ Concluído |
| 15 | [**F23**](#f23) | Feature | Identidade visual e design system | — | ✅ Concluído |
| 16 | [**F28**](#f28) | Melhoria | Menu pelo fluxo, configuração na tela de cada etapa e salvamento automático | — | ✅ Concluído |
| 17 | [**F29**](#f29) | Melhoria | O modelo carregado no servidor, e a imagem a 1024 px | — | ✅ Concluído |
| 18 | [**F30**](#f30) | Feature | Assistente de primeiro uso | — | ✅ Concluído |
| 19 | [**F31**](#f31) | Feature | Painel de tarefas, com fila e tempo restante | — | ✅ Concluído |
| 20 | [**F32**](#f32) | Feature | Lixeira do app | — | ✅ Concluído |
| 21 | [**F33**](#f33) | Melhoria | Duplicatas como no digiKam: detectar só marca | — | ✅ Concluído |
| 22 | [**F34**](#f34) | Feature | Limpeza: descartar prints, fotos tremidas e o que não vai para o acervo | — | ✅ Concluído |
| 23 | [**F35**](#f35) | Melhoria | Classificação por grupo com o contexto do acervo, e o acerto medido por grupo | — | ✅ Concluído |
| 24 | [**F36**](#f36) | Correção | Correções da Revisão | — | ✅ Concluído |
| 25 | [**F24**](#f24) | Melhoria | Redesenho das telas restantes | — | ✅ Concluído |

### M3 — Primeira versão

> **Objetivo:** A primeira versão sai com foto e vídeo, num executável enxuto e ensaiada de ponta a ponta com o modelo real.
>
> **Serve:** N1
>
> **Progresso:** 20/20 concluídos

| # | ID | Tipo | Resumo | Depende de | Status |
| --- | --- | --- | --- | --- | --- |
| 1 | [**F14**](#f14) | Feature | Vídeo: quadros-chave, classificação e sidecar | — | ✅ Concluído |
| 2 | [**F37**](#f37) | Performance | Executável mais leve | — | ✅ Concluído |
| 3 | [**F38**](#f38) | Manutenção | Migrações num ponto de partida só | — | ✅ Concluído |
| 4 | [**F41**](#f41) | Melhoria | Medir acerto por nível e com evento inédito | — | ✅ Concluído |
| 5 | [**F42**](#f42) | Feature | Sugestão por evidências: calendário, fotos parecidas e origem | — | ✅ Concluído |
| 6 | [**F43**](#f43) | Feature | Índice que aprende com a Revisão | — | ✅ Concluído |
| 7 | [**F44**](#f44) | Spike | Testes rápidos do pedido ao modelo | — | ✅ Concluído |
| 8 | [**F39**](#f39) | Spike | Ensaio de ponta a ponta com o modelo real | — | ✅ Concluído |
| 9 | [**F50**](#f50) | Correção | Correções do playtest de 14/12 | — | ✅ Concluído |
| 10 | [**F51**](#f51) | Correção | Parecida desmarcada continua duplicata | — | ✅ Concluído |
| 11 | [**F52**](#f52) | Melhoria | Atalhos do cabeçalho, Duplicatas e Limpeza pela crítica da impeccable | — | ✅ Concluído |
| 12 | [**F53**](#f53) | Melhoria | Duplicatas: semelhança em %, marcar por corte e rolagem contínua | — | ✅ Concluído |
| 13 | [**F54**](#f54) | Melhoria | Limpeza: descarte automático à parte, resolução baixa, filtros por decisão e revisão uma a uma | — | ✅ Concluído |
| 14 | [**F55**](#f55) | Correção | Correções do playtest de 16/12 | — | ✅ Concluído |
| 15 | [**F56**](#f56) | Melhoria | Semelhança, Mantidas e a barra da Limpeza pela crítica da impeccable | — | ✅ Concluído |
| 16 | [**F57**](#f57) | Correção | Envio para a Lixeira: rótulo certo, Cancelar e Desfazer na hora | — | ✅ Concluído |
| 17 | [**F58**](#f58) | Correção | Abas de Duplicatas: seleção que sobrevive à troca e abas à mostra durante a tarefa | — | ✅ Concluído |
| 18 | [**F59**](#f59) | Melhoria | Limpeza: refazer as automáticas só quando um limite mudou | — | ✅ Concluído |
| 19 | [**F60**](#f60) | Melhoria | Limpeza: selecionar todas as fotos da aba | — | ✅ Concluído |
| 20 | [**F61**](#f61) | Melhoria | Lixeira: grade grande, com miniatura e player de vídeo | — | ✅ Concluído |

### M5 — Classificação em cascata

> **Objetivo:** Resolver o óbvio sem o modelo de visão, achar a tag que falta no acervo e revisar com uma decisão por grupo
>
> **Serve:** N1
>
> **Progresso:** 7/7 concluídos

| # | ID | Tipo | Resumo | Depende de | Status |
| --- | --- | --- | --- | --- | --- |
| 1 | [**F62**](#f62) | Melhoria | Grupos pela imagem e pelo tempo | — | ✅ Concluído |
| 2 | [**F63**](#f63) | Feature | Nível 0: a tag das fotos parecidas, sem o modelo de visão | — | ✅ Concluído |
| 3 | [**F64**](#f64) | Feature | Nível 1: o modelo de visão com a tag ideal | — | ✅ Concluído |
| 4 | [**F65**](#f65) | Feature | Tag nova aprovada vale para os grupos dela e reabre o nível 0 | — | ✅ Concluído |
| 5 | [**F66**](#f66) | Melhoria | Revisão em grade, uma decisão por grupo | — | ✅ Concluído |
| 6 | [**F67**](#f67) | Feature | Nível 2: modelo maior de madrugada ou sem tag | — | ✅ Concluído |
| 7 | [**F68**](#f68) | Docs | Fluxograma da classificação em cascata | — | ✅ Concluído |

### M4 — HD

> **Objetivo:** Saber o que há no HD e levar a mídia dele para a Biblioteca pelo mesmo fluxo.
>
> **Serve:** N2
>
> **Progresso:** 1/2 concluídos

| # | ID | Tipo | Resumo | Depende de | Status |
| --- | --- | --- | --- | --- | --- |
| 1 | [**F15**](#f15) | Feature | Inventário do HD | — | ✅ Concluído |
| 2 | [**F16**](#f16) | Spike | Descoberta de categorias por embeddings: ferramenta de medição | [F7](#f7) | ⏳ Pendente |

### Sem marco

> Os itens ⏳ e 🔍 que ainda não entraram em nenhum marco, do que mais destrava trabalho para o que menos ("Destrava" é quantos itens em aberto esperam por aquele). É daqui que sai o próximo marco; os 💤 ficam só no kanban.

| ID | Tipo | Resumo | Serve | Depende de | Destrava | Status |
| --- | --- | --- | --- | --- | --- | --- |
| [**F45**](#f45) | Spike | Meta-classificador da confiança | N1 | [F41](#f41), [F42](#f42) | 0 | 🔍 Em avaliação |
| [**F47**](#f47) | Spike | Dono do evento pelos rostos | N1 | [F42](#f42) | 0 | 🔍 Em avaliação |
| [**F49**](#f49) | Spike | Medir com repetição: autoconsistência e exemplos visuais | N1 | [F44](#f44) | 0 | 🔍 Em avaliação |

---

## ⏳ Pendente

| ID | Tipo | Resumo | Serve | D# | Marco | Depende de | Esforço | Risco | Valor | Custo-benefício |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **F12** | Spike | Teste do digiKam numa cópia | N1 | D2, D3 | M2 | — | Baixo | Baixo | Alto | Excelente |
| **F16** | Spike | Descoberta de categorias por embeddings: ferramenta de medição | N2 | D13, D4 | M4 | [F7](#f7) | Médio | Baixo | Médio | Bom |

<a id="f12"></a>
**F12 — Teste do digiKam numa cópia.** Pergunta: o caminho da D2 funciona como a leitura do código-fonte indica? Montagem: uma cópia de um pedaço pequeno da Biblioteca e um perfil separado do digiKam (outra configuração e outro banco), com as mesmas opções de metadados. Os casos: (1) mídia nova chega com o sidecar no formato da D3, escrito à mão com o exiftool, e as tags aparecem no digiKam com o caminho exato, sem tag repetida por diferença de grafia; (2) depois disso, uma estrela dada no digiKam regrava o sidecar, e as tags continuam lá; (3) o sidecar chega antes da mídia, com um scan no meio, e nada quebra; (4) uma tag que não existe na árvore é criada no lugar certo. Critério: os quatro casos passam; o que falhar volta para a D2 ou a D3 antes da F10. Gatilho: antes da F10.

<a id="f16"></a>
**F16 — Descoberta de categorias por embeddings.** Pergunta: os nomes que o modelo dá aos grupos que ficaram sem tag se juntam por parecença, além do texto igual que a tag sugerida da D14 já junta ("Praia" e "Litoral" virariam uma sugestão só)? A mídia do HD chega aqui pela pasta de entrada, como mídia nova, então a amostra são os grupos da classificação comum com desfecho "nenhuma destas" ou tag nova, que têm descrição e tag ideal. A ferramenta mora na tela Avaliação: exporta esses grupos num CSV (id do grupo, descrição, tag ideal e uma coluna vazia para quem usa escrever o grupo à mão) numa pasta escolhida; depois lê o CSV preenchido e, para cada modelo de embedding informado (os candidatos `nomic-embed-text` v1.5 e `bge-m3`, pelo nome no servidor local) e cada texto (a descrição, a tag ideal e as duas juntas), gera os embeddings no servidor local, agrupa com o agrupamento hierárquico por cosseno que a classificação já usa, numa faixa de cortes, e compara com os grupos feitos à mão. O resultado mostra, por modelo, texto e corte, quantos grupos à mão saíram iguais e a precisão e a cobertura dos pares, e guarda cada medição. Critério: numa amostra de umas 100 descrições agrupadas à mão, ganha o candidato que reproduz mais desses grupos; no empate, o menor. A medição roda no computador de quem usa, com o servidor do modelo.

---

## 🔍 Em avaliação

| ID | Tipo | Resumo | Serve | D# | Marco | Depende de | Falta |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **F45** | Spike | Meta-classificador da confiança | N1 | D13 | — | [F41](#f41), [F42](#f42) | Se a confiança dada pelo próprio modelo, sem combinação, já basta para separar o que precisa de atenção. |
| **F47** | Spike | Dono do evento pelos rostos | N1 | D13 | — | [F42](#f42) | Como ler os rostos já marcados no digiKam (regiões e pessoas no banco) e se a marcação de rostos das mídias novas pode acontecer antes da sugestão, já que hoje ela vem depois do MediaTagger. |
| **F49** | Spike | Medir com repetição: autoconsistência e exemplos visuais | N1 | D13 | — | [F44](#f44) | Quantas repetições ou que tamanho de amostra separam duas variantes, e se 3× o tempo do lote cabe no uso (uma noite para o acervo novo). |

<a id="f45"></a>
**F45 — Meta-classificador da confiança.** Pergunta: combinar os sinais num classificador pequeno deixa a confiança mais honesta do que a que o modelo de visão declara? Entra uma linha por grupo: o modelo escolheu este candidato?, a confiança dele, a fração dos vizinhos com essa tag, o calendário bateu?, a distância do GPS e a frequência da tag; sai a probabilidade de a sugestão estar certa. Candidatos: regressão logística, árvore de decisão (dá regras legíveis para o "precisa de atenção"), random forest, gradient boosting e combinação bayesiana dos sinais. Também uma sonda linear (regressão logística sobre o embedding de imagem, treinada em segundos no acervo) como segundo voto ao lado dos vizinhos. Treino e teste no acervo, deixando o evento testado de fora. Critério: a confiança alta passa a acertar mais vezes do que a declarada pelo modelo, na mesma amostra.

<a id="f47"></a>
**F47 — Dono do evento pelos rostos.** Pergunta: os rostos já marcados no digiKam ajudam a dizer de quem é o evento ("o aniversário de quem")? Ideia: comparar os rostos das fotos novas, por embedding de rosto, com as pessoas marcadas no acervo, e sugerir como dono a pessoa que mais aparece em destaque. Hoje a marcação de rostos acontece depois do MediaTagger, então o sinal só vale para pessoas que já existem no acervo, e o app nunca grava rostos (D4).

<a id="f49"></a>
**F49 — Medir com repetição: autoconsistência e exemplos visuais.** Pergunta: perguntar a mesma coisa várias vezes e votar deixa a sugestão mais certa e mais estável, e mostrar ao modelo as fotos rotuladas mais parecidas ajuda além dos candidatos em texto? Na F44, a mesma variante rodada duas vezes mudou a resposta de 13 dos 22 grupos (o ramo variou 19 fotos em 69), com temperatura 0: o raciocínio do modelo não sai igual duas vezes. Candidatos: (a) autoconsistência, 3 chamadas por grupo e a resposta da maioria, a 3× o tempo; (b) 2 miniaturas das fotos rotuladas mais parecidas no próprio pedido. Para a medição separar uma variante de outra, o Medir acerto passa a rodar a mesma amostra mais de uma vez e mostrar a faixa entre a menor e a maior, ou a amostra cresce. Critério: o da F44 (ramo, exato, nome novo), contando só a diferença maior que a faixa da repetição.

---

## 💤 Sem prioridade

| ID | Tipo | Resumo | Serve | D# | Marco | Depende de | Esforço | Risco | Valor | Custo-benefício |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **F18** | Feature | Documentos do HD | N2 | D1 | — | [F15](#f15) | Alto | Alto | Médio | Incerto |
| **F40** | Melhoria | Tema alternativo Fichário | N1 | — | — | [F23](#f23), [F24](#f24) | Baixo | Baixo | Baixo | Médio |

<a id="f18"></a>
**F18 — Documentos do HD.** Hoje o inventário (F15) só conta os documentos. O plano: extrair o texto dos PDFs (`pypdf`) e dos documentos do Office (`python-docx`, `openpyxl`), sem OCR; pedir ao modelo uma pasta de destino de uma árvore de pastas definida antes por quem usa, na mesma mecânica de lista fechada das tags; revisar na tela de revisão (F9); e mover com o diário e o Histórico para uma pasta de documentos fora da Biblioteca. Documento escaneado como imagem fica de fora, por exigir OCR. Sem prioridade: a mídia vem primeiro (D1).

<a id="f40"></a>
**F40 — Tema alternativo "Fichário".** Quem usa gostou também da segunda variante da F23, a "Fichário", desenhada na `.claude/trabalho/desenho-f23/` (modo foto `?v=1&tela=revisao&w=1920&foto=1`), e outra pessoa pode preferir ela. Como a F23 deixa cores e fontes só em variáveis CSS, o tema é um segundo conjunto de variáveis sobre as mesmas telas:

- a paleta do Fichário: barra lateral marrom-escura (`#231c17`), fundo de papel (`#ebe9e4`, cartões `#fbfaf7`), azul (`#1f4fa8`) na seleção e no botão principal, vermelho (`#bf3a2b`) no fio de destaque;
- títulos e números em Courier Prime, empacotada com o app, e o corpo em Segoe UI;
- a escolha do tema na Configuração (chave `ui.theme`, `light-table` como padrão ou `card-file`), aplicada como atributo `data-theme` na raiz e salva como as outras chaves.

A forma das telas (a lista em fichas e o fio vermelho da variante) fica a da Mesa de luz: o tema muda cor e letra, não o layout. Gatilho: depois da F24, com todas as telas nos tokens.

---

## ✅ Concluído

| ID | Tipo | Resumo | Serve | D# | Marco |
| --- | --- | --- | --- | --- | --- |
| **F1** | Feature | Esqueleto do app, configuração e diagnóstico | N1 | D6, D7, D3, D8 | M1 |
| **F2** | Feature | Leitor do banco do digiKam | N1 | D2, D4 | M1 |
| **F3** | Feature | Classificar uma mídia | N1 | D4, D8 | M1 |
| **F4** | Feature | Avaliação: o quanto confiar no modelo | N1 | D8, D7 | M1 |
| **F5** | Feature | Inventário com cache retomável | N1 | D6, D7 | M2 |
| **F6** | Feature | Duplicatas, exatas e perceptuais | N1, N2 | — | M2 |
| **F7** | Feature | Classificação em lote | N1 | D7 | M2 |
| **F8** | Feature | Eventos pelo tempo, com nome sugerido | N1 | D5 | M2 |
| **F9** | Feature | Tela de revisão | N1 | D6 | M2 |
| **F10** | Feature | Gravar os sidecars | N1 | D3, D9, D7 | M2 |
| **F11** | Feature | Levar para a Biblioteca e conferir | N1 | D3, D9, D7 | M2 |
| **F13** | Docs | Guia de uso: da mídia sem organização à Biblioteca | N1 | D2, D4 | M2 |
| **F14** | Feature | Vídeo: quadros-chave, classificação e sidecar | N1, N2 | D1, D3, D5 | M3 |
| **F15** | Feature | Inventário do HD | N2 | D1 | M4 |
| **F20** | Feature | Executável para Windows | N1 | D6 | M2 |
| **F21** | Feature | Modo sem digiKam: o app cuida das tags e organiza por ano e evento | N3 | D2, D4, D16 | — |
| **F22** | Feature | Mover duplicatas, com o diário e o desfazer | N1, N2 | D7, D9 | M2 |
| **F23** | Feature | Identidade visual e design system | N1 | D6 | M2 |
| **F24** | Melhoria | Redesenho das telas restantes | N1 | D6 | M2 |
| **F25** | Melhoria | Ícone na janela e no executável | N1 | D6 | M2 |
| **F26** | Manutenção | Estrutura em backend/ e frontend/, com pnpm dev na raiz | — | D6 | M2 |
| **F27** | Performance | Testes rápidos | — | — | M2 |
| **F28** | Melhoria | Menu pelo fluxo, configuração na tela de cada etapa e salvamento automático | N1 | D7 | M2 |
| **F29** | Melhoria | O modelo carregado no servidor, e a imagem a 1024 px | N1 | D8 | M2 |
| **F30** | Feature | Assistente de primeiro uso | N1 | D7 | M2 |
| **F31** | Feature | Painel de tarefas, com fila e tempo restante | N1 | D7 | M2 |
| **F32** | Feature | Lixeira do app | N1 | D12, D7 | M2 |
| **F33** | Melhoria | Duplicatas como no digiKam: detectar só marca | N1, N2 | D12, D7 | M2 |
| **F34** | Feature | Limpeza: descartar prints, fotos tremidas e o que não vai para o acervo | N1 | D12, D7 | M2 |
| **F35** | Melhoria | Classificação por grupo com o contexto do acervo, e o acerto medido por grupo | N1 | D4, D5, D8 | M2 |
| **F36** | Correção | Correções da Revisão | N1 | — | M2 |
| **F37** | Performance | Executável mais leve | N1 | — | M3 |
| **F38** | Manutenção | Migrações num ponto de partida só | — | D7 | M3 |
| **F39** | Spike | Ensaio de ponta a ponta com o modelo real | N1 | D8, D12 | M3 |
| **F41** | Melhoria | Medir acerto por nível e com evento inédito | N1 | D13, D5 | M3 |
| **F42** | Feature | Sugestão por evidências: calendário, fotos parecidas e origem | N1 | D13, D4, D5, D8 | M3 |
| **F43** | Feature | Índice que aprende com a Revisão | N1 | D13 | M3 |
| **F44** | Spike | Testes rápidos do pedido ao modelo | N1 | D13, D8 | M3 |
| **F50** | Correção | Correções do playtest de 14/12 | N1 | — | M3 |
| **F51** | Correção | Parecida desmarcada continua duplicata | N1 | D7 | M3 |
| **F52** | Melhoria | Atalhos do cabeçalho, Duplicatas e Limpeza pela crítica da impeccable | N1 | D6 | M3 |
| **F53** | Melhoria | Duplicatas: semelhança em %, marcar por corte e rolagem contínua | N1 | — | M3 |
| **F54** | Melhoria | Limpeza: descarte automático à parte, resolução baixa, filtros por decisão e revisão uma a uma | N1 | — | M3 |
| **F55** | Correção | Correções do playtest de 16/12 | N1 | D7 | M3 |
| **F56** | Melhoria | Semelhança, Mantidas e a barra da Limpeza pela crítica da impeccable | N1 | D6 | M3 |
| **F57** | Correção | Envio para a Lixeira: rótulo certo, Cancelar e Desfazer na hora | N1 | D7, D12 | M3 |
| **F58** | Correção | Abas de Duplicatas: seleção que sobrevive à troca e abas à mostra durante a tarefa | N1 | — | M3 |
| **F59** | Melhoria | Limpeza: refazer as automáticas só quando um limite mudou | N1 | — | M3 |
| **F60** | Melhoria | Limpeza: selecionar todas as fotos da aba | N1 | — | M3 |
| **F61** | Melhoria | Lixeira: grade grande, com miniatura e player de vídeo | N1 | D12 | M3 |
| **F62** | Melhoria | Grupos pela imagem e pelo tempo | N1 | D14, D5, D13 | M5 |
| **F63** | Feature | Nível 0: a tag das fotos parecidas, sem o modelo de visão | N1 | D14, D13 | M5 |
| **F64** | Feature | Nível 1: o modelo de visão com a tag ideal | N1 | D14, D4 | M5 |
| **F65** | Feature | Tag nova aprovada vale para os grupos dela e reabre o nível 0 | N1 | D14, D4, D13 | M5 |
| **F66** | Melhoria | Revisão em grade, uma decisão por grupo | N1 | D15, D6 | M5 |
| **F67** | Feature | Nível 2: modelo maior de madrugada ou sem tag | N1 | D14, D15, D8 | M5 |
| **F68** | Docs | Fluxograma da classificação em cascata | N1 | D14, D15 | M5 |

<a id="f1"></a>
**F1 — Esqueleto do app, configuração e diagnóstico.** Cria o pacote `mediatagger` (Python 3.13, uv, hatchling) no molde da D6 e da D7. `server.py` monta o app FastAPI, que escuta só em `127.0.0.1`, com um middleware que confere o `Host` de toda requisição e o `Origin` das que mudam algo, sem CORS, e serve o build do frontend. O ponto de entrada `mediatagger` sobe o servidor numa porta livre, numa thread, e abre a janela do app pelo `pywebview`, com o WebView2 do Windows; se o WebView2 faltar, abre o navegador. `config.py` lê e grava o `config.toml` em `%APPDATA%\mediatagger`, e o estado fica em `%LOCALAPPDATA%\mediatagger`. O frontend nasce em `web/` (React, Vite, Tailwind, shadcn/ui e TanStack Query), com o menu das telas, e o build entra no pacote, para quem instala não precisar de Node; no desenvolvimento, o Vite serve o frontend no navegador. Duas telas nascem aqui. A Configuração, na primeira vez, lê o `%LOCALAPPDATA%\digikamrc` e tira dele o banco e as raízes da coleção; pede a pasta de entrada e a Biblioteca, num campo de caminho com um navegador das pastas do disco servido pelo backend; e pede o endereço do servidor do modelo e o modelo, escolhido da lista que o servidor devolve. O Diagnóstico confere cada pré-requisito e diz o que fazer quando falta um: o servidor do modelo responde, e o modelo escolhido recebe uma imagem pequena de teste e responde no JSON Schema pedido (D8); o exiftool e o ffmpeg estão no PATH; o banco abre só para leitura; e o digiKam está configurado como a D3 precisa (ler os sidecars, nome `nome.ext.xmp`), com gravar só no sidecar como recomendação, que vira aviso. Enquanto faltar algo, o app abre no Diagnóstico. pytest, ruff e pyright desde o primeiro commit, mais o lint, a checagem de tipos e o build do `web/`; nos testes, `APPDATA` e `LOCALAPPDATA` apontam para uma pasta temporária, e o cliente de teste do FastAPI exercita as rotas e o middleware. Gatilho: é o primeiro item.

<a id="f2"></a>
**F2 — Leitor do banco do digiKam.** `digikam/db.py` abre o `digikam4.db` só para leitura e trabalha sobre um snapshot: a API de backup do SQLite copia o banco para o estado do MediaTagger, já com o que ainda está no WAL, e o original nunca é escrito (D2). Do snapshot saem tipos simples: a árvore de tags (tabela `Tags`, com o caminho `A/B/C` montado pelos `pid`), sem o ramo interno do digiKam e sem as tags de pessoa, que a `TagProperties` marca (D4); as tags de cada item (`ImageTags`); e os álbuns e as raízes da coleção (`Albums`, `AlbumRoots`), para ligar cada item ao arquivo no disco. Confere a versão do esquema (`DBVersion` na tabela `Settings`) e avisa quando ela não é a testada. Os testes criam um banco mínimo com o mesmo esquema. Gatilho: logo depois da F1.

<a id="f3"></a>
**F3 — Classificar uma mídia.** `media.py` abre a imagem com Pillow (HEIC pelo `pillow-heif`), aplica a orientação do EXIF, reduz o lado maior a 768 px (configurável) e codifica em JPEG. `llm.py` monta a chamada à API compatível com a da OpenAI (D8), com a imagem em data URL e um `response_format` de JSON Schema: uma lista de até 3 tags de um enum fechado, com a árvore da F2 mais "nenhuma destas" (D4), e uma descrição curta em texto livre, que a F16 aproveita no HD. Uma resposta fora do esquema conta como falha, e a mídia vai para a revisão. O prompt fica na configuração. A tela Testar recebe uma foto arrastada para ela e mostra as tags sugeridas, a descrição e o tempo da chamada, para conferir o modelo e o prompt antes de um lote. Gatilho: com a F2 pronta.

<a id="f4"></a>
**F4 — Avaliação: o quanto confiar no modelo.** Na tela Avaliação, a pessoa escolhe o tamanho da amostra (200 por padrão) e dispara a rodada. É o primeiro trabalho longo do app, e o executor de segundo plano da D7 nasce aqui (um trabalho por vez, progresso na tela, botão de parar, retomada e confirmação ao fechar a janela com um trabalho em andamento), para o inventário e a classificação reaproveitarem. A rodada sorteia uma amostra estratificada das fotos da Biblioteca que já têm tag (algumas de cada tag, para as raras não sumirem), roda a F3 em cada uma sem mostrar as tags verdadeiras e compara. O relatório fala em palavras e sempre com o tamanho da amostra: por tag, "das 10 fotos que têm X, o modelo disse X em 9" e "das 12 vezes que o modelo disse X, 9 estavam certas"; no geral, quantas fotos saíram com todas as tags certas, quantas com alguma errada e quantas caíram em "nenhuma destas"; e o tempo médio por foto, com a projeção de horas para a pasta de entrada atual. Cada rodada fica guardada com o modelo e o prompt usados, e a tela põe duas lado a lado: é com ela que cada pessoa escolhe o modelo que serve na própria máquina (D8). Gatilho: com a F3 pronta e um modelo de visão carregado no servidor.

<a id="f5"></a>
**F5 — Inventário com cache retomável.** Na tela Entrada, o inventário percorre a pasta de entrada em segundo plano (D7) e registra cada mídia num SQLite no estado: caminho, tamanho, mtime, SHA-256, tipo (foto, vídeo, outro), data e miniatura. A data vem do EXIF (`DateTimeOriginal`), depois do nome do arquivo (os padrões de câmera de celular, como `IMG_20240131_153000.jpg`), depois do mtime, e o registro guarda de onde ela veio. A miniatura (lado maior de 320 px, em WebP) nasce aqui, para a revisão abrir rápido (D6). Arquivo já registrado com o mesmo tamanho e mtime é pulado, então parar e rodar de novo continua de onde parou. A tela inicial passa a mostrar quantas mídias há em cada etapa (inventariadas, classificadas, revisadas, gravadas e na Biblioteca). Gatilho: abre o M2, depois do portão do M1.

<a id="f6"></a>
**F6 — Duplicatas.** Acha mídia repetida dentro da entrada e contra a Biblioteca. A mesma foto costuma chegar com bytes diferentes: o programa que catalogou a cópia da Biblioteca pode ter regravado os metadados dentro do arquivo, e aí o SHA-256 do arquivo não bate, mesmo com a imagem idêntica. Por isso a comparação exata é pelo conteúdo: na foto, o SHA-256 dos pixels decodificados, já na orientação do EXIF (Pillow); no vídeo, o hash dos pacotes de cada stream, sem o contêiner (`ffmpeg -i <vídeo> -map 0 -c copy -f streamhash -`). A perceptual pega o mesmo conteúdo recomprimido ou redimensionado, como a foto que voltou de um aplicativo de mensagem: pHash pelo pacote `imagehash`, comparado pela distância de Hamming (quantos dos 64 bits dos dois hashes diferem: 0 é a mesma imagem). O pHash até o limite da configuração só aponta os candidatos: em fotos reais ele dá distância baixa também para imagens diferentes com o mesmo desenho, como prints de um app ou comprovantes. Cada par apontado é conferido nas miniaturas, em tons de cinza, numa grade de 16×16 pedaços, e só vira duplicata se nenhum pedaço diferir mais que um limite fixo, calibrado em pares conhecidos: a recompressão muda pouco todos os pedaços, e um número trocado muda muito um pedaço. Rajada, duas fotos seguidas da mesma cena, não é duplicata. Vale o primeiro candidato que passa. Os hashes da Biblioteca são calculados uma vez, a partir da ligação item ↔ arquivo da F2, e ficam no cache. O resultado é uma marca no item ("duplicata de …", com o caminho do original e o tipo, exata ou perceptual), que a F22 mostra lado a lado e leva para a pasta de duplicatas antes da classificação, sem apagar nada. **Aceite:** num par sintético com a mesma imagem e metadados diferentes dentro do arquivo, a F6 marca duplicata exata. Gatilho: depois da F5.

<a id="f7"></a>
**F7 — Classificação em lote.** Na tela Classificação, um botão roda a F3, em segundo plano (D7), em todas as fotos do inventário que ainda não têm resposta, e grava cada resposta no cache assim que ela chega. Parar e rodar de novo continua de onde parou. Dois limites opcionais deixam o lote rodar de madrugada sem passar da hora: um número máximo de mídias e um horário para parar. As duplicatas marcadas pela F6 são puladas. Uma resposta inválida fica registrada como falha, e a mídia vai para a revisão. Gatilho: depois da F6.

<a id="f8"></a>
**F8 — Eventos pelo tempo, com nome sugerido.** No fim da classificação em lote (F7), as fotos são agrupadas pela data da F5: uma sequência sem intervalo maior que o limite (3 h para começar, configurável) é um evento, e um grupo com menos de 5 fotos (configurável) fica como fotos avulsas. Para cada evento, uma chamada ao modelo leva um mosaico de até 9 miniaturas e a lista dos tipos de evento que já existem na árvore (os filhos do ramo de eventos escolhido na configuração), e pede um tipo da lista ou "novo", com um nome sugerido. O nome é só sugestão: a tag nova nasce aprovada na revisão (D5). Gatilho: depois da F7.

<a id="f9"></a>
**F9 — Tela de revisão.** A tela Revisão mostra uma grade agrupada por evento e, fora dos eventos, pela tag sugerida, com a miniatura (F5) e as tags sugeridas. As duplicatas não passam por aqui: as marcadas saem da entrada na F22, e a que fica desmarcada lá segue como mídia comum. As ações: aprovar o grupo inteiro; trocar ou acrescentar tag em várias mídias de uma vez, com busca na árvore; aprovar o nome de um evento novo; rejeitar uma mídia. Tudo vira um rascunho no cache, e nada toca arquivo até a gravação (F10). Uma mídia revisada guarda a marca do que foi revisto: se uma nova classificação mudar a sugestão, ela volta para a fila. A grade carrega sob demanda, para uma entrada de milhares de mídias abrir rápido (D6). Gatilho: depois da F8.

<a id="f10"></a>
**F10 — Gravar os sidecars.** Na tela Aplicar, a prévia mostra o que o rascunho aprovado na revisão (F9) vai escrever: quantos sidecars nascem, quantos ganham tags e quais. Com a confirmação, o trabalho roda em segundo plano (D7) e escreve o sidecar de cada mídia no formato da D3, ainda na pasta de entrada. `xmp.py` mantém um exiftool aberto em `-stay_open` e escreve os seis campos de tag; o sidecar novo nasce com o XMP que já estava embutido na mídia. Antes de cada escrita, o diário da F22 registra o que vai mudar e guarda uma cópia do sidecar anterior, se havia um, e o Histórico passa a desfazer escritas de sidecar, devolvendo cada um ao estado anterior (D9). Gatilho: depois da F12, que confirma o formato numa cópia.

<a id="f11"></a>
**F11 — Levar para a Biblioteca e conferir.** A prévia da tela Aplicar passa a mostrar também para onde cada mídia vai, e a confirmação, depois de gravar os sidecars, move cada mídia que já tem o sidecar escrito para a pasta do ano dela na Biblioteca, pela data da F5 (`Biblioteca/2024`): o sidecar primeiro, a mídia depois (D3). As rejeitadas vão para a pasta própria delas, escolhida na configuração e fora da coleção; as duplicatas já saíram da entrada na F22. Um nome que já existe no destino nunca é sobrescrito: se for a mesma mídia (mesmo hash), ela vai para as duplicatas; se não for, fica na entrada e aparece no relatório. Cada movimento entra no diário da F22 antes de acontecer, e o Histórico desfaz movimentos também (D9). Depois de o digiKam procurar itens novos, o botão Conferir olha no banco (F2) se cada mídia movida está lá com as tags que o sidecar levou, e lista as que faltam. Gatilho: depois da F10.

<a id="f13"></a>
**F13 — Guia de uso: da mídia sem organização à Biblioteca.** Um guia curto, com um diagrama mermaid por situação e pouco texto. O fluxo principal é o do digiKam: celular ou HD → MediaTagger → digiKam. O MediaTagger cuida da etapa das tags (duplicatas, sugestão, revisão, sidecar e mudança para a pasta do ano) e o digiKam, do resto: no primeiro scan importa as tags do sidecar e daí em diante reconhece os rostos, busca e gerencia o acervo. O guia cobre três situações:
- **Mídia sem organização nenhuma**, num celular ou num HD antigo: o celular manda para uma pasta de entrada no PC pelo Syncthing, o HD é só copiado para ela, e dali o fluxo é o mesmo (Entrada, Classificação, Revisão, Aplicar, Conferir).
- **Já existe uma Biblioteca no digiKam e chega mídia misturada**, parte já catalogada e parte nova: é o que acontece na primeira sincronização de um celular que já foi importado antes, porque o celular manda tudo o que tem. A Entrada separa as duplicatas da Biblioteca (F6), que vão para a pasta de duplicatas, e só a mídia nova segue.
- **Só chega mídia nova**: o caso comum depois da primeira vez, com o mesmo fluxo e sem duplicatas.

O guia diz também o que mantém a entrada limpa com o Syncthing (pasta "Receber somente" com "Ignore Delete" no PC; mover a mídia para fora conta como mudança local, e "Reverter mudanças locais" baixa de novo tudo o que ainda está no celular), o que fazer no digiKam depois da mudança para a Biblioteca (o scan e o reconhecimento de rostos da mídia nova) e onde ficam as rejeitadas e as duplicatas. Uma seção final mostra o fluxo alternativo, sem o digiKam (F21), quando ele existir. Mora em `docs/flow.md`, com um link no README. Gatilho: depois da F11, quando o fluxo inteiro já roda e o guia descreve o que funcionou.

<a id="f14"></a>
**F14 — Vídeo.** O inventário (F5) passa a tratar vídeo: a data vem do `creation_time` do contêiner, lido pelo `ffprobe`, e a miniatura é um quadro do meio. Na classificação por grupo (F35), o vídeo entra no mosaico do grupo pelo quadro do meio; um vídeo sozinho no grupo vai num mosaico 3×2 de 6 quadros espalhados pela duração, extraídos pelo `ffmpeg`, com a instrução de que é um vídeo. A Limpeza e a Revisão mostram a miniatura com a duração, e o sidecar segue a D3 (`video.mp4.xmp`). As duplicatas de vídeo já saem pela F6, pelo hash dos pacotes de cada stream. Vídeo está no escopo pela D1. Gatilho: abre a primeira versão, com o retrabalho do M2 pronto.

<a id="f15"></a>
**F15 — Inventário do HD.** Na tela Entrada, a pessoa escolhe a pasta do HD como origem própria, separada da pasta de entrada, e uma lista de pastas excluídas (as duas na Configuração, na seção `hd`). O inventário do HD é uma leitura leve, só de leitura e retomável: percorre com `os.scandir`, pula as pastas de sistema (as ocultas, `$RECYCLE.BIN`, `System Volume Information`, `lost+found`) e as excluídas, e registra e segue quando uma pasta ou um arquivo não abre. Documentos (PDF, Office, texto) e o resto são contados por extensão e tamanho, sem abrir. Cada foto e vídeo ganha só a impressão digital de conteúdo da F6 (o mesmo hash da Biblioteca, sem miniatura nem pHash comparado), guardada numa tabela própria do HD, com o cache por tamanho e data de modificação. O relatório da origem diz quanto há de cada tipo e quanto ocupa, quantas mídias já estão na Biblioteca como cópia exata, quantas são novas e o que não abriu. O HD não entra na Limpeza, na Classificação nem na Revisão: para levar uma parte dele, quem usa aponta a pasta de entrada para uma pasta do HD, e ela passa pelo fluxo do M2 (D1). A cópia redimensionada (duplicata perceptual) só aparece quando a pasta passa pelo fluxo. Gatilho: abre o M4.

<a id="f20"></a>
**F20 — Executável para Windows.** O PyInstaller empacota o app (o Python, as dependências e o build do `web/`) num executável que abre a janela da F1, e um workflow do GitHub Actions o gera num runner Windows a cada tag de versão e o publica nos Releases. O repositório usa releases imutáveis: depois de publicada, a release não aceita arquivo novo nem troca de tag, então o workflow anexa os arquivos à release ainda em rascunho e só então a publica (o `softprops/action-gh-release` já faz assim). O ExifTool e o FFmpeg vão junto, com as licenças deles numa pasta `licenses/`, e o Diagnóstico os procura primeiro ao lado do executável; o digiKam e o servidor do modelo continuam instalações à parte, que o Diagnóstico aponta quando faltam. O executável leva o nome do produto e a versão (arquivo de versão do PyInstaller, com o número do `pyproject.toml`). O executável sai sem assinatura de código: o SmartScreen avisa "O Windows protegeu o computador" em todo executável que ainda não juntou reputação de downloads, assinado ou não. O README mostra o caminho "Mais informações → Executar assim mesmo" e como conferir o arquivo baixado: a soma SHA-256 que o GitHub mostra ao lado de cada arquivo da release, ou a atestação que a release imutável ganha (`gh release verify-asset`). **Aceite:** a release de teste sai imutável, com o executável anexado, e o executável baixado abre a janela numa máquina sem Python. Gatilho: depois da F13, com o fluxo inteiro rodando e documentado.

<a id="f21"></a>
**F21 — Modo sem digiKam.** O mesmo caminho de Entrada, Limpeza, Duplicatas, Classificação, Revisão e Aplicar para quem não usa o digiKam, que pela D16 deixa o app cuidar das tags inteiras. O modo é escolhido no assistente inicial ("Você usa o digiKam?") e fica na Configuração (`library.mode`: `digikam` ou `folders`); no modo `folders` a etapa do banco do digiKam, a conferência no digiKam e os diagnósticos dele saem. No lugar do banco, um leitor de sidecars monta o mesmo catálogo que o resto do app já consome:

- **Lista de tags:** o app cuida dela. Ela começa com as tags lidas dos sidecars XMP que já estão na Biblioteca e é guardada no estado; uma tela de tags cria, renomeia e apaga tags, e a tag nova aprovada na Revisão entra nela. Renomear ou apagar uma tag muda a lista, que é o que o modelo pode sugerir daí em diante; os sidecars que já estão na Biblioteca não são regravados nesta entrega.
- **Fotos rotuladas e medição:** as mídias da Biblioteca com sidecar rotulado são a verdade do Medir acerto e o índice das fotos parecidas, com a data lida do EXIF e guardada em cache. Sem nenhuma, o Medir acerto fica desligado com um aviso, e o que a Revisão aprova vira referência, como já acontece.
- **Pastas:** a mídia aprovada vai para `Biblioteca/<ano>/<evento>` quando o grupo tem uma tag do ramo de eventos, e para `Biblioteca/<ano>` quando não tem; a tag vai no sidecar, como no fluxo com o digiKam.
- **Duplicatas:** a Biblioteca é varrida a cada inventário, com o cache de hashes por tamanho e data de modificação que já existe.
- **Revisão:** neste modo voltam acrescentar e tirar tags num grupo, já que não há o digiKam para isso (D16).

A escrita do sidecar (D3) e a mudança com o diário (F10, F11) servem igual.

<a id="f22"></a>
**F22 — Mover duplicatas.** Tira da entrada as duplicatas que a F6 marcou, antes de qualquer classificação, para a pasta de duplicatas escolhida na configuração, fora da coleção. A prévia lista cada duplicata ao lado do original (exata ou perceptual) e deixa desmarcar uma por uma; só as exatas vêm marcadas, e a perceptual entra quando você marca. A que fica desmarcada perde a marca e segue o fluxo comum, da classificação em diante. Com a confirmação, o trabalho roda em segundo plano (D7) e move cada arquivo mantendo o caminho relativo dele dentro da entrada; entre discos diferentes, copia, confere o hash e só então remove a origem (D9). O diário nasce aqui: `journal.py`, SQLite no estado, registra cada operação antes de ela acontecer, e a tela Histórico lista as execuções e desfaz uma inteira a partir só do diário. Um nome que já existe na pasta de duplicatas nunca é sobrescrito: o arquivo fica na entrada e aparece no relatório. Não toca sidecar nem a Biblioteca, então não espera o teste do digiKam numa cópia (F12). **Aceite:** num lote sintético com duplicatas exatas, a execução as leva para a pasta de duplicatas, e desfazer devolve cada uma ao caminho original com o mesmo hash. Gatilho: depois da F6.

<a id="f23"></a>
**F23 — Identidade visual e design system.** As telas usam os componentes do shadcn quase como vêm, e o app tem a cara genérica de um painel de SaaS. Antes das telas novas do retrabalho, o projeto ganha uma identidade própria: o tom (uma ferramenta de acervo pessoal de fotos, não um painel de métricas), a paleta, a tipografia, o espaçamento e o modo como as fotos aparecem (a grade, a miniatura, a seleção). O ícone fica o da F25, a tag do Lucide branca num quadrado escuro, e a paleta parte dele. O processo segue a skill design-canvas, com a impeccable desenhando: a crítica das telas de hoje e duas variantes de identidade aplicadas à Revisão e ao Início, lado a lado com o "Hoje", sobre fotos sintéticas; quem usa escolhe uma. A escolhida vira um `DESIGN.md` na raiz, tokens do Tailwind (cores, fontes, raios, espaçamentos) e variantes dos componentes em `shared/components/ui/`; o design system estende o shadcn em vez de trocar de biblioteca, e as telas de hoje passam para os tokens sem mudar de forma. Gatilho: logo depois dos testes rápidos (F27); as telas novas do retrabalho já nascem nele.

**Decidido em 2026-12-12:** quem usa escolheu a variante "Mesa de luz", desenhada na `.claude/trabalho/desenho-f23/` (modo foto `?v=2&tela=revisao&w=1920&foto=1`). O que ela traz:

- a paleta: grafite (`#16191c`) nas barras, a mesa clara (`#f4f5f2`, com o centro mais claro) no fundo, o branco das molduras, o âmbar (`#e3a008`) na seleção, no foco e no passo atual, o verde no que já foi aprovado e o vermelho só no erro; o botão principal é grafite, não colorido;
- a tipografia: Figtree, empacotada com o app (sem fonte da internet), com os números em `tabular-nums`;
- a foto como um slide: miniatura numa moldura branca com sombra leve e uma legenda embaixo (a hora e, quando há, o que muda nela); selecionada, a moldura ganha o fundo e o contorno âmbar;
- o atalho de teclado visível ao lado da ação (`kbd`);
- as variantes que nascem em `shared/components/ui/`: a moldura de foto, o contorno âmbar de seleção e de foco, o `kbd`, o selo de estado (aprovado, aviso, erro) e a barra de seleção escura;
- cores e fontes moram só em variáveis CSS (os tokens), e os componentes usam os tokens: um tema alternativo é um conjunto de variáveis, sem tocar nos componentes.

Fica com outros cards o que muda a forma das telas: a barra de cima com os passos do fluxo é o menu da F28; a lupa da Revisão (painel lateral com a foto grande, as tags e os atalhos) e as legendas de grupo vão com a F36 e a F24. A "Fichário", a outra variante, fica guardada como tema alternativo (F40).

<a id="f24"></a>
**F24 — Redesenho das telas restantes.** Os cards do retrabalho já fazem no design system da F23 as telas que eles criam ou mudam: o assistente, o painel de tarefas, Duplicatas, Limpeza, Classificação, Lixeira e a barra da Revisão. Sobram as que ficam como estão por dentro: Início, Entrada, a grade e os grupos da Revisão, Aplicar, Histórico, Configuração e Diagnóstico. Cada uma passa para os tokens e os componentes da F23, pela skill design-canvas: a crítica da tela de hoje e, na Revisão, que é onde se passa mais tempo, com milhares de fotos em grade, duas variantes ao lado do "Hoje" para quem usa escolher; nas outras, a forma segue o `DESIGN.md`, sem variantes. O fluxo de cada tela fica como está; muda a forma. Gatilho: depois das correções da Revisão (F36), com as telas novas prontas.

<a id="f25"></a>
**F25 — Ícone na janela e no executável.** O navegador mostra o favicon (`web/public/favicon.svg`), mas a janela do app e o executável mostram o ícone genérico do Python. O mesmo desenho do favicon vira um `.ico` com os tamanhos que o Windows usa (16 a 256 px), que entra no executável pelo PyInstaller (F20) e na janela do `pywebview`, também quando o app roda pelo `uv run`. Quando a identidade visual (F23) trouxer um ícone novo, ele substitui este arquivo nos três lugares de uma vez. Gatilho: junto da F20.

<a id="f26"></a>
**F26 — Estrutura em `backend/` e `frontend/`, com os comandos na raiz.** O que muda por dentro:

- o pacote Python sai de `src/mediatagger/` para `backend/`, com um `main.py` na raiz que abre o app; os imports passam de `mediatagger.` para `backend.` num comando só sobre a lista de arquivos, e o `pyproject.toml`, o `alembic.ini`, o `.spec` do PyInstaller e o workflow de release seguem o caminho novo;
- o `web/` vira `frontend/`, sem a pasta `src/`, com o código em `features/` (uma pasta por etapa: entrada, duplicatas, classificação, revisão, aplicar, histórico, configuração, diagnóstico), `pages/` (as rotas, finas, que montam as features), `layouts/` (o `AppLayout`) e `shared/` (os componentes do shadcn em `shared/components/ui/`, os utilitários e o cliente da API); cada arquivo vai para o ancestral comum mais baixo de quem o usa;
- o gerenciador do frontend passa de npm para pnpm, e o formatador `oxfmt` entra ao lado do `oxlint`;
- um `package.json` na raiz junta os comandos: `pnpm setup` (instala o Python e o frontend), `pnpm dev` (o servidor em modo dev na porta 8765 e o Vite, juntos, pelo `concurrently`: o app abre no navegador e recarrega ao salvar), `pnpm check` (ruff, pyright, oxlint, oxfmt, tsc e a checagem do schema da API), `pnpm test` e `pnpm build` (o frontend e o executável).

O que não muda por fora: as rotas, as telas, a configuração e o estado de quem usa. O CLAUDE.md, o README, o guia e a D6 passam a citar os caminhos e os comandos novos. Conferência: `pnpm check`, `pnpm test` e `pnpm build` verdes, o executável abre a janela, e `git log --follow` acha a história de um arquivo movido (os arquivos andam com `git mv`, num commit sem mudança de conteúdo, antes dos ajustes). Gatilho: é o primeiro do retrabalho, porque todo card seguinte mexe nos arquivos que ele move.

<a id="f27"></a>
**F27 — Testes rápidos.** Hoje a suíte tem 626 testes e leva 137 s no relógio de parede (`uv run pytest`, na máquina de desenvolvimento), num núcleo só do processador. Para onde vai o tempo, pelo `--durations`:

- ~32 s na preparação: cada teste cria o banco de estado rodando as migrações do zero (até 0,36 s cada);
- ~30 s nos testes da janela e de imagem; os da janela sobem um servidor de verdade (~3 s cada);
- 8 s num teste só, o da calibração do limite de semelhança das duplicatas;
- ~1 s em cada teste que usa o exiftool, que abre um processo novo a cada vez.

O plano, um passo por vez, cada um medido: rodar em paralelo com o `pytest-xdist` (`-n auto`), já que o `tmp_path`, o `APPDATA` e o `LOCALAPPDATA` são isolados por teste; migrar o banco uma vez por sessão e copiar o arquivo para cada teste; um processo do exiftool por worker, compartilhado entre os testes; e imagens menores nos testes de semelhança, mantendo o que cada um prova. Como medir: `pnpm test` três vezes com a máquina parada, a mediana do relógio de parede, antes e depois de cada passo; a saída não muda (o mesmo número de testes, todos passando). A execução segue a skill performance-tuning. **Aceite:** a suíte inteira roda em menos de 30 s, na mediana de três rodadas. Gatilho: logo depois da reorganização (F26), antes dos cards que acrescentam testes.

<a id="f28"></a>
**F28 — Menu pelo fluxo e configuração na tela de cada etapa.** Hoje o menu lista as telas fora da ordem de uso, com Testar e Avaliação no meio das etapas do dia a dia, e todo ajuste mora numa tela de Configuração só, com um botão de salvar: quem quer mudar a tolerância das duplicatas sai da tela de Duplicatas para achar o campo. No uso, isso perdeu quem chegava e obrigou a ir e voltar. O que muda:

- o menu segue o fluxo, Entrada → Duplicatas → Classificação → Revisão → Aplicar, com Histórico e Configuração à parte, no rodapé do menu; Limpeza e Lixeira entram com os cards delas (F34, F32);
- a Classificação ganha abas: "Lote" (a de hoje), "Uma foto" (o Testar de hoje) e "Medir acerto" (a Avaliação de hoje);
- cada ajuste vai para a tela da etapa que ele afeta: a tolerância das duplicatas na Duplicatas; o limite de mídias e o horário de parar na aba Lote; o servidor do modelo, o modelo, o prompt e o tamanho da imagem num "Avançado" da Classificação; a pasta de entrada e a Biblioteca na Entrada; e o banco do digiKam na Configuração, que fica com o que não é de etapa nenhuma;
- tudo salva sozinho: cada campo grava no `config.toml` quando muda (o texto, ao parar de digitar), por uma rota que recebe só a chave mudada e valida como hoje, e a tela mostra "Salvo" ao lado; um valor inválido fica marcado no campo e não é gravado.

O `config.toml` e as chaves continuam os mesmos (D7). Gatilho: depois da F23, para as telas mudarem uma vez só.

<a id="f29"></a>
**F29 — O modelo carregado no servidor, e a imagem a 1024 px.** Hoje a Configuração pede o modelo numa lista com tudo o que o servidor conhece, inclusive os modelos baixados e não carregados. Com o carregamento sob demanda do LM Studio, ligado por padrão, pedir um modelo não carregado carrega esse modelo: a primeira foto espera o carregamento, e o modelo que estava na memória pode sair. E a imagem vai reduzida a 768 px no lado maior, abaixo do que os modelos de visão desse porte usam (perto de 1024 px, D8). O que muda:

- o app pergunta ao servidor qual modelo está carregado: no LM Studio, `GET /api/v0/models` traz o campo `state` (`loaded` ou `not-loaded`); nos servidores sem esse campo (Ollama, `llama-server`), vale o primeiro modelo de `/v1/models`;
- a chave `model.name` vazia passa a significar "o carregado", e esse é o padrão; fixar outro modelo fica no "Avançado" da Classificação, com o aviso de que ele vai ser carregado na primeira chamada;
- a Classificação e o Diagnóstico mostram o modelo em uso e de onde ele vem ("carregado no servidor" ou "fixado");
- o padrão do lado maior passa a 1024 px, e a configuração salva com o padrão antigo (768) passa para o novo; um valor escolhido por quem usa fica como está.

Cada rodada do Medir acerto continua guardando o nome do modelo usado. Gatilho: antes do assistente de primeiro uso (F30), que mostra o modelo.

<a id="f30"></a>
**F30 — Assistente de primeiro uso.** Hoje, quem abre o app pela primeira vez cai no Diagnóstico, com a lista do que falta, e na Configuração, com todos os campos de uma vez. Com o assistente, a primeira abertura (sem `config.toml`, ou com algum pré-requisito faltando) passa por quatro passos, um por tela, com voltar e avançar:

1. **O modelo:** confere se o servidor do modelo responde e qual modelo está carregado (F29); se nada responde, mostra como abrir o LM Studio e carregar um modelo de visão, com um "Testar de novo";
2. **O digiKam:** acha o banco e as raízes da coleção no `digikamrc`, como a Configuração já faz, e confere as opções de sidecar da D3;
3. **As pastas:** a pasta de entrada e a Biblioteca, no campo de caminho com o navegador de pastas que já existe;
4. **As primeiras fotos:** conta as mídias da entrada e oferece rodar a Entrada.

Cada passo grava a sua parte da configuração ao avançar, pelo salvamento automático da F28. O exiftool e o ffmpeg só aparecem no assistente quando faltam, o que acontece rodando pelo código: o executável leva os dois. Ao terminar, o app abre no Início, e o Diagnóstico continua acessível pela Configuração. Gatilho: depois do menu pelo fluxo (F28) e do modelo carregado (F29).

<a id="f31"></a>
**F31 — Painel de tarefas, com fila e tempo restante.** Hoje cada tela mostra só o progresso do trabalho dela, e pedir um segundo trabalho com outro em andamento é recusado. Com o painel:

- uma alça fixa na borda direita, em todas as telas, mostra quantas tarefas há e a barra da que está rodando; clicada, abre um painel lateral com a fila, como os downloads do navegador;
- cada tarefa mostra o nome, a barra de progresso (feitos de total), o tempo restante e os botões de parar e de retomar; a que terminou fica na lista com o resultado e um link para a tela dela;
- o tempo restante é a média por item na execução atual vezes o que falta ("~12 min, 3,2 s por foto"), e aparece depois dos primeiros itens; numa retomada, a média recomeça;
- o executor (`jobs.py`) ganha a fila, em memória: um trabalho pedido com outro em andamento entra na fila e espera a vez (D7); fechar a janela com trabalho em andamento ou na fila pede confirmação, e confirmado, tudo para;
- todo trabalho longo para e retoma de onde parou: o inventário, as duplicatas, a classificação, a avaliação, a gravação, a mudança para a Biblioteca e, quando existir, a Limpeza.

O limite de mídias e o horário de parar da classificação continuam, e a tarefa parada por eles mostra o motivo no painel. Gatilho: depois do menu pelo fluxo (F28).

<a id="f32"></a>
**F32 — Lixeira do app.** O que sai do fluxo passa a ir para uma lixeira do próprio app (D12), no lugar das pastas de rejeitadas e de duplicatas. O mecanismo:

- `trash.py` move um arquivo para a pasta da lixeira, dentro da pasta de dados do app (`trash/<execução>/<caminho relativo>`), com o sidecar junto quando houver, pelo mesmo `moves.py` da F22 (entre discos, copia, confere o hash e só então remove a origem) e com cada operação no diário antes de acontecer;
- a tela Lixeira, no rodapé do menu, lista o que está lá agrupado pela execução que mandou (duplicatas, Limpeza, Revisão), com a miniatura, o caminho de origem e a data; dá para restaurar uma mídia ou uma execução inteira, e o Histórico desfaz como hoje;
- "Esvaziar lixeira" mostra antes quantos arquivos e quantos GB, pede confirmação e apaga; a operação entra no diário, e as execuções cujos arquivos foram apagados perdem o desfazer no Histórico, com o motivo;
- as chaves `paths.duplicates` e `paths.rejected` saem da configuração, e uma configuração antiga que ainda as tem abre normalmente (as chaves são ignoradas); o que já foi para a pasta de duplicatas continua lá, e o Histórico desfaz como antes;
- limpar o banco de estado não apaga a lixeira.

**Aceite:** num lote sintético, mandar três mídias para a lixeira e desfazer devolve cada uma ao caminho original com o mesmo hash; esvaziar remove os arquivos, e o Histórico deixa de oferecer o desfazer daquela execução. Gatilho: antes das duplicatas (F33) e da Limpeza (F34), que mandam para ela.

<a id="f33"></a>
**F33 — Duplicatas como no digiKam.** Hoje a Entrada detecta as duplicatas e a tela Duplicatas leva as marcadas para a pasta de duplicatas; a tolerância do pHash mora na Configuração. No uso, detectar pareceu já decidir o destino dos arquivos, e ajustar a tolerância obrigava a sair da tela. O que muda, seguindo a busca de duplicatas do digiKam:

- detectar só marca: nenhum arquivo se mexe até quem usa pedir;
- a tela mostra grupos, e não pares: cada grupo tem a cópia de referência (a que fica) e as outras, com a miniatura, o caminho, a resolução, o tamanho, a data e a semelhança em % (100% é idêntica; na perceptual, `100 × (1 − distância/64)`, pela distância de Hamming do pHash);
- qual cópia fica: a da Biblioteca, quando há; entre cópias da entrada, a de maior resolução, depois o arquivo maior, depois a mais antiga, como o critério "mais antiga ou maior" do digiKam; quem usa pode trocar a referência de um grupo;
- a tolerância fica na própria tela, com um "Buscar de novo" que refaz só a comparação, com os hashes que já estão no cache;
- "Tirar as cópias" manda as que não são referência para a lixeira (F32), com prévia (D7) e desfazer; as exatas vêm marcadas e as perceptuais, desmarcadas, como hoje;
- a cópia que fica desmarcada segue o fluxo comum.

Gatilho: depois da lixeira (F32).

<a id="f34"></a>
**F34 — Limpeza.** Uma etapa nova entre Duplicatas e Classificação, para tirar da entrada o que não vai para o acervo antes de gastar o modelo com isso: prints de tela, memes, fotos tremidas, fotos de documento. A tela mostra a entrada numa grade por dia, com atalhos de teclado como as bandeiras do digiKam: setas para andar, `X` para descartar, `P` para manter, espaço para ampliar e Shift para escolher várias. O app deixa pré-marcados para descarte:

- os prints de tela, pelo nome do arquivo (`Screenshot_*`, `Captura de tela*`), pela pasta de origem (`Screenshots`) ou pela falta de dados de câmera no EXIF;
- as fotos tremidas, pela variância do laplaciano da miniatura em tons de cinza, calculada com numpy: quanto mais borrada a foto, menos bordas ela tem e menor a variância; o limite é calibrado em pares sintéticos de foto nítida e borrada.

A pré-marcação é só sugestão: nada sai sem quem usa confirmar. "Descartar marcadas" manda as marcadas para a lixeira (F32), com prévia (D7) e desfazer, e a mídia mantida segue para a Classificação. A grade usa as miniaturas da F5 e carrega um dia por vez, sob demanda. Gatilho: depois da lixeira (F32).

<a id="f35"></a>
**F35 — Classificação por grupo com o contexto do acervo.** Hoje cada foto recebe até 3 tags, escolhidas foto a foto, e os eventos são uma fase separada no fim do lote, com o intervalo, o mínimo de fotos e o ramo de eventos na Configuração. No uso, saíram tags genéricas e repetidas, a tag-pai ao lado da filha (`Evento` junto de `Evento/Natal`), nenhuma tag nova, e parâmetros que quem usa não sabe ajustar. O que muda, pela D4 e pela D5:

- **as tags sugeríveis** passam a ser as folhas e as tags já dadas direto a alguma mídia: a leitura do banco (F2) passa a contar o uso de cada tag;
- **os grupos:** a entrada inteira, menos as duplicatas, vira grupos pelo tempo, com o intervalo como constante interna; uma mídia isolada é um grupo de uma;
- **o ramo de eventos** é deduzido da Biblioteca: o ramo cujas tags têm as mídias concentradas em menos dias; o assistente de primeiro uso (F30) ganha um passo para confirmar;
- **o calendário:** para cada grupo, as tags de evento da Biblioteca dadas a mídias perto do mesmo dia do ano em outros anos (7 dias para cada lado, para começar), com quantas mídias e em que anos;
- **a chamada:** cada chamada leva um mosaico numerado de até 9 mídias do grupo (um grupo maior vira várias chamadas, e toda mídia aparece em um mosaico), a data, o calendário e o enum da D4; a resposta traz a tag do grupo (ou "novo", com o ramo e um nome sugerido, ou "nenhuma destas") e, pelo número no mosaico, a tag de conteúdo de cada mídia que destoa; num grupo de várias chamadas, a tag do grupo é a mais votada;
- **a Revisão** mostra a tag do grupo no cabeçalho dele, com aprovar o grupo; o grupo "novo" pede o nome da filha já no ramo certo (`Evento/Aniversário …`); as tags de conteúdo aparecem na miniatura;
- **o Medir acerto** passa a sortear grupos da Biblioteca, roda a mesma chamada sem mostrar as tags e conta, por mídia, quantas saíram com a tag certa, ao lado do teto do agrupamento (o acerto se o modelo sempre acertasse a tag mais comum do grupo), sempre com o tamanho da amostra;
- saem da Configuração o intervalo, o mínimo de fotos e o ramo de eventos, e a fase de eventos separada se funde na chamada por grupo.

O desenho fecha medindo variantes no Medir acerto, com o modelo real no LM Studio, lendo só tags e números: 1, 4 ou 9 mídias por chamada, com o calendário ligado. Ganha a que acerta mais mídias; no empate, a de menos chamadas. As respostas por foto já gravadas ficam no estado, e a classificação por grupo refaz a entrada; como cada chamada cobre várias mídias, refazer custa uma fração do lote por foto.

Resultado em 2026-12-12, numa amostra fixa de 22 grupos (117 fotos, grupos de 3 a 12 fotos) com o calendário ligado. Comparando modelos no modo de 4 por chamada, o acerto exato empatou: Gemma 4 E2B 19 de 117, E4B 17, Qwen3-VL-4B 15. O E2B fica como referência, por usar menos memória de vídeo (4,4 GB) e acertar mais a tag ou a pai/filha (53 contra 34 e 31). No E2B, o modo de 1 por chamada acertou 13 a 17,9 s por foto, o de 4 acertou 19 a 6,1 s e o de 9 acertou 16 a 3,6 s. O padrão segue em 9, o mais rápido do empate, e 4 contra 9 se mede de novo na medição nova. A maior parte dos erros é de instância (qual evento, de quem): o modelo acerta o ramo em cerca de 70% das fotos, mas não tem como adivinhar o nome de um evento único só pela imagem. Isso abre o trabalho da sugestão por evidências.

<a id="f36"></a>
**F36 — Correções da Revisão.** Lote dos consertos que o uso da tela Revisão mostrou, cada um com um teste que reproduz o defeito antes da correção:

- **trocar as tags não tem volta:** depois de trocar as tags de várias fotos, não há como desfazer; a ação passa a mostrar um aviso com "Desfazer", que devolve ao rascunho as tags de antes, guardadas pela última ação;
- **"Tirar tag" não funciona:** o diálogo oferece a árvore inteira do digiKam, e não as tags que as fotos escolhidas têm, então tirar uma tag que nenhuma delas tem passa sem efeito e sem aviso; o diálogo passa a listar só as tags presentes na seleção, com quantas fotos têm cada uma;
- **o X das tags escolhidas é grande demais:** o botão de tirar cada tag do diálogo usa o ícone sem tamanho definido; o `Badge` do design system ganha uma variante com o botão de remover no tamanho certo;
- **os botões não seguem o contexto:** a barra do grupo mostra sempre as mesmas ações, inclusive as que não valem para o que está escolhido (aprovar um grupo já aprovado, tirar tag de fotos sem tag); passa a mostrar só as que valem;
- **a busca de tag:** o seletor com busca passa a mostrar o caminho inteiro da tag (`Evento/Natal`), com o ramo como cabeçalho de cada bloco da lista, o filtro enquanto se digita e a navegação pelo teclado, no `Combobox` do `@base-ui/react` que já está em `shared/components/ui/`.

Triagem pendente: nenhuma além desta lista. Gatilho: depois da classificação por grupo (F35), que muda o que a Revisão mostra.

<a id="f37"></a>
**F37 — Executável mais leve.** Hoje a pasta do executável ocupa uns 294 MB, e os maiores pedaços são o FFmpeg (95 MB), o ExifTool (39 MB), o scipy (67 MB), o libx265 do HEIC (22 MB) e o numpy (21 MB). O FFmpeg e o ExifTool continuam dentro, para o app funcionar ao abrir. O scipy entra só porque o pHash do `imagehash` usa a transformada do cosseno (DCT) dele: o pHash passa a ser calculado com numpy, com a DCT 2D de 32×32 feita pela FFT do numpy, o mesmo caminho do scipy (a versão por multiplicação de matriz deixa resíduos de arredondamento onde o scipy dá zero exato e trocava bits em 31 de 81 imagens), e o `imagehash` sai das dependências, levando junto o PyWavelets. Antes da troca, o hash novo é conferido contra o do `imagehash` num conjunto de imagens sintéticas, para os hashes que já estão no cache continuarem valendo. Depois, o `.spec` exclui os módulos que o app não usa (o `tkinter` e os testes das bibliotecas), cada exclusão conferida com o executável abrindo e rodando o Diagnóstico. Como medir: o tamanho da pasta do executável e do `.zip` da release, antes e depois. A execução segue a skill performance-tuning. **Aceite:** a pasta do executável fica pelo menos 60 MB menor, e o pHash novo bate bit a bit com o do `imagehash` em todas as imagens do conjunto. Resultado: a pasta caiu de 326,5 MB para 239,6 MB (87 MB a menos) e o `.zip` de 128,0 MB para 89,2 MB; o pHash novo bateu bit a bit nas 81 imagens do conjunto.

<a id="f38"></a>
**F38 — Migrações num ponto de partida só.** Hoje o banco de estado nasce rodando as migrações do Alembic em sequência, da `0001` até a cabeça, e o retrabalho ainda acrescenta algumas. Antes da primeira versão, elas viram uma migração só, que cria direto o esquema da cabeça: uma revision nova, com outro id, cria todas as tabelas, e as antigas saem do pacote.

Decidido em 2026-12-12: o banco de quem testou o retrabalho não é migrado. Quem usa recomeça do zero, apagando a pasta de estado e a configuração, e refaz a Entrada; o assistente de primeiro uso (F30) monta a configuração de novo. Por isso não há adoção da cabeça antiga: um banco com uma revision que o app não conhece é recusado na abertura, com uma mensagem que diz que ele é de uma versão de teste e mostra o caminho da pasta de estado, sem apagar nada sozinho, porque a lixeira e o diário moram ali.

O que não muda por fora: o esquema e o comportamento. Conferência: um teste compara o esquema criado pela migração nova com o criado pela sequência antiga (tabelas, colunas, tipos, índices e chaves, pelo `inspect` do SQLAlchemy), e outro confere a recusa do banco com revision desconhecida. Gatilho: depois do executável mais leve (F37), com o esquema da versão fechado.

<a id="f39"></a>
**F39 — Ensaio de ponta a ponta com o modelo real.** Pergunta: o fluxo inteiro, do executável aberto pela primeira vez até a mídia na Biblioteca, funciona com um modelo de verdade, sem o servidor falso dos testes? Montagem: o executável da versão, com o `APPDATA` e o `LOCALAPPDATA` numa pasta temporária; 205 mídias (200 fotos e 5 vídeos) copiadas da pasta de entrada para uma entrada temporária; uma Biblioteca temporária como destino; o banco do digiKam lido por snapshot; o modelo de visão e o de embedding de texto carregados no LM Studio. O fluxo foi conduzido pela API, lendo só tags, números e relatórios.

Resultado (13/12/2026): todos os passos terminaram sem erro, sem nenhuma resposta 5xx e com o log do executável vazio.

- **Entrada:** 205 mídias, 0 falhas, em 214 s, quase tudo o hash da Biblioteca de comparação (1224 arquivos).
- **Duplicatas:** 164 grupos (161 exatos contra a Biblioteca, 3 perceptuais), as cópias movidas para a lixeira; os 5 vídeos eram cópias.
- **Limpeza:** 11 prints marcados e descartados; nenhuma foto borrada.
- **Classificação:** o modelo de imagem baixou em 6 s, o acervo (986 fotos) indexou em 98 s, e as 30 fotos restantes, em 9 grupos, classificaram sem falha. A parada pedida valeu no fim do grupo em curso, e rodar de novo continuou da foto 24 de 30, sem baixar nem indexar de novo.
- **Medir acerto:** 8 grupos, 3,2 s por mídia, ramo em 46 de 47 fotos.
- **Revisão, Aplicar, Histórico e Lixeira:** 28 aprovadas e 2 rejeitadas; os 28 sidecars chegaram à pasta do ano antes das mídias, com as tags aprovadas; desfazer a aplicação devolveu tudo e aplicar de novo funcionou; restaurar e esvaziar a lixeira funcionaram.
- **Conferência:** cada um dos 205 arquivos terminou na Biblioteca temporária (28) ou na entrada temporária (1, restaurado), com o mesmo hash, ou saiu só pelo esvaziamento da lixeira (176, com o hash conferido antes). Os arquivos da Biblioteca e da entrada reais ficaram iguais: mesma quantidade, tamanho e data de modificação.
- **Corrigido:** a prévia de restaurar da Lixeira mostrava o caminho dentro da lixeira em vez do lugar de origem.
- **Fora do ensaio:** nenhum grupo pediu tag nova ou complemento, então criar a tag nova na Revisão ficou para a conferência na tela; a importação no digiKam é o teste da F12, porque a Biblioteca temporária não é coleção dele.

<a id="f41"></a>
**F41 — Medir acerto por nível e com evento inédito.** Hoje o Medir acerto conta só a tag exata, e isso mistura "o modelo errou" com "impossível adivinhar": um evento que só aconteceu uma vez não tem como sair da imagem. A medição passa a dar, numa rodada só, cada número com o tamanho da amostra e uma dica de como ler:

- **Acerto por nível:** exato; tipo (a tag recebida é a pai ou uma filha da certa); ramo (o primeiro nível da árvore bate). Exemplo: "exato 19 de 117, tipo 35, ramo 81".
- **Evento inédito simulado:** um grupo é inédito quando a tag mais comum dele só aparece, fora dele, em mídias a até 2 dias do próprio grupo (o mesmo evento partido pelo intervalo). Nesses grupos, a tag sai da lista mandada ao modelo, e o acerto vira tag nova no ramo certo, mais o tipo certo quando a tag-pai da certa existe. O relatório mostra os inéditos à parte: "dos 6 inéditos, 5 viraram tag nova no ramo certo".
- **Qualidade do nome novo:** a parecença entre o nome proposto e o nome da tag certa, pelo embedding de texto do servidor do modelo (rota `/v1/embeddings`, o primeiro modelo de embedding da lista), de 0, nada a ver, a 1, mesmo sentido. Sem modelo de embedding, o número sai como "não medido", com o motivo.
- **Esforço na Revisão:** quantos grupos tiveram todas as mídias com a tag exata, ou seja, se aprovariam em um clique.
- **Tempo por mídia,** no relógio de parede.

A confiança e o "precisa de atenção" entram nesta mesma tela quando a sugestão por evidências (F42) passar a devolvê-los. A rodada guarda o que a explica (as tags escondidas de cada grupo inédito, o modelo de embedding), e o relatório de uma rodada antiga continua abrindo.

<a id="f42"></a>
**F42 — Sugestão por evidências: calendário, fotos parecidas e origem.** A ajuda contextual da D13. Antes da chamada ao modelo de visão, o app monta os candidatos de cada grupo sem o modelo, cada um com o motivo, e o modelo decide com eles na mão.

Decidido em 12/12/2026, a partir de uma medição no acervo de teste:

- **Fotos parecidas:** o embedding de imagem do CLIP ViT-B/32 (a parte de visão, em ONNX), rodando dentro do app pelo `onnxruntime` na CPU. O servidor do modelo (D8) serve só embedding de texto, então o de imagem fica no app. O arquivo do modelo (uns 350 MB) não entra no executável: é baixado no primeiro uso para a pasta de dados do app, conferido pelo hash, e o resto do fluxo funciona sem ele. O pré-processamento é o do CLIP (lado menor em 224, corte central, média e desvio do CLIP), em numpy.
- **Medição que decidiu:** 986 fotos rotuladas do acervo indexadas em 203 s na CPU. Para cada grupo, as 10 fotos mais parecidas de outros eventos (tudo a até 2 dias do grupo fica de fora) votam pela tag, com peso pela semelhança. Na amostra fixa de 22 grupos (117 fotos), o voto sozinho acertou a tag exata em 24 (21%) e o ramo em 101 (86%), contra 16 (14%) e 85 (73%) do modelo de visão sozinho. No acervo inteiro (92 grupos, 986 fotos), 380 (39%) exatas e 956 (97%) no ramo. O teto é 57%: só 562 das 986 fotos têm a tag usada também fora do próprio evento. O resto é evento inédito, que fica com o modelo.
- **Índice:** uma tabela no estado com o vetor de cada foto da Biblioteca que tem tag sugerível (caminho, tamanho, mtime, modelo, vetor). Ele é montado por um trabalho da fila ("Indexar o acervo") e atualizado de forma incremental: só a foto nova ou mudada é recalculada. A busca é força bruta em numpy (mil vetores de 512 números cabem em milissegundos).
- **Candidatos do grupo:** o voto das fotos parecidas (as 3 tags mais votadas, com a parcela de cada uma), o calendário (já existe), a origem do arquivo (captura de tela, app de mensagem, câmera ou não, pelo nome e pelo EXIF) e a frequência da tag no acervo. Cada candidato leva o motivo em texto curto ("7 de 10 fotos parecidas têm esta tag", "a mesma data em 2022 e 2023").
- **Pedido ao modelo:** o mosaico, a data, os candidatos com o motivo e a lista de tags. A resposta segue o protocolo da D13 num esquema JSON: o tipo de resposta (tag existente, tipo com "falta complemento" ou tag nova), a tag, o que falta e os palpites, ramo e nome da tag nova, até 3 alternativas, a confiança (alta, média, baixa) e o motivo de atenção. O raciocínio (thinking) fica ligado: na mesma amostra, desligado foi 2,5× mais rápido (1,4 contra 3,6 s por foto), mas o ramo certo caiu de 85 para 64 das 117 fotos e o modelo deixou de propor tag nova.
- **Medir acerto:** a rodada usa o mesmo caminho, com o evento do grupo deixado de fora do índice (a janela de 2 dias), para o número não sair inflado por fotos do mesmo evento.
- **Revisão:** o grupo com confiança baixa, com "falta complemento" ou com tag nova mostra "precisa de atenção" com o motivo. O campo do complemento já vem aberto, e as alternativas e os palpites ficam a um clique.
- **Sinal que falta:** acervo sem foto rotulada, modelo de embedding não baixado ou foto que não abre deixam o candidato de fora sem quebrar o resto. Sem candidato nenhum, o pedido é o da classificação por grupo.
- **Lugar pelo GPS:** fica para um card próprio. No acervo medido, nenhuma das 1224 fotos tem GPS, e nenhuma de 200 fotos sorteadas da entrada.

O prompt é genérico, sem nada do acervo de ninguém.

**Aceite:** na amostra fixa, o acerto no ramo e o exato com os candidatos ficam acima dos do modelo sozinho e dos do voto sozinho. Um teste com um embedder falso cobre o índice incremental, o voto com o evento deixado de fora e cada sinal ausente.

<a id="f43"></a>
**F43 — Índice que aprende com a Revisão.** O que alguém aprova ou corrige na Revisão entra na hora no índice de fotos parecidas da F42, com a tag aprovada: o próximo grupo parecido já vê aquela resposta como vizinha, e a entrada fica mais fácil conforme é revisada. Só o que alguém aprovou vira referência; a sugestão não revisada nunca entra.

Decidido em 12/12/2026:

- **Lote em andamento:** cada grupo monta os candidatos na hora da chamada, então o lote que está rodando já usa as aprovações feitas no meio dele. Quem revisa os primeiros grupos enquanto o resto classifica melhora o resto.
- **Ordem da Revisão:** a ordem continua a do tempo, que é a que quem revisa segue. O filtro ganha a aba "Precisa de atenção", com a contagem, para abrir primeiro os grupos de que o modelo mais duvida, que são os que mais ensinam.
- **Índice:** a foto aprovada da entrada entra no índice com o vetor que a classificação já calculou e com a tag aprovada, marcada como vinda da Revisão. Ao ser aplicada, a mídia passa a ser da Biblioteca e a entrada do índice segue o caminho novo, sem recalcular o vetor. Voltar uma foto para "a revisar" ou rejeitá-la a tira do índice.
- **Calendário:** o evento aprovado entra no calendário (a mesma data em outros anos), do mesmo jeito que os da Biblioteca.
- **Medição:** a mesma amostra rodada duas vezes no Medir acerto, sem e com metade dos grupos aprovados com a tag verdadeira antes, mostra o ganho na outra metade. É uma opção da rodada ("simular aprovações").

**Aceite:** com aprovações simuladas, o acerto exato da metade não aprovada sobe na amostra fixa; teste com embedder falso cobre a entrada e a saída do índice por aprovar, voltar e rejeitar.

<a id="f44"></a>
**F44 — Testes rápidos do pedido ao modelo.** Pergunta: com a sugestão por evidências no lugar, qual forma de pedir rende mais? Cada variante rodou na mesma amostra fixa do Medir acerto por nível (22 grupos, 117 fotos, semente 7), uma variável por vez, com o tempo por mídia medido. Os acertos contam as fotos dos grupos que tinham a tag certa na lista (60 a 69 fotos, conforme a rodada).

Já medido antes da F42, no mesmo modelo e na mesma amostra: o raciocínio desligado foi 2,5× mais rápido, mas acertou o ramo em 64 de 117 fotos contra 85 e não propôs nenhuma tag nova, então ele ficou ligado.

Resultado (12–13/12/2026):

| Rodada | Exato | Ramo | Tag nova no evento inédito | s/foto |
| --- | --- | --- | --- | --- |
| 9 fotos, sem fotos parecidas | 10 de 69 (14%) | 47 de 69 (68%) | 0 de 8 | 3,7 |
| 9 fotos, com fotos parecidas | 26 de 69 (38%) | 59 de 69 (86%) | 0 de 7 | 3,9 |
| a mesma, repetida | 21 de 69 (30%) | 40 de 69 (58%) | 0 de 8 | 3,6 |
| 4 fotos, com fotos parecidas | 23 de 66 (35%) | 51 de 66 (77%) | 2 de 8 | 6,1 |
| 9 fotos, com fotos parecidas e a regra do evento novo | 19 de 60 (32%) | 46 de 60 (77%) | 2 de 8 | 3,8 |

- **A mesma variante, rodada duas vezes, mudou a resposta de 13 dos 22 grupos**, com temperatura 0 e os mesmos candidatos: com o raciocínio ligado, uma diferença mínima no começo da resposta muda o resto. Entre as duas, o ramo variou 19 fotos e o exato, 5. O empate de até 3 fotos do critério fica abaixo desse ruído, então só conta o efeito maior que ele ou que se repete.
- **Fotos parecidas: ligadas.** O exato dobrou nas duas rodadas (de 10 para 26 e 21). É o efeito maior que o ruído.
- **9 fotos por chamada: padrão.** 4 fotos ficaram dentro do ruído e custaram 1,6× o tempo; no empate ganha a mais rápida.
- **A regra do evento novo entra no pedido.** No ramo e no exato ela ficou dentro do ruído; foi a única variante, com o mosaico de 4, que propôs tag nova nos eventos inéditos (2 de 8, as duas no ramo certo, parecença do nome 0,49 de 0 a 1), contra 0 em 23 grupos inéditos nas rodadas sem ela. Pelo critério, o empate no ramo e no exato se decide pelo nome novo. A regra diz que uma tag de evento serve só se for o mesmo tipo de acontecimento, e que o evento que nenhuma tag descreve vira "new" mesmo com uma tag parecida na lista.
- **Nome novo com o caminho inteiro:** um grupo por rodada falhava porque o modelo deixava o ramo vazio e punha `Evento/<nome>` no nome. Agora o ramo da frente vale como ramo.
- **Exemplos visuais e autoconsistência ficaram para a F49:** com o ruído desse tamanho, uma rodada de 22 grupos não decide nada abaixo de umas 20 fotos de diferença, e a autoconsistência (perguntar 3 vezes e votar) é justamente o remédio contra ele, a 3× o tempo.

<a id="f50"></a>
**F50 — Correções do playtest de 14/12.** Lote dos consertos pequenos que saíram da primeira sessão com `pnpm dev` depois do ensaio da F39.

- **Barra de cima com buraco em Duplicatas.** Antes da primeira busca (não existe `DuplicateRound`), `flow.duplicates` vem `null` e o `FlowLink` do `frontend/layouts/TopBar.tsx` desenha um `&nbsp;` no lugar da contagem, então Duplicatas fica sem a segunda linha que as outras etapas têm. Reproduz apagando `%LOCALAPPDATA%\mediatagger` e abrindo o app. Conserto: a etapa mostra "falta buscar", como o resumo da Entrada já diz.
- **Assistente só na raiz.** Quem decide abrir o assistente é o `StartScreen` da rota `/` (`frontend/App.tsx`), pelo `GET /api/setup`, que olha a configuração em `%APPDATA%\mediatagger` e se o banco do digiKam, a entrada e a Biblioteca existem. Abrir direto outra rota (o Vite guarda a última aberta) monta a tela sem configuração, e cada tela falha com o próprio erro 400. Conserto: a guarda passa para o `AppLayout`, e toda rota fora do assistente vai para ele enquanto `needed` for verdadeiro. Apagar só `%LOCALAPPDATA%` mantém a configuração e, por isso, não abre o assistente: isso é o esperado, e o `conferir.md` diz para apagar as duas pastas.
- **Log vazio.** Não há configuração de `logging`: o `pnpm dev` (`backend/dev.py`) não grava nada em `mediatagger.log`, e o executável só desvia `stdout`/`stderr` para lá, com o uvicorn em `warning`, então uma sessão normal deixa o arquivo com 0 byte. Conserto: um `configure_logging()` chamado pelas duas entradas, com um `RotatingFileHandler` em `%LOCALAPPDATA%\mediatagger\mediatagger.log` no nível INFO, o log de acesso do uvicorn fora, e uma linha INFO no começo e no fim de cada tarefa da fila (nome, total, tempo, erro).

Triagem pendente: nenhuma.

<a id="f51"></a>
**F51 — Parecida desmarcada continua duplicata.** Sintoma: num grupo com cópias idênticas e parecidas, quem tira só as idênticas vê "Execução concluída", a lista vazia, e "Buscar de novo" não traz o grupo de volta, embora a parecida continue na entrada ao lado da referência. Causa, pelo código: a execução de "Tirar as cópias" grava toda cópia da prévia que não foi marcada como mantida (`kept_ids` em `backend/duplicates/routes.py`, `_record_kept` em `backend/duplicates/service.py`), o papel dela passa de COPY a PROTECTED, `prune_groups` apaga o grupo sem COPY, e no rescan `assemble_group` não monta grupo só de referência e protegidas. Como as parecidas começam desmarcadas, o padrão da tela transforma toda parecida em "não é duplicata" para sempre, e nada desfaz o `KeptDuplicate`.

Decidido no playtest de 14/12: desmarcar é só não tirar agora. A execução de "Tirar as cópias" passa a mover só as marcadas e não grava mais `kept_ids`; a cópia desmarcada continua COPY, o grupo fica com a referência e as que restam, e "Buscar de novo" o remonta igual. "Não é duplicata" vira ação explícita: "Manter as duas" na cópia (e na seleção) grava o `KeptDuplicate` como hoje, com um aviso de "Desfazer" e, na tela, um filtro "Mantidas" com "Voltar a ser duplicata".

Decidido em 14/12/2026, na implementação:
- **A cópia por decidir espera.** O que tira uma mídia da Classificação e da Limpeza é o papel COPY no banco; o checkbox mora só na tela. A cópia desmarcada continua COPY e, por isso, fora da Classificação e da Limpeza até ser tirada ou mantida; o aviso de cópias por decidir da Classificação a conta.
- **Voltar pela busca.** "Voltar a ser duplicata" e o "Desfazer" de "Manter as duas" apagam o `KeptDuplicate` e põem "Buscar de novo" na fila: a busca não relê as fotos, e o grupo volta quando ela termina, inclusive quando a cópia mantida era a única dele e o grupo tinha sido apagado.
- **A lista das mantidas sai do `KeptDuplicate`**, porque o papel PROTECTED vale também para a mídia da Biblioteca.

Testes: tirar só as idênticas mantém o grupo com as parecidas; o rescan o remonta; a desmarcada fica fora da Classificação; "Manter as duas" tira a cópia do grupo e "Voltar a ser duplicata" a devolve.

<a id="f52"></a>
**F52 — Atalhos do cabeçalho, Duplicatas e Limpeza pela crítica da impeccable.** Hoje as telas levam os atalhos para outra tela ("Abrir o Histórico" na Lixeira, "Abrir o Diagnóstico" na Configuração, "Voltar às Duplicatas" e "Ir para a Classificação" na Limpeza) como `Button variant="link"` soltos numa linha sob a descrição (`children` do `frontend/shared/components/PageHeader.tsx`). No playtest de 14/12, quem usa achou esses links desarmônicos e a tela da Limpeza feia, e pediu a avaliação da impeccable. A F24 passou a Revisão pela crítica e por variantes; Duplicatas e Limpeza só seguiram o `DESIGN.md`.

A crítica (23 de 40 nas heurísticas de Nielsen) apontou o atalho com cara de texto solto e recuado do título, os atalhos de etapa repetindo a barra do topo, a tela estreita (896 px) para julgar fotos, a falta de comparação lado a lado em Duplicatas e a sugestão da Limpeza parecendo decisão. Decidido em 14/12/2026, entre duas variantes de cada peça ao lado do "Hoje" (desenhadas com a impeccable, sobre fotos sintéticas):

- **Cabeçalho (variante 2):** a descrição vira uma frase. Acima do título, uma trilha pequena com a etapa anterior ("← Entrada") à esquerda e a tela relacionada (Histórico, Diagnóstico) à direita, em texto cinza com ícone e sublinhado no hover, alinhada à borda do título: nasce `Button variant="nav"` no design system, sem padding lateral. A próxima etapa sai do cabeçalho e vira um cartão "Próxima etapa" no fim da tela, com a contagem dela ("Limpeza · 7 fotos sugeridas para descarte" e o botão "Ir para a Limpeza →"), componente compartilhado.
- **Duplicatas (variante 1):** um grupo por linha, a referência numa coluna à esquerda e as cópias grandes (~250 px) ao lado, cada uma com "Comparar" (só as parecidas), "Manter as duas" e "Deixar esta"; "Comparar" abre a referência e a cópia lado a lado na prévia de 1600 px, com o que difere destacado e ← → entre as cópias.
- **Limpeza (variante 1):** abas por estado no topo com contagem e o botão "Revisar uma a uma" ao lado; o modo uma a uma ocupa a página, com a foto grande, o progresso ("3 de 7"), "Última: … Desfazer" e a barra de três botões grandes (← Descartar, Espaço Pular, Manter →).
- **Comum às duas telas:** Duplicatas e Limpeza ocupam a largura da tela (até ~1640 px) no lugar do `max-w-4xl` do `AppLayout`, que continua valendo para as outras; o selo de sucesso ganha texto mais escuro (o verde sobre o verde claro dá 4,1 para 1, abaixo de 4,5 para 1).

O que nasce aqui para a F53 e a F54 usarem: o `PageHeader` com a trilha, o cartão de próxima etapa, a largura das telas de foto, o sentinela de rolagem contínua (hook em `shared/`), a prévia grande promovida de `features/cleanup/ZoomDialog.tsx` para `shared/` e o Slider (`@base-ui/react/slider`, de duas alças).

<a id="f53"></a>
**F53 — Duplicatas: semelhança em %, marcar por corte e rolagem contínua.** Hoje a tolerância é um campo "Tolerância (bits)" (`ToleranceCard.tsx`), com o equivalente em % ao lado; a seleção é cópia a cópia, pelo checkbox, e a miniatura não responde ao clique (`DuplicateMemberCard.tsx`); a lista carrega 10 grupos por vez com o botão "Mostrar mais" (`DuplicatesList.tsx`, já sobre `useInfiniteQuery`). No playtest de 14/12, quem usa disse que esperava escolher a semelhança em %, num slider, que clicar na foto a selecionasse, que desse para marcar de uma vez tudo o que passa de um corte (ex.: acima de 99%) e que o "Mostrar mais" é um fluxo ruim.

O que muda, sobre o desenho escolhido na F52 (Duplicatas, variante 1):
- **Semelhança em %, com mínimo e máximo:** o campo vira um slider de duas alças, de 75% a 100%, na escala do selo da cópia: 100% é só a idêntica (o mesmo conteúdo), 99% a parecida com a impressão digital igual, e daí para baixo 1 ponto dos 64 por passo (cerca de 1,6%: 98% = 1 bit de diferença, 97% = 2, 94% = 4, 75% = 16). O mínimo, até 99%, grava `duplicates.phash_limit`, agora até 16 bits (um valor salvo maior vira 16); o máximo grava a chave nova `duplicates.max_similarity`, em % (padrão 100), porque em bits a idêntica e a parecida de impressão igual empatam. A cópia mais semelhante à referência que o máximo sai do grupo, também depois de "Deixar esta": com o máximo em 99% as idênticas saem da busca e ficam só as parecidas, como no "Similarity range" do digiKam. O piso fica em 75% porque duas fotos sem relação empatam por acaso em uns 32 dos 64 pontos (50%): comparando 42 fotos com 1.284 da Biblioteca, um piso de 75% junta 1 ou 2 pares errados, e um de 70% passa de dezenas. A dica explica a % com esses exemplos; os dois valores valem na próxima busca. Decidido em 14/12/2026.
- **Clique seleciona:** clicar na miniatura de uma cópia alterna a marca, como o checkbox; a referência continua sem marca.
- **Marcar por corte:** na barra de seleção, "Marcar acima de N%" marca toda cópia com semelhança maior ou igual ao corte e desmarca o resto; o corte começa em 100% (as idênticas, o padrão de hoje).
- **Conferir de perto:** uma cópia que não é idêntica ganha "Comparar", que abre a referência e a cópia lado a lado na prévia de 1600 px, com o que difere destacado e ← → entre as cópias, para ver se é a mesma foto ou só uma muito parecida.
- **Rolagem contínua:** o botão sai e um sentinela no fim da lista (`IntersectionObserver`) chama `fetchNextPage` quando aparece na tela.

<a id="f54"></a>
**F54 — Limpeza: descarte automático à parte, filtros por decisão e revisão uma a uma.** Hoje o print e a foto tremida já vêm sugeridos para descarte (`cleanup_reason` preenchido e `cleanup_decision` vazio, em `backend/inventory/models.py`), mas a tela não dá nome a essa categoria: o selo "Print" aparece como se fosse uma decisão, e não dá para ver só as descartadas, só as mantidas ou só as sem decisão (`GET /api/cleanup/days` aceita só `offset` e `limit`). No playtest de 14/12, quem usa achou o fluxo ruim para decidir, confundiu o print com uma decisão e pediu um modo de ver uma foto por vez, ampliada, decidindo manter ou descartar.

O que muda:
- **Quatro estados com nome:** "Descartada por você", "Descartada automaticamente" (motivo no selo: print, tremida), "Mantida" e "Sem decisão". O dado já separa os quatro; muda o rótulo, o tom do quadro (a automática com um tom próprio, mais leve que a decidida) e o resumo, que conta cada um.
- **Resolução baixa:** foto com o lado maior abaixo de `cleanup.min_side` (padrão 800 px, ajustável na tela ao lado do limite de nitidez, com "Marcar de novo") entra como "Descartada automaticamente: resolução baixa", pelo `width`/`height` que o inventário já guarda; vídeo fica de fora. O `premark_reason` ganha o motivo `low_res`, e o print continua tendo prioridade no selo.
- **Filtros:** abas por estado em cima da grade, com a contagem; o `GET /api/cleanup/days` ganha `state=` e devolve só os dias e as fotos daquele estado. A aba "Descartada automaticamente" é onde se valida a regra, foto a foto.
- **Uma a uma:** um modo de revisão no estilo de um app de swipe, aberto pela aba escolhida: uma foto por vez, grande e centrada, com a barra de ações fixa no rodapé — ← descarta, → mantém, Espaço pula (fica sem decisão), cada botão com a tecla ao lado — e o avanço para a próxima do filtro. Em cima, o progresso ("12 de 80") e a última ação com "Desfazer"; clicar na foto ou Z abre a prévia de 1600 px em tela cheia (a do `ZoomDialog.tsx`); as próximas três prévias são carregadas antes para a troca ser imediata. Os motivos automáticos (print, tremida, resolução baixa) aparecem como selo sobre a foto.
- **Rolagem contínua:** o "Mostrar mais dias" sai, pelo mesmo sentinela da F53.

O desenho das abas e do modo uma a uma passa pela design-canvas junto da F52.

Decidido em 14/12/2026: a foto leva um motivo só, na prioridade print, resolução baixa, tremida (uma foto de 640×480 tremida aparece como "resolução baixa", porque a nitidez medida numa foto pequena é menos confiável); o modo uma a uma percorre a aba escolhida.

<a id="f55"></a>
**F55 — Correções do playtest de 16/12.** Lote do que a sessão de 16/12 achou em Duplicatas, Limpeza, Lixeira e Início, junto da conferência automática de 14/12.

- **Miniatura de outra mídia em Duplicatas.** A miniatura e a prévia da cópia saem de `/api/duplicates/members/{member_id}/...` (`DuplicateMemberCard.tsx`, `CompareDialog.tsx`), e a busca (`refresh_groups` em `backend/inventory/duplicates.py`) apaga e recria todas as linhas de `duplicate_member`, que recomeçam do id 1. Depois de "Buscar de novo", "Voltar a ser duplicata" ou "Desfazer", a mesma URL aponta para outra mídia, e o navegador mostra a imagem que guardou dela (a resposta não tem `Cache-Control`, só `ETag` e `Last-Modified`). Conserto: a URL da imagem nomeia a mídia (o item da entrada ou o arquivo da Biblioteca), não a linha do grupo; o `MediaThumbnail` volta a tentar quando a URL muda.
- **"Voltar a ser duplicata" na hora.** Hoje ele apaga o `KeptDuplicate` e põe a busca inteira na fila (`/api/duplicates/restore`), e a tela troca a lista pelo cartão de progresso. Passa a devolver a cópia ao grupo no próprio pedido, comparando só ela com as impressões já guardadas; o grupo que tinha sido apagado por ficar sem cópia renasce. Vale também para o "Desfazer" do aviso de "Manter as duas" e para o desfazer pelo Histórico de uma execução de "Tirar as cópias", em que as cópias que voltam à entrada voltam aos grupos (hoje só com "Buscar de novo").
- **"Tirar as cópias" sem tomar a tela.** A execução continua na fila (mover entre discos pode demorar), mas a lista fica na tela durante ela: a cópia some quando sai, e o progresso aparece no chip do topo e no painel. O cartão de progresso no lugar da lista fica só para a busca.
- **"Manter as duas" no Histórico.** Cada "Manter" (de uma cópia ou da seleção) vira uma execução no Histórico, com "Desfazer" do lote inteiro, que devolve as cópias aos grupos. É a primeira decisão sem arquivo no diário; o desfazer das que mexem em arquivo segue igual.
- **Desfazer e telas desatualizadas.** Uma tarefa curta (mover 1 cópia leva 0,0 s, pelo log) começa e termina entre duas leituras de `/api/jobs` (uma por segundo), e o `useRefreshOnJobChange` (`shared/api/jobs.ts`) nunca a vê: as telas que só ele atualiza ficam com o dado de antes. Faltam também invalidações: o aviso de cópias por decidir da Classificação depois de manter, voltar e tirar; a Lixeira depois de tirar e de desfazer; Duplicatas depois do descarte da Limpeza e do Aplicar; Limpeza, Classificação e Revisão depois do desfazer. Conserto: o fim de toda tarefa atualiza as telas, por curta que seja, e cada ação atualiza tudo o que mostra o que ela mudou.
- **Ctrl+Z na grade da Limpeza.** X, P e U (`CleanupGrid.tsx`) gravam a decisão sem aviso e sem desfazer; só o modo uma a uma tem Ctrl+Z. Na grade, cada decisão mostra o aviso com "Desfazer", como em Duplicatas, e Ctrl+Z desfaz a última (a da seleção inteira, se foi em várias).
- **Lixeira: 400 depois de restaurar.** Ao terminar, a restauração atualiza tudo o que começa com `trash`, inclusive a prévia do diálogo ainda aberto (`['trash', 'restore-preview', ids]`), que é lida de novo com mídias que já saíram da lixeira e recebe "Há mídias que não estão mais na lixeira." (400, duas vezes no console). Conserto: as prévias, que leem o disco de agora, ficam fora dessa atualização.
- **Início com todas as etapas.** O Início (`pages/HomePage.tsx`) mostra sempre Inventariadas e Duplicatas, Classificadas e Revisadas só com dado, e não tem Limpeza nem Aplicar. Passa a ter uma linha por etapa, na ordem da barra (Entrada, Duplicatas, Limpeza, Classificação, Revisão, Aplicar), sempre, com o que falta quando a etapa está vazia.
- **Tecla segurada no modo uma a uma.** ← → e Espaço seguram e repetem (`event.repeat`, em `PhotoReview.tsx`), e cada repetição decide ou pula outra foto, sem ser vista. A repetição passa a ser ignorada. O "73 puladas com 39 na aba" da conferência de 14/12 não se reproduz pelo código: o cartão conta os passos da fila lida ao abrir, e o 39 era provavelmente a contagem da aba, lida de novo depois; a linha continua no `conferir.md`.

Decidido em 16/12/2026: "Voltar a ser duplicata" e o desfazer devolvem a cópia ao grupo sem busca; "Tirar as cópias" deixa a lista na tela; "Manter" entra no Histórico com desfazer do lote, e a aba Mantidas ganha seleção (o desenho dela vai na F56).

Também em 16/12, fora do código: o banco de quem usa tinha 473 marcas de "mantida" gravadas pela execução de 14/12, do tempo em que toda parecida desmarcada virava mantida. As marcas foram apagadas, com cópia de segurança, e "Buscar de novo" devolve as parecidas aos grupos.

<a id="f56"></a>
**F56 — Semelhança, Mantidas e a barra da Limpeza pela crítica da impeccable.** No playtest de 16/12, quem usa achou três peças mal resolvidas, embora as três tenham saído da rodada da F52:

- **Cartão de Semelhança** (`features/duplicates/ToleranceCard.tsx`): o "Buscar de novo" fica solto ao lado da escala do slider, sem alinhar com o título nem com a escala, e "Vale na próxima busca." aparece embaixo, longe do botão a que se refere.
- **Aba Mantidas** (`KeptList.tsx`): um botão "Voltar a ser duplicata" em cada foto, sem seleção. Decidido na F55: a aba ganha a seleção de Duplicatas (clique na foto, "Selecionar todas", "Voltar N a ser duplicata").
- **Barra de seleção da Limpeza** (`CleanupGrid.tsx`): aparece sempre, com "0 fotos selecionadas", e leva à direita "Mandar 670 para a Lixeira", que conta todas as descartadas (por você e automáticas) de todas as abas. Ao lado da seleção, e dentro de uma aba, o botão parece mandar as selecionadas ou as da aba. A barra passa a aparecer só com foto selecionada, e o envio para a Lixeira ganha um lugar e um rótulo que dizem o que vai.

A rodada é a da F52: crítica da impeccable e duas variantes de cada peça ao lado do "Hoje", sobre fotos sintéticas, com quem usa escolhendo antes da implementação. A crítica confere o fluxo das ações, além da composição.

Decidido em 16/12/2026, entre duas variantes de cada peça ao lado do "Hoje" (desenhadas com a impeccable, sobre fotos sintéticas, em `.claude/trabalho/desenho-f56/`), a variante 1 das três. Regras: o botão de busca aparece só quando a faixa difere da última busca; o envio para a Lixeira manda todas as descartadas, por você e automáticas, de todas as abas, e as abas filtram só a vista.

- **Semelhança** (`index.html?tela=semelhanca&v=1&w=1920&estado=mudou&foto=1`): o cartão vira uma linha só, com o slider à esquerda e o estado à direita. Com a faixa igual à última busca, a direita diz o que a lista mostra ("De 94% a 100%, buscada há 3 min: 42 fotos…"). Quando a faixa muda, aparece o botão principal "Buscar de 89% a 100%", a faixa da última busca fica tracejada na trilha e a linha ao lado diz "A lista abaixo é da busca de 94% a 100%". Buscando, o botão fica desabilitado com "Buscando de X% a Y%…" e "A lista abaixo troca quando a busca terminar." O "Vale na próxima busca." sai. Na escala, o primeiro rótulo alinha à esquerda da trilha e o último à direita.
- **Mantidas** (`index.html?tela=mantidas&v=1&estado=selecao&foto=1`): grade de fotos com a seleção de Duplicatas. A linha do topo leva o texto "Cópias que você disse não serem duplicata: seguem o fluxo comum. Voltar a ser duplicata as devolve ao grupo na hora." e "Selecionar todas" à direita. Clique na foto marca, Shift+clique marca o intervalo, Enter ou espaço marca a foto com o foco e o Tab anda entre elas. Com seleção, a barra embaixo traz "2 de 5 selecionadas", "Selecionar todas", "Desmarcar (Esc)" e "Voltar 2 a ser duplicata". Ao voltar, o aviso diz "2 voltaram a ser duplicata. Estão de novo nos grupos, fora da Limpeza até você decidir." com Desfazer. Vazia, a aba diz "Nenhuma cópia mantida", explica que "Manter as duas" num grupo traz a cópia para cá e leva a "Ver as duplicatas".
- **Limpeza** (`index.html?tela=limpeza&v=1&estado=selecao&foto=1`): o envio sai da barra e vira um cartão ao lado do cartão de limites, acima das abas: "Para a Lixeira, de todas as abas", "9 descartadas", "2 por você + 7 automáticas" e o botão "Mandar 9 para a Lixeira"; a dica do cartão diz de onde vêm as automáticas (prints, tremidas, resolução baixa). Sem descartada, o cartão diz "Nenhuma descartada" e o botão fica desabilitado. Entre as abas e a grade fica uma faixa fixa de altura constante, presa ao topo na rolagem: sem seleção ela mostra a legenda do teclado, e com seleção a barra ("2 fotos selecionadas", Descartar X, Manter P, Sem decisão U, Limpar seleção Esc), sem empurrar as fotos.
- **Duplicatas, de carona:** o texto de cima vira uma linha curta ("Clique numa cópia para marcar; as marcadas vão para a Lixeira.") e o passo da barra de seleção se chama "Marcar a partir de".
- **Variantes do design system que nascem:** `Slider previousRange` (a faixa da última busca, tracejada na trilha), `SelectionBar placement="slot"` (a barra dentro da faixa fixa, sem flutuar) e o cartão `TrashSummary` (total, divisão por origem e o botão de envio).

<a id="f57"></a>
**F57 — Envio para a Lixeira: rótulo certo, Cancelar e Desfazer na hora.** Achado na crítica da impeccable da rodada da F56. O envio das descartadas para a Lixeira (`features/cleanup/DiscardDialog.tsx`) chama a ação de "Descartar" no título e no botão, embora a foto já tenha sido descartada na grade e o que o diálogo faz seja mover os arquivos para a Lixeira do app; o passo de cima ainda fala em "marcadas". O diálogo também não tem "Cancelar" (fecha só pelo X ou fora dele) e, depois do envio, o desfazer fica só no Histórico.

- Título e botão dizem "Mandar N para a Lixeira", e o texto do passo usa "descartadas" no lugar de "marcadas".
- O rodapé ganha "Cancelar" ao lado do envio.
- Depois do envio, o aviso de envio concluído no topo da Limpeza ganha "Desfazer", que abre a mesma prévia do desfazer do Histórico e desfaz a execução inteira pelo diário depois de confirmada. O aviso fica até ser fechado.
- A divisão por origem ganha "Ver as N automáticas", que abre a aba das descartadas automaticamente para conferir antes de mandar.

Decidido em 16/12/2026: o "Desfazer" mora no aviso fixo, não num toast, porque o envio roda em segundo plano e um toast de 10 s pode sumir antes de a tarefa terminar; e passa pela prévia confirmada, como toda ação que move arquivo (D7).

<a id="f58"></a>
**F58 — Abas de Duplicatas: seleção que sobrevive à troca e abas à mostra durante a tarefa.** Achado na crítica da impeccable da rodada da F56, em Duplicatas (`pages/DuplicatesPage.tsx`):

- Trocar para Mantidas e voltar perde a seleção, o corte de "Marcar a partir de" e a posição da rolagem, porque a lista de grupos só existe com a aba Duplicatas aberta.
- As abas somem enquanto uma tarefa roda (busca ou envio), e quem está em Mantidas perde o lugar.
- A aba Duplicatas não mostra quantos grupos tem, ao contrário de Mantidas.
- Botão desabilitado durante a tarefa não diz por quê.

Fica: a seleção (dos grupos e de Mantidas), o corte e a rolagem sobrevivem à troca de aba; as abas ficam à mostra durante qualquer tarefa; Duplicatas leva a contagem de grupos; e o motivo dos botões travados aparece numa linha de texto.

Decidido em 16/12/2026:

- A lista de grupos dá lugar a "Buscando… a lista volta quando a busca terminar" só durante as tarefas que refazem os grupos, a busca e o inventário. Com as outras tarefas, as duas abas ficam navegáveis e só os botões que mudam algo travam; Mantidas fica sempre visível.
- O motivo do botão travado é uma frase visível sem passar o mouse, no topo da lista e na barra de Mantidas ("Manter, tirar e voltar esperam a busca terminar"), no padrão do cartão do Inventário.

<a id="f59"></a>
**F59 — Limpeza: refazer as automáticas só quando um limite mudou.** Achado na crítica da impeccable da rodada da F56, no cartão de limites da Limpeza (`features/cleanup/CleanupLimitsCard.tsx`): "Marcar de novo" fica sempre visível, mesmo sem nenhum limite mudado, e a frase que explica o que ele faz ("refaz só as sugestões automáticas; o que você decidiu fica") mora na outra ponta do cartão, a uns 500 px do botão.

Segue a regra decidida para a Semelhança na F56: o botão aparece só quando um limite difere do usado na última marcação, com um rótulo que diz o que ele faz ("Refazer as automáticas com os limites novos"), e a explicação fica junto dele.

Decidido em 16/12/2026: cada marcação automática grava os limites com que rodou (a do botão, a do fim da leitura de nitidez e a do inventário), como a busca de Duplicatas grava a faixa; o banco ganha essa gravação numa migração. Sem gravação, como num banco que veio de antes, o botão aparece até a primeira marcação.

<a id="f60"></a>
**F60 — Limpeza: selecionar todas as fotos da aba.** Achado na crítica da impeccable da rodada da F56: a grade da Limpeza (`features/cleanup/CleanupGrid.tsx`) seleciona por clique, Shift e setas, mas não tem Ctrl+A nem um "Selecionar as N da aba". Para descartar ou manter uma aba inteira (as 612 prints sugeridas, por exemplo), quem usa marca foto a foto ou em intervalos.

Ctrl+A e um "Selecionar as N da aba" na barra de seleção marcam todas as fotos da aba aberta, inclusive as que a rolagem ainda não carregou; a ação da barra vale para todas elas.

Decidido em 16/12/2026: a seleção da aba inteira vem do servidor, com a decisão atual de cada foto, para que o aviso com "Desfazer" e o Ctrl+Z devolvam também as fotos que a grade não carregou; as decisões vão ao banco em lotes.

<a id="f61"></a>
**F61 — Lixeira: grade grande, com miniatura e player de vídeo.** Achado no uso real em 16/12/2026. Hoje a Lixeira (`features/trash/TrashGroupCard.tsx`) mostra cada execução como um cartão com uma lista vertical: miniatura pequena, o caminho inteiro de origem e "Restaurar" por linha. Com 60 mídias numa execução, quem usa rola muito e vê pouco, e fica difícil notar se alguma foto entrou ali sem querer. O vídeo aparece só com o ícone de filme: o frontend não pede miniatura para vídeo e a rota `GET /api/trash/items/{operation_id}/thumbnail` (`backend/trash/routes.py`) recusa o que não é foto. Também não há como tocar o vídeo para decidir se ele volta.

A Lixeira passa a usar a grade grande das outras telas, na largura da página: cada execução vira uma seção com o cabeçalho de hoje (tipo, número, data, contagem, tamanho e "Restaurar a execução") e as mídias em grade, com a seleção da Limpeza (clique, Shift, Ctrl, Ctrl+A, Esc) e uma barra com "Restaurar N". O caminho de origem passa para a dica e para a visualização ampliada. A rota da miniatura aceita vídeo e devolve o quadro do meio, como a Limpeza; uma rota nova serve o arquivo do vídeo, com o caminho vindo do diário, para o player. Espaço abre a foto ampliada ou o player, como na grade da Limpeza.

A grade, a seleção e o player que moram em `features/cleanup/` passam a ter dois consumidores e sobem para `shared/`.

<a id="f62"></a>
**F62 — Grupos pela imagem e pelo tempo.** A classificação ganha uma primeira fase, "Calculando os vetores", que calcula o vetor de imagem (o CLIP da D13) de toda mídia elegível da entrada, foto e vídeo, sem duplicata marcada nem Limpeza pendente, e grava na tabela de vetores da entrada (`backend/classification/vectors.py`), retomando de onde parou; o vetor de outro modelo ou de arquivo que mudou é recalculado, e a classificação reaproveita o vetor gravado em vez de calcular de novo. O vídeo entra pela média normalizada dos vetores de 3 quadros espalhados pela duração, tirados como no mosaico. Os grupos se formam só depois dos vetores (`time_groups` em `classification/service.py`, `classification/grouping.py`), em dois passos: (1) dentro de cada grupo pelo tempo, um agrupamento aglomerativo de ligação média sobre a distância de cosseno (`classification/clustering.py`, em numpy, cerca de 0,25 s para 3000 mídias) separa as mídias que não se parecem, pelo corte `GROUP_IMAGE_CUTOFF` (0,25); (2) a mídia baixada ou capturada (nome de print ou de mensagem, ou foto sem dados de câmera) e a sem data, quando têm vetor, saem do grupo pelo tempo e se agrupam pela imagem com as parecidas de qualquer data; sem vetor, a baixada fica no grupo pelo tempo e a sem data vira grupo de uma. Com as fotos parecidas desligadas, os grupos são só pelo tempo. O grupo que mudou de membros volta a ser classificado, e o que ficou igual reaproveita a resposta. O Medir acerto ganha a tabela "Grupos pela imagem" (`backend/evaluation/cutoffs.py`, `GroupingCutoffsCard.tsx`), sobre a última execução: para cada corte (só pelo tempo, 0,15 a 0,35), o teto do agrupamento (o acerto se cada grupo recebesse a tag mais comum entre as fotos dele: 90% quer dizer que 9 em cada 10 fotos têm a tag da maioria do seu grupo) e o número de grupos, com o n de fotos ao lado e o padrão marcado; a tabela mede só a divisão dentro do grupo pelo tempo, porque o índice da Biblioteca não guarda a origem da mídia. **Aceite:** na amostra da Biblioteca, o teto do agrupamento pela imagem e pelo tempo fica acima do teto só pelo tempo.

<a id="f63"></a>
**F63 — Nível 0: a tag das fotos parecidas, sem o modelo de visão.** Antes do pedido ao modelo, cada grupo (F62) passa pelo voto das fotos parecidas: todos os vetores válidos do grupo consultam o índice (`vote_all` em `similarity/level_zero.py`, os 10 vizinhos de cada mídia, somados no grupo). Quando a tag líder tem a fração dos votos de ao menos o corte e passa da segunda por ao menos 0,2 (`MARGIN`), o grupo recebe a tag com `level=0` (coluna nova, migração `v1_0004`; os grupos já respondidos viram `level=1`) e a confiança alta, com a fração nos candidatos e o motivo com a contagem ("8 das 10 fotos mais parecidas têm `Evento/Natal`"), e não vai ao modelo. A regra de "resolvido por um corte" (`resolved_tag`) é uma só para a classificação e para o Medir acerto. O Medir acerto ganha a tabela do nível 0: para cada corte, de 0,5 a 0,95, a cobertura (a fração das mídias que o nível 0 resolve) e a precisão (a fração dessas com a tag exata certa), sempre com o n ao lado e com o evento testado fora do índice (D13). O corte é automático (`evaluation/level_zero.py`): o menor da grade que, na última rodada concluída do Medir acerto, dá precisão de 95% ou mais com ao menos 30 mídias resolvidas; sem rodada que sirva, 0,8. A tela Classificação tem dois botões: "Classificar sem o modelo" roda só os vetores e o nível 0 (trabalho próprio, `level_zero`, que não precisa do servidor do modelo e se retoma pelo painel de tarefas), e "Pedir ao modelo" roda o nível 0 primeiro e o modelo nos grupos que sobraram. O resumo mostra a cascata: quantas mídias o nível 0 resolveu, quantas esperam o modelo e quantas o modelo respondeu, com os grupos ao lado. Na Revisão, o grupo do nível 0 leva o selo "Fotos parecidas" e a linha de onde veio a sugestão. **Aceite:** o corte padrão dá precisão de 95% ou mais na amostra da Biblioteca, com a cobertura e o n na tela.

<a id="f64"></a>
**F64 — Nível 1: o modelo de visão com a tag ideal.** O pedido por grupo (`group_message` e `group_schema` em `classification/group_call.py`) muda de ordem: o modelo descreve o que vê, dá a `ideal_tag` (o caminho `Ramo/Nome` que daria sem lista nenhuma, exista ou não) e só então escolhe, com os candidatos apresentados como pistas do acervo, e não como as opções. A regra da tag nova vale para qualquer ramo e a tag nova (`new`) passa a ser a própria `ideal_tag`, repartida em ramo e nome. A regra de forma e comparação de caminho é uma só (`tagpaths.py`): cada segmento sem acento, em minúsculas e com os espaços colapsados, de 1 a 60 caracteres, ao menos dois segmentos; a `ideal_tag` que coincide com uma tag da árvore ganha o caminho real e, se estiver na lista, conta como voto nela (vai à frente das alternativas). Entre as chamadas de um grupo vale a `ideal_tag` mais frequente. Ela é guardada no grupo da classificação e no da avaliação (migração `v1_0005`, que cria também a tabela `refused_tag`). Na Revisão, a `ideal_tag` que o digiKam não tem vira tag sugerida: a pedida por 2 ou mais grupos entra na lista "Tags sugeridas" no topo, com quantos grupos e quantas mídias, e a de um grupo só aparece no cartão dele. As decisões valem para todos os grupos que a pediram: "Criar e aplicar" (ou "Renomear", com outro caminho) acrescenta a tag às tags que cada mídia a revisar ou editada já leva e aprova essas mídias, com a tag nascendo no digiKam na Aplicação; "Recusar" guarda o nome, que não volta a ser sugerido, e devolve cada grupo à escolha do modelo (o grupo de tag nova recusada fica sem tag). O grupo aberto mostra a tag ideal do modelo, e o Testar uma foto também. O Medir acerto ganha a seção "Tag ideal": o acerto exato e o de ramo contra as tags da mídia, os grupos sem tag ideal e a parecença do nome da ideal com o da tag escondida no evento inédito simulado (F44).

<a id="f65"></a>
**F65 — Nível 0 refeito depois de uma tag nova aprovada.** Aprovar um grupo com tag nova, ou criar (ou renomear) uma tag sugerida que o digiKam ainda não tem, põe na fila o trabalho `level_zero_tag`, um por tag (o pedido igual que ainda espera na fila é o mesmo). Na vez dele, o trabalho lê o índice das fotos parecidas e o corte automático do nível 0 e confere os grupos em que nenhuma mídia tem decisão valendo. No grupo que o modelo respondeu e em que o voto escolhe a tag nova, ela é acrescentada às sugestões de cada mídia, e o grupo guarda em `added_tags` a tag e o motivo do voto; a Revisão mostra a linha "Fotos parecidas, depois de X: motivo" logo abaixo da tag ideal. O grupo que ficou sem resposta do modelo (nunca respondido, ou com falha) vira do nível 0 com a tag. O grupo que já tem decisão fica como está. O aviso do trabalho, no painel de tarefas, diz em quantos grupos a tag entrou (e de quantos saiu); com o índice vazio, diz que nada mudou e por quê. Desfazer a aprovação põe o mesmo trabalho na fila para cada tag que as mídias sustentavam: onde a tag deixou de liderar o voto, ela sai das sugestões e das `added_tags`, e o grupo que tinha virado do nível 0 só por ela volta a esperar resposta. A migração `v1_0006` acrescenta a coluna `added_tags`, nula nos grupos antigos. Rejeitar, trocar ou restaurar tags também mudam o índice, mas não pedem o trabalho: a tag fica nos grupos até o próximo pedido dela.

<a id="f66"></a>
**F66 — Revisão em grade, uma decisão por grupo.** A Revisão (`pages/ReviewPage.tsx`) virou uma grade de grupos no molde da Limpeza (`features/review/ReviewGrid.tsx`, `ReviewGroupCell.tsx`). Cada célula mostra até 4 capas, quantas mídias, a sugestão, o selo da origem (Fotos parecidas ou Modelo), a marca de atenção e os botões da decisão. Na aba "Tags sugeridas", a célula mostra também a tag ideal. A decisão é uma rota só, `POST /api/review/decide`, com três escolhas: `accept` (a sugestão; a tag nova pede o nome, e o complemento pede o que falta), `alternative` (uma das alternativas do modelo; outra tag dá erro 400) e `no_tag` (as mídias aprovadas sem tag). A decisão vale para as mídias a revisar e as editadas, e a já aprovada fica como está. A tag nova aceita entra na fila do nível 0 refeito.

As abas mostram, pela contagem do backend, a situação de cada grupo, nesta ordem de precedência: Decididos, Tags sugeridas, Precisa de atenção (com as falhas), Fotos parecidas e Modelo. A aba é `?situation=` na URL. Duas visões reorganizam a grade: "Por data" (o padrão, com a sem data por último) e "Por tag" ("Sem tag" por último), em `?view=`. Os atalhos, com a legenda ao lado:
- Enter aceita;
- 1, 2 e 3 escolhem a alternativa;
- S deixa sem tag;
- Espaço ou clique duplo abre o grupo;
- as setas movem o foco;
- Ctrl+A seleciona tudo;
- Ctrl+Z desfaz a última decisão.

A seleção de vários grupos aceita ou deixa sem tag todos de uma vez, e a tela diz quantos ficaram de fora por pedirem nome ou complemento. Cada decisão deixa um aviso com "Desfazer".

O grupo aberto (`ReviewGroupDialog.tsx`) mostra as mídias com o estado de cada uma e dois blocos separados: "Resposta do modelo" e "Pistas do acervo". Traz também a tag sugerida só daquele grupo, a troca de tags das mídias escolhidas (só substituir) e os mesmos botões. A tag que o digiKam não tem leva a variante tracejada `suggested` do `Badge`.

Saíram:
- a rejeição, com o estado `rejected`: a migração `v1_0007` apaga essas linhas, e as mídias voltam a "a revisar";
- as rejeitadas na Aplicação, no fluxo e na Lixeira;
- os modos acrescentar e tirar tag;
- as rotas `approve`, `reject`, `group-tag` e `tags/present`;
- o acordeão `ReviewGroupCard`.

O `CLAUDE.md`, o README, o `PRODUCT.md` e o `docs/flow.md` acompanham. O desenho segue direto da D15 e da Limpeza, sem as variantes da design-canvas.

<a id="f67"></a>
**F67 — Nível 2: modelo maior de madrugada ou sem tag.** Os grupos sem resolução são os que o modelo respondeu com confiança baixa ou "nenhuma destas" e que não têm decisão valendo em nenhuma foto. Eles saem de uma função só, `unresolved_groups` em `review/service.py`. Os candidatos ao modelo maior (`heavy_model_candidates`) são os desse conjunto que só o modelo de visão respondeu, de modo que um grupo do nível 2 não volta para ele.

A configuração ganhou `classification.heavy_model` (vazio é "Sem segundo modelo") e `classification.heavy_timeout_seconds` (padrão 1800), ao lado dos campos do modelo em Avançado. A Classificação mostra o botão "Pedir ao modelo maior (N grupos)" quando há segundo modelo e, sem ele, diz onde escolhê-lo. O lote é o trabalho `level_two` da fila (`make_heavy_work`): usa os mesmos limites de quantidade e de horário, prepara as fotos parecidas como o lote do modelo e tem o "Retomar" no painel de tarefas. O resumo ganhou a linha "Respondidas pelo modelo maior".

A resposta do nível 2 substitui a do nível 1 (`level = 2`; `_store_answer` limpa as colunas da resposta anterior) e chega à Revisão, na aba Modelo, com o selo "Modelo maior". Dois casos deixam o grupo com a resposta do nível 1 e entram no aviso da tarefa: a falha do modelo maior, e a decisão que o grupo ganhou na Revisão enquanto o modelo respondia (conferida logo antes de gravar).

Na Revisão, o aviso dos grupos sem resolução (`UnresolvedGroupsAlert.tsx`) dá a contagem de grupos e mídias e o botão "Deixar sem tag", que aprova sem tag, numa decisão `no_tag` por grupo, as mídias a revisar dos grupos dos níveis 1 e 2 (`POST /api/review/leave-untagged`). O aviso seguinte traz o "Desfazer", que reverte os mesmos grupos. O nível 0 refeito depois de uma tag nova (F65) passa a rever também os grupos respondidos pelo modelo maior. Testes em `tests/test_classification_heavy.py`.

<a id="f68"></a>
**F68 — Fluxograma da classificação em cascata.** O `docs/classification.md` descreve a cascata da D14 com a mesma legenda de cores. O fluxograma tem cinco blocos:
1. os vetores de toda a entrada e os grupos pela imagem e pelo tempo;
2. o nível 0 das fotos parecidas;
3. o nível 1 do modelo de visão, com a tag ideal;
4. o nível 2 do modelo maior, em que a falha ou a decisão no meio do lote deixam a resposta do nível 1;
5. a Revisão, em que a tag nova aprovada volta ao nível 0.

O texto traz os números da cascata com um exemplo, cada um igual à constante do código:
- o intervalo de 3 h entre grupos;
- o corte de 0,25 entre vetores;
- as 10 vizinhas;
- a margem de 0,2;
- o corte automático, de precisão de 95% com 30 resolvidas, e 0,8 sem rodada.

O documento também cobre:
- o que o modelo recebe: a descrição, depois a tag ideal e só então a escolha, com as pistas como pistas;
- o que o modelo devolve;
- a tabela da Revisão com a decisão única da D15, inclusive o "Deixar sem tag" dos grupos sem resolução.

No `docs/flow.md`, as linhas da Classificação e da Revisão acompanham.

---

## 🚫 Descartado

| ID | Tipo | Resumo | Serve |
| --- | --- | --- | --- |
| **F17** | Spike | Re-rotular mídia que o digiKam já conhece | — |
| **F19** | Spike | Classificador por vizinhança com embedding de imagem | N1 |
| **F46** | Spike | Grupos e lugares por semelhança | N1 |
| **F48** | Feature | Lugar como evidência: GPS e nome da cidade | N1 |

<a id="f17"></a>
**F17 — Descartado.** 🚫 Descartada por quem usa em 22/12: re-rotular mídia que o digiKam já conhece fica com o digiKam (D11, D16). A rota pelo banco contraria a D2, e a rota pelo sidecar seria o app editando tags do acervo antigo.

<a id="f19"></a>
**F19 — Descartado.** 🚫 Virou o nível 0 da cascata (F63, D14): a medição da F44 já mostrou as fotos parecidas acertando mais que o modelo de visão, e o nível 0 mede o corte por cobertura e precisão.

<a id="f46"></a>
**F46 — Descartado.** 🚫 A parte de imagem virou a F62 (grupos pela imagem e pelo tempo, D14); os lugares que se repetem pelo GPS ficam com a F48, que já trata o lugar como evidência.

<a id="f48"></a>
**F48 — Descartado.** 🚫 Descartada por quem usa em 22/12: o acervo medido não tem GPS (nenhuma de 1224 fotos da Biblioteca, nenhuma de 200 da entrada), então o sinal de lugar não mudaria nenhuma sugestão.
