<!-- ARQUIVO GERADO POR scripts/roadmap.py (skill feature-roadmap) -- NÃO EDITAR À MÃO. -->

> ⚠️ **Este arquivo é gerado automaticamente — não edite manualmente.** Toda mudança (inserir/atualizar/concluir/descartar/remover um item, cadastrar ou atualizar uma necessidade/decisão/marco, o cabeçalho) passa por `scripts/roadmap.py` (ver `SKILL.md`); uma edição direta aqui é sobrescrita sem aviso na próxima regeneração.

# Roadmap do MediaTagger

> Kanban do projeto, segue a metodologia da skill `feature-roadmap`. Companion: [DECISIONS.md](DECISIONS.md) — lá está o "porquê" (necessidades `N#` e decisões `D#`); aqui fica só o "o quê construir, em que ordem e em que estado está".
>
> **Regra de sincronização:** os dois documentos usam os mesmos IDs (`N#`, `D#`) e devem sempre concordar sobre a decisão vigente de cada item.
>
> **Arquivo morto:** [DECISIONS_ARCHIVE.md](DECISIONS_ARCHIVE.md) — itens encerrados saem dos dois documentos pra lá, inteiros. Consulta por ID.
>
> **Última mudança (2026-12-22):** Concluídos o inventário do HD (F15) e o modo sem digiKam (F21); a ferramenta de medição da descoberta de categorias (F16) está pronta para rodar no computador de quem usa.

## Glossário

> Descrição completa de cada `N#`/`D#` em `DECISIONS.md`; `F#` é espelho do kanban abaixo. "Condiciona" é derivado dos cards: as `F#` que citam aquele `N#`/`D#`.

| ID | Tipo | Resumo | Marco | Condiciona (F#) | Esforço | Custo-benefício | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **N1** | — | Mídia nova do celular entra na Biblioteca já rotulada | — | [F12](#f12), [F40](#f40), [F45](#f45), [F47](#f47), [F49](#f49) | — | — | — |
| **N2** | — | Organizar o HD bagunçado | — | [F16](#f16), [F18](#f18) | — | — | — |
| **N3** | — | Usar sem o digiKam | — | — | — | — | — |
| [**F12**](#f12) | Spike | Teste do digiKam numa cópia | M2 | — | Baixo | Excelente | ⏳ |
| [**F16**](#f16) | Spike | Descoberta de categorias por embeddings: ferramenta de medição | M4 | — | Médio | Bom | ⏳ |
| [**F18**](#f18) | Feature | Documentos do HD | — | — | Alto | Incerto | 💤 |
| [**F40**](#f40) | Melhoria | Tema alternativo Fichário | — | — | Baixo | Médio | 💤 |
| [**F45**](#f45) | Spike | Meta-classificador da confiança | — | — | — | — | 🔍 |
| [**F47**](#f47) | Spike | Dono do evento pelos rostos | — | — | — | — | 🔍 |
| [**F49**](#f49) | Spike | Medir com repetição: autoconsistência e exemplos visuais | — | — | — | — | 🔍 |

<details>
<summary><strong>Concluído / decidido / descartado (14 itens — clique pra expandir)</strong></summary>

| ID | Tipo | Resumo | Marco | Condiciona (F#) | Esforço | Custo-benefício | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **D1** | — | Escopo: foto e vídeo, num projeto só | — | [F18](#f18) | — | — | ✅ |
| **D2** | — | Integração com o digiKam: sidecar antes do primeiro scan, banco só lido | — | [F12](#f12) | — | — | ✅ |
| **D3** | — | Formato do sidecar | — | [F12](#f12) | — | — | ✅ |
| **D4** | — | Taxonomia: a árvore do digiKam é a lista fechada | — | [F16](#f16) | — | — | ✅ |
| **D5** | — | Eventos: grupos pelo tempo, classificados com o contexto do acervo | — | — | — | — | ✅ |
| **D6** | — | App local: interface web numa janela própria | — | — | — | — | ✅ |
| **D7** | — | Operação: segundo plano, prévia e servidor só local | — | — | — | — | ✅ |
| **D8** | — | Modelo de visão: servidor local e modelo à escolha de quem usa | — | — | — | — | ✅ |
| **D11** | — | Re-rotular mídia que o digiKam já conhece fica com o digiKam | — | — | — | — | ✅ |
| **D12** | — | Arquivos: mover, e o que sai do fluxo vai para a lixeira do app | — | — | — | — | ✅ |
| **D13** | — | Sugestão por evidências, com raciocínio do modelo e índice que aprende com a Revisão | — | [F16](#f16), [F45](#f45), [F47](#f47), [F49](#f49) | — | — | ✅ |
| **D14** | — | Classificação em cascata: do sinal barato ao modelo caro | — | — | — | — | ✅ |
| **D15** | — | Revisão: uma decisão por grupo, sem ação destrutiva | — | — | — | — | ✅ |
| **D16** | — | Papel do app: com o digiKam, só sugere; sem o digiKam, cuida das tags inteiras | — | — | — | — | ✅ |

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

### M2 — Entrada → Biblioteca

> **Objetivo:** A mídia nova do celular entra na Biblioteca rotulada e revisada, com volta para qualquer passo.
>
> **Serve:** N1
>
> **Progresso:** 24/25 concluídos

| # | ID | Tipo | Resumo | Depende de | Status |
| --- | --- | --- | --- | --- | --- |
| 1 | **F5** | Feature | Inventário com cache retomável | — | 📦 Arquivado |
| 2 | **F6** | Feature | Duplicatas, exatas e perceptuais | — | 📦 Arquivado |
| 3 | **F22** | Feature | Mover duplicatas, com o diário e o desfazer | — | 📦 Arquivado |
| 4 | **F7** | Feature | Classificação em lote | — | 📦 Arquivado |
| 5 | **F8** | Feature | Eventos pelo tempo, com nome sugerido | — | 📦 Arquivado |
| 6 | **F9** | Feature | Tela de revisão | — | 📦 Arquivado |
| 7 | [**F12**](#f12) | Spike | Teste do digiKam numa cópia | — | ⏳ Pendente |
| 8 | **F10** | Feature | Gravar os sidecars | — | 📦 Arquivado |
| 9 | **F11** | Feature | Levar para a Biblioteca e conferir | — | 📦 Arquivado |
| 10 | **F13** | Docs | Guia de uso: da mídia sem organização à Biblioteca | — | 📦 Arquivado |
| 11 | **F25** | Melhoria | Ícone na janela e no executável | — | 📦 Arquivado |
| 12 | **F20** | Feature | Executável para Windows | — | 📦 Arquivado |
| 13 | **F26** | Manutenção | Estrutura em backend/ e frontend/, com pnpm dev na raiz | — | 📦 Arquivado |
| 14 | **F27** | Performance | Testes rápidos | — | 📦 Arquivado |
| 15 | **F23** | Feature | Identidade visual e design system | — | 📦 Arquivado |
| 16 | **F28** | Melhoria | Menu pelo fluxo, configuração na tela de cada etapa e salvamento automático | — | 📦 Arquivado |
| 17 | **F29** | Melhoria | O modelo carregado no servidor, e a imagem a 1024 px | — | 📦 Arquivado |
| 18 | **F30** | Feature | Assistente de primeiro uso | — | 📦 Arquivado |
| 19 | **F31** | Feature | Painel de tarefas, com fila e tempo restante | — | 📦 Arquivado |
| 20 | **F32** | Feature | Lixeira do app | — | 📦 Arquivado |
| 21 | **F33** | Melhoria | Duplicatas como no digiKam: detectar só marca | — | 📦 Arquivado |
| 22 | **F34** | Feature | Limpeza: descartar prints, fotos tremidas e o que não vai para o acervo | — | 📦 Arquivado |
| 23 | **F35** | Melhoria | Classificação por grupo com o contexto do acervo, e o acerto medido por grupo | — | 📦 Arquivado |
| 24 | **F36** | Correção | Correções da Revisão | — | 📦 Arquivado |
| 25 | **F24** | Melhoria | Redesenho das telas restantes | — | 📦 Arquivado |

### M4 — HD

> **Objetivo:** Saber o que há no HD e levar a mídia dele para a Biblioteca pelo mesmo fluxo.
>
> **Serve:** N2
>
> **Progresso:** 1/2 concluídos

| # | ID | Tipo | Resumo | Depende de | Status |
| --- | --- | --- | --- | --- | --- |
| 1 | **F15** | Feature | Inventário do HD | — | 📦 Arquivado |
| 2 | [**F16**](#f16) | Spike | Descoberta de categorias por embeddings: ferramenta de medição | — | ⏳ Pendente |

### Sem marco

> Os itens ⏳ e 🔍 que ainda não entraram em nenhum marco, do que mais destrava trabalho para o que menos ("Destrava" é quantos itens em aberto esperam por aquele). É daqui que sai o próximo marco; os 💤 ficam só no kanban.

| ID | Tipo | Resumo | Serve | Depende de | Destrava | Status |
| --- | --- | --- | --- | --- | --- | --- |
| [**F45**](#f45) | Spike | Meta-classificador da confiança | N1 | — | 0 | 🔍 Em avaliação |
| [**F47**](#f47) | Spike | Dono do evento pelos rostos | N1 | — | 0 | 🔍 Em avaliação |
| [**F49**](#f49) | Spike | Medir com repetição: autoconsistência e exemplos visuais | N1 | — | 0 | 🔍 Em avaliação |

---

## ⏳ Pendente

| ID | Tipo | Resumo | Serve | D# | Marco | Depende de | Esforço | Risco | Valor | Custo-benefício |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **F12** | Spike | Teste do digiKam numa cópia | N1 | D2, D3 | M2 | — | Baixo | Baixo | Alto | Excelente |
| **F16** | Spike | Descoberta de categorias por embeddings: ferramenta de medição | N2 | D13, D4 | M4 | — | Médio | Baixo | Médio | Bom |

<a id="f12"></a>
**F12 — Teste do digiKam numa cópia.** Pergunta: o caminho da D2 funciona como a leitura do código-fonte indica? Montagem: uma cópia de um pedaço pequeno da Biblioteca e um perfil separado do digiKam (outra configuração e outro banco), com as mesmas opções de metadados. Os casos: (1) mídia nova chega com o sidecar no formato da D3, escrito à mão com o exiftool, e as tags aparecem no digiKam com o caminho exato, sem tag repetida por diferença de grafia; (2) depois disso, uma estrela dada no digiKam regrava o sidecar, e as tags continuam lá; (3) o sidecar chega antes da mídia, com um scan no meio, e nada quebra; (4) uma tag que não existe na árvore é criada no lugar certo. Critério: os quatro casos passam; o que falhar volta para a D2 ou a D3 antes da F10. Gatilho: antes da F10.

<a id="f16"></a>
**F16 — Descoberta de categorias por embeddings.** Pergunta: os nomes que o modelo dá aos grupos que ficaram sem tag se juntam por parecença, além do texto igual que a tag sugerida da D14 já junta ("Praia" e "Litoral" virariam uma sugestão só)? A mídia do HD chega aqui pela pasta de entrada, como mídia nova, então a amostra são os grupos da classificação comum com desfecho "nenhuma destas" ou tag nova, que têm descrição e tag ideal. A ferramenta mora na tela Avaliação: exporta esses grupos num CSV (id do grupo, descrição, tag ideal e uma coluna vazia para quem usa escrever o grupo à mão) numa pasta escolhida; depois lê o CSV preenchido e, para cada modelo de embedding informado (os candidatos `nomic-embed-text` v1.5 e `bge-m3`, pelo nome no servidor local) e cada texto (a descrição, a tag ideal e as duas juntas), gera os embeddings no servidor local, agrupa com o agrupamento hierárquico por cosseno que a classificação já usa, numa faixa de cortes, e compara com os grupos feitos à mão. O resultado mostra, por modelo, texto e corte, quantos grupos à mão saíram iguais e a precisão e a cobertura dos pares, e guarda cada medição. Critério: numa amostra de umas 100 descrições agrupadas à mão, ganha o candidato que reproduz mais desses grupos; no empate, o menor. A medição roda no computador de quem usa, com o servidor do modelo.

---

## 🔍 Em avaliação

| ID | Tipo | Resumo | Serve | D# | Marco | Depende de | Falta |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **F45** | Spike | Meta-classificador da confiança | N1 | D13 | — | — | Se a confiança dada pelo próprio modelo, sem combinação, já basta para separar o que precisa de atenção. |
| **F47** | Spike | Dono do evento pelos rostos | N1 | D13 | — | — | Como ler os rostos já marcados no digiKam (regiões e pessoas no banco) e se a marcação de rostos das mídias novas pode acontecer antes da sugestão, já que hoje ela vem depois do MediaTagger. |
| **F49** | Spike | Medir com repetição: autoconsistência e exemplos visuais | N1 | D13 | — | — | Quantas repetições ou que tamanho de amostra separam duas variantes, e se 3× o tempo do lote cabe no uso (uma noite para o acervo novo). |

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
| **F18** | Feature | Documentos do HD | N2 | D1 | — | — | Alto | Alto | Médio | Incerto |
| **F40** | Melhoria | Tema alternativo Fichário | N1 | — | — | — | Baixo | Baixo | Baixo | Médio |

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

> Nenhum item neste status.

---

## 🚫 Descartado

> Nenhum item neste status.
