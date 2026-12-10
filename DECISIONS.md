# Decisões do MediaTagger

Companion: [ROADMAP.md](ROADMAP.md), o kanban dos itens (`F#`) e o plano dos marcos (`M#`).

Este documento guarda o porquê: as necessidades (`N#`), o que se quer poder fazer, ver ou saber, e as decisões transversais (`D#`), que valem para o projeto inteiro e condicionam itens. Criar ou mudar um `N#`/`D#` aqui é espelhado no Glossário do ROADMAP na mesma mudança.

**Última mudança (2026-12-10):** criada a N3, o uso sem o digiKam como fluxo alternativo, e o Contexto passou a dizer qual etapa do digiKam o MediaTagger assume.

## Contexto

O MediaTagger organiza mídia pessoal (foto e vídeo) num acervo do [digiKam](https://www.digikam.org/) e assume uma etapa dele, a das tags. O digiKam segue como o gerenciador do acervo: o reconhecimento de rostos, as buscas, as duplicatas de dentro da coleção e o resto ficam com ele. É um app local para Windows, aberto numa janela própria: um modelo de visão local sugere as tags; você revisa; o resultado vai para sidecars XMP, que o digiKam lê; e a mídia é movida para a Biblioteca. Nada sai do computador.

O ponto de partida é um acervo que já existe:

- A **Biblioteca** é a coleção do digiKam, organizada em pastas por ano, com um sidecar `nome.ext.xmp` ao lado de cada mídia. As tags formam uma árvore (eventos, lugares, temas, pessoas), e boa parte do acervo já está rotulada.
- O digiKam lê os sidecars no scan e, de preferência, grava os metadados só neles, sem tocar o arquivo original.
- A mídia nova chega do celular, sincronizada numa **pasta de entrada** que fica fora da coleção do digiKam.
- Um **HD antigo** pode guardar anos de mídia misturada com documentos, sem catálogo nenhum.
- O modelo de visão que cabe depende do hardware de cada máquina (D8).

## Necessidades

**N1. Mídia nova do celular entra na Biblioteca já rotulada ⭐**
Parar de rotular mídia por mídia: o que chega do celular entra na Biblioteca com as tags no padrão que o acervo já usa, depois de uma revisão rápida. E saber antes, com números das próprias fotos, o quanto dá para confiar nas sugestões.

**N2. Organizar o HD bagunçado**
Achar a mídia no meio de anos de pastas misturadas, saber o que já está na Biblioteca e levar o resto para lá, datado e rotulado. Os documentos do mesmo HD vêm depois da mídia.

**N3. Usar sem o digiKam**
Quem não usa o digiKam quer o mesmo da N1: a mídia nova organizada em pastas por ano e rotulada depois de uma revisão rápida. O projeto é pensado para o fluxo com o digiKam, e este é o fluxo alternativo.

## Decisões

### D1 — Escopo: foto e vídeo, num projeto só
**Status:** ✅ Decidida

**Decisão:** O MediaTagger trata foto e vídeo. O HD é mais uma entrada para a mesma Biblioteca, pelo mesmo fluxo da pasta do celular, e não um acervo à parte. Os documentos ficam fora por ora (F18).
**Por quê:** Foto e vídeo dividem o caminho inteiro: o mesmo catálogo, o mesmo sidecar, a mesma árvore de tags e a mesma revisão. Documento muda tudo: o modelo lê texto em vez de olhar a imagem, o resultado é uma pasta e não uma tag, e o digiKam sai da história. Separar foto e vídeo em dois projetos duplicaria o inventário, as duplicatas e a revisão.
**Consequências:** O inventário do HD (F15) conta os documentos, mas não os move. Quando eles entrarem, reaproveitam o inventário, as duplicatas e o diário, com um classificador próprio.

### D2 — Integração com o digiKam: o sidecar chega antes do primeiro scan, e o banco só é lido
**Status:** ✅ Decidida

**Decisão:** O MediaTagger escreve o sidecar de cada mídia **antes** de ela entrar na coleção do digiKam. Quando a mídia chega, o digiKam a vê pela primeira vez e importa as tags do sidecar. O banco do digiKam é só lido, por um snapshot, para a árvore de tags, as duplicatas e a conferência. Escrever no banco fica fora do fluxo principal.
**Por quê:** O digiKam trata de jeitos diferentes o item novo e o item que ele já conhece:

- **Item novo:** o primeiro scan lê todos os metadados do sidecar, inclusive as tags. Não há conflito.
- **Item já catalogado cujo sidecar mudou:** com a opção "Rescan File If Modified" desligada, o scan relê só dimensões e data, não as tags, e marca o arquivo como visto. Na próxima vez que o digiKam gravar aquele item (uma estrela, um rosto), ele reescreve a lista de tags do sidecar a partir do banco, e a tag externa some sem aviso.
- **"Reler metadados dos arquivos":** importa as tags, mas só acrescenta (não tira do banco a tag que falta no arquivo) e relê também as regiões de rosto.
- **Escrever no banco:** exige o digiKam fechado, porque ele mantém as tags em memória; depende de um esquema interno que muda entre versões; e deixa o sidecar desatualizado.

**Consequências:** A pasta de entrada fica fora da coleção do digiKam até a mídia ser levada para a Biblioteca (F11). Re-rotular mídia que já está na Biblioteca é outro problema (D11). Esta leitura veio do código-fonte do digiKam; a F12 a confirma numa cópia antes de a F10 e a F11 rodarem na Biblioteca de verdade.

### D3 — Formato do sidecar
**Status:** ✅ Decidida

**Decisão:**

- Um sidecar por mídia, com o nome inteiro do arquivo mais `.xmp` (`IMG_0001.jpg.xmp`), que é o nome que o digiKam usa com "Use Compatible File Name" desligado.
- Cada tag vai nos mesmos seis campos que o digiKam grava: `XMP-digiKam:TagsList` (`A/B`), `XMP-lr:HierarchicalSubject` (`A|B`), `XMP-mediapro:CatalogSets` (`A|B`), `XMP-microsoft:LastKeywordXMP` (`A/B`), `XMP-acdsee:Categories` e `XMP-dc:Subject` (só a folha, `B`). O formato de cada campo segue um sidecar gravado pelo próprio digiKam.
- O caminho da tag é idêntico ao do banco, com acento e maiúscula: uma grafia diferente vira outra tag no digiKam.
- O MediaTagger só acrescenta tags e preserva o resto do sidecar. Sidecar novo nasce com uma cópia do XMP embutido na mídia, porque, quando o sidecar existe, o digiKam lê o XMP dele no lugar do embutido.
- A escrita usa o exiftool em modo `-stay_open` (um processo para o lote inteiro), com `-charset filename=utf8`, que no Windows faz o exiftool aceitar caminho com acento.
- Ao mover, o sidecar vai antes da mídia.

**Por quê:** O digiKam lê os campos de tag numa ordem fixa, que começa pelo `TagsList`. Escrever os seis deixa o sidecar igual ao que o próprio digiKam escreveria, e um programa que leia só o `dc:subject` ou o `HierarchicalSubject` também vê as tags. O sidecar antes da mídia garante que, se um scan rodar no meio da mudança, a mídia nunca aparece sem tag.
**Consequências:** O Diagnóstico (F1) confere que o digiKam está configurado para ler os sidecars com esse nome.

### D4 — Taxonomia: a árvore do digiKam é a lista fechada
**Status:** ✅ Decidida

**Decisão:** As tags que o modelo pode sugerir são as da árvore que já existe no digiKam, menos as de pessoas e as internas do próprio digiKam. O modelo responde por structured output, com um enum fechado dessas tags mais a saída "nenhuma destas". Tag nova só nasce depois de aprovada na revisão.
**Por quê:** Escolher de uma lista é bem mais fácil para um modelo pequeno do que inventar um nome, e a lista que importa já existe: é a que o acervo usa. A saída "nenhuma destas" evita forçar uma mídia numa tag errada; ela vai para a revisão. As pessoas ficam com o reconhecimento facial do digiKam, que faz isso melhor.
**Consequências:** A árvore é lida do banco a cada execução (F2), então uma tag criada no digiKam entra na lista sem configuração. Se a árvore crescer a ponto de pesar no contexto do modelo, a pergunta pode ser dividida por ramo.

### D5 — Eventos: agrupados pelo tempo e nomeados pelo tipo
**Status:** ✅ Decidida

**Decisão:** Mídia tirada em sequência, sem um intervalo grande entre uma e outra, forma um evento. O evento é nomeado pelo **tipo**, sem ano (`Evento/Natal`, não `Natal 2025`): o ano já está na data da mídia. Um tipo que ainda não existe vira tag nova no ramo de eventos, com o nome aprovado na revisão.
**Por quê:** A data diz quando foi; a tag diz o que foi. Pôr o ano na tag cria uma tag por ano para o mesmo tipo de evento, e "todos os Natais" deixa de ser uma busca só. Agrupar pelo tempo não precisa de modelo e acerta a maior parte dos casos de celular.
**Consequências:** O limite do intervalo é um parâmetro da F8, ajustado nos dados reais, e o ramo de eventos da árvore é escolhido na configuração.

### D6 — App local: interface web numa janela própria
**Status:** ✅ Decidida

**Decisão:** O MediaTagger inteiro é um app local: backend FastAPI e frontend React com Vite, Tailwind, shadcn/ui e TanStack Query, mostrado numa janela própria pelo `pywebview`, que usa o WebView2 do Windows. Abrir o MediaTagger sobe o servidor e abre a janela; dali em diante, tudo acontece nas telas: configuração, diagnóstico, avaliação do modelo, inventário da entrada, classificação, revisão, gravação dos sidecars, mudança para a Biblioteca, conferência e histórico. As miniaturas são geradas no inventário, para a grade abrir rápido. O fluxo é rascunho e depois aplicar: o que você aprova na revisão vira um rascunho, e só a gravação escreve os sidecars. No desenvolvimento, o Vite serve o frontend no navegador.
**Por quê:** Revisar centenas de mídias pede uma grade agrupada por evento e por tag, com a sugestão do modelo ao lado e ações em lote (aprovar o grupo, trocar a tag de várias, rejeitar); no digiKam, a mídia teria de entrar na coleção antes de a revisão terminar. Com a revisão numa interface web, os outros passos ganham a mesma tela: o progresso de um lote longo, a prévia do que vai mudar antes da confirmação e o histórico para desfazer, num lugar só e sem comandos para decorar. A janela própria faz o MediaTagger abrir como um programa, e não como uma aba perdida entre as outras.
**Consequências:** O projeto tem um frontend (`web/`) com build próprio, que vai dentro do pacote Python e do executável: quem usa não precisa de Node. Pelo código, o comando `mediatagger` abre o app; o executável para Windows (F20) dispensa o Python e o terminal. As regras de operação estão na D7.

### D7 — Operação: segundo plano, prévia e servidor só local
**Status:** ✅ Decidida

**Decisão:**

- Trabalho longo (avaliação, inventário, classificação, gravação, mudança de pasta) roda em segundo plano no servidor, um de cada vez, com o progresso na tela e um botão de parar. Fechar a janela com um trabalho em andamento pede confirmação; confirmado, o trabalho para. Cada resultado vai para o estado assim que sai, então parar e rodar de novo continua de onde parou.
- Toda ação que muda arquivo mostra antes a prévia (quantos arquivos, de onde e para onde) e só roda depois da confirmação. A confirmação leva a prévia que a pessoa viu, e o servidor confere que nada mudou desde ela antes de executar.
- A configuração é um `config.toml` em `%APPDATA%\mediatagger`, editado pela tela de configuração; o estado (inventário, respostas do modelo, rascunho, diário e miniaturas) fica em `%LOCALAPPDATA%\mediatagger`.
- O servidor escuta só em `127.0.0.1`, confere o cabeçalho `Host` de toda requisição e o `Origin` das que mudam alguma coisa, e não habilita CORS.

**Por quê:** Classificar uma entrada grande leva horas num modelo local: o trabalho precisa sobreviver a uma interrupção, seja o botão de parar, a janela fechada ou o computador desligado. Um de cada vez, porque dois trabalhos disputariam o modelo e os mesmos arquivos. A prévia é o que deixa aprovar uma mudança em centenas de arquivos sabendo o que vai acontecer. Configuração (que você edita) e estado (que dá para apagar e refazer) moram separados, então limpar o estado não perde a configuração. E qualquer página aberta no navegador consegue mandar requisição para um servidor local: escutar só em `127.0.0.1` fecha o acesso de outra máquina da rede, a checagem do `Host` barra o site que se passa por endereço local (o ataque chamado DNS rebinding), e a do `Origin` barra o site que tenta disparar uma ação em nome de quem está usando.
**Consequências:** Os testes apontam `APPDATA` e `LOCALAPPDATA` para uma pasta temporária e exercitam as rotas pelo cliente de teste do FastAPI, inclusive com `Host` e `Origin` de fora.

### D8 — Modelo de visão: servidor local e modelo à escolha de quem usa
**Status:** ✅ Decidida

**Decisão:** O MediaTagger fala com o modelo pela API compatível com a da OpenAI, que o [LM Studio](https://lmstudio.ai/) (o padrão, em `http://localhost:1234/v1`), o [Ollama](https://ollama.com/) e o `llama-server` do [llama.cpp](https://github.com/ggml-org/llama.cpp) oferecem. O endereço e o modelo ficam na configuração, e o modelo é escolha de quem usa, conforme a máquina: a avaliação (F4) mostra o acerto e o tempo de cada candidato no próprio acervo. Uma mídia por chamada, reduzida a 768 px no lado maior (configurável), com a resposta presa a um JSON Schema.
**Por quê:** O modelo que cabe depende da memória de vídeo de cada máquina, e a escolha certa depende também do acervo: um modelo pequeno e rápido pode bastar para um acervo, e outro pode pedir um maior, rodando de madrugada. Só a medição no próprio acervo diz se um modelo serve. Uma mídia por chamada mantém o contexto pequeno, e os três servidores aceitam structured output por JSON Schema, que é o que a D4 precisa. O endereço padrão é local, então as fotos não saem da máquina.
**Consequências:** Trocar de modelo é configuração, e cada avaliação fica guardada com o nome do modelo, para comparar candidatos lado a lado. O Diagnóstico (F1) confere que o modelo escolhido aceita imagem e responde no esquema.

### D9 — Arquivos: mover, nunca editar nem apagar
**Status:** ✅ Decidida

**Decisão:**

- A mídia original nunca é editada nem renomeada.
- A mídia aprovada é movida (não copiada), com o sidecar, para a pasta do ano dela na Biblioteca (`Biblioteca/2024`), pela data da mídia. Rejeitadas e duplicatas vão para pastas próprias, fora da coleção.
- Nenhum arquivo é apagado. Entre discos diferentes, mover é copiar, conferir o hash da cópia e só então remover a origem.
- Toda operação que muda arquivo entra num diário antes de acontecer, e o Histórico desfaz uma execução inteira a partir dele.

**Por quê:** O acervo é pessoal e não tem substituto. Mover no mesmo disco é instantâneo e reversível; copiar dobraria o espaço e deixaria duas versões divergirem; apagar é a única operação sem volta. O diário escrito antes de cada operação deixa uma execução interrompida ser retomada ou desfeita.
**Consequências:** Liberar o espaço das duplicatas é decisão sua, fora do MediaTagger.

### D10 — Embeddings só na descoberta de categorias do HD
**Status:** 🔍 Em aberto

**Decisão:** O fluxo do celular não usa embeddings: a lista de tags já existe (D4) e os eventos se acham pelo tempo (D5). Os embeddings entram no HD, para agrupar as descrições das mídias que caíram em "nenhuma destas" e sugerir tags novas. Em aberto: qual modelo. Os dois candidatos rodam no servidor local do modelo (D8): o `nomic-embed-text` v1.5, treinado quase só em inglês, e o `bge-m3`, multilíngue. A F16 mede os dois.
**Por quê:** Um modelo de embedding transforma um texto numa lista de números, de modo que textos de sentido parecido ficam com listas parecidas. Ele não conversa nem raciocina, só mede semelhança, e é pequeno e rápido. Isso serve para achar o que se repete num monte de descrições soltas, que é o problema do HD, e não para escolher de uma lista que já existe.
**Consequências:** Se nenhum dos dois agrupar bem as descrições em português, a descoberta volta a ser o modelo de visão sugerindo um nome livre por mídia, com o agrupamento feito na revisão.

### D11 — Re-rotular mídia que o digiKam já conhece
**Status:** 🔍 Em aberto

**Decisão:** Em aberto. Mídia que já está no banco não recebe tag só pelo sidecar (D2). As rotas candidatas:

- Escrever o sidecar e rodar "Reler metadados dos arquivos" no digiKam, só nos itens afetados. Só acrescenta tags e relê também as regiões de rosto, com risco de duplicá-las.
- Escrever no banco com o digiKam fechado e depois rodar "Gravar metadados nos arquivos". Depende do esquema interno do banco.

A F17 testa as duas numa cópia.
**Por quê:** O caminho do item novo (D2) não cobre o acervo antigo, e cada rota que cobre tem um risco próprio.
**Consequências:** Até a F17 fechar, tag nova só chega em mídia nova.
