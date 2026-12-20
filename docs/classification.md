# Como a Classificação escolhe as tags

A Classificação junta as mídias da entrada em grupos pelo horário. Para cada grupo, levanta pistas no acervo sem usar o modelo de visão, mostra ao modelo um mosaico do grupo com essas pistas e a lista de tags, e grava a resposta como sugestão para a Revisão. O porquê de cada escolha está na D4, na D5 e na D13 do `DECISIONS.md`.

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

## O fluxo de um lote

```mermaid
flowchart TD
    subgraph prep["1 · Preparar o lote"]
        A["Mídias elegíveis da entrada<br/>fotos e vídeos, fora das duplicatas<br/>e do descarte pendente da Limpeza"]:::data
        T["Árvore de tags do digiKam"]:::data
        A --> G["Grupos pelo horário<br/>mais de 3 h entre duas mídias abre outro grupo<br/>mídia sem data é um grupo de uma"]:::local
        T --> L["Lista fechada de tags<br/>folhas e tags já dadas a alguma mídia<br/>sem pessoas e sem as internas"]:::local
        T --> R["Ramos para tag nova<br/>as tags que têm filhas, como Evento"]:::local
        G --> Q{"O grupo já tem resposta<br/>e as mídias dele não mudaram?"}:::rule
        Q -- sim --> KEEP["Continua com a resposta guardada"]:::result
        Q -- não --> FILA["Fila do lote, do grupo mais antigo ao mais novo"]:::data
    end

    subgraph pistas["2 · Pistas do acervo, sem o modelo de visão"]
        FILA --> EMB["CLIP no próprio app, pela CPU<br/>até 9 mídias do grupo viram vetor"]:::local
        EMB --> KNN["As 10 fotos rotuladas mais parecidas<br/>da Biblioteca e das aprovadas na Revisão<br/>votam com a tag delas"]:::local
        FILA --> CAL["Calendário<br/>tags de evento perto desta data em outros anos"]:::local
        FILA --> ORI["Origem dos arquivos<br/>câmera, captura de tela ou mensagem"]:::local
        KNN --> CAND["Candidatos, cada um com o motivo<br/>as 3 tags mais votadas e as do calendário,<br/>com quantas mídias têm a tag no acervo"]:::local
        CAL --> CAND
    end

    subgraph pergunta["3 · A pergunta ao modelo de visão"]
        FILA --> MOS["Mosaico numerado<br/>até 9 mídias por imagem, em grade 3 por 3<br/>vídeo sozinho no grupo: 6 quadros dele"]:::local
        MOS --> PED["O pedido: o mosaico, as datas, o protocolo da resposta,<br/>os candidatos, a origem, a lista de tags e os ramos"]:::llm
        CAND --> PED
        ORI --> PED
        L --> PED
        R --> PED
        PED --> LLM[["Modelo local, pela API compatível com a da OpenAI<br/>temperatura 0, resposta presa a um JSON Schema"]]:::llm
        LLM --> VAL{"A resposta segue o esquema?"}:::rule
        VAL -- não --> FAIL["Falha<br/>o grupo volta para a fila no próximo lote"]:::fail
        VAL -- sim --> MORE{"Sobrou mídia do grupo<br/>fora dos mosaicos?"}:::rule
        MORE -- "sim: o próximo mosaico" --> MOS
        MORE -- não --> VOTE["Voto entre os mosaicos do grupo<br/>vence o tipo e a tag que mais se repetem"]:::rule
    end

    subgraph saida["4 · O que vira sugestão"]
        VOTE --> KIND{"O tipo da resposta"}:::rule
        KIND -- "existing" --> S1["Uma tag da lista para o grupo inteiro"]:::result
        KIND -- "needs_complement" --> S2["O tipo certo sem a instância<br/>o que falta e até 3 palpites de nome"]:::result
        KIND -- "new" --> S3["Tag nova: um ramo da lista e um nome<br/>ela nasce só quando a Revisão aprova"]:::result
        KIND -- "nenhuma destas" --> S4["Sem tag sugerida"]:::result
        VOTE --> OUT["Mídia que destoa do grupo<br/>ganha uma tag de conteúdo só dela"]:::result
        S1 & S2 & S3 & S4 & OUT --> ATT{"Precisa de atenção?<br/>confiança baixa, falta complemento, tag nova<br/>ou 60% do voto das parecidas aponta outra tag"}:::rule
        ATT --> REV["Revisão<br/>aba A revisar ou Precisa de atenção"]:::result
    end

    classDef data fill:#e2e8f0,stroke:#475569,color:#0f172a
    classDef local fill:#bbf7d0,stroke:#15803d,color:#052e16
    classDef llm fill:#e9d5ff,stroke:#7e22ce,color:#3b0764
    classDef rule fill:#fde68a,stroke:#b45309,color:#451a03
    classDef result fill:#bfdbfe,stroke:#1d4ed8,color:#172554
    classDef fail fill:#fecaca,stroke:#b91c1c,color:#450a0a
```

## O que o modelo recebe

Uma mensagem só, com uma imagem e um texto. Não há mensagem de sistema nem exemplos de fotos rotuladas.

- **A imagem** é o mosaico: as mídias do grupo em ordem de tempo, cada uma com o número no canto, num JPEG com o lado maior da configuração (`max_side`). Um grupo de 20 mídias vira 3 mosaicos de 7, e cada mosaico é uma chamada.
- **O texto** diz que o mosaico é de um grupo e que as mídias de um grupo costumam ter a mesma tag, dá as datas (`Foram tiradas em 24/12/2024, das 19:00 às 23:30`) e explica o protocolo da resposta. Depois vêm a origem dos arquivos, os candidatos com o motivo ("6 de 10 fotos parecidas têm esta tag; perto desta data em 2022 e 2023") marcados como pistas, a lista inteira de tags e os ramos onde cabe uma tag nova.
- **O esquema** prende a resposta: a tag só pode ser uma da lista ou "nenhuma destas", o ramo da tag nova só pode ser um da lista, e o número de uma mídia que destoa só pode ser um dos números do mosaico.

O raciocínio (thinking) é uma opção do modelo carregado no servidor, não do app. Com ele ligado, cada chamada demora mais.

## O que o modelo devolve

| Campo | O que é |
|---|---|
| `kind` | `existing` (uma tag da lista serve), `needs_complement` (o tipo serve, mas falta de quem ou de onde) ou `new` (nenhuma serve e o grupo merece uma tag nova) |
| `tag` | A tag da lista, ou "nenhuma destas" |
| `new_tag` | O ramo e o nome da tag nova, em `new` (`Evento` + `Formatura`) |
| `missing`, `guesses` | O que falta para fechar a instância e até 3 palpites de nome |
| `alternatives` | Até 3 outras tags da lista que também serviriam |
| `confidence` | `high`, `medium` ou `low` |
| `attention` | O que quem revisa deve olhar, nas palavras do modelo |
| `outliers` | As mídias que destoam do grupo, cada uma com o número e uma tag da lista |
| `description` | Uma frase sobre o grupo |

## Quantas tags cada mídia recebe

Cada mídia recebe a tag do grupo e, se destoa dele, mais uma tag de conteúdo. Na Revisão, "Acrescentar tag" dá mais tags às mídias escolhidas.

## Na Revisão

| Ação | Sobre o quê | O que faz |
|---|---|---|
| Aprovar o grupo | O grupo inteiro | Aprova as mídias a revisar e as editadas, com as tags de agora |
| Trocar a tag do grupo por | O grupo inteiro | Troca a tag do grupo por uma das alternativas do modelo |
| Aprovar | As mídias escolhidas | Aprova com as tags de agora |
| Rejeitar | As mídias escolhidas | No Aplicar, a mídia vai para a Lixeira do app, de onde dá para restaurar |
| Voltar para a revisar | As mídias escolhidas | Desfaz a aprovação, a rejeição ou a edição |
| Trocar tags, Acrescentar tag, Tirar tag | As mídias escolhidas | Muda as tags só delas, com desfazer pelo aviso |

O que a Revisão aprova entra na hora no índice das fotos parecidas: o próximo grupo parecido já vê essa mídia entre as vizinhas.
