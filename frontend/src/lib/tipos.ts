export type PerfilUsuario = 'ADMIN' | 'SGQ' | 'COLABORADOR'

export interface Mensagem {
  mensagem: string
}

export interface Referencia {
  id: number
  nome: string
}

/** Setor com a área do ranking (vazia até o Superadmin ligar). */
export interface SetorComArea extends Referencia {
  area_id: number | null
}

/** Área do ranking (Administrativo, Fábrica…) com os setores dela. */
export interface AreaDetalhe {
  id: number
  nome: string
  setores: SetorComArea[]
}

export interface Usuario {
  id: number
  matricula: string
  nome_completo: string
  perfil: PerfilUsuario
  ativo: boolean
  conta_ativada: boolean
  ocultar_foto_ranking: boolean
  foto_url: string | null
  setor: Referencia | null
  turno: Referencia | null
  ultimo_acesso_em: string | null
  criado_em: string
  /** Derivadas do perfil, calculadas no servidor. */
  permissoes: string[]
  /** Só o participante faz a jornada, pontua e aparece no ranking. */
  participa: boolean
  /** Avaliador de ideias: participante que também dá nota na Ideia que Vale. */
  avalia_ideias: boolean
}

export interface RespostaToken {
  access_token: string
  token_type: string
  expira_em_segundos: number
  usuario: Usuario
}

/** Setores e turnos ativos, pela rota pública da tela de cadastro. */
export interface OpcoesCadastro {
  setores: Referencia[]
  turnos: Referencia[]
}

/**
 * Primeira tela do primeiro acesso, conferida com a base do RH (modelo do
 * sistema de sorteios). A data e o CPF não são gravados em lugar nenhum.
 */
export interface DadosIdentificacao {
  matricula: string
  /** AAAA-MM-DD */
  data_nascimento: string
  /** Os 5 primeiros dígitos do CPF. */
  cpf_inicio: string
}

/** O que a pessoa confere antes de criar a senha (vem da base do RH). */
export interface DadosParaConferir {
  matricula: string
  nome_completo: string
  setor: string | null
  turno: Referencia | null
}

/** Qual segunda tela mostrar. Dados só vêm depois de a conferência passar. */
export interface Identificacao {
  etapa: 'CRIAR_SENHA' | 'INFORMAR_SENHA'
  /** Só cadastros de gestão sem senha precisam do código do administrador. */
  exige_codigo: boolean
  /** Prova curta de que a primeira tela foi vencida; vale poucos minutos. */
  ficha: string | null
  dados: DadosParaConferir | null
}

export interface DadosCadastro {
  ficha: string
  /** Só quando a base do RH não traz o turno da pessoa. */
  turno_id?: number
  /** Participante: a data e o CPF da primeira tela, conferidos de novo no
   *  servidor. A senha passa a ser os 5 primeiros dígitos do CPF. */
  data_nascimento?: string
  cpf_inicio?: string
  /** Só cadastro de gestão sem senha: código e senha própria. */
  senha?: string
  confirmacao_senha?: string
  codigo?: string
}

export interface CodigoAtivacaoGerado {
  matricula: string
  nome_completo: string
  codigo: string
  expira_em: string
  /** Falso para colaboradores, que entram pelo cadastro próprio sem código. */
  exige_codigo: boolean
  aviso: string
}

export type SituacaoLinha =
  | 'VALIDA'
  | 'DUPLICADA_NA_PLANILHA'
  | 'JA_CADASTRADA'
  | 'INVALIDA'

export interface LinhaPrevia {
  linha: number
  matricula: string
  nome_completo: string
  setor: string | null
  turno: string | null
  setor_id: number | null
  turno_id: number | null
  situacao: SituacaoLinha
  problemas: string[]
  avisos: string[]
}

export interface PreviaImportacao {
  resumo: {
    total: number
    validas: number
    duplicadas: number
    ja_cadastradas: number
    invalidas: number
    com_avisos: number
  }
  linhas: LinhaPrevia[]
}

export interface CodigoImportado {
  matricula: string
  nome_completo: string
  codigo: string | null
  expira_em: string | null
}

export interface ResultadoImportacao {
  criados: number
  ignorados: number
  motivos_ignorados: string[]
  codigos: CodigoImportado[]
  aviso: string
}

// --------------------------------------------------------------------------
// Campanhas
// --------------------------------------------------------------------------
export type StatusCampanha = 'RASCUNHO' | 'PUBLICADA' | 'ENCERRADA' | 'ARQUIVADA'

export type AtitudeEstacao =
  | 'PERCEBER'
  | 'FAZER'
  | 'DECIDIR'
  | 'AGIR'
  | 'AVALIAR'
  | 'MELHORAR'

export type StatusEstacao =
  | 'NAO_INICIADA'
  | 'BLOQUEADA'
  | 'DISPONIVEL'
  | 'EM_ANDAMENTO'
  | 'CONCLUIDA'

export type SituacaoDesafio = 'BLOQUEADO' | 'DISPONIVEL' | 'ENCERRADO'

export type PoliticaAtraso = 'DIVISOR_DIAS_MAIS_UM' | 'SEM_REDUCAO'

export interface CampanhaResumo {
  id: number
  nome: string
  tema: string | null
  hashtag: string | null
  status: StatusCampanha
  data_inicio: string
  data_fim: string
  homologada: boolean
  cor_primaria: string
  cor_secundaria: string
  /** Cópia de ensaio: só a gestão joga, nenhum colaborador vê. */
  eh_teste: boolean
  campanha_origem_id: number | null
}

export interface CampanhaDetalhe extends CampanhaResumo {
  subtitulo: string | null
  descricao: string | null
  mensagem_inicial: string | null
  mensagem_final: string | null
  /** Em branco, vale `curiosidade_encerramento_sugerida`. */
  curiosidade_encerramento: string | null
  curiosidade_encerramento_sugerida: string
  /** Recado antes da primeira estação abrir. Em branco, nada aparece. */
  curiosidade_aquecimento: string | null
  cor_destaque: string
  politica_atraso: PoliticaAtraso
  permite_resposta_atrasada: boolean
  permite_revisao: boolean
  pontuacao_maxima_sugestao: string
  /** Último dia (AAAA-MM-DD) para enviar a Ideia que Vale; null = sem prazo. */
  sugestoes_ate: string | null
  ranking_por_setor: boolean
  ranking_por_turno: boolean
  exibe_setor_no_ranking: boolean
  telao_publico: boolean
  premiacao_habilitada: boolean
  posicoes_podio: number
  logo_path: string | null
  homologada_em: string | null
  criado_em: string
  total_estacoes: number
  total_inscritos: number
}

export interface Pendencia {
  campo: string
  mensagem: string
}

export interface ProntidaoCampanha {
  pronta: boolean
  pendencias: Pendencia[]
}

export interface Desafio {
  id: number
  dia: number
  liberar_em: string
  encerrar_em: string | null
  liberado_manualmente_em: string | null
  bloqueado_manualmente_em: string | null
  aceita_resposta_atrasada: boolean
  mensagem_apresentacao: string | null
  feedback_educativo: string | null
  pontuacao_maxima: string
}

export interface EstadoDesafio {
  situacao: SituacaoDesafio
  liberado_em: string
  encerra_em: string | null
  dias_atraso: number
  percentual_disponivel: string
  aceita_resposta: boolean
  atrasado: boolean
  /** Fechado pela gestão: não abre sozinho na data programada. */
  bloqueado_pela_gestao: boolean
}

export interface Estacao {
  id: number
  ordem: number
  nome: string
  atitude: AtitudeEstacao
  descricao: string | null
  mensagem_educativa: string | null
  /** Em branco, vale `curiosidade_sugerida`. */
  curiosidade: string | null
  curiosidade_sugerida: string
  icone: string | null
  ativa: boolean
  desafio: Desafio | null
  estado: EstadoDesafio | null
  total_questoes: number
  questoes_publicadas: number
  /** Tempo da partida em segundos (o gestor decide); null = sem tempo. */
  tempo_limite_segundos: number | null
  /** Já tem partida: o tempo não muda mais, para valer igual para todos. */
  tempo_travado: boolean
}

export interface GestorVinculado {
  usuario: Usuario
  responsavel: boolean
}

export interface EstacaoDaJornada {
  id: number
  ordem: number
  nome: string
  atitude: AtitudeEstacao
  icone: string | null
  mensagem_educativa: string | null
  status: StatusEstacao
  liberado_em: string | null
  bloqueada_pela_gestao: boolean
  encerra_em: string | null
  dias_atraso: number
  percentual_disponivel: string | null
  aceita_resposta: boolean
  pontuacao_maxima: string | null
  concluido_em: string | null
}

export interface MinhaCampanha {
  campanha: CampanhaResumo
  mensagem_inicial: string | null
  mensagem_final: string | null
  dia_atual: number | null
  total_estacoes: number
  estacoes_concluidas: number
  percentual_progresso: number
  jornada_concluida: boolean
  concluido_em: string | null
  estacoes: EstacaoDaJornada[]
  proxima_liberacao: string | null
  /** "Você sabia?" de hoje; sem estação, é a do encerramento. */
  curiosidades_do_dia: CuriosidadeDoDia[]
}

export interface CuriosidadeDoDia {
  /** ESTACAO: a da estação que abriu; AQUECIMENTO: antes da primeira abrir. */
  tipo: 'ESTACAO' | 'AQUECIMENTO' | 'ENCERRAMENTO'
  texto: string
  estacao_id: number | null
  estacao_nome: string | null
  atitude: AtitudeEstacao | null
}

// --------------------------------------------------------------------------
// Banco de questões
// --------------------------------------------------------------------------
export type TipoQuestao =
  | 'MULTIPLA_ESCOLHA'
  | 'CHECKBOX'
  | 'VERDADEIRO_FALSO'
  | 'DESCRITIVA'
  | 'ENCONTRE_ERROS'
  | 'ORDENAR_ETAPAS'
  | 'ASSOCIACAO'
  | 'DECISAO_SITUACIONAL'
  // Estações-jogo da SDQ26: conteúdo carregado do pacote, jogadas no servidor.
  | 'CENA_COM_ERROS'
  | 'CAMINHOS_DECISAO'
  | 'CONTRA_O_RELOGIO'
  | 'CADEIA_PORQUES'

export type StatusConteudo = 'RASCUNHO' | 'PUBLICADA' | 'ARQUIVADA'

export type FormaRegiao = 'CIRCULO' | 'RETANGULO'

export interface AlternativaGestor {
  id: number
  ordem: number
  texto: string
  texto_par: string | null
  correta: boolean
  posicao_correta: number | null
  peso: string | null
  feedback: string | null
}

export interface RegiaoGestor {
  id: number
  ordem: number
  forma: FormaRegiao
  x: string
  y: string
  raio: string | null
  largura: string | null
  altura: string | null
  rotulo: string
  descricao: string | null
  explicacao: string | null
  pontos: string
}

export interface ProblemaQuestao {
  campo: string
  mensagem: string
}

export interface QuestaoResumo {
  id: number
  estacao_id: number | null
  tipo: TipoQuestao
  titulo: string
  ordem: number
  obrigatoria: boolean
  pontuacao_maxima: string
  status: StatusConteudo
  versao: number
  revisar_sgq: boolean
  correcao_automatica: boolean
  total_respostas: number
  pronta: boolean
  criado_em: string
  atualizado_em: string
}

export interface QuestaoGestor extends QuestaoResumo {
  campanha_id: number
  enunciado: string
  instrucoes: string | null
  config: Record<string, unknown>
  feedback_correto: string | null
  feedback_incorreto: string | null
  explicacao: string | null
  imagem_url: string | null
  video_url: string | null
  nota_revisao: string | null
  questao_origem_id: number | null
  publicado_em: string | null
  arquivado_em: string | null
  criado_em: string
  alternativas: AlternativaGestor[]
  regioes: RegiaoGestor[]
  problemas: ProblemaQuestao[]
}

export interface VersaoQuestao {
  id: number
  versao: number
  status: StatusConteudo
  criado_em: string
  publicado_em: string | null
  arquivado_em: string | null
  total_respostas: number
}

/** O que o colaborador recebe. Nunca contém gabarito. */
export interface QuestaoParticipante {
  id: number
  versao: number
  tipo: TipoQuestao
  titulo: string
  enunciado: string
  instrucoes: string | null
  obrigatoria: boolean
  pontuacao_maxima: string
  imagem_url: string | null
  video_url: string | null
  alternativas: { id: number; ordem: number; texto: string }[]
  pares: { id: string; texto: string }[]
  min_caracteres: number | null
  max_caracteres: number | null
  quantidade_erros: number | null
  max_cliques: number | null
  grade_linhas: number | null
  grade_colunas: number | null
  justificativa: string | null
  permite_multipla_selecao: boolean
  /** "fato_ou_achismo": dois botões grandes no lugar da lista (SDQ26). */
  estilo: string | null
  /** Caixas "antes → depois" com a meta (fase 2 do Fato ou Achismo). */
  comparacao: Partial<
    Record<
      'acao' | 'indicador' | 'antes' | 'antes_detalhe' | 'depois' | 'depois_detalhe' | 'meta',
      string
    >
  > | null
}

// --------------------------------------------------------------------------
// Desafio diário
// --------------------------------------------------------------------------
export interface EstadoDoDesafio {
  situacao: SituacaoDesafio
  liberado_em: string
  encerra_em: string | null
  dias_atraso: number
  percentual_disponivel: string
  aceita_resposta: boolean
  atrasado: boolean
}

export interface ResultadoResposta {
  questao_id: number
  correta: boolean | null
  avaliacao_pendente: boolean
  enviado_em: string
  dias_atraso: number
  fator_reducao: string
  pontuacao_maxima: string
  pontuacao_bruta: string
  pontuacao_final: string
  feedback: string | null
  explicacao: string | null
  detalhe: Record<string, unknown>
  /** Estação com o resultado só depois do fechamento: sem acerto, explicação nem pontos. */
  resultado_oculto?: boolean
  resultado_em?: string | null
}

export interface ResultadoEnvio extends ResultadoResposta {
  estacao_concluida: boolean
  jornada_concluida: boolean
  pontos_totais: string
  feedback_educativo: string | null
  mensagem_final: string | null
}

export interface ItemDoDesafio {
  questao: QuestaoParticipante
  respondida: boolean
  rascunho: Record<string, unknown> | null
  resultado: ResultadoResposta | null
}

export interface DesafioDoDia {
  estacao_id: number
  ordem: number
  nome: string
  atitude: AtitudeEstacao
  descricao: string | null
  mensagem_educativa: string | null
  mensagem_apresentacao: string | null
  feedback_educativo: string | null
  pontuacao_maxima: string
  status: StatusEstacao
  estado: EstadoDoDesafio
  progresso: {
    questoes_respondidas: number
    questoes_obrigatorias: number
    concluido_em: string | null
  }
  itens: ItemDoDesafio[]
  exige_sugestao: boolean
  sugestao_enviada: boolean
  /** Nota máxima que a gestão pode dar à sugestão; "0.00" = não soma pontos. */
  pontuacao_maxima_sugestao: string
  permite_revisao: boolean
  /** Partida única da estação; sem ela, a tela mostra "Começar". */
  partida: PartidaSaida | null
  /** Tempo da estação em segundos; null = sem tempo. */
  tempo_limite_segundos: number | null
  /** Acerto, explicação e pontos só depois de a estação fechar (em resultado_em). */
  resultado_oculto?: boolean
  resultado_em?: string | null
}

export interface PartidaSaida {
  estacao_id: number
  iniciada_em: string
  encerrada_em: string | null
  motivo_fim: string | null
  /** Parte visível das estações-jogo; o estado completo fica no servidor. */
  jogo: Record<string, unknown> | null
  /** Estação com tempo: o limite e quantos segundos faltam no servidor. */
  tempo_limite_segundos: number | null
  tempo_restante: string | null
  tempo_esgotado: boolean
}

/** Resposta de uma jogada; quem decide o resultado é o servidor. */
export interface JogadaSaida {
  retorno: Record<string, unknown>
  jogo: Record<string, unknown>
  encerrada: boolean
  pontos: string | null
  estacao_concluida: boolean
  jornada_concluida: boolean
  pontos_totais: string | null
  mensagem_final: string | null
}

export interface EstacaoDoPassaporte {
  ordem: number
  nome: string
  atitude: AtitudeEstacao
  status: StatusEstacao
  concluido_em: string | null
  pontos: string
}

export interface Passaporte {
  nome_completo: string
  matricula: string
  foto_url: string | null
  setor: string | null
  turno: string | null
  campanha: string
  tema: string | null
  hashtag: string | null
  /** Data (AAAA-MM-DD) do primeiro dia da campanha. */
  data_inicio: string | null
  /** Dias até o primeiro dia, contados no servidor; 0 quando já começou. */
  dias_para_comecar: number
  estacoes: EstacaoDoPassaporte[]
  total_estacoes: number
  estacoes_concluidas: number
  percentual_progresso: number
  pontos_confirmados: string
  iniciado_em: string | null
  concluido_em: string | null
  selo: boolean
  mensagem_final: string | null
}

/** Ponto de atenção revelado no resultado de "encontre os erros". */
export interface PontoRevelado {
  ordem: number
  rotulo: string
  explicacao: string | null
  x: number
  y: number
  raio: number
}

// --------------------------------------------------------------------------
// Pontuação
// --------------------------------------------------------------------------
export type OrigemPonto = 'QUESTAO' | 'SUGESTAO' | 'CONQUISTA' | 'AJUSTE'

export interface Lancamento {
  id: number
  origem: OrigemPonto
  pontos: string
  descricao: string
  observacao: string | null
  estacao_id: number | null
  criado_em: string
}

export interface RespostaNoExtrato {
  questao_id: number
  questao: string
  estacao: string | null
  enviado_em: string
  correta: boolean | null
  avaliacao_pendente: boolean
  pontuacao_maxima: string
  pontuacao_bruta: string
  pontuacao_final: string
  dias_atraso: number
  fator_reducao: string
  pontos_perdidos: string
  feedback_avaliador: string | null
}

export interface ExtratoPontuacao {
  campanha: string
  pontos_confirmados: string
  pontos_perdidos_atraso: string
  itens_pendentes: number
  pontos_possiveis_pendentes: string
  lancamentos: Lancamento[]
  respostas: RespostaNoExtrato[]
}

export interface RespostaPendente {
  resposta_id: number
  participante: Usuario
  estacao: string | null
  questao: string
  enunciado: string
  texto: string
  enviado_em: string
  dias_atraso: number
  fator_reducao: string
  pontuacao_maxima: string
  percentual_disponivel: string
}

export interface ResultadoAvaliacao {
  resposta_id: number
  nota: string
  dias_atraso: number
  fator_reducao: string
  pontuacao_final: string
  pontos_antes: string
  delta: string
  mensagem: string
}

export interface PontuacaoParticipante {
  usuario: Usuario
  pontos_confirmados: string
  pontos_perdidos_atraso: string
  itens_pendentes: number
  respostas_enviadas: number
  estacoes_concluidas: number
}

// --------------------------------------------------------------------------
// Sugestões de melhoria
// --------------------------------------------------------------------------
export type StatusSugestao =
  | 'RECEBIDA'
  | 'EM_ANALISE'
  | 'AVALIADA'
  | 'SELECIONADA'
  | 'NAO_SELECIONADA'
  | 'APROVADA'
  | 'IMPLEMENTADA'

export interface BeneficioDisponivel {
  codigo: string
  rotulo: string
}

/** Até quando a Ideia que Vale aceita envio (o servidor decide). */
export interface PrazoDasIdeias {
  sugestoes_ate: string | null
  encerrado: boolean
}

/** Para o avaliador de ideias: a campanha que ele avalia. */
export interface AvaliacaoDoAvaliador {
  campanha_id: number
  campanha: string
}

export interface MinhaSugestao {
  id: number
  /** Ideia que Vale: onde e qual o problema; ``descricao`` é a sugestão. */
  onde: string | null
  problema: string | null
  descricao: string
  beneficios: string[]
  enviado_em: string
  dias_atraso: number
  status: StatusSugestao
  destaque: boolean
  pontuavel: boolean
  nota_original: string | null
  fator_reducao: string | null
  pontuacao_final: string | null
  avaliado_em: string | null
  justificativa: string | null
  anexo: AnexoDaIdeia | null
}

/** Imagem ou PDF anexado à ideia (opcional). ``url`` é assinada e expira em 1 h. */
export interface AnexoDaIdeia {
  nome: string
  tipo: 'IMAGEM' | 'PDF'
  tamanho: number
  url: string
}

export interface AvaliacaoNoHistorico {
  id: number
  avaliador: Usuario | null
  nota_original: string
  dias_atraso: number
  fator_reducao: string
  pontuacao_final: string
  justificativa: string | null
  status_atribuido: StatusSugestao
  destaque: boolean
  observacao_interna: string | null
  vigente: boolean
  motivo_revisao: string | null
  criado_em: string
}

export interface SugestaoGestor {
  id: number
  participante: Usuario
  /** Área do setor de quem enviou (Administrativo, Fábrica…). */
  area: string | null
  estacao: string | null
  onde: string | null
  problema: string | null
  descricao: string
  beneficios: string[]
  enviado_em: string
  dias_atraso: number
  percentual_disponivel: string
  pontuavel: boolean
  status: StatusSugestao
  destaque: boolean
  nota_original: string | null
  pontuacao_final: string | null
  avaliado_em: string | null
  avaliacao_vigente: AvaliacaoNoHistorico | null
  total_avaliacoes: number
  anexo: AnexoDaIdeia | null
}

export interface ResultadoAvaliacaoSugestao {
  sugestao_id: number
  nota_original: string
  dias_atraso: number
  fator_reducao: string
  pontuacao_final: string
  pontos_creditados: string
  delta: string
  mensagem: string
}

export interface ResumoSugestoes {
  total: number
  por_status: Record<string, number>
  pendentes: number
  destaques: number
  pontuacao_maxima: string
}

// --------------------------------------------------------------------------
// Ranking e gamificação
// --------------------------------------------------------------------------
export interface ParticipanteNoRanking {
  id: number
  nome_completo: string
  foto_url: string | null
  setor: string | null
  turno: string | null
}

export interface LinhaDoRanking {
  posicao: number
  participante: ParticipanteNoRanking
  pontos: string
  pontos_objetivos: string
  pontos_sugestoes: string
  concluiu_jornada: boolean
  /** Critérios de desempate do dossiê SDQ26. */
  estacoes_concluidas: number
  notas_maximas: number
  itens_afetados: string | null
  /** Tempo somado nas estações com tempo, em segundos; null se nenhuma tem. */
  tempo_segundos: string | null
  desempate_por_sorteio: boolean
  posicao_anterior: number | null
  variacao: number | null
  eu: boolean
}

export interface MinhaColocacao {
  posicao: number
  pontos: string
  posicao_acima: number | null
  pontos_para_subir: string | null
}

export interface RankingSaida {
  campanha: string
  escopo: string
  total_participantes: number
  homologado: boolean
  atualizado_em: string
  posicoes_podio: number
  podio: LinhaDoRanking[]
  itens: LinhaDoRanking[]
  pagina: number
  tamanho: number
  minha_colocacao: MinhaColocacao | null
  /** Oculto pela gestão para os participantes: sem pódio, linhas e posição. */
  oculto: boolean
  /** Quando volta a aparecer, se a gestão programou. */
  volta_em: string | null
}

export type ModoVisibilidadeRanking = 'VISIVEL' | 'OCULTO' | 'PROGRAMADO'

/** O controle da aba Ranking (gestão). */
export interface VisibilidadeRanking {
  modo: ModoVisibilidadeRanking
  ocultar_em: string | null
  mostrar_em: string | null
  oculto_agora: boolean
  volta_em: string | null
}

/** Setor ou área na comparação da gestão (participação = iniciaram ÷ colaboradores). */
export interface GrupoComparado {
  /** null: grupo "Sem área", fora da comparação. */
  posicao: number | null
  id: number | null
  nome: string
  /** Base do RH somada a quem tem cadastro. */
  colaboradores: number
  cadastrados: number
  iniciaram: number
  concluiram: number
  percentual_participacao: number
  percentual_conclusao: number
  pontos: string
  media_pontos: string
}

export interface AreaComparada extends GrupoComparado {
  setores: GrupoComparado[]
}

/**
 * Tripulação da #SDQ26 no ranking de equipes (só gestão), classificada pela
 * média de pontos por integrante. `codigo` null: grupo "Sem tripulação".
 */
export interface TripulacaoComparada extends GrupoComparado {
  codigo: string | null
  setores: GrupoComparado[]
}

/** Uma das 19 tripulações na tela de ajuste. */
export interface TripulacaoConfigurada {
  codigo: string
  nome: string
  nome_da_arte: string
  setores: string[]
}

/** Um setor na tela de ajuste das tripulações. */
export interface SetorConfigurado {
  id: number
  nome: string
  integrantes: number
  /** Injeção, Moinho, Abastecimento e Montagem: a tripulação vem do turno. */
  por_turno: boolean
  /** Tripulação pela arte. */
  padrao: string | null
  /** Escolha da gestão: código, 'FORA' ou null (segue a arte). */
  escolha: string | null
  /** A que vale hoje; null é sem tripulação (ou por turno). */
  efetiva: string | null
}

export interface ConfiguracaoTripulacoes {
  tripulacoes: TripulacaoConfigurada[]
  setores: SetorConfigurado[]
}

export interface ConquistaSaida {
  id: number
  codigo: string
  nome: string
  descricao: string | null
  icone: string
  cor: string
  criterio: string
  pontos_extras: string
  conquistada: boolean
  conquistado_em: string | null
}

export interface MinhaGamificacao {
  campanha: string
  pontos_confirmados: string
  pontos_pendentes: string
  itens_pendentes: number
  pontos_perdidos_atraso: string
  pontos_hoje: string
  posicao: number | null
  posicao_anterior: number | null
  variacao: number | null
  total_participantes: number
  posicao_acima: number | null
  pontos_para_subir: string | null
  estacoes_concluidas: number
  total_estacoes: number
  medalhas: number
  total_medalhas: number
  conquistas: ConquistaSaida[]
  /** Ranking oculto pela gestão: a posição não vem. */
  ranking_oculto: boolean
  ranking_volta_em: string | null
}

export interface NotificacaoSaida {
  id: number
  tipo: string
  titulo: string
  mensagem: string
  link: string | null
  lida_em: string | null
  criado_em: string
}

export interface ResumoNotificacoes {
  nao_lidas: number
  itens: NotificacaoSaida[]
}

export interface TelaoSaida {
  campanha: string
  tema: string | null
  subtitulo: string | null
  hashtag: string | null
  cor_primaria: string
  cor_secundaria: string
  homologado: boolean
  atualizado_em: string
  total_participantes: number
  posicoes_podio: number
  podio: LinhaDoRanking[]
  demais: LinhaDoRanking[]
  /** O telão segue o controle do ranking dos participantes. */
  oculto: boolean
  volta_em: string | null
}

/** Lista do sorteio dos brindes do dia (dossiê SDQ26). */
export interface BrindeDoDiaSaida {
  dia: string
  estacoes: string[]
  total: number
  participantes: {
    nome_completo: string
    matricula: string
    setor: string | null
    turno: string | null
    completou_em: string
  }[]
}

export interface EmpateNoPodio {
  posicao: number
  pontos: string
  participantes: ParticipanteNoRanking[]
}

export interface ProntidaoHomologacao {
  pronta: boolean
  pendencias: string[]
  total_participantes: number
  respostas_pendentes: number
  sugestoes_pendentes: number
  /** Decididos pelo sorteio do encerramento, informado junto da homologação. */
  empates_no_podio: EmpateNoPodio[]
}

// --------------------------------------------------------------------------
// Painel, relatórios e elegibilidade (seções 18.1, 20 e 21)
// --------------------------------------------------------------------------
export interface ContagemGrupo {
  nome: string
  inscritos: number
  iniciaram: number
  concluiram: number
  percentual_conclusao: number
}

export interface PainelGestor {
  total_inscritos: number
  total_iniciaram: number
  total_concluiram: number
  percentual_conclusao: number
  ativos_hoje: number
  desafios_liberados: number
  desafios_futuros: number
  respostas_recebidas: number
  respostas_atrasadas: number
  respostas_pendentes: number
  sugestoes_recebidas: number
  sugestoes_pendentes: number
  pontos_distribuidos: string
  por_setor: ContagemGrupo[]
  por_turno: ContagemGrupo[]
  por_area: ContagemGrupo[]
  /** Adesão ao sistema (independe da campanha): contas de colaborador ativas. */
  contas_criadas: number
  /** Pessoas da base do RH que ainda não criaram a conta. */
  sem_conta: number
}

/** Uma pessoa na lista de contas criadas ou ainda sem conta. */
export interface LinhaConta {
  nome_completo: string
  matricula: string
  setor: string | null
  turno: string | null
  criado_em: string | null
  ultimo_acesso_em: string | null
}

export type SituacaoConta = 'COM_CONTA' | 'SEM_CONTA'

export type SituacaoJornada = 'NAO_INICIADA' | 'EM_ANDAMENTO' | 'CONCLUIDA'

/** O que a pessoa já fez numa estação, para o Superadmin recomeçar. */
export interface TentativaNaEstacao {
  estacao_id: number
  ordem: number
  nome: string
  iniciada_em: string | null
  encerrada_em: string | null
  motivo_fim: string | null
  respostas: number
  pontos: string
  concluida: boolean
  pode_recomecar: boolean
  bloqueio: string | null
}

export interface LinhaParticipacao {
  nome_completo: string
  matricula: string
  setor: string | null
  turno: string | null
  iniciado_em: string | null
  estacoes_concluidas: number
  total_estacoes: number
  concluido_em: string | null
  pontos: string
  situacao: SituacaoJornada
  usuario_id: number
  area: string | null
  /** Tempo somado nas estações com tempo já abertas (desempate); só a gestão vê. */
  tempo_segundos: string | null
}

export interface AlternativaEscolhida {
  texto: string
  correta: boolean
  escolhas: number
  percentual: number
}

export type Dificuldade = 'FACIL' | 'MEDIA' | 'DIFICIL' | 'SEM_BASE'

export interface LinhaRespostas {
  questao_id: number
  questao: string
  estacao: string | null
  tipo: TipoQuestao
  correcao_automatica: boolean
  total_respostas: number
  respostas_consideradas: number
  acertos: number
  /** Nulo quando não há base, ou quando a questão é aberta (seção 20.2). */
  percentual_acerto: number | null
  media_pontos: string
  dificuldade: Dificuldade
  alternativas: AlternativaEscolhida[]
  textos: string[]
}

export interface LinhaPontuacaoRelatorio {
  nome_completo: string
  matricula: string
  setor: string | null
  origem: string
  descricao: string
  pontuacao_original: string
  dias_atraso: number
  fator_reducao: string
  pontuacao_final: string
  total_acumulado: string
  posicao: number | null
}

export interface LinhaSugestaoRelatorio {
  nome_completo: string
  matricula: string
  setor: string | null
  descricao: string
  beneficios: string[]
  enviado_em: string
  status: StatusSugestao
  destaque: boolean
  pontuavel: boolean
  avaliador: string | null
  nota_original: string | null
  dias_atraso: number
  fator_reducao: string | null
  pontuacao_final: string | null
  avaliado_em: string | null
  justificativa: string | null
}

/** Uma resposta individual, para a gestão (§27, tela 31). */
export interface RespostaRecebida {
  resposta_id: number
  usuario_id: number
  nome_completo: string
  matricula: string
  setor: string | null
  estacao: string | null
  questao_id: number
  questao: string
  tipo: TipoQuestao
  enviado_em: string
  dias_atraso: number
  pontuacao_maxima: string
  pontuacao_bruta: string
  pontuacao_final: string
  correta: boolean | null
  avaliacao_pendente: boolean
  resumo: string
}

export interface LinhaElegivel {
  usuario_id: number
  nome_completo: string
  matricula: string
  setor: string | null
  turno: string | null
  elegivel: boolean
  motivo: string
  concluido_em: string | null
  pontos: string
}

export interface PainelElegibilidade {
  premiacao_habilitada: boolean
  resumo: { total: number; elegiveis: number; nao_elegiveis: number }
  itens: LinhaElegivel[]
}

export interface MinhaElegibilidade {
  premiacao_habilitada: boolean
  elegivel: boolean
  motivo: string
  estacoes_concluidas: number
  total_estacoes: number
  concluido_em: string | null
}

export interface Pagina<T> {
  itens: T[]
  total: number
  pagina: number
  tamanho: number
}

/** Pessoa da base do RH. Data de nascimento e CPF nunca chegam à tela. */
export interface ColaboradorBase {
  id: number
  matricula: string
  nome_completo: string
  setor: string | null
  turno: string | null
  setor_id: number | null
  turno_id: number | null
  ativo: boolean
  bloqueado: boolean
  conta_criada: boolean
  carregado_em: string
  atualizado_em: string
}

export interface PaginaBase extends Pagina<ColaboradorBase> {
  resumo: { total: number; ativos: number; contas_criadas: number }
}

export interface ResultadoCargaBase {
  gravado: boolean
  lidas: number
  novos: number
  atualizados: number
  desativados: number
  criados: string[]
}

/** Problema de validacao devolvido pela API. */
export interface ProblemaValidacao {
  campo: string
  mensagem: string
}

// --------------------------------------------------------------------------
// Administração de usuários, histórico e acompanhamento
// --------------------------------------------------------------------------
export interface PerfilComPermissoes {
  perfil: PerfilUsuario
  permissoes: string[]
}

export interface RegistroAuditoria {
  id: number
  criado_em: string
  acao: string
  entidade: string
  entidade_id: number | null
  campanha_id: number | null
  descricao: string | null
  responsavel: { id: number; nome_completo: string; matricula: string } | null
  alvo: string | null
  dados_anteriores: Record<string, unknown> | null
  dados_novos: Record<string, unknown> | null
  ip: string | null
}

export interface ExclusaoCampanha {
  pode_excluir: boolean
  motivo: string | null
  participacao: Record<string, number>
}

export type SituacaoEstacaoGestao = 'BLOQUEADO' | 'DISPONIVEL' | 'ENCERRADO' | 'SEM_CALENDARIO'

export interface EstacaoAcompanhada {
  id: number
  ordem: number
  nome: string
  atitude: string
  icone: string | null
  ativa: boolean
  situacao: SituacaoEstacaoGestao
  liberado_em: string | null
  encerra_em: string | null
  liberado_manualmente: boolean
  bloqueado_pela_gestao: boolean
  questoes_publicadas: number
  participantes_que_responderam: number
  participantes_que_concluiram: number
  respostas_recebidas: number
  respostas_pendentes: number
}

export interface Acompanhamento {
  campanha_id: number
  campanha: string
  status: StatusCampanha
  data_inicio: string
  data_fim: string
  total_inscritos: number
  total_iniciaram: number
  total_concluiram: number
  estacoes: EstacaoAcompanhada[]
}
// --------------------------------------------------------------------------
// Pontuação das tripulações (a planilha da #SDQ26 na plataforma, 07/12/2026)
// --------------------------------------------------------------------------
export interface ParametrosTripulacoes {
  prazo_segundou: string | null
  inicio_dinamica: string | null
  prazo_dinamica: string | null
  peso_participacao: string
  pontos_dinamica: string
  pontos_segundou: string
  estacoes_por_colaborador: number
  /** false: ainda não salvos, valem os da planilha. */
  salvos: boolean
}

export interface RegistroTripulacaoEntrada {
  colaboradores: number | null
  estacoes_realizadas: number | null
  soma_pontos: string | null
  segundou_postou: boolean | null
  segundou_data: string | null
  segundou_metade: boolean | null
  dinamica_postou: boolean | null
  dinamica_data: string | null
  dinamica_metade: boolean | null
  observacoes: string | null
}

export interface LinhaTripulacao extends RegistroTripulacaoEntrada {
  codigo: string
  nome: string
  atualizado_em: string | null
  /** 0 a 1; null sem nº de colaboradores. Calculado no servidor. */
  participacao: string | null
  pontos_participacao: string
  segundou_status: string
  pontos_segundou: string
  dinamica_status: string
  pontos_dinamica: string
  total: string
  media_pontos: string | null
  posicao: number
}

export interface QuadroTripulacoes {
  parametros: ParametrosTripulacoes
  tripulacoes: LinhaTripulacao[]
}
