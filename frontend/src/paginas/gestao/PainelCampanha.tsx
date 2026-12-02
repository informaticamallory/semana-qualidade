import { useQuery } from '@tanstack/react-query'
import {
  CalendarCheck,
  CalendarClock,
  CheckCircle2,
  ChevronDown,
  Clock,
  FileSpreadsheet,
  Lightbulb,
  MessageSquare,
  Sparkles,
  Trophy,
  UserCheck,
  Users,
  X,
} from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Barras, Indicador, Progresso } from '@/componentes/Graficos'
import { EstacoesAcompanhadas } from '@/paginas/gestao/AcompanhamentoJornada'
import { Alerta, Carregando, Cartao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { formatarDataHora, formatarPontos } from '@/lib/formato'
import type {
  BrindeDoDiaSaida,
  ContagemGrupo,
  LinhaConta,
  LinhaParticipacao,
  PainelGestor,
  SituacaoConta,
} from '@/lib/tipos'

/**
 * Painel de acompanhamento da campanha (seção 18.1).
 *
 * Todos os números vêm da API, calculados sobre o banco. Enquanto nada tiver
 * acontecido, o painel mostra zero e diz que ainda não há dados — nunca um
 * valor de exemplo.
 */

type ListaIndicador = 'TODOS' | 'INICIOU' | 'CONCLUIDA'

const TITULO_LISTA: Record<ListaIndicador, string> = {
  TODOS: 'Inscritos',
  INICIOU: 'Iniciaram',
  CONCLUIDA: 'Concluíram',
}

const DESCRICAO_LISTA: Record<ListaIndicador, string> = {
  TODOS: 'Participantes com inscrição na campanha.',
  INICIOU: 'Participantes que enviaram ao menos uma resposta ou sugestão.',
  CONCLUIDA: 'Participantes que concluíram todas as etapas obrigatórias.',
}

export function PainelDaCampanha({ campanhaId }: { campanhaId: number }) {
  const [lista, setLista] = useState<ListaIndicador | 'CONTAS' | null>(null)

  const painel = useQuery({
    queryKey: ['campanha', campanhaId, 'painel'],
    queryFn: async () =>
      (await api.get<PainelGestor>(`/api/v1/campanhas/${campanhaId}/painel`)).data,
    // O painel é consultado durante a semana: vale revalidar com frequência.
    refetchInterval: 60_000,
  })

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-azul-900">Visão geral</h1>
        <Link
          to={`/gestao/relatorios?campanha=${campanhaId}`}
          className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-azul-900 px-4 text-sm font-semibold text-azul-900 hover:bg-azul-50"
        >
          <FileSpreadsheet className="h-4 w-4" aria-hidden />
          Relatórios e exportações
        </Link>
      </div>

      {painel.isLoading && <Carregando texto="Calculando os indicadores…" />}
      {painel.isError && <Alerta tipo="erro">{mensagemDeErro(painel.error)}</Alerta>}

      {painel.data && (
        <>
          <section aria-labelledby="participacao" className="space-y-3">
            <h2 id="participacao" className="text-lg font-semibold text-azul-900">
              Participação
            </h2>

            <p className="text-sm text-slate-600">
              Só participantes entram nestes números — Superadmin e gestores, não. Toque em
              um cartão para ver as pessoas.
            </p>

            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {/* Adesão ao sistema: já conta com a campanha em rascunho, antes
                  de haver qualquer inscrito. */}
              <CartaoIndicador
                rotulo="Contas criadas"
                valor={painel.data.contas_criadas}
                detalhe={
                  painel.data.sem_conta > 0
                    ? `${painel.data.sem_conta} da base do RH ainda sem conta`
                    : 'colaboradores com conta no sistema'
                }
                icone={<UserCheck className="h-5 w-5" aria-hidden />}
                ativo={lista === 'CONTAS'}
                aoClicar={() => setLista(lista === 'CONTAS' ? null : 'CONTAS')}
              />
              <CartaoIndicador
                rotulo="Inscritos"
                valor={painel.data.total_inscritos}
                detalhe="com inscrição na campanha"
                icone={<Users className="h-5 w-5" aria-hidden />}
                ativo={lista === 'TODOS'}
                aoClicar={() => setLista(lista === 'TODOS' ? null : 'TODOS')}
              />
              <CartaoIndicador
                rotulo="Iniciaram"
                valor={painel.data.total_iniciaram}
                detalhe="realizaram o primeiro desafio"
                icone={<Sparkles className="h-5 w-5" aria-hidden />}
                ativo={lista === 'INICIOU'}
                aoClicar={() => setLista(lista === 'INICIOU' ? null : 'INICIOU')}
              />
              <CartaoIndicador
                rotulo="Concluíram"
                valor={painel.data.total_concluiram}
                detalhe="finalizaram as etapas obrigatórias"
                icone={<CheckCircle2 className="h-5 w-5" aria-hidden />}
                ativo={lista === 'CONCLUIDA'}
                aoClicar={() => setLista(lista === 'CONCLUIDA' ? null : 'CONCLUIDA')}
              />
            </div>

            {lista === 'CONTAS' && (
              <ListaDeContas
                campanhaId={campanhaId}
                semConta={painel.data.sem_conta}
                aoFechar={() => setLista(null)}
              />
            )}
            {lista && lista !== 'CONTAS' && (
              <ListaDoIndicador
                campanhaId={campanhaId}
                lista={lista}
                aoFechar={() => setLista(null)}
              />
            )}

            <Cartao className="space-y-3">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <p className="text-sm text-slate-600">
                  {painel.data.total_concluiram} de {painel.data.total_inscritos}{' '}
                  inscritos concluíram a jornada
                </p>
                <p className="text-2xl font-bold text-azul-900">
                  {painel.data.percentual_conclusao}%
                </p>
              </div>
              <Progresso
                percentual={painel.data.percentual_conclusao}
                rotulo="Percentual de conclusão da jornada"
              />
            </Cartao>

            <div className="grid gap-3 sm:grid-cols-2">
              <Indicador
                rotulo="Ativos hoje"
                valor={painel.data.ativos_hoje}
                detalhe="responderam algo hoje"
                icone={<Clock className="h-4 w-4" aria-hidden />}
              />
            </div>
          </section>

          <section aria-labelledby="atividade" className="space-y-3">
            <h2 id="atividade" className="text-lg font-semibold text-azul-900">
              Atividade
            </h2>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <Indicador
                rotulo="Desafios liberados"
                valor={painel.data.desafios_liberados}
                icone={<CalendarCheck className="h-4 w-4" aria-hidden />}
              />
              <Indicador
                rotulo="Desafios futuros"
                valor={painel.data.desafios_futuros}
                detalhe="ainda vão abrir"
                icone={<CalendarClock className="h-4 w-4" aria-hidden />}
              />
              <Indicador
                rotulo="Respostas recebidas"
                valor={painel.data.respostas_recebidas}
                detalhe={`${painel.data.respostas_atrasadas} com atraso`}
                icone={<MessageSquare className="h-4 w-4" aria-hidden />}
              />
              <Indicador
                rotulo="Pontos distribuídos"
                valor={formatarPontos(painel.data.pontos_distribuidos)}
                icone={<Trophy className="h-4 w-4" aria-hidden />}
              />
            </div>

            {/* Os pendentes levam direto para onde se resolve cada um. */}
            <div className="grid gap-3 sm:grid-cols-2">
              <Link
                to={`/gestao/respostas?aba=avaliar&campanha=${campanhaId}`}
                className="rounded-xl2 transition-shadow hover:shadow-md"
              >
                <Indicador
                  rotulo="Respostas a avaliar →"
                  valor={painel.data.respostas_pendentes}
                  detalhe="respostas abertas aguardando nota"
                  destaque={painel.data.respostas_pendentes > 0}
                  icone={<MessageSquare className="h-4 w-4" aria-hidden />}
                />
              </Link>
              <Link
                to={`/gestao/ideias?campanha=${campanhaId}`}
                className="rounded-xl2 transition-shadow hover:shadow-md"
              >
                <Indicador
                  rotulo="Ideias a avaliar →"
                  valor={painel.data.sugestoes_pendentes}
                  detalhe={`de ${painel.data.sugestoes_recebidas} recebidas`}
                  destaque={painel.data.sugestoes_pendentes > 0}
                  icone={<Lightbulb className="h-4 w-4" aria-hidden />}
                />
              </Link>
            </div>
          </section>

          <section aria-labelledby="grupos" className="space-y-3">
            <h2 id="grupos" className="text-lg font-semibold text-azul-900">
              Participação por grupo
            </h2>
            <div className="grid gap-4 lg:grid-cols-2">
              <GrupoCartao titulo="Por área" grupos={painel.data.por_area} />
              <GrupoCartao titulo="Por setor" grupos={painel.data.por_setor} />
            </div>
          </section>

          <EstacoesAcompanhadas campanhaId={campanhaId} />

          <BrindeDoDia campanhaId={campanhaId} />
        </>
      )}
    </div>
  )
}

/** Hoje, em São Paulo, no formato do campo de data (AAAA-MM-DD). */
function hojeLocal(): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Sao_Paulo' }).format(new Date())
}

/**
 * Lista do sorteio dos brindes do dia (dossiê SDQ26): quem iniciou todas as
 * estações daquele dia. A lista vale para a hora em que é gerada; o sorteio
 * é feito fora do sistema, com a planilha baixada.
 */
function BrindeDoDia({ campanhaId }: { campanhaId: number }) {
  const [dia, setDia] = useState(hojeLocal)
  const [baixando, setBaixando] = useState(false)
  const [erroDownload, setErroDownload] = useState<string | null>(null)

  const lista = useQuery({
    queryKey: ['campanha', campanhaId, 'brinde-do-dia', dia],
    queryFn: async () =>
      (
        await api.get<BrindeDoDiaSaida>(`/api/v1/campanhas/${campanhaId}/premiacao/brinde-do-dia`, {
          params: { dia },
        })
      ).data,
    enabled: dia !== '',
  })

  async function baixar() {
    setBaixando(true)
    setErroDownload(null)
    try {
      const resposta = await api.get(
        `/api/v1/campanhas/${campanhaId}/premiacao/brinde-do-dia.xlsx`,
        { params: { dia }, responseType: 'blob' },
      )
      const url = URL.createObjectURL(resposta.data as Blob)
      const link = document.createElement('a')
      link.href = url
      link.download = `brinde-do-dia-${dia}.xlsx`
      link.click()
      URL.revokeObjectURL(url)
    } catch (falha) {
      setErroDownload(mensagemDeErro(falha))
    } finally {
      setBaixando(false)
    }
  }

  return (
    <section aria-labelledby="brinde" className="space-y-3">
      <h2 id="brinde" className="text-lg font-semibold text-azul-900">
        Brinde do dia
      </h2>
      <Cartao>
        <p className="text-sm text-slate-600">
          Concorre quem iniciou todas as estações do dia escolhido, até agora. Gere a lista na
          hora do sorteio: assim o turno da noite também entra.
        </p>
        <div className="mt-4 flex flex-wrap items-end gap-3">
          <label className="text-sm">
            <span className="rotulo">Dia</span>
            <input
              type="date"
              value={dia}
              onChange={(e) => setDia(e.target.value)}
              className="min-h-11 rounded-xl border border-slate-300 px-3 text-base text-slate-900"
            />
          </label>
          <button
            type="button"
            onClick={() => void baixar()}
            disabled={baixando || !lista.data?.total}
            className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-azul-900 px-4 text-sm font-semibold text-azul-900 hover:bg-azul-50 disabled:opacity-50"
          >
            <FileSpreadsheet className="h-4 w-4" aria-hidden />
            Baixar a lista (Excel)
          </button>
        </div>

        {erroDownload && (
          <div className="mt-3">
            <Alerta tipo="erro">{erroDownload}</Alerta>
          </div>
        )}
        {lista.isPending ? (
          <div className="mt-4">
            <Carregando texto="Montando a lista…" />
          </div>
        ) : lista.isError ? (
          <div className="mt-4">
            <Alerta tipo="erro">{mensagemDeErro(lista.error)}</Alerta>
          </div>
        ) : lista.data.estacoes.length === 0 ? (
          <p className="mt-4 text-sm text-slate-500">Nenhuma estação programada para este dia.</p>
        ) : (
          <div className="mt-4">
            <p className="text-sm text-slate-700">
              Estações do dia: <strong>{lista.data.estacoes.join(', ')}</strong> ·{' '}
              <strong>{lista.data.total}</strong>{' '}
              {lista.data.total === 1 ? 'pessoa concorre' : 'pessoas concorrem'}
            </p>
            {lista.data.total > 0 && (
              <ul className="mt-3 max-h-80 divide-y divide-slate-100 overflow-y-auto rounded-xl border border-slate-200">
                {lista.data.participantes.map((pessoa) => (
                  <li key={pessoa.matricula} className="flex flex-wrap justify-between gap-2 px-4 py-2 text-sm">
                    <span className="font-semibold text-slate-800">{pessoa.nome_completo}</span>
                    <span className="text-slate-500">
                      {[pessoa.setor, pessoa.turno].filter(Boolean).join(' · ')}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </Cartao>
    </section>
  )
}

function CartaoIndicador({
  rotulo,
  valor,
  detalhe,
  icone,
  ativo,
  aoClicar,
}: {
  rotulo: string
  valor: number
  detalhe: string
  icone: ReactNode
  ativo: boolean
  aoClicar: () => void
}) {
  return (
    <button
      type="button"
      onClick={aoClicar}
      aria-pressed={ativo}
      className={`cartao flex flex-col gap-1 p-5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-azul-600 ${
        ativo ? 'border-azul-950 bg-azul-950 text-white' : 'hover:border-azul-900 hover:bg-azul-50'
      }`}
    >
      <span
        className={`flex items-center gap-2 text-xs font-semibold uppercase tracking-wide ${
          ativo ? 'text-azul-100' : 'text-slate-500'
        }`}
      >
        {icone}
        {rotulo}
      </span>
      <span className={`text-4xl font-bold ${ativo ? 'text-white' : 'text-azul-900'}`}>
        {valor}
      </span>
      <span className={`text-xs ${ativo ? 'text-azul-100' : 'text-slate-500'}`}>{detalhe}</span>
      <span
        className={`mt-2 inline-flex items-center gap-1 text-xs font-semibold ${
          ativo ? 'text-white' : 'text-azul-900'
        }`}
      >
        {ativo ? 'Ocultar lista' : 'Ver colaboradores'}
        <ChevronDown
          className={`h-3.5 w-3.5 transition-transform ${ativo ? 'rotate-180' : ''}`}
          aria-hidden
        />
      </span>
    </button>
  )
}

function ListaDoIndicador({
  campanhaId,
  lista,
  aoFechar,
}: {
  campanhaId: number
  lista: ListaIndicador
  aoFechar: () => void
}) {
  const consulta = useQuery({
    queryKey: ['campanha', campanhaId, 'participacao', lista],
    queryFn: async () =>
      (
        await api.get<LinhaParticipacao[]>(
          `/api/v1/campanhas/${campanhaId}/relatorios/participacao`,
          { params: lista === 'TODOS' ? {} : { situacao: lista } },
        )
      ).data,
  })

  return (
    <Cartao className="space-y-4" aria-live="polite">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="font-semibold text-azul-900">
            {TITULO_LISTA[lista]}
            {consulta.data && ` (${consulta.data.length})`}
          </h3>
          <p className="text-xs text-slate-500">{DESCRICAO_LISTA[lista]}</p>
        </div>
        <button
          type="button"
          onClick={aoFechar}
          className="inline-flex min-h-11 items-center gap-1 rounded-xl px-3 text-sm font-semibold text-azul-900 hover:bg-azul-50"
        >
          <X className="h-4 w-4" aria-hidden />
          Fechar
        </button>
      </div>

      {consulta.isPending ? (
        <Carregando texto="Carregando a lista…" />
      ) : consulta.isError ? (
        <Alerta tipo="erro">{mensagemDeErro(consulta.error)}</Alerta>
      ) : consulta.data.length === 0 ? (
        <p className="text-sm text-slate-500">Ninguém nesta situação por enquanto.</p>
      ) : (
        <div className="-mx-2 overflow-x-auto">
          <table className="w-full min-w-[34rem] text-left text-sm">
            <thead className="text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-2 py-2 font-semibold">Colaborador</th>
                <th className="px-2 py-2 font-semibold">Setor / turno</th>
                <th className="px-2 py-2 font-semibold">Estações</th>
                <th className="px-2 py-2 text-right font-semibold">Pontos</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {consulta.data.map((linha) => (
                <tr key={linha.matricula}>
                  <td className="px-2 py-2">
                    <p className="font-semibold text-slate-800">{linha.nome_completo}</p>
                    <p className="text-xs text-slate-500">RE {linha.matricula}</p>
                  </td>
                  <td className="px-2 py-2 text-slate-600">
                    {linha.setor ?? 'Sem setor'}
                    <span className="block text-xs text-slate-500">
                      {linha.turno ?? 'Sem turno'}
                    </span>
                  </td>
                  <td className="px-2 py-2 text-slate-600">
                    {linha.estacoes_concluidas} de {linha.total_estacoes}
                  </td>
                  <td className="px-2 py-2 text-right font-semibold text-azul-900">
                    {formatarPontos(linha.pontos)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Cartao>
  )
}

/**
 * Quem já criou a conta e quem da base do RH ainda falta. É a adesão ao
 * sistema: a mesma lista em qualquer campanha, útil antes da publicação.
 */
function ListaDeContas({
  campanhaId,
  semConta,
  aoFechar,
}: {
  campanhaId: number
  semConta: number
  aoFechar: () => void
}) {
  const [situacao, setSituacao] = useState<SituacaoConta>('COM_CONTA')

  const consulta = useQuery({
    queryKey: ['campanha', campanhaId, 'contas', situacao],
    queryFn: async () =>
      (
        await api.get<LinhaConta[]>(`/api/v1/campanhas/${campanhaId}/relatorios/contas`, {
          params: { situacao },
        })
      ).data,
  })

  const comConta = situacao === 'COM_CONTA'

  return (
    <Cartao className="space-y-4" aria-live="polite">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="font-semibold text-azul-900">
            {comConta ? 'Contas criadas' : 'Ainda sem conta'}
            {consulta.data && ` (${consulta.data.length})`}
          </h3>
          <p className="text-xs text-slate-500">
            {comConta
              ? 'Colaboradores que já fizeram o primeiro acesso. Ao publicar a campanha, todos são inscritos.'
              : 'Estão na base do RH e ainda não fizeram o primeiro acesso.'}
          </p>
        </div>
        <button
          type="button"
          onClick={aoFechar}
          className="inline-flex min-h-11 items-center gap-1 rounded-xl px-3 text-sm font-semibold text-azul-900 hover:bg-azul-50"
        >
          <X className="h-4 w-4" aria-hidden />
          Fechar
        </button>
      </div>

      <div className="flex flex-wrap gap-2" role="group" aria-label="Quais pessoas mostrar">
        {(['COM_CONTA', 'SEM_CONTA'] as const).map((opcao) => (
          <button
            key={opcao}
            type="button"
            aria-pressed={situacao === opcao}
            onClick={() => setSituacao(opcao)}
            className={`min-h-11 rounded-xl px-4 text-sm font-semibold transition-colors ${
              situacao === opcao
                ? 'bg-azul-900 text-white'
                : 'border border-slate-300 text-slate-700 hover:bg-slate-50'
            }`}
          >
            {opcao === 'COM_CONTA' ? 'Com conta' : `Ainda sem conta (${semConta})`}
          </button>
        ))}
      </div>

      {consulta.isPending ? (
        <Carregando texto="Carregando a lista…" />
      ) : consulta.isError ? (
        <Alerta tipo="erro">{mensagemDeErro(consulta.error)}</Alerta>
      ) : consulta.data.length === 0 ? (
        <p className="text-sm text-slate-500">
          {comConta
            ? 'Ninguém criou a conta ainda.'
            : 'Todos da base do RH já criaram a conta (ou a base não foi importada).'}
        </p>
      ) : (
        <div className="-mx-2 max-h-[32rem] overflow-auto">
          <table className="w-full min-w-[34rem] text-left text-sm">
            <thead className="sticky top-0 bg-white text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-2 py-2 font-semibold">Colaborador</th>
                <th className="px-2 py-2 font-semibold">Setor / turno</th>
                {comConta && <th className="px-2 py-2 font-semibold">Conta criada em</th>}
                {comConta && <th className="px-2 py-2 font-semibold">Último acesso</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {consulta.data.map((linha) => (
                <tr key={linha.matricula}>
                  <td className="px-2 py-2">
                    <p className="font-semibold text-slate-800">{linha.nome_completo}</p>
                    <p className="text-xs text-slate-500">RE {linha.matricula}</p>
                  </td>
                  <td className="px-2 py-2 text-slate-600">
                    {linha.setor ?? 'Sem setor'}
                    <span className="block text-xs text-slate-500">
                      {linha.turno ?? 'Sem turno'}
                    </span>
                  </td>
                  {comConta && (
                    <td className="px-2 py-2 text-slate-600">{formatarDataHora(linha.criado_em)}</td>
                  )}
                  {comConta && (
                    <td className="px-2 py-2 text-slate-600">
                      {linha.ultimo_acesso_em ? formatarDataHora(linha.ultimo_acesso_em) : '—'}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Cartao>
  )
}

function GrupoCartao({ titulo, grupos }: { titulo: string; grupos: ContagemGrupo[] }) {
  return (
    <Cartao className="space-y-4">
      <h3 className="font-semibold text-azul-900">{titulo}</h3>
      <Barras
        itens={grupos.map((grupo) => ({
          rotulo: grupo.nome,
          valor: grupo.concluiram,
          total: grupo.inscritos,
          detalhe: `${grupo.concluiram}/${grupo.inscritos} (${grupo.percentual_conclusao}%)`,
        }))}
        vazio="Nenhum inscrito neste agrupamento ainda."
      />
      <p className="text-xs text-slate-500">
        A barra mostra quantos concluíram a jornada em relação ao grupo com mais
        inscritos.
      </p>
    </Cartao>
  )
}
