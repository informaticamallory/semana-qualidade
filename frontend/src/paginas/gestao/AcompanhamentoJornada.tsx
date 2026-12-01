import { useQuery } from '@tanstack/react-query'
import {
  CalendarClock,
  CheckCircle2,
  Inbox,
  ListChecks,
  Lock,
  Play,
  PlayCircle,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { Alerta, Botao, Carregando, Cartao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { formatarDataHora } from '@/lib/formato'
import { ROTULO_ATITUDE } from '@/lib/rotulos'
import type { Acompanhamento, EstacaoAcompanhada, SituacaoEstacaoGestao } from '@/lib/tipos'

const SITUACAO: Record<SituacaoEstacaoGestao, { rotulo: string; tom: string }> = {
  BLOQUEADO: { rotulo: 'Agendada', tom: 'bg-slate-100 text-slate-700' },
  DISPONIVEL: { rotulo: 'Liberada', tom: 'bg-emerald-50 text-emerald-700' },
  ENCERRADO: { rotulo: 'Encerrada', tom: 'bg-azul-50 text-azul-900' },
  SEM_CALENDARIO: { rotulo: 'Sem calendário', tom: 'bg-amarelo-400/20 text-laranja-700' },
}

/**
 * Andamento de cada estação: o calendário (agendada, liberada, encerrada) e
 * quantos participantes responderam e concluíram. Só leitura — é a seção
 * "Por estação" da Visão geral da gestão.
 */
export function EstacoesAcompanhadas({ campanhaId }: { campanhaId: number }) {
  const consulta = useQuery({
    queryKey: ['campanha', campanhaId, 'acompanhamento'],
    queryFn: async () =>
      (await api.get<Acompanhamento>(`/api/v1/campanhas/${campanhaId}/acompanhamento`)).data,
    refetchInterval: 60_000,
  })

  return (
    <section aria-labelledby="por-estacao" className="space-y-3">
      <h2 id="por-estacao" className="text-lg font-semibold text-azul-900">
        Por estação
      </h2>
      {consulta.isPending ? (
        <Carregando texto="Carregando as estações…" />
      ) : consulta.isError ? (
        <Alerta tipo="erro">{mensagemDeErro(consulta.error)}</Alerta>
      ) : consulta.data.estacoes.length === 0 ? (
        <Cartao>
          <p className="text-sm text-slate-600">Esta campanha ainda não tem estações.</p>
        </Cartao>
      ) : (
        <ol className="space-y-4">
          {consulta.data.estacoes.map((estacao) => (
            <CartaoEstacao
              key={estacao.id}
              campanhaId={campanhaId}
              estacao={estacao}
              inscritos={consulta.data.total_inscritos}
            />
          ))}
        </ol>
      )}
    </section>
  )
}

function CartaoEstacao({
  campanhaId,
  estacao,
  inscritos,
}: {
  campanhaId: number
  estacao: EstacaoAcompanhada
  inscritos: number
}) {
  const situacao = estacao.bloqueado_pela_gestao
    ? { rotulo: 'Bloqueada pela gestão', tom: 'bg-red-50 text-red-700' }
    : SITUACAO[estacao.situacao]
  const Icone =
    estacao.situacao === 'ENCERRADO'
      ? CheckCircle2
      : estacao.situacao === 'DISPONIVEL'
        ? Play
        : Lock

  return (
    <li className={`cartao p-5 ${estacao.ativa ? '' : 'opacity-60'}`}>
      <div className="flex flex-wrap items-start gap-4">
        <span
          className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${
            estacao.situacao === 'DISPONIVEL'
              ? 'bg-laranja-500 text-azul-950'
              : estacao.situacao === 'ENCERRADO'
                ? 'bg-azul-900 text-white'
                : 'bg-slate-200 text-slate-500'
          }`}
          aria-hidden
        >
          <Icone className="h-5 w-5" />
        </span>

        <div className="min-w-0 flex-1">
          <p className="text-xs font-bold uppercase tracking-wide text-laranja-700">
            Estação {estacao.ordem} ·{' '}
            {ROTULO_ATITUDE[estacao.atitude as keyof typeof ROTULO_ATITUDE] ?? estacao.atitude}
          </p>
          <h3 className="mt-0.5 text-lg font-bold text-slate-800">{estacao.nome}</h3>

          <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
            <span className={`rounded-full px-2.5 py-1 font-semibold ${situacao.tom}`}>
              {situacao.rotulo}
            </span>
            {!estacao.ativa && (
              <span className="rounded-full bg-slate-100 px-2.5 py-1 font-semibold text-slate-600">
                Estação desativada
              </span>
            )}
            {estacao.liberado_em && !estacao.bloqueado_pela_gestao && (
              <span className="inline-flex items-center gap-1.5 text-slate-600">
                <CalendarClock className="h-3.5 w-3.5" aria-hidden />
                {estacao.situacao === 'BLOQUEADO' ? 'Libera' : 'Liberada'} em{' '}
                {formatarDataHora(estacao.liberado_em)}
                {estacao.liberado_manualmente && ' (manual)'}
              </span>
            )}
            {estacao.encerra_em && (
              <span className="text-slate-600">
                · {estacao.situacao === 'ENCERRADO' ? 'Encerrada' : 'Encerra'} em{' '}
                {formatarDataHora(estacao.encerra_em)}
              </span>
            )}
          </div>

          <dl className="mt-4 grid gap-2 text-sm sm:grid-cols-4">
            <Numero rotulo="Perguntas publicadas" valor={estacao.questoes_publicadas} />
            <Numero
              rotulo="Responderam"
              valor={estacao.participantes_que_responderam}
              de={inscritos}
            />
            <Numero
              rotulo="Concluíram a estação"
              valor={estacao.participantes_que_concluiram}
              de={inscritos}
            />
            <Numero
              rotulo="Respostas recebidas"
              valor={estacao.respostas_recebidas}
              detalhe={
                estacao.respostas_pendentes > 0
                  ? `${estacao.respostas_pendentes} a avaliar`
                  : undefined
              }
            />
          </dl>

          <div className="mt-4 flex flex-wrap gap-2">
            <Link to={`/gestao/campanhas/${campanhaId}/questoes`}>
              <Botao
                variante="contorno"
                iconeEsquerda={<ListChecks className="h-4 w-4" aria-hidden />}
              >
                Perguntas
              </Botao>
            </Link>
            <Link to="/gestao/desafios">
              <Botao
                variante="contorno"
                iconeEsquerda={<PlayCircle className="h-4 w-4" aria-hidden />}
              >
                Testar como colaborador
              </Botao>
            </Link>
            <Link to="/gestao/respostas">
              <Botao variante="contorno" iconeEsquerda={<Inbox className="h-4 w-4" aria-hidden />}>
                Respostas e resultados
              </Botao>
            </Link>
          </div>
        </div>
      </div>
    </li>
  )
}

function Numero({
  rotulo,
  valor,
  de,
  detalhe,
}: {
  rotulo: string
  valor: number
  de?: number
  detalhe?: string
}) {
  return (
    <div className="rounded-lg bg-slate-50 px-3 py-2">
      <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
        {rotulo}
      </dt>
      <dd className="mt-0.5 font-bold text-azul-900">
        {valor}
        {de !== undefined && <span className="font-normal text-slate-500"> de {de}</span>}
        {detalhe && <span className="block text-xs font-semibold text-laranja-700">{detalhe}</span>}
      </dd>
    </div>
  )
}
