import {
  BookMarked,
  FileBarChart,
  FlaskConical,
  LayoutDashboard,
  Lightbulb,
  Scale,
  FileSpreadsheet,
  Flag,
  History,
  Home,
  Inbox,
  ListChecks,
  LogOut,
  Map,
  Network,
  Puzzle,
  Repeat,
  Settings2,
  Sparkles,
  Trophy,
  User,
  UserCog,
  Users,
  type LucideIcon,
} from 'lucide-react'
import { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { Avatar } from '@/componentes/Avatar'
import { ConfirmarSaida } from '@/componentes/ConfirmarSaida'
import { LogoMallory } from '@/componentes/Marca'
import { Notificacoes } from '@/componentes/Notificacoes'
import { useAuth } from '@/lib/auth'
import { useTesteAberto } from '@/lib/campanhaEmFoco'
import { primeiroNome } from '@/lib/formato'
import { protegerSaida, saidaProtegida } from '@/lib/saidaProtegida'

export interface ItemNavegacao {
  rotulo: string
  curto: string
  destino: string
  Icone: LucideIcon
  descricao?: string
}

/** Áreas do participante. */
const ITENS_PESSOAIS: ItemNavegacao[] = [
  { rotulo: 'Início', curto: 'Início', destino: '/painel', Icone: Home },
  { rotulo: 'Minha Jornada', curto: 'Jornada', destino: '/jornada', Icone: Map },
  { rotulo: 'Ranking', curto: 'Ranking', destino: '/ranking', Icone: Trophy },
  { rotulo: 'Minha Gamificação', curto: 'Pontos', destino: '/gamificacao', Icone: Sparkles },
  { rotulo: 'Meu Perfil', curto: 'Perfil', destino: '/perfil', Icone: User },
  { rotulo: 'Passaporte', curto: 'Passaporte', destino: '/passaporte', Icone: BookMarked },
]

/** Avaliador de ideias: o participante marcado pelo Superadmin ganha só esta tela. */
const ITEM_AVALIAR_IDEIAS: ItemNavegacao = {
  rotulo: 'Avaliar ideias',
  curto: 'Ideias',
  destino: '/avaliar-ideias',
  Icone: Lightbulb,
}

/**
 * Perfis de gestão não participam: a jornada vira acompanhamento e não há
 * gamificação pessoal. O ranking continua visível, só para consulta.
 */
const ITENS_PESSOAIS_GESTAO: ItemNavegacao[] = [
  { rotulo: 'Início', curto: 'Início', destino: '/painel', Icone: Home },
  { rotulo: 'Ranking', curto: 'Ranking', destino: '/ranking', Icone: Trophy },
  { rotulo: 'Meu Perfil', curto: 'Perfil', destino: '/perfil', Icone: User },
]

/**
 * A barra inferior do celular não comporta a lista inteira. O Perfil sai dela
 * porque a foto no cabeçalho já leva até ele; o Passaporte fica no lugar.
 */
const ITENS_CELULAR = ['/painel', '/jornada', '/ranking', '/passaporte'].map(
  (destino) => ITENS_PESSOAIS.find((item) => item.destino === destino)!,
)
const ITENS_CELULAR_GESTAO: ItemNavegacao[] = [
  ITENS_PESSOAIS_GESTAO[0],
  { rotulo: 'Respostas', curto: 'Respostas', destino: '/gestao/respostas', Icone: Inbox },
  { rotulo: 'Ideias', curto: 'Ideias', destino: '/gestao/ideias', Icone: Lightbulb },
]

/** Áreas exclusivas do Superadmin. */
export const ITENS_ADMINISTRACAO: ItemNavegacao[] = [
  {
    rotulo: 'Usuários e Permissões',
    curto: 'Usuários',
    destino: '/admin/usuarios',
    Icone: UserCog,
    descricao: 'Promover, rebaixar, bloquear e desbloquear contas.',
  },
  {
    rotulo: 'Base do RH',
    curto: 'Base RH',
    destino: '/admin/base-rh',
    Icone: FileSpreadsheet,
    descricao: 'Importar a planilha do RH: quem pode criar a conta no primeiro acesso.',
  },
  {
    rotulo: 'Áreas e Setores',
    curto: 'Áreas',
    destino: '/admin/areas',
    Icone: Network,
    descricao: 'Agrupar os setores em áreas (Administrativo, Fábrica…) para o ranking.',
  },
  {
    rotulo: 'Histórico Administrativo',
    curto: 'Histórico',
    destino: '/admin/historico',
    Icone: History,
    descricao: 'Quem fez o quê, e quando, nas campanhas e nas contas.',
  },
]

/** Áreas da gestão da qualidade. */
export const ITENS_GESTAO: ItemNavegacao[] = [
  {
    rotulo: 'Visão geral',
    curto: 'Visão',
    destino: '/gestao/painel',
    Icone: LayoutDashboard,
    descricao: 'Quem participa, o que falta avaliar e o andamento de cada estação.',
  },
  {
    rotulo: 'Respostas',
    curto: 'Respostas',
    destino: '/gestao/respostas',
    Icone: Inbox,
    descricao: 'Por pessoa, por pergunta e as abertas que esperam a sua nota.',
  },
  {
    rotulo: 'Ideias',
    curto: 'Ideias',
    destino: '/gestao/ideias',
    Icone: Lightbulb,
    descricao: 'Ideia que Vale: ler, dar a nota e escolher as melhores.',
  },
  {
    rotulo: 'Pontuação',
    curto: 'Pontos',
    destino: '/gestao/pontuacao',
    Icone: Scale,
    descricao: 'Pontos de cada pessoa, extrato e ajuste manual.',
  },
  {
    rotulo: 'Tripulações',
    curto: 'Tripulações',
    destino: '/gestao/pontuacao-tripulacoes',
    Icone: Users,
    descricao: 'Pontuação das equipes: participação, SEGUNDOU e dinâmica conferidos no Feedz.',
  },
  {
    rotulo: 'Campanhas',
    curto: 'Campanhas',
    destino: '/gestao/campanhas',
    Icone: Flag,
    descricao: 'Criar campanhas, configurar e publicar; homologar o ranking.',
  },
  {
    rotulo: 'Perguntas',
    curto: 'Perguntas',
    destino: '/gestao/questoes',
    Icone: ListChecks,
    descricao: 'O banco de questões: criar, editar, testar e publicar.',
  },
  {
    rotulo: 'Estações',
    curto: 'Estações',
    destino: '/gestao/estacoes',
    Icone: Puzzle,
    descricao: 'As perguntas de cada estação, o teste completo e o calendário.',
  },
  {
    rotulo: 'Relatórios',
    curto: 'Relatórios',
    destino: '/gestao/relatorios',
    Icone: FileBarChart,
    descricao: 'Planilhas de participação, respostas, pontos, ideias e premiação.',
  },
]

function estiloLink({ isActive }: { isActive: boolean }): string {
  return `flex min-h-11 items-center gap-3 rounded-xl px-3 text-sm font-semibold transition-colors ${
    isActive ? 'bg-azul-900 text-white' : 'text-slate-600 hover:bg-slate-100 hover:text-azul-900'
  }`
}

export function Layout() {
  const {
    usuario,
    sair,
    ehGestao,
    ehAdmin,
    podeModoColaborador,
    modoColaborador,
    alternarModoColaborador,
  } = useAuth()
  const navegar = useNavigate()
  const [avisoSaida, setAvisoSaida] = useState<string | null>(null)

  function trocarModo() {
    alternarModoColaborador(!modoColaborador)
    navegar(modoColaborador ? '/gestao/painel' : '/painel')
  }
  // Com uma campanha de teste aberta, a gestão ganha o atalho para jogá-la.
  const testeAberto = useTesteAberto(Boolean(usuario) && ehGestao)

  if (!usuario) return null

  const itemTeste: ItemNavegacao[] = testeAberto
    ? [{ rotulo: 'Jogar o teste', curto: 'Teste', destino: '/jornada', Icone: FlaskConical }]
    : []
  const itemAvaliar = !ehGestao && usuario.avalia_ideias ? [ITEM_AVALIAR_IDEIAS] : []
  const itensPessoais = ehGestao
    ? [ITENS_PESSOAIS_GESTAO[0], ...itemTeste, ...ITENS_PESSOAIS_GESTAO.slice(1)]
    : [...ITENS_PESSOAIS, ...itemAvaliar]

  // No celular a barra inferior precisa caber: a gestão entra por um atalho
  // único, que abre a lista completa de áreas.
  const itensCelular: ItemNavegacao[] = ehGestao
    ? [
        ITENS_CELULAR_GESTAO[0],
        ...itemTeste,
        ...ITENS_CELULAR_GESTAO.slice(1),
        { rotulo: 'Gestão', curto: 'Gestão', destino: '/gestao', Icone: Settings2 },
      ]
    : [...ITENS_CELULAR, ...itemAvaliar]

  async function encerrarSessao() {
    setAvisoSaida(null)
    // Já confirmado: a estação não pergunta de novo na navegação abaixo.
    protegerSaida(null)
    await sair()
    navegar('/', { replace: true })
  }

  function aoSair() {
    // Partida em andamento numa estação: confirma antes (saidaProtegida).
    const aviso = saidaProtegida()
    if (aviso) setAvisoSaida(aviso)
    else void encerrarSessao()
  }

  return (
    <div className="min-h-dvh bg-slate-50">
      {avisoSaida && (
        <ConfirmarSaida
          mensagem={avisoSaida}
          rotuloSair="Sair da conta"
          aoFicar={() => setAvisoSaida(null)}
          aoSair={() => void encerrarSessao()}
        />
      )}
      {/* Cabeçalho marinho da identidade SDQ26: os logos têm o mesmo fundo. */}
      <header className="sticky top-0 z-30 bg-azul-900 text-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-2 sm:px-6">
          <NavLink to="/painel" aria-label="Início">
            <LogoMallory compacto className="!px-0" />
          </NavLink>

          <div className="flex items-center gap-1 sm:gap-2">
            {podeModoColaborador && (
              <button
                type="button"
                onClick={trocarModo}
                className="inline-flex min-h-11 items-center gap-2 rounded-xl px-3 text-sm font-semibold text-amarelo-400 transition-colors hover:bg-white/10"
              >
                <Repeat className="h-4 w-4" aria-hidden />
                <span className="hidden sm:inline">
                  {modoColaborador ? 'Voltar à gestão' : 'Modo colaborador'}
                </span>
                <span className="sm:hidden">{modoColaborador ? 'Gestão' : 'Colaborador'}</span>
              </button>
            )}
            <Notificacoes />
            <NavLink
              to="/perfil"
              className="flex items-center gap-2 rounded-xl p-1 transition-colors hover:bg-white/10"
            >
              <Avatar nome={usuario.nome_completo} fotoUrl={usuario.foto_url} tamanho="p" />
              <span className="hidden text-sm font-semibold text-white sm:inline">
                {primeiroNome(usuario.nome_completo)}
              </span>
            </NavLink>
            <button
              type="button"
              onClick={aoSair}
              className="inline-flex min-h-11 items-center gap-2 rounded-xl px-3 text-sm font-semibold text-white transition-colors hover:bg-white/10"
            >
              <LogOut className="h-4 w-4" aria-hidden />
              <span className="hidden sm:inline">Sair</span>
            </button>
          </div>
        </div>
      </header>

      <div className="mx-auto flex max-w-6xl gap-6 px-4 sm:px-6">
        <nav aria-label="Menu principal" className="hidden w-56 shrink-0 py-6 md:block">
          <ul className="space-y-1">
            {itensPessoais.map(({ rotulo, destino, Icone }) => (
              <li key={destino}>
                <NavLink to={destino} className={estiloLink}>
                  <Icone className="h-4 w-4 shrink-0" aria-hidden />
                  {rotulo}
                </NavLink>
              </li>
            ))}
          </ul>

          {ehGestao && (
            <>
              <p className="mt-6 px-3 text-[11px] font-bold uppercase tracking-wider text-slate-400">
                Gestão da qualidade
              </p>
              <ul className="mt-2 space-y-1">
                {ITENS_GESTAO.map(({ rotulo, destino, Icone }) => (
                  <li key={destino}>
                    {/* `end` só no Banco: sem ele, "Criar Pergunta" (/questoes/nova)
                        também acenderia o item do Banco. */}
                    <NavLink
                      to={destino}
                      end={destino === '/gestao/questoes'}
                      className={estiloLink}
                    >
                      <Icone className="h-4 w-4 shrink-0" aria-hidden />
                      {rotulo}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </>
          )}

          {ehAdmin && (
            <>
              <p className="mt-6 px-3 text-[11px] font-bold uppercase tracking-wider text-slate-400">
                Administração
              </p>
              <ul className="mt-2 space-y-1">
                {ITENS_ADMINISTRACAO.map(({ rotulo, destino, Icone }) => (
                  <li key={destino}>
                    <NavLink to={destino} className={estiloLink}>
                      <Icone className="h-4 w-4 shrink-0" aria-hidden />
                      {rotulo}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </>
          )}
        </nav>

        {/* Reserva o espaço da barra flutuante do celular, incluindo a área
            segura do indicador de início do iPhone. */}
        <main className="min-w-0 flex-1 py-6 pb-[calc(6.5rem+env(safe-area-inset-bottom))] md:pb-6">
          {modoColaborador && (
            <div
              role="status"
              className="mb-5 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-2xl border border-amarelo-400 bg-amarelo-400/15 px-4 py-3 text-sm text-azul-900"
            >
              <Repeat className="h-4 w-4 shrink-0 text-laranja-700" aria-hidden />
              <p className="min-w-0 flex-1">
                <strong>Modo colaborador.</strong> Você joga a campanha com o seu passaporte, mas
                não entra no ranking, nos brindes nem nos números da gestão.
              </p>
              <button
                type="button"
                onClick={trocarModo}
                className="font-semibold text-azul-700 underline underline-offset-2 hover:text-azul-900"
              >
                Voltar à gestão
              </button>
            </div>
          )}
          <Outlet />
        </main>
      </div>

      {/* Barra inferior do celular, flutuante, em "vidro" (.barra-vidro em
          index.css). O <nav> ocupa a largura toda, mas só a barra recebe toque:
          o resto deixa o conteúdo de trás clicável. */}
      <nav
        aria-label="Menu principal"
        className="pointer-events-none fixed inset-x-0 bottom-0 z-30 px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] md:hidden"
      >
        <ul className="barra-vidro pointer-events-auto mx-auto flex max-w-md gap-1 p-1.5">
          {itensCelular.map(({ curto, destino, Icone }) => (
            <li key={destino} className="flex-1">
              {/* `end` no atalho Gestão: sem ele, Respostas e Ideias (que também
                  começam por /gestao) acendiam os dois botões ao mesmo tempo. */}
              <NavLink
                to={destino}
                end={destino === '/gestao'}
                className={({ isActive }) =>
                  `flex min-h-14 flex-col items-center justify-center gap-1 rounded-[22px] text-[11px] font-semibold transition-colors duration-200 focus-visible:ring-offset-0 ${
                    isActive
                      ? 'bg-azul-500/15 text-azul-900 shadow-[inset_0_0_0_1px_rgb(51_125_251/0.2)]'
                      : 'text-slate-600 hover:bg-white/50 hover:text-azul-900'
                  }`
                }
              >
                {({ isActive }) => (
                  <>
                    <Icone
                      className={`h-5 w-5 ${isActive ? 'text-azul-700' : ''}`}
                      strokeWidth={isActive ? 2.4 : 2}
                      aria-hidden
                    />
                    {curto}
                  </>
                )}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
    </div>
  )
}
