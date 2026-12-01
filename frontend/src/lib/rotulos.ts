import type {
  AtitudeEstacao,
  SituacaoDesafio,
  StatusCampanha,
  StatusConteudo,
  StatusEstacao,
  TipoQuestao,
} from './tipos'

export const ROTULO_TIPO_QUESTAO: Record<TipoQuestao, string> = {
  MULTIPLA_ESCOLHA: 'Múltipla escolha',
  CHECKBOX: 'Múltipla seleção',
  VERDADEIRO_FALSO: 'Verdadeiro ou falso',
  DESCRITIVA: 'Resposta descritiva',
  ENCONTRE_ERROS: 'Encontre os erros na imagem',
  ORDENAR_ETAPAS: 'Ordenar etapas',
  ASSOCIACAO: 'Associação entre colunas',
  DECISAO_SITUACIONAL: 'Decisão situacional',
  CENA_COM_ERROS: 'Jogo · Encontre os erros na cena',
  CAMINHOS_DECISAO: 'Jogo · Caminhos da decisão',
  CONTRA_O_RELOGIO: 'Jogo · Contra o relógio',
  CADEIA_PORQUES: 'Jogo · Por quê, por quê?',
}

export const DESCRICAO_TIPO_QUESTAO: Record<TipoQuestao, string> = {
  MULTIPLA_ESCOLHA: 'Uma única alternativa correta. Correção automática.',
  CHECKBOX: 'Várias alternativas corretas, com pontuação parcial. Correção automática.',
  VERDADEIRO_FALSO: 'Uma afirmação e duas opções. Correção automática.',
  DESCRITIVA: 'Campo de texto livre, avaliado manualmente pelo gestor.',
  ENCONTRE_ERROS: 'Imagem com pontos de atenção para o colaborador identificar.',
  ORDENAR_ETAPAS: 'O colaborador coloca as etapas na ordem certa. Correção automática.',
  ASSOCIACAO: 'Ligar cada item da primeira coluna ao par correspondente.',
  DECISAO_SITUACIONAL: 'Um cenário, a ação mais adequada e uma justificativa opcional.',
  CENA_COM_ERROS: 'Estação-jogo da SDQ26, carregada do pacote. 7 erros e 8 cliques.',
  CAMINHOS_DECISAO: 'Estação-jogo da SDQ26, carregada do pacote. Duas decisões em árvore.',
  CONTRA_O_RELOGIO: 'Estação-jogo da SDQ26, carregada do pacote. Cartas contra o relógio.',
  CADEIA_PORQUES: 'Estação-jogo da SDQ26, carregada do pacote. Porquês até a causa, e a melhoria.',
}

export const ROTULO_STATUS_CONTEUDO: Record<StatusConteudo, string> = {
  RASCUNHO: 'Rascunho',
  PUBLICADA: 'Publicada',
  ARQUIVADA: 'Arquivada',
}

export const TOM_STATUS_CONTEUDO: Record<StatusConteudo, string> = {
  RASCUNHO: 'bg-slate-100 text-slate-600',
  PUBLICADA: 'bg-emerald-50 text-emerald-700',
  ARQUIVADA: 'bg-slate-100 text-slate-400',
}

export const ROTULO_ORIGEM_PONTO: Record<
  'QUESTAO' | 'SUGESTAO' | 'CONQUISTA' | 'AJUSTE',
  string
> = {
  QUESTAO: 'Desafio',
  SUGESTAO: 'Sugestão de melhoria',
  CONQUISTA: 'Conquista',
  AJUSTE: 'Ajuste',
}

export const ROTULO_STATUS_SUGESTAO: Record<string, string> = {
  RECEBIDA: 'Recebida',
  EM_ANALISE: 'Em análise',
  AVALIADA: 'Avaliada',
  SELECIONADA: 'Selecionada entre as melhores',
  NAO_SELECIONADA: 'Não selecionada',
  APROVADA: 'Aprovada',
  IMPLEMENTADA: 'Implementada',
}

export const TOM_STATUS_SUGESTAO: Record<string, string> = {
  RECEBIDA: 'bg-slate-100 text-slate-600',
  EM_ANALISE: 'bg-amarelo-400/20 text-laranja-700',
  AVALIADA: 'bg-azul-50 text-azul-900',
  SELECIONADA: 'bg-emerald-50 text-emerald-700',
  NAO_SELECIONADA: 'bg-slate-100 text-slate-500',
  APROVADA: 'bg-emerald-50 text-emerald-700',
  IMPLEMENTADA: 'bg-emerald-50 text-emerald-700',
}

/** Status que o gestor atribui sem avaliar com nota (seção 13.2). */
export const STATUS_SEM_NOTA = ['RECEBIDA', 'EM_ANALISE', 'APROVADA', 'IMPLEMENTADA']

/** Tipos cujas opções são editadas como lista de alternativas. */
export const TIPOS_COM_ALTERNATIVAS: TipoQuestao[] = [
  'MULTIPLA_ESCOLHA',
  'CHECKBOX',
  'VERDADEIRO_FALSO',
  'DECISAO_SITUACIONAL',
  'ORDENAR_ETAPAS',
  'ASSOCIACAO',
]

export const ROTULO_STATUS_CAMPANHA: Record<StatusCampanha, string> = {
  RASCUNHO: 'Rascunho',
  PUBLICADA: 'Publicada',
  ENCERRADA: 'Encerrada',
  ARQUIVADA: 'Arquivada',
}

export const TOM_STATUS_CAMPANHA: Record<StatusCampanha, string> = {
  RASCUNHO: 'bg-slate-100 text-slate-600',
  PUBLICADA: 'bg-emerald-50 text-emerald-700',
  ENCERRADA: 'bg-azul-50 text-azul-900',
  ARQUIVADA: 'bg-slate-100 text-slate-500',
}

export const ROTULO_ATITUDE: Record<AtitudeEstacao, string> = {
  PERCEBER: 'Perceber',
  FAZER: 'Fazer',
  DECIDIR: 'Decidir',
  AGIR: 'Agir',
  AVALIAR: 'Avaliar',
  MELHORAR: 'Melhorar',
}

export const ROTULO_SITUACAO_DESAFIO: Record<SituacaoDesafio, string> = {
  BLOQUEADO: 'Bloqueado',
  DISPONIVEL: 'Liberado',
  ENCERRADO: 'Encerrado',
}

export const ROTULO_STATUS_ESTACAO: Record<StatusEstacao, string> = {
  NAO_INICIADA: 'Sem data definida',
  BLOQUEADA: 'Bloqueada',
  DISPONIVEL: 'Disponível',
  EM_ANDAMENTO: 'Em andamento',
  CONCLUIDA: 'Concluída',
}

export const TOM_STATUS_ESTACAO: Record<StatusEstacao, string> = {
  NAO_INICIADA: 'bg-slate-100 text-slate-500',
  BLOQUEADA: 'bg-slate-100 text-slate-500',
  DISPONIVEL: 'bg-emerald-50 text-emerald-700',
  EM_ANDAMENTO: 'bg-amarelo-400/20 text-laranja-700',
  CONCLUIDA: 'bg-azul-50 text-azul-900',
}
