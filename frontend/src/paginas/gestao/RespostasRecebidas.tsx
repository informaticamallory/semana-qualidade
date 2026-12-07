import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ChevronLeft, ChevronRight, Lightbulb, RotateCcw, Search, Star } from 'lucide-react'
import { useEffect, useId, useMemo, useState, type ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Modal } from '@/componentes/Modal'
import { ComCampanhaEmFoco } from '@/componentes/SeletorCampanha'
import { Alerta, Botao, Campo, Carregando, Cartao, Selecao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { formatarDataHora, formatarPontos } from '@/lib/formato'
import { ROTULO_TIPO_QUESTAO } from '@/lib/rotulos'
import { TIPOS_DE_JOGO } from '@/componentes/jogos/JogoDaEstacao'
import { ListaAvaliacoes } from '@/paginas/gestao/Avaliacoes'
import type {
  Estacao,
  LinhaParticipacao,
  LinhaRespostas,
  Pagina,
  RespostaPendente,
  RespostaRecebida,
  SituacaoJornada,
  SugestaoGestor,
  TentativaNaEstacao,
} from '@/lib/tipos'

const TAMANHO = 25

type Aba = 'pessoas' | 'perguntas' | 'avaliar' | 'todas'

const ABAS: { codigo: Aba; rotulo: string }[] = [
  { codigo: 'pessoas', rotulo: 'Por pessoa' },
  { codigo: 'perguntas', rotulo: 'Por pergunta' },
  { codigo: 'avaliar', rotulo: 'A avaliar' },
  { codigo: 'todas', rotulo: 'Todas as respostas' },
]

const SITUACOES: Record<string, string> = {
  PENDENTE: 'Aguardando avaliação',
  CORRETA: 'Correta',
  INCORRETA: 'Incorreta',
  AVALIADA: 'Avaliada pelo gestor',
}

const SITUACAO_JORNADA: Record<SituacaoJornada, { rotulo: string; tom: string }> = {
  NAO_INICIADA: { rotulo: 'Não iniciou', tom: 'bg-slate-100 text-slate-600' },
  EM_ANDAMENTO: { rotulo: 'Em andamento', tom: 'bg-amarelo-50 text-amarelo-900' },
  CONCLUIDA: { rotulo: 'Concluiu', tom: 'bg-emerald-50 text-emerald-700' },
}

function situacaoDa(resposta: RespostaRecebida): { rotulo: string; tom: string } {
  // Jogo não tem certo ou errado: vale o resultado e os pontos.
  if (TIPOS_DE_JOGO.has(resposta.tipo)) return { rotulo: 'Jogo', tom: 'bg-azul-50 text-azul-900' }
  if (resposta.avaliacao_pendente) {
    return { rotulo: 'Aguardando nota', tom: 'bg-amarelo-50 text-amarelo-900' }
  }
  if (resposta.correta === true) return { rotulo: 'Correta', tom: 'bg-emerald-50 text-emerald-700' }
  if (resposta.correta === false) return { rotulo: 'Incorreta', tom: 'bg-red-50 text-red-700' }
  return { rotulo: 'Avaliada', tom: 'bg-azul-50 text-azul-900' }
}

function Etiqueta({ tom, children }: { tom: string; children: ReactNode }) {
  return (
    <span className={`shrink-0 rounded-full px-2.5 py-1 text-[11px] font-semibold ${tom}`}>
      {children}
    </span>
  )
}

/**
 * Respostas da campanha, em quatro jeitos de olhar:
 * por pessoa (a jornada inteira de cada um), por pergunta (números e quem
 * respondeu o quê), as abertas que esperam nota e a lista completa.
 */
export default function RespostasRecebidas() {
  return (
    <ComCampanhaEmFoco titulo="Respostas">
      {(campanhaId) => <PainelRespostas key={campanhaId} campanhaId={campanhaId} />}
    </ComCampanhaEmFoco>
  )
}

function PainelRespostas({ campanhaId }: { campanhaId: number }) {
  const [parametros, setParametros] = useSearchParams()
  const aba = (ABAS.some((item) => item.codigo === parametros.get('aba'))
    ? parametros.get('aba')
    : 'pessoas') as Aba

  function escolherAba(nova: Aba) {
    const proximos = new URLSearchParams(parametros)
    proximos.set('aba', nova)
    setParametros(proximos, { replace: true })
  }

  const pendentes = useQuery({
    queryKey: ['campanha', campanhaId, 'pendentes'],
    queryFn: async () =>
      (await api.get<RespostaPendente[]>(`/api/v1/campanhas/${campanhaId}/pontuacao/pendentes`))
        .data,
  })

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-azul-900">Respostas</h1>
        <p className="mt-1 text-sm text-slate-600">
          O que cada pessoa respondeu, os resultados dos jogos e as respostas abertas que esperam
          a sua nota.
        </p>
      </div>

      <div role="group" aria-label="Como ver as respostas" className="flex flex-wrap gap-2">
        {ABAS.map((item) => {
          const total = item.codigo === 'avaliar' ? (pendentes.data?.length ?? 0) : null
          return (
            <button
              key={item.codigo}
              type="button"
              aria-pressed={aba === item.codigo}
              onClick={() => escolherAba(item.codigo)}
              className={`inline-flex min-h-11 items-center gap-2 rounded-xl px-4 text-sm font-semibold transition-colors ${
                aba === item.codigo
                  ? 'bg-azul-900 text-white'
                  : 'bg-white text-slate-600 hover:bg-slate-100'
              }`}
            >
              {item.rotulo}
              {total !== null && total > 0 && (
                <span className="rounded-full bg-laranja-500 px-2 py-0.5 text-xs text-azul-950">
                  {total}
                </span>
              )}
            </button>
          )
        })}
      </div>

      {aba === 'pessoas' && <PorPessoa campanhaId={campanhaId} />}
      {aba === 'perguntas' && <PorPergunta campanhaId={campanhaId} />}
      {aba === 'avaliar' && <ListaAvaliacoes campanhaId={campanhaId} />}
      {aba === 'todas' && <TodasAsRespostas campanhaId={campanhaId} />}
    </div>
  )
}

// --------------------------------------------------------------------------
// Uma resposta (usada na jornada da pessoa, na pergunta e na lista completa)
// --------------------------------------------------------------------------
function LinhaResposta({
  resposta,
  mostrarPessoa = true,
  mostrarPergunta = true,
}: {
  resposta: RespostaRecebida
  mostrarPessoa?: boolean
  mostrarPergunta?: boolean
}) {
  const { rotulo, tom } = situacaoDa(resposta)
  return (
    <li className="space-y-1.5 py-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          {mostrarPessoa && (
            <p className="font-semibold text-slate-800">{resposta.nome_completo}</p>
          )}
          {mostrarPergunta && (
            <p className={mostrarPessoa ? 'text-sm text-slate-700' : 'font-semibold text-slate-800'}>
              {resposta.questao}
              <span className="font-normal text-slate-500">
                {' '}
                · {ROTULO_TIPO_QUESTAO[resposta.tipo]}
              </span>
            </p>
          )}
          <p className="text-xs text-slate-500">
            {mostrarPessoa && `Matrícula ${resposta.matricula}`}
            {mostrarPessoa && resposta.setor && ` · ${resposta.setor}`}
            {mostrarPessoa ? ' · ' : ''}
            {formatarDataHora(resposta.enviado_em)}
            {resposta.dias_atraso > 0 && ` · ${resposta.dias_atraso} dia(s) de atraso`}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Etiqueta tom={tom}>{rotulo}</Etiqueta>
          <span className="w-24 text-right text-sm font-bold text-azul-900">
            {resposta.avaliacao_pendente
              ? `até ${formatarPontos(resposta.pontuacao_maxima)}`
              : `${formatarPontos(resposta.pontuacao_final)} / ${formatarPontos(resposta.pontuacao_maxima)}`}
          </span>
        </div>
      </div>
      <p className="whitespace-pre-line rounded-xl bg-slate-50 px-3 py-2 text-sm text-slate-700">
        {resposta.resumo}
      </p>
    </li>
  )
}

// --------------------------------------------------------------------------
// Por pessoa
// --------------------------------------------------------------------------
function PorPessoa({ campanhaId }: { campanhaId: number }) {
  const [busca, setBusca] = useState('')
  const [situacao, setSituacao] = useState<SituacaoJornada | ''>('')
  const [area, setArea] = useState('')
  const [aberta, setAberta] = useState<LinhaParticipacao | null>(null)

  const pessoas = useQuery({
    queryKey: ['campanha', campanhaId, 'participacao'],
    queryFn: async () =>
      (
        await api.get<LinhaParticipacao[]>(
          `/api/v1/campanhas/${campanhaId}/relatorios/participacao`,
        )
      ).data,
  })

  const lista = pessoas.data ?? []
  const areas = useMemo(
    () => [...new Set(lista.map((item) => item.area ?? 'Sem área'))].sort(),
    [lista],
  )
  const termo = busca.trim().toLowerCase()
  const visiveis = lista
    .filter((item) => !situacao || item.situacao === situacao)
    .filter((item) => !area || (item.area ?? 'Sem área') === area)
    .filter(
      (item) =>
        !termo ||
        item.nome_completo.toLowerCase().includes(termo) ||
        item.matricula.toLowerCase().includes(termo),
    )

  return (
    <>
      <Cartao className="grid gap-3 py-4 sm:grid-cols-[1fr_12rem_12rem] sm:items-end">
        <div className="relative">
          <Campo
            rotulo="Buscar pessoa"
            value={busca}
            onChange={(evento) => setBusca(evento.target.value)}
            placeholder="Nome ou matrícula"
            className="pl-10"
          />
          <Search
            className="pointer-events-none absolute bottom-3.5 left-3.5 h-4 w-4 text-slate-400"
            aria-hidden
          />
        </div>
        <Selecao
          rotulo="Situação"
          value={situacao}
          onChange={(evento) => setSituacao(evento.target.value as SituacaoJornada | '')}
        >
          <option value="">Todas</option>
          {Object.entries(SITUACAO_JORNADA).map(([codigo, item]) => (
            <option key={codigo} value={codigo}>
              {item.rotulo}
            </option>
          ))}
        </Selecao>
        <Selecao rotulo="Área" value={area} onChange={(evento) => setArea(evento.target.value)}>
          <option value="">Todas</option>
          {areas.map((nome) => (
            <option key={nome} value={nome}>
              {nome}
            </option>
          ))}
        </Selecao>
      </Cartao>

      {pessoas.isPending ? (
        <Carregando texto="Carregando pessoas…" />
      ) : pessoas.isError ? (
        <Alerta tipo="erro">{mensagemDeErro(pessoas.error)}</Alerta>
      ) : (
        <>
          <p className="text-sm text-slate-600">
            {visiveis.length} de {lista.length} pessoa(s)
          </p>
          <Cartao className="!p-0">
            {visiveis.length === 0 ? (
              <p className="px-5 py-10 text-center text-sm text-slate-500">
                Ninguém com esses filtros.
              </p>
            ) : (
              <ul className="divide-y divide-slate-200">
                {visiveis.map((pessoa) => {
                  const estado = SITUACAO_JORNADA[pessoa.situacao]
                  return (
                    <li key={pessoa.usuario_id}>
                      <button
                        type="button"
                        onClick={() => setAberta(pessoa)}
                        className="flex w-full flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3.5 text-left transition-colors hover:bg-slate-50 sm:px-5"
                      >
                        <div className="min-w-[12rem] flex-1">
                          <p className="font-semibold text-slate-900">{pessoa.nome_completo}</p>
                          <p className="text-xs text-slate-500">
                            {[`Matrícula ${pessoa.matricula}`, pessoa.setor, pessoa.area]
                              .filter(Boolean)
                              .join(' · ')}
                          </p>
                        </div>
                        <Etiqueta tom={estado.tom}>{estado.rotulo}</Etiqueta>
                        <span className="w-24 whitespace-nowrap text-right text-sm text-slate-600">
                          {pessoa.estacoes_concluidas}/{pessoa.total_estacoes} estações
                        </span>
                        <span className="w-20 whitespace-nowrap text-right font-bold text-azul-900">
                          {formatarPontos(pessoa.pontos)} pts
                        </span>
                      </button>
                    </li>
                  )
                })}
              </ul>
            )}
          </Cartao>
        </>
      )}

      {aberta && (
        <Modal
          titulo={aberta.nome_completo}
          aoFechar={() => setAberta(null)}
          largura="lg"
        >
          {/* Da lista recarregada: depois de recomeçar uma estação, pontos e
              situação mudam com a ficha ainda aberta. */}
          <JornadaDaPessoa
            campanhaId={campanhaId}
            pessoa={lista.find((item) => item.usuario_id === aberta.usuario_id) ?? aberta}
          />
        </Modal>
      )}
    </>
  )
}

function JornadaDaPessoa({
  campanhaId,
  pessoa,
}: {
  campanhaId: number
  pessoa: LinhaParticipacao
}) {
  const estacoes = useQuery({
    queryKey: ['campanha', campanhaId, 'estacoes'],
    queryFn: async () =>
      (await api.get<Estacao[]>(`/api/v1/campanhas/${campanhaId}/estacoes`)).data,
  })
  const respostas = useQuery({
    queryKey: ['campanha', campanhaId, 'respostas', { usuario: pessoa.usuario_id }],
    queryFn: async () =>
      (
        await api.get<Pagina<RespostaRecebida>>(`/api/v1/campanhas/${campanhaId}/respostas`, {
          params: { usuario_id: pessoa.usuario_id, tamanho: 100 },
        })
      ).data,
  })
  const ideias = useQuery({
    queryKey: ['campanha', campanhaId, 'sugestoes', { usuario: pessoa.usuario_id }],
    queryFn: async () =>
      (
        await api.get<SugestaoGestor[]>(`/api/v1/campanhas/${campanhaId}/sugestoes`, {
          params: { usuario_id: pessoa.usuario_id },
        })
      ).data,
  })
  // A gestão (Superadmin e Gestor) vê as partidas e pode recomeçar; o
  // servidor confere.
  const { ehGestao } = useAuth()
  const [aviso, setAviso] = useState<string | null>(null)
  const tentativas = useQuery({
    enabled: ehGestao,
    queryKey: ['campanha', campanhaId, 'tentativas', pessoa.usuario_id],
    queryFn: async () =>
      (
        await api.get<TentativaNaEstacao[]>(
          `/api/v1/campanhas/${campanhaId}/participantes/${pessoa.usuario_id}/estacoes`,
        )
      ).data,
  })

  if (respostas.isPending || estacoes.isPending) return <Carregando texto="Carregando a jornada…" />
  if (respostas.isError) return <Alerta tipo="erro">{mensagemDeErro(respostas.error)}</Alerta>

  const estado = SITUACAO_JORNADA[pessoa.situacao]
  const porEstacao = (estacoes.data ?? []).map((estacao) => ({
    estacao,
    itens: respostas.data.itens
      .filter((item) => item.estacao === estacao.nome)
      .sort((a, b) => a.enviado_em.localeCompare(b.enviado_em)),
    tentativa: tentativas.data?.find((item) => item.estacao_id === estacao.id),
  }))

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600">
        <span>
          {[`Matrícula ${pessoa.matricula}`, pessoa.setor, pessoa.area, pessoa.turno]
            .filter(Boolean)
            .join(' · ')}
        </span>
        <Etiqueta tom={estado.tom}>{estado.rotulo}</Etiqueta>
        <span className="font-bold text-azul-900">{formatarPontos(pessoa.pontos)} pontos</span>
      </div>

      {aviso && <Alerta tipo="sucesso">{aviso}</Alerta>}

      {porEstacao.map(({ estacao, itens, tentativa }) => (
        <section key={estacao.id}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-azul-900">
              {estacao.ordem}. {estacao.nome}
            </h3>
            {tentativa && (tentativa.pode_recomecar || tentativa.iniciada_em) && (
              <RecomecarEstacao
                campanhaId={campanhaId}
                pessoa={pessoa}
                tentativa={tentativa}
                aoRecomecar={setAviso}
              />
            )}
          </div>
          {itens.length === 0 ? (
            <p className="mt-1 text-sm text-slate-400">
              {tentativa?.iniciada_em
                ? `Começou em ${formatarDataHora(tentativa.iniciada_em)} e não respondeu.`
                : 'Ainda não respondeu.'}
            </p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {itens.map((resposta) => (
                <LinhaResposta key={resposta.resposta_id} resposta={resposta} mostrarPessoa={false} />
              ))}
            </ul>
          )}
        </section>
      ))}

      <section>
        <h3 className="flex items-center gap-1.5 text-sm font-bold text-azul-900">
          <Lightbulb className="h-4 w-4" aria-hidden />
          Ideia que Vale
        </h3>
        {!ideias.data?.length ? (
          <p className="mt-1 text-sm text-slate-400">Não enviou ideia.</p>
        ) : (
          <ul className="mt-2 space-y-2">
            {ideias.data.map((ideia) => (
              <li key={ideia.id} className="rounded-xl bg-slate-50 px-3 py-2 text-sm text-slate-700">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold">{ideia.onde ?? 'Ideia'}</span>
                  <span className="flex items-center gap-2 text-xs font-semibold">
                    {ideia.destaque && (
                      <span className="inline-flex items-center gap-1 text-laranja-700">
                        <Star className="h-3.5 w-3.5" aria-hidden /> Escolhida
                      </span>
                    )}
                    {ideia.avaliado_em
                      ? `Nota ${formatarPontos(ideia.nota_original)}`
                      : 'A avaliar'}
                  </span>
                </div>
                <p className="mt-1 line-clamp-3">{ideia.descricao}</p>
              </li>
            ))}
            <li>
              <Link
                to={`/gestao/ideias?campanha=${campanhaId}`}
                className="text-sm font-semibold text-azul-900 underline"
              >
                Avaliar na tela de Ideias
              </Link>
            </li>
          </ul>
        )}
      </section>
    </div>
  )
}

/** "A partida sai…" ou "A partida, 1 resposta e 10 pontos … saem…". */
function oQueSai(tentativa: TentativaNaEstacao): string {
  const partes = ['A partida']
  if (tentativa.respostas > 0) {
    partes.push(`${tentativa.respostas} ${tentativa.respostas === 1 ? 'resposta' : 'respostas'}`)
  }
  const pontos = Number(tentativa.pontos)
  if (pontos > 0) {
    partes.push(`${formatarPontos(tentativa.pontos)} ${pontos === 1 ? 'ponto' : 'pontos'}`)
  }
  const lista =
    partes.length === 1
      ? partes[0]
      : `${partes.slice(0, -1).join(', ')} e ${partes[partes.length - 1]}`
  return `${lista} desta estação ${partes.length === 1 ? 'sai' : 'saem'} da jornada e do ranking.`
}

/**
 * Recomeçar a estação de uma pessoa — gestão (Superadmin e Gestor da
 * Qualidade, pedido de 07/12/2026). É a saída para quem
 * clicou sem querer e perdeu a partida única. Pede motivo e explica o efeito
 * antes; a tentativa anterior fica no Histórico Administrativo.
 */
function RecomecarEstacao({
  campanhaId,
  pessoa,
  tentativa,
  aoRecomecar,
}: {
  campanhaId: number
  pessoa: LinhaParticipacao
  tentativa: TentativaNaEstacao
  aoRecomecar: (mensagem: string) => void
}) {
  const clienteQuery = useQueryClient()
  const [aberto, setAberto] = useState(false)
  const [motivo, setMotivo] = useState('')
  const idMotivo = useId()

  const recomecar = useMutation({
    mutationFn: async () =>
      (
        await api.post<{ mensagem: string }>(
          `/api/v1/campanhas/${campanhaId}/participantes/${pessoa.usuario_id}/estacoes/${tentativa.estacao_id}/recomecar`,
          { motivo: motivo.trim() },
        )
      ).data,
    onSuccess: (dados) => {
      setAberto(false)
      setMotivo('')
      aoRecomecar(dados.mensagem)
      // Respostas, participação, pontos e a própria lista de partidas.
      void clienteQuery.invalidateQueries({ queryKey: ['campanha', campanhaId] })
    },
  })

  const motivoValido = motivo.trim().length >= 5

  return (
    <>
      <Botao
        type="button"
        variante="contorno"
        className="!min-h-9 !px-3 text-xs"
        iconeEsquerda={<RotateCcw className="h-3.5 w-3.5" aria-hidden />}
        disabled={!tentativa.pode_recomecar || aberto}
        title={tentativa.bloqueio ?? 'Apagar esta partida para a pessoa jogar de novo'}
        onClick={() => {
          recomecar.reset()
          setAberto(true)
        }}
      >
        Recomeçar
      </Botao>
      {aberto && (
        <div className="basis-full space-y-3 rounded-xl border border-amarelo-300 bg-amarelo-50 p-4 text-sm text-slate-700">
          <p className="font-bold text-azul-900">
            Recomeçar {tentativa.nome} para {pessoa.nome_completo}?
          </p>
          <ul className="list-disc space-y-1 pl-5">
            <li>{oQueSai(tentativa)}</li>
            <li>A pessoa joga de novo, do começo, e recebe um aviso. Vale a nova partida.</li>
            <li>A Ideia que Vale, se houver, não é apagada.</li>
            <li>A tentativa anterior fica guardada no Histórico Administrativo.</li>
          </ul>
          <div>
            <label className="rotulo" htmlFor={idMotivo}>
              Motivo
            </label>
            <textarea
              id={idMotivo}
              value={motivo}
              onChange={(evento) => setMotivo(evento.target.value)}
              maxLength={500}
              rows={2}
              placeholder="Ex.: clicou sem querer e saiu da estação."
              className="w-full rounded-xl border border-slate-300 bg-white px-4 py-2 text-base text-slate-900 placeholder:text-slate-400 focus:border-laranja-500"
            />
            <p className="mt-1 text-xs text-slate-500">Pelo menos 5 caracteres.</p>
          </div>
          {recomecar.isError && <Alerta tipo="erro">{mensagemDeErro(recomecar.error)}</Alerta>}
          <div className="flex flex-wrap justify-end gap-2">
            <Botao
              type="button"
              variante="contorno"
              onClick={() => setAberto(false)}
              disabled={recomecar.isPending}
            >
              Cancelar
            </Botao>
            <Botao
              type="button"
              onClick={() => recomecar.mutate()}
              disabled={!motivoValido}
              carregando={recomecar.isPending}
            >
              Recomeçar estação
            </Botao>
          </div>
        </div>
      )}
    </>
  )
}

// --------------------------------------------------------------------------
// Por pergunta
// --------------------------------------------------------------------------
function PorPergunta({ campanhaId }: { campanhaId: number }) {
  const [aberta, setAberta] = useState<LinhaRespostas | null>(null)
  const perguntas = useQuery({
    queryKey: ['campanha', campanhaId, 'relatorio-respostas'],
    queryFn: async () =>
      (
        await api.get<LinhaRespostas[]>(`/api/v1/campanhas/${campanhaId}/relatorios/respostas`)
      ).data,
  })

  if (perguntas.isPending) return <Carregando texto="Carregando perguntas…" />
  if (perguntas.isError) return <Alerta tipo="erro">{mensagemDeErro(perguntas.error)}</Alerta>

  return (
    <>
      <Cartao className="!p-0">
        {perguntas.data.length === 0 ? (
          <p className="px-5 py-10 text-center text-sm text-slate-500">
            Nenhuma pergunta publicada nesta campanha.
          </p>
        ) : (
          <ul className="divide-y divide-slate-200">
            {perguntas.data.map((pergunta) => (
              <li key={pergunta.questao_id}>
                <button
                  type="button"
                  onClick={() => setAberta(pergunta)}
                  className="flex w-full flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3.5 text-left transition-colors hover:bg-slate-50 sm:px-5"
                >
                  <div className="min-w-[12rem] flex-1">
                    <p className="font-semibold text-slate-900">{pergunta.questao}</p>
                    <p className="text-xs text-slate-500">
                      {[pergunta.estacao, ROTULO_TIPO_QUESTAO[pergunta.tipo]]
                        .filter(Boolean)
                        .join(' · ')}
                    </p>
                  </div>
                  <span className="w-28 text-right text-sm text-slate-600">
                    {pergunta.total_respostas} resposta(s)
                  </span>
                  <span className="w-28 text-right text-sm font-bold text-azul-900">
                    {pergunta.percentual_acerto === null || TIPOS_DE_JOGO.has(pergunta.tipo)
                      ? `média ${formatarPontos(pergunta.media_pontos)} pts`
                      : `${pergunta.percentual_acerto}% de acerto`}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </Cartao>

      {aberta && (
        <Modal titulo={aberta.questao} aoFechar={() => setAberta(null)} largura="lg">
          <RespostasDaPergunta campanhaId={campanhaId} pergunta={aberta} />
        </Modal>
      )}
    </>
  )
}

function RespostasDaPergunta({
  campanhaId,
  pergunta,
}: {
  campanhaId: number
  pergunta: LinhaRespostas
}) {
  const respostas = useQuery({
    queryKey: ['campanha', campanhaId, 'respostas', { questao: pergunta.questao_id }],
    queryFn: async () =>
      (
        await api.get<Pagina<RespostaRecebida>>(`/api/v1/campanhas/${campanhaId}/respostas`, {
          params: { questao_id: pergunta.questao_id, tamanho: 100 },
        })
      ).data,
  })

  return (
    <div className="space-y-4">
      {pergunta.alternativas.length > 0 && (
        <ul className="space-y-1.5">
          {pergunta.alternativas.map((alternativa) => (
            <li key={alternativa.texto} className="text-sm">
              <div className="flex justify-between gap-3">
                <span className={alternativa.correta ? 'font-semibold text-emerald-700' : 'text-slate-700'}>
                  {alternativa.correta ? '✓ ' : ''}
                  {alternativa.texto}
                </span>
                <span className="shrink-0 text-slate-500">
                  {alternativa.escolhas} · {alternativa.percentual}%
                </span>
              </div>
              <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-slate-100">
                <div
                  className={`h-full rounded-full ${alternativa.correta ? 'bg-emerald-500' : 'bg-slate-400'}`}
                  style={{ width: `${alternativa.percentual}%` }}
                />
              </div>
            </li>
          ))}
        </ul>
      )}

      <div>
        <h3 className="text-sm font-bold text-azul-900">Quem respondeu</h3>
        {respostas.isPending ? (
          <Carregando texto="Carregando respostas…" />
        ) : respostas.isError ? (
          <Alerta tipo="erro">{mensagemDeErro(respostas.error)}</Alerta>
        ) : respostas.data.itens.length === 0 ? (
          <p className="mt-1 text-sm text-slate-400">Ninguém respondeu ainda.</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {respostas.data.itens.map((resposta) => (
              <LinhaResposta key={resposta.resposta_id} resposta={resposta} mostrarPergunta={false} />
            ))}
          </ul>
        )}
        {respostas.data && respostas.data.total > respostas.data.itens.length && (
          <p className="mt-2 text-xs text-slate-500">
            Mostrando {respostas.data.itens.length} de {respostas.data.total}. Use a aba “Todas as
            respostas” para ver o restante.
          </p>
        )}
      </div>
    </div>
  )
}

// --------------------------------------------------------------------------
// Todas as respostas (lista com filtros)
// --------------------------------------------------------------------------
function TodasAsRespostas({ campanhaId }: { campanhaId: number }) {
  const [estacaoId, setEstacaoId] = useState('')
  const [situacao, setSituacao] = useState('')
  const [busca, setBusca] = useState('')
  const [termo, setTermo] = useState('')
  const [pagina, setPagina] = useState(1)

  // Espera o usuário parar de digitar antes de consultar.
  useEffect(() => {
    const temporizador = window.setTimeout(() => setTermo(busca.trim()), 300)
    return () => window.clearTimeout(temporizador)
  }, [busca])

  // Mudar um filtro volta para a primeira página.
  useEffect(() => setPagina(1), [estacaoId, situacao, termo])

  const estacoes = useQuery({
    queryKey: ['campanha', campanhaId, 'estacoes'],
    queryFn: async () =>
      (await api.get<Estacao[]>(`/api/v1/campanhas/${campanhaId}/estacoes`)).data,
  })

  const respostas = useQuery({
    queryKey: ['campanha', campanhaId, 'respostas', { estacaoId, situacao, termo, pagina }],
    queryFn: async () =>
      (
        await api.get<Pagina<RespostaRecebida>>(`/api/v1/campanhas/${campanhaId}/respostas`, {
          params: {
            estacao_id: estacaoId || undefined,
            situacao: situacao || undefined,
            busca: termo || undefined,
            pagina,
            tamanho: TAMANHO,
          },
        })
      ).data,
    placeholderData: (anterior) => anterior,
  })

  const totalPaginas = respostas.data ? Math.max(1, Math.ceil(respostas.data.total / TAMANHO)) : 1

  return (
    <>
      <Cartao className="grid gap-4 py-4 sm:grid-cols-3">
        <Campo
          rotulo="Participante"
          type="search"
          value={busca}
          onChange={(evento) => setBusca(evento.target.value)}
          placeholder="Nome ou matrícula"
          autoComplete="off"
        />
        <Selecao
          rotulo="Estação"
          value={estacaoId}
          onChange={(evento) => setEstacaoId(evento.target.value)}
        >
          <option value="">Todas as estações</option>
          {estacoes.data?.map((estacao) => (
            <option key={estacao.id} value={estacao.id}>
              {estacao.ordem}. {estacao.nome}
            </option>
          ))}
        </Selecao>
        <Selecao
          rotulo="Situação"
          value={situacao}
          onChange={(evento) => setSituacao(evento.target.value)}
        >
          <option value="">Todas</option>
          {Object.entries(SITUACOES).map(([chave, rotulo]) => (
            <option key={chave} value={chave}>
              {rotulo}
            </option>
          ))}
        </Selecao>
      </Cartao>

      {respostas.isPending ? (
        <Carregando texto="Carregando respostas…" />
      ) : respostas.isError ? (
        <Alerta tipo="erro">{mensagemDeErro(respostas.error)}</Alerta>
      ) : respostas.data.itens.length === 0 ? (
        <Cartao>
          <p className="py-6 text-center text-sm text-slate-500">Nenhuma resposta com esses filtros.</p>
        </Cartao>
      ) : (
        <>
          <p className="text-sm text-slate-600">
            {respostas.data.total === 1 ? '1 resposta' : `${respostas.data.total} respostas`}
          </p>
          <Cartao className="py-1">
            <ul className="divide-y divide-slate-200">
              {respostas.data.itens.map((resposta) => (
                <LinhaResposta key={resposta.resposta_id} resposta={resposta} />
              ))}
            </ul>
          </Cartao>

          {totalPaginas > 1 && (
            <nav aria-label="Páginas" className="flex items-center justify-center gap-3">
              <Botao
                variante="sutil"
                disabled={pagina <= 1}
                onClick={() => setPagina((atual) => atual - 1)}
                iconeEsquerda={<ChevronLeft className="h-4 w-4" aria-hidden />}
              >
                Anterior
              </Botao>
              <span className="text-sm text-slate-600">
                Página {pagina} de {totalPaginas}
              </span>
              <Botao
                variante="sutil"
                disabled={pagina >= totalPaginas}
                onClick={() => setPagina((atual) => atual + 1)}
              >
                Próxima <ChevronRight className="ml-1 inline h-4 w-4" aria-hidden />
              </Botao>
            </nav>
          )}
        </>
      )}
    </>
  )
}
