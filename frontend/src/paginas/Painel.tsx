import axios from 'axios'
import {
  ArrowRight,
  BarChart3,
  BookMarked,
  CalendarClock,
  Inbox,
  Lightbulb,
  Map,
  Medal,
  ShieldCheck,
  Sparkles,
  Trophy,
  UserCog,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { Avatar } from '@/componentes/Avatar'
import { SeloCampanha } from '@/componentes/Marca'
import { Alerta, Botao, Carregando, Cartao } from '@/componentes/ui'
import { useAuth } from '@/lib/auth'
import { formatarDataHora, primeiroNome, saudacao } from '@/lib/formato'
import { ROTULO_PERFIL } from '@/lib/perfis'
import { ROTULO_ATITUDE } from '@/lib/rotulos'
import type { CuriosidadeDoDia } from '@/lib/tipos'
import { useMinhaJornada } from '@/paginas/MinhaJornada'

const ATALHOS = [
  {
    destino: '/jornada',
    titulo: 'Desafios',
    descricao: 'As estações liberadas e o desafio do dia',
    Icone: Map,
  },
  {
    destino: '/ranking',
    titulo: 'Ranking',
    descricao: 'Sua colocação e o pódio da campanha',
    Icone: Trophy,
  },
  {
    destino: '/gamificacao',
    titulo: 'Conquistas',
    descricao: 'Medalhas conquistadas e as que faltam',
    Icone: Medal,
  },
  {
    destino: '/passaporte',
    titulo: 'Passaporte da Qualidade',
    descricao: 'Seu progresso carimbado, pronto para baixar',
    Icone: BookMarked,
  },
]

/** Atalhos da gestão: acompanhar, sem participar. */
const ATALHOS_GESTAO = [
  {
    destino: '/gestao/painel',
    titulo: 'Visão geral',
    descricao: 'Quem participa, o que falta avaliar e cada estação',
    Icone: BarChart3,
  },
  {
    destino: '/gestao/respostas',
    titulo: 'Respostas',
    descricao: 'Por pessoa, por pergunta e as que esperam nota',
    Icone: Inbox,
  },
  {
    destino: '/gestao/ideias',
    titulo: 'Ideias',
    descricao: 'Dar a nota e escolher as melhores',
    Icone: Lightbulb,
  },
  {
    destino: '/ranking',
    titulo: 'Ranking',
    descricao: 'Classificação, setores e áreas',
    Icone: Trophy,
  },
]

function rotuloDaCuriosidade(item: CuriosidadeDoDia): string {
  if (item.tipo === 'AQUECIMENTO') return 'Prepare-se'
  if (item.atitude) return `Você sabia? · ${ROTULO_ATITUDE[item.atitude]}`
  return 'Você sabia? · Encerramento'
}

/**
 * "Você sabia?" do dia: a curiosidade de cada estação que abriu hoje (duas na
 * terça e na quarta), ou a do encerramento no último dia. Antes da primeira
 * estação abrir, o aquecimento da campanha, se a gestão escreveu um.
 */
function CuriosidadeDoDiaCartao({ curiosidades }: { curiosidades: CuriosidadeDoDia[] }) {
  const aquecimento = curiosidades.every((item) => item.tipo === 'AQUECIMENTO')
  const Icone = aquecimento ? Sparkles : Lightbulb
  return (
    <section
      aria-labelledby="curiosidade-do-dia"
      className="animate-sobe-suave rounded-2xl bg-azul-900 p-5 text-white shadow-sm"
    >
      <div className="flex items-center gap-2">
        <Icone className="h-5 w-5 shrink-0 text-amarelo-400" aria-hidden />
        <h2 id="curiosidade-do-dia" className="text-base font-bold">
          {aquecimento ? 'Falta pouco!' : 'Curiosidade do dia'}
        </h2>
      </div>
      <ul className="mt-3 divide-y divide-white/10">
        {curiosidades.map((item) => (
          <li key={item.estacao_id ?? item.tipo} className="py-3 first:pt-0 last:pb-0">
            <p className="text-[11px] font-bold uppercase tracking-wider text-amarelo-400">
              {rotuloDaCuriosidade(item)}
            </p>
            <p className="mt-1.5 text-sm leading-relaxed text-slate-100">{item.texto}</p>
            {item.estacao_id !== null && (
              <Link
                to={`/jornada/estacoes/${item.estacao_id}`}
                className="mt-2 inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-amarelo-400 hover:underline"
              >
                Ir para {item.estacao_nome}
                <ArrowRight className="h-4 w-4" aria-hidden />
              </Link>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function Painel() {
  const { usuario, ehGestao, ehAdmin, podeModoColaborador } = useAuth()
  // A gestão não tem jornada pessoal: a consulta nem é feita.
  const jornada = useMinhaJornada(!ehGestao)

  if (!usuario) return null

  const semCampanha =
    jornada.isError && axios.isAxiosError(jornada.error) && jornada.error.response?.status === 404
  const atalhos = ehGestao
    ? [
        ...ATALHOS_GESTAO,
        ...(ehAdmin
          ? [
              {
                destino: '/admin/usuarios',
                titulo: 'Usuários e Permissões',
                descricao: 'Promover, rebaixar, bloquear e desbloquear contas',
                Icone: UserCog,
              },
            ]
          : []),
      ]
    : ATALHOS

  return (
    <div className="space-y-6">
      <Cartao className="animate-sobe-suave">
        <div className="flex flex-wrap items-center gap-4">
          <Avatar nome={usuario.nome_completo} fotoUrl={usuario.foto_url} tamanho="m" />

          <div className="min-w-0 flex-1">
            <p className="text-sm text-slate-500">
              {saudacao()}, {primeiroNome(usuario.nome_completo)}
            </p>
            <h1 className="truncate text-xl font-bold text-azul-900 sm:text-2xl">
              {usuario.nome_completo}
            </h1>
            <p className="mt-0.5 text-sm text-slate-600">
              Matrícula {usuario.matricula}
              {usuario.setor && ` · ${usuario.setor.nome}`}
              {usuario.turno && ` · ${usuario.turno.nome}`}
            </p>
          </div>

          <SeloCampanha />
        </div>

        {!usuario.foto_url && !ehGestao && (
          <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-xl bg-laranja-50 px-4 py-3">
            <p className="text-sm text-slate-700">
              Adicione uma foto ao seu perfil. Ela aparece no ranking, no pódio e no seu
              passaporte.
            </p>
            <Link to="/perfil">
              <Botao variante="secundario">Adicionar foto</Botao>
            </Link>
          </div>
        )}

        {ehGestao && (
          <div className="mt-5 flex items-start gap-2 rounded-xl bg-azul-50 px-4 py-3 text-sm text-azul-900">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
            <span>
              Seu perfil é <strong>{ROTULO_PERFIL[usuario.perfil]}</strong>: você administra
              e acompanha as campanhas, mas não participa — não responde desafios, não pontua e
              não aparece no ranking.
              {podeModoColaborador && (
                <>
                  {' '}Para viver a jornada como colaborador, use <strong>Modo colaborador</strong>{' '}
                  no topo: você ganha passaporte e pontos, mas fica fora do ranking e dos números.
                </>
              )}
            </span>
          </div>
        )}

        <p className="mt-4 text-xs text-slate-400">
          Último acesso: {formatarDataHora(usuario.ultimo_acesso_em)}
        </p>
      </Cartao>

      {!ehGestao && jornada.isSuccess && jornada.data.curiosidades_do_dia.length > 0 && (
        <CuriosidadeDoDiaCartao curiosidades={jornada.data.curiosidades_do_dia} />
      )}

      {/* ---------------------------------------------------------------- */}
      {ehGestao ? null : jornada.isPending ? (
        <Carregando texto="Carregando sua jornada…" />
      ) : semCampanha ? (
        <Alerta tipo="info" titulo="Sua jornada ainda não começou">
          Assim que a gestão da qualidade publicar a campanha, seus desafios aparecem aqui.
        </Alerta>
      ) : jornada.isSuccess ? (
        <Cartao>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-xs font-bold uppercase tracking-wide text-laranja-700">
                {jornada.data.dia_atual !== null
                  ? `Dia ${jornada.data.dia_atual} da campanha`
                  : 'A campanha ainda vai começar'}
              </p>
              <h2 className="mt-0.5 text-lg font-bold text-azul-900">
                {jornada.data.campanha.nome}
              </h2>
            </div>
            <Link to="/jornada">
              <Botao
                variante="secundario"
                iconeEsquerda={<Map className="h-4 w-4" aria-hidden />}
              >
                Ver minha jornada
              </Botao>
            </Link>
          </div>

          <div className="mt-5">
            <div className="flex items-center justify-between text-sm">
              <span className="font-semibold text-slate-700">
                {jornada.data.estacoes_concluidas} de {jornada.data.total_estacoes} estações
                concluídas
              </span>
              <span className="font-bold text-azul-900">
                {jornada.data.percentual_progresso}%
              </span>
            </div>
            <div
              className="mt-2 h-2.5 w-full overflow-hidden rounded-full bg-slate-200"
              role="progressbar"
              aria-valuenow={jornada.data.percentual_progresso}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-label="Progresso da jornada"
            >
              <div
                className="h-full rounded-full bg-amarelo-400 transition-all"
                style={{ width: `${jornada.data.percentual_progresso}%` }}
              />
            </div>
          </div>

          {jornada.data.proxima_liberacao && (
            <p className="mt-4 inline-flex items-center gap-2 rounded-xl bg-azul-50 px-3 py-2 text-sm text-azul-900">
              <CalendarClock className="h-4 w-4 shrink-0" aria-hidden />
              Próximo desafio em {formatarDataHora(jornada.data.proxima_liberacao)}
            </p>
          )}
        </Cartao>
      ) : null}

      <section aria-labelledby="atalhos" className="space-y-3">
        <h2 id="atalhos" className="text-lg font-semibold text-azul-900">
          Atalhos
        </h2>
        <div className="grid gap-4 sm:grid-cols-2">
          {atalhos.map(({ destino, titulo, descricao, Icone }) => (
            <Link
              key={destino}
              to={destino}
              className="cartao flex items-center gap-3 p-5 hover:bg-slate-50"
            >
              <span
                className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-azul-50 text-azul-900"
                aria-hidden
              >
                <Icone className="h-5 w-5" />
              </span>
              <div className="min-w-0">
                <p className="font-semibold text-slate-800">{titulo}</p>
                <p className="text-xs text-slate-500">{descricao}</p>
              </div>
            </Link>
          ))}
        </div>
      </section>
    </div>
  )
}
