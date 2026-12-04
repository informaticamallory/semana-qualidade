import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Archive,
  ArrowDown,
  ArrowLeft,
  ArrowUp,
  BarChart3,
  CheckCircle2,
  ClipboardCheck,
  Gavel,
  Lightbulb,
  Lock,
  MonitorPlay,
  Plus,
  Rocket,
  Save,
  Trash2,
  Undo2,
  Unlock,
  UserPlus,
} from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { AmbienteDeTeste, SeloTeste } from '@/componentes/AmbienteDeTeste'
import { ExcluirCampanha } from '@/componentes/ExcluirCampanha'
import { Alerta, Botao, Campo, Carregando, Cartao, Selecao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import {
  formatarData,
  formatarDataHora,
  formatarPontos,
  paraEntradaDataHora,
} from '@/lib/formato'
import {
  ROTULO_ATITUDE,
  ROTULO_SITUACAO_DESAFIO,
  ROTULO_STATUS_CAMPANHA,
  TOM_STATUS_CAMPANHA,
} from '@/lib/rotulos'
import type {
  CampanhaDetalhe,
  Estacao,
  Mensagem,
  ProntidaoCampanha,
  ProntidaoHomologacao,
} from '@/lib/tipos'

export default function CampanhaDetalhePagina() {
  const { id } = useParams<{ id: string }>()
  const campanhaId = Number(id)
  const clienteQuery = useQueryClient()
  const navegar = useNavigate()
  const local = useLocation()

  const [aviso, setAviso] = useState<string | null>(null)
  const [erro, setErro] = useState<string | null>(null)
  const [excluindo, setExcluindo] = useState(false)
  const { usuario: eu } = useAuth()

  const campanha = useQuery({
    queryKey: ['campanha', campanhaId],
    queryFn: async () =>
      (await api.get<CampanhaDetalhe>(`/api/v1/campanhas/${campanhaId}`)).data,
  })

  // Campanha sem responsável (ex.: a conta que a criou foi excluída): quem
  // está na tela assume com um clique, em vez de procurar uma rota escondida.
  const assumir = useMutation({
    mutationFn: async () =>
      (
        await api.post<Mensagem>(`/api/v1/campanhas/${campanhaId}/gestores`, {
          usuario_id: eu?.id,
          responsavel: true,
        })
      ).data,
    onSuccess: (dados) => {
      setErro(null)
      setAviso(dados.mensagem)
      recarregar()
    },
    onError: (falha) => {
      setAviso(null)
      setErro(mensagemDeErro(falha))
    },
  })

  const prontidao = useQuery({
    queryKey: ['campanha', campanhaId, 'prontidao'],
    queryFn: async () =>
      (await api.get<ProntidaoCampanha>(`/api/v1/campanhas/${campanhaId}/prontidao`)).data,
  })

  function recarregar() {
    void clienteQuery.invalidateQueries({ queryKey: ['campanha', campanhaId] })
    void clienteQuery.invalidateQueries({ queryKey: ['campanhas'] })
  }

  function acao(caminho: string) {
    return async () => {
      try {
        const resposta = await api.post<Mensagem>(
          `/api/v1/campanhas/${campanhaId}/${caminho}`,
        )
        setErro(null)
        setAviso(resposta.data.mensagem)
        recarregar()
      } catch (falha) {
        setAviso(null)
        setErro(mensagemDeErro(falha))
      }
    }
  }

  const publicar = useMutation({ mutationFn: acao('publicar') })
  const encerrar = useMutation({ mutationFn: acao('encerrar') })
  const reabrir = useMutation({ mutationFn: acao('reabrir') })
  const sincronizar = useMutation({ mutationFn: acao('inscricoes/sincronizar') })
  const arquivar = useMutation({ mutationFn: acao('arquivar') })

  // "Editar" na lista de campanhas abre direto no formulário de dados. Espera
  // a prontidão carregar: o cartão dela fica acima e empurraria o formulário.
  const prontidaoCarregada = !prontidao.isPending
  useEffect(() => {
    if (!campanha.data || !prontidaoCarregada || local.hash !== '#dados') return
    const espera = window.setTimeout(() => {
      document.getElementById('dados')?.scrollIntoView({ behavior: 'smooth' })
    }, 150)
    return () => window.clearTimeout(espera)
  }, [campanha.data, prontidaoCarregada, local.hash])

  if (campanha.isPending) return <Carregando texto="Carregando campanha…" />
  if (campanha.isError) return <Alerta tipo="erro">{mensagemDeErro(campanha.error)}</Alerta>

  const dados = campanha.data
  const editavel = dados.status === 'RASCUNHO' || dados.status === 'PUBLICADA'

  return (
    <div className="space-y-6">
      {excluindo && (
        <ExcluirCampanha
          campanha={dados}
          aoFechar={() => setExcluindo(false)}
          aoConcluir={(mensagem, resultado) => {
            setExcluindo(false)
            void clienteQuery.invalidateQueries({ queryKey: ['campanhas'] })
            if (resultado === 'excluida') {
              clienteQuery.removeQueries({ queryKey: ['campanha', campanhaId] })
              navegar('/gestao/campanhas', { replace: true, state: { aviso: mensagem } })
            } else {
              setErro(null)
              setAviso(mensagem)
              recarregar()
            }
          }}
        />
      )}
      <Link
        to="/gestao/campanhas"
        className="inline-flex items-center gap-1.5 text-sm font-semibold text-azul-900 hover:underline"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden />
        Todas as campanhas
      </Link>

      {aviso && <Alerta tipo="sucesso">{aviso}</Alerta>}
      {erro && <Alerta tipo="erro">{erro}</Alerta>}

      {/* ---------------------------------------------------------------- */}
      <Cartao>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-bold text-azul-900">{dados.nome}</h1>
              <span
                className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ${
                  TOM_STATUS_CAMPANHA[dados.status]
                }`}
              >
                {ROTULO_STATUS_CAMPANHA[dados.status]}
              </span>
              {dados.eh_teste && <SeloTeste />}
            </div>
            <p className="mt-1 text-sm text-slate-600">
              {formatarData(dados.data_inicio)} a {formatarData(dados.data_fim)} ·{' '}
              {dados.total_estacoes} estação(ões) · {dados.total_inscritos} inscrito(s)
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            {/* Atalhos para as telas do menu, já com esta campanha escolhida. */}
            <Link to={`/gestao/painel?campanha=${campanhaId}`}>
              <Botao
                variante="contorno"
                iconeEsquerda={<BarChart3 className="h-4 w-4" aria-hidden />}
              >
                Visão geral
              </Botao>
            </Link>
            <Link to={`/gestao/respostas?campanha=${campanhaId}`}>
              <Botao
                variante="contorno"
                iconeEsquerda={<ClipboardCheck className="h-4 w-4" aria-hidden />}
              >
                Respostas
              </Botao>
            </Link>
            <Link to={`/gestao/ideias?campanha=${campanhaId}`}>
              <Botao
                variante="contorno"
                iconeEsquerda={<Lightbulb className="h-4 w-4" aria-hidden />}
              >
                Ideias
              </Botao>
            </Link>
            <Link to={`/telao/${campanhaId}`} target="_blank" rel="noreferrer">
              <Botao
                variante="contorno"
                iconeEsquerda={<MonitorPlay className="h-4 w-4" aria-hidden />}
              >
                Telão
              </Botao>
            </Link>
            {/* O teste se controla pelo cartão "Esta é uma campanha de teste". */}
            {!dados.eh_teste && dados.status === 'RASCUNHO' && (
              <Botao
                variante="secundario"
                carregando={publicar.isPending}
                disabled={!prontidao.data?.pronta}
                onClick={() => publicar.mutate()}
                iconeEsquerda={<Rocket className="h-4 w-4" aria-hidden />}
              >
                Publicar
              </Botao>
            )}
            {!dados.eh_teste && dados.status === 'PUBLICADA' && (
              <>
                <Botao
                  variante="contorno"
                  carregando={sincronizar.isPending}
                  onClick={() => sincronizar.mutate()}
                  iconeEsquerda={<UserPlus className="h-4 w-4" aria-hidden />}
                >
                  Inscrever novos
                </Botao>
                <Botao
                  variante="sutil"
                  carregando={reabrir.isPending}
                  onClick={() => reabrir.mutate()}
                  iconeEsquerda={<Undo2 className="h-4 w-4" aria-hidden />}
                >
                  Voltar ao rascunho
                </Botao>
                <Botao
                  variante="contorno"
                  carregando={encerrar.isPending}
                  onClick={() => encerrar.mutate()}
                  iconeEsquerda={<Lock className="h-4 w-4" aria-hidden />}
                >
                  Encerrar
                </Botao>
              </>
            )}
            {!dados.eh_teste && (dados.status === 'RASCUNHO' || dados.status === 'ENCERRADA') && (
              <Botao
                variante="contorno"
                carregando={arquivar.isPending}
                onClick={() => {
                  if (
                    window.confirm(
                      `Arquivar "${dados.nome}"? Ela sai de circulação; respostas, pontuações e históricos ficam preservados.`,
                    )
                  ) {
                    arquivar.mutate()
                  }
                }}
                iconeEsquerda={<Archive className="h-4 w-4" aria-hidden />}
              >
                Arquivar
              </Botao>
            )}
            {!dados.eh_teste && (
              <Botao
                variante="sutil"
                className="text-red-600 hover:bg-red-50"
                onClick={() => setExcluindo(true)}
                iconeEsquerda={<Trash2 className="h-4 w-4" aria-hidden />}
              >
                Excluir
              </Botao>
            )}
          </div>
        </div>
      </Cartao>

      <AmbienteDeTeste campanha={dados} />

      {/* ---------------------------------------------------------------- */}
      {dados.status === 'RASCUNHO' && prontidao.data && (
        <Cartao>
          <h2 className="text-lg font-bold text-azul-900">Pronta para publicar?</h2>
          {prontidao.data.pronta ? (
            <div className="mt-3">
              <Alerta tipo="sucesso" titulo="Tudo certo">
                A campanha pode ser publicada. Ao publicar, todos os colaboradores ativos são
                inscritos e recebem seu passaporte.
              </Alerta>
            </div>
          ) : (
            <>
              <p className="mt-1 text-sm text-slate-600">
                Resolva os pontos abaixo antes de publicar.
              </p>
              <ul className="mt-4 space-y-2">
                {prontidao.data.pendencias.map((pendencia, indice) => (
                  <li
                    key={`${pendencia.campo}-${indice}`}
                    className="flex gap-2 rounded-xl bg-amarelo-400/15 px-3 py-2 text-sm text-slate-700"
                  >
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-laranja-500" />
                    <span className="flex-1">{pendencia.mensagem}</span>
                    {pendencia.campo === 'gestores' && eu && (
                      <Botao
                        variante="secundario"
                        className="!min-h-9 !px-3 !text-xs"
                        carregando={assumir.isPending}
                        onClick={() => assumir.mutate()}
                      >
                        Assumir como responsável
                      </Botao>
                    )}
                  </li>
                ))}
              </ul>
            </>
          )}
        </Cartao>
      )}

      {/* ---------------------------------------------------------------- */}
      {dados.status !== 'RASCUNHO' && (
        <CartaoHomologacao
          campanhaId={campanhaId}
          homologada={dados.homologada}
          aoConcluir={(mensagem) => {
            setErro(null)
            setAviso(mensagem)
            recarregar()
          }}
          aoFalhar={(mensagem) => {
            setAviso(null)
            setErro(mensagem)
          }}
        />
      )}

      {/* ---------------------------------------------------------------- */}
      <FormularioDados
        campanha={dados}
        editavel={editavel}
        aoSalvar={(mensagem) => {
          setErro(null)
          setAviso(mensagem)
          recarregar()
        }}
        aoFalhar={(mensagem) => {
          setAviso(null)
          setErro(mensagem)
        }}
      />

      {/* ---------------------------------------------------------------- */}
      <CartaoEstacoes
        campanhaId={campanhaId}
        editavel={editavel}
        aoAvisar={(mensagem) => {
          setErro(null)
          setAviso(mensagem)
          recarregar()
        }}
        aoFalhar={(mensagem) => {
          setAviso(null)
          setErro(mensagem)
        }}
      />
    </div>
  )
}

// --------------------------------------------------------------------------
// Estações e calendário
// --------------------------------------------------------------------------
/**
 * Estações da campanha com a programação de cada uma.
 *
 * Usado na página da campanha e no Calendário de Desafios do menu.
 */
export function CartaoEstacoes({
  campanhaId,
  editavel,
  aoAvisar,
  aoFalhar,
}: {
  campanhaId: number
  editavel: boolean
  aoAvisar: (mensagem: string) => void
  aoFalhar: (mensagem: string) => void
}) {
  const estacoes = useQuery({
    queryKey: ['campanha', campanhaId, 'estacoes'],
    queryFn: async () =>
      (await api.get<Estacao[]>(`/api/v1/campanhas/${campanhaId}/estacoes`)).data,
  })

  return (
    <Cartao>
      <h2 className="text-lg font-bold text-azul-900">Estações e calendário</h2>
      <p className="mt-1 text-sm text-slate-600">
        Cada estação é liberada no dia e horário definidos aqui, no fuso de São Paulo.
      </p>

      {estacoes.isPending ? (
        <Carregando texto="Carregando estações…" />
      ) : estacoes.isError ? (
        <div className="mt-4">
          <Alerta tipo="erro">{mensagemDeErro(estacoes.error)}</Alerta>
        </div>
      ) : estacoes.data.length === 0 ? (
        editavel ? (
          <CriarJornadaPadrao campanhaId={campanhaId} aoCriar={aoAvisar} aoFalhar={aoFalhar} />
        ) : (
          <p className="py-8 text-center text-sm text-slate-500">
            Esta campanha não tem estações.
          </p>
        )
      ) : (
        <ul className="mt-5 space-y-4">
          {estacoes.data.map((estacao) => (
            <LinhaEstacao
              key={estacao.id}
              campanhaId={campanhaId}
              estacao={estacao}
              editavel={editavel}
              aoSalvar={aoAvisar}
              aoFalhar={aoFalhar}
            />
          ))}
        </ul>
      )}

      {editavel && estacoes.isSuccess && (
        <NovaEstacao campanhaId={campanhaId} aoCriar={aoAvisar} aoFalhar={aoFalhar} />
      )}
    </Cartao>
  )
}

// --------------------------------------------------------------------------
// Criação de estações pela tela
// --------------------------------------------------------------------------
interface CriacaoEstacaoProps {
  campanhaId: number
  aoCriar: (mensagem: string) => void
  aoFalhar: (mensagem: string) => void
}

/**
 * Campanha criada pela tela nasce sem estações. Sem este atalho, o gestor não
 * tinha onde vincular perguntas e o Banco de Questões ficava vazio.
 */
function CriarJornadaPadrao({ campanhaId, aoCriar, aoFalhar }: CriacaoEstacaoProps) {
  const [horario, setHorario] = useState('08:00')

  const criar = useMutation({
    mutationFn: async () => {
      await api.post(`/api/v1/campanhas/${campanhaId}/estacoes/padrao`, { horario })
    },
    onSuccess: () =>
      aoCriar('Seis estações criadas, uma por dia a partir do início da campanha.'),
    onError: (falha) => aoFalhar(mensagemDeErro(falha)),
  })

  return (
    <div className="mt-5 rounded-xl border-2 border-dashed border-azul-200 bg-azul-50/40 p-5">
      <p className="font-semibold text-azul-900">Esta campanha ainda não tem estações.</p>
      <p className="mt-1 text-sm text-slate-600">
        Crie as seis estações da jornada — Perceber, Fazer, Decidir, Agir, Avaliar e Melhorar —
        com uma liberação por dia a partir do início da campanha. Nomes, mensagens e datas
        podem ser ajustados depois. Ou adicione as estações uma a uma, abaixo.
      </p>
      <div className="mt-4 flex flex-wrap items-end gap-3">
        <div className="w-36">
          <Campo
            rotulo="Liberação diária"
            type="time"
            value={horario}
            onChange={(evento) => setHorario(evento.target.value)}
            required
          />
        </div>
        <Botao
          variante="secundario"
          carregando={criar.isPending}
          disabled={!horario}
          onClick={() => criar.mutate()}
          iconeEsquerda={<Plus className="h-4 w-4" aria-hidden />}
        >
          Criar as seis estações da jornada
        </Botao>
      </div>
    </div>
  )
}

const ATITUDES = Object.keys(ROTULO_ATITUDE) as (keyof typeof ROTULO_ATITUDE)[]

function NovaEstacao({ campanhaId, aoCriar, aoFalhar }: CriacaoEstacaoProps) {
  const [aberta, setAberta] = useState(false)
  const [nome, setNome] = useState('')
  const [atitude, setAtitude] = useState<string>('PERCEBER')
  const [descricao, setDescricao] = useState('')
  const [mensagem, setMensagem] = useState('')

  const criar = useMutation({
    mutationFn: async () => {
      await api.post(`/api/v1/campanhas/${campanhaId}/estacoes`, {
        nome,
        atitude,
        descricao: descricao || null,
        mensagem_educativa: mensagem || null,
      })
    },
    onSuccess: () => {
      aoCriar(`Estação "${nome}" criada. Programe a liberação dela acima.`)
      setNome('')
      setDescricao('')
      setMensagem('')
      setAberta(false)
    },
    onError: (falha) => aoFalhar(mensagemDeErro(falha)),
  })

  if (!aberta) {
    return (
      <div className="mt-5">
        <Botao
          variante="contorno"
          onClick={() => setAberta(true)}
          iconeEsquerda={<Plus className="h-4 w-4" aria-hidden />}
        >
          Adicionar estação
        </Botao>
      </div>
    )
  }

  return (
    <form
      className="mt-5 grid gap-4 rounded-xl border border-slate-200 p-5 sm:grid-cols-2"
      onSubmit={(evento: FormEvent) => {
        evento.preventDefault()
        criar.mutate()
      }}
    >
      <h3 className="font-semibold text-azul-900 sm:col-span-2">Nova estação</h3>
      <Campo
        rotulo="Nome"
        value={nome}
        onChange={(evento) => setNome(evento.target.value)}
        required
        minLength={3}
        autoFocus
      />
      <Selecao
        rotulo="Atitude"
        value={atitude}
        onChange={(evento) => setAtitude(evento.target.value)}
      >
        {ATITUDES.map((chave) => (
          <option key={chave} value={chave}>
            {ROTULO_ATITUDE[chave]}
          </option>
        ))}
      </Selecao>
      <div className="sm:col-span-2">
        <Campo
          rotulo="Descrição (opcional)"
          value={descricao}
          onChange={(evento) => setDescricao(evento.target.value)}
        />
      </div>
      <div className="sm:col-span-2">
        <Campo
          rotulo="Mensagem educativa (opcional)"
          value={mensagem}
          onChange={(evento) => setMensagem(evento.target.value)}
          auxiliar="Mostrada ao participante ao concluir a estação."
        />
      </div>
      <div className="flex flex-wrap gap-3 sm:col-span-2">
        <Botao type="submit" carregando={criar.isPending}>
          Criar estação
        </Botao>
        <Botao type="button" variante="sutil" onClick={() => setAberta(false)}>
          Cancelar
        </Botao>
      </div>
    </form>
  )
}

// --------------------------------------------------------------------------
interface HomologacaoProps {
  campanhaId: number
  homologada: boolean
  aoConcluir: (mensagem: string) => void
  aoFalhar: (mensagem: string) => void
}

/** Homologação do ranking final (seção 15.2). */
function CartaoHomologacao({
  campanhaId,
  homologada,
  aoConcluir,
  aoFalhar,
}: HomologacaoProps) {
  const prontidao = useQuery({
    queryKey: ['campanha', campanhaId, 'homologacao'],
    queryFn: async () =>
      (
        await api.get<ProntidaoHomologacao>(`/api/v1/campanhas/${campanhaId}/homologacao`)
      ).data,
  })

  // Empate no pódio: o dossiê decide por sorteio no encerramento. A gestão
  // sorteia fora do sistema e informa aqui a ordem que saiu.
  const empates = prontidao.data?.empates_no_podio ?? []
  const [ordens, setOrdens] = useState<Record<number, number[]>>({})
  const [sorteioConfirmado, setSorteioConfirmado] = useState(false)

  useEffect(() => {
    setOrdens(
      Object.fromEntries(
        (prontidao.data?.empates_no_podio ?? []).map((empate) => [
          empate.posicao,
          empate.participantes.map((pessoa) => pessoa.id),
        ]),
      ),
    )
    setSorteioConfirmado(false)
  }, [prontidao.data])

  function mover(posicao: number, indice: number, deslocamento: -1 | 1) {
    setOrdens((atual) => {
      const ordem = [...(atual[posicao] ?? [])]
      const destino = indice + deslocamento
      if (destino < 0 || destino >= ordem.length) return atual
      ;[ordem[indice], ordem[destino]] = [ordem[destino], ordem[indice]]
      return { ...atual, [posicao]: ordem }
    })
    setSorteioConfirmado(false)
  }

  const homologar = useMutation({
    mutationFn: async () => {
      const resposta = await api.post<{ mensagem: string }>(
        `/api/v1/campanhas/${campanhaId}/homologar`,
        {
          sorteios: empates.map((empate) => ({
            posicao: empate.posicao,
            ordem: ordens[empate.posicao] ?? empate.participantes.map((pessoa) => pessoa.id),
          })),
        },
      )
      return resposta.data
    },
    onSuccess: (dados) => aoConcluir(dados.mensagem),
    onError: (falha) => aoFalhar(mensagemDeErro(falha)),
  })

  return (
    <Cartao>
      <h2 className="text-lg font-bold text-azul-900">Homologação do ranking</h2>

      {homologada ? (
        <div className="mt-3">
          <Alerta tipo="sucesso" titulo="Ranking homologado">
            A classificação está congelada e a pontuação não pode mais ser alterada. Reabrir
            exige procedimento administrativo, exclusivo do administrador.
          </Alerta>
        </div>
      ) : (
        <>
          <p className="mt-1 text-sm text-slate-600">
            Enquanto não houver homologação, a classificação é provisória.
          </p>

          {prontidao.data && prontidao.data.pendencias.length > 0 && (
            <ul className="mt-4 space-y-2">
              {prontidao.data.pendencias.map((pendencia) => (
                <li
                  key={pendencia}
                  className="flex gap-2 rounded-xl bg-amarelo-400/15 px-3 py-2 text-sm text-slate-700"
                >
                  <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-laranja-500" />
                  {pendencia}
                </li>
              ))}
            </ul>
          )}

          {empates.length > 0 && (
            <div className="mt-4 rounded-xl border border-amarelo-400/60 bg-amarelo-400/10 p-4">
              <p className="font-semibold text-azul-900">Empate no pódio</p>
              <p className="mt-1 text-sm text-slate-600">
                Pontos, estações concluídas, notas máximas e itens afetados no Contra o Relógio
                não desempataram. Faça o sorteio do encerramento e deixe os nomes na ordem
                sorteada.
              </p>

              {empates.map((empate) => {
                const ordem =
                  ordens[empate.posicao] ?? empate.participantes.map((pessoa) => pessoa.id)
                const nome = (id: number) =>
                  empate.participantes.find((pessoa) => pessoa.id === id)?.nome_completo ?? ''
                return (
                  <div key={empate.posicao} className="mt-4">
                    <p className="text-sm font-semibold text-slate-700">
                      {empate.posicao}ª colocação · {formatarPontos(empate.pontos)} pontos
                    </p>
                    <ol className="mt-2 space-y-1.5">
                      {ordem.map((id, indice) => (
                        <li
                          key={id}
                          className="flex items-center gap-3 rounded-lg bg-white px-3 py-2 text-sm"
                        >
                          <span className="w-8 font-bold text-azul-900">
                            {empate.posicao + indice}º
                          </span>
                          <span className="min-w-0 flex-1 truncate">{nome(id)}</span>
                          <button
                            type="button"
                            onClick={() => mover(empate.posicao, indice, -1)}
                            disabled={indice === 0}
                            aria-label={`Subir ${nome(id)}`}
                            className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-slate-600 hover:bg-slate-100 disabled:opacity-30"
                          >
                            <ArrowUp className="h-4 w-4" aria-hidden />
                          </button>
                          <button
                            type="button"
                            onClick={() => mover(empate.posicao, indice, 1)}
                            disabled={indice === ordem.length - 1}
                            aria-label={`Descer ${nome(id)}`}
                            className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-slate-600 hover:bg-slate-100 disabled:opacity-30"
                          >
                            <ArrowDown className="h-4 w-4" aria-hidden />
                          </button>
                        </li>
                      ))}
                    </ol>
                  </div>
                )
              })}

              <label className="mt-4 flex cursor-pointer items-start gap-3 text-sm">
                <input
                  type="checkbox"
                  checked={sorteioConfirmado}
                  onChange={(e) => setSorteioConfirmado(e.target.checked)}
                  className="mt-0.5 h-5 w-5 shrink-0 rounded border-slate-300 accent-azul-900"
                />
                <span className="text-slate-700">
                  O sorteio foi feito e a ordem acima é o resultado. Ela fica registrada no
                  histórico administrativo.
                </span>
              </label>
            </div>
          )}

          <div className="mt-4">
            <Botao
              variante="secundario"
              carregando={homologar.isPending}
              disabled={!prontidao.data?.pronta || (empates.length > 0 && !sorteioConfirmado)}
              onClick={() => homologar.mutate()}
              iconeEsquerda={<Gavel className="h-4 w-4" aria-hidden />}
            >
              Homologar ranking final
            </Botao>
          </div>
        </>
      )}
    </Cartao>
  )
}

// --------------------------------------------------------------------------
interface FormularioDadosProps {
  campanha: CampanhaDetalhe
  editavel: boolean
  aoSalvar: (mensagem: string) => void
  aoFalhar: (mensagem: string) => void
}

function FormularioDados({ campanha, editavel, aoSalvar, aoFalhar }: FormularioDadosProps) {
  const [form, setForm] = useState({
    nome: campanha.nome,
    tema: campanha.tema ?? '',
    subtitulo: campanha.subtitulo ?? '',
    hashtag: campanha.hashtag ?? '',
    data_inicio: campanha.data_inicio,
    data_fim: campanha.data_fim,
    mensagem_inicial: campanha.mensagem_inicial ?? '',
    mensagem_final: campanha.mensagem_final ?? '',
    curiosidade_encerramento: curiosidadeNoFormulario(
      campanha.curiosidade_encerramento,
      campanha.curiosidade_encerramento_sugerida,
    ),
    curiosidade_aquecimento: campanha.curiosidade_aquecimento ?? '',
    politica_atraso: campanha.politica_atraso,
    permite_resposta_atrasada: campanha.permite_resposta_atrasada,
    permite_revisao: campanha.permite_revisao,
    pontuacao_maxima_sugestao: campanha.pontuacao_maxima_sugestao,
    sugestoes_ate: campanha.sugestoes_ate ?? '',
    posicoes_podio: campanha.posicoes_podio,
  })

  useEffect(() => {
    setForm({
      nome: campanha.nome,
      tema: campanha.tema ?? '',
      subtitulo: campanha.subtitulo ?? '',
      hashtag: campanha.hashtag ?? '',
      data_inicio: campanha.data_inicio,
      data_fim: campanha.data_fim,
      mensagem_inicial: campanha.mensagem_inicial ?? '',
      mensagem_final: campanha.mensagem_final ?? '',
      curiosidade_encerramento: curiosidadeNoFormulario(
        campanha.curiosidade_encerramento,
        campanha.curiosidade_encerramento_sugerida,
      ),
      curiosidade_aquecimento: campanha.curiosidade_aquecimento ?? '',
      politica_atraso: campanha.politica_atraso,
      permite_resposta_atrasada: campanha.permite_resposta_atrasada,
      permite_revisao: campanha.permite_revisao,
      pontuacao_maxima_sugestao: campanha.pontuacao_maxima_sugestao,
      sugestoes_ate: campanha.sugestoes_ate ?? '',
      posicoes_podio: campanha.posicoes_podio,
    })
  }, [campanha])

  const salvar = useMutation({
    mutationFn: async () => {
      await api.patch(`/api/v1/campanhas/${campanha.id}`, {
        ...form,
        curiosidade_encerramento: curiosidadeParaSalvar(
          form.curiosidade_encerramento,
          campanha.curiosidade_encerramento_sugerida,
        ),
        curiosidade_aquecimento: form.curiosidade_aquecimento.trim() || null,
        sugestoes_ate: form.sugestoes_ate || null,
      })
    },
    onSuccess: () => aoSalvar('Campanha atualizada.'),
    onError: (falha) => aoFalhar(mensagemDeErro(falha)),
  })

  function atualizar<C extends keyof typeof form>(campo: C, valor: (typeof form)[C]) {
    setForm((atual) => ({ ...atual, [campo]: valor }))
  }

  function aoEnviar(evento: FormEvent) {
    evento.preventDefault()
    salvar.mutate()
  }

  return (
    <Cartao id="dados" className="scroll-mt-24">
      <h2 className="text-lg font-bold text-azul-900">Dados da campanha</h2>

      {!editavel && (
        <div className="mt-3">
          <Alerta tipo="info">
            A campanha está {ROTULO_STATUS_CAMPANHA[campanha.status].toLowerCase()}: o conteúdo
            virou histórico e não pode mais ser alterado.
          </Alerta>
        </div>
      )}

      <form onSubmit={aoEnviar} className="mt-4 grid gap-4 sm:grid-cols-2" noValidate>
        <fieldset disabled={!editavel} className="contents">
          <div className="sm:col-span-2">
            <Campo
              rotulo="Nome"
              value={form.nome}
              onChange={(e) => atualizar('nome', e.target.value)}
              required
            />
          </div>
          <div className="sm:col-span-2">
            <Campo
              rotulo="Tema"
              value={form.tema}
              onChange={(e) => atualizar('tema', e.target.value)}
            />
          </div>
          <Campo
            rotulo="Subtítulo"
            value={form.subtitulo}
            onChange={(e) => atualizar('subtitulo', e.target.value)}
          />
          <Campo
            rotulo="Hashtag"
            value={form.hashtag}
            onChange={(e) => atualizar('hashtag', e.target.value)}
          />
          <Campo
            rotulo="Início"
            type="date"
            value={form.data_inicio}
            onChange={(e) => atualizar('data_inicio', e.target.value)}
          />
          <Campo
            rotulo="Encerramento"
            type="date"
            value={form.data_fim}
            onChange={(e) => atualizar('data_fim', e.target.value)}
            erro={
              form.data_fim < form.data_inicio
                ? 'O encerramento não pode vir antes do início.'
                : undefined
            }
          />

          <div className="sm:col-span-2">
            <label className="rotulo" htmlFor="mensagem-inicial">
              Mensagem de abertura
            </label>
            <textarea
              id="mensagem-inicial"
              rows={3}
              value={form.mensagem_inicial}
              onChange={(e) => atualizar('mensagem_inicial', e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-4 py-3 text-base text-slate-900 focus:border-laranja-500"
            />
          </div>
          <div className="sm:col-span-2">
            <label className="rotulo" htmlFor="mensagem-final">
              Mensagem de conclusão
            </label>
            <textarea
              id="mensagem-final"
              rows={3}
              value={form.mensagem_final}
              onChange={(e) => atualizar('mensagem_final', e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-4 py-3 text-base text-slate-900 focus:border-laranja-500"
            />
          </div>
          <div className="sm:col-span-2">
            <label className="rotulo" htmlFor="curiosidade-aquecimento">
              Aquecimento (antes da primeira estação)
            </label>
            <textarea
              id="curiosidade-aquecimento"
              rows={3}
              maxLength={600}
              value={form.curiosidade_aquecimento}
              onChange={(e) => atualizar('curiosidade_aquecimento', e.target.value)}
              placeholder="Ex.: Segunda começa a Semana da Qualidade! Prepare o seu passaporte."
              className="w-full rounded-xl border border-slate-300 px-4 py-3 text-base text-slate-900 focus:border-laranja-500"
            />
            <p className="mt-1 text-xs text-slate-500">
              Aparece na tela inicial, com o título “Falta pouco!”, só até a primeira estação
              abrir. Em branco, nada aparece.
            </p>
          </div>
          <div className="sm:col-span-2">
            <CampoCuriosidade
              id="curiosidade-encerramento"
              rotulo="Curiosidade do encerramento"
              auxiliar='O "Você sabia?" da tela inicial no último dia, quando não abre estação nova.'
              valor={form.curiosidade_encerramento}
              sugestao={campanha.curiosidade_encerramento_sugerida}
              aoMudar={(valor) => atualizar('curiosidade_encerramento', valor)}
            />
          </div>

          <Selecao
            rotulo="Política de atraso"
            value={form.politica_atraso}
            onChange={(e) =>
              atualizar('politica_atraso', e.target.value as typeof form.politica_atraso)
            }
            auxiliar="O padrão de 2026 divide os pontos por (dias de atraso + 1)."
          >
            <option value="DIVISOR_DIAS_MAIS_UM">Regressiva: pontos ÷ (dias + 1)</option>
            <option value="SEM_REDUCAO">Sem redução por atraso</option>
          </Selecao>

          <Campo
            rotulo="Pontuação máxima da sugestão"
            type="number"
            min={0}
            step="0.01"
            value={form.pontuacao_maxima_sugestao}
            onChange={(e) => atualizar('pontuacao_maxima_sugestao', e.target.value)}
            auxiliar="Teto que o gestor pode atribuir na avaliação. Com 0, a sugestão vira ideia sem pontos (Ideia que Vale)."
          />

          <Campo
            rotulo="Ideias aceitas até"
            type="date"
            min={form.data_inicio}
            max={form.data_fim}
            value={form.sugestoes_ate}
            onChange={(e) => atualizar('sugestoes_ate', e.target.value)}
            auxiliar="Último dia para enviar a Ideia que Vale (vale até 23h59). Depois, o envio fecha e a equipe avalia. Em branco, sem prazo próprio."
            erro={
              form.sugestoes_ate &&
              (form.sugestoes_ate < form.data_inicio || form.sugestoes_ate > form.data_fim)
                ? 'Escolha um dia dentro do período da campanha.'
                : undefined
            }
          />

          <Campo
            rotulo="Posições do pódio"
            type="number"
            min={1}
            max={50}
            step={1}
            value={form.posicoes_podio}
            onChange={(e) => atualizar('posicoes_podio', Number(e.target.value))}
            auxiliar="Quantas colocações aparecem em destaque no ranking e no telão (3, 5, 10…)."
          />

          <label className="flex cursor-pointer items-start gap-3 text-sm sm:col-span-2">
            <input
              type="checkbox"
              checked={form.permite_resposta_atrasada}
              onChange={(e) => atualizar('permite_resposta_atrasada', e.target.checked)}
              className="mt-0.5 h-5 w-5 shrink-0 rounded border-slate-300 accent-azul-900"
            />
            <span>
              <span className="font-semibold text-slate-800">Aceitar respostas atrasadas</span>
              <span className="mt-0.5 block text-slate-600">
                Quem perder o dia ainda responde, recebendo a fração de pontos da regra
                regressiva.
              </span>
            </span>
          </label>

          <label className="flex cursor-pointer items-start gap-3 text-sm sm:col-span-2">
            <input
              type="checkbox"
              checked={form.permite_revisao}
              onChange={(e) => atualizar('permite_revisao', e.target.checked)}
              className="mt-0.5 h-5 w-5 shrink-0 rounded border-slate-300 accent-azul-900"
            />
            <span>
              <span className="font-semibold text-slate-800">Permitir revisão</span>
              <span className="mt-0.5 block text-slate-600">
                O participante pode refazer uma pergunta já respondida só para aprender, sem
                pontos. Desligada, cada estação vale uma única partida.
              </span>
            </span>
          </label>

          <div className="sm:col-span-2">
            <Botao
              type="submit"
              carregando={salvar.isPending}
              disabled={!editavel || form.data_fim < form.data_inicio}
              iconeEsquerda={<Save className="h-4 w-4" aria-hidden />}
            >
              Salvar dados
            </Botao>
          </div>
        </fieldset>
      </form>
    </Cartao>
  )
}

// --------------------------------------------------------------------------
// Curiosidade do dia: o campo já abre com a sugestão do sistema, e salvar a
// sugestão sem mudar (ou o campo vazio) grava vazio — que mostra a sugestão.
function curiosidadeNoFormulario(atual: string | null, sugestao: string): string {
  return atual?.trim() ? atual : sugestao
}

function curiosidadeParaSalvar(valor: string, sugestao: string): string | null {
  const limpo = valor.trim()
  return limpo && limpo !== sugestao.trim() ? limpo : null
}

function CampoCuriosidade({
  id,
  rotulo,
  auxiliar,
  valor,
  sugestao,
  aoMudar,
}: {
  id: string
  rotulo: string
  auxiliar: string
  valor: string
  sugestao: string
  aoMudar: (valor: string) => void
}) {
  const ehSugestao = valor.trim() === sugestao.trim()
  return (
    <div>
      <label className="rotulo" htmlFor={id}>
        {rotulo}
      </label>
      <textarea
        id={id}
        rows={3}
        maxLength={600}
        value={valor}
        onChange={(e) => aoMudar(e.target.value)}
        className="w-full rounded-xl border border-slate-300 px-4 py-3 text-base text-slate-900 focus:border-laranja-500"
      />
      <div className="mt-1 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
        <span>
          {auxiliar} {ehSugestao ? 'Este é o texto sugerido.' : 'Em branco, volta o texto sugerido.'}
        </span>
        {!ehSugestao && (
          <button
            type="button"
            onClick={() => aoMudar(sugestao)}
            className="font-semibold text-azul-700 underline underline-offset-2 hover:text-azul-900"
          >
            Usar a sugestão
          </button>
        )}
      </div>
    </div>
  )
}

// --------------------------------------------------------------------------
interface LinhaEstacaoProps {
  campanhaId: number
  estacao: Estacao
  editavel: boolean
  aoSalvar: (mensagem: string) => void
  aoFalhar: (mensagem: string) => void
}

function LinhaEstacao({
  campanhaId,
  estacao,
  editavel,
  aoSalvar,
  aoFalhar,
}: LinhaEstacaoProps) {
  const [liberarEm, setLiberarEm] = useState(paraEntradaDataHora(estacao.desafio?.liberar_em))
  const [encerrarEm, setEncerrarEm] = useState(
    paraEntradaDataHora(estacao.desafio?.encerrar_em),
  )
  const [pontos, setPontos] = useState(estacao.desafio?.pontuacao_maxima ?? '0.00')
  const [curiosidade, setCuriosidade] = useState(
    curiosidadeNoFormulario(estacao.curiosidade, estacao.curiosidade_sugerida),
  )

  useEffect(() => {
    setLiberarEm(paraEntradaDataHora(estacao.desafio?.liberar_em))
    setEncerrarEm(paraEntradaDataHora(estacao.desafio?.encerrar_em))
    setPontos(estacao.desafio?.pontuacao_maxima ?? '0.00')
    setCuriosidade(curiosidadeNoFormulario(estacao.curiosidade, estacao.curiosidade_sugerida))
  }, [estacao])

  const salvarCuriosidade = useMutation({
    mutationFn: async () => {
      await api.patch(`/api/v1/campanhas/${campanhaId}/estacoes/${estacao.id}`, {
        curiosidade: curiosidadeParaSalvar(curiosidade, estacao.curiosidade_sugerida),
      })
    },
    onSuccess: () => aoSalvar(`Curiosidade da estação ${estacao.ordem} salva.`),
    onError: (falha) => aoFalhar(mensagemDeErro(falha)),
  })

  const salvar = useMutation({
    mutationFn: async () => {
      await api.put(`/api/v1/campanhas/${campanhaId}/estacoes/${estacao.id}/desafio`, {
        dia: estacao.ordem,
        liberar_em: liberarEm,
        encerrar_em: encerrarEm || null,
        pontuacao_maxima: pontos,
      })
    },
    onSuccess: () => aoSalvar(`Calendário da estação ${estacao.ordem} atualizado.`),
    onError: (falha) => aoFalhar(mensagemDeErro(falha)),
  })

  const liberarAgora = useMutation({
    mutationFn: async () => {
      await api.post(`/api/v1/campanhas/${campanhaId}/estacoes/${estacao.id}/liberar`)
    },
    onSuccess: () => aoSalvar(`Estação ${estacao.ordem} liberada.`),
    onError: (falha) => aoFalhar(mensagemDeErro(falha)),
  })

  const bloquear = useMutation({
    mutationFn: async () => {
      await api.post(`/api/v1/campanhas/${campanhaId}/estacoes/${estacao.id}/bloquear`)
    },
    onSuccess: () => aoSalvar(`Estação ${estacao.ordem} bloqueada.`),
    onError: (falha) => aoFalhar(mensagemDeErro(falha)),
  })

  const bloqueada = estacao.estado?.situacao === 'BLOQUEADO'
  const pelaGestao = estacao.estado?.bloqueado_pela_gestao ?? false
  const programadaParaDepois =
    estacao.desafio != null && new Date(estacao.desafio.liberar_em).getTime() > Date.now()
  // Aberta antes do dia programado: o atraso só conta a partir daquele dia.
  const antecipada =
    !bloqueada && programadaParaDepois && estacao.desafio?.liberado_manualmente_em != null

  function confirmarBloqueio() {
    const efeito = programadaParaDepois
      ? `Ela volta a abrir sozinha em ${formatarDataHora(estacao.desafio?.liberar_em ?? null)}, como programado.`
      : 'Ela fica fechada até alguém usar "Liberar agora" ou programar uma nova data de liberação.'
    if (
      window.confirm(
        `Bloquear a estação ${estacao.ordem} (${estacao.nome})?\n\n` +
          'Os colaboradores deixam de ver e de responder o desafio. ' +
          `${efeito}\n\nRespostas e pontos já registrados não mudam.`,
      )
    ) {
      bloquear.mutate()
    }
  }

  return (
    <li className="rounded-xl border border-slate-200 p-4">
      <div className="flex flex-wrap items-center gap-3">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-azul-900 text-sm font-bold text-white">
          {estacao.ordem}
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate font-semibold text-slate-800">{estacao.nome}</p>
          <p className="text-xs font-semibold uppercase tracking-wide text-laranja-700">
            {ROTULO_ATITUDE[estacao.atitude]}
          </p>
        </div>

        {estacao.estado && (
          <span
            className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ${
              pelaGestao
                ? 'bg-red-50 text-red-700'
                : bloqueada
                  ? 'bg-slate-100 text-slate-500'
                  : estacao.estado.situacao === 'ENCERRADO'
                    ? 'bg-azul-50 text-azul-900'
                    : 'bg-emerald-50 text-emerald-700'
            }`}
          >
            {pelaGestao
              ? 'Bloqueado pela gestão'
              : ROTULO_SITUACAO_DESAFIO[estacao.estado.situacao]}
          </span>
        )}

        <span
          className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ${
            estacao.questoes_publicadas > 0
              ? 'bg-emerald-50 text-emerald-700'
              : 'bg-red-50 text-red-700'
          }`}
        >
          {estacao.questoes_publicadas} pergunta(s)
        </span>
      </div>

      <div className="mt-4 grid gap-3 sm:grid-cols-3">
        <fieldset disabled={!editavel} className="contents">
          <Campo
            rotulo="Libera em"
            type="datetime-local"
            value={liberarEm}
            onChange={(e) => setLiberarEm(e.target.value)}
          />
          <Campo
            rotulo="Encerra em (opcional)"
            type="datetime-local"
            value={encerrarEm}
            onChange={(e) => setEncerrarEm(e.target.value)}
          />
          <Campo
            rotulo="Pontuação máxima"
            type="number"
            min={0}
            step="0.01"
            value={pontos}
            onChange={(e) => setPontos(e.target.value)}
          />
        </fieldset>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Botao
          carregando={salvar.isPending}
          disabled={!editavel || !liberarEm}
          onClick={() => salvar.mutate()}
          iconeEsquerda={<Save className="h-4 w-4" aria-hidden />}
        >
          Salvar
        </Botao>

        {bloqueada && editavel && (
          <Botao
            variante="contorno"
            carregando={liberarAgora.isPending}
            onClick={() => liberarAgora.mutate()}
            iconeEsquerda={<Unlock className="h-4 w-4" aria-hidden />}
          >
            Liberar agora
          </Botao>
        )}

        {estacao.estado && !bloqueada && editavel && (
          <Botao
            variante="contorno"
            carregando={bloquear.isPending}
            onClick={confirmarBloqueio}
            className="!border-red-300 !text-red-700 hover:!bg-red-50"
            iconeEsquerda={<Lock className="h-4 w-4" aria-hidden />}
          >
            Bloquear
          </Botao>
        )}

        {estacao.estado && !bloqueada && (
          <span className="inline-flex items-center gap-1.5 text-xs text-slate-500">
            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden />
            Liberada em {formatarDataHora(estacao.estado.liberado_em)}
            {antecipada && ' (antes da hora)'}
          </span>
        )}
      </div>

      {antecipada && (
        <p className="mt-2 text-xs text-slate-500">
          Aberta antes do dia programado: o atraso só começa a contar em{' '}
          {formatarDataHora(estacao.desafio?.liberar_em ?? null)}.
        </p>
      )}
      {pelaGestao && (
        <p className="mt-2 text-xs text-red-700">
          Fechada pela gestão em {formatarDataHora(estacao.desafio?.bloqueado_manualmente_em ?? null)}.
          Os colaboradores não veem o desafio até alguém usar “Liberar agora” ou programar uma
          nova data em “Libera em”. Ao reabrir, o atraso recomeça a contar dali.
        </p>
      )}

      <fieldset disabled={!editavel} className="mt-4 border-t border-slate-100 pt-4">
        <CampoCuriosidade
          id={`curiosidade-${estacao.id}`}
          rotulo="Curiosidade do dia"
          auxiliar='O "Você sabia?" da tela inicial no dia em que a estação abre.'
          valor={curiosidade}
          sugestao={estacao.curiosidade_sugerida}
          aoMudar={setCuriosidade}
        />
        <div className="mt-2">
          <Botao
            variante="contorno"
            carregando={salvarCuriosidade.isPending}
            disabled={!editavel}
            onClick={() => salvarCuriosidade.mutate()}
            iconeEsquerda={<Save className="h-4 w-4" aria-hidden />}
          >
            Salvar curiosidade
          </Botao>
        </div>
      </fieldset>
    </li>
  )
}
