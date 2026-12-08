import { useQuery } from '@tanstack/react-query'
import { Download } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Alerta, Botao, Carregando, Cartao, Selecao } from '@/componentes/ui'
import { api, baixarArquivo, mensagemDeErro } from '@/lib/api'
import { formatarDataHora, formatarDuracao, formatarPontos } from '@/lib/formato'
import { ROTULO_STATUS_SUGESTAO, ROTULO_TIPO_QUESTAO } from '@/lib/rotulos'
import { useSetores, useTurnos } from '@/lib/consultas'
import type {
  BeneficioDisponivel,
  Dificuldade,
  Estacao,
  LinhaElegivel,
  LinhaParticipacao,
  LinhaPontuacaoRelatorio,
  LinhaRespostas,
  LinhaSugestaoRelatorio,
  PainelElegibilidade,
  SituacaoJornada,
} from '@/lib/tipos'

type Aba = 'participacao' | 'respostas' | 'pontuacao' | 'sugestoes' | 'elegibilidade'

const ABAS: { chave: Aba; rotulo: string }[] = [
  { chave: 'participacao', rotulo: 'Participação' },
  { chave: 'respostas', rotulo: 'Respostas' },
  { chave: 'pontuacao', rotulo: 'Pontuação' },
  { chave: 'sugestoes', rotulo: 'Ideias' },
  { chave: 'elegibilidade', rotulo: 'Premiação' },
]

const ROTULO_SITUACAO: Record<SituacaoJornada, string> = {
  NAO_INICIADA: 'Não iniciada',
  EM_ANDAMENTO: 'Em andamento',
  CONCLUIDA: 'Concluída',
}

const ROTULO_DIFICULDADE: Record<Dificuldade, string> = {
  FACIL: 'Fácil',
  MEDIA: 'Média',
  DIFICIL: 'Difícil',
  SEM_BASE: 'Sem base para classificar',
}

const TOM_DIFICULDADE: Record<Dificuldade, string> = {
  FACIL: 'bg-green-50 text-green-700',
  MEDIA: 'bg-amarelo-100 text-amarelo-900',
  DIFICIL: 'bg-red-50 text-red-700',
  SEM_BASE: 'bg-slate-100 text-slate-600',
}

// Derivado dos rótulos, e não escrito à mão: assim a lista do filtro nunca
// descola dos status que o servidor realmente usa.
const SITUACOES_SUGESTAO = Object.keys(ROTULO_STATUS_SUGESTAO)

/** Relatórios e planilhas da campanha — Relatórios, no menu da gestão. */
export function PainelRelatorios({ campanhaId }: { campanhaId: number }) {

  const [aba, setAba] = useState<Aba>('participacao')
  const [setorId, setSetorId] = useState('')
  const [turnoId, setTurnoId] = useState('')
  const [situacao, setSituacao] = useState('')
  const [estacaoId, setEstacaoId] = useState('')
  const [statusSugestao, setStatusSugestao] = useState('')
  const [somenteElegiveis, setSomenteElegiveis] = useState('false')
  const [erroDownload, setErroDownload] = useState<string | null>(null)
  const [baixando, setBaixando] = useState(false)

  const setores = useSetores()
  const turnos = useTurnos()


  // Os benefícios vêm do servidor com o rótulo pronto, como nas demais telas.
  const beneficios = useQuery({
    queryKey: ['beneficios-sugestao'],
    queryFn: async () =>
      (await api.get<BeneficioDisponivel[]>('/api/v1/jornada/sugestoes/beneficios')).data,
  })

  const estacoes = useQuery({
    queryKey: ['campanha', campanhaId, 'estacoes'],
    queryFn: async () =>
      (await api.get<Estacao[]>(`/api/v1/campanhas/${campanhaId}/estacoes`)).data,
  })

  const filtros: Record<Aba, Record<string, unknown>> = {
    participacao: {
      setor_id: setorId || undefined,
      turno_id: turnoId || undefined,
      situacao: situacao || undefined,
    },
    respostas: { estacao_id: estacaoId || undefined },
    pontuacao: { setor_id: setorId || undefined, turno_id: turnoId || undefined },
    sugestoes: {
      status: statusSugestao || undefined,
      setor_id: setorId || undefined,
    },
    elegibilidade: { somente_elegiveis: somenteElegiveis === 'true' },
  }

  const caminhos: Record<Aba, string> = {
    participacao: `/api/v1/campanhas/${campanhaId}/relatorios/participacao`,
    respostas: `/api/v1/campanhas/${campanhaId}/relatorios/respostas`,
    pontuacao: `/api/v1/campanhas/${campanhaId}/relatorios/pontuacao`,
    sugestoes: `/api/v1/campanhas/${campanhaId}/relatorios/sugestoes`,
    elegibilidade: `/api/v1/campanhas/${campanhaId}/premiacao/elegiveis`,
  }

  const dados = useQuery({
    queryKey: ['campanha', campanhaId, 'relatorio', aba, filtros[aba]],
    queryFn: async () => (await api.get(caminhos[aba], { params: filtros[aba] })).data,
  })

  async function exportar() {
    setErroDownload(null)
    setBaixando(true)
    try {
      await baixarArquivo(
        `${caminhos[aba]}.xlsx`,
        `${aba}-${campanhaId}.xlsx`,
        filtros[aba],
      )
    } catch (erro) {
      setErroDownload(mensagemDeErro(erro, 'Não foi possível gerar a planilha.'))
    } finally {
      setBaixando(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-azul-900">Relatórios</h1>
        <Botao
          variante="contorno"
          onClick={exportar}
          carregando={baixando}
          iconeEsquerda={<Download className="h-4 w-4" aria-hidden />}
        >
          Exportar em Excel
        </Botao>
      </div>

      {erroDownload && <Alerta tipo="erro">{erroDownload}</Alerta>}

      {/*
        Botões de alternância, e não `role="tab"`: o padrão ARIA de abas exige
        navegação por setas e tabindex móvel, que não temos aqui. Prometer o
        papel sem o comportamento deixa quem usa leitor de tela esperando uma
        interação que não existe. `aria-pressed` descreve o que de fato é.
      */}
      <div className="flex flex-wrap gap-2" role="group" aria-label="Relatórios">
        {ABAS.map((item) => (
          <button
            key={item.chave}
            type="button"
            aria-pressed={aba === item.chave}
            onClick={() => setAba(item.chave)}
            className={
              aba === item.chave
                ? 'min-h-11 rounded-xl bg-azul-900 px-4 text-sm font-semibold text-white'
                : 'min-h-11 rounded-xl border border-slate-300 bg-white px-4 text-sm font-semibold text-slate-700 hover:bg-slate-50'
            }
          >
            {item.rotulo}
          </button>
        ))}
      </div>

      <Cartao className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {(aba === 'participacao' || aba === 'pontuacao' || aba === 'sugestoes') && (
          <Selecao
            rotulo="Setor"
            value={setorId}
            onChange={(evento) => setSetorId(evento.target.value)}
          >
            <option value="">Todos os setores</option>
            {setores.data?.map((setor) => (
              <option key={setor.id} value={setor.id}>
                {setor.nome}
              </option>
            ))}
          </Selecao>
        )}

        {(aba === 'participacao' || aba === 'pontuacao') && (
          <Selecao
            rotulo="Turno"
            value={turnoId}
            onChange={(evento) => setTurnoId(evento.target.value)}
          >
            <option value="">Todos os turnos</option>
            {turnos.data?.map((turno) => (
              <option key={turno.id} value={turno.id}>
                {turno.nome}
              </option>
            ))}
          </Selecao>
        )}

        {aba === 'participacao' && (
          <Selecao
            rotulo="Situação da jornada"
            value={situacao}
            onChange={(evento) => setSituacao(evento.target.value)}
          >
            <option value="">Todas as situações</option>
            {Object.entries(ROTULO_SITUACAO).map(([chave, rotulo]) => (
              <option key={chave} value={chave}>
                {rotulo}
              </option>
            ))}
          </Selecao>
        )}

        {aba === 'respostas' && (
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
        )}

        {aba === 'sugestoes' && (
          <Selecao
            rotulo="Situação da ideia"
            value={statusSugestao}
            onChange={(evento) => setStatusSugestao(evento.target.value)}
          >
            <option value="">Todas as situações</option>
            {SITUACOES_SUGESTAO.map((chave) => (
              <option key={chave} value={chave}>
                {ROTULO_STATUS_SUGESTAO[chave] ?? chave}
              </option>
            ))}
          </Selecao>
        )}

        {aba === 'elegibilidade' && (
          <Selecao
            rotulo="Mostrar"
            value={somenteElegiveis}
            onChange={(evento) => setSomenteElegiveis(evento.target.value)}
          >
            <option value="false">Todos os inscritos</option>
            <option value="true">Apenas elegíveis</option>
          </Selecao>
        )}
      </Cartao>

      {dados.isLoading && <Carregando texto="Montando o relatório…" />}
      {dados.isError && <Alerta tipo="erro">{mensagemDeErro(dados.error)}</Alerta>}

      {dados.data && aba === 'participacao' && (
        <TabelaParticipacao linhas={dados.data as LinhaParticipacao[]} />
      )}
      {dados.data && aba === 'respostas' && (
        <ListaRespostas linhas={dados.data as LinhaRespostas[]} />
      )}
      {dados.data && aba === 'pontuacao' && (
        <TabelaPontuacao linhas={dados.data as LinhaPontuacaoRelatorio[]} />
      )}
      {dados.data && aba === 'sugestoes' && (
        <ListaSugestoes
          linhas={dados.data as LinhaSugestaoRelatorio[]}
          rotuloBeneficio={(codigo) =>
            beneficios.data?.find((item) => item.codigo === codigo)?.rotulo ?? codigo
          }
        />
      )}
      {dados.data && aba === 'elegibilidade' && (
        <PainelPremiacao dados={dados.data as PainelElegibilidade} />
      )}
    </div>
  )
}

// --------------------------------------------------------------------------
// Tabela base: rolagem horizontal no celular, sem quebrar o layout (seção 7)
// --------------------------------------------------------------------------
function Tabela({
  colunas,
  children,
  vazia,
}: {
  colunas: string[]
  children: ReactNode
  vazia: boolean
}) {
  if (vazia) {
    return (
      <Cartao>
        <p className="text-sm text-slate-500">
          Nenhum registro encontrado com os filtros atuais.
        </p>
      </Cartao>
    )
  }

  return (
    <div className="cartao overflow-x-auto">
      <table className="w-full min-w-[42rem] text-left text-sm">
        <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
          <tr>
            {colunas.map((coluna) => (
              <th key={coluna} scope="col" className="whitespace-nowrap px-4 py-3">
                {coluna}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">{children}</tbody>
      </table>
    </div>
  )
}

// --------------------------------------------------------------------------
// Participação (seção 20.1)
// --------------------------------------------------------------------------
function TabelaParticipacao({ linhas }: { linhas: LinhaParticipacao[] }) {
  return (
    <Tabela
      vazia={linhas.length === 0}
      colunas={[
        'Nome',
        'Matrícula',
        'Setor',
        'Turno',
        'Início',
        'Estações',
        'Conclusão',
        'Situação',
        'Pontos',
        'Tempo',
      ]}
    >
      {linhas.map((linha) => (
        <tr key={linha.matricula}>
          <td className="px-4 py-3 font-medium text-slate-800">{linha.nome_completo}</td>
          <td className="px-4 py-3 text-slate-600">{linha.matricula}</td>
          <td className="px-4 py-3 text-slate-600">{linha.setor ?? '—'}</td>
          <td className="px-4 py-3 text-slate-600">{linha.turno ?? '—'}</td>
          <td className="whitespace-nowrap px-4 py-3 text-slate-600">
            {formatarDataHora(linha.iniciado_em) || '—'}
          </td>
          <td className="px-4 py-3 text-slate-600">
            {linha.estacoes_concluidas} de {linha.total_estacoes}
          </td>
          <td className="whitespace-nowrap px-4 py-3 text-slate-600">
            {formatarDataHora(linha.concluido_em) || '—'}
          </td>
          <td className="px-4 py-3">
            <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-700">
              {ROTULO_SITUACAO[linha.situacao]}
            </span>
          </td>
          <td className="px-4 py-3 font-semibold text-azul-900">
            {formatarPontos(linha.pontos)}
          </td>
          <td
            className="whitespace-nowrap px-4 py-3 tabular-nums text-slate-600"
            title="Tempo somado nas estações com tempo já abertas (desempate do ranking)"
          >
            {linha.tempo_segundos !== null ? formatarDuracao(linha.tempo_segundos, 2) : '—'}
          </td>
        </tr>
      ))}
    </Tabela>
  )
}

// --------------------------------------------------------------------------
// Respostas (seção 20.2)
// --------------------------------------------------------------------------
function ListaRespostas({ linhas }: { linhas: LinhaRespostas[] }) {
  if (linhas.length === 0) {
    return (
      <Cartao>
        <p className="text-sm text-slate-500">
          Nenhuma pergunta publicada nesta seleção.
        </p>
      </Cartao>
    )
  }

  return (
    <div className="space-y-4">
      {/*
        O escopo não define faixas de dificuldade. Estas são uma escolha do
        desenvolvimento e ficam explícitas para o SGQ revisar (seção 32).
      */}
      <Alerta tipo="info" titulo="Como a dificuldade é classificada">
        Fácil é 80% de acerto ou mais, média é a partir de 50%, e abaixo disso
        difícil — sempre sobre as respostas já corrigidas. As faixas não vêm do
        escopo e podem ser revistas pelo SGQ.
      </Alerta>

      {linhas.map((linha) => (
        <Cartao key={linha.questao_id} className="space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="font-semibold text-azul-900">{linha.questao}</h2>
              <p className="text-xs text-slate-500">
                {linha.estacao ?? 'Sem estação'} ·{' '}
                {ROTULO_TIPO_QUESTAO[linha.tipo] ?? linha.tipo}
              </p>
            </div>
            <span
              className={`rounded-full px-2.5 py-1 text-xs font-semibold ${TOM_DIFICULDADE[linha.dificuldade]}`}
            >
              {linha.correcao_automatica
                ? ROTULO_DIFICULDADE[linha.dificuldade]
                : 'Avaliação manual'}
            </span>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <p className="text-xs uppercase tracking-wide text-slate-500">
                Respostas recebidas
              </p>
              <p className="text-lg font-bold text-azul-900">{linha.total_respostas}</p>
            </div>
            {/*
              Questão aberta não tem percentual de acerto: no lugar dele vai a
              quantidade já avaliada pelo gestor (seções 10.2 e 20.2).
            */}
            <div>
              <p className="text-xs uppercase tracking-wide text-slate-500">
                {linha.correcao_automatica ? 'Acerto' : 'Já avaliadas'}
              </p>
              <p className="text-lg font-bold text-azul-900">
                {linha.correcao_automatica
                  ? linha.percentual_acerto !== null
                    ? `${linha.percentual_acerto}%`
                    : '—'
                  : linha.respostas_consideradas}
              </p>
              <p className="text-xs text-slate-500">
                {linha.correcao_automatica
                  ? `sobre ${linha.respostas_consideradas} ${
                      linha.respostas_consideradas === 1
                        ? 'resposta considerada'
                        : 'respostas consideradas'
                    }`
                  : `de ${linha.total_respostas} ${
                      linha.total_respostas === 1 ? 'recebida' : 'recebidas'
                    }`}
              </p>
            </div>
            <div>
              <p className="text-xs uppercase tracking-wide text-slate-500">
                Média de pontos
              </p>
              <p className="text-lg font-bold text-azul-900">
                {formatarPontos(linha.media_pontos)}
              </p>
            </div>
          </div>

          {linha.alternativas.length > 0 && (
            <ul className="space-y-2">
              {linha.alternativas.map((alternativa) => (
                <li key={alternativa.texto} className="space-y-1">
                  <div className="flex items-baseline justify-between gap-3 text-sm">
                    <span className={alternativa.correta ? 'font-semibold text-green-700' : 'text-slate-700'}>
                      {alternativa.texto}
                      {alternativa.correta && ' (resposta correta)'}
                    </span>
                    <span className="shrink-0 text-slate-500">
                      {alternativa.escolhas} · {alternativa.percentual}%
                    </span>
                  </div>
                  <div className="h-2 overflow-hidden rounded-full bg-slate-100" aria-hidden>
                    <div
                      className={
                        alternativa.correta
                          ? 'h-full rounded-full bg-green-500'
                          : 'h-full rounded-full bg-slate-400'
                      }
                      style={{ width: `${alternativa.percentual}%` }}
                    />
                  </div>
                </li>
              ))}
            </ul>
          )}

          {!linha.correcao_automatica && (
            <div className="space-y-2">
              <Alerta tipo="info">
                Respostas abertas não são classificadas automaticamente como certas
                ou erradas. Elas ficam disponíveis para leitura e avaliação manual.
              </Alerta>
              {linha.textos.length > 0 && (
                <ul className="space-y-2">
                  {linha.textos.map((texto, indice) => (
                    <li
                      key={indice}
                      className="rounded-xl bg-slate-50 px-4 py-3 text-sm text-slate-700"
                    >
                      {texto}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </Cartao>
      ))}
    </div>
  )
}

// --------------------------------------------------------------------------
// Pontuação (seção 20.3)
// --------------------------------------------------------------------------
function TabelaPontuacao({ linhas }: { linhas: LinhaPontuacaoRelatorio[] }) {
  return (
    <Tabela
      vazia={linhas.length === 0}
      colunas={[
        'Participante',
        'Setor',
        'Origem',
        'Pontuação original',
        'Dias de atraso',
        'Fator',
        'Pontuação final',
        'Total',
        'Posição',
      ]}
    >
      {linhas.map((linha, indice) => (
        <tr key={`${linha.matricula}-${indice}`}>
          <td className="px-4 py-3">
            <p className="font-medium text-slate-800">{linha.nome_completo}</p>
            <p className="text-xs text-slate-500">{linha.descricao}</p>
          </td>
          <td className="px-4 py-3 text-slate-600">{linha.setor ?? '—'}</td>
          <td className="px-4 py-3 text-slate-600">{linha.origem}</td>
          <td className="px-4 py-3 text-slate-600">
            {formatarPontos(linha.pontuacao_original)}
          </td>
          <td className="px-4 py-3 text-slate-600">{linha.dias_atraso}</td>
          <td className="px-4 py-3 text-slate-600">
            {Number(linha.fator_reducao).toFixed(4).replace('.', ',')}
          </td>
          <td className="px-4 py-3 font-semibold text-azul-900">
            {formatarPontos(linha.pontuacao_final)}
          </td>
          <td className="px-4 py-3 text-slate-600">
            {formatarPontos(linha.total_acumulado)}
          </td>
          <td className="px-4 py-3 text-slate-600">
            {linha.posicao !== null ? `${linha.posicao}º` : '—'}
          </td>
        </tr>
      ))}
    </Tabela>
  )
}

// --------------------------------------------------------------------------
// Sugestões (seção 20.4)
// --------------------------------------------------------------------------
function ListaSugestoes({
  linhas,
  rotuloBeneficio,
}: {
  linhas: LinhaSugestaoRelatorio[]
  rotuloBeneficio: (codigo: string) => string
}) {
  if (linhas.length === 0) {
    return (
      <Cartao>
        <p className="text-sm text-slate-500">
          Nenhuma ideia encontrada com os filtros atuais.
        </p>
      </Cartao>
    )
  }

  return (
    <div className="space-y-3">
      {linhas.map((linha, indice) => (
        <Cartao key={`${linha.matricula}-${indice}`} className="space-y-3">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="font-semibold text-azul-900">{linha.nome_completo}</p>
              <p className="text-xs text-slate-500">
                {linha.setor ?? 'Sem setor'} · enviada em{' '}
                {formatarDataHora(linha.enviado_em)}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {linha.destaque && (
                <span className="rounded-full bg-amarelo-100 px-2.5 py-1 text-xs font-semibold text-amarelo-900">
                  Destaque
                </span>
              )}
              <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-700">
                {ROTULO_STATUS_SUGESTAO[linha.status] ?? linha.status}
              </span>
            </div>
          </div>

          <p className="text-sm text-slate-700">{linha.descricao}</p>

          {linha.beneficios.length > 0 && (
            <p className="text-xs text-slate-500">
              Benefícios: {linha.beneficios.map(rotuloBeneficio).join(', ')}
            </p>
          )}

          {linha.avaliado_em ? (
            <div className="grid gap-2 rounded-xl bg-slate-50 px-4 py-3 text-sm sm:grid-cols-4">
              <Dado rotulo="Avaliador" valor={linha.avaliador ?? '—'} />
              <Dado
                rotulo="Nota original"
                valor={formatarPontos(linha.nota_original)}
              />
              <Dado rotulo="Dias de atraso" valor={String(linha.dias_atraso)} />
              <Dado
                rotulo="Pontos finais"
                valor={
                  linha.pontuavel ? formatarPontos(linha.pontuacao_final) : 'Não pontuável'
                }
              />
              {linha.justificativa && (
                <p className="text-slate-600 sm:col-span-4">{linha.justificativa}</p>
              )}
            </div>
          ) : (
            <p className="text-sm text-slate-500">Aguardando avaliação.</p>
          )}
        </Cartao>
      ))}
    </div>
  )
}

function Dado({ rotulo, valor }: { rotulo: string; valor: string }) {
  return (
    <div>
      <p className="text-xs uppercase tracking-wide text-slate-500">{rotulo}</p>
      <p className="font-medium text-slate-800">{valor}</p>
    </div>
  )
}

// --------------------------------------------------------------------------
// Premiação (seção 21)
// --------------------------------------------------------------------------
function PainelPremiacao({ dados }: { dados: PainelElegibilidade }) {
  return (
    <div className="space-y-4">
      {!dados.premiacao_habilitada && (
        <Alerta tipo="info" titulo="Premiação desativada nesta campanha">
          A lista abaixo mostra quem cumpriu o critério, mas a premiação ainda não
          está habilitada nas configurações da campanha.
        </Alerta>
      )}

      <Cartao className="space-y-2">
        <p className="text-sm text-slate-600">
          É elegível quem concluiu as seis estações dentro do período da campanha.
          Não há pontuação mínima, e cada matrícula conta uma única participação.
        </p>
        <p className="text-sm font-semibold text-azul-900">
          {dados.resumo.elegiveis} elegíveis de {dados.resumo.total} inscritos ·{' '}
          {dados.resumo.nao_elegiveis} ainda não elegíveis
        </p>
      </Cartao>

      <Tabela
        vazia={dados.itens.length === 0}
        colunas={['Nome', 'Matrícula', 'Setor', 'Turno', 'Elegível', 'Motivo', 'Conclusão']}
      >
        {dados.itens.map((linha: LinhaElegivel) => (
          <tr key={linha.usuario_id}>
            <td className="px-4 py-3 font-medium text-slate-800">
              {linha.nome_completo}
            </td>
            <td className="px-4 py-3 text-slate-600">{linha.matricula}</td>
            <td className="px-4 py-3 text-slate-600">{linha.setor ?? '—'}</td>
            <td className="px-4 py-3 text-slate-600">{linha.turno ?? '—'}</td>
            <td className="px-4 py-3">
              <span
                className={
                  linha.elegivel
                    ? 'rounded-full bg-green-50 px-2.5 py-1 text-xs font-semibold text-green-700'
                    : 'rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-600'
                }
              >
                {linha.elegivel ? 'Sim' : 'Não'}
              </span>
            </td>
            <td className="px-4 py-3 text-slate-600">{linha.motivo}</td>
            <td className="whitespace-nowrap px-4 py-3 text-slate-600">
              {formatarDataHora(linha.concluido_em) || '—'}
            </td>
          </tr>
        ))}
      </Tabela>
    </div>
  )
}
