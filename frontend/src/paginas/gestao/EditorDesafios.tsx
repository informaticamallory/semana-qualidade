import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  CalendarClock,
  FlaskConical,
  ListOrdered,
  Lock,
  Pencil,
  Plus,
  Timer,
  X,
} from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { TesteComoColaborador } from '@/componentes/TesteComoColaborador'
import { Alerta, Botao, Carregando, Cartao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { formatarDataHora, formatarDuracao, formatarPontos } from '@/lib/formato'
import {
  ROTULO_ATITUDE,
  ROTULO_STATUS_CONTEUDO,
  ROTULO_TIPO_QUESTAO,
  TOM_STATUS_CONTEUDO,
} from '@/lib/rotulos'
import type { CampanhaDetalhe, Estacao, QuestaoResumo } from '@/lib/tipos'

/**
 * Editor de Desafios: o desafio de cada estação visto como um todo.
 *
 * O Banco de Questões trata pergunta a pergunta; aqui o gestor vê o que cada
 * estação vai apresentar, em que ordem, quanto vale e quando abre — e testa a
 * estação inteira em sequência, como o participante vai percorrê-la.
 */
/** As perguntas de cada estação e o teste da estação inteira (tela Estações). */
export function DesafiosDaCampanha({ campanhaId }: { campanhaId: number }) {
  const [testando, setTestando] = useState<number | null>(null)

  const estacoes = useQuery({
    queryKey: ['campanha', campanhaId, 'estacoes'],
    queryFn: async () =>
      (await api.get<Estacao[]>(`/api/v1/campanhas/${campanhaId}/estacoes`)).data,
  })

  // Para o aviso de atraso: a campanha pode ter desligado a resposta
  // atrasada para todas as estações (vale campanha E desafio, calendario.py).
  const campanha = useQuery({
    queryKey: ['campanha', campanhaId],
    queryFn: async () =>
      (await api.get<CampanhaDetalhe>(`/api/v1/campanhas/${campanhaId}`)).data,
  })
  const campanhaAceitaAtraso = campanha.data?.permite_resposta_atrasada ?? false

  // Uma consulta só, agrupada por estação aqui: rascunhos e publicadas.
  const questoes = useQuery({
    queryKey: ['campanha', campanhaId, 'questoes', 'editor-desafios'],
    queryFn: async () =>
      (await api.get<QuestaoResumo[]>(`/api/v1/campanhas/${campanhaId}/questoes`)).data,
  })

  if (estacoes.isPending || questoes.isPending) {
    return <Carregando texto="Montando os desafios…" />
  }
  if (estacoes.isError) return <Alerta tipo="erro">{mensagemDeErro(estacoes.error)}</Alerta>
  if (questoes.isError) return <Alerta tipo="erro">{mensagemDeErro(questoes.error)}</Alerta>

  if (estacoes.data.length === 0) {
    return (
      <div className="space-y-6">
        <h2 className="text-lg font-semibold text-azul-900">Perguntas de cada estação</h2>
        <Alerta tipo="info" titulo="Esta campanha ainda não tem estações">
          Crie as estações da jornada para montar os desafios.
          <div className="mt-3">
            <Link to={`/gestao/campanhas/${campanhaId}`}>
              <Botao variante="contorno">Criar estações</Botao>
            </Link>
          </div>
        </Alerta>
      </div>
    )
  }

  const porEstacao = (estacaoId: number) =>
    questoes.data
      .filter((item) => item.estacao_id === estacaoId)
      .sort((a, b) => a.ordem - b.ordem || a.id - b.id)

  const estacaoEmTeste = estacoes.data.find((item) => item.id === testando)

  return (
    <div className="space-y-6">
      <h2 className="text-lg font-semibold text-azul-900">Perguntas de cada estação</h2>

      {estacaoEmTeste && (
        <TesteDaEstacao
          campanhaId={campanhaId}
          estacao={estacaoEmTeste}
          questoes={porEstacao(estacaoEmTeste.id)}
          aoFechar={() => setTestando(null)}
        />
      )}

      {estacoes.data.map((estacao) => {
        const lista = porEstacao(estacao.id)
        const publicadas = lista.filter((item) => item.status === 'PUBLICADA')
        const soma = publicadas.reduce((total, item) => total + Number(item.pontuacao_maxima), 0)
        const desafio = estacao.desafio

        return (
          <Cartao key={estacao.id}>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="text-xs font-bold uppercase tracking-wide text-laranja-700">
                  Dia {desafio?.dia ?? estacao.ordem} · {ROTULO_ATITUDE[estacao.atitude]}
                </p>
                <h2 className="text-lg font-bold text-azul-900">
                  {estacao.ordem}. {estacao.nome}
                </h2>
                <p className="mt-1 flex items-center gap-1.5 text-xs text-slate-500">
                  <CalendarClock className="h-3.5 w-3.5" aria-hidden />
                  {desafio
                    ? `Libera em ${formatarDataHora(desafio.liberar_em)}${
                        desafio.encerrar_em
                          ? ` · encerra em ${formatarDataHora(desafio.encerrar_em)}`
                          : ''
                      }${
                        // Com o atraso desligado na campanha, nada a dizer.
                        campanhaAceitaAtraso
                          ? desafio.aceita_resposta_atrasada
                            ? ' · aceita resposta atrasada'
                            : ' · não aceita resposta atrasada'
                          : ''
                      }`
                    : 'Sem data de liberação — programe no Calendário de Desafios.'}
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <Botao
                  variante="contorno"
                  disabled={lista.length === 0}
                  onClick={() => setTestando(estacao.id)}
                  iconeEsquerda={<FlaskConical className="h-4 w-4" aria-hidden />}
                >
                  Testar a estação
                </Botao>
                <Link to={`/gestao/campanhas/${campanhaId}/questoes/nova?estacao=${estacao.id}`}>
                  <Botao
                    variante="secundario"
                    iconeEsquerda={<Plus className="h-4 w-4" aria-hidden />}
                  >
                    {lista.length === 0 ? 'Criar primeira pergunta' : 'Adicionar pergunta'}
                  </Botao>
                </Link>
                <TempoDaEstacao campanhaId={campanhaId} estacao={estacao} />
              </div>
            </div>

            <p className="mt-4 text-sm text-slate-600">
              {publicadas.length} publicada(s) de {lista.length} ·{' '}
              <strong className="font-semibold text-azul-900">
                {formatarPontos(soma)} pontos
              </strong>{' '}
              em perguntas publicadas · {publicadas.filter((item) => item.obrigatoria).length}{' '}
              obrigatória(s)
              {estacao.tempo_limite_segundos !== null && (
                <>
                  {' '}
                  · tempo de{' '}
                  <strong className="font-semibold text-azul-900">
                    {formatarDuracao(estacao.tempo_limite_segundos)}
                  </strong>
                  {estacao.tempo_travado && ' (travado: a estação já tem partida)'}
                </>
              )}
            </p>

            {lista.length === 0 ? (
              <p className="mt-4 rounded-xl bg-slate-50 px-4 py-6 text-center text-sm text-slate-500">
                Nenhuma pergunta nesta estação ainda.
              </p>
            ) : (
              <ol className="mt-4 divide-y divide-slate-100 rounded-xl border border-slate-200">
                {lista.map((questao, indice) => (
                  <li key={questao.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
                    <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-azul-50 text-xs font-bold text-azul-900">
                      {indice + 1}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold text-slate-800">
                        {questao.titulo}
                      </p>
                      <p className="text-xs text-slate-500">
                        {ROTULO_TIPO_QUESTAO[questao.tipo]} · {questao.pontuacao_maxima} pontos
                        {questao.obrigatoria ? ' · obrigatória' : ' · opcional'}
                      </p>
                    </div>
                    <span
                      className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ${
                        TOM_STATUS_CONTEUDO[questao.status]
                      }`}
                    >
                      {ROTULO_STATUS_CONTEUDO[questao.status]}
                    </span>
                    <Link
                      to={`/gestao/campanhas/${campanhaId}/questoes/${questao.id}`}
                      aria-label={`Editar ${questao.titulo}`}
                    >
                      <Botao
                        variante="sutil"
                        iconeEsquerda={<Pencil className="h-4 w-4" aria-hidden />}
                      >
                        <span className="sr-only sm:not-sr-only">Editar</span>
                      </Botao>
                    </Link>
                  </li>
                ))}
              </ol>
            )}

            {lista.length > 1 && (
              <p className="mt-3 flex items-center gap-1.5 text-xs text-slate-500">
                <ListOrdered className="h-3.5 w-3.5" aria-hidden />
                Para mudar a ordem, filtre esta estação no{' '}
                <Link
                  to={`/gestao/campanhas/${campanhaId}/questoes`}
                  className="font-semibold text-azul-900 underline"
                >
                  Banco de Questões
                </Link>
                .
              </p>
            )}
          </Cartao>
        )
      })}
    </div>
  )
}

/** Sugestões de tempo; "Outro tempo…" aceita qualquer valor. */
const OPCOES_DE_TEMPO = [30, 45, 60, 90, 120, 180, 300, 600, 900, 1800]
/**
 * O mesmo intervalo que o servidor aceita (cronometro.LIMITE_MINIMO/MAXIMO).
 * Sem teto de negócio: quem decide é o gestor; as 24 h só barram erro de
 * digitação (pedido de 07/12/2026).
 */
const TEMPO_MINIMO = 10
const TEMPO_MAXIMO = 24 * 60 * 60
const OUTRO_TEMPO = 'outro'

/**
 * Tempo da partida da estação (pedido de 07/12/2026), para Superadmin e
 * Gestor. Corre do "Começar"; ao acabar, a estação encerra com o que foi
 * feito, e o tempo gasto desempata o ranking. Com partida começada o tempo
 * trava, para valer igual para todos (o servidor também recusa).
 */
function TempoDaEstacao({ campanhaId, estacao }: { campanhaId: number; estacao: Estacao }) {
  const clienteQuery = useQueryClient()
  const [erro, setErro] = useState<string | null>(null)
  const salvar = useMutation({
    mutationFn: async (segundos: number | null) =>
      (
        await api.put<Estacao>(
          `/api/v1/campanhas/${campanhaId}/estacoes/${estacao.id}/tempo`,
          { segundos },
        )
      ).data,
    onSuccess: () => {
      setErro(null)
      void clienteQuery.invalidateQueries({ queryKey: ['campanha', campanhaId, 'estacoes'] })
    },
    onError: (falha) => setErro(mensagemDeErro(falha)),
  })

  const atual = estacao.tempo_limite_segundos
  const opcoes =
    atual !== null && !OPCOES_DE_TEMPO.includes(atual) ? [...OPCOES_DE_TEMPO, atual] : OPCOES_DE_TEMPO
  const travado = estacao.tempo_travado

  // "Outro tempo": o gestor digita minutos e segundos (pedido de 07/12/2026).
  const [editando, setEditando] = useState(false)
  const [minutos, setMinutos] = useState('')
  const [segundos, setSegundos] = useState('')

  function abrirEdicao() {
    setErro(null)
    setMinutos(atual !== null ? String(Math.floor(atual / 60)) : '1')
    setSegundos(atual !== null ? String(atual % 60) : '0')
    setEditando(true)
  }

  function salvarDigitado(evento: FormEvent) {
    evento.preventDefault()
    const total = Number(minutos || 0) * 60 + Number(segundos || 0)
    if (!Number.isInteger(total) || total < TEMPO_MINIMO) {
      setErro(`O tempo precisa ter pelo menos ${TEMPO_MINIMO} s.`)
      return
    }
    if (total > TEMPO_MAXIMO) {
      setErro('O tempo pode ser de até 24 horas (1440 min).')
      return
    }
    salvar.mutate(total, { onSuccess: () => setEditando(false) })
  }

  if (editando && !travado) {
    return (
      <div>
        <form
          onSubmit={salvarDigitado}
          className="flex min-h-11 flex-wrap items-center gap-2 rounded-xl border-2 border-laranja-400 px-3 py-1 text-sm font-semibold text-azul-900"
        >
          <Timer className="h-4 w-4" aria-hidden />
          Tempo
          <input
            type="number"
            inputMode="numeric"
            min={0}
            step={1}
            value={minutos}
            onChange={(evento) => setMinutos(evento.target.value)}
            className="w-20 rounded-lg border border-slate-300 px-2 py-1 text-center"
            aria-label="Minutos"
            autoFocus
          />
          min
          <input
            type="number"
            inputMode="numeric"
            min={0}
            max={59}
            value={segundos}
            onChange={(evento) => setSegundos(evento.target.value)}
            className="w-14 rounded-lg border border-slate-300 px-2 py-1 text-center"
            aria-label="Segundos"
          />
          s
          <button
            type="submit"
            disabled={salvar.isPending}
            className="rounded-lg bg-amarelo-400 px-3 py-1.5 text-xs font-bold text-azul-900 hover:bg-amarelo-500 disabled:opacity-60"
          >
            {salvar.isPending ? 'Salvando…' : 'Salvar'}
          </button>
          <button
            type="button"
            onClick={() => {
              setErro(null)
              setEditando(false)
            }}
            className="px-1 text-xs font-semibold text-slate-500 underline"
          >
            Cancelar
          </button>
        </form>
        {erro && <p className="mt-1 max-w-xs text-xs text-red-700">{erro}</p>}
      </div>
    )
  }

  return (
    <div>
      <label
        className={`flex min-h-11 items-center gap-2 rounded-xl border-2 px-3 text-sm font-semibold ${
          travado ? 'border-slate-200 bg-slate-50 text-slate-500' : 'border-slate-300 text-azul-900'
        }`}
        title={
          travado
            ? 'A estação já tem partida começada: o tempo não muda mais, para valer igual para todos.'
            : 'Tempo da partida, a partir do Começar. Ao acabar, a estação encerra e vale o que foi feito.'
        }
      >
        {travado ? (
          <Lock className="h-4 w-4" aria-hidden />
        ) : (
          <Timer className="h-4 w-4" aria-hidden />
        )}
        Tempo
        <select
          value={atual ?? ''}
          disabled={travado || salvar.isPending}
          onChange={(evento) => {
            const valor = evento.target.value
            if (valor === OUTRO_TEMPO) abrirEdicao()
            else salvar.mutate(valor === '' ? null : Number(valor))
          }}
          className="min-h-9 rounded-lg bg-transparent pr-1 font-semibold focus:outline-none disabled:cursor-not-allowed"
          aria-label={`Tempo da estação ${estacao.nome}`}
        >
          <option value="">Sem tempo</option>
          {opcoes
            .slice()
            .sort((a, b) => a - b)
            .map((segundos) => (
              <option key={segundos} value={segundos}>
                {formatarDuracao(segundos)}
              </option>
            ))}
          <option value={OUTRO_TEMPO}>Outro tempo…</option>
        </select>
      </label>
      {erro && <p className="mt-1 max-w-xs text-xs text-red-700">{erro}</p>}
    </div>
  )
}

/**
 * A estação inteira, em sequência, no modo de teste: nada é gravado.
 *
 * Inclui rascunhos para o gestor poder testar antes de publicar, mas os marca
 * — o participante só vê as publicadas.
 */
function TesteDaEstacao({
  campanhaId,
  estacao,
  questoes,
  aoFechar,
}: {
  campanhaId: number
  estacao: Estacao
  questoes: QuestaoResumo[]
  aoFechar: () => void
}) {
  const rascunhos = questoes.filter((item) => item.status !== 'PUBLICADA').length

  return (
    <section
      aria-label={`Teste da estação ${estacao.nome}`}
      className="space-y-4 rounded-2xl bg-laranja-50/60 p-4 sm:p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-azul-900">
            Testando: {estacao.ordem}. {estacao.nome}
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            As perguntas na ordem em que o participante vai respondê-las. Nada é gravado.
            {rascunhos > 0 &&
              ` ${rascunhos} pergunta(s) em rascunho aparecem aqui para teste, mas o participante só verá as publicadas.`}
          </p>
        </div>
        <Botao
          variante="sutil"
          onClick={aoFechar}
          iconeEsquerda={<X className="h-4 w-4" aria-hidden />}
        >
          Fechar teste
        </Botao>
      </div>

      {questoes.map((questao, indice) => (
        <TesteComoColaborador
          key={questao.id}
          campanhaId={campanhaId}
          questaoId={questao.id}
          numero={indice + 1}
          total={questoes.length}
        />
      ))}
    </section>
  )
}
