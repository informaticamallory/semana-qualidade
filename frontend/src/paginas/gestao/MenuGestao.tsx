import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowRight } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ComCampanhaEmFoco } from '@/componentes/SeletorCampanha'
import { Alerta, Botao, Carregando, Cartao, Selecao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { ROTULO_ATITUDE } from '@/lib/rotulos'
import type { CampanhaDetalhe, Estacao } from '@/lib/tipos'
import { PainelBancoQuestoes } from '@/paginas/gestao/BancoQuestoes'
import { CartaoEstacoes } from '@/paginas/gestao/CampanhaDetalhe'
import { DesafiosDaCampanha } from '@/paginas/gestao/EditorDesafios'
import { PainelPontuacao } from '@/paginas/gestao/GestaoPontuacao'
import { PainelDaCampanha } from '@/paginas/gestao/PainelCampanha'
import { PainelRelatorios } from '@/paginas/gestao/Relatorios'

/**
 * Telas do menu de gestão que trabalham sobre a "campanha em foco".
 *
 * Cada uma reaproveita o painel que já existe dentro da página da campanha;
 * o menu só acrescenta a escolha da campanha.
 */

// --------------------------------------------------------------------------
// Banco de Questões
// --------------------------------------------------------------------------
export function BancoQuestoesMenu() {
  return (
    <ComCampanhaEmFoco titulo="Banco de Questões">
      {(campanhaId) => <PainelBancoQuestoes key={campanhaId} campanhaId={campanhaId} />}
    </ComCampanhaEmFoco>
  )
}

// --------------------------------------------------------------------------
// Painel e Indicadores
// --------------------------------------------------------------------------
export function PainelMenu() {
  return (
    <ComCampanhaEmFoco titulo="Visão geral">
      {(campanhaId) => <PainelDaCampanha key={campanhaId} campanhaId={campanhaId} />}
    </ComCampanhaEmFoco>
  )
}

// --------------------------------------------------------------------------
// Criar Pergunta
// --------------------------------------------------------------------------
export function CriarPergunta() {
  return (
    <ComCampanhaEmFoco titulo="Criar Pergunta">
      {(campanhaId) => <EscolherEstacao key={campanhaId} campanhaId={campanhaId} />}
    </ComCampanhaEmFoco>
  )
}

function EscolherEstacao({ campanhaId }: { campanhaId: number }) {
  const navegar = useNavigate()
  const [estacaoId, setEstacaoId] = useState('')

  const estacoes = useQuery({
    queryKey: ['campanha', campanhaId, 'estacoes'],
    queryFn: async () =>
      (await api.get<Estacao[]>(`/api/v1/campanhas/${campanhaId}/estacoes`)).data,
  })

  function continuar(evento: FormEvent) {
    evento.preventDefault()
    navegar(`/gestao/campanhas/${campanhaId}/questoes/nova?estacao=${estacaoId}`)
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-azul-900">Criar Pergunta</h1>

      {estacoes.isPending ? (
        <Carregando texto="Carregando estações…" />
      ) : estacoes.isError ? (
        <Alerta tipo="erro">{mensagemDeErro(estacoes.error)}</Alerta>
      ) : estacoes.data.length === 0 ? (
        <Alerta tipo="info" titulo="Esta campanha ainda não tem estações">
          Toda pergunta pertence a uma estação. Crie as estações primeiro.
          <div className="mt-3">
            <Link to={`/gestao/campanhas/${campanhaId}`}>
              <Botao variante="contorno">Criar estações</Botao>
            </Link>
          </div>
        </Alerta>
      ) : (
        <Cartao>
          <form onSubmit={continuar} className="space-y-5">
            <Selecao
              rotulo="Em qual estação a pergunta entra?"
              value={estacaoId}
              onChange={(evento) => setEstacaoId(evento.target.value)}
              required
              auxiliar="Uma estação pode ter várias perguntas. A ordem se ajusta depois."
            >
              <option value="">Selecione</option>
              {estacoes.data.map((estacao) => (
                <option key={estacao.id} value={estacao.id}>
                  {estacao.ordem}. {estacao.nome} — {ROTULO_ATITUDE[estacao.atitude]}
                  {` (${estacao.total_questoes} pergunta${estacao.total_questoes === 1 ? '' : 's'})`}
                </option>
              ))}
            </Selecao>
            <Botao
              type="submit"
              variante="secundario"
              disabled={!estacaoId}
              iconeEsquerda={<ArrowRight className="h-4 w-4" aria-hidden />}
            >
              Montar a pergunta
            </Botao>
          </form>
        </Cartao>
      )}
    </div>
  )
}

// --------------------------------------------------------------------------
// Calendário de Desafios
// --------------------------------------------------------------------------
function CalendarioDaCampanha({ campanhaId }: { campanhaId: number }) {
  const clienteQuery = useQueryClient()
  const [aviso, setAviso] = useState<string | null>(null)
  const [erro, setErro] = useState<string | null>(null)

  const campanha = useQuery({
    queryKey: ['campanha', campanhaId],
    queryFn: async () =>
      (await api.get<CampanhaDetalhe>(`/api/v1/campanhas/${campanhaId}`)).data,
  })

  if (campanha.isPending) return <Carregando texto="Carregando campanha…" />
  if (campanha.isError) return <Alerta tipo="erro">{mensagemDeErro(campanha.error)}</Alerta>

  const editavel = campanha.data.status === 'RASCUNHO' || campanha.data.status === 'PUBLICADA'

  return (
    <div className="space-y-6">
      <h2 className="text-lg font-semibold text-azul-900">Quando cada estação abre e fecha</h2>
      <p className="text-sm text-slate-600">
        Desafios futuros ficam bloqueados para os colaboradores até a liberação. Depois do
        encerramento — ou do fim da campanha — ninguém mais responde.
      </p>

      {aviso && <Alerta tipo="sucesso">{aviso}</Alerta>}
      {erro && <Alerta tipo="erro">{erro}</Alerta>}

      <CartaoEstacoes
        campanhaId={campanhaId}
        editavel={editavel}
        aoAvisar={(mensagem) => {
          setErro(null)
          setAviso(mensagem)
          void clienteQuery.invalidateQueries({ queryKey: ['campanha', campanhaId] })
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
// Pontuação e Relatórios
// --------------------------------------------------------------------------
export function PontuacaoMenu() {
  return (
    <ComCampanhaEmFoco titulo="Pontuação">
      {(campanhaId) => <PainelPontuacao key={campanhaId} campanhaId={campanhaId} />}
    </ComCampanhaEmFoco>
  )
}

export function RelatoriosMenu() {
  return (
    <ComCampanhaEmFoco titulo="Relatórios">
      {(campanhaId) => <PainelRelatorios key={campanhaId} campanhaId={campanhaId} />}
    </ComCampanhaEmFoco>
  )
}

// --------------------------------------------------------------------------
// Estações: as perguntas de cada uma, o teste completo e o calendário
// --------------------------------------------------------------------------
export function EstacoesMenu() {
  return (
    <ComCampanhaEmFoco titulo="Estações">
      {(campanhaId) => <PainelEstacoes key={campanhaId} campanhaId={campanhaId} />}
    </ComCampanhaEmFoco>
  )
}

function PainelEstacoes({ campanhaId }: { campanhaId: number }) {
  const [parametros, setParametros] = useSearchParams()
  const aba = parametros.get('aba') === 'calendario' ? 'calendario' : 'perguntas'

  function escolher(nova: 'perguntas' | 'calendario') {
    const proximos = new URLSearchParams(parametros)
    proximos.set('aba', nova)
    setParametros(proximos, { replace: true })
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-azul-900">Estações</h1>
        <p className="mt-1 text-sm text-slate-600">
          As perguntas de cada estação, o teste da estação inteira e o calendário.
        </p>
      </div>
      <div role="group" aria-label="O que ver das estações" className="flex flex-wrap gap-2">
        {(
          [
            ['perguntas', 'Perguntas e teste'],
            ['calendario', 'Calendário'],
          ] as const
        ).map(([codigo, rotulo]) => (
          <button
            key={codigo}
            type="button"
            aria-pressed={aba === codigo}
            onClick={() => escolher(codigo)}
            className={`min-h-11 rounded-xl px-4 text-sm font-semibold transition-colors ${
              aba === codigo
                ? 'bg-azul-900 text-white'
                : 'bg-white text-slate-600 hover:bg-slate-100'
            }`}
          >
            {rotulo}
          </button>
        ))}
      </div>
      {aba === 'perguntas' ? (
        <DesafiosDaCampanha campanhaId={campanhaId} />
      ) : (
        <CalendarioDaCampanha campanhaId={campanhaId} />
      )}
    </div>
  )
}
