# Da mídia sem organização à Biblioteca

O MediaTagger cuida da etapa das tags: separa as duplicatas, sugere as tags, passa pela sua revisão, grava os sidecars e leva a mídia para a pasta do ano na Biblioteca. O digiKam cuida do resto: no primeiro scan ele importa as tags do sidecar, e daí em diante reconhece os rostos, busca e gerencia o acervo.

Na primeira vez, a Configuração recebe a pasta de entrada, a Biblioteca, o banco do digiKam, o servidor do modelo, e o Diagnóstico confere cada um.

## O caminho de sempre

```mermaid
flowchart LR
    origem["Celular ou HD"] --> entrada["Pasta de entrada"]
    entrada --> inv["Entrada<br/>inventário e duplicatas"]
    inv --> cls["Classificação<br/>tags sugeridas e eventos"]
    cls --> rev["Revisão<br/>aprovar"]
    rev --> apl["Aplicar<br/>sidecars e pasta do ano"]
    apl --> dk["digiKam<br/>procurar itens novos"]
    dk --> conf["Conferir"]
```

| Tela | O que acontece |
|---|---|
| Entrada | Lista o que chegou na pasta de entrada, com a data de cada mídia, e marca as duplicatas: as que já estão na Biblioteca e as repetidas dentro da própria entrada. |
| Duplicatas | Mostra os pares, com a prévia, e move as duplicatas marcadas para a Lixeira do app. |
| Classificação | Calcula o vetor de imagem de toda a entrada, junta as mídias em grupos pela imagem e pelo tempo e resolve cada grupo em cascata: as fotos parecidas do acervo, sem o modelo; o modelo de visão, que dá também a tag ideal; e um modelo maior para o que sobra. Roda em lotes, e um lote pode parar num número de mídias ou num horário. O passo a passo está em [classification.md](classification.md). |
| Revisão | Você vê os grupos numa grade, com abas pela situação, e toma uma decisão por grupo: aceitar a sugestão, escolher uma alternativa ou deixar sem tag. |
| Aplicar | A prévia mostra o que vai mudar. Na confirmação, cada foto aprovada ganha as tags no sidecar, ainda na entrada, e só depois vai para `Biblioteca/<ano>`, com o sidecar chegando antes dela. |
| Conferir | Depois de o digiKam procurar itens novos, confere se cada mídia levada está lá com as tags do sidecar e lista as que faltam. |
| Histórico | Mostra o relatório de cada execução e desfaz uma execução inteira. |

## Situação 1: mídia sem organização nenhuma

Fotos num celular ou num HD antigo, sem tag e sem pasta por ano. O celular manda para a pasta de entrada pelo Syncthing; o HD é só copiado para ela. Dali em diante o caminho é o de sempre.

```mermaid
flowchart LR
    cel["Celular"] -- Syncthing --> entrada["Pasta de entrada"]
    hd["HD antigo"] -- cópia --> entrada
    entrada --> fluxo["Entrada → Classificação → Revisão → Aplicar → Conferir"]
    fluxo --> bib["Biblioteca/2024"]
```

## Situação 2: já existe uma Biblioteca e chega mídia misturada

É o que acontece na primeira sincronização de um celular que já foi importado antes: o celular manda tudo o que tem, e parte já está catalogada. A Entrada compara cada mídia com a Biblioteca, e só a mídia nova segue.

```mermaid
flowchart LR
    entrada["Pasta de entrada"] --> inv["Entrada"]
    inv --> q{"Já está na<br/>Biblioteca?"}
    q -- sim --> dup["Duplicatas<br/>Lixeira"]
    q -- não --> fluxo["Classificação → Revisão → Aplicar → Conferir"]
    fluxo --> bib["Biblioteca/2024"]
```

A comparação olha os pixels, não o arquivo: a mesma foto com metadados diferentes (uma estrela dada em outro programa, por exemplo) conta como duplicata.

## Situação 3: só chega mídia nova

O caso comum depois da primeira vez: o mesmo caminho, e a Entrada não acha duplicatas.

```mermaid
flowchart LR
    cel["Celular"] -- Syncthing --> entrada["Pasta de entrada"]
    entrada --> fluxo["Entrada → Classificação → Revisão → Aplicar → Conferir"]
    fluxo --> bib["Biblioteca/2024"]
```

## A entrada limpa com o Syncthing

- No PC, a pasta de entrada é "Receber somente", com a opção "Ignore Delete" ligada: apagar fotos no celular para liberar espaço não apaga a cópia que já chegou no PC.
- Levar a mídia para fora da entrada conta, para o Syncthing, como mudança local numa pasta "Receber somente". Ele mostra o botão "Reverter mudanças locais", que baixa de novo tudo o que ainda está no celular. A entrada fica limpa enquanto esse botão não é usado.
- As pastas internas do Syncthing (`.stfolder`, `.stversions`) e as pastas ocultas ficam fora do inventário.

## No digiKam, depois de Aplicar

1. **Procurar itens novos.** O digiKam lê as tags do sidecar só no primeiro scan de cada mídia, e é por isso que o sidecar chega antes da mídia.
2. **Conferir**, na tela Aplicar do MediaTagger: a lista do que ainda não apareceu ou apareceu sem alguma tag.
3. **Rostos.** Na tela de pessoas do digiKam, detectar e reconhecer os rostos das fotos novas. As pessoas ficam com o digiKam, e o modelo do MediaTagger não sugere tags de pessoa.

## Onde cada mídia termina

| Mídia | Destino |
|---|---|
| Aprovada | `Biblioteca/<ano>`, pela data da foto, com o sidecar ao lado |
| Aprovada sem tag | `Biblioteca/<ano>`, sem sidecar novo; um sidecar que ela já tinha vai junto |
| Duplicata | A Lixeira do app, com as subpastas da entrada |
| Nome que já existe na Biblioteca, com a mesma foto | A Lixeira do app |
| Nome que já existe na Biblioteca, com outro conteúdo | Fica na entrada, e a prévia e o relatório do Histórico a mostram |
| Ainda não revisada | Fica na entrada |

Nenhum arquivo é apagado, e o Histórico desfaz cada execução inteira.
