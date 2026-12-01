import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { CheckCircle2, Clock, HelpCircle, PenLine, Trophy, XCircle } from 'lucide-react'
import { Alerta, Carregando, Cartao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { formatarDataHora, formatarPontos } from '@/lib/formato'
import { ROTULO_ORIGEM_PONTO } from '@/lib/rotulos'
import type { ExtratoPontuacao } from '@/lib/tipos'

export default function HistoricoPontuacao() {
  const extrato = useQuery({
    queryKey: ['extrato-pontuacao'],
    queryFn: async () =>
      (await api.get<ExtratoPontuacao>('/api/v1/jornada/pontuacao')).data,
    retry: (tentativas, erro) =>
      axios.isAxiosError(erro) && erro.response?.status === 404 ? false : tentativas < 1,
  })

  if (extrato.isPending) return <Carregando texto="Carregando seu histórico…" />

  if (extrato.isError) {
    const semCampanha =
      axios.isAxiosError(extrato.error) && extrato.error.response?.status === 404
    return (
      <Alerta tipo={semCampanha ? 'info' : 'erro'}>{mensagemDeErro(extrato.error)}</Alerta>
    )
  }

  const dados = extrato.data

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-azul-900">Histórico de pontuação</h1>

      <div className="grid gap-4 sm:grid-cols-3">
        <Cartao>
          <p className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            <Trophy className="h-4 w-4 text-laranja-500" aria-hidden />
            Confirmados
          </p>
          <p className="mt-1 text-3xl font-bold text-azul-900">
            {formatarPontos(dados.pontos_confirmados)}
          </p>
          <p className="mt-1 text-xs text-slate-500">Pontos que contam no ranking.</p>
        </Cartao>

        <Cartao>
          <p className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            <HelpCircle className="h-4 w-4 text-azul-600" aria-hidden />
            Aguardando avaliação
          </p>
          <p className="mt-1 text-3xl font-bold text-slate-700">{dados.itens_pendentes}</p>
          <p className="mt-1 text-xs text-slate-500">
            Até {formatarPontos(dados.pontos_possiveis_pendentes)} pontos possíveis. Não entram
            no ranking enquanto não forem avaliados.
          </p>
        </Cartao>

        <Cartao>
          <p className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            <Clock className="h-4 w-4 text-slate-400" aria-hidden />
            Perdidos por atraso
          </p>
          <p className="mt-1 text-3xl font-bold text-slate-700">
            {formatarPontos(dados.pontos_perdidos_atraso)}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Diferença entre o que você acertou e o que recebeu.
          </p>
        </Cartao>
      </div>

      {/* ---------------------------------------------------------------- */}
      <Cartao>
        <h2 className="text-lg font-bold text-azul-900">Suas respostas</h2>

        {dados.respostas.length === 0 ? (
          <p className="py-8 text-center text-sm text-slate-500">
            Você ainda não respondeu nenhum desafio.
          </p>
        ) : (
          <ul className="mt-4 divide-y divide-slate-200">
            {dados.respostas.map((resposta) => {
              // Uma descritiva avaliada não é "certa" nem "errada": ela recebe
              // uma nota. Marcá-la com um X diria ao colaborador que errou.
              const semJulgamento = resposta.correta === null
              const Icone = resposta.avaliacao_pendente
                ? HelpCircle
                : semJulgamento
                  ? PenLine
                  : resposta.correta
                    ? CheckCircle2
                    : XCircle
              const cor = resposta.avaliacao_pendente
                ? 'text-azul-600'
                : semJulgamento
                  ? 'text-azul-700'
                  : resposta.correta
                    ? 'text-emerald-600'
                    : 'text-slate-400'

              return (
                <li key={resposta.questao_id} className="flex flex-wrap gap-3 py-4">
                  <Icone className={`mt-0.5 h-5 w-5 shrink-0 ${cor}`} aria-hidden />

                  <div className="min-w-0 flex-1">
                    <p className="font-semibold text-slate-800">{resposta.questao}</p>
                    <p className="text-xs text-slate-500">
                      {resposta.estacao && `${resposta.estacao} · `}
                      {formatarDataHora(resposta.enviado_em)}
                    </p>

                    {resposta.dias_atraso > 0 && (
                      <p className="mt-1 text-xs text-laranja-700">
                        {resposta.dias_atraso} dia(s) de atraso: de{' '}
                        {formatarPontos(resposta.pontuacao_bruta)} para{' '}
                        {formatarPontos(resposta.pontuacao_final)} pontos.
                      </p>
                    )}

                    {resposta.feedback_avaliador && (
                      <p className="mt-1 text-xs text-slate-600">
                        Gestor: {resposta.feedback_avaliador}
                      </p>
                    )}
                  </div>

                  <div className="shrink-0 text-right">
                    {resposta.avaliacao_pendente ? (
                      <span className="rounded-full bg-azul-50 px-2.5 py-1 text-[11px] font-semibold text-azul-900">
                        Em avaliação
                      </span>
                    ) : (
                      <>
                        <p className="font-bold text-azul-900">
                          {formatarPontos(resposta.pontuacao_final)}
                        </p>
                        <p className="text-xs text-slate-500">
                          de {formatarPontos(resposta.pontuacao_maxima)}
                        </p>
                      </>
                    )}
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </Cartao>

      {/* ---------------------------------------------------------------- */}
      {dados.lancamentos.length > 0 && (
        <Cartao>
          <h2 className="text-lg font-bold text-azul-900">Lançamentos</h2>
          <p className="mt-1 text-sm text-slate-600">
            Cada linha é um lançamento de pontos. Correções entram como ajuste, sem apagar o
            lançamento original.
          </p>

          <ul className="mt-4 divide-y divide-slate-200">
            {dados.lancamentos.map((lancamento) => (
              <li key={lancamento.id} className="flex flex-wrap items-center gap-3 py-3">
                <span className="rounded-full bg-slate-100 px-2.5 py-1 text-[11px] font-semibold text-slate-600">
                  {ROTULO_ORIGEM_PONTO[lancamento.origem]}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm text-slate-700">{lancamento.descricao}</p>
                  {lancamento.observacao && (
                    <p className="truncate text-xs text-slate-500">{lancamento.observacao}</p>
                  )}
                  <p className="text-xs text-slate-400">
                    {formatarDataHora(lancamento.criado_em)}
                  </p>
                </div>
                <span
                  className={`shrink-0 font-bold ${
                    Number(lancamento.pontos) < 0 ? 'text-red-600' : 'text-emerald-700'
                  }`}
                >
                  {Number(lancamento.pontos) > 0 ? '+' : ''}
                  {formatarPontos(lancamento.pontos)}
                </span>
              </li>
            ))}
          </ul>
        </Cartao>
      )}
    </div>
  )
}
