import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Check, Pencil, RotateCcw, X } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Alerta, Carregando, Cartao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import type {
  ConfiguracaoTripulacoes,
  SetorConfigurado,
  TripulacaoConfigurada,
} from '@/lib/tipos'

const CHAVE = ['tripulacoes-configuracao']

/**
 * Ajuste das tripulações (Superadmin e Gestor da Qualidade).
 *
 * As 19 tripulações seguem a arte da campanha. Aqui a gestão troca o nome de
 * qualquer uma e muda a tripulação de um setor — por exemplo, pôr "T.I" junto
 * com Engenharia / Informática. Vale para todas as campanhas e fica no
 * histórico administrativo. Os setores divididos por turno não têm escolha:
 * cada pessoa vai para a tripulação do próprio turno.
 */
export default function Tripulacoes() {
  const clienteQuery = useQueryClient()
  const configuracao = useQuery({
    queryKey: CHAVE,
    queryFn: async () =>
      (await api.get<ConfiguracaoTripulacoes>('/api/v1/tripulacoes/configuracao')).data,
  })

  const [editando, setEditando] = useState<{ codigo: string; nome: string } | null>(null)
  const [soSem, setSoSem] = useState(false)
  const [aviso, setAviso] = useState<string | null>(null)
  const [erro, setErro] = useState<string | null>(null)

  function aplicar(dados: ConfiguracaoTripulacoes, mensagem: string) {
    clienteQuery.setQueryData(CHAVE, dados)
    void clienteQuery.invalidateQueries({ queryKey: ['ranking-tripulacoes'] })
    setErro(null)
    setAviso(mensagem)
  }

  function falhar(falha: unknown) {
    setAviso(null)
    setErro(mensagemDeErro(falha))
  }

  const renomear = useMutation({
    mutationFn: async ({ codigo, nome }: { codigo: string; nome: string }) =>
      (await api.patch<ConfiguracaoTripulacoes>(`/api/v1/tripulacoes/${codigo}`, { nome })).data,
    onSuccess: (dados, { codigo }) => {
      setEditando(null)
      const nome = dados.tripulacoes.find((item) => item.codigo === codigo)?.nome
      aplicar(dados, `${codigo} agora se chama ${nome}.`)
    },
    onError: falhar,
  })

  const mover = useMutation({
    mutationFn: async ({ setor, tripulacao }: { setor: SetorConfigurado; tripulacao: string }) =>
      (
        await api.put<ConfiguracaoTripulacoes>(`/api/v1/tripulacoes/setores/${setor.id}`, {
          tripulacao,
        })
      ).data,
    onSuccess: (dados, { setor }) => {
      const atual = dados.setores.find((item) => item.id === setor.id)
      const destino = dados.tripulacoes.find((item) => item.codigo === atual?.efetiva)
      aplicar(
        dados,
        destino
          ? `${setor.nome} agora está na ${destino.codigo} · ${destino.nome}.`
          : `${setor.nome} agora está sem tripulação.`,
      )
    },
    onError: falhar,
  })

  if (configuracao.isError) {
    return <Alerta tipo="erro">{mensagemDeErro(configuracao.error)}</Alerta>
  }
  if (!configuracao.data) return <Carregando texto="Carregando tripulações…" />

  const { tripulacoes, setores } = configuracao.data
  const porCodigo = new Map(tripulacoes.map((item) => [item.codigo, item]))
  const semTripulacao = (setor: SetorConfigurado) => !setor.por_turno && setor.efetiva === null
  const quantosSem = setores.filter((setor) => semTripulacao(setor) && setor.integrantes > 0).length
  const visiveis = soSem ? setores.filter(semTripulacao) : setores

  return (
    <div className="space-y-6">
      <div>
        <Link
          to="/ranking"
          className="inline-flex min-h-11 items-center gap-1 text-sm font-semibold text-azul-700 hover:text-azul-900"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden />
          Ranking
        </Link>
        <h1 className="text-2xl font-bold text-azul-900">Tripulações</h1>
        <p className="mt-1 text-sm text-slate-600">
          As 19 tripulações seguem a arte da campanha. Aqui você troca o nome de uma tripulação
          (lápis) e inclui ou tira setores dela (<strong>+ Incluir setor</strong> e o × de cada
          setor). Mudar só o nome não move ninguém. Vale para todas as campanhas, aparece na hora
          no ranking das tripulações e fica registrado no histórico.
        </p>
      </div>

      {aviso && <Alerta tipo="sucesso">{aviso}</Alerta>}
      {erro && <Alerta tipo="erro">{erro}</Alerta>}

      <div className="grid gap-6 xl:grid-cols-2 xl:items-start">
        {/* Nomes ------------------------------------------------------ */}
        <Cartao className="space-y-3">
          <h2 className="font-semibold text-azul-900">Tripulações e seus setores</h2>
          <ul className="divide-y divide-slate-200">
            {tripulacoes.map((tripulacao) => (
              <li key={tripulacao.codigo} className="space-y-2 py-2.5">
                <div className="flex items-start gap-2">
                  <CodigoTripulacao codigo={tripulacao.codigo} />
                  {editando?.codigo === tripulacao.codigo ? (
                    <form
                      className="flex min-w-0 flex-1 items-center gap-1"
                      onSubmit={(evento) => {
                        evento.preventDefault()
                        renomear.mutate(editando)
                      }}
                    >
                      <input
                        aria-label={`Novo nome da ${tripulacao.codigo}`}
                        value={editando.nome}
                        onChange={(evento) =>
                          setEditando({ codigo: tripulacao.codigo, nome: evento.target.value })
                        }
                        autoFocus
                        maxLength={160}
                        className="min-h-11 min-w-0 flex-1 rounded-xl border border-slate-300 px-3 text-sm"
                      />
                      <BotaoIcone
                        rotulo="Salvar nome"
                        tipo="submit"
                        desativado={editando.nome.trim().length < 2 || renomear.isPending}
                      >
                        <Check className="h-4 w-4" aria-hidden />
                      </BotaoIcone>
                      <BotaoIcone rotulo="Cancelar" onClick={() => setEditando(null)}>
                        <X className="h-4 w-4" aria-hidden />
                      </BotaoIcone>
                    </form>
                  ) : (
                    <>
                      <NomeTripulacao tripulacao={tripulacao} />
                      {tripulacao.nome !== tripulacao.nome_da_arte && (
                        <BotaoIcone
                          rotulo={`Voltar ao nome da arte: ${tripulacao.nome_da_arte}`}
                          desativado={renomear.isPending}
                          onClick={() =>
                            renomear.mutate({
                              codigo: tripulacao.codigo,
                              nome: tripulacao.nome_da_arte,
                            })
                          }
                        >
                          <RotateCcw className="h-4 w-4" aria-hidden />
                        </BotaoIcone>
                      )}
                      <BotaoIcone
                        rotulo={`Renomear ${tripulacao.codigo}`}
                        onClick={() =>
                          setEditando({ codigo: tripulacao.codigo, nome: tripulacao.nome })
                        }
                      >
                        <Pencil className="h-4 w-4" aria-hidden />
                      </BotaoIcone>
                    </>
                  )}
                </div>
                <SetoresDaTripulacao
                  tripulacao={tripulacao}
                  setores={setores}
                  ocupado={mover.isPending}
                  aoMover={(setor, destino) => mover.mutate({ setor, tripulacao: destino })}
                />
              </li>
            ))}
          </ul>
        </Cartao>

        {/* Setores ---------------------------------------------------- */}
        <Cartao className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-semibold text-azul-900">Todos os setores</h2>
              <p className="text-xs text-slate-500">
                {quantosSem === 0
                  ? 'Todo setor com gente tem tripulação.'
                  : `${quantosSem} setor${quantosSem === 1 ? '' : 'es'} com gente e sem tripulação.`}
              </p>
            </div>
            <label className="flex min-h-11 items-center gap-2 text-sm text-slate-700">
              <input
                type="checkbox"
                checked={soSem}
                onChange={(evento) => setSoSem(evento.target.checked)}
                className="h-5 w-5 rounded border-slate-300"
              />
              Só os sem tripulação
            </label>
          </div>

          <p className="text-xs text-slate-500">
            Injeção, Moinho, Abastecimento e Montagem se dividem por turno: cada pessoa vai para a
            tripulação do próprio turno. Quem está sem turno na Base do RH entra sozinho na
            tripulação certa ao escolher o turno no primeiro acesso.
          </p>

          {visiveis.length === 0 ? (
            <p className="py-6 text-center text-sm text-slate-500">
              {soSem ? 'Nenhum setor sem tripulação.' : 'Nenhum setor cadastrado.'}
            </p>
          ) : (
            <ul className="divide-y divide-slate-200">
              {visiveis.map((setor) => (
                <li
                  key={setor.id}
                  className="grid gap-2 py-2.5 sm:grid-cols-[minmax(0,1fr)_16rem] sm:items-center"
                >
                  <div className="min-w-0">
                    <p className="break-words font-medium text-slate-800">
                      {setor.nome}
                      {semTripulacao(setor) && (
                        <span className="ml-2 rounded-md bg-amarelo-50 px-2 py-0.5 text-[11px] font-semibold text-amarelo-900">
                          sem tripulação
                        </span>
                      )}
                    </p>
                    <p className="text-xs text-slate-500">
                      {setor.integrantes} pessoa{setor.integrantes === 1 ? '' : 's'}
                      {setor.escolha !== null && ' · escolhido pela gestão'}
                    </p>
                  </div>
                  {setor.por_turno ? (
                    <p className="rounded-xl bg-slate-50 px-3 py-2.5 text-sm text-slate-600">
                      Pelo turno de cada pessoa
                    </p>
                  ) : (
                    <select
                      aria-label={`Tripulação do setor ${setor.nome}`}
                      value={setor.escolha ?? 'PADRAO'}
                      disabled={mover.isPending}
                      onChange={(evento) =>
                        mover.mutate({ setor, tripulacao: evento.target.value })
                      }
                      className="min-h-11 w-full rounded-xl border border-slate-300 bg-white px-3 text-base text-slate-900 transition-colors focus:border-laranja-500 disabled:bg-slate-50"
                    >
                      <option value="PADRAO">
                        {setor.padrao
                          ? `Como na arte: ${setor.padrao} · ${porCodigo.get(setor.padrao)?.nome ?? ''}`
                          : 'Como na arte: sem tripulação'}
                      </option>
                      {tripulacoes
                        .filter((item) => item.codigo !== setor.padrao)
                        .map((item) => (
                          <option key={item.codigo} value={item.codigo}>
                            {item.codigo} · {item.nome}
                          </option>
                        ))}
                      {setor.padrao && <option value="FORA">Nenhuma (fica fora)</option>}
                    </select>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Cartao>
      </div>
    </div>
  )
}

function CodigoTripulacao({ codigo }: { codigo: string }) {
  return (
    <span className="mt-2.5 shrink-0 rounded-md bg-amarelo-400 px-1.5 py-0.5 text-[11px] font-bold text-azul-900">
      {codigo}
    </span>
  )
}

function NomeTripulacao({ tripulacao }: { tripulacao: TripulacaoConfigurada }) {
  const renomeada = tripulacao.nome !== tripulacao.nome_da_arte
  return (
    <div className="min-w-0 flex-1 py-1.5">
      <p className="break-words font-semibold text-slate-900">{tripulacao.nome}</p>
      {renomeada && <p className="text-xs text-slate-500">Na arte: {tripulacao.nome_da_arte}</p>}
      {tripulacao.setores.length === 0 && (
        <p className="text-xs text-slate-500">
          {tripulacao.codigo <= 'TRIP05'
            ? 'Pelo turno de cada pessoa (Injeção, Moinho, Abastecimento, Montagem).'
            : 'Nenhum setor nesta tripulação.'}
        </p>
      )}
    </div>
  )
}

/**
 * Setores da tripulação e o campo para incluir outro. Tirar um setor deixa ele
 * sem tripulação: "FORA" se a arte o punha em alguma, senão volta à arte (que
 * não o põe em nenhuma).
 */
function SetoresDaTripulacao({
  tripulacao,
  setores,
  ocupado,
  aoMover,
}: {
  tripulacao: TripulacaoConfigurada
  setores: SetorConfigurado[]
  ocupado: boolean
  aoMover: (setor: SetorConfigurado, destino: string) => void
}) {
  const porNome = new Map(setores.map((setor) => [setor.nome, setor]))
  const candidatos = setores
    .filter((setor) => !setor.por_turno && setor.efetiva !== tripulacao.codigo)
    .sort(
      (a, b) =>
        Number(a.efetiva !== null) - Number(b.efetiva !== null) ||
        a.nome.localeCompare(b.nome, 'pt-BR'),
    )

  return (
    <div className="space-y-2 sm:pl-[4.5rem]">
      {tripulacao.setores.length > 0 && (
        <ul className="flex flex-wrap gap-1.5" aria-label={`Setores da ${tripulacao.codigo}`}>
          {tripulacao.setores.map((nome) => {
            const setor = porNome.get(nome)
            return (
              <li
                key={nome}
                className="inline-flex max-w-full items-center gap-0.5 rounded-lg bg-slate-100 py-0.5 pl-2.5 text-xs font-medium text-slate-700"
              >
                <span className="min-w-0 break-words">{nome}</span>
                {setor && (
                  <button
                    type="button"
                    title={`Tirar ${nome} da ${tripulacao.codigo}`}
                    aria-label={`Tirar ${nome} da ${tripulacao.codigo}`}
                    disabled={ocupado}
                    onClick={() => aoMover(setor, setor.padrao ? 'FORA' : 'PADRAO')}
                    className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-500 hover:bg-slate-200 hover:text-red-700 disabled:opacity-40"
                  >
                    <X className="h-3.5 w-3.5" aria-hidden />
                  </button>
                )}
              </li>
            )
          })}
        </ul>
      )}

      {candidatos.length > 0 && (
        <select
          aria-label={`Incluir setor na ${tripulacao.codigo}`}
          value=""
          disabled={ocupado}
          onChange={(evento) => {
            const setor = setores.find((item) => String(item.id) === evento.target.value)
            if (setor) aoMover(setor, tripulacao.codigo)
          }}
          className="min-h-11 w-full rounded-xl border border-dashed border-slate-300 bg-white px-3 text-sm text-slate-600 transition-colors focus:border-laranja-500 disabled:bg-slate-50"
        >
          <option value="">+ Incluir setor…</option>
          {candidatos.map((setor) => (
            <option key={setor.id} value={setor.id}>
              {setor.nome} —{' '}
              {setor.efetiva ? `hoje na ${setor.efetiva}` : 'sem tripulação'} ·{' '}
              {setor.integrantes} pessoa{setor.integrantes === 1 ? '' : 's'}
            </option>
          ))}
        </select>
      )}
    </div>
  )
}

function BotaoIcone({
  rotulo,
  tipo = 'button',
  desativado = false,
  onClick,
  children,
}: {
  rotulo: string
  tipo?: 'button' | 'submit'
  desativado?: boolean
  onClick?: () => void
  children: ReactNode
}) {
  return (
    <button
      type={tipo}
      title={rotulo}
      aria-label={rotulo}
      onClick={onClick}
      disabled={desativado}
      className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl text-slate-500 transition-colors hover:bg-slate-100 hover:text-azul-900 disabled:opacity-40"
    >
      {children}
    </button>
  )
}
