import type { PerfilUsuario } from './tipos'

/** Nomes exibidos dos perfis. Os valores gravados no banco não mudaram. */
export const ROTULO_PERFIL: Record<PerfilUsuario, string> = {
  ADMIN: 'Superadmin',
  SGQ: 'Gestor da Qualidade',
  COLABORADOR: 'Participante',
}

export const DESCRICAO_PERFIL: Record<PerfilUsuario, string> = {
  ADMIN: 'Administra usuários e permissões e acessa todos os módulos. Não participa da jornada.',
  SGQ: 'Administra campanhas, perguntas, desafios e avaliações. Pode jogar no modo colaborador, sem entrar no ranking nem nos números.',
  COLABORADOR: 'Faz a jornada, responde desafios, acumula pontos e aparece no ranking.',
}

/**
 * Perfil como a tela de Usuários e Permissões mostra: o Avaliador de ideias é
 * um quarto perfil na tela, mas no banco é participante com a marcação
 * ``avalia_ideias`` — por isso continua na jornada, no ranking e na premiação.
 */
export type PerfilExibido = PerfilUsuario | 'AVALIADOR'

export const PERFIS_EXIBIDOS: PerfilExibido[] = ['COLABORADOR', 'AVALIADOR', 'SGQ', 'ADMIN']

export const ROTULO_PERFIL_EXIBIDO: Record<PerfilExibido, string> = {
  ...ROTULO_PERFIL,
  AVALIADOR: 'Avaliador de ideias',
}

export const DESCRICAO_PERFIL_EXIBIDO: Record<PerfilExibido, string> = {
  ...DESCRICAO_PERFIL,
  AVALIADOR:
    'Participante que também dá nota nas ideias (Ideia que Vale), a partir do dia seguinte ao prazo das ideias. Continua na jornada e no ranking; não escolhe as melhores, não avalia a própria ideia e não tem nenhuma função de gestão.',
}

export function perfilExibido(usuario: { perfil: PerfilUsuario; avalia_ideias?: boolean }): PerfilExibido {
  return usuario.perfil === 'COLABORADOR' && usuario.avalia_ideias ? 'AVALIADOR' : usuario.perfil
}

/** O perfil gravado no banco por trás do perfil da tela. */
export function perfilGravado(perfil: PerfilExibido): PerfilUsuario {
  return perfil === 'AVALIADOR' ? 'COLABORADOR' : perfil
}

/** Rótulos dos códigos de permissão devolvidos pelo servidor. */
export const ROTULO_PERMISSAO: Record<string, string> = {
  ADMINISTRAR_USUARIOS: 'Administrar usuários',
  ALTERAR_PERFIS: 'Alterar perfis e permissões',
  BLOQUEAR_CONTAS: 'Bloquear e desbloquear contas',
  CONSULTAR_HISTORICO: 'Consultar o histórico administrativo',
  CONFIGURACOES_GERAIS: 'Configurações gerais',
  GERIR_CAMPANHAS: 'Criar, editar, publicar, arquivar e excluir campanhas',
  GERIR_QUESTOES: 'Gerenciar o banco de questões',
  PROGRAMAR_DESAFIOS: 'Organizar estações e programar desafios',
  AVALIAR_RESPOSTAS: 'Avaliar respostas e sugestões',
  ACOMPANHAR_RESULTADOS: 'Acompanhar participantes, respostas e indicadores',
  CONFIGURAR_RANKING: 'Configurar o pódio e o ranking',
  PARTICIPAR_JORNADA: 'Fazer a jornada e responder desafios',
  ACUMULAR_PONTOS: 'Acumular pontos e conquistar medalhas',
  CONSULTAR_RANKING: 'Consultar o ranking',
  AVALIAR_IDEIAS: 'Dar nota nas ideias (Ideia que Vale)',
}

export function rotuloPermissao(codigo: string): string {
  return ROTULO_PERMISSAO[codigo] ?? codigo
}
