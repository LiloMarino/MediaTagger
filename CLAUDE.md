# MediaTagger

App local para Windows, com backend em Python (FastAPI) e frontend em React numa janela própria (`pywebview`), que rotula foto e vídeo com um modelo de visão local e leva a mídia, com as tags em sidecars XMP, para um acervo do digiKam. O porquê de cada escolha está em `DECISIONS.md`; o que falta fazer, em `ROADMAP.md`.

## Invariantes de arquivo

Todo código que toca a mídia segue estas regras (D2, D3, D12):

- A mídia original é só lida: o conteúdo e o nome ficam como chegaram.
- Todo arquivo continua existindo até quem usa esvaziar a lixeira do app. O que sai do fluxo (duplicata tirada, mídia descartada ou rejeitada) vai para essa lixeira, e mover entre discos é copiar, conferir o hash e só então remover a origem.
- Cada operação em arquivo entra no diário antes de acontecer, e desfazer uma execução inteira parte só do diário.
- Ao mover, o sidecar chega ao destino antes da mídia: um scan do digiKam no meio da mudança encontra a mídia já com as tags.
- A mídia nova recebe o sidecar enquanto ainda está fora da coleção, porque o digiKam importa as tags de um sidecar só no primeiro scan daquela mídia.
- Gravar um sidecar só acrescenta tags; os outros campos ficam como estavam.
- O banco do digiKam é lido por um snapshot feito com a API de backup do SQLite: o digiKam pode estar aberto, e o snapshot traz também o que ainda está no WAL.

## Servidor local

O app segue a D6 e a D7:

- O servidor escuta só em `127.0.0.1`, confere o `Host` de toda requisição e o `Origin` das que mudam algo, e não habilita CORS.
- Ação que muda arquivo tem duas rotas: a prévia devolve o que vai mudar, e a execução recebe a prévia confirmada e confere que ela ainda vale.
- Trabalho longo roda em segundo plano, um por vez, numa fila, grava cada resultado assim que ele sai e retoma de onde parou.
- A mídia fica na máquina: o modelo roda num servidor local com a API compatível com a da OpenAI (D8), com o endereço e o modelo vindos da configuração.

## Dado real e dado de exemplo

- Os testes rodam com dados sintéticos em pasta temporária (`tmp_path`): imagens geradas com Pillow e um banco do digiKam mínimo, montado pelo próprio teste. `APPDATA` e `LOCALAPPDATA` apontam para a pasta temporária durante os testes.
- Caminhos, pastas, tags e modelo vêm da configuração ou do banco do digiKam. Código, testes, documentos e commits usam exemplos genéricos (`Evento/Natal`, `Biblioteca/2024`).
- Os documentos descrevem o que o app precisa, não a máquina de quem o escreve: o hardware e o modelo são de quem usa.

## Convenções

- Python 3.13 com uv. Os comandos moram no `package.json` da raiz: `pnpm run setup` instala tudo, `pnpm dev` sobe o servidor e o Vite, `pnpm check` roda a verificação inteira (ruff, pyright, oxlint, oxfmt, tsc, `api:check` e os testes), `pnpm test` roda só o pytest e `pnpm build` gera o frontend e o executável. Quem muda uma rota ou um modelo da API roda `pnpm api` e inclui o `frontend/shared/api/schema.d.ts`.
- Interface, documentos e comentários em pt-BR; nomes de arquivos, identificadores, rotas da API e chaves da configuração em inglês.
- O backend mora em `backend/` (o pacote `backend`) e o frontend em `frontend/` (React, Vite, Tailwind, shadcn/ui e TanStack Query), conforme a D6; o build do frontend sai em `backend/static` e entra no pacote Python e no executável.
- O código do frontend fica em `features/<etapa>/` (componentes e hooks de API da etapa), `pages/` (as rotas, que montam as features), `layouts/` e `shared/`. O arquivo vai para o ancestral comum mais baixo de quem o usa, e uma feature não importa de outra.
- `ROADMAP.md` é gerado pela skill feature-roadmap e muda só pelo script dela. `DECISIONS.md` é prosa livre; criar ou mudar uma `N#`/`D#` nele é espelhado no Glossário do `ROADMAP.md` na mesma mudança.
- Commits: `tipo: Descrição em pt-BR` no particípio, sem escopo, só a linha de assunto.
