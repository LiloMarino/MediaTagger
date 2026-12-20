# Como a Classificação escolhe as tags

A Classificação calcula o vetor de imagem de toda a entrada, junta as mídias em grupos pela imagem e pelo tempo e resolve cada grupo numa cascata: primeiro o que sai barato, sem o modelo de visão, e só o que sobra sobe para o modelo e, depois, para um modelo maior. O que nenhum nível resolve chega à Revisão para ficar sem tag. O porquê de cada escolha está na D4, na D5, na D13, na D14 e na D15 do `DECISIONS.md`.

## Legenda

```mermaid
flowchart LR
    l1["Dado de entrada"]:::data
    l2["Processamento local, sem o modelo de visão"]:::local
    l3["Modelo de visão"]:::llm
    l4{"Regra ou decisão"}:::rule
    l5["Resultado gravado"]:::result
    l6["Falha"]:::fail

    classDef data fill:#e2e8f0,stroke:#475569,color:#0f172a
    classDef local fill:#bbf7d0,stroke:#15803d,color:#052e16
    classDef llm fill:#e9d5ff,stroke:#7e22ce,color:#3b0764
    classDef rule fill:#fde68a,stroke:#b45309,color:#451a03
    classDef result fill:#bfdbfe,stroke:#1d4ed8,color:#172554
    classDef fail fill:#fecaca,stroke:#b91c1c,color:#450a0a
```

## A cascata

```mermaid
flowchart TD
    subgraph prep["1 · Vetores e grupos"]
        A["Mídias elegíveis da entrada<br/>fotos e vídeos, fora das duplicatas<br/>e do descarte pendente da Limpeza"]:::data
        T["Árvore de tags do digiKam"]:::data
        A --> V["Vetor de imagem de cada mídia<br/>CLIP no próprio app, pela CPU<br/>vídeo: a média de 3 quadros<br/>gravado e reaproveitado no próximo lote"]:::local
        V --> GT["Grupos pelo horário<br/>mais de 3 h entre duas mídias abre outro grupo"]:::local
        GT --> GI["Dentro de cada grupo pelo horário,<br/>as mídias que não se parecem se separam<br/>pela distância entre os vetores"]:::local
        V --> GD["Mídia baixada ou capturada e mídia sem data<br/>se juntam às parecidas de qualquer data"]:::local
        GI --> Q{"O grupo já tem resposta<br/>e as mídias dele não mudaram?"}:::rule
        GD --> Q
        Q -- sim --> KEEP["Continua com a resposta guardada"]:::result
        Q -- não --> FILA["Fila do lote, do grupo mais antigo ao mais novo"]:::data
    end

    subgraph n0["2 · Nível 0: as fotos parecidas, sem o modelo"]
        FILA --> KNN["Cada vetor do grupo consulta o índice<br/>as 10 fotos rotuladas mais parecidas<br/>da Biblioteca e das aprovadas na Revisão<br/>votam com a tag delas"]:::local
        KNN --> R0{"A tag mais votada tem ao menos o corte<br/>e passa da segunda por 0,2?"}:::rule
        R0 -- sim --> S0["Tag do grupo, nível 0<br/>selo Fotos parecidas na Revisão"]:::result
        R0 -- não --> WAIT["Espera o modelo"]:::data
    end

    subgraph n1["3 · Nível 1: o modelo de visão"]
        WAIT --> CAND["Pistas do acervo<br/>as tags mais votadas pelas parecidas,<br/>as do calendário e a origem dos arquivos"]:::local
        WAIT --> MOS["Mosaico numerado<br/>até 9 mídias por imagem, em grade 3 por 3<br/>vídeo sozinho no grupo: 6 quadros dele"]:::local
        CAND --> PED["O pedido: o mosaico, as datas, as pistas,<br/>a lista de tags e os ramos"]:::llm
        MOS --> PED
        T --> PED
        PED --> LLM[["Modelo local, pela API compatível com a da OpenAI<br/>descreve, dá a tag ideal e só então escolhe"]]:::llm
        LLM --> VAL{"A resposta segue o esquema?"}:::rule
        VAL -- não --> FAIL["Falha<br/>o grupo volta para a fila no próximo lote"]:::fail
        VAL -- sim --> VOTE["Voto entre os mosaicos do grupo<br/>vencem o tipo, a tag e a tag ideal<br/>que mais se repetem"]:::rule
        VOTE --> S1["Tag do grupo, nível 1"]:::result
    end

    subgraph n2["4 · Nível 2: o modelo maior"]
        S1 --> HARD{"Confiança baixa ou nenhuma tag da lista serve,<br/>e o grupo ainda sem decisão?"}:::rule
        HARD -- sim --> BIG[["Modelo maior, quando configurado e pedido<br/>o mesmo pedido do nível 1"]]:::llm
        BIG --> S2["Tag do grupo, nível 2<br/>selo Modelo maior na Revisão"]:::result
        BIG -- falha, ou decidido no meio --> STAY["Continua com a resposta do nível 1"]:::result
    end

    subgraph rev["5 · Revisão"]
        S0 & S2 & STAY --> DEC{"Uma decisão por grupo"}:::rule
        HARD -- não --> DEC
        DEC --> OK["Aceitar a sugestão<br/>ou uma alternativa"]:::result
        DEC --> NONE["Deixar sem tag"]:::result
        OK --> IDX["A mídia aprovada entra no índice<br/>das fotos parecidas"]:::local
        IDX --> NEW{"A tag aprovada é nova?"}:::rule
        NEW -- sim --> KNN
    end

    classDef data fill:#e2e8f0,stroke:#475569,color:#0f172a
    classDef local fill:#bbf7d0,stroke:#15803d,color:#052e16
    classDef llm fill:#e9d5ff,stroke:#7e22ce,color:#3b0764
    classDef rule fill:#fde68a,stroke:#b45309,color:#451a03
    classDef result fill:#bfdbfe,stroke:#1d4ed8,color:#172554
    classDef fail fill:#fecaca,stroke:#b91c1c,color:#450a0a
```

### Os grupos

O grupo nasce do horário e se ajusta pela imagem. Duas mídias com mais de 3 horas entre elas caem em grupos diferentes. Dentro de um grupo pelo horário, as mídias que não se parecem se separam: a distância entre dois vetores vai de 0 (a mesma imagem) a 2 (opostas), e o corte padrão é 0,25. A mídia baixada ou capturada (um print, uma foto de mensagem, uma foto sem dados de câmera) e a sem data saem do grupo pelo horário e se juntam às parecidas de qualquer data. Sem vetor, a baixada fica no grupo pelo horário e a sem data vira um grupo de uma. Com as fotos parecidas desligadas na Configuração, os grupos são só pelo horário.

### Os níveis

| Nível | Quem resolve | Quando o grupo para nele |
|---|---|---|
| 0 | O voto das fotos parecidas, sem o modelo | A tag mais votada tem uma fração dos votos de ao menos o corte e passa da segunda por ao menos 0,2. Exemplo: com o corte em 0,8, um grupo em que 85 de 100 votos dão `Evento/Natal` e 10 dão `Viagem/Praia` para no nível 0 |
| 1 | O modelo de visão | O modelo respondeu com confiança média ou alta e escolheu uma tag, um complemento ou uma tag nova |
| 2 | O modelo maior, configurado à parte | O nível 1 respondeu com confiança baixa ou com "nenhuma destas", e nenhuma mídia do grupo tem decisão na Revisão. A resposta do nível 2 substitui a do nível 1; se o modelo maior falha, ou se o grupo ganha uma decisão enquanto ele responde, fica a do nível 1 |

O corte do nível 0 é automático. O Medir acerto mede, para cada corte de 0,5 a 0,95, a cobertura (a fração das mídias que o nível 0 resolve) e a precisão (a fração dessas que recebe a tag certa). Vale o menor corte que dá precisão de 95% ou mais, com ao menos 30 mídias resolvidas. Sem uma rodada que sirva, o corte é 0,8.

"Classificar sem o modelo" roda só os vetores e o nível 0, sem o servidor do modelo. "Pedir ao modelo" roda o nível 0 e o modelo nos grupos que sobraram. "Pedir ao modelo maior" roda o nível 2, com o mesmo limite de quantidade e de horário. O botão só aparece com um modelo maior na Configuração (`classification.heavy_model`, no mesmo servidor do modelo principal, com o tempo limite `classification.heavy_timeout_seconds`).

## O que o modelo recebe

Uma mensagem só, com uma imagem e um texto. Não há mensagem de sistema nem exemplos de fotos rotuladas.

- **A imagem** é o mosaico: as mídias do grupo em ordem de tempo, cada uma com o número no canto, num JPEG com o lado maior da configuração (`max_side`). Um grupo de 20 mídias vira 3 mosaicos de 7, e cada mosaico é uma chamada.
- **O texto** diz que o mosaico é de um grupo e que as mídias de um grupo costumam ter a mesma tag. Dá as datas (`Foram tiradas em 24/12/2024, das 19:00 às 23:30`) e pede, nesta ordem:
  1. uma descrição do que o modelo vê;
  2. a tag ideal, o caminho `Ramo/Nome` que ele daria sem lista nenhuma, exista ou não;
  3. só então a escolha.

  Depois vêm a origem dos arquivos, as pistas do acervo com o motivo ("6 de 10 fotos parecidas têm esta tag; perto desta data em 2022 e 2023"), a lista inteira de tags e os ramos onde cabe uma tag nova. As pistas são apresentadas como pistas, não como as opções.
- **O esquema** prende a resposta. A tag só pode ser uma da lista ou "nenhuma destas", e o número de uma mídia que destoa só pode ser um dos números do mosaico.

O raciocínio (thinking) é uma opção do modelo carregado no servidor, não do app. Com ele ligado, cada chamada demora mais. O modelo maior recebe o mesmo pedido, com o tempo limite próprio dele.

## O que o modelo devolve

| Campo | O que é |
|---|---|
| `description` | Uma frase sobre o grupo |
| `ideal_tag` | O caminho que o modelo daria sem lista (`Evento/Formatura`). Quando coincide com uma tag da árvore, ganha o caminho real dela |
| `kind` | `existing` (uma tag da lista serve), `needs_complement` (o tipo serve, mas falta de quem ou de onde) ou `new` (nenhuma serve, e a tag ideal vira a tag nova, repartida em ramo e nome) |
| `tag` | A tag da lista, ou "nenhuma destas" |
| `missing`, `guesses` | O que falta para fechar a instância e até 3 palpites de nome |
| `alternatives` | Até 3 outras tags da lista que também serviriam. A tag ideal que está na lista vai à frente |
| `confidence` | `high`, `medium` ou `low` |
| `attention` | O que quem revisa deve olhar, nas palavras do modelo |
| `outliers` | As mídias que destoam do grupo, cada uma com o número e uma tag da lista |

## Quantas tags cada mídia recebe

Cada mídia recebe a tag do grupo. Se destoa dele, recebe também uma tag de conteúdo só dela. Uma tag nova aprovada na Revisão pode se somar às sugestões dos grupos ainda não revisados em que as fotos parecidas passam a escolhê-la ("Fotos parecidas, depois de `Evento/Formatura`").

## Na Revisão

A Revisão é uma grade de grupos, com uma decisão por grupo. Nenhuma decisão manda mídia para a Lixeira: o que sai do fluxo saiu antes, na Limpeza.

| Decisão | Sobre o quê | O que faz |
|---|---|---|
| Aceitar | O grupo, ou os grupos escolhidos | Aprova as mídias a revisar e as editadas com a sugestão. A tag nova pede o nome, e o complemento pede o que falta |
| Alternativa | O grupo | Aprova o grupo com uma das alternativas do modelo no lugar da tag dele |
| Sem tag | O grupo, ou os grupos escolhidos | Aprova o grupo sem tag, para o digiKam completar depois |
| Deixar sem tag | Os grupos que o modelo de visão ou o maior respondeu com confiança baixa ou "nenhuma destas", sem decisão | A mesma decisão "Sem tag", de uma vez, com "Desfazer" no aviso |
| Desfazer | A última decisão | As mídias do grupo voltam a "a revisar" |
| Voltar para a revisar | As mídias escolhidas no grupo aberto | Desfaz a aprovação ou a edição |
| Trocar tags | As mídias escolhidas no grupo aberto | Troca as tags só delas, com desfazer pelo aviso |

As tags que o digiKam ainda não tem levam a marca de sugerida. A tag ideal pedida por 2 ou mais grupos entra na lista "Tags sugeridas", onde dá para criar, renomear ou recusar. A decisão vale para todos os grupos que a pediram.

O que a Revisão aprova entra na hora no índice das fotos parecidas, e o próximo grupo parecido já vê essa mídia entre as vizinhas. A tag nova aprovada roda o nível 0 de novo nos grupos ainda não revisados. Desfazer a aprovação tira a tag dos grupos em que ela deixou de liderar o voto.
