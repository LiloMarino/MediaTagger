<!-- ARQUIVO GERADO POR scripts/roadmap.py (skill feature-roadmap) -- NÃO EDITAR À MÃO. -->

> ⚠️ **Este arquivo é gerado automaticamente — não edite manualmente.** Toda mudança (inserir/atualizar/concluir/descartar/remover um item, cadastrar ou atualizar uma necessidade/decisão/marco, o cabeçalho) passa por `scripts/roadmap.py` (ver `SKILL.md`); uma edição direta aqui é sobrescrita sem aviso na próxima regeneração.

# Roadmap do MediaTagger

> Kanban do projeto, segue a metodologia da skill `feature-roadmap`. Companion: [DECISIONS.md](DECISIONS.md) — lá está o "porquê" (necessidades `N#` e decisões `D#`); aqui fica só o "o quê construir, em que ordem e em que estado está".
>
> **Regra de sincronização:** os dois documentos usam os mesmos IDs (`N#`, `D#`) e devem sempre concordar sobre a decisão vigente de cada item.
>
> **Última mudança (2026-12-10):** Criado o roadmap inicial: medição do modelo (M1), fluxo da entrada para a Biblioteca (M2), vídeo (M3) e HD (M4).

## Glossário

> Descrição completa de cada `N#`/`D#` em `DECISIONS.md`; `F#` é espelho do kanban abaixo. "Condiciona" é derivado dos cards: as `F#` que citam aquele `N#`/`D#`.

| ID | Tipo | Resumo | Marco | Condiciona (F#) | Esforço | Custo-benefício | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **N1** | — | Mídia nova do celular entra na Biblioteca já rotulada | — | [F1](#f1), [F2](#f2), [F3](#f3), [F4](#f4), [F5](#f5), [F6](#f6), [F7](#f7), [F8](#f8), [F9](#f9), [F10](#f10), [F11](#f11), [F12](#f12), [F13](#f13), [F14](#f14), [F19](#f19), [F20](#f20) | — | — | — |
| **N2** | — | Organizar o HD bagunçado | — | [F6](#f6), [F14](#f14), [F15](#f15), [F16](#f16), [F18](#f18) | — | — | — |
| **D10** | — | Embeddings só na descoberta de categorias do HD | — | [F16](#f16) | — | — | 🔍 |
| **D11** | — | Re-rotular mídia que o digiKam já conhece | — | [F17](#f17) | — | — | 🔍 |
| [**F1**](#f1) | Feature | Esqueleto do app, configuração e diagnóstico | M1 | — | Alto | Bom | ⏳ |
| [**F2**](#f2) | Feature | Leitor do banco do digiKam | M1 | — | Médio | Bom | ⏳ |
| [**F3**](#f3) | Feature | Classificar uma mídia | M1 | — | Médio | Excelente | ⏳ |
| [**F4**](#f4) | Feature | Avaliação: o quanto confiar no modelo | M1 | — | Alto | Bom | ⏳ |
| [**F5**](#f5) | Feature | Inventário com cache retomável | M2 | — | Médio | Bom | ⏳ |
| [**F6**](#f6) | Feature | Duplicatas, exatas e perceptuais | M2 | — | Médio | Bom | ⏳ |
| [**F7**](#f7) | Feature | Classificação em lote | M2 | — | Baixo | Excelente | ⏳ |
| [**F8**](#f8) | Feature | Eventos pelo tempo, com nome sugerido | M2 | — | Médio | Bom | ⏳ |
| [**F9**](#f9) | Feature | Tela de revisão | M2 | — | Alto | Bom | ⏳ |
| [**F10**](#f10) | Feature | Gravar os sidecars | M2 | — | Médio | Bom | ⏳ |
| [**F11**](#f11) | Feature | Levar para a Biblioteca e conferir | M2 | — | Médio | Bom | ⏳ |
| [**F12**](#f12) | Spike | Teste do digiKam numa cópia | M2 | — | Baixo | Excelente | ⏳ |
| [**F13**](#f13) | Docs | Guia do fluxo Celular → MediaTagger → Biblioteca | M2 | — | Baixo | Bom | ⏳ |
| [**F14**](#f14) | Feature | Vídeo: quadros-chave, classificação e sidecar | M3 | — | Médio | Bom | ⏳ |
| [**F15**](#f15) | Feature | Inventário do HD | M4 | — | Médio | Bom | ⏳ |
| [**F16**](#f16) | Spike | Descoberta de categorias por embeddings | M4 | — | — | — | 🔍 |
| [**F17**](#f17) | Spike | Re-rotular mídia que o digiKam já conhece | — | — | — | — | 🔍 |
| [**F18**](#f18) | Feature | Documentos do HD | — | — | Alto | Incerto | 💤 |
| [**F19**](#f19) | Spike | Classificador por vizinhança com embedding de imagem | — | — | Médio | Incerto | 💤 |
| [**F20**](#f20) | Feature | Executável para Windows | M2 | — | Médio | Bom | ⏳ |

<details>
<summary><strong>Concluído / decidido / descartado (9 itens — clique pra expandir)</strong></summary>

| ID | Tipo | Resumo | Marco | Condiciona (F#) | Esforço | Custo-benefício | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **D1** | — | Escopo: foto e vídeo, num projeto só | — | [F14](#f14), [F15](#f15), [F18](#f18) | — | — | ✅ |
| **D2** | — | Integração com o digiKam: sidecar antes do primeiro scan, banco só lido | — | [F2](#f2), [F12](#f12), [F13](#f13) | — | — | ✅ |
| **D3** | — | Formato do sidecar | — | [F1](#f1), [F10](#f10), [F11](#f11), [F12](#f12), [F14](#f14) | — | — | ✅ |
| **D4** | — | Taxonomia: a árvore do digiKam é a lista fechada | — | [F2](#f2), [F3](#f3), [F16](#f16) | — | — | ✅ |
| **D5** | — | Eventos: agrupados pelo tempo e nomeados pelo tipo | — | [F8](#f8) | — | — | ✅ |
| **D6** | — | App local: interface web numa janela própria | — | [F1](#f1), [F5](#f5), [F9](#f9), [F20](#f20) | — | — | ✅ |
| **D7** | — | Operação: segundo plano, prévia e servidor só local | — | [F1](#f1), [F4](#f4), [F5](#f5), [F7](#f7), [F10](#f10), [F11](#f11) | — | — | ✅ |
| **D8** | — | Modelo de visão: servidor local e modelo à escolha de quem usa | — | [F1](#f1), [F3](#f3), [F4](#f4) | — | — | ✅ |
| **D9** | — | Arquivos: mover, nunca editar nem apagar | — | [F10](#f10), [F11](#f11) | — | — | ✅ |

</details>

---

## 🚦 Livre pra pegar

> Derivado do grafo de dependências: os itens que podem ser pegos agora, com toda dependência já ✅. A ordem segue o plano: primeiro os itens de cada versão (ou marco) na ordem dele, depois o resto pelo "Destrava", que é quantos itens em aberto esperam por aquele, direta ou indiretamente. 💤 (sem prioridade) e 🚫 não entram.

| ID | Tipo | Resumo | Marco | Destrava | Esforço | Custo-benefício | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [**F1**](#f1) | Feature | Esqueleto do app, configuração e diagnóstico | M1 · 1º | 17 | Alto | Bom | ⏳ |
| [**F12**](#f12) | Spike | Teste do digiKam numa cópia | M2 · 6º | 6 | Baixo | Excelente | ⏳ |

---

## 🧭 Marcos

### M1 — Medição

> **Objetivo:** Saber, com números das próprias fotos, o quanto o modelo acerta as tags e quanto tempo leva.
>
> **Serve:** N1
>
> **Progresso:** 0/4 concluídos

| # | ID | Tipo | Resumo | Depende de | Status |
| --- | --- | --- | --- | --- | --- |
| 1 | [**F1**](#f1) | Feature | Esqueleto do app, configuração e diagnóstico | — | ⏳ Pendente |
| 2 | [**F2**](#f2) | Feature | Leitor do banco do digiKam | [F1](#f1) | ⏳ Pendente |
| 3 | [**F3**](#f3) | Feature | Classificar uma mídia | [F2](#f2) | ⏳ Pendente |
| 4 | [**F4**](#f4) | Feature | Avaliação: o quanto confiar no modelo | [F2](#f2), [F3](#f3) | ⏳ Pendente |

### M2 — Entrada → Biblioteca

> **Objetivo:** A mídia nova do celular entra na Biblioteca rotulada e revisada, com volta para qualquer passo.
>
> **Serve:** N1
>
> **Progresso:** 0/10 concluídos

| # | ID | Tipo | Resumo | Depende de | Status |
| --- | --- | --- | --- | --- | --- |
| 1 | [**F5**](#f5) | Feature | Inventário com cache retomável | [F1](#f1) | ⏳ Pendente |
| 2 | [**F6**](#f6) | Feature | Duplicatas, exatas e perceptuais | [F2](#f2), [F5](#f5) | ⏳ Pendente |
| 3 | [**F7**](#f7) | Feature | Classificação em lote | [F3](#f3), [F5](#f5), [F6](#f6) | ⏳ Pendente |
| 4 | [**F8**](#f8) | Feature | Eventos pelo tempo, com nome sugerido | [F7](#f7) | ⏳ Pendente |
| 5 | [**F9**](#f9) | Feature | Tela de revisão | [F6](#f6), [F8](#f8) | ⏳ Pendente |
| 6 | [**F12**](#f12) | Spike | Teste do digiKam numa cópia | — | ⏳ Pendente |
| 7 | [**F10**](#f10) | Feature | Gravar os sidecars | [F9](#f9), [F12](#f12) | ⏳ Pendente |
| 8 | [**F11**](#f11) | Feature | Levar para a Biblioteca e conferir | [F10](#f10) | ⏳ Pendente |
| 9 | [**F13**](#f13) | Docs | Guia do fluxo Celular → MediaTagger → Biblioteca | [F11](#f11) | ⏳ Pendente |
| 10 | [**F20**](#f20) | Feature | Executável para Windows | [F11](#f11) | ⏳ Pendente |

### M3 — Vídeo

> **Objetivo:** Os vídeos do celular passam pelo mesmo fluxo das fotos.
>
> **Serve:** N1
>
> **Progresso:** 0/1 concluídos

| # | ID | Tipo | Resumo | Depende de | Status |
| --- | --- | --- | --- | --- | --- |
| 1 | [**F14**](#f14) | Feature | Vídeo: quadros-chave, classificação e sidecar | [F7](#f7), [F10](#f10) | ⏳ Pendente |

### M4 — HD

> **Objetivo:** Saber o que há no HD e levar a mídia dele para a Biblioteca pelo mesmo fluxo.
>
> **Serve:** N2
>
> **Progresso:** 0/2 concluídos

| # | ID | Tipo | Resumo | Depende de | Status |
| --- | --- | --- | --- | --- | --- |
| 1 | [**F15**](#f15) | Feature | Inventário do HD | [F5](#f5), [F6](#f6) | ⏳ Pendente |
| 2 | [**F16**](#f16) | Spike | Descoberta de categorias por embeddings | [F7](#f7), [F15](#f15) | 🔍 Em avaliação |

### Sem marco

> Os itens ⏳ e 🔍 que ainda não entraram em nenhum marco, do que mais destrava trabalho para o que menos ("Destrava" é quantos itens em aberto esperam por aquele). É daqui que sai o próximo marco; os 💤 ficam só no kanban.

| ID | Tipo | Resumo | Serve | Depende de | Destrava | Status |
| --- | --- | --- | --- | --- | --- | --- |
| [**F17**](#f17) | Spike | Re-rotular mídia que o digiKam já conhece | — | [F12](#f12) | 0 | 🔍 Em avaliação |

---

## ⏳ Pendente

| ID | Tipo | Resumo | Serve | D# | Marco | Depende de | Esforço | Risco | Valor | Custo-benefício |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **F1** | Feature | Esqueleto do app, configuração e diagnóstico | N1 | D6, D7, D3, D8 | M1 | — | Alto | Médio | Alto | Bom |
| **F2** | Feature | Leitor do banco do digiKam | N1 | D2, D4 | M1 | [F1](#f1) | Médio | Médio | Alto | Bom |
| **F3** | Feature | Classificar uma mídia | N1 | D4, D8 | M1 | [F2](#f2) | Médio | Médio | Alto | Excelente |
| **F4** | Feature | Avaliação: o quanto confiar no modelo | N1 | D8, D7 | M1 | [F2](#f2), [F3](#f3) | Alto | Médio | Alto | Bom |
| **F5** | Feature | Inventário com cache retomável | N1 | D6, D7 | M2 | [F1](#f1) | Médio | Baixo | Alto | Bom |
| **F6** | Feature | Duplicatas, exatas e perceptuais | N1, N2 | — | M2 | [F2](#f2), [F5](#f5) | Médio | Médio | Médio | Bom |
| **F7** | Feature | Classificação em lote | N1 | D7 | M2 | [F3](#f3), [F5](#f5), [F6](#f6) | Baixo | Baixo | Alto | Excelente |
| **F8** | Feature | Eventos pelo tempo, com nome sugerido | N1 | D5 | M2 | [F7](#f7) | Médio | Médio | Médio | Bom |
| **F9** | Feature | Tela de revisão | N1 | D6 | M2 | [F6](#f6), [F8](#f8) | Alto | Médio | Alto | Bom |
| **F10** | Feature | Gravar os sidecars | N1 | D3, D9, D7 | M2 | [F9](#f9), [F12](#f12) | Médio | Médio | Alto | Bom |
| **F11** | Feature | Levar para a Biblioteca e conferir | N1 | D3, D9, D7 | M2 | [F10](#f10) | Médio | Médio | Alto | Bom |
| **F12** | Spike | Teste do digiKam numa cópia | N1 | D2, D3 | M2 | — | Baixo | Baixo | Alto | Excelente |
| **F13** | Docs | Guia do fluxo Celular → MediaTagger → Biblioteca | N1 | D2 | M2 | [F11](#f11) | Baixo | Baixo | Médio | Bom |
| **F14** | Feature | Vídeo: quadros-chave, classificação e sidecar | N1, N2 | D1, D3 | M3 | [F7](#f7), [F10](#f10) | Médio | Médio | Médio | Bom |
| **F15** | Feature | Inventário do HD | N2 | D1 | M4 | [F5](#f5), [F6](#f6) | Médio | Médio | Alto | Bom |
| **F20** | Feature | Executável para Windows | N1 | D6 | M2 | [F11](#f11) | Médio | Médio | Médio | Bom |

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
**F6 — Duplicatas.** Acha mídia repetida dentro da entrada e contra a Biblioteca. A exata tem o mesmo SHA-256 (F5). A perceptual é o mesmo conteúdo recomprimido ou redimensionado, como a foto que voltou de um aplicativo de mensagem: pHash pelo pacote `imagehash`, comparado pela distância de Hamming (quantos dos 64 bits dos dois hashes diferem: 0 é a mesma imagem) até um limite calibrado em pares conhecidos. Os hashes da Biblioteca são calculados uma vez, a partir da ligação item ↔ arquivo da F2, e ficam no cache. O resultado é uma marca no item ("duplicata de …", com o caminho do original), que a revisão (F9) mostra lado a lado e a mudança para a Biblioteca (F11) leva para a pasta de duplicatas, sem apagar nada. Gatilho: depois da F5.

<a id="f7"></a>
**F7 — Classificação em lote.** Na tela Classificação, um botão roda a F3, em segundo plano (D7), em todas as fotos do inventário que ainda não têm resposta, e grava cada resposta no cache assim que ela chega. Parar e rodar de novo continua de onde parou. Dois limites opcionais deixam o lote rodar de madrugada sem passar da hora: um número máximo de mídias e um horário para parar. As duplicatas marcadas pela F6 são puladas. Uma resposta inválida fica registrada como falha, e a mídia vai para a revisão. Gatilho: depois da F6.

<a id="f8"></a>
**F8 — Eventos pelo tempo, com nome sugerido.** No fim da classificação em lote (F7), as fotos são agrupadas pela data da F5: uma sequência sem intervalo maior que o limite (3 h para começar, configurável) é um evento, e um grupo com menos de 5 fotos (configurável) fica como fotos avulsas. Para cada evento, uma chamada ao modelo leva um mosaico de até 9 miniaturas e a lista dos tipos de evento que já existem na árvore (os filhos do ramo de eventos escolhido na configuração), e pede um tipo da lista ou "novo", com um nome sugerido. O nome é só sugestão: a tag nova nasce aprovada na revisão (D5). Gatilho: depois da F7.

<a id="f9"></a>
**F9 — Tela de revisão.** A tela Revisão mostra uma grade agrupada por evento e, fora dos eventos, pela tag sugerida, com a miniatura (F5), as tags sugeridas e as duplicatas lado a lado com o original (F6). As ações: aprovar o grupo inteiro; trocar ou acrescentar tag em várias mídias de uma vez, com busca na árvore; aprovar o nome de um evento novo; rejeitar uma mídia. Tudo vira um rascunho no cache, e nada toca arquivo até a gravação (F10). Uma mídia revisada guarda a marca do que foi revisto: se uma nova classificação mudar a sugestão, ela volta para a fila. A grade carrega sob demanda, para uma entrada de milhares de mídias abrir rápido (D6). Gatilho: depois da F8.

<a id="f10"></a>
**F10 — Gravar os sidecars.** Na tela Aplicar, a prévia mostra o que o rascunho aprovado na revisão (F9) vai escrever: quantos sidecars nascem, quantos ganham tags e quais. Com a confirmação, o trabalho roda em segundo plano (D7) e escreve o sidecar de cada mídia no formato da D3, ainda na pasta de entrada. `xmp.py` mantém um exiftool aberto em `-stay_open` e escreve os seis campos de tag; o sidecar novo nasce com o XMP que já estava embutido na mídia. Antes de cada escrita, o diário (`journal.py`, SQLite no estado) registra o que vai mudar e guarda uma cópia do sidecar anterior, se havia um. A tela Histórico lista as execuções e desfaz a última, ou uma escolhida, devolvendo cada sidecar ao estado anterior (D9). Gatilho: depois da F12, que confirma o formato numa cópia.

<a id="f11"></a>
**F11 — Levar para a Biblioteca e conferir.** A prévia da tela Aplicar passa a mostrar também para onde cada mídia vai, e a confirmação, depois de gravar os sidecars, move cada mídia que já tem o sidecar escrito para a pasta do ano dela na Biblioteca, pela data da F5 (`Biblioteca/2024`): o sidecar primeiro, a mídia depois (D3). Rejeitadas e duplicatas vão para as pastas próprias delas, escolhidas na configuração e fora da coleção. Um nome que já existe no destino nunca é sobrescrito: se for a mesma mídia (mesmo hash), ela vai para as duplicatas; se não for, fica na entrada e aparece no relatório. Cada movimento entra no diário antes de acontecer, e o Histórico da F10 passa a desfazer movimentos também (D9). Depois de o digiKam procurar itens novos, o botão Conferir olha no banco (F2) se cada mídia movida está lá com as tags que o sidecar levou, e lista as que faltam. Gatilho: depois da F10.

<a id="f12"></a>
**F12 — Teste do digiKam numa cópia.** Pergunta: o caminho da D2 funciona como a leitura do código-fonte indica? Montagem: uma cópia de um pedaço pequeno da Biblioteca e um perfil separado do digiKam (outra configuração e outro banco), com as mesmas opções de metadados. Os casos: (1) mídia nova chega com o sidecar no formato da D3, escrito à mão com o exiftool, e as tags aparecem no digiKam com o caminho exato, sem tag repetida por diferença de grafia; (2) depois disso, uma estrela dada no digiKam regrava o sidecar, e as tags continuam lá; (3) o sidecar chega antes da mídia, com um scan no meio, e nada quebra; (4) uma tag que não existe na árvore é criada no lugar certo. Critério: os quatro casos passam; o que falhar volta para a D2 ou a D3 antes da F10. Gatilho: antes da F10.

<a id="f13"></a>
**F13 — Guia do fluxo Celular → MediaTagger → Biblioteca.** Para quem monta o fluxo do zero na própria máquina. Cobre: como levar a mídia do celular para uma pasta de entrada fora da coleção do digiKam (D2), com o Syncthing como exemplo; a ordem das telas (Entrada, Classificação, Revisão, Aplicar, Conferir) num diagrama mermaid; o que fazer no digiKam depois da mudança para a Biblioteca (procurar itens novos); onde ficam as rejeitadas e as duplicatas; e a armadilha do Syncthing: numa pasta "Receber somente", mover a mídia para fora conta como mudança local, e "Reverter mudanças locais" baixa de novo tudo o que ainda está no celular. Mora em `docs/flow.md`, com um link no README. Gatilho: depois da F11, quando o fluxo inteiro já roda e o guia descreve o que funcionou.

<a id="f14"></a>
**F14 — Vídeo.** O inventário (F5) passa a tratar vídeo: a data vem do `creation_time` do contêiner, lido pelo `ffprobe`, e a miniatura é um quadro do meio. Para classificar, o `ffmpeg` extrai 6 quadros espalhados pela duração e os junta num mosaico 3×2, que vai ao modelo como uma imagem só, na mesma chamada da F3, com a instrução de que é um vídeo. A revisão mostra o mosaico, e o sidecar segue a D3 (`video.mp4.xmp`). Vídeo está no escopo pela D1. Gatilho: com o M2 pronto e vídeos parados na entrada.

<a id="f15"></a>
**F15 — Inventário do HD.** Na tela Entrada, a pessoa escolhe outra pasta de origem (o HD) além da pasta de entrada, e o inventário da F5 roda sobre ela, só lendo, em escala de centenas de milhares de arquivos: percorre com `os.scandir`, pula as pastas de sistema e as excluídas na configuração, e registra e segue quando um arquivo não abre. Além da mídia, conta os documentos e o resto por extensão, sem abri-los. O relatório da origem diz quanto há de cada tipo e quanto ocupa, quantas mídias já estão na Biblioteca (duplicata exata ou perceptual, pela F6) e quantas são novas. Daí em diante, o HD passa pelo fluxo do M2 como mais uma entrada (D1). Gatilho: abre o M4.

<a id="f20"></a>
**F20 — Executável para Windows.** O PyInstaller empacota o app (o Python, as dependências e o build do `web/`) num executável que abre a janela da F1, e um workflow do GitHub Actions o gera num runner Windows a cada tag de versão e o publica nos Releases. O ExifTool e o FFmpeg vão junto, com as licenças deles numa pasta `licenses/`, e o Diagnóstico os procura primeiro ao lado do executável; o digiKam e o servidor do modelo continuam instalações à parte, que o Diagnóstico aponta quando faltam. O executável leva o nome do produto e a versão (arquivo de versão do PyInstaller, com o número do `pyproject.toml`). Assinatura: a SignPath Foundation assina de graça projeto de código aberto, mas só aceita projeto que já publica o executável, então a primeira release sai sem assinatura, com uma nota no README sobre o aviso "O Windows protegeu o computador" (SmartScreen). Aceito o pedido, o workflow ganha o passo `SignPath/github-action-submit-signing-request@v3` depois do upload do artefato, cada release passa por aprovação manual na SignPath, e o README ganha a seção "Code signing policy", com o texto "Free code signing provided by SignPath.io, certificate by SignPath Foundation", os papéis da equipe (autor, revisor, aprovador) e a declaração de que o app só fala com o servidor do modelo configurado. Gatilho: depois da F13, com o fluxo inteiro rodando e documentado.

---

## 🔍 Em avaliação

| ID | Tipo | Resumo | Serve | D# | Marco | Depende de | Falta |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **F16** | Spike | Descoberta de categorias por embeddings | N2 | D10, D4 | M4 | [F7](#f7), [F15](#f15) | Escolher o modelo de embedding e o limite do agrupamento, medindo numa amostra do HD agrupada à mão |
| **F17** | Spike | Re-rotular mídia que o digiKam já conhece | — | D11 | — | [F12](#f12) | Testar as duas rotas no perfil de teste da F12 e escolher uma; vale quando houver tag nova para o acervo antigo |

<a id="f16"></a>
**F16 — Descoberta de categorias por embeddings.** Pergunta: as mídias do HD que caem em "nenhuma destas" formam grupos que valem virar tag nova? Mecanismo candidato: a descrição curta que a F3 já devolve vira embedding no servidor local do modelo; os embeddings são agrupados por similaridade de cosseno (de 0, nada a ver, a 1, mesmo sentido), num agrupamento hierárquico com um limite de distância; o modelo de visão sugere um nome para cada grupo; e a revisão (F9) aprova as tags novas (D4). Candidatos de embedding: `nomic-embed-text` v1.5 e `bge-m3` (D10). Critério: numa amostra de umas 100 descrições agrupadas à mão, ganha o candidato que reproduz mais desses grupos; no empate, o menor.

<a id="f17"></a>
**F17 — Re-rotular mídia que o digiKam já conhece.** Pergunta: qual rota aplica uma tag nova a mídia que já está no banco sem perder nada (D11)? Candidatos: (a) sidecar e "Reler metadados dos arquivos" só nos itens afetados; (b) escrita no banco com o digiKam fechado e "Gravar metadados nos arquivos". Critério, no perfil de teste da F12: a tag nova aparece no banco e no sidecar, as tags antigas continuam, as regiões de rosto não se duplicam, e uma gravação posterior do digiKam (uma estrela) mantém tudo. Gatilho: quando aparecer uma tag nova que valha aplicar ao acervo antigo, como uma categoria descoberta na F16.

---

## 💤 Sem prioridade

| ID | Tipo | Resumo | Serve | D# | Marco | Depende de | Esforço | Risco | Valor | Custo-benefício |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **F18** | Feature | Documentos do HD | N2 | D1 | — | [F15](#f15) | Alto | Alto | Médio | Incerto |
| **F19** | Spike | Classificador por vizinhança com embedding de imagem | N1 | — | — | [F4](#f4) | Médio | Médio | Médio | Incerto |

<a id="f18"></a>
**F18 — Documentos do HD.** Hoje o inventário (F15) só conta os documentos. O plano: extrair o texto dos PDFs (`pypdf`) e dos documentos do Office (`python-docx`, `openpyxl`), sem OCR; pedir ao modelo uma pasta de destino de uma árvore de pastas definida antes por quem usa, na mesma mecânica de lista fechada das tags; revisar na tela de revisão (F9); e mover com o diário e o Histórico para uma pasta de documentos fora da Biblioteca. Documento escaneado como imagem fica de fora, por exigir OCR. Sem prioridade: a mídia vem primeiro (D1).

<a id="f19"></a>
**F19 — Classificador por vizinhança com embedding de imagem.** Pergunta: um classificador sem LLM, que compara a foto nova com as fotos já rotuladas, acerta tanto quanto o modelo de visão, e muito mais rápido? Plano: gerar o embedding de imagem de cada foto da Biblioteca (SigLIP ou CLIP, pelo `open_clip`, que roda até sem GPU); para uma foto nova, pegar as 10 fotos mais parecidas por similaridade de cosseno e sugerir as tags que aparecem na maioria delas. Rodar na mesma avaliação da F4, sem a foto testada entre as vizinhas, e comparar tag a tag com o modelo de visão. Critério: se acertar tanto quanto ele na maior parte das tags, vira o classificador padrão, e o modelo de visão fica com o que cai em "nenhuma destas". Sem prioridade: vale se o modelo de visão decepcionar na avaliação ou for lento demais na máquina de quem usa.

---

## ✅ Concluído

> Nenhum item neste status.

---

## 🚫 Descartado

> Nenhum item neste status.
