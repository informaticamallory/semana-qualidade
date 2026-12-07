import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Check,
  Columns3,
  Inbox,
  Lightbulb,
  Lock,
  Search,
  Star,
  StarOff,
  Trash2,
} from 'lucide-react'
import { useMemo, useState, type ReactNode } from 'react'
import { Avatar } from '@/componentes/Avatar'
import { VerAnexo } from '@/componentes/AnexoDaIdeia'
import { Modal } from '@/componentes/Modal'
import { ComCampanhaEmFoco } from '@/componentes/SeletorCampanha'
import { Alerta, Botao, Campo, Carregando, Cartao, Selecao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { formatarDataHora, formatarPontos } from '@/lib/formato'
import type {
  BeneficioDisponivel,
  ResultadoAvaliacaoSugestao,
  ResumoSugestoes,
  SugestaoGestor,
} from '@/lib/tipos'

type Aba = 'todas' | 'avaliar' | 'avaliadas' | 'escolhidas'
type Ordem = 'recentes' | 'nota' | 'antigas'

const ABAS: { codigo: Aba; rotulo: string }[] = [
  { codigo: 'avaliar', rotulo: 'A avaliar' },
  { codigo: 'avaliadas', rotulo: 'Avaliadas' },
  { codigo: 'escolhidas', rotulo: 'Escolhidas' },
  { codigo: 'todas', rotulo: 'Todas' },
]

const MAX_COMPARAR = 3

function naAba(sugestao: SugestaoGestor, aba: Aba): boolean {
  if (aba === 'avaliar') return sugestao.avaliado_em === null && !sugestao.destaque
  if (aba === 'avaliadas') return sugestao.avaliado_em !== null
  if (aba === 'escolhidas') return sugestao.destaque
  return true
}

/**
 * Ideia que Vale — a tela da gestão para ler, dar nota e escolher as melhores.
 *
 * Lista compacta com filtros; cada ideia abre um painel com o texto inteiro e
 * a avaliação. As escolhidas ficam marcadas e podem ser comparadas lado a
 * lado. A nota é sempre da gestão: nada é atribuído automaticamente.
 */
export default function Ideias() {
  return (
    <ComCampanhaEmFoco titulo="Ideia que Vale">
      {(campanhaId) => <PainelIdeias key={campanhaId} campanhaId={campanhaId} />}
    </ComCampanhaEmFoco>
  )
}

/**
 * A lista e a avaliação. ``modoAvaliador``: o participante marcado como
 * avaliador de ideias. Ele só dá a nota: não escolhe as melhores, não vê a
 * observação interna e não avalia a própria ideia (o servidor garante tudo
 * isso; aqui a tela só não oferece).
 */
export function PainelIdeias({
  campanhaId,
  modoAvaliador = false,
  meuId,
}: {
  campanhaId: number
  modoAvaliador?: boolean
  meuId?: number
}) {
  const clienteQuery = useQueryClient()
  // Excluir ideia é só do Superadmin; o servidor também confere.
  const { ehAdmin } = useAuth()
  // Sem escolha, abre em 'A avaliar'; se não houver nada a avaliar, em 'Todas'.
  const [abaEscolhida, setAba] = useState<Aba | null>(null)
  const [ordem, setOrdem] = useState<Ordem>('recentes')
  const [busca, setBusca] = useState('')
  const [area, setArea] = useState('')
  const [aberta, setAberta] = useState<number | null>(null)
  const [comparar, setComparar] = useState<number[]>([])
  const [comparando, setComparando] = useState(false)
  const [aviso, setAviso] = useState<string | null>(null)
  const [erro, setErro] = useState<string | null>(null)

  const chave = ['campanha', campanhaId, 'sugestoes']
  const resumo = useQuery({
    queryKey: [...chave, 'resumo'],
    queryFn: async () =>
      (await api.get<ResumoSugestoes>(`/api/v1/campanhas/${campanhaId}/sugestoes/resumo`)).data,
  })
  const sugestoes = useQuery({
    queryKey: [...chave, 'todas'],
    queryFn: async () =>
      (await api.get<SugestaoGestor[]>(`/api/v1/campanhas/${campanhaId}/sugestoes`)).data,
  })
  const beneficios = useQuery({
    queryKey: ['beneficios-sugestao'],
    queryFn: async () =>
      (await api.get<BeneficioDisponivel[]>('/api/v1/jornada/sugestoes/beneficios')).data,
    staleTime: 10 * 60 * 1000,
  })

  function recarregar(mensagem?: string) {
    setErro(null)
    if (mensagem) setAviso(mensagem)
    void clienteQuery.invalidateQueries({ queryKey: chave })
  }

  function falhar(falha: unknown) {
    setAviso(null)
    setErro(mensagemDeErro(falha))
  }

  const todas = sugestoes.data ?? []
  const notaMaxima = resumo.data?.pontuacao_maxima ?? '0'
  const semPontos = Number(notaMaxima) === 0
  const areas = useMemo(
    () => [...new Set(todas.map((item) => item.area ?? 'Sem área'))].sort(),
    [todas],
  )
  const aba: Aba =
    abaEscolhida ?? (todas.some((item) => naAba(item, 'avaliar')) ? 'avaliar' : 'todas')
  const termo = busca.trim().toLowerCase()
  const visiveis = todas
    .filter((item) => naAba(item, aba))
    .filter((item) => !area || (item.area ?? 'Sem área') === area)
    .filter(
      (item) =>
        !termo ||
        [item.participante.nome_completo, item.participante.matricula, item.onde, item.problema, item.descricao]
          .filter(Boolean)
          .some((texto) => String(texto).toLowerCase().includes(termo)),
    )
    .sort((a, b) => {
      if (ordem === 'nota') return Number(b.nota_original ?? -1) - Number(a.nota_original ?? -1)
      const diferenca = new Date(a.enviado_em).getTime() - new Date(b.enviado_em).getTime()
      return ordem === 'antigas' ? diferenca : -diferenca
    })

  const contagem = (alvo: Aba) => todas.filter((item) => naAba(item, alvo)).length
  // Ganhos de versões anteriores não estão na lista atual: vira texto legível.
  const rotuloBeneficio = (codigo: string) =>
    beneficios.data?.find((item) => item.codigo === codigo)?.rotulo ??
    codigo.charAt(0) + codigo.slice(1).toLowerCase().replace(/_/g, ' ')
  const selecionada = todas.find((item) => item.id === aberta) ?? null
  const emComparacao = todas.filter((item) => comparar.includes(item.id))

  function alternarComparar(id: number) {
    setComparar((atual) =>
      atual.includes(id)
        ? atual.filter((item) => item !== id)
        : atual.length >= MAX_COMPARAR
          ? atual
          : [...atual, id],
    )
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-azul-900">Ideia que Vale</h1>
          {modoAvaliador ? (
            <p className="mt-1 text-sm text-slate-600">
              Leia as ideias e dê a nota
              {semPontos ? '' : ` (até ${formatarPontos(notaMaxima)} pontos, soma no ranking)`}.
              A escolha das melhores fica com a gestão, e a sua ideia é avaliada por outra pessoa.
            </p>
          ) : (
            <p className="mt-1 text-sm text-slate-600">
              Leia as ideias, dê a nota
              {semPontos ? '' : ` (até ${formatarPontos(notaMaxima)} pontos, soma no ranking)`} e
              escolha as melhores. O sistema não dá nota sozinho.
            </p>
          )}
        </div>
        {comparar.length > 0 && (
          <Botao
            variante="secundario"
            disabled={comparar.length < 2}
            onClick={() => setComparando(true)}
            iconeEsquerda={<Columns3 className="h-4 w-4" aria-hidden />}
          >
            Comparar {comparar.length} de {MAX_COMPARAR}
          </Botao>
        )}
      </div>

      {aviso && <Alerta tipo="sucesso">{aviso}</Alerta>}
      {erro && <Alerta tipo="erro">{erro}</Alerta>}

      {/* Abas com contagem --------------------------------------------- */}
      <div role="group" aria-label="Situação das ideias" className="flex flex-wrap gap-2">
        {ABAS.map((item) => (
          <button
            key={item.codigo}
            type="button"
            aria-pressed={aba === item.codigo}
            onClick={() => setAba(item.codigo)}
            className={`inline-flex min-h-11 items-center gap-2 rounded-xl px-4 text-sm font-semibold transition-colors ${
              aba === item.codigo
                ? 'bg-azul-900 text-white'
                : 'bg-white text-slate-600 hover:bg-slate-100'
            }`}
          >
            {item.rotulo}
            <span
              className={`rounded-full px-2 py-0.5 text-xs ${
                aba === item.codigo ? 'bg-white/20' : 'bg-slate-100'
              }`}
            >
              {contagem(item.codigo)}
            </span>
          </button>
        ))}
      </div>

      <Cartao className="grid gap-3 py-4 sm:grid-cols-[1fr_12rem_12rem] sm:items-end">
        <div className="relative">
          <Campo
            rotulo="Buscar"
            value={busca}
            onChange={(evento) => setBusca(evento.target.value)}
            placeholder="Nome, matrícula, onde ou texto da ideia"
            className="pl-10"
          />
          <Search
            className="pointer-events-none absolute bottom-3.5 left-3.5 h-4 w-4 text-slate-400"
            aria-hidden
          />
        </div>
        <Selecao rotulo="Área" value={area} onChange={(evento) => setArea(evento.target.value)}>
          <option value="">Todas</option>
          {areas.map((nome) => (
            <option key={nome} value={nome}>
              {nome}
            </option>
          ))}
        </Selecao>
        <Selecao
          rotulo="Ordenar"
          value={ordem}
          onChange={(evento) => setOrdem(evento.target.value as Ordem)}
        >
          <option value="recentes">Mais recentes</option>
          <option value="antigas">Mais antigas</option>
          {!semPontos && <option value="nota">Maior nota</option>}
        </Selecao>
      </Cartao>

      {/* Lista --------------------------------------------------------- */}
      {sugestoes.isPending ? (
        <Carregando texto="Carregando ideias…" />
      ) : sugestoes.isError ? (
        <Alerta tipo="erro">{mensagemDeErro(sugestoes.error)}</Alerta>
      ) : visiveis.length === 0 ? (
        <Cartao>
          <div className="flex flex-col items-center gap-3 py-8 text-center">
            <Inbox className="h-10 w-10 text-slate-300" aria-hidden />
            <p className="text-sm text-slate-500">
              {todas.length === 0
                ? 'Nenhuma ideia enviada nesta campanha ainda.'
                : 'Nenhuma ideia nesta seleção.'}
            </p>
          </div>
        </Cartao>
      ) : (
        <Cartao className="!p-0">
          <ul className="divide-y divide-slate-200">
            {visiveis.map((sugestao) => (
              <LinhaIdeia
                key={sugestao.id}
                sugestao={sugestao}
                semPontos={semPontos}
                notaMaxima={notaMaxima}
                comparando={comparar.includes(sugestao.id)}
                podeComparar={comparar.length < MAX_COMPARAR}
                aoComparar={() => alternarComparar(sugestao.id)}
                aoAbrir={() => setAberta(sugestao.id)}
                propria={modoAvaliador && sugestao.participante.id === meuId}
              />
            ))}
          </ul>
        </Cartao>
      )}

      {selecionada && (
        <Modal
          titulo={`Ideia de ${selecionada.participante.nome_completo}`}
          aoFechar={() => setAberta(null)}
          largura="xl"
        >
          <PainelDaIdeia
            key={selecionada.id}
            campanhaId={campanhaId}
            sugestao={selecionada}
            notaMaxima={notaMaxima}
            semPontos={semPontos}
            rotuloBeneficio={rotuloBeneficio}
            aoConcluir={recarregar}
            aoFalhar={falhar}
            modoAvaliador={modoAvaliador}
            propria={modoAvaliador && selecionada.participante.id === meuId}
            podeExcluir={ehAdmin && !modoAvaliador}
            aoExcluir={(mensagem) => {
              setAberta(null)
              recarregar(mensagem)
            }}
          />
        </Modal>
      )}

      {comparando && emComparacao.length >= 2 && (
        <Modal titulo="Comparar ideias" aoFechar={() => setComparando(false)} largura="xl">
          <Comparacao
            ideias={emComparacao}
            semPontos={semPontos}
            rotuloBeneficio={rotuloBeneficio}
            aoAbrir={(id) => {
              setComparando(false)
              setAberta(id)
            }}
          />
        </Modal>
      )}
    </div>
  )
}

// --------------------------------------------------------------------------
function Etiquetas({ sugestao, semPontos, notaMaxima }: { sugestao: SugestaoGestor; semPontos: boolean; notaMaxima: string }) {
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {sugestao.destaque && (
        <span className="inline-flex items-center gap-1 rounded-full bg-amarelo-400 px-2.5 py-1 text-xs font-bold text-azul-900">
          <Star className="h-3.5 w-3.5" aria-hidden />
          Escolhida
        </span>
      )}
      {sugestao.avaliado_em === null ? (
        <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-600">
          A avaliar
        </span>
      ) : semPontos ? (
        <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700">
          Avaliada
        </span>
      ) : (
        <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-bold text-emerald-700">
          Nota {formatarPontos(sugestao.nota_original)} / {formatarPontos(notaMaxima)}
        </span>
      )}
      {!semPontos && !sugestao.pontuavel && (
        <span
          className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-500"
          title="Só a primeira ideia de cada pessoa soma pontos."
        >
          Não soma pontos
        </span>
      )}
    </div>
  )
}

function LinhaIdeia({
  sugestao,
  semPontos,
  notaMaxima,
  comparando,
  podeComparar,
  aoComparar,
  aoAbrir,
  propria = false,
}: {
  sugestao: SugestaoGestor
  semPontos: boolean
  notaMaxima: string
  comparando: boolean
  podeComparar: boolean
  aoComparar: () => void
  aoAbrir: () => void
  /** A ideia do próprio avaliador: aparece, mas quem avalia é outra pessoa. */
  propria?: boolean
}) {
  const origem = [sugestao.participante.setor?.nome, sugestao.area].filter(Boolean).join(' · ')
  return (
    <li className={`flex gap-3 px-4 py-4 sm:px-5 ${sugestao.destaque ? 'bg-amarelo-50/60' : ''}`}>
      <input
        type="checkbox"
        checked={comparando}
        disabled={!comparando && !podeComparar}
        onChange={aoComparar}
        aria-label={`Comparar a ideia de ${sugestao.participante.nome_completo}`}
        title="Marcar para comparar"
        className="mt-1.5 h-5 w-5 shrink-0 rounded border-slate-300"
      />
      <button type="button" onClick={aoAbrir} className="min-w-0 flex-1 text-left">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <p className="font-semibold text-slate-900">
              {sugestao.participante.nome_completo}
              {propria && <span className="ml-1 font-normal text-slate-500">(você)</span>}
            </p>
            <p className="text-xs text-slate-500">
              {[origem, formatarDataHora(sugestao.enviado_em)].filter(Boolean).join(' · ')}
            </p>
          </div>
          {propria ? (
            <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-600">
              <Lock className="h-3.5 w-3.5" aria-hidden />
              Sua ideia: outra pessoa avalia
            </span>
          ) : (
            <Etiquetas sugestao={sugestao} semPontos={semPontos} notaMaxima={notaMaxima} />
          )}
        </div>
        {sugestao.onde && (
          <p className="mt-2 text-xs font-bold uppercase tracking-wide text-laranja-700">
            {sugestao.onde}
          </p>
        )}
        <p className="mt-1 line-clamp-2 text-sm leading-relaxed text-slate-700">
          {sugestao.descricao}
        </p>
      </button>
    </li>
  )
}

function Bloco({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <div>
      <p className="text-xs font-bold uppercase tracking-wide text-slate-500">{titulo}</p>
      <div className="mt-1 whitespace-pre-line text-sm leading-relaxed text-slate-800">
        {children}
      </div>
    </div>
  )
}

function ConteudoDaIdeia({
  sugestao,
  rotuloBeneficio,
}: {
  sugestao: SugestaoGestor
  rotuloBeneficio: (codigo: string) => string
}) {
  return (
    <div className="space-y-3 rounded-xl bg-slate-50 p-4">
      {sugestao.onde && <Bloco titulo="Onde">{sugestao.onde}</Bloco>}
      {sugestao.problema && <Bloco titulo="Problema ou oportunidade">{sugestao.problema}</Bloco>}
      <Bloco titulo="Ideia">{sugestao.descricao}</Bloco>
      {sugestao.beneficios.length > 0 && (
        <ul className="flex flex-wrap gap-2">
          {sugestao.beneficios.map((codigo) => (
            <li
              key={codigo}
              className="inline-flex items-center gap-1.5 rounded-full bg-white px-2.5 py-1 text-xs font-semibold text-azul-900"
            >
              <Lightbulb className="h-3 w-3" aria-hidden />
              {rotuloBeneficio(codigo)}
            </li>
          ))}
        </ul>
      )}
      {sugestao.anexo && (
        <Bloco titulo="Anexo">
          <VerAnexo anexo={sugestao.anexo} />
        </Bloco>
      )}
    </div>
  )
}

// --------------------------------------------------------------------------
function PainelDaIdeia({
  campanhaId,
  sugestao,
  notaMaxima,
  semPontos,
  rotuloBeneficio,
  aoConcluir,
  aoFalhar,
  modoAvaliador = false,
  propria = false,
  podeExcluir = false,
  aoExcluir,
}: {
  campanhaId: number
  sugestao: SugestaoGestor
  notaMaxima: string
  semPontos: boolean
  rotuloBeneficio: (codigo: string) => string
  aoConcluir: (mensagem?: string) => void
  aoFalhar: (falha: unknown) => void
  modoAvaliador?: boolean
  propria?: boolean
  podeExcluir?: boolean
  aoExcluir?: (mensagem: string) => void
}) {
  const jaAvaliada = sugestao.avaliado_em !== null
  const [editando, setEditando] = useState(!jaAvaliada)
  const [nota, setNota] = useState(sugestao.nota_original ?? (semPontos ? '0' : ''))
  const [justificativa, setJustificativa] = useState(
    sugestao.avaliacao_vigente?.justificativa ?? '',
  )
  const [observacao, setObservacao] = useState(sugestao.avaliacao_vigente?.observacao_interna ?? '')
  const [motivo, setMotivo] = useState('')
  const url = `/api/v1/campanhas/${campanhaId}/sugestoes/${sugestao.id}`

  const avaliar = useMutation({
    // ``escolher``: salva a nota e já escolhe entre as melhores, numa chamada
    // só (o servidor só aceita a escolha da gestão). Sem ele, a nota mantém a
    // escolha como está.
    mutationFn: async (escolher: boolean) => {
      const destaque = escolher || sugestao.destaque
      const dados = (
        await api.post<ResultadoAvaliacaoSugestao>(`${url}/avaliar`, {
          nota,
          justificativa: justificativa || null,
          status: destaque ? 'SELECIONADA' : 'AVALIADA',
          destaque,
          observacao_interna: observacao || null,
          motivo_revisao: motivo || null,
        })
      ).data
      return { dados, escolher }
    },
    onSuccess: ({ dados, escolher }) => {
      setEditando(false)
      setMotivo('')
      aoConcluir(
        escolher
          ? `${dados.mensagem} Ideia de ${sugestao.participante.nome_completo} escolhida entre as melhores.`
          : dados.mensagem,
      )
    },
    onError: aoFalhar,
  })

  const escolher = useMutation({
    mutationFn: async () => {
      if (sugestao.destaque) await api.delete(`${url}/destaque`)
      else await api.post(`${url}/destaque`)
    },
    onSuccess: () =>
      aoConcluir(
        sugestao.destaque
          ? 'A ideia saiu das escolhidas.'
          : `Ideia de ${sugestao.participante.nome_completo} escolhida entre as melhores.`,
      ),
    onError: aoFalhar,
  })

  // Excluir de vez (só o Superadmin): some a ideia, as notas e os pontos.
  const [confirmandoExclusao, setConfirmandoExclusao] = useState(false)
  const [motivoExclusao, setMotivoExclusao] = useState('')
  const excluir = useMutation({
    mutationFn: async () =>
      (await api.post<{ mensagem: string }>(`${url}/excluir`, { motivo: motivoExclusao.trim() }))
        .data,
    onSuccess: (dados) => aoExcluir?.(dados.mensagem),
    onError: aoFalhar,
  })
  const motivoExclusaoValido = motivoExclusao.trim().length >= 5

  const notaNumero = Number(nota)
  const notaValida =
    nota !== '' && Number.isFinite(notaNumero) && notaNumero >= 0 && notaNumero <= Number(notaMaxima)
  const motivoFalta = jaAvaliada && motivo.trim().length === 0
  const podeEscolher = sugestao.destaque || semPontos || jaAvaliada

  // A gestão pode salvar a nota e já escolher, sem esperar o botão separado.
  const podeSalvarEEscolher = !modoAvaliador && !sugestao.destaque && !semPontos

  return (
    // No computador, a ideia à esquerda e a avaliação à direita: cabe na tela
    // sem rolar (pedido de 07/12/2026). No celular, uma coluna.
    <div className="grid gap-5 lg:grid-cols-2 lg:gap-6">
      <div className="min-w-0 space-y-4">
        <div className="flex flex-wrap items-center gap-3">
          <Avatar
            nome={sugestao.participante.nome_completo}
            fotoUrl={sugestao.participante.foto_url}
            tamanho="p"
          />
          <div className="min-w-0 flex-1">
            <p className="text-sm text-slate-600">
              Matrícula {sugestao.participante.matricula}
              {sugestao.participante.setor && ` · ${sugestao.participante.setor.nome}`}
              {sugestao.area && ` · ${sugestao.area}`}
            </p>
            <p className="text-xs text-slate-500">
              Enviada em {formatarDataHora(sugestao.enviado_em)}
            </p>
          </div>
          <Etiquetas sugestao={sugestao} semPontos={semPontos} notaMaxima={notaMaxima} />
        </div>

        <ConteudoDaIdeia sugestao={sugestao} rotuloBeneficio={rotuloBeneficio} />

        {propria && (
          <Alerta tipo="info">
            Esta é a sua ideia. Quem dá a nota é outra pessoa: você não avalia a própria ideia.
          </Alerta>
        )}
      </div>

      <div className="min-w-0 space-y-4">
      {/* Nota ------------------------------------------------------------ */}
      {propria ? null : !editando ? (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-slate-700">
            {semPontos ? (
              'Avaliada.'
            ) : (
              <>
                Nota <strong>{formatarPontos(sugestao.nota_original)}</strong> de{' '}
                {formatarPontos(notaMaxima)} · {formatarPontos(sugestao.pontuacao_final)} ponto(s)
                creditado(s)
              </>
            )}
            {sugestao.avaliacao_vigente?.justificativa && (
              <span className="mt-1 block text-slate-500">
                “{sugestao.avaliacao_vigente.justificativa}”
              </span>
            )}
          </p>
          <Botao variante="contorno" onClick={() => setEditando(true)}>
            Revisar nota
          </Botao>
        </div>
      ) : (
        <div className="space-y-4 max-lg:border-t max-lg:border-slate-200 max-lg:pt-4">
          {!semPontos && (
            <div className="max-w-xs">
              <Campo
                rotulo={`Nota (0 a ${formatarPontos(notaMaxima)})`}
                type="number"
                min={0}
                max={Number(notaMaxima)}
                step="1"
                value={nota}
                onChange={(evento) => setNota(evento.target.value)}
                autoFocus
                erro={
                  nota !== '' && !notaValida
                    ? `Informe um valor entre 0 e ${formatarPontos(notaMaxima)}.`
                    : undefined
                }
              />
            </div>
          )}
          <div>
            <label className="rotulo" htmlFor={`justificativa-${sugestao.id}`}>
              Comentário para quem enviou <span className="font-normal text-slate-500">(opcional)</span>
            </label>
            <textarea
              id={`justificativa-${sugestao.id}`}
              rows={2}
              value={justificativa}
              onChange={(evento) => setJustificativa(evento.target.value)}
              className="w-full rounded-xl border border-slate-300 px-4 py-3 text-base text-slate-900 focus:border-laranja-500"
            />
          </div>
          {!modoAvaliador && (
            <details className="rounded-xl border border-slate-200 px-4 py-3">
              <summary className="cursor-pointer text-sm font-semibold text-slate-700">
                Observação interna (só a gestão vê)
              </summary>
              <textarea
                aria-label="Observação interna"
                rows={2}
                value={observacao}
                onChange={(evento) => setObservacao(evento.target.value)}
                className="mt-2 w-full rounded-xl border border-slate-300 px-4 py-3 text-base text-slate-900 focus:border-laranja-500"
              />
            </details>
          )}
          {jaAvaliada && (
            <Campo
              rotulo="Motivo da revisão"
              value={motivo}
              onChange={(evento) => setMotivo(evento.target.value)}
              auxiliar="Fica no histórico da ideia."
            />
          )}
          <div className="flex flex-wrap gap-2">
            <Botao
              carregando={avaliar.isPending && avaliar.variables === false}
              disabled={!notaValida || motivoFalta || avaliar.isPending}
              onClick={() => avaliar.mutate(false)}
              iconeEsquerda={<Check className="h-4 w-4" aria-hidden />}
            >
              {semPontos ? 'Marcar como avaliada' : 'Salvar nota'}
            </Botao>
            {podeSalvarEEscolher && (
              <Botao
                variante="secundario"
                carregando={avaliar.isPending && avaliar.variables === true}
                disabled={!notaValida || motivoFalta || avaliar.isPending}
                onClick={() => avaliar.mutate(true)}
                iconeEsquerda={<Star className="h-4 w-4" aria-hidden />}
              >
                Salvar e escolher como melhor
              </Botao>
            )}
            {jaAvaliada && (
              <Botao variante="sutil" onClick={() => setEditando(false)}>
                Cancelar
              </Botao>
            )}
          </div>
        </div>
      )}

      {/* Escolher entre as melhores (só a gestão), depois da nota --------- */}
      {!modoAvaliador && podeEscolher && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border-2 border-amarelo-400 bg-amarelo-50 px-4 py-3">
          <p className="text-sm text-azul-900">
            {sugestao.destaque
              ? 'Esta ideia está entre as escolhidas.'
              : 'Gostou? Escolha esta ideia entre as melhores.'}
          </p>
          <Botao
            variante={sugestao.destaque ? 'contorno' : 'secundario'}
            carregando={escolher.isPending}
            onClick={() => escolher.mutate()}
            iconeEsquerda={
              sugestao.destaque ? (
                <StarOff className="h-4 w-4" aria-hidden />
              ) : (
                <Star className="h-4 w-4" aria-hidden />
              )
            }
          >
            {sugestao.destaque ? 'Tirar da escolha' : 'Escolher como melhor'}
          </Botao>
        </div>
      )}

      {/* Excluir de vez (só o Superadmin) -------------------------------- */}
      {podeExcluir &&
        (confirmandoExclusao ? (
          <div className="space-y-3 rounded-xl border-2 border-red-200 bg-red-50 px-4 py-3">
            <p className="text-sm text-red-900">
              <strong>Excluir de vez?</strong> A ideia, as notas e os pontos dela saem do
              ranking e não voltam. Se {sugestao.participante.nome_completo} mandou outra ideia,
              a seguinte passa a valer.
            </p>
            <div>
              <label className="rotulo" htmlFor={`motivo-exclusao-${sugestao.id}`}>
                Motivo (fica no Histórico Administrativo)
              </label>
              <textarea
                id={`motivo-exclusao-${sugestao.id}`}
                rows={2}
                maxLength={500}
                value={motivoExclusao}
                onChange={(evento) => setMotivoExclusao(evento.target.value)}
                autoFocus
                className="w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-base text-slate-900 focus:border-laranja-500"
              />
              {!motivoExclusaoValido && (
                <p className="mt-1 text-xs text-slate-600">Pelo menos 5 caracteres.</p>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              <Botao
                className="!bg-red-600 hover:!bg-red-800"
                carregando={excluir.isPending}
                disabled={!motivoExclusaoValido || excluir.isPending}
                onClick={() => excluir.mutate()}
                iconeEsquerda={<Trash2 className="h-4 w-4" aria-hidden />}
              >
                Excluir de vez
              </Botao>
              <Botao
                variante="sutil"
                disabled={excluir.isPending}
                onClick={() => {
                  setConfirmandoExclusao(false)
                  setMotivoExclusao('')
                }}
              >
                Cancelar
              </Botao>
            </div>
          </div>
        ) : (
          <div className="flex justify-end">
            <Botao
              variante="sutil"
              className="!text-red-600 hover:!bg-red-50"
              onClick={() => setConfirmandoExclusao(true)}
              iconeEsquerda={<Trash2 className="h-4 w-4" aria-hidden />}
            >
              Excluir ideia
            </Botao>
          </div>
        ))}
      </div>
    </div>
  )
}

// --------------------------------------------------------------------------
function Comparacao({
  ideias,
  semPontos,
  rotuloBeneficio,
  aoAbrir,
}: {
  ideias: SugestaoGestor[]
  semPontos: boolean
  rotuloBeneficio: (codigo: string) => string
  aoAbrir: (id: number) => void
}) {
  return (
    <div
      className={`grid gap-4 ${ideias.length === 3 ? 'lg:grid-cols-3' : 'md:grid-cols-2'}`}
    >
      {ideias.map((sugestao) => (
        <div key={sugestao.id} className="flex flex-col gap-3 rounded-2xl border border-slate-200 p-4">
          <div>
            <p className="font-semibold text-slate-900">{sugestao.participante.nome_completo}</p>
            <p className="text-xs text-slate-500">
              {[sugestao.participante.setor?.nome, sugestao.area].filter(Boolean).join(' · ')}
            </p>
            {!semPontos && sugestao.avaliado_em && (
              <p className="mt-1 text-sm font-bold text-emerald-700">
                Nota {formatarPontos(sugestao.nota_original)}
              </p>
            )}
            {sugestao.destaque && (
              <p className="mt-1 inline-flex items-center gap-1 text-xs font-bold text-laranja-700">
                <Star className="h-3.5 w-3.5" aria-hidden /> Escolhida
              </p>
            )}
          </div>
          <div className="flex-1">
            <ConteudoDaIdeia sugestao={sugestao} rotuloBeneficio={rotuloBeneficio} />
          </div>
          <Botao variante="contorno" onClick={() => aoAbrir(sugestao.id)}>
            Abrir para avaliar
          </Botao>
        </div>
      ))}
    </div>
  )
}
