# MediaTagger

App local para Windows que rotula foto e vídeo com um modelo de visão rodando **na própria máquina** e leva a mídia, já com as tags, para um acervo do [digiKam](https://www.digikam.org/). O modelo sugere e você aprova na tela: nenhum arquivo muda antes disso.

O modelo roda num servidor local, como o [LM Studio](https://lmstudio.ai/) ou o [Ollama](https://ollama.com/), então nenhuma foto sai do computador. As tags vão para sidecars XMP, que o digiKam lê, e a mídia original nunca é editada. O porquê de cada escolha está em [`DECISIONS.md`](DECISIONS.md); o que falta fazer, em [`ROADMAP.md`](ROADMAP.md).

> **Estado hoje:** o caminho inteiro, da pasta de entrada à Biblioteca, roda nas telas do app. O guia de uso, com cada situação num diagrama, está em [`docs/flow.md`](docs/flow.md).

## Para quem é

Para quem organiza as fotos no digiKam com uma árvore de tags e quer que a mídia nova chegue rotulada do mesmo jeito. O MediaTagger parte de um acervo que já tem tags: a árvore é a lista de onde o modelo escolhe, e as fotos já rotuladas medem o quanto ele acerta antes de você confiar nele.

O projeto é pensado para o fluxo com o digiKam: celular → MediaTagger → digiKam. O MediaTagger assume só a etapa das tags; o reconhecimento de rostos, as buscas e o resto da gestão do acervo continuam no digiKam. Um fluxo alternativo, para quem não usa o digiKam, está planejado (F21): a mídia vai para as pastas por ano com as tags no sidecar XMP.

## Como funciona

```mermaid
flowchart LR
    cel["Celular"] -->|sincroniza| ent["Pasta de entrada"]
    hd["HD antigo"] -.->|mais tarde| inv
    ent --> inv["Entrada<br/>data, hash, miniatura, duplicatas"]
    inv --> cls["Classificação<br/>tags e eventos, no modelo local"]
    cls --> rev["Revisão<br/>você aprova na grade"]
    rev --> apl["Aplicar<br/>grava o sidecar XMP e move"]
    apl --> bib[("Biblioteca, uma pasta por ano")]
    apl -->|duplicatas| out["Lixeira do app, fora da coleção"]
    bib --> dk["digiKam importa as tags<br/>e cuida dos rostos e do acervo"]
    dk --> ver["Conferir"]
```

Tudo acontece nas telas do app:

1. **Entrada** registra a mídia da pasta de entrada: data, hash, miniatura e duplicatas, inclusive as que já estão na Biblioteca.
2. **Classificação** pergunta ao modelo, mídia por mídia, quais tags da árvore do digiKam se aplicam, sempre com a saída "nenhuma destas", e depois agrupa as fotos em eventos pelo horário. O lote roda em segundo plano, aceita um horário para parar e retoma de onde parou.
3. **Revisão** mostra uma grade por evento e por tag, para aceitar a sugestão do modelo, trocar pela alternativa ou deixar sem tag, uma decisão por grupo.
4. **Aplicar** mostra a prévia do que vai mudar e, com a sua confirmação, grava o sidecar XMP de cada mídia aprovada, ainda na pasta de entrada, e depois move o sidecar e a mídia para a Biblioteca, na pasta do ano. Quando o digiKam acha a mídia, importa as tags do sidecar.
5. **Conferir** olha no banco do digiKam se cada mídia chegou com as tags.

O passo a passo, com as três situações (mídia sem organização, mídia misturada com o que já está na Biblioteca e só mídia nova), está em [`docs/flow.md`](docs/flow.md).

Fora do fluxo, a **Avaliação** mede o modelo nas fotos que já têm tag, o **Histórico** desfaz uma execução inteira, e a **Configuração** e o **Diagnóstico** cuidam da primeira vez.

## A integração com o digiKam

O digiKam trata de jeitos diferentes a mídia que ele nunca viu e a que ele já conhece, e é isso que decide como o MediaTagger escreve:

- **Mídia nova:** no primeiro scan, o digiKam lê o sidecar inteiro, tags inclusive. O MediaTagger entra por aqui: o sidecar é escrito antes de a mídia chegar na coleção, então não há conflito.
- **Mídia já catalogada:** mudar o sidecar por fora não basta. O scan comum não relê as tags, e na próxima vez que o digiKam grava aquele sidecar, ele reescreve as tags a partir do banco: a tag escrita por fora se perde. Re-rotular o acervo antigo é uma questão em aberto (D11).
- **O banco** (`digikam4.db`) é só lido, por um snapshot: a árvore de tags, as duplicatas e a conferência saem dele.

Esse comportamento foi lido no código-fonte do digiKam. Um teste numa cópia do acervo (F12) o confirma antes de o MediaTagger gravar na Biblioteca de verdade.

O digiKam precisa estar configurado para ler os sidecars no formato `nome.ext.xmp`, e o Diagnóstico confere isso. O formato exato do sidecar está na D3, em [`DECISIONS.md`](DECISIONS.md).

## Regras

- A mídia original nunca é editada nem renomeada.
- Nenhum arquivo é apagado até você esvaziar a lixeira do app: as duplicatas e as mídias descartadas vão para ela, e dá para restaurar.
- Toda ação que muda arquivo mostra a prévia e só roda com a sua confirmação.
- Toda mudança entra num diário antes de acontecer, e o Histórico desfaz uma execução inteira.
- O modelo só escolhe de uma lista fechada: a árvore de tags do digiKam, menos as pessoas, que ficam com o reconhecimento facial dele. Tag nova só nasce depois que você aprova.
- O sidecar chega ao destino antes da mídia: se o digiKam escanear no meio da mudança, a mídia nunca aparece sem tag.
- O app atende só a própria máquina (`127.0.0.1`), e a mídia não sai dela.

## Requisitos

| Peça | Para quê |
|---|---|
| Windows 10 ou 11 | o app abre numa janela com o WebView2, que já vem no sistema |
| [uv](https://docs.astral.sh/uv/), que traz o Python 3.13 | rodar pelo código; o executável dispensa o Python |
| [digiKam](https://www.digikam.org/) com uma árvore de tags em uso | o acervo, configurado para ler os sidecars XMP e, de preferência, gravar só neles |
| Um servidor local de modelos com a API compatível com a da OpenAI: [LM Studio](https://lmstudio.ai/), [Ollama](https://ollama.com/) ou o `llama-server` do [llama.cpp](https://github.com/ggml-org/llama.cpp) | as sugestões de tag, com um modelo de visão carregado |
| [ExifTool](https://exiftool.org/) | escrever os sidecars. Já vem no executável; quem roda pelo código o instala e o põe no PATH |
| [FFmpeg](https://ffmpeg.org/) | os quadros dos vídeos. Já vem no executável; quem roda pelo código o instala e o põe no PATH |

O endereço do servidor fica na configuração. O padrão de cada um: `http://localhost:1234/v1` no LM Studio, `http://localhost:11434/v1` no Ollama e `http://localhost:8080/v1` no `llama-server`.

### Qual modelo usar

Depende da máquina e do acervo. Um modelo maior tende a acertar mais, mas pede mais memória de vídeo e leva mais tempo por foto; um pequeno pode bastar para as suas tags. A tela de Avaliação responde com números do seu acervo: quantas fotos de cada tag o modelo acertou e quanto tempo levou por foto. Avaliando dois modelos, a tela põe os resultados lado a lado.

## Como abrir

### Pelo executável

1. Baixe o `MediaTagger-<versão>-windows-x64.zip` na página de [Releases](../../releases) e extraia a pasta.
2. Abra o `MediaTagger.exe`. Na primeira vez, o app passa pela Configuração e pelo Diagnóstico.

A pasta já leva o Python, o ExifTool e o FFmpeg (as licenças deles ficam em `licenses/`). O digiKam e o servidor do modelo continuam instalações à parte, e o Diagnóstico aponta quando faltam.

O executável não tem assinatura de código. Por isso, o SmartScreen mostra "O Windows protegeu o computador" em todo executável que ainda não juntou reputação de downloads. Para abrir: **Mais informações → Executar assim mesmo**.

Para conferir que o zip baixado é o da release, de um dos dois jeitos:

```powershell
Get-FileHash .\MediaTagger-<versão>-windows-x64.zip -Algorithm SHA256   # compare com o SHA-256 que o GitHub mostra ao lado do arquivo na release
gh release verify-asset v<versão> .\MediaTagger-<versão>-windows-x64.zip   # confere a atestação da release imutável
```

### Pelo código

O comando `mediatagger` sobe o app em `127.0.0.1` e o abre numa janela própria.

Precisa do [uv](https://docs.astral.sh/uv/), do Node 22 e do [pnpm](https://pnpm.io/).

```powershell
pnpm run setup                   # instala as dependências do Python e do frontend
pnpm build:frontend              # gera o frontend, que o pacote serve
uv run mediatagger               # abre o app
```

### Gerar o executável localmente

O PyInstaller empacota o app numa pasta, `dist/MediaTagger/`, com o `MediaTagger.exe`. O `packaging/mediatagger.spec` o descreve, e o build do `frontend/` vem antes:

```powershell
pnpm run setup
pnpm build                       # o frontend e o executável, nesta ordem
```

Para o executável levar o ExifTool e o FFmpeg, preencha antes o `packaging/vendor/` (fora do Git): os programas em `tools/` (`exiftool.exe` com a pasta `exiftool_files/`, e `ffmpeg.exe`) e as licenças em `licenses/`. O spec copia o conteúdo das duas pastas para a pasta final. Sem o `packaging/vendor/`, o executável usa o ExifTool e o FFmpeg do PATH. Cada tag `v*` faz o workflow `.github/workflows/release.yml` gerar o zip no GitHub e publicá-lo nos Releases.

### Desenvolvimento

O `pnpm dev` sobe o servidor em modo dev (127.0.0.1:8765) e o Vite juntos; o app abre no navegador, sem janela, em http://localhost:5173, com proxy de `/api` para o servidor, e recarrega ao salvar.

```powershell
pnpm run setup   # instala as dependências do Python e do frontend
pnpm dev         # o servidor e o Vite, juntos
pnpm check       # ruff, pyright, oxlint, oxfmt, tsc, a checagem do schema da API e os testes
pnpm test        # só os testes do Python
```

Os tipos do frontend vêm do OpenAPI do servidor: depois de mudar uma rota ou um modelo da API, rode `pnpm api` e inclua o `frontend/shared/api/schema.d.ts`.

## Configuração e estado

| O quê | Onde |
|---|---|
| Configuração: o banco do digiKam, as pastas, o servidor e o modelo | `%APPDATA%\mediatagger\config.toml`, editada pela tela de Configuração |
| Estado: o inventário, as respostas do modelo, o rascunho da revisão, o diário e as miniaturas | `%LOCALAPPDATA%\mediatagger\`. Apagar essa pasta perde o progresso, não a configuração. |

## Licença

[GPL-3.0](LICENSE).
