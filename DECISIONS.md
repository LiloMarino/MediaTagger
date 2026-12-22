# Decisões do MediaTagger

Companion: [ROADMAP.md](ROADMAP.md), o kanban dos itens (`F#`) e o plano dos marcos (`M#`).

Este documento guarda o porquê: as necessidades (`N#`), o que se quer poder fazer, ver ou saber, e as decisões transversais (`D#`), que valem para o projeto inteiro e condicionam itens. Criar ou mudar um `N#`/`D#` aqui é espelhado no Glossário do ROADMAP na mesma mudança.

**Última mudança (2026-12-20):** a D14 põe a classificação em cascata (vetor de imagem de toda a entrada, grupos pela imagem e pelo tempo, um nível sem o modelo de visão e a tag ideal livre), e a D15 reduz a Revisão a uma decisão por grupo, sem ação que leve mídia para a lixeira; a D4, a D5, a D6, a D12 e a D13 foram ajustadas a elas.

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

**Decisão:** As tags que o modelo pode sugerir saem da árvore que já existe no digiKam, menos as de pessoas, as internas do próprio digiKam e as tags-pai que só organizam as filhas: entra a tag que é folha ou que já foi dada direto a alguma mídia. O modelo responde por structured output, com um enum fechado dessas tags mais duas saídas: "nenhuma destas" e "novo", que propõe uma tag filha de um ramo da lista. A tag nova só nasce quando a revisão aprova o nome dela. Além da escolha, o modelo dá a tag ideal, o nome que daria sem lista nenhuma (D14).
**Por quê:** Escolher de uma lista é bem mais fácil para um modelo pequeno do que inventar um nome, e a lista que importa já existe: é a que o acervo usa. Uma tag-pai que nunca recebe mídia direto (`Evento`, que só agrupa `Evento/Natal` e `Evento/Aniversário`) é pasta, não rótulo, e sugeri-la junto com a filha repete a mesma informação. A saída "nenhuma destas" evita forçar uma mídia numa tag errada. A saída "novo" cobre o tipo que o acervo ainda não tem: o modelo propõe o ramo e o nome, a tag aparece na Revisão marcada como sugerida, e só nasce quando alguém a aprova. As pessoas ficam com o reconhecimento facial do digiKam, que faz isso melhor.
**Consequências:** A árvore é lida do banco a cada execução (F2), então uma tag criada no digiKam entra na lista sem configuração. Se a árvore crescer a ponto de pesar no contexto do modelo, a pergunta pode ser dividida por ramo.

### D5 — Eventos: grupos pelo tempo, classificados com o contexto do acervo
**Status:** ✅ Decidida

**Decisão:**

- A entrada inteira vira grupos pelo tempo: um intervalo grande entre duas mídias começa um grupo novo, e uma mídia isolada é um grupo de uma. O intervalo é um valor interno do app, e não há mínimo de mídias por grupo. A D14 divide cada grupo pelo que as mídias mostram e junta pela imagem a mídia baixada, cujo horário não diz do que se trata.
- O grupo é a unidade da classificação. O modelo recebe um mosaico das mídias do grupo, a data e o calendário tirado da Biblioteca (as tags de evento que caíram perto desse dia em outros anos) e devolve uma tag para o grupo inteiro. Por mídia, entra só uma tag de conteúdo, quando a mídia destoa do grupo.
- O evento é nomeado pelo **tipo**, sem ano (`Evento/Natal`, não `Natal 2025`): o ano já está na data da mídia.
- O ramo de eventos é deduzido da Biblioteca (o ramo cujas tags se concentram em poucos dias) e confirmado por quem usa no primeiro uso. O tipo que ainda não existe vira tag nova nesse ramo, pela saída "novo" da D4.

**Por quê:** A data diz quando foi; a tag diz o que foi. Pôr o ano na tag cria uma tag por ano para o mesmo tipo de evento, e "todos os Natais" deixa de ser uma busca só. Num acervo de celular rotulado à mão, quase toda mídia tem uma tag só, e as mídias do mesmo dia costumam dividir a mesma tag: dar a cada grupo pelo tempo a tag mais comum entre as mídias dele acerta a grande maioria, e esse acerto quase não muda com o intervalo, de 15 minutos a 12 horas. Por isso o intervalo dispensa ajuste, e o trabalho do modelo passa a ser acertar a tag do grupo. O mosaico mostra o grupo de uma vez; a data e o calendário resolvem o que a imagem sozinha não resolve (um bolo perto do mesmo dia de outros anos é o aniversário de sempre). Três tags por foto, escolhidas foto a foto, davam rótulos genéricos e repetidos.
**Consequências:** A Avaliação (F4) passa a medir o acerto por grupo, contra o teto do agrupamento (o acerto se o modelo sempre acertasse a tag do grupo), e o peso do calendário no pedido sai dessa medição. Saem da configuração o intervalo, o mínimo de fotos e o ramo de eventos.

### D6 — App local: interface web numa janela própria
**Status:** ✅ Decidida

**Decisão:** O MediaTagger inteiro é um app local: backend FastAPI e frontend React com Vite, Tailwind, shadcn/ui e TanStack Query, mostrado numa janela própria pelo `pywebview`, que usa o WebView2 do Windows. Abrir o MediaTagger sobe o servidor e abre a janela; dali em diante, tudo acontece nas telas: configuração, diagnóstico, avaliação do modelo, inventário da entrada, classificação, revisão, gravação dos sidecars, mudança para a Biblioteca, conferência e histórico. As miniaturas são geradas no inventário, para a grade abrir rápido. O fluxo é rascunho e depois aplicar: o que você aprova na revisão vira um rascunho, e só a gravação escreve os sidecars. No desenvolvimento, o Vite serve o frontend no navegador.
**Por quê:** Revisar centenas de mídias pede uma grade agrupada por evento e por tag, com a sugestão do modelo ao lado e uma decisão por grupo (D15); no digiKam, a mídia teria de entrar na coleção antes de a revisão terminar. Com a revisão numa interface web, os outros passos ganham a mesma tela: o progresso de um lote longo, a prévia do que vai mudar antes da confirmação e o histórico para desfazer, num lugar só e sem comandos para decorar. A janela própria faz o MediaTagger abrir como um programa, e não como uma aba perdida entre as outras.
**Consequências:** O projeto tem um frontend (`frontend/`) com build próprio, que vai dentro do pacote Python e do executável: quem usa não precisa de Node. Pelo código, o comando `mediatagger` abre o app; o executável para Windows (F20) dispensa o Python e o terminal. As regras de operação estão na D7.

### D7 — Operação: segundo plano, prévia e servidor só local
**Status:** ✅ Decidida

**Decisão:**

- Trabalho longo (avaliação, inventário, classificação, gravação, mudança de pasta) roda em segundo plano no servidor, um de cada vez, numa fila: o que é pedido com outro em andamento espera a vez. Um painel presente em todas as telas mostra a fila, o progresso e o tempo restante de cada trabalho, com parar e retomar. Fechar a janela com um trabalho em andamento pede confirmação; confirmado, o trabalho para. Cada resultado vai para o estado assim que sai, então parar e rodar de novo continua de onde parou.
- Toda ação que muda arquivo mostra antes a prévia (quantos arquivos, de onde e para onde) e só roda depois da confirmação. A confirmação leva a prévia que a pessoa viu, e o servidor confere que nada mudou desde ela antes de executar.
- A configuração é um `config.toml` em `%APPDATA%\mediatagger`, editado na tela da etapa que cada ajuste afeta e salvo a cada mudança; o estado (inventário, respostas do modelo, rascunho, diário e miniaturas) fica em `%LOCALAPPDATA%\mediatagger`.
- O servidor escuta só em `127.0.0.1`, confere o cabeçalho `Host` de toda requisição e o `Origin` das que mudam alguma coisa, e não habilita CORS.

**Por quê:** Classificar uma entrada grande leva horas num modelo local: o trabalho precisa sobreviver a uma interrupção, seja o botão de parar, a janela fechada ou o computador desligado. Um de cada vez, porque dois trabalhos disputariam o modelo e os mesmos arquivos; a fila deixa pedir o próximo sem esperar o atual terminar. A prévia é o que deixa aprovar uma mudança em centenas de arquivos sabendo o que vai acontecer. Configuração (que você edita) e estado (que dá para apagar e refazer) moram separados, então limpar o estado não perde a configuração. E qualquer página aberta no navegador consegue mandar requisição para um servidor local: escutar só em `127.0.0.1` fecha o acesso de outra máquina da rede, a checagem do `Host` barra o site que se passa por endereço local (o ataque chamado DNS rebinding), e a do `Origin` barra o site que tenta disparar uma ação em nome de quem está usando.
**Consequências:** Os testes apontam `APPDATA` e `LOCALAPPDATA` para uma pasta temporária e exercitam as rotas pelo cliente de teste do FastAPI, inclusive com `Host` e `Origin` de fora.

### D8 — Modelo de visão: servidor local e modelo à escolha de quem usa
**Status:** ✅ Decidida

**Decisão:** O MediaTagger fala com o modelo pela API compatível com a da OpenAI, que o [LM Studio](https://lmstudio.ai/) (o padrão, em `http://localhost:1234/v1`), o [Ollama](https://ollama.com/) e o `llama-server` do [llama.cpp](https://github.com/ggml-org/llama.cpp) oferecem. O endereço fica na configuração, e o modelo é escolha de quem usa, conforme a máquina: o app usa o modelo que está carregado no servidor, quem usa pode fixar outro, e a avaliação (F4) mostra o acerto e o tempo de cada candidato no próprio acervo. Cada chamada leva um mosaico de mídias do mesmo grupo (D5), reduzido a 1024 px no lado maior (configurável), com a resposta presa a um JSON Schema.
**Por quê:** O modelo que cabe depende da memória de vídeo de cada máquina, e a escolha certa depende também do acervo: um modelo pequeno e rápido pode bastar para um acervo, e outro pode pedir um maior, rodando de madrugada. Só a medição no próprio acervo diz se um modelo serve. Os modelos de visão desse porte reduzem a imagem a um número fixo de pedaços (os tokens visuais), que fica perto de 1024 px no lado maior: mandar a foto inteira só pesa a chamada. Um mosaico por chamada mantém o contexto pequeno, e os três servidores aceitam structured output por JSON Schema, que é o que a D4 precisa. O endereço padrão é local, então as fotos não saem da máquina.
**Consequências:** Trocar de modelo é carregar outro no servidor, e cada avaliação fica guardada com o nome do modelo, para comparar candidatos lado a lado. O Diagnóstico (F1) confere que o modelo escolhido aceita imagem e responde no esquema.

### D9 — Arquivos: mover, nunca editar nem apagar
**Status:** 🔁 Revista (ver D12)

**Decisão:**

- A mídia original nunca é editada nem renomeada.
- A mídia aprovada é movida (não copiada), com o sidecar, para a pasta do ano dela na Biblioteca (`Biblioteca/2024`), pela data da mídia. Rejeitadas e duplicatas vão para pastas próprias, fora da coleção.
- Nenhum arquivo é apagado. Entre discos diferentes, mover é copiar, conferir o hash da cópia e só então remover a origem.
- Toda operação que muda arquivo entra num diário antes de acontecer, e o Histórico desfaz uma execução inteira a partir dele.

**Por quê:** O acervo é pessoal e não tem substituto. Mover no mesmo disco é instantâneo e reversível; copiar dobraria o espaço e deixaria duas versões divergirem; apagar é a única operação sem volta. O diário escrito antes de cada operação deixa uma execução interrompida ser retomada ou desfeita.
**Consequências:** Liberar o espaço das duplicatas é decisão sua, fora do MediaTagger.

### D10 — Embeddings só na descoberta de categorias do HD
**Status:** 🔁 Revista (ver D13)

**Decisão:** O fluxo do celular não usa embeddings: a lista de tags já existe (D4), os eventos se acham pelo tempo (D5) e a tag nova nasce da saída "novo" do grupo (D4). Os embeddings entram no HD, para agrupar as descrições das mídias que caíram em "nenhuma destas" e sugerir tags novas. Em aberto: qual modelo. Os dois candidatos rodam no servidor local do modelo (D8): o `nomic-embed-text` v1.5, treinado quase só em inglês, e o `bge-m3`, multilíngue. A F16 mede os dois.
**Por quê:** Um modelo de embedding transforma um texto numa lista de números, de modo que textos de sentido parecido ficam com listas parecidas. Ele não conversa nem raciocina, só mede semelhança, e é pequeno e rápido. Isso serve para achar o que se repete num monte de descrições soltas, que é o problema do HD, e não para escolher de uma lista que já existe.
**Consequências:** Se nenhum dos dois agrupar bem as descrições em português, a descoberta volta a ser o modelo de visão sugerindo um nome livre por mídia, com o agrupamento feito na revisão.

### D11 — Re-rotular mídia que o digiKam já conhece
**Status:** ✅ Decidida

**Decisão:** Re-rotular mídia que já está no banco do digiKam fica com o digiKam. O MediaTagger só rotula mídia nova, pelo caminho da D2, e a F17, que testaria uma rota para o acervo antigo, foi descartada.
**Por quê:** Mídia que já está no banco não recebe tag só pelo sidecar (D2), e as duas rotas que cobriam o acervo antigo esbarram em regras do projeto: escrever no banco com o digiKam fechado contraria a D2, que só lê o banco, e escrever o sidecar e pedir "Reler metadados dos arquivos" seria o app aplicando tag em mídia antiga, que é edição de tags, e com o digiKam o app só sugere (D16). O digiKam já aplica uma tag a muitas mídias de uma vez, por busca e seleção.
**Consequências:** Tag nova só chega pelo app em mídia nova. A mídia do HD não precisa de rota própria: ela entra no digiKam como mídia nova, pelo fluxo do M2. Uma tag nova que valha para o acervo antigo, como uma categoria descoberta na F16, é aplicada no digiKam por quem usa.

### D12 — Arquivos: mover, e o que sai do fluxo vai para a lixeira do app
**Status:** ✅ Decidida

**Decisão:**

- A mídia original nunca é editada nem renomeada.
- A mídia aprovada é movida (não copiada), com o sidecar, para a pasta do ano dela na Biblioteca (`Biblioteca/2024`), pela data da mídia.
- O que sai do fluxo (a cópia de uma duplicata, a mídia descartada na Limpeza) vai para a lixeira do app, uma pasta própria dentro da pasta de dados dele, em `%LOCALAPPDATA%\mediatagger`. Detectar uma duplicata só marca; tirar a cópia é uma ação de quem usa, com prévia.
- Apagar só acontece ao esvaziar a lixeira, por um botão que mostra antes quantos arquivos e quanto espaço. Até lá, o Histórico desfaz qualquer execução.
- Entre discos diferentes, mover é copiar, conferir o hash da cópia e só então remover a origem.
- Toda operação que muda arquivo entra num diário antes de acontecer, e o Histórico desfaz uma execução inteira a partir dele.

**Por quê:** O acervo é pessoal e não tem substituto. Mover no mesmo disco é instantâneo e reversível; copiar dobraria o espaço e deixaria duas versões divergirem. As pastas de rejeitadas e de duplicatas deixavam com quem usa um segundo acervo para conferir e apagar à mão, fora do app. A lixeira segue o digiKam, que também não apaga direto e manda o que se tira para a lixeira da coleção: o que sai do fluxo fica num lugar só, o desfazer continua valendo, e a única operação sem volta é uma ação explícita, com o tamanho na tela. O diário escrito antes de cada operação deixa uma execução interrompida ser retomada ou desfeita.
**Consequências:** As pastas de rejeitadas e de duplicatas saem da configuração. Esvaziar a lixeira entra no diário, e o Histórico deixa de oferecer o desfazer das execuções cujos arquivos ela apagou. Limpar o banco de estado não esvazia a lixeira.

### D13 — Sugestão por evidências: candidatos com o motivo, raciocínio do modelo e um índice que aprende com a Revisão
**Status:** ✅ Decidida

**Decisão:** A tag de um grupo tem três níveis, e cada um pede uma evidência diferente: o **ramo** (`Evento`, `Conteúdo`) e o **tipo** (`Aniversário`, `Casamento`, `Viagem`) saem quase sempre da imagem; a **instância** (`Aniversário da Ana`, `Viagem/Gramado`) nunca sai da imagem sozinha. Por isso a sugestão passa a ter cinco passos:

1. **Candidatos baratos, sem o modelo de visão:** o calendário (a mesma data em outros anos), as fotos mais parecidas já rotuladas (embedding de imagem, como CLIP ou SigLIP, e os vizinhos mais próximos), o lugar (o GPS perto de fotos rotuladas, e o nome da cidade por geocodificação offline), a origem do arquivo (print, mensagem) e a frequência das tags no acervo. Cada candidato sai com o motivo ("mesma data em 2023 e 2024"; "6 das 10 fotos mais parecidas").
2. **O modelo de visão raciocina sobre os candidatos**, com um protocolo genérico: o que é (ramo e tipo, pelos elementos e pelo texto visível); se esse tipo costuma ter dono ou instância; se algum candidato tem evidência da instância; se não tem, responde o tipo e marca **"falta complemento"**, dizendo o que falta ("de quem é o aniversário") e os palpites; se nada serve, propõe uma **tag nova** com o ramo e um nome no nível do tipo. A resposta traz também as alternativas, a confiança e o motivo de atenção.
3. **A confiança combina** a resposta do modelo com a força das evidências.
4. **A Revisão separa** o que está pronto para "Aprovar o grupo" do que precisa de atenção, e mostra o complemento pedido, os palpites e as alternativas em um clique.
5. **O que a Revisão aprova entra no índice na hora**: o próximo grupo parecido já vê a resposta como vizinha. Só o que alguém aprovou vira referência.

Os embeddings deixam de ser só do HD: no celular, eles dão as fotos parecidas (passo 1); no HD, continuam agrupando as descrições do que caiu em "nenhuma destas" (F16). A D14 põe esses passos em níveis: quando as fotos parecidas concordam, a tag sai delas, sem o modelo de visão.

**Por quê:** A medição da classificação por grupo (F35) mostrou o modelo de visão acertando o ramo em cerca de 70% das fotos e a tag exata em cerca de 15%, e quase todo erro é de instância: ver "uma festa" não diz qual festa. O contexto que resolve a instância já existe no acervo (a data, as fotos parecidas, o lugar), e achá-lo custa milissegundos sem o modelo. O modelo, que é o passo caro e o que raciocina, recebe as evidências prontas. Quando a instância não sai, subir um nível e pedir o complemento é mais útil na Revisão do que um chute errado com cara de certeza.
**Consequências:** O Medir acerto passa a medir por nível (exato, tipo, ramo), a simular o evento inédito (a tag dele sai da lista e do índice, e a resposta certa vira tag nova ou "falta complemento"), a qualidade do nome novo, se a confiança é honesta e quantos grupos se aprovam em um clique. O índice, o calendário e o lugar nunca enxergam o próprio evento da foto testada. Sem acervo (quem acabou de instalar), sem GPS ou sem o modelo de embedding, cada sinal que falta sai, e o fluxo volta ao modelo de visão com a lista de tags. Ficam de fora o ajuste fino do modelo de visão, que não cabe com folga numa placa de 6 GB e que o índice substitui sem treinar nada, e o autotreino com sugestões não revisadas, que faria uma sugestão errada virar verdade. Quais sinais e combinações rendem se mede um de cada vez (F41, F44, F45), e o que não render sai do pedido. Com o raciocínio ligado, o modelo não responde igual duas vezes mesmo com temperatura 0, e a comparação entre duas variantes conta só a diferença maior que a de uma mesma variante repetida (F49). O sinal do lugar ficou fora do pedido: a F48, que o traria, foi descartada porque o acervo medido não tem GPS.

### D14 — Classificação em cascata: do sinal barato ao modelo caro
**Status:** ✅ Decidida

**Decisão:**

- Antes de qualquer pergunta ao modelo de visão, toda mídia elegível da entrada ganha o vetor de imagem, o mesmo do índice da D13, guardado no estado. O vídeo entra pela média dos vetores de alguns quadros.
- A unidade da classificação é o grupo pelo tempo dividido pela imagem: num grupo pelo tempo, as mídias que não se parecem formam grupos separados. A mídia baixada ou capturada (print, mensagem, sem data de câmera) se junta às parecidas de qualquer data, porque o horário dela diz quando chegou, e não do que se trata.
- A classificação roda em níveis, do mais barato ao mais caro, e o grupo que um nível resolve sai dos seguintes:
  - **Nível 0, sem o modelo de visão:** o grupo cujas fotos parecidas do acervo concordam numa tag recebe essa tag direto. O corte da concordância sai da medição no próprio acervo.
  - **Nível 1, o modelo de visão por grupo:** o pedido traz as pistas do acervo, e a resposta traz, além da escolha, a **tag ideal**, o nome que o modelo daria sem lista nenhuma, exista ela ou não. A tag ideal que não existe e se repete em vários grupos vira uma tag sugerida, aprovada uma vez para todos eles.
  - **Nível 2:** o que sobra vai a um modelo maior, num lote de madrugada, ou segue sem tag para quem usa resolver no digiKam.
- A tag nova aprovada vale para os grupos em que nasceu e entra no índice na hora; os grupos ainda pendentes passam de novo pelo nível 0.

**Por quê:** Na amostra da F44 (22 grupos, 117 fotos), as fotos parecidas sozinhas acertaram o ramo de 86% das fotos e a tag exata de 21%; o modelo de visão sozinho, 73% e 14%, a muitos segundos por grupo. O sinal barato ganhou do caro, e onde os vizinhos concordam não há o que o modelo acrescente. O nível 0 se mede por duas contas: a **cobertura**, a fração das mídias que ele resolve sozinho, e a **precisão**, a fração dessas que recebeu a tag certa. Um corte que resolve 40 de 100 mídias e acerta 38 delas tem cobertura de 40% e precisão de 95%: o modelo de visão fica com 60 mídias, e o nível 0 erra 2. Corte mais alto dá menos cobertura e mais precisão; o corte bom é o que deixa a precisão perto da de quem revisa, perto de 100%. O grupo só pelo tempo junta o meme baixado com a foto da câmera do mesmo dia, e no playtest o modelo descreveu bem um mosaico de memes, mas escolheu entre candidatos que não serviam: a lista ancorou a resposta. Pedir primeiro o nome livre separa o que o modelo entendeu da escolha numa lista, e a soma das tags ideais mostra a tag que falta no acervo ("30 grupos pediram `Conteúdo/Memes`") numa decisão só, em vez de trinta.
**Consequências:** O Medir acerto mede o nível 0 por cobertura e precisão em cada corte, com o evento testado fora do índice (D13). A tela Classificação mostra quantas mídias cada nível resolveu e roda cada nível em separado, o barato primeiro. Calcular o vetor de toda a entrada é um passo a mais no começo, no processador. Sem acervo rotulado, o nível 0 não resolve nada e tudo segue para o nível 1.

### D15 — Revisão: uma decisão por grupo, sem ação destrutiva
**Status:** ✅ Decidida

**Decisão:**

- Cada grupo pede uma decisão: aceitar a sugestão, escolher uma das alternativas ou deixar sem tag. "Sem tag" é uma resposta como as outras, e a mídia sem tag segue para a Biblioteca.
- A Revisão só decide tags. O que sai do fluxo saiu antes, na Limpeza e nas Duplicatas, e nenhuma ação da Revisão leva mídia para a lixeira.
- Toda decisão se desfaz na própria tela.
- A edição tag a tag (acrescentar e tirar tags em várias mídias) fica com o digiKam.
- A tela é uma grade, como a da Limpeza e a das Duplicatas, com abas pela situação (sugerido pelo nível 0, pelo modelo, precisa de atenção, tag sugerida, decidido) e visões por grupo de imagem, por data e por tag.
- As pistas do acervo (candidatos e motivos) aparecem separadas da resposta do modelo, e a tag que ainda não existe leva a marca de sugerida.

**Por quê:** No playtest de 19/12, a Revisão tinha ações de sobra: "Rejeitar" levava a mídia para a lixeira depois de a Limpeza já ter decidido o que sai; "Voltar para a revisar" desfazia sem dizer isso; acrescentar, tirar e trocar tags pediam selecionar mídia a mídia; e os grupos em acordeão pediam abrir um por um. O objetivo é resolver os casos óbvios em poucos cliques e deixar o resto sem tag para o digiKam, que já tem a edição completa de tags. Uma decisão por grupo é o que cabe numa revisão de milhares de mídias.
**Consequências:** Saem da Revisão a ação de rejeitar, o estado de rejeitada e as ações de acrescentar e de tirar tag. A grade reaproveita os componentes da Limpeza e das Duplicatas.

### D16 — Papel do app: com o digiKam, só sugere; sem o digiKam, cuida das tags inteiras
**Status:** ✅ Decidida

**Decisão:** O MediaTagger tem dois papéis, um por pipeline:

- **Com o digiKam:** o app é um sugestor de tags e não substitui o digiKam. Ele sugere, quem usa revisa, e as tags chegam ao digiKam pelo sidecar (D2). Criar, editar, renomear e organizar tags continua no digiKam, que segue dono da árvore e do banco.
- **Sem o digiKam (F21):** a pessoa não tem o digiKam para isso, então o app faz o processo de tags inteiro: criar e editar tags, além de sugerir, e organizar as fotos de outra forma, por pastas, por exemplo.

**Por quê:** Quem usa o digiKam já tem nele a edição completa de tags, e o app repetir isso seria trabalhar com as tags em dois lugares. A tarefa que o digiKam não faz é sugerir. Quem não usa o digiKam não tem onde fazer o resto, e sem o app a mídia ficaria só com a sugestão, sem como corrigir ou organizar.
**Consequências:** No pipeline com o digiKam, nenhuma etapa nova cria tela de edição de tags nem escreve no banco do digiKam, o que reforça a D2 e a D15 e fecha a D11: re-rotular o acervo antigo fica com o digiKam. No modo sem digiKam, a F21 traz a gestão das tags e a organização das pastas para dentro do app.
