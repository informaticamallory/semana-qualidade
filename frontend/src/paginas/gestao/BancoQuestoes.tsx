import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  AlertTriangle,
  ArrowDown,
  ArrowLeft,
  ArrowUp,
  Archive,
  Copy,
  FlaskConical,
  Pencil,
  Plus,
  Rocket,
  Trash2,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Alerta, Botao, Campo, Carregando, Cartao, Selecao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { formatarData, formatarDataHora } from '@/lib/formato'
import {
  ROTULO_ATITUDE,
  ROTULO_STATUS_CONTEUDO,
  ROTULO_TIPO_QUESTAO,
  TOM_STATUS_CONTEUDO,
} from '@/lib/rotulos'
import type {
  CampanhaDetalhe,
  Estacao,
  QuestaoResumo,
  StatusConteudo,
  TipoQuestao,
} from '@/lib/tipos'

/** Rota da campanha: /gestao/campanhas/:id/questoes. */
export default function BancoQuestoes() {
  const { id } = useParams<{ id: string }>()
  return <PainelBancoQuestoes campanhaId={Number(id)} comVoltar />
}

const TIPOS = Object.keys(ROTULO_TIPO_QUESTAO) as TipoQuestao[]
const STATUS: StatusConteudo[] = ['RASCUNHO', 'PUBLICADA', 'ARQUIVADA']

/** Espera o usuário parar de digitar antes de consultar o servidor. */
function useAtrasado<T>(valor: T, ms = 300): T {
  const [atrasado, setAtrasado] = useState(valor)
  useEffect(() => {
    const temporizador = window.setTimeout(() => setAtrasado(valor), ms)
    return () => window.clearTimeout(temporizador)
  }, [valor, ms])
  return atrasado
}

/**
 * Banco de Questões de uma campanha.
 *
 * Usado pela rota da campanha e pelo item "Banco de Questões" do menu, que
 * escolhe a campanha num seletor.
 */
export function PainelBancoQuestoes({
  campanhaId,
  comVoltar = false,
}: {
  campanhaId: number
  comVoltar?: boolean
}) {
  const clienteQuery = useQueryClient()

  const [estacaoFiltro, setEstacaoFiltro] = useState('')
  const [tipoFiltro, setTipoFiltro] = useState('')
  const [statusFiltro, setStatusFiltro] = useState('')
  const [busca, setBusca] = useState('')
  const termo = useAtrasado(busca.trim())
  const [aviso, setAviso] = useState<string | null>(null)
  const [erro, setErro] = useState<string | null>(null)

  const campanha = useQuery({
    queryKey: ['campanha', campanhaId],
    queryFn: async () =>
      (await api.get<CampanhaDetalhe>(`/api/v1/campanhas/${campanhaId}`)).data,
  })

  const estacoes = useQuery({
    queryKey: ['campanha', campanhaId, 'estacoes'],
    queryFn: async () =>
      (await api.get<Estacao[]>(`/api/v1/campanhas/${campanhaId}/estacoes`)).data,
  })

  const questoes = useQuery({
    queryKey: [
      'campanha',
      campanhaId,
      'questoes',
      { estacaoFiltro, tipoFiltro, statusFiltro, termo },
    ],
    queryFn: async () =>
      (
        await api.get<QuestaoResumo[]>(`/api/v1/campanhas/${campanhaId}/questoes`, {
          params: {
            estacao_id: estacaoFiltro || undefined,
            tipo: tipoFiltro || undefined,
            status: statusFiltro || undefined,
            busca: termo || undefined,
          },
        })
      ).data,
  })

  function recarregar() {
    void clienteQuery.invalidateQueries({ queryKey: ['campanha', campanhaId] })
  }

  function acao(caminho: string, mensagem: string) {
    return async (questaoId: number) => {
      try {
        await api.post(`/api/v1/campanhas/${campanhaId}/questoes/${questaoId}/${caminho}`)
        setErro(null)
        setAviso(mensagem)
        recarregar()
      } catch (falha) {
        setAviso(null)
        setErro(mensagemDeErro(falha))
      }
    }
  }

  const publicar = useMutation({ mutationFn: acao('publicar', 'Pergunta publicada.') })
  const arquivar = useMutation({ mutationFn: acao('arquivar', 'Pergunta arquivada.') })
  const duplicar = useMutation({ mutationFn: acao('duplicar', 'Cópia criada em rascunho.') })

  const excluir = useMutation({
    mutationFn: async (questao: QuestaoResumo) => {
      await api.delete(`/api/v1/campanhas/${campanhaId}/questoes/${questao.id}`)
      return questao
    },
    onSuccess: (questao) => {
      setErro(null)
      setAviso(`Pergunta "${questao.titulo}" excluída.`)
      recarregar()
    },
    onError: (falha) => {
      setAviso(null)
      setErro(mensagemDeErro(falha))
    },
  })

  const reordenar = useMutation({
    mutationFn: async (ids: number[]) => {
      await api.post(`/api/v1/campanhas/${campanhaId}/questoes/reordenar`, {
        questoes_ids: ids,
      })
    },
    onSuccess: () => {
      setErro(null)
      recarregar()
    },
    onError: (falha) => setErro(mensagemDeErro(falha)),
  })

  function mover(lista: QuestaoResumo[], indice: number, direcao: -1 | 1) {
    const destino = indice + direcao
    if (destino < 0 || destino >= lista.length) return
    const ids = lista.map((item) => item.id)
    ;[ids[indice], ids[destino]] = [ids[destino], ids[indice]]
    reordenar.mutate(ids)
  }

  if (campanha.isPending) return <Carregando texto="Carregando campanha…" />
  if (campanha.isError) return <Alerta tipo="erro">{mensagemDeErro(campanha.error)}</Alerta>

  const editavel = campanha.data.status === 'RASCUNHO' || campanha.data.status === 'PUBLICADA'
  const nomeEstacao = (estacaoId: number | null) =>
    estacoes.data?.find((item) => item.id === estacaoId)?.nome ?? 'Sem estação'
  const linkNova = `/gestao/campanhas/${campanhaId}/questoes/nova${
    estacaoFiltro ? `?estacao=${estacaoFiltro}` : ''
  }`
  const filtrando = Boolean(tipoFiltro || statusFiltro || termo)

  // Reordenar só faz sentido dentro de uma estação e sem outros filtros, para
  // não trocar de posição com perguntas que estão escondidas.
  const podeReordenar = Boolean(estacaoFiltro) && !filtrando
  const semEstacoes = estacoes.isSuccess && estacoes.data.length === 0

  return (
    <div className="space-y-6">
      {comVoltar && (
        <Link
          to={`/gestao/campanhas/${campanhaId}`}
          className="inline-flex items-center gap-1.5 text-sm font-semibold text-azul-900 hover:underline"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden />
          {campanha.data.nome}
        </Link>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-azul-900">Banco de Questões</h1>
        {editavel && !semEstacoes && (
          <Link to={linkNova}>
            <Botao variante="secundario" iconeEsquerda={<Plus className="h-4 w-4" aria-hidden />}>
              Nova pergunta
            </Botao>
          </Link>
        )}
      </div>

      {aviso && <Alerta tipo="sucesso">{aviso}</Alerta>}
      {erro && <Alerta tipo="erro">{erro}</Alerta>}

      {semEstacoes && (
        <Alerta tipo="info" titulo="Esta campanha ainda não tem estações">
          Toda pergunta pertence a uma estação. Crie as estações da jornada na página da
          campanha e volte para cadastrar as perguntas.
          <div className="mt-3">
            <Link to={`/gestao/campanhas/${campanhaId}`}>
              <Botao variante="contorno">Criar estações</Botao>
            </Link>
          </div>
        </Alerta>
      )}

      <Cartao>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="sm:col-span-2 lg:col-span-4">
            <Campo
              rotulo="Buscar"
              type="search"
              value={busca}
              onChange={(evento) => setBusca(evento.target.value)}
              placeholder="Título ou enunciado"
              autoComplete="off"
            />
          </div>
          <Selecao
            rotulo="Estação"
            value={estacaoFiltro}
            onChange={(evento) => setEstacaoFiltro(evento.target.value)}
          >
            <option value="">Todas as estações</option>
            {estacoes.data?.map((estacao) => (
              <option key={estacao.id} value={estacao.id}>
                {estacao.ordem}. {estacao.nome} — {ROTULO_ATITUDE[estacao.atitude]}
              </option>
            ))}
          </Selecao>
          <Selecao
            rotulo="Tipo"
            value={tipoFiltro}
            onChange={(evento) => setTipoFiltro(evento.target.value)}
          >
            <option value="">Todos os tipos</option>
            {TIPOS.map((tipo) => (
              <option key={tipo} value={tipo}>
                {ROTULO_TIPO_QUESTAO[tipo]}
              </option>
            ))}
          </Selecao>
          <Selecao
            rotulo="Status"
            value={statusFiltro}
            onChange={(evento) => setStatusFiltro(evento.target.value)}
          >
            <option value="">Rascunhos e publicadas</option>
            {STATUS.map((status) => (
              <option key={status} value={status}>
                {ROTULO_STATUS_CONTEUDO[status]}
              </option>
            ))}
          </Selecao>
          <p className="self-end pb-2 text-xs text-slate-500">
            {podeReordenar
              ? 'Use as setas para mudar a ordem de apresentação.'
              : 'Escolha só uma estação, sem outros filtros, para reordenar.'}
          </p>
        </div>

        {questoes.isPending ? (
          <Carregando texto="Carregando perguntas…" />
        ) : questoes.isError ? (
          <div className="mt-4">
            <Alerta tipo="erro">{mensagemDeErro(questoes.error)}</Alerta>
          </div>
        ) : questoes.data.length === 0 ? (
          <div className="py-10 text-center">
            {filtrando ? (
              <p className="text-sm text-slate-500">
                Nenhuma pergunta encontrada com esses filtros.
              </p>
            ) : estacaoFiltro ? (
              <>
                <p className="text-sm text-slate-500">
                  {nomeEstacao(Number(estacaoFiltro))} ainda não tem perguntas.
                </p>
                {editavel && (
                  <div className="mt-4">
                    <Link to={linkNova}>
                      <Botao
                        variante="secundario"
                        iconeEsquerda={<Plus className="h-4 w-4" aria-hidden />}
                      >
                        Criar primeira pergunta
                      </Botao>
                    </Link>
                  </div>
                )}
              </>
            ) : (
              !semEstacoes && (
                <>
                  <p className="text-sm text-slate-500">
                    Nenhuma pergunta cadastrada nesta campanha.
                  </p>
                  {editavel && (
                    <div className="mt-4">
                      <Link to={linkNova}>
                        <Botao
                          variante="secundario"
                          iconeEsquerda={<Plus className="h-4 w-4" aria-hidden />}
                        >
                          Criar primeira pergunta
                        </Botao>
                      </Link>
                    </div>
                  )}
                </>
              )
            )}
          </div>
        ) : (
          <ul className="mt-5 divide-y divide-slate-200">
            {questoes.data.map((questao, indice) => {
              // Pergunta respondida ou com histórico de versões só se arquiva.
              const excluivel = questao.total_respostas === 0 && questao.versao === 1
              return (
                <li key={questao.id} className="flex flex-wrap items-center gap-3 py-4">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="truncate font-semibold text-slate-800">{questao.titulo}</p>
                      {questao.versao > 1 && (
                        <span className="rounded-full bg-azul-50 px-2 py-0.5 text-[11px] font-semibold text-azul-900">
                          v{questao.versao}
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-slate-500">
                      {ROTULO_TIPO_QUESTAO[questao.tipo]} · {nomeEstacao(questao.estacao_id)} ·{' '}
                      {questao.pontuacao_maxima} pontos ·{' '}
                      {questao.total_respostas === 1
                        ? '1 resposta'
                        : `${questao.total_respostas} respostas`}
                      {!questao.obrigatoria && ' · opcional'}
                    </p>
                    <p className="text-xs text-slate-400">
                      Criada em {formatarData(questao.criado_em)} · alterada em{' '}
                      {formatarDataHora(questao.atualizado_em)}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {questao.revisar_sgq && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-amarelo-400/20 px-2.5 py-1 text-[11px] font-semibold text-laranja-700">
                        <AlertTriangle className="h-3 w-3" aria-hidden />
                        Revisar SGQ
                      </span>
                    )}
                    {!questao.pronta && questao.status === 'RASCUNHO' && (
                      <span className="rounded-full bg-red-50 px-2.5 py-1 text-[11px] font-semibold text-red-700">
                        Incompleta
                      </span>
                    )}
                    <span
                      className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ${
                        TOM_STATUS_CONTEUDO[questao.status]
                      }`}
                    >
                      {ROTULO_STATUS_CONTEUDO[questao.status]}
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center gap-1">
                    {podeReordenar && editavel && (
                      <>
                        <button
                          type="button"
                          onClick={() => mover(questoes.data, indice, -1)}
                          disabled={indice === 0 || reordenar.isPending}
                          aria-label={`Mover ${questao.titulo} para cima`}
                          className="rounded-lg p-2 text-slate-500 transition-colors hover:bg-slate-100 disabled:opacity-30"
                        >
                          <ArrowUp className="h-4 w-4" aria-hidden />
                        </button>
                        <button
                          type="button"
                          onClick={() => mover(questoes.data, indice, 1)}
                          disabled={indice === questoes.data.length - 1 || reordenar.isPending}
                          aria-label={`Mover ${questao.titulo} para baixo`}
                          className="rounded-lg p-2 text-slate-500 transition-colors hover:bg-slate-100 disabled:opacity-30"
                        >
                          <ArrowDown className="h-4 w-4" aria-hidden />
                        </button>
                      </>
                    )}

                    <Link
                      to={`/gestao/campanhas/${campanhaId}/questoes/${questao.id}?modo=testar`}
                      aria-label={`Visualizar e testar ${questao.titulo}`}
                    >
                      <Botao
                        variante="sutil"
                        iconeEsquerda={<FlaskConical className="h-4 w-4" aria-hidden />}
                      >
                        <span className="sr-only sm:not-sr-only">Visualizar</span>
                      </Botao>
                    </Link>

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

                    {editavel && questao.status === 'RASCUNHO' && (
                      <Botao
                        variante="sutil"
                        disabled={!questao.pronta || questao.revisar_sgq}
                        carregando={publicar.isPending && publicar.variables === questao.id}
                        onClick={() => publicar.mutate(questao.id)}
                        iconeEsquerda={<Rocket className="h-4 w-4" aria-hidden />}
                      >
                        <span className="sr-only sm:not-sr-only">Publicar</span>
                      </Botao>
                    )}

                    {editavel && (
                      <>
                        <Botao
                          variante="sutil"
                          aria-label={`Duplicar ${questao.titulo}`}
                          carregando={duplicar.isPending && duplicar.variables === questao.id}
                          onClick={() => duplicar.mutate(questao.id)}
                          iconeEsquerda={<Copy className="h-4 w-4" aria-hidden />}
                        >
                          <span className="sr-only">Duplicar</span>
                        </Botao>
                        {questao.status !== 'ARQUIVADA' && (
                          <Botao
                            variante="sutil"
                            aria-label={`Arquivar ${questao.titulo}`}
                            carregando={arquivar.isPending && arquivar.variables === questao.id}
                            onClick={() => arquivar.mutate(questao.id)}
                            iconeEsquerda={<Archive className="h-4 w-4" aria-hidden />}
                          >
                            <span className="sr-only">Arquivar</span>
                          </Botao>
                        )}
                        {excluivel && (
                          <Botao
                            variante="sutil"
                            aria-label={`Excluir ${questao.titulo}`}
                            carregando={
                              excluir.isPending && excluir.variables?.id === questao.id
                            }
                            onClick={() => {
                              if (
                                window.confirm(
                                  `Excluir "${questao.titulo}"? A pergunta nunca foi respondida e ` +
                                    'será apagada definitivamente.',
                                )
                              ) {
                                excluir.mutate(questao)
                              }
                            }}
                            iconeEsquerda={<Trash2 className="h-4 w-4" aria-hidden />}
                          >
                            <span className="sr-only">Excluir</span>
                          </Botao>
                        )}
                      </>
                    )}
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </Cartao>

      <p className="flex items-center gap-1.5 text-xs text-slate-400">
        <Archive className="h-3.5 w-3.5" aria-hidden />
        Arquivadas ficam fora da lista padrão; escolha "Arquivada" no status para vê-las.
      </p>
    </div>
  )
}
