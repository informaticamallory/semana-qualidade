import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import {
  CheckCircle2,
  ChevronDown,
  Eye,
  EyeOff,
  Minus,
  Radio,
  Settings2,
  TrendingDown,
  TrendingUp,
  Trophy,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Avatar } from '@/componentes/Avatar'
import { Podio } from '@/componentes/Podio'
import { ComCampanhaEmFoco } from '@/componentes/SeletorCampanha'
import { Alerta, Botao, Campo, Carregando, Cartao, Selecao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { useAreas, useSetores } from '@/lib/consultas'
import { useMinhaJornada } from '@/paginas/MinhaJornada'
import {
  formatarDataHora,
  formatarDuracao,
  formatarPontos,
  paraEntradaDataHora,
} from '@/lib/formato'
import { escutarRanking } from '@/lib/tempoReal'
import type {
  AreaComparada,
  GrupoComparado,
  LinhaDoRanking,
  ModoVisibilidadeRanking,
  RankingSaida,
  TripulacaoComparada,
  VisibilidadeRanking,
} from '@/lib/tipos'

const TAMANHO_PAGINA = 20

/** 'area' é a área do ranking (Administrativo, Fábrica…), que agrupa setores. */
type Escopo = 'geral' | 'setor' | 'area' | 'comparar' | 'tripulacoes'
type EscopoDePessoas = 'geral' | 'setor' | 'area'

const ESCOPOS: { codigo: Escopo; rotulo: string }[] = [
  { codigo: 'geral', rotulo: 'Geral' },
  { codigo: 'setor', rotulo: 'Meu setor' },
  { codigo: 'area', rotulo: 'Minha área' },
]

/** A gestão escolhe qualquer setor ou área e compara as áreas. */
const ESCOPOS_GESTAO: { codigo: Escopo; rotulo: string }[] = [
  { codigo: 'geral', rotulo: 'Geral' },
  { codigo: 'setor', rotulo: 'Por setor' },
  { codigo: 'area', rotulo: 'Por área' },
  { codigo: 'comparar', rotulo: 'Comparar áreas' },
  { codigo: 'tripulacoes', rotulo: 'Tripulações' },
]

export default function Ranking() {
  const { participa } = useAuth()

  // Gestão consulta o ranking de qualquer campanha, sem aparecer nele.
  if (!participa) {
    return (
      <ComCampanhaEmFoco titulo="Ranking da Qualidade">
        {(campanhaId) => <PainelRanking key={campanhaId} campanhaId={campanhaId} gestao />}
      </ComCampanhaEmFoco>
    )
  }
  return <RankingDoParticipante />
}

function RankingDoParticipante() {
  const jornada = useMinhaJornada()

  if (jornada.isPending) return <Carregando texto="Carregando ranking…" />

  if (jornada.isError) {
    const semCampanha =
      axios.isAxiosError(jornada.error) && jornada.error.response?.status === 404
    return <Alerta tipo={semCampanha ? 'info' : 'erro'}>{mensagemDeErro(jornada.error)}</Alerta>
  }

  return <PainelRanking campanhaId={jornada.data.campanha.id} />
}

function PainelRanking({ campanhaId, gestao = false }: { campanhaId: number; gestao?: boolean }) {
  const clienteQuery = useQueryClient()

  const [escopo, setEscopo] = useState<Escopo>('geral')
  // Setor ou área escolhido pela gestão; o participante usa o próprio.
  const [grupoId, setGrupoId] = useState('')
  const [pagina, setPagina] = useState(1)
  const [aoVivo, setAoVivo] = useState(false)

  // Atualização em tempo real: o servidor avisa quando o ledger muda.
  useEffect(() => {
    const parar = escutarRanking(campanhaId, () => {
      setAoVivo(true)
      void clienteQuery.invalidateQueries({ queryKey: ['ranking', campanhaId] })
      void clienteQuery.invalidateQueries({ queryKey: ['ranking-areas', campanhaId] })
      void clienteQuery.invalidateQueries({ queryKey: ['ranking-tripulacoes', campanhaId] })
    })
    return () => {
      parar()
      setAoVivo(false)
    }
  }, [campanhaId, clienteQuery])

  function escolherEscopo(novo: Escopo) {
    setEscopo(novo)
    setGrupoId('')
    setPagina(1)
  }

  const escolheGrupo = gestao && (escopo === 'setor' || escopo === 'area')

  function verGrupo(tipo: 'setor' | 'area', id: number) {
    setEscopo(tipo)
    setGrupoId(String(id))
    setPagina(1)
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-azul-900">Ranking da Qualidade</h1>
        {aoVivo && (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700">
            <Radio className="h-3.5 w-3.5 animate-pulse" aria-hidden />
            Ao vivo
          </span>
        )}
      </div>

      {gestao && <ControleVisibilidade campanhaId={campanhaId} />}

      {/* Escopos ------------------------------------------------------ */}
      {/*
        Botões de alternância, e não `role="tab"`: o padrão ARIA de abas exige
        navegação por setas e tabindex móvel, que não temos aqui.
      */}
      <div role="group" aria-label="Escopo do ranking" className="flex flex-wrap gap-2">
        {(gestao ? ESCOPOS_GESTAO : ESCOPOS).map((item) => (
          <button
            key={item.codigo}
            type="button"
            aria-pressed={escopo === item.codigo}
            onClick={() => escolherEscopo(item.codigo)}
            className={`min-h-11 rounded-xl px-4 text-sm font-semibold transition-colors ${
              escopo === item.codigo
                ? 'bg-azul-900 text-white'
                : 'bg-white text-slate-600 hover:bg-slate-100'
            }`}
          >
            {item.rotulo}
          </button>
        ))}
      </div>

      {escolheGrupo && (
        <EscolhaDoGrupo
          tipo={escopo as 'setor' | 'area'}
          valor={grupoId}
          aoEscolher={(id) => {
            setGrupoId(id)
            setPagina(1)
          }}
        />
      )}

      {escopo === 'tripulacoes' && gestao ? (
        <RankingDeTripulacoes campanhaId={campanhaId} />
      ) : escopo === 'comparar' ? (
        <ComparacaoDeAreas campanhaId={campanhaId} aoVer={verGrupo} />
      ) : escolheGrupo && !grupoId ? (
        <Cartao>
          <p className="py-6 text-center text-sm text-slate-500">
            Escolha {escopo === 'setor' ? 'o setor' : 'a área'} para ver a classificação.
          </p>
        </Cartao>
      ) : (
        <Classificacao
          campanhaId={campanhaId}
          gestao={gestao}
          escopo={escopo as EscopoDePessoas}
          grupoId={escolheGrupo ? grupoId : ''}
          pagina={pagina}
          aoMudarPagina={setPagina}
        />
      )}
    </div>
  )
}

function EscolhaDoGrupo({
  tipo,
  valor,
  aoEscolher,
}: {
  tipo: 'setor' | 'area'
  valor: string
  aoEscolher: (id: string) => void
}) {
  const setores = useSetores()
  const areas = useAreas()
  const opcoes = (tipo === 'setor' ? setores.data : areas.data) ?? []

  return (
    <div className="max-w-sm">
      {tipo === 'area' && areas.data?.length === 0 && (
        <p className="mb-2 text-sm text-slate-600">
          Nenhuma área criada ainda. O Superadmin cria em Administração › Áreas e Setores.
        </p>
      )}
      <Selecao
        rotulo={tipo === 'setor' ? 'Setor' : 'Área'}
        value={valor}
        onChange={(evento) => aoEscolher(evento.target.value)}
      >
        <option value="">Escolha…</option>
        {opcoes.map((item) => (
          <option key={item.id} value={item.id}>
            {item.nome}
          </option>
        ))}
      </Selecao>
    </div>
  )
}

function Classificacao({
  campanhaId,
  gestao,
  escopo,
  grupoId,
  pagina,
  aoMudarPagina,
}: {
  campanhaId: number
  gestao: boolean
  escopo: EscopoDePessoas
  grupoId: string
  pagina: number
  aoMudarPagina: (pagina: number) => void
}) {
  const ranking = useQuery({
    queryKey: ['ranking', campanhaId, escopo, grupoId, pagina],
    queryFn: async () =>
      (
        await api.get<RankingSaida>(`/api/v1/campanhas/${campanhaId}/ranking`, {
          params: {
            escopo,
            pagina,
            tamanho: TAMANHO_PAGINA,
            setor_id: escopo === 'setor' && grupoId ? grupoId : undefined,
            area_id: escopo === 'area' && grupoId ? grupoId : undefined,
          },
        })
      ).data,
  })

  if (ranking.isError) return <Alerta tipo="erro">{mensagemDeErro(ranking.error)}</Alerta>
  if (!ranking.data) return <Carregando texto="Carregando ranking…" />

  const dados = ranking.data
  if (dados.oculto) return <RankingOculto voltaEm={dados.volta_em} />

  const totalPaginas = Math.max(1, Math.ceil(dados.total_participantes / TAMANHO_PAGINA))
  const minhaForaDaPagina =
    dados.minha_colocacao !== null && !dados.itens.some((linha) => linha.eu)

  return (
    <>
      {gestao && escopo === 'geral' && (
        <Alerta tipo="info" titulo="Visão da gestão">
          Só participantes aparecem na classificação — Superadmin e gestores, não. O pódio
          mostra as {dados.posicoes_podio} primeiras colocações, só com quem já tem pontos; o
          número é configurado em Dados da campanha.
        </Alerta>
      )}

      {!dados.homologado && (
        <Alerta tipo="info">
          Classificação <strong>provisória</strong>: ela muda conforme novas respostas e
          avaliações são confirmadas.
        </Alerta>
      )}

      {dados.homologado && (
        <Alerta tipo="sucesso" titulo="Ranking homologado">
          Esta é a classificação final da campanha.
        </Alerta>
      )}

      {/* Pódio ------------------------------------------------------- */}
      {dados.podio.length > 0 && (
        <Cartao>
          <h2 className="mb-6 text-center text-lg font-bold text-azul-900">
            Pódio · {dados.posicoes_podio} {dados.posicoes_podio === 1 ? 'posição' : 'posições'}
          </h2>
          <Podio linhas={dados.podio} />
        </Cartao>
      )}

      {/* Minha colocação --------------------------------------------- */}
      {dados.minha_colocacao && (
        <Cartao className="border-laranja-300 bg-laranja-50/50">
          <div className="flex flex-wrap items-center gap-4">
            <Trophy className="h-8 w-8 shrink-0 text-laranja-500" aria-hidden />
            <div className="min-w-0 flex-1">
              <p className="text-sm text-slate-600">Minha posição</p>
              <p className="text-2xl font-bold text-azul-900">
                {dados.minha_colocacao.posicao}º lugar
                <span className="ml-2 text-base font-semibold text-slate-600">
                  · {formatarPontos(dados.minha_colocacao.pontos)} pontos
                </span>
              </p>
              {dados.minha_colocacao.pontos_para_subir !== null ? (
                <p className="mt-1 text-sm text-slate-700">
                  Faltam{' '}
                  <strong>{formatarPontos(dados.minha_colocacao.pontos_para_subir)}</strong>{' '}
                  pontos para alcançar o {dados.minha_colocacao.posicao_acima}º lugar.
                </p>
              ) : (
                <p className="mt-1 text-sm font-semibold text-emerald-700">
                  Você está na liderança.
                </p>
              )}
            </div>
          </div>
        </Cartao>
      )}

      {/* Lista -------------------------------------------------------- */}
      <Cartao>
        {ranking.isFetching && dados.itens.length === 0 ? (
          <Carregando texto="Carregando posições…" />
        ) : dados.itens.length === 0 ? (
          <p className="py-10 text-center text-sm text-slate-500">
            Ainda não há participantes nesta visão.
          </p>
        ) : (
          <ol className="divide-y divide-slate-200">
            {dados.itens.map((linha) => (
              <LinhaRanking key={linha.participante.id} linha={linha} />
            ))}
          </ol>
        )}

        {minhaForaDaPagina && dados.minha_colocacao && (
          <p className="mt-4 rounded-xl bg-azul-50 px-4 py-3 text-sm text-azul-900">
            Você está em {dados.minha_colocacao.posicao}º lugar, fora desta página.
          </p>
        )}

        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 text-sm">
          <p className="text-slate-500">
            {dados.total_participantes} participante
            {dados.total_participantes === 1 ? '' : 's'}
          </p>
          <div className="flex items-center gap-2">
            <Botao
              variante="contorno"
              disabled={pagina <= 1}
              onClick={() => aoMudarPagina(pagina - 1)}
            >
              Anterior
            </Botao>
            <span className="text-slate-600">
              {pagina} / {totalPaginas}
            </span>
            <Botao
              variante="contorno"
              disabled={pagina >= totalPaginas}
              onClick={() => aoMudarPagina(pagina + 1)}
            >
              Próxima
            </Botao>
          </div>
        </div>
      </Cartao>
    </>
  )
}

// --------------------------------------------------------------------------
/** O que o participante vê quando a gestão oculta o ranking. */
function RankingOculto({ voltaEm }: { voltaEm: string | null }) {
  return (
    <Cartao>
      <div className="py-10 text-center">
        <EyeOff className="mx-auto h-8 w-8 text-slate-400" aria-hidden />
        <p className="mt-3 text-lg font-bold text-azul-900">O ranking está oculto</p>
        <p className="mt-1 text-sm text-slate-600">
          {voltaEm
            ? `Ele volta a aparecer em ${formatarDataHora(voltaEm)}.`
            : 'A gestão da qualidade vai revelar o resultado.'}
        </p>
        <p className="mt-4 text-sm text-slate-500">
          Seus pontos continuam em{' '}
          <Link to="/gamificacao" className="font-semibold text-azul-900 underline">
            Minha Gamificação
          </Link>
          .
        </p>
      </div>
    </Cartao>
  )
}

const MODOS_VISIBILIDADE: { codigo: ModoVisibilidadeRanking; rotulo: string }[] = [
  { codigo: 'VISIVEL', rotulo: 'Visível' },
  { codigo: 'OCULTO', rotulo: 'Oculto' },
  { codigo: 'PROGRAMADO', rotulo: 'Programar' },
]

/**
 * Ranking para os participantes (só gestão, pedido de 09/12/2026): mostrar,
 * ocultar agora ou programar. Quem garante é o servidor; aqui só se escolhe.
 */
function ControleVisibilidade({ campanhaId }: { campanhaId: number }) {
  const consulta = useQuery({
    queryKey: ['ranking-visibilidade', campanhaId],
    queryFn: async () =>
      (
        await api.get<VisibilidadeRanking>(
          `/api/v1/campanhas/${campanhaId}/ranking/visibilidade`,
        )
      ).data,
  })

  if (consulta.isError) return <Alerta tipo="erro">{mensagemDeErro(consulta.error)}</Alerta>
  if (!consulta.data) return <Carregando texto="Carregando visibilidade do ranking…" />
  return <FormularioVisibilidade campanhaId={campanhaId} atual={consulta.data} />
}

function FormularioVisibilidade({
  campanhaId,
  atual,
}: {
  campanhaId: number
  atual: VisibilidadeRanking
}) {
  const clienteQuery = useQueryClient()
  const [modo, setModo] = useState<ModoVisibilidadeRanking>(atual.modo)
  const [ocultarEm, setOcultarEm] = useState(paraEntradaDataHora(atual.ocultar_em))
  const [mostrarEm, setMostrarEm] = useState(paraEntradaDataHora(atual.mostrar_em))
  const [erro, setErro] = useState('')

  const salvar = useMutation({
    mutationFn: async () =>
      (
        await api.put<VisibilidadeRanking>(
          `/api/v1/campanhas/${campanhaId}/ranking/visibilidade`,
          {
            modo,
            ocultar_em: modo === 'PROGRAMADO' ? ocultarEm : null,
            mostrar_em: modo === 'PROGRAMADO' && mostrarEm ? mostrarEm : null,
          },
        )
      ).data,
    onSuccess: (novo) => {
      clienteQuery.setQueryData(['ranking-visibilidade', campanhaId], novo)
      setOcultarEm(paraEntradaDataHora(novo.ocultar_em))
      setMostrarEm(paraEntradaDataHora(novo.mostrar_em))
    },
    onError: (falha) => setErro(mensagemDeErro(falha)),
  })

  function enviar() {
    if (modo === 'PROGRAMADO' && !ocultarEm) {
      setErro('Informe a data e a hora em que o ranking vai ficar oculto.')
      return
    }
    setErro('')
    salvar.mutate()
  }

  const situacao = descreverVisibilidade(atual)
  const programando = modo === 'PROGRAMADO'

  return (
    <Cartao className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <Eye className="h-5 w-5 text-azul-900" aria-hidden />
        <h2 className="text-lg font-bold text-azul-900">Ranking para os participantes</h2>
      </div>

      <div role="group" aria-label="Visibilidade do ranking" className="flex flex-wrap gap-2">
        {MODOS_VISIBILIDADE.map((item) => (
          <button
            key={item.codigo}
            type="button"
            aria-pressed={modo === item.codigo}
            onClick={() => {
              setModo(item.codigo)
              setErro('')
            }}
            className={`min-h-11 rounded-xl px-4 text-sm font-semibold transition-colors ${
              modo === item.codigo
                ? 'bg-azul-900 text-white'
                : 'border border-slate-200 bg-white text-slate-600 hover:bg-slate-100'
            }`}
          >
            {item.rotulo}
          </button>
        ))}
      </div>

      {programando && (
        <div className="grid gap-3 sm:grid-cols-2">
          <Campo
            rotulo="Ocultar a partir de"
            type="datetime-local"
            value={ocultarEm}
            onChange={(e) => {
              setOcultarEm(e.target.value)
              setErro('')
            }}
          />
          <Campo
            rotulo="Mostrar de novo em (opcional)"
            type="datetime-local"
            value={mostrarEm}
            auxiliar="Em branco: fica oculto até alguém mudar aqui."
            onChange={(e) => {
              setMostrarEm(e.target.value)
              setErro('')
            }}
          />
        </div>
      )}

      <p role="status" className={`rounded-xl px-4 py-3 text-sm font-medium ${situacao.estilo}`}>
        {situacao.texto}
      </p>

      {erro && (
        <p role="alert" className="text-sm font-medium text-red-600">
          {erro}
        </p>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-slate-500">
          Vale também para a posição em Minha Gamificação e para o telão. A gestão continua
          vendo tudo.
        </p>
        <Botao carregando={salvar.isPending} onClick={enviar}>
          Salvar
        </Botao>
      </div>
    </Cartao>
  )
}

/** A situação salva, em uma frase, para a gestão conferir. */
function descreverVisibilidade(atual: VisibilidadeRanking): { texto: string; estilo: string } {
  const verde = 'bg-emerald-50 text-emerald-800'
  const amarelo = 'bg-amarelo-50 text-azul-900'
  const azul = 'bg-azul-50 text-azul-900'

  if (atual.modo === 'OCULTO') {
    return {
      texto: 'Oculto agora para os participantes e o telão, até alguém mudar aqui.',
      estilo: amarelo,
    }
  }
  if (atual.modo === 'PROGRAMADO' && atual.oculto_agora) {
    return {
      texto: atual.volta_em
        ? `Oculto agora. Volta a aparecer em ${formatarDataHora(atual.volta_em)}.`
        : 'Oculto agora, até alguém mudar aqui.',
      estilo: amarelo,
    }
  }
  if (atual.modo === 'PROGRAMADO' && atual.ocultar_em) {
    const inicio = new Date(atual.ocultar_em).getTime()
    if (inicio > Date.now()) {
      return {
        texto: `Visível até ${formatarDataHora(atual.ocultar_em)}; depois, oculto ${
          atual.mostrar_em
            ? `até ${formatarDataHora(atual.mostrar_em)}`
            : 'até alguém mudar aqui'
        }.`,
        estilo: azul,
      }
    }
    return {
      texto: 'O período programado já terminou: os participantes veem o ranking.',
      estilo: verde,
    }
  }
  return { texto: 'Os participantes e o telão veem o ranking agora.', estilo: verde }
}

// --------------------------------------------------------------------------
/**
 * Comparação de áreas (só gestão): as áreas pela participação — quem iniciou
 * dividido pelos colaboradores, contando a Base do RH, ou seja, também quem
 * ainda nem criou a conta. Cada área abre os setores dela, comparados entre
 * si. Setores sem área ficam num grupo à parte, no fim.
 */
function ComparacaoDeAreas({
  campanhaId,
  aoVer,
}: {
  campanhaId: number
  aoVer: (tipo: 'setor' | 'area', id: number) => void
}) {
  const [aberta, setAberta] = useState<string | null>(null)
  const areas = useQuery({
    queryKey: ['ranking-areas', campanhaId],
    queryFn: async () =>
      (await api.get<AreaComparada[]>(`/api/v1/campanhas/${campanhaId}/ranking-areas`)).data,
  })

  if (areas.isError) return <Alerta tipo="erro">{mensagemDeErro(areas.error)}</Alerta>
  if (!areas.data) return <Carregando texto="Carregando áreas…" />

  const comparadas = areas.data.filter((area) => area.posicao !== null)

  return (
    <>
      <Alerta tipo="info" titulo="Como as áreas são ordenadas">
        Pela <strong>participação</strong>: quantos iniciaram dividido pelos colaboradores, contando
        a Base do RH e quem tem cadastro — quem ainda não criou a conta também conta. Empate: vale
        a conclusão. Abra uma área para comparar os setores dela.
      </Alerta>

      {comparadas.length === 0 && (
        <Alerta tipo="info">
          Nenhum setor foi ligado a uma área ainda. O Superadmin faz isso em Administração ›
          Áreas e Setores.
        </Alerta>
      )}

      <Cartao className="!p-0">
        {areas.data.length === 0 ? (
          <p className="px-5 py-10 text-center text-sm text-slate-500">
            Ainda não há colaboradores nesta campanha.
          </p>
        ) : (
          <ol className="divide-y divide-slate-200">
            {areas.data.map((area) => {
              const chave = area.id === null ? 'sem-area' : `area-${area.id}`
              const expandida = aberta === chave
              return (
                <li key={chave}>
                  <LinhaComparada
                    grupo={area}
                    destaque
                    rotuloSemPosicao="—"
                    aoVer={area.id !== null ? () => aoVer('area', area.id as number) : undefined}
                    aberta={expandida}
                    aoAlternar={() => setAberta(expandida ? null : chave)}
                    detalheExtra={`${area.setores.length} setor${area.setores.length === 1 ? '' : 'es'}`}
                  />
                  {expandida && (
                    <div className="border-t border-slate-100 bg-slate-50 px-2 pb-2 sm:pl-12">
                      {area.posicao === null && (
                        <p className="px-3 pt-3 text-xs text-slate-500">
                          Estes setores ainda não têm área e ficam fora da comparação. Ligue-os em
                          Administração › Áreas e Setores.
                        </p>
                      )}
                      <ol className="divide-y divide-slate-200">
                        {area.setores.map((setor) => (
                          <li key={setor.nome}>
                            <LinhaComparada
                              grupo={setor}
                              rotuloSemPosicao="—"
                              aoVer={
                                setor.id !== null
                                  ? () => aoVer('setor', setor.id as number)
                                  : undefined
                              }
                            />
                          </li>
                        ))}
                      </ol>
                    </div>
                  )}
                </li>
              )
            })}
          </ol>
        )}
      </Cartao>
    </>
  )
}

// --------------------------------------------------------------------------
/**
 * Ranking das tripulações da #SDQ26 (só gestão; o servidor também barra os
 * demais perfis). A ordem é a média de pontos por integrante, contando quem
 * ainda não criou a conta ou não jogou como zero. Cada tripulação abre os
 * setores que a compõem; quem não se encaixa em nenhuma fica num grupo à
 * parte, no fim, para a gestão ver o motivo.
 */
function RankingDeTripulacoes({ campanhaId }: { campanhaId: number }) {
  const [aberta, setAberta] = useState<string | null>(null)
  const tripulacoes = useQuery({
    queryKey: ['ranking-tripulacoes', campanhaId],
    queryFn: async () =>
      (
        await api.get<TripulacaoComparada[]>(
          `/api/v1/campanhas/${campanhaId}/ranking-tripulacoes`,
        )
      ).data,
  })

  if (tripulacoes.isError) {
    return <Alerta tipo="erro">{mensagemDeErro(tripulacoes.error)}</Alerta>
  }
  if (!tripulacoes.data) return <Carregando texto="Carregando tripulações…" />

  return (
    <>
      <Alerta tipo="info" titulo="Como as tripulações são ordenadas">
        Pela <strong>média de pontos por integrante</strong>: a soma dos pontos confirmados dividida
        por todos da tripulação, contando a Base do RH — quem ainda não criou a conta ou não jogou
        conta como zero. Empate: vale a participação. Só a gestão vê esta classificação.
      </Alerta>

      <div className="flex justify-end">
        <Link
          to="/gestao/tripulacoes"
          className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-slate-300 bg-white px-4 text-sm font-semibold text-azul-900 transition-colors hover:bg-slate-50"
        >
          <Settings2 className="h-4 w-4" aria-hidden />
          Ajustar nomes e setores
        </Link>
      </div>

      <Cartao className="!p-0">
        <ol className="divide-y divide-slate-200">
          {tripulacoes.data.map((tripulacao) => {
            const chave = tripulacao.codigo ?? 'sem-tripulacao'
            const expandida = aberta === chave
            return (
              <li key={chave}>
                <LinhaTripulacao
                  grupo={tripulacao}
                  codigo={tripulacao.codigo}
                  destaque
                  aberta={expandida}
                  aoAlternar={
                    tripulacao.setores.length > 0
                      ? () => setAberta(expandida ? null : chave)
                      : undefined
                  }
                />
                {expandida && (
                  <div className="border-t border-slate-100 bg-slate-50 px-2 pb-2 sm:pl-12">
                    {tripulacao.codigo === null && (
                      <p className="px-3 pt-3 text-xs text-slate-500">
                        Estas pessoas não se encaixam em nenhuma tripulação: o setor não está em
                        nenhuma, ou o turno não corresponde ao das tripulações divididas por turno.
                        Ficam fora da classificação. Para pôr um setor numa tripulação, use{' '}
                        <Link to="/gestao/tripulacoes" className="font-semibold text-azul-700 underline">
                          Ajustar nomes e setores
                        </Link>
                        .
                      </p>
                    )}
                    <ol className="divide-y divide-slate-200">
                      {tripulacao.setores.map((setor) => (
                        <li key={setor.nome}>
                          <LinhaTripulacao grupo={setor} />
                        </li>
                      ))}
                    </ol>
                  </div>
                )}
              </li>
            )
          })}
        </ol>
      </Cartao>
    </>
  )
}

function LinhaTripulacao({
  grupo,
  codigo,
  destaque = false,
  aberta,
  aoAlternar,
}: {
  grupo: GrupoComparado
  codigo?: string | null
  destaque?: boolean
  aberta?: boolean
  aoAlternar?: () => void
}) {
  const vazia = grupo.colaboradores === 0
  const nome = (
    <>
      {codigo && (
        <span className="mr-2 inline-block rounded-md bg-amarelo-400 px-2 py-0.5 font-titulo text-xs font-bold text-azul-950">
          {codigo}
        </span>
      )}
      {grupo.nome}
    </>
  )

  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3.5 sm:px-5">
      <span
        className={`w-10 shrink-0 text-center font-bold text-azul-900 ${destaque ? 'text-lg' : 'text-base'}`}
      >
        {grupo.posicao === null ? '—' : `${grupo.posicao}º`}
      </span>
      <div className="min-w-[12rem] flex-1">
        {aoAlternar ? (
          <button
            type="button"
            onClick={aoAlternar}
            aria-expanded={aberta}
            className="inline-flex items-center gap-1.5 text-left font-semibold text-slate-900 hover:text-azul-700"
          >
            <ChevronDown
              className={`h-4 w-4 shrink-0 transition-transform ${aberta ? 'rotate-180' : ''}`}
              aria-hidden
            />
            <span>{nome}</span>
          </button>
        ) : (
          <p className={destaque ? 'font-semibold text-slate-900' : 'font-medium text-slate-800'}>
            {nome}
          </p>
        )}
        <p className="mt-1.5 text-xs text-slate-500">
          {vazia
            ? 'Nenhum integrante encontrado na Base do RH.'
            : `${grupo.colaboradores} integrante${grupo.colaboradores === 1 ? '' : 's'} · ` +
              `${grupo.iniciaram} iniciaram (${grupo.percentual_participacao}%) · ` +
              `${grupo.concluiram} concluíram · ${formatarPontos(grupo.pontos)} pontos no total`}
        </p>
      </div>
      <div className="ml-auto w-28 shrink-0 text-right">
        <p className={`font-titulo font-bold text-azul-900 ${destaque ? 'text-xl' : 'text-lg'}`}>
          {vazia ? '—' : formatarPontos(grupo.media_pontos)}
        </p>
        <p className="text-[11px] text-slate-500">pontos/integrante</p>
      </div>
    </div>
  )
}

function LinhaComparada({
  grupo,
  destaque = false,
  rotuloSemPosicao,
  aoVer,
  aberta,
  aoAlternar,
  detalheExtra,
}: {
  grupo: GrupoComparado
  destaque?: boolean
  rotuloSemPosicao: string
  aoVer?: () => void
  aberta?: boolean
  aoAlternar?: () => void
  detalheExtra?: string
}) {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3.5 sm:px-5">
      <span
        className={`w-10 shrink-0 text-center font-bold text-azul-900 ${destaque ? 'text-lg' : 'text-base'}`}
      >
        {grupo.posicao === null ? rotuloSemPosicao : `${grupo.posicao}º`}
      </span>
      <div className="min-w-[12rem] flex-1">
        {aoAlternar ? (
          <button
            type="button"
            onClick={aoAlternar}
            aria-expanded={aberta}
            className="inline-flex items-center gap-1.5 text-left font-semibold text-slate-900 hover:text-azul-700"
          >
            <ChevronDown
              className={`h-4 w-4 shrink-0 transition-transform ${aberta ? 'rotate-180' : ''}`}
              aria-hidden
            />
            {grupo.nome}
          </button>
        ) : (
          <p className="font-medium text-slate-800">{grupo.nome}</p>
        )}
        <div
          className="mt-1.5 h-2 overflow-hidden rounded-full bg-slate-200/70"
          role="img"
          aria-label={`${grupo.percentual_participacao}% iniciaram`}
        >
          <div
            className="h-full rounded-full bg-amarelo-400"
            style={{ width: `${grupo.percentual_participacao}%` }}
          />
        </div>
        <p className="mt-1.5 text-xs text-slate-500">
          {grupo.iniciaram} de {grupo.colaboradores} iniciaram · {grupo.concluiram} concluíram (
          {grupo.percentual_conclusao}%) · {grupo.cadastrados} com cadastro
          {detalheExtra ? ` · ${detalheExtra}` : ''}
        </p>
      </div>
      <div className="w-24 shrink-0 text-right">
        <p className={`font-titulo font-bold text-azul-900 ${destaque ? 'text-xl' : 'text-lg'}`}>
          {grupo.percentual_participacao}%
        </p>
        <p className="text-[11px] text-slate-500">participação</p>
      </div>
      <div className="w-24 shrink-0 text-right">
        <p className="font-bold text-slate-800">{formatarPontos(grupo.media_pontos)}</p>
        <p className="text-[11px] text-slate-500">pontos/pessoa</p>
      </div>
      {aoVer && (
        <Botao variante="sutil" onClick={aoVer}>
          Ver pessoas
        </Botao>
      )}
    </div>
  )
}

// --------------------------------------------------------------------------
function LinhaRanking({ linha }: { linha: LinhaDoRanking }) {
  const variacao = linha.variacao

  return (
    <li
      className={`flex items-center gap-2 py-3 sm:gap-3 ${
        linha.eu ? 'rounded-xl bg-laranja-50 px-3' : ''
      }`}
    >
      <span
        className={`w-9 shrink-0 text-center text-lg font-bold sm:w-10 ${
          linha.eu ? 'text-laranja-700' : 'text-azul-900'
        }`}
      >
        {linha.posicao}º
      </span>

      <Avatar
        nome={linha.participante.nome_completo}
        fotoUrl={linha.participante.foto_url}
        tamanho="p"
      />

      <div className="min-w-0 flex-1">
        <p className="break-words font-semibold leading-snug text-slate-800">
          {linha.participante.nome_completo}
          {linha.eu && (
            <span className="ml-2 inline-block whitespace-nowrap rounded-full bg-laranja-500 px-2 py-0.5 text-[10px] font-bold uppercase leading-normal text-azul-950">
              Você
            </span>
          )}
        </p>
        {linha.participante.setor && (
          <p className="truncate text-xs text-slate-500">{linha.participante.setor}</p>
        )}
      </div>

      {linha.concluiu_jornada && (
        <CheckCircle2
          className="h-4 w-4 shrink-0 text-emerald-600"
          aria-label="Jornada concluída"
        />
      )}

      {variacao !== null && variacao !== 0 && (
        <span
          className={`inline-flex shrink-0 items-center gap-0.5 text-xs font-semibold ${
            variacao > 0 ? 'text-emerald-700' : 'text-red-600'
          }`}
        >
          {variacao > 0 ? (
            <TrendingUp className="h-3.5 w-3.5" aria-hidden />
          ) : (
            <TrendingDown className="h-3.5 w-3.5" aria-hidden />
          )}
          {Math.abs(variacao)}
          <span className="sr-only">
            {variacao > 0 ? 'posições acima' : 'posições abaixo'} da última conferência
          </span>
        </span>
      )}

      {variacao === 0 && (
        <Minus className="h-3.5 w-3.5 shrink-0 text-slate-300" aria-label="Sem mudança" />
      )}

      {/* Largura mínima, não fixa: no celular o nome precisa do espaço. */}
      <span className="min-w-[3rem] shrink-0 text-right font-bold text-azul-900 sm:w-24">
        {formatarPontos(linha.pontos)}
        {linha.tempo_segundos !== null && (
          <span
            className="block text-[11px] font-semibold text-slate-500"
            title="Tempo somado nas estações com tempo (desempate)"
          >
            {formatarDuracao(linha.tempo_segundos, 2)}
          </span>
        )}
      </span>
    </li>
  )
}
