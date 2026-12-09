import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import {
  Award,
  CalendarCheck,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  Eye,
  Footprints,
  HelpCircle,
  Lightbulb,
  Lock,
  Search,
  TrendingDown,
  TrendingUp,
  Trophy,
  Zap,
  type LucideIcon,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { Alerta, Botao, Carregando, Cartao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { formatarData, formatarDataHora, formatarPontos } from '@/lib/formato'
import type { ConquistaSaida, MinhaGamificacao } from '@/lib/tipos'

/** Ícones do catálogo inicial; qualquer outro cai no troféu. */
const ICONES: Record<string, LucideIcon> = {
  footprints: Footprints,
  eye: Eye,
  'check-circle': CheckCircle2,
  'clipboard-check': ClipboardCheck,
  'calendar-check': CalendarCheck,
  lightbulb: Lightbulb,
  search: Search,
  zap: Zap,
  award: Award,
}

export default function Gamificacao() {
  const dados = useQuery({
    queryKey: ['gamificacao'],
    queryFn: async () =>
      (await api.get<MinhaGamificacao>('/api/v1/jornada/gamificacao')).data,
    retry: (tentativas, erro) =>
      axios.isAxiosError(erro) && erro.response?.status === 404 ? false : tentativas < 1,
  })

  if (dados.isPending) return <Carregando texto="Carregando sua gamificação…" />

  if (dados.isError) {
    const semCampanha =
      axios.isAxiosError(dados.error) && dados.error.response?.status === 404
    return <Alerta tipo={semCampanha ? 'info' : 'erro'}>{mensagemDeErro(dados.error)}</Alerta>
  }

  const g = dados.data
  const progresso =
    g.total_estacoes > 0 ? Math.round((g.estacoes_concluidas * 100) / g.total_estacoes) : 0

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-azul-900">Minha Gamificação</h1>
        <Link to="/ranking">
          <Botao variante="contorno" iconeEsquerda={<Trophy className="h-4 w-4" aria-hidden />}>
            Ver ranking
          </Botao>
        </Link>
      </div>

      {/* Posição ------------------------------------------------------ */}
      <Cartao className="border-laranja-300 bg-laranja-50/50">
        <div className="flex flex-wrap items-center gap-4">
          <div className="min-w-0 flex-1">
            <p className="text-sm text-slate-600">Minha posição</p>
            {g.ranking_oculto ? (
              <>
                <p className="text-3xl font-titulo font-bold text-azul-900">Ranking oculto</p>
                <p className="mt-2 text-sm text-slate-700">
                  {g.ranking_volta_em
                    ? `A classificação volta a aparecer em ${formatarDataHora(g.ranking_volta_em)}.`
                    : 'A gestão da qualidade vai revelar a classificação.'}
                </p>
              </>
            ) : (
              <PosicaoVisivel g={g} />
            )}
          </div>

          <div className="text-right">
            <p className="text-sm text-slate-600">Meus pontos</p>
            <p className="text-4xl font-titulo font-bold text-laranja-600">
              {formatarPontos(g.pontos_confirmados)}
            </p>
          </div>
        </div>
      </Cartao>

      {/* Números ------------------------------------------------------ */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Indicador
          Icone={Trophy}
          rotulo="Pontos hoje"
          valor={formatarPontos(g.pontos_hoje)}
          detalhe="Conquistados no dia de hoje."
        />
        <Indicador
          Icone={HelpCircle}
          rotulo="Aguardando avaliação"
          valor={String(g.itens_pendentes)}
          detalhe={`Até ${formatarPontos(g.pontos_pendentes)} pontos. Não entram no ranking.`}
        />
        <Indicador
          Icone={Clock}
          rotulo="Perdidos por atraso"
          valor={formatarPontos(g.pontos_perdidos_atraso)}
          detalhe="Diferença entre acertado e recebido."
        />
        <Indicador
          Icone={Award}
          rotulo="Medalhas"
          valor={`${g.medalhas} de ${g.total_medalhas}`}
          detalhe="Reconhecimento visual, sem pontos extras."
        />
      </div>

      {/* Progresso ---------------------------------------------------- */}
      <Cartao>
        <div className="flex items-center justify-between text-sm">
          <span className="font-semibold text-slate-700">
            {g.estacoes_concluidas} de {g.total_estacoes} estações concluídas
          </span>
          <span className="font-bold text-azul-900">{progresso}%</span>
        </div>
        <div
          className="mt-2 h-2.5 w-full overflow-hidden rounded-full bg-slate-200"
          role="progressbar"
          aria-valuenow={progresso}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-label="Progresso da jornada"
        >
          <div
            className="h-full rounded-full bg-amarelo-400 transition-all"
            style={{ width: `${progresso}%` }}
          />
        </div>
      </Cartao>

      {/* Conquistas --------------------------------------------------- */}
      <Cartao>
        <h2 className="text-lg font-bold text-azul-900">Minhas conquistas</h2>
        <p className="mt-1 text-sm text-slate-600">
          Medalhas são reconhecimento pela sua participação e não somam pontos ao ranking.
        </p>

        <ul className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {g.conquistas.map((conquista) => (
            <Medalha key={conquista.id} conquista={conquista} />
          ))}
        </ul>
      </Cartao>
    </div>
  )
}

// --------------------------------------------------------------------------
function Indicador({
  Icone,
  rotulo,
  valor,
  detalhe,
}: {
  Icone: LucideIcon
  rotulo: string
  valor: string
  detalhe: string
}) {
  return (
    <Cartao>
      <p className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
        <Icone className="h-4 w-4 text-laranja-500" aria-hidden />
        {rotulo}
      </p>
      <p className="mt-1 text-2xl font-bold text-azul-900">{valor}</p>
      <p className="mt-1 text-xs text-slate-500">{detalhe}</p>
    </Cartao>
  )
}

function Medalha({ conquista }: { conquista: ConquistaSaida }) {
  const Icone = ICONES[conquista.icone] ?? Award
  const obtida = conquista.conquistada

  return (
    <li
      className={`flex gap-3 rounded-xl border p-4 ${
        obtida ? 'border-amarelo-400 bg-amarelo-400/10' : 'border-slate-200 opacity-70'
      }`}
    >
      <span
        className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-xl ${
          obtida ? 'bg-amarelo-400 text-azul-900' : 'bg-slate-200 text-slate-400'
        }`}
        aria-hidden
      >
        {obtida ? <Icone className="h-6 w-6" /> : <Lock className="h-5 w-5" />}
      </span>

      <div className="min-w-0">
        <p className="font-semibold text-slate-800">{conquista.nome}</p>
        {conquista.descricao && (
          <p className="mt-0.5 text-xs text-slate-600">{conquista.descricao}</p>
        )}
        <p className="mt-1 text-xs font-semibold text-laranja-700">
          {obtida
            ? `Conquistada em ${formatarData(conquista.conquistado_em)}`
            : 'Ainda não conquistada'}
        </p>
      </div>
    </li>
  )
}

/** A posição, quando o ranking está visível para os participantes. */
function PosicaoVisivel({ g }: { g: MinhaGamificacao }) {
  return (
    <>
      <p className="text-3xl font-titulo font-bold text-azul-900">
        {g.posicao !== null ? `${g.posicao}º lugar` : 'Sem classificação'}
        {g.posicao !== null && (
          <span className="ml-2 text-base font-semibold text-slate-500">
            de {g.total_participantes}
          </span>
        )}
      </p>

      {g.variacao !== null && g.variacao !== 0 && (
        <p
          className={`mt-1 inline-flex items-center gap-1.5 text-sm font-semibold ${
            g.variacao > 0 ? 'text-emerald-700' : 'text-red-600'
          }`}
        >
          {g.variacao > 0 ? (
            <TrendingUp className="h-4 w-4" aria-hidden />
          ) : (
            <TrendingDown className="h-4 w-4" aria-hidden />
          )}
          {Math.abs(g.variacao)} posição(ões){' '}
          {g.variacao > 0 ? 'acima' : 'abaixo'} da última conferência
          {g.posicao_anterior !== null && ` (era ${g.posicao_anterior}º)`}
        </p>
      )}

      {g.pontos_para_subir !== null ? (
        <p className="mt-2 text-sm text-slate-700">
          Faltam <strong>{formatarPontos(g.pontos_para_subir)}</strong> pontos para
          alcançar o {g.posicao_acima}º lugar.
        </p>
      ) : (
        g.posicao === 1 && (
          <p className="mt-2 text-sm font-semibold text-emerald-700">
            Você está na liderança.
          </p>
        )
      )}
    </>
  )
}
