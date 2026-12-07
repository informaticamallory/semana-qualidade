import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarClock, Pencil, Settings2, Trophy } from 'lucide-react'
import { useState, type FormEvent, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Modal } from '@/componentes/Modal'
import { ComCampanhaEmFoco } from '@/componentes/SeletorCampanha'
import { Alerta, Botao, Campo, Carregando, Cartao, Selecao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { formatarData, formatarDataHora, formatarPontos } from '@/lib/formato'
import type {
  LinhaTripulacao,
  ParametrosTripulacoes,
  QuadroTripulacoes,
  RegistroTripulacaoEntrada,
} from '@/lib/tipos'

/**
 * Pontuação das tripulações (pedido de 07/12/2026): a planilha
 * "Pontuação das Tripulações · #SDQ26" dentro da plataforma, só para a
 * gestão. Tudo é digitado (decisão do cliente): os números do relatório da
 * plataforma e o que se confere no Feedz. Status, pontos, total e ranking vêm
 * calculados do servidor, com as fórmulas da planilha.
 */
export default function PontuacaoTripulacoes() {
  return (
    <ComCampanhaEmFoco titulo="Pontuação das tripulações">
      {(campanhaId) => <PainelTripulacoes key={campanhaId} campanhaId={campanhaId} />}
    </ComCampanhaEmFoco>
  )
}

// --------------------------------------------------------------------------
const TOM_STATUS: Record<string, string> = {
  Validada: 'bg-emerald-100 text-emerald-800',
  Pendente: 'bg-slate-100 text-slate-600',
  'Falta a data': 'bg-amber-100 text-amber-800',
  'Falta conferir 50%': 'bg-amber-100 text-amber-800',
  'Fora do prazo': 'bg-red-100 text-red-700',
  'Menos de 50%': 'bg-red-100 text-red-700',
  'Não realizada': 'bg-red-100 text-red-700',
}

function Status({ texto }: { texto: string }) {
  return (
    <span
      className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-1 text-[11px] font-semibold ${
        TOM_STATUS[texto] ?? 'bg-slate-100 text-slate-600'
      }`}
    >
      {texto}
    </span>
  )
}

function porcentagem(valor: string | null): string {
  if (valor === null) return '—'
  return `${(Number(valor) * 100).toLocaleString('pt-BR', { maximumFractionDigits: 1 })}%`
}

function PainelTripulacoes({ campanhaId }: { campanhaId: number }) {
  const clienteQuery = useQueryClient()
  const chave = ['campanha', campanhaId, 'pontuacao-tripulacoes']
  const quadro = useQuery({
    queryKey: chave,
    queryFn: async () =>
      (await api.get<QuadroTripulacoes>(`/api/v1/campanhas/${campanhaId}/tripulacoes/pontuacao`))
        .data,
  })
  const [editando, setEditando] = useState<string | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)
  const [erro, setErro] = useState<string | null>(null)

  function aplicar(dados: QuadroTripulacoes, mensagem: string) {
    clienteQuery.setQueryData(chave, dados)
    setErro(null)
    setAviso(mensagem)
  }

  if (quadro.isPending) return <Carregando texto="Montando a pontuação das tripulações…" />
  if (quadro.isError) return <Alerta tipo="erro">{mensagemDeErro(quadro.error)}</Alerta>

  const { parametros, tripulacoes } = quadro.data
  const linhaEmEdicao = tripulacoes.find((item) => item.codigo === editando)
  const maximo =
    Number(parametros.peso_participacao) +
    Number(parametros.pontos_dinamica) +
    Number(parametros.pontos_segundou)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-azul-900">Pontuação das tripulações</h1>
          <p className="mt-1 max-w-3xl text-sm text-slate-600">
            Preencha cada tripulação com os números do relatório da plataforma e o que foi
            conferido no Feedz. Status, pontos, total e ranking são calculados sozinhos. Máximo{' '}
            {formatarPontos(maximo)}: participação {formatarPontos(parametros.peso_participacao)} +
            dinâmica {formatarPontos(parametros.pontos_dinamica)} + SEGUNDOU{' '}
            {formatarPontos(parametros.pontos_segundou)}.
          </p>
        </div>
        <Link
          to="/gestao/tripulacoes"
          className="text-sm font-semibold text-azul-700 underline hover:text-azul-900"
        >
          Nomes e setores das tripulações
        </Link>
      </div>

      {aviso && <Alerta tipo="sucesso">{aviso}</Alerta>}
      {erro && <Alerta tipo="erro">{erro}</Alerta>}

      <ParametrosDaPontuacao
        campanhaId={campanhaId}
        parametros={parametros}
        aoSalvar={(dados) => aplicar(dados, 'Parâmetros salvos. A pontuação foi recalculada.')}
        aoFalhar={(falha) => {
          setAviso(null)
          setErro(mensagemDeErro(falha))
        }}
      />

      <Cartao className="!p-0">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-3 py-3 font-bold">Pos.</th>
                <th className="w-full px-3 py-3 font-bold">Tripulação</th>
                <th className="px-3 py-3 font-bold">Participação</th>
                <th className="px-3 py-3 font-bold">SEGUNDOU</th>
                <th className="px-3 py-3 font-bold">Dinâmica</th>
                <th className="px-3 py-3 text-right font-bold">Total</th>
                <th className="whitespace-nowrap px-3 py-3 text-right font-bold">Média</th>
                <th className="px-3 py-3">
                  <span className="sr-only">Preencher</span>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {tripulacoes.map((linha) => (
                <tr
                  key={linha.codigo}
                  className={linha.posicao <= 3 && Number(linha.total) > 0 ? 'bg-amarelo-50' : ''}
                >
                  <td className="px-3 py-2.5 font-bold text-azul-900">
                    <span className="inline-flex items-center gap-1">
                      {linha.posicao <= 3 && Number(linha.total) > 0 && (
                        <Trophy className="h-3.5 w-3.5 text-laranja-500" aria-hidden />
                      )}
                      {linha.posicao}º
                    </span>
                  </td>
                  <td className="px-3 py-2.5">
                    <p className="text-xs font-bold text-laranja-700">{linha.codigo}</p>
                    <p className="font-semibold text-slate-800">{linha.nome}</p>
                  </td>
                  <td className="px-3 py-2.5">
                    <p className="font-semibold text-slate-800">
                      {formatarPontos(linha.pontos_participacao)} pts
                    </p>
                    <p className="text-xs text-slate-500">
                      {porcentagem(linha.participacao)}
                      {linha.colaboradores !== null &&
                        ` · ${linha.estacoes_realizadas ?? 0} est. / ${linha.colaboradores} colab.`}
                    </p>
                  </td>
                  <td className="px-3 py-2.5">
                    <Status texto={linha.segundou_status} />
                    <p className="mt-1 text-xs text-slate-500">
                      {formatarPontos(linha.pontos_segundou)} pts
                    </p>
                  </td>
                  <td className="px-3 py-2.5">
                    <Status texto={linha.dinamica_status} />
                    <p className="mt-1 text-xs text-slate-500">
                      {formatarPontos(linha.pontos_dinamica)} pts
                    </p>
                  </td>
                  <td className="px-3 py-2.5 text-right text-base font-bold text-azul-900">
                    {formatarPontos(linha.total)}
                  </td>
                  <td className="px-3 py-2.5 text-right text-slate-700">
                    {linha.media_pontos === null ? '—' : formatarPontos(linha.media_pontos)}
                  </td>
                  <td className="px-3 py-2.5 text-right">
                    <button
                      type="button"
                      onClick={() => setEditando(linha.codigo)}
                      className="inline-flex h-10 w-10 items-center justify-center rounded-xl border-2 border-slate-200 bg-white text-azul-900 hover:border-slate-300 hover:bg-slate-50"
                      aria-label={`Preencher ${linha.codigo}`}
                      title={`Preencher ${linha.codigo}`}
                    >
                      <Pencil className="h-4 w-4" aria-hidden />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Cartao>

      <p className="text-xs leading-relaxed text-slate-500">
        Desempate (regulamento, item 8.2): com o mesmo total, fica na frente a maior % de
        participação; depois, a maior média de pontos por colaborador. Se ainda empatar, a
        posição fica dividida: confira quem concluiu as {parametros.estacoes_por_colaborador}{' '}
        estações e, por último, faça o sorteio no encerramento.
      </p>

      {linhaEmEdicao && (
        <Modal
          titulo={`${linhaEmEdicao.codigo} · ${linhaEmEdicao.nome}`}
          aoFechar={() => setEditando(null)}
          largura="xl"
        >
          <FormularioTripulacao
            key={linhaEmEdicao.codigo}
            campanhaId={campanhaId}
            linha={linhaEmEdicao}
            parametros={parametros}
            aoSalvar={(dados) => {
              setEditando(null)
              const nova = dados.tripulacoes.find((item) => item.codigo === linhaEmEdicao.codigo)
              aplicar(
                dados,
                nova
                  ? `${nova.codigo} salva: ${formatarPontos(nova.total)} pontos, ${nova.posicao}º lugar.`
                  : 'Tripulação salva.',
              )
            }}
          />
        </Modal>
      )}
    </div>
  )
}

// --------------------------------------------------------------------------
function ParametrosDaPontuacao({
  campanhaId,
  parametros,
  aoSalvar,
  aoFalhar,
}: {
  campanhaId: number
  parametros: ParametrosTripulacoes
  aoSalvar: (dados: QuadroTripulacoes) => void
  aoFalhar: (falha: unknown) => void
}) {
  const [form, setForm] = useState({
    prazo_segundou: parametros.prazo_segundou ?? '',
    inicio_dinamica: parametros.inicio_dinamica ?? '',
    prazo_dinamica: parametros.prazo_dinamica ?? '',
    peso_participacao: String(Number(parametros.peso_participacao)),
    pontos_dinamica: String(Number(parametros.pontos_dinamica)),
    pontos_segundou: String(Number(parametros.pontos_segundou)),
    estacoes_por_colaborador: String(parametros.estacoes_por_colaborador),
  })
  const salvar = useMutation({
    mutationFn: async () =>
      (
        await api.put<QuadroTripulacoes>(`/api/v1/campanhas/${campanhaId}/tripulacoes/parametros`, {
          prazo_segundou: form.prazo_segundou || null,
          inicio_dinamica: form.inicio_dinamica || null,
          prazo_dinamica: form.prazo_dinamica || null,
          peso_participacao: form.peso_participacao || '0',
          pontos_dinamica: form.pontos_dinamica || '0',
          pontos_segundou: form.pontos_segundou || '0',
          estacoes_por_colaborador: Number(form.estacoes_por_colaborador),
        })
      ).data,
    onSuccess: aoSalvar,
    onError: aoFalhar,
  })
  const mudar = (campo: keyof typeof form) => (evento: { target: { value: string } }) =>
    setForm((atual) => ({ ...atual, [campo]: evento.target.value }))

  return (
    <details className="group rounded-2xl border border-slate-200 bg-white">
      <summary className="flex cursor-pointer list-none flex-wrap items-center gap-2 px-5 py-4 text-sm font-semibold text-azul-900">
        <Settings2 className="h-4 w-4" aria-hidden />
        Prazos e pesos
        <span className="font-normal text-slate-500">
          <CalendarClock className="mx-1 inline h-3.5 w-3.5" aria-hidden />
          SEGUNDOU até {formatarData(parametros.prazo_segundou)} · dinâmica de{' '}
          {formatarData(parametros.inicio_dinamica)} a {formatarData(parametros.prazo_dinamica)}
          {!parametros.salvos && ' (valores da planilha, ainda não salvos)'}
        </span>
      </summary>
      <form
        className="grid gap-4 border-t border-slate-100 px-5 py-4 sm:grid-cols-2 lg:grid-cols-4"
        onSubmit={(evento: FormEvent) => {
          evento.preventDefault()
          salvar.mutate()
        }}
      >
        <Campo
          rotulo="Prazo do SEGUNDOU"
          type="date"
          value={form.prazo_segundou}
          onChange={mudar('prazo_segundou')}
        />
        <Campo
          rotulo="Início da dinâmica"
          type="date"
          value={form.inicio_dinamica}
          onChange={mudar('inicio_dinamica')}
        />
        <Campo
          rotulo="Prazo da dinâmica"
          type="date"
          value={form.prazo_dinamica}
          onChange={mudar('prazo_dinamica')}
        />
        <Campo
          rotulo="Estações por colaborador"
          type="number"
          min={1}
          max={100}
          value={form.estacoes_por_colaborador}
          onChange={mudar('estacoes_por_colaborador')}
        />
        <Campo
          rotulo="Peso da participação"
          type="number"
          min={0}
          step="0.5"
          value={form.peso_participacao}
          onChange={mudar('peso_participacao')}
        />
        <Campo
          rotulo="Pontos da dinâmica"
          type="number"
          min={0}
          step="0.5"
          value={form.pontos_dinamica}
          onChange={mudar('pontos_dinamica')}
        />
        <Campo
          rotulo="Pontos do SEGUNDOU"
          type="number"
          min={0}
          step="0.5"
          value={form.pontos_segundou}
          onChange={mudar('pontos_segundou')}
        />
        <div className="flex items-end">
          <Botao type="submit" carregando={salvar.isPending}>
            Salvar parâmetros
          </Botao>
        </div>
      </form>
    </details>
  )
}

// --------------------------------------------------------------------------
type SimNao = '' | 'sim' | 'nao'

function paraSimNao(valor: boolean | null): SimNao {
  return valor === null ? '' : valor ? 'sim' : 'nao'
}

function deSimNao(valor: SimNao): boolean | null {
  return valor === '' ? null : valor === 'sim'
}

function numeroOuNulo(valor: string): number | null {
  return valor.trim() === '' ? null : Number(valor)
}

function Bloco({ titulo, detalhe, children }: { titulo: string; detalhe: string; children: ReactNode }) {
  return (
    // Os blocos lado a lado têm a mesma altura (grade); o texto ocupa o que
    // sobra e os campos ficam na base, alinhados com os do bloco vizinho.
    <fieldset className="flex flex-col gap-3 rounded-xl border border-slate-200 p-4">
      <legend className="px-1 text-sm font-bold text-azul-900">{titulo}</legend>
      <p className="flex-1 text-xs text-slate-500">{detalhe}</p>
      {children}
    </fieldset>
  )
}

function FormularioTripulacao({
  campanhaId,
  linha,
  parametros,
  aoSalvar,
}: {
  campanhaId: number
  linha: LinhaTripulacao
  parametros: ParametrosTripulacoes
  aoSalvar: (dados: QuadroTripulacoes) => void
}) {
  const [colaboradores, setColaboradores] = useState(linha.colaboradores?.toString() ?? '')
  const [estacoes, setEstacoes] = useState(linha.estacoes_realizadas?.toString() ?? '')
  const [soma, setSoma] = useState(linha.soma_pontos === null ? '' : String(Number(linha.soma_pontos)))
  const [segundou, setSegundou] = useState({
    postou: paraSimNao(linha.segundou_postou),
    data: linha.segundou_data ?? '',
    metade: paraSimNao(linha.segundou_metade),
  })
  const [dinamica, setDinamica] = useState({
    postou: paraSimNao(linha.dinamica_postou),
    data: linha.dinamica_data ?? '',
    metade: paraSimNao(linha.dinamica_metade),
  })
  const [observacoes, setObservacoes] = useState(linha.observacoes ?? '')
  const [erro, setErro] = useState<string | null>(null)

  const salvar = useMutation({
    mutationFn: async () => {
      const dados: RegistroTripulacaoEntrada = {
        colaboradores: numeroOuNulo(colaboradores),
        estacoes_realizadas: numeroOuNulo(estacoes),
        soma_pontos: soma.trim() === '' ? null : soma,
        segundou_postou: deSimNao(segundou.postou),
        segundou_data: segundou.data || null,
        segundou_metade: deSimNao(segundou.metade),
        dinamica_postou: deSimNao(dinamica.postou),
        dinamica_data: dinamica.data || null,
        dinamica_metade: deSimNao(dinamica.metade),
        observacoes: observacoes.trim() || null,
      }
      return (
        await api.put<QuadroTripulacoes>(
          `/api/v1/campanhas/${campanhaId}/tripulacoes/pontuacao/${linha.codigo}`,
          dados,
        )
      ).data
    },
    onSuccess: aoSalvar,
    onError: (falha) => setErro(mensagemDeErro(falha)),
  })

  function atividade(
    valor: typeof segundou,
    mudar: (novo: typeof segundou) => void,
    nome: string,
  ) {
    return (
      // Rótulos curtos e campos alinhados pela base: rótulo que quebra em duas
      // linhas não empurra o campo dele para baixo dos outros. A data ganha
      // mais espaço para o "dd/mm/aaaa" não ser cortado.
      <div className="grid items-end gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.35fr)_minmax(0,1fr)]">
        <Selecao
          rotulo="Postou?"
          value={valor.postou}
          onChange={(evento) => mudar({ ...valor, postou: evento.target.value as SimNao })}
          aria-label={`${nome}: postou no Feedz?`}
        >
          <option value="">—</option>
          <option value="sim">Sim</option>
          <option value="nao">Não</option>
        </Selecao>
        <Campo
          rotulo="Data"
          type="date"
          value={valor.data}
          onChange={(evento) => mudar({ ...valor, data: evento.target.value })}
          aria-label={`${nome}: data da postagem`}
        />
        <Selecao
          rotulo="≥ 50% na foto?"
          value={valor.metade}
          onChange={(evento) => mudar({ ...valor, metade: evento.target.value as SimNao })}
          aria-label={`${nome}: a foto mostra pelo menos 50% da tripulação?`}
        >
          <option value="">—</option>
          <option value="sim">Sim</option>
          <option value="nao">Não</option>
        </Selecao>
      </div>
    )
  }

  return (
    <form
      className="space-y-4"
      onSubmit={(evento) => {
        evento.preventDefault()
        salvar.mutate()
      }}
    >
      {erro && <Alerta tipo="erro">{erro}</Alerta>}
      <div className="grid gap-4 lg:grid-cols-2">
        <Bloco
          titulo={`Participação na plataforma (até ${formatarPontos(parametros.peso_participacao)})`}
          detalhe={`Nº de colaboradores da lista oficial do RH e, do relatório da plataforma, as estações realizadas (somando as ${parametros.estacoes_por_colaborador} de todos; estação iniciada conta) e a soma dos pontos, para o desempate.`}
        >
          <div className="grid items-end gap-3 sm:grid-cols-3">
            <Campo
              rotulo="Colaboradores"
              type="number"
              min={0}
              step={1}
              value={colaboradores}
              onChange={(evento) => setColaboradores(evento.target.value)}
            />
            <Campo
              rotulo="Estações realizadas"
              type="number"
              min={0}
              step={1}
              value={estacoes}
              onChange={(evento) => setEstacoes(evento.target.value)}
            />
            <Campo
              rotulo="Soma dos pontos"
              type="number"
              min={0}
              step="0.01"
              value={soma}
              onChange={(evento) => setSoma(evento.target.value)}
            />
          </div>
        </Bloco>

        <Bloco
          titulo={`SEGUNDOU – Diálogo + Mural (${formatarPontos(parametros.pontos_segundou)})`}
          detalhe={`Postagem no Feedz com #${linha.codigo} até ${formatarData(parametros.prazo_segundou)}, com a foto mostrando pelo menos 50% da tripulação.`}
        >
          {atividade(segundou, setSegundou, 'SEGUNDOU')}
        </Bloco>

        <Bloco
          titulo={`Dinâmica da Atitude ao Resultado (${formatarPontos(parametros.pontos_dinamica)})`}
          detalhe={`Postagem no Feedz com #${linha.codigo} de ${formatarData(parametros.inicio_dinamica)} a ${formatarData(parametros.prazo_dinamica)}, com a foto mostrando pelo menos 50% da tripulação.`}
        >
          {atividade(dinamica, setDinamica, 'Dinâmica')}
        </Bloco>

        <div>
          <label className="rotulo" htmlFor={`obs-${linha.codigo}`}>
            Responsável pelo registro / observações
          </label>
          <textarea
            id={`obs-${linha.codigo}`}
            rows={4}
            maxLength={1000}
            value={observacoes}
            onChange={(evento) => setObservacoes(evento.target.value)}
            className="w-full rounded-xl border border-slate-300 px-4 py-3 text-base text-slate-900 focus:border-laranja-500"
          />
          {linha.atualizado_em && (
            <p className="mt-1 text-xs text-slate-500">
              Última alteração: {formatarDataHora(linha.atualizado_em)}
            </p>
          )}
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <Botao type="submit" carregando={salvar.isPending}>
          Salvar e recalcular
        </Botao>
      </div>
    </form>
  )
}
