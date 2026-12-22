import type { JobInfo } from '@/shared/api/jobs'

type JobCopy = {
  // O título completo: "Classificando".
  title: string
  // O nome curto do chip da barra de cima.
  shortName: string
  // A unidade de que o ritmo fala: "3,2 s por foto".
  unit: string
  running: string
  stopping: string
  // A tela onde a tarefa nasce e onde o resto dela se decide.
  route: string
}

// O que cada tipo de trabalho diz de si, no card da etapa e no painel de tarefas.
export const JOB_COPY: Record<JobInfo['kind'], JobCopy> = {
  classification: {
    title: 'Classificando',
    shortName: 'Classificando',
    unit: 'foto',
    running: 'O lote segue em segundo plano. Dá para sair desta tela.',
    stopping: 'Parando: o lote termina a foto em curso e pode ser retomado depois.',
    route: '/classification',
  },
  level_zero: {
    title: 'Classificação sem o modelo',
    shortName: 'Sem o modelo',
    unit: 'foto',
    running: 'O lote segue em segundo plano. Dá para sair desta tela.',
    stopping: 'Parando: o lote termina o grupo em curso e pode ser retomado depois.',
    route: '/classification',
  },
  level_two: {
    title: 'Classificação com o modelo maior',
    shortName: 'Modelo maior',
    unit: 'foto',
    running: 'O modelo maior segue em segundo plano. Dá para sair desta tela.',
    stopping: 'Parando: o lote termina o grupo em curso e pode ser retomado depois.',
    route: '/classification',
  },
  level_zero_tag: {
    title: 'Fotos parecidas depois de uma tag nova',
    shortName: 'Tag nova',
    unit: 'grupo',
    running: 'Os grupos a revisar são conferidos em segundo plano. Dá para sair desta tela.',
    stopping: 'Parando: a conferência termina o grupo em curso.',
    route: '/review',
  },
  evaluation: {
    title: 'Avaliando',
    shortName: 'Avaliando',
    unit: 'grupo',
    running: 'A rodada segue em segundo plano. Dá para sair desta tela.',
    stopping: 'Parando: a rodada termina o grupo em curso e pode ser retomada depois.',
    route: '/classification/evaluation',
  },
  discovery_eval: {
    title: 'Medindo a descoberta de categorias',
    shortName: 'Descoberta',
    unit: 'combinação',
    running: 'A medição segue em segundo plano. Dá para sair desta tela.',
    stopping: 'Parando: a medição termina o modelo e o texto em curso.',
    route: '/classification/evaluation',
  },
  inventory: {
    title: 'Inventariando',
    shortName: 'Entrada',
    unit: 'arquivo',
    running: 'O inventário segue em segundo plano. Dá para sair desta tela.',
    stopping: 'Parando: o inventário termina o arquivo em curso e pode ser retomado depois.',
    route: '/inventory',
  },
  hd_inventory: {
    title: 'Inventariando o HD',
    shortName: 'HD',
    unit: 'arquivo',
    running: 'O inventário do HD segue em segundo plano. Dá para sair desta tela.',
    stopping: 'Parando: o inventário do HD termina o arquivo em curso e pode ser retomado depois.',
    route: '/inventory',
  },
  find_duplicates: {
    title: 'Buscando duplicatas',
    shortName: 'Duplicatas',
    unit: 'busca',
    running: 'A busca segue em segundo plano. Dá para sair desta tela.',
    stopping: 'Parando: a busca termina o que está comparando e pode ser repetida depois.',
    route: '/duplicates',
  },
  move_duplicates: {
    title: 'Movendo duplicatas',
    shortName: 'Duplicatas',
    unit: 'arquivo',
    running: 'A mudança segue em segundo plano. Dá para sair desta tela.',
    stopping:
      'Parando: a mudança termina o arquivo em curso, e as marcadas que sobrarem seguem na prévia.',
    route: '/duplicates',
  },
  cleanup_signals: {
    title: 'Calculando os sinais da Limpeza',
    shortName: 'Limpeza',
    unit: 'foto',
    running: 'O cálculo segue em segundo plano. Dá para sair desta tela.',
    stopping: 'Parando: o cálculo termina a foto em curso e pode ser retomado depois.',
    route: '/cleanup',
  },
  cleanup: {
    title: 'Descartando as fotos marcadas',
    shortName: 'Limpeza',
    unit: 'arquivo',
    running: 'O descarte segue em segundo plano. Dá para sair desta tela.',
    stopping:
      'Parando: o descarte termina o arquivo em curso, e as marcadas que sobrarem seguem na prévia.',
    route: '/cleanup',
  },
  apply: {
    title: 'Aplicando a revisão',
    shortName: 'Aplicando',
    unit: 'arquivo',
    running: 'A aplicação segue em segundo plano. Dá para sair desta tela.',
    stopping: 'Parando: a aplicação termina o arquivo em curso, e o que sobrar segue na prévia.',
    route: '/apply',
  },
  undo: {
    title: 'Desfazendo',
    shortName: 'Desfazendo',
    unit: 'arquivo',
    running: 'O desfazer segue em segundo plano. Dá para sair desta tela.',
    stopping: 'Parando: o desfazer termina o arquivo em curso e pode ser repetido depois.',
    route: '/history',
  },
  restore: {
    title: 'Restaurando da lixeira',
    shortName: 'Restaurando',
    unit: 'arquivo',
    running: 'A restauração segue em segundo plano. Dá para sair desta tela.',
    stopping: 'Parando: a restauração termina o arquivo em curso, e o que sobrar segue na lixeira.',
    route: '/trash',
  },
  empty_trash: {
    title: 'Esvaziando a lixeira',
    shortName: 'Lixeira',
    unit: 'arquivo',
    running: 'O esvaziamento segue em segundo plano. Dá para sair desta tela.',
    stopping:
      'Parando: o esvaziamento termina o arquivo em curso, e o que sobrar segue na lixeira.',
    route: '/trash',
  },
}

// O rótulo e a cor do selo de cada estado de uma tarefa.
export const JOB_STATUS_BADGES: Record<
  JobInfo['status'],
  { label: string; variant: 'secondary' | 'success' | 'warning' | 'destructive' | 'outline' }
> = {
  queued: { label: 'Na fila', variant: 'secondary' },
  running: { label: 'Em andamento', variant: 'outline' },
  done: { label: 'Concluída', variant: 'success' },
  stopped: { label: 'Parada', variant: 'warning' },
  interrupted: { label: 'Interrompida', variant: 'warning' },
  failed: { label: 'Falhou', variant: 'destructive' },
}

// Com outra tarefa em curso, o pedido novo espera na fila.
export const QUEUE_NOTE =
  'Já há uma tarefa em andamento: esta entra na fila e começa quando ela terminar.'

// A resposta de um pedido que entrou na fila em vez de começar.
export const QUEUED_NOTICE =
  'Entrou na fila: começa quando a tarefa anterior terminar. O painel de tarefas, na barra de cima, mostra a ordem.'
