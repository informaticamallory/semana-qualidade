import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import {
  BookMarked,
  CalendarClock,
  CheckCircle2,
  Clock,
  Lightbulb,
  Lock,
  PartyPopper,
  Play,
  Trophy,
} from 'lucide-react'
import { Link, Navigate } from 'react-router-dom'
import { FaixaDoTeste } from '@/componentes/AmbienteDeTeste'
import { SeloCampanha } from '@/componentes/Marca'
import { Alerta, Botao, Carregando, Cartao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { formatarData, formatarDataHora, formatarPontos } from '@/lib/formato'
import { ROTULO_ATITUDE, ROTULO_STATUS_ESTACAO, TOM_STATUS_ESTACAO } from '@/lib/rotulos'
import type { EstacaoDaJornada, MinhaCampanha } from '@/lib/tipos'

/**
 * Jornada pessoal do participante. Perfis de gestão não têm jornada: para eles
 * a consulta fica desligada (o servidor responderia 403).
 */
export function useMinhaJornada(habilitada = true) {
  return useQuery({
    queryKey: ['minha-jornada'],
    enabled: habilitada,
    queryFn: async () => (await api.get<MinhaCampanha>('/api/v1/jornada/minha')).data,
    // Sem campanha publicada a API devolve 404: é resposta esperada, não falha.
    retry: (tentativas, erro) =>
      axios.isAxiosError(erro) && erro.response?.status === 404 ? false : tentativas < 1,
  })
}

export default function MinhaJornada() {
  const { participa, ehGestao } = useAuth()
  // Gestão acompanha a jornada de todos; só joga a campanha de teste.
  if (ehGestao) return <JornadaDoTeste />
  if (!participa) return <Navigate to="/gestao/painel" replace />
  return <JornadaDoParticipante />
}

/** A gestão jogando o teste. Sem teste aberto, volta ao painel da gestão. */
function JornadaDoTeste() {
  const jornada = useMinhaJornada()
  if (jornada.isPending) return <Carregando texto="Procurando a campanha de teste…" />
  if (jornada.isError || !jornada.data.campanha.eh_teste) {
    return <Navigate to="/gestao/painel" replace />
  }
  return (
    <>
      <FaixaDoTeste />
      <JornadaDoParticipante />
    </>
  )
}

function JornadaDoParticipante() {
  const jornada = useMinhaJornada()

  if (jornada.isPending) return <Carregando texto="Carregando sua jornada…" />

  if (jornada.isError) {
    const semCampanha =
      axios.isAxiosError(jornada.error) && jornada.error.response?.status === 404
    return (
      <Alerta tipo={semCampanha ? 'info' : 'erro'} titulo={semCampanha ? 'Ainda não começou' : undefined}>
        {mensagemDeErro(jornada.error)}
      </Alerta>
    )
  }

  const dados = jornada.data

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-azul-900">Minha Jornada</h1>
        <div className="flex flex-wrap items-center gap-3">
          <Link to="/sugestoes">
            <Botao
              variante="contorno"
              iconeEsquerda={<Lightbulb className="h-4 w-4" aria-hidden />}
            >
              Sugestões
            </Botao>
          </Link>
          <Link to="/jornada/pontuacao">
            <Botao
              variante="contorno"
              iconeEsquerda={<Trophy className="h-4 w-4" aria-hidden />}
            >
              Meus pontos
            </Botao>
          </Link>
          <Link to="/passaporte">
            <Botao
              variante="contorno"
              iconeEsquerda={<BookMarked className="h-4 w-4" aria-hidden />}
            >
              Meu passaporte
            </Botao>
          </Link>
          <SeloCampanha />
        </div>
      </div>

      <Cartao>
        <p className="text-xs font-bold uppercase tracking-wide text-laranja-700">
          {dados.campanha.tema ?? 'Jornada da Qualidade'}
        </p>
        <h2 className="mt-1 text-xl font-bold text-azul-900">{dados.campanha.nome}</h2>
        <p className="mt-1 text-sm text-slate-600">
          {formatarData(dados.campanha.data_inicio)} a {formatarData(dados.campanha.data_fim)}
          {dados.dia_atual !== null && ` · Dia ${dados.dia_atual}`}
        </p>

        {dados.mensagem_inicial && (
          <p className="mt-4 text-sm leading-relaxed text-slate-700">{dados.mensagem_inicial}</p>
        )}

        <div className="mt-5">
          <div className="flex items-center justify-between text-sm">
            <span className="font-semibold text-slate-700">
              {dados.estacoes_concluidas} de {dados.total_estacoes} estações concluídas
            </span>
            <span className="font-bold text-azul-900">{dados.percentual_progresso}%</span>
          </div>
          <div
            className="mt-2 h-2.5 w-full overflow-hidden rounded-full bg-slate-200"
            role="progressbar"
            aria-valuenow={dados.percentual_progresso}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-label="Progresso da jornada"
          >
            <div
              className="h-full rounded-full bg-amarelo-400 transition-all"
              style={{ width: `${dados.percentual_progresso}%` }}
            />
          </div>
        </div>

        {dados.proxima_liberacao && !dados.jornada_concluida && (
          <p className="mt-4 inline-flex items-center gap-2 rounded-xl bg-azul-50 px-3 py-2 text-sm text-azul-900">
            <CalendarClock className="h-4 w-4 shrink-0" aria-hidden />
            Próximo desafio em {formatarDataHora(dados.proxima_liberacao)}
          </p>
        )}
      </Cartao>

      {dados.jornada_concluida && (
        <Cartao className="border-amarelo-400 bg-amarelo-400/10">
          <div className="flex items-start gap-3">
            <PartyPopper className="mt-0.5 h-6 w-6 shrink-0 text-laranja-600" aria-hidden />
            <div>
              <h2 className="text-lg font-bold text-azul-900">Jornada concluída!</h2>
              <p className="mt-1 text-sm text-slate-700">
                {dados.estacoes_concluidas} de {dados.total_estacoes} estações concluídas.
              </p>
              {dados.mensagem_final && (
                <p className="mt-3 text-sm leading-relaxed text-slate-700">
                  {dados.mensagem_final}
                </p>
              )}
            </div>
          </div>
        </Cartao>
      )}

      <ol className="space-y-4">
        {dados.estacoes.map((estacao) => (
          <CartaoEstacao key={estacao.id} estacao={estacao} />
        ))}
      </ol>
    </div>
  )
}

function CartaoEstacao({ estacao }: { estacao: EstacaoDaJornada }) {
  const bloqueada = estacao.status === 'BLOQUEADA'
  const concluida = estacao.status === 'CONCLUIDA'

  const Icone = concluida ? CheckCircle2 : bloqueada ? Lock : Play

  return (
    <li className={`cartao p-5 ${bloqueada ? 'opacity-75' : ''}`}>
      <div className="flex flex-wrap items-start gap-4">
        <span
          className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${
            concluida
              ? 'bg-azul-900 text-white'
              : bloqueada
                ? 'bg-slate-200 text-slate-500'
                : 'bg-laranja-500 text-azul-950'
          }`}
          aria-hidden
        >
          <Icone className="h-5 w-5" />
        </span>

        <div className="min-w-0 flex-1">
          <p className="text-xs font-bold uppercase tracking-wide text-laranja-700">
            Estação {String(estacao.ordem).padStart(2, '0')} · {ROTULO_ATITUDE[estacao.atitude]}
          </p>
          <h3 className="mt-0.5 text-lg font-bold text-slate-800">{estacao.nome}</h3>

          {estacao.mensagem_educativa && (
            <p className="mt-1 text-sm text-slate-600">{estacao.mensagem_educativa}</p>
          )}

          <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
            <span
              className={`rounded-full px-2.5 py-1 font-semibold ${
                TOM_STATUS_ESTACAO[estacao.status]
              }`}
            >
              {ROTULO_STATUS_ESTACAO[estacao.status]}
            </span>

            {bloqueada && estacao.liberado_em && (
              <span className="inline-flex items-center gap-1.5 text-slate-500">
                <CalendarClock className="h-3.5 w-3.5" aria-hidden />
                Libera em {formatarDataHora(estacao.liberado_em)}
              </span>
            )}
            {bloqueada && estacao.bloqueada_pela_gestao && (
              <span className="text-slate-500">
                Fechada temporariamente pela gestão da qualidade.
              </span>
            )}

            {/* Pontuação zerada significa "ainda não definida pelo gestor":
                anunciar "vale até 0 pontos" só confundiria o participante. */}
            {!bloqueada && !concluida && Number(estacao.pontuacao_maxima) > 0 && (
              <span className="text-slate-600">
                Vale até <strong>{formatarPontos(estacao.pontuacao_maxima)}</strong> pontos
              </span>
            )}

            {/* Sem desconto por atraso (regra da SDQ26), não há o que avisar. */}
            {estacao.dias_atraso > 0 && !concluida && Number(estacao.percentual_disponivel) < 100 && (
              <span className="inline-flex items-center gap-1.5 font-semibold text-laranja-700">
                <Clock className="h-3.5 w-3.5" aria-hidden />
                {estacao.dias_atraso} dia(s) de atraso · você recebe{' '}
                {estacao.percentual_disponivel}% dos pontos
              </span>
            )}

            {concluida && estacao.concluido_em && (
              <span className="text-slate-500">
                Concluída em {formatarDataHora(estacao.concluido_em)}
              </span>
            )}
          </div>

          {!bloqueada && (
            <div className="mt-4">
              <Link to={`/jornada/estacoes/${estacao.id}`}>
                <Botao variante={concluida ? 'contorno' : 'secundario'}>
                  {concluida
                    ? 'Rever o desafio'
                    : estacao.aceita_resposta
                      ? 'Fazer o desafio'
                      : 'Ver o desafio'}
                </Botao>
              </Link>
            </div>
          )}

          {!bloqueada && !concluida && !estacao.aceita_resposta && (
            <p className="mt-3 text-xs text-slate-500">
              O prazo de resposta desta estação foi encerrado.
            </p>
          )}
        </div>
      </div>
    </li>
  )
}
