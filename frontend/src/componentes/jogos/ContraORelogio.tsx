import { Flag, Play } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Botao } from '@/componentes/ui'
import { TOM_AVISO, type Aviso, type ControleDoJogo } from './controle'
import { ETIQUETA, LICAO, NUMERO_GRANDE } from './estilo'

interface VisivelRelogio {
  etapa: 'jogando' | 'fim'
  etapas: { nome: string; total_cartas: number; feitas: number; titulos: string[] }[]
  etapa_atual: number
  cartas: { id: string; texto: string; situacao: 'disponivel' | 'usada' | 'armadilha' }[]
  decorrido_s: number
  itens: number
  contido_em_s: number | null
  parado_em_s: number | null
  penalidades: number
  relogio: { taxa_inicial: number; aceleracao: number; taxa_contido: number }
  pontos?: string
  classificacao?: { titulo: string; texto: string }
  estatisticas?: { itens: number; tempo_s: number; fora_de_ordem: number; armadilhas: number }
  papel?: { titulo: string; texto: string }[]
  licao?: string | null
}

/** Mesma conta do servidor; aqui só para animar o contador entre jogadas. */
function itensEm(jogo: VisivelRelogio, segundos: number): number {
  const { taxa_inicial: inicial, aceleracao, taxa_contido: contido } = jogo.relogio
  const crescente = (t: number) => inicial * t + (aceleracao / 2) * t * t
  const c = jogo.contido_em_s
  if (c === null || segundos <= c) return crescente(segundos) + jogo.penalidades
  const fim = jogo.parado_em_s === null ? segundos : Math.min(segundos, jogo.parado_em_s)
  return crescente(c) + contido * Math.max(0, fim - c) + jogo.penalidades
}

function relogio(segundos: number): string {
  const total = Math.floor(segundos)
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`
}

const COMO_JOGAR = [
  ['O relógio corre', 'Os itens afetados aumentam a cada segundo.'],
  [
    'Siga a ordem certa',
    'A ordem de agir aparece na tela. Leia as cartas e encontre a ação de cada passo, do 1º ao 5º. Atenção: alguns passos têm mais de uma carta.',
  ],
  [
    'Cuidado com as armadilhas',
    'Algumas cartas parecem certas, mas não são. Erro aumenta o estrago.',
  ],
] as const

/**
 * As três caixas do original (.how), mostradas antes do "Começar": o relógio
 * só corre depois do clique, então a pessoa lê as regras com calma.
 *
 * No celular, uma embaixo da outra, com o número ao lado do texto para
 * ocupar menos altura; a partir de 1024 px, três colunas como no original
 * (no tablet o menu lateral aperta a página e três colunas não cabem).
 */
export function ComoJogarRelogio() {
  return (
    <ol className="grid gap-2.5 lg:grid-cols-3 lg:gap-3">
      {COMO_JOGAR.map(([titulo, texto], indice) => (
        <li
          key={titulo}
          className="flex gap-3 rounded-xl bg-white/10 px-4 py-3 text-left text-sm leading-snug text-slate-300 lg:block lg:py-3.5"
        >
          <span
            className="w-5 shrink-0 font-titulo text-[26px] font-bold leading-none text-laranja-400 lg:mb-1.5 lg:block lg:w-auto"
            aria-hidden
          >
            {indice + 1}
          </span>
          <span className="min-w-0">
            <b className="block text-base text-white">{titulo}</b>
            {texto}
          </span>
        </li>
      ))}
    </ol>
  )
}

/**
 * A tela de início do original (intro): a frase do desafio, as três caixas,
 * a regra dos pontos e o "Começar". O relógio só corre depois do clique.
 */
export function InicioRelogio({
  carregando,
  aoComecar,
}: {
  carregando: boolean
  aoComecar: () => void
}) {
  return (
    <div className="mt-5 rounded-2xl bg-azul-900 p-4 text-white sm:p-6">
      <h2 className="font-titulo text-xl font-bold leading-snug sm:text-[26px]">
        Um problema está se repetindo. Siga a ordem certa de agir e encontre a carta de cada
        passo, antes que o estrago cresça.
      </h2>
      <div className="mt-4">
        <ComoJogarRelogio />
      </div>
      <p className="mt-4 text-[15px] text-slate-300">
        Você começa com 100 pontos. Cada item afetado tira 1 ponto.
      </p>
      <div className="mt-4">
        <Botao
          variante="secundario"
          carregando={carregando}
          onClick={aoComecar}
          iconeEsquerda={<Play className="h-4 w-4" aria-hidden />}
        >
          Começar
        </Botao>
      </div>
      <p className="mt-4 flex items-start gap-2 text-sm text-slate-300">
        <Flag className="mt-0.5 h-4 w-4 shrink-0 text-laranja-400" aria-hidden />
        Vale só a primeira partida. Ao começar, a estação já conta para os brindes do dia; se a
        página fechar, você volta de onde parou.
      </p>
    </div>
  )
}

/**
 * Agir · Contra o Relógio: encontre a carta de cada passo, na ordem certa,
 * antes que o estrago cresça.
 *
 * O relógio que vale é o do servidor. A tela recebe quanto tempo passou e
 * anima o contador com a mesma fórmula, só para mostrar. As cores são as do
 * jogo original: o contador no painel marinho, o estado em vermelho, amarelo
 * ou verde, o passo da vez com contorno laranja.
 */
export function ContraORelogio({ controle }: { controle: ControleDoJogo }) {
  const jogo = controle.jogo as unknown as VisivelRelogio
  const recebido = useRef(performance.now())
  const [agora, setAgora] = useState(jogo.decorrido_s)
  const [aviso, setAviso] = useState<Aviso>({
    tom: 'neutro',
    titulo: 'O relógio já está correndo!',
    texto: 'Encontre a carta do passo 1: Parar.',
  })

  // Cada resposta do servidor acerta o relógio da tela.
  useEffect(() => {
    recebido.current = performance.now()
    setAgora(jogo.decorrido_s)
  }, [jogo.decorrido_s])

  useEffect(() => {
    if (jogo.etapa === 'fim') return
    const intervalo = window.setInterval(() => {
      setAgora(jogo.decorrido_s + (performance.now() - recebido.current) / 1000)
    }, 100)
    return () => window.clearInterval(intervalo)
  }, [jogo.etapa, jogo.decorrido_s])

  if (jogo.etapa === 'fim') {
    const estatisticas = jogo.estatisticas
    return (
      <div>
        <span className={ETIQUETA}>Resultado · Contra o Relógio</span>
        <h2 className="mt-2 text-2xl font-bold text-slate-900">{jogo.classificacao?.titulo}</h2>
        <p className="mt-1 text-[15px] text-slate-600">{jogo.classificacao?.texto}</p>
        <p className={`mt-3 ${NUMERO_GRANDE}`}>
          {Number(jogo.pontos ?? 0)}
          <span className="text-xl text-slate-600"> / 100 pontos</span>
        </p>
        {estatisticas && (
          <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
            {[
              [estatisticas.itens, 'itens afetados'],
              [relogio(estatisticas.tempo_s), 'tempo total'],
              [estatisticas.fora_de_ordem, 'ações fora de ordem'],
              [estatisticas.armadilhas, 'armadilhas'],
            ].map(([valor, rotulo]) => (
              <div key={String(rotulo)} className="rounded-xl bg-slate-50 p-3">
                <b className="block font-titulo text-2xl text-slate-900">{valor}</b>
                <span className="text-[13px] text-slate-600">{rotulo}</span>
              </div>
            ))}
          </div>
        )}
        <p className="mt-5 font-bold text-slate-900">O seu papel diante de um problema:</p>
        <ol className="mt-2 grid gap-1.5">
          {(jogo.papel ?? []).map((passo, indice) => (
            <li
              key={passo.titulo}
              className="flex gap-2.5 rounded-[10px] bg-slate-50 px-3 py-2.5 text-[15px] text-slate-900"
            >
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-laranja-500 text-xs font-bold text-azul-900">
                {indice + 1}
              </span>
              <span>
                <b>{passo.titulo}:</b> {passo.texto}
              </span>
            </li>
          ))}
        </ol>
        {jogo.licao && (
          <p className={`mt-4 ${LICAO}`}>
            <b className="text-amarelo-400">Para levar para a rotina:</b> {jogo.licao}
          </p>
        )}
      </div>
    )
  }

  async function jogarCarta(id: string) {
    const resposta = await controle.jogar({ tipo: 'carta', carta: id })
    const retorno = resposta?.retorno
    if (!retorno) return
    setAviso({
      tom: retorno.resultado === 'certa' || retorno.resultado === 'fim' ? 'ok' : 'erro',
      titulo: String(retorno.titulo ?? ''),
      texto: String(retorno.texto ?? ''),
    })
  }

  const itens = itensEm(jogo, agora)
  const status =
    jogo.parado_em_s !== null
      ? ['Parado', 'bg-emerald-400 text-emerald-900']
      : jogo.contido_em_s !== null
        ? ['Contido: crescendo devagar', 'bg-amarelo-400 text-azul-900']
        : ['Crescendo cada vez mais rápido', 'bg-red-400 text-red-900']
  const passo = Math.min(jogo.etapa_atual + 1, jogo.etapas.length)

  return (
    <div>
      <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.35fr)]">
        <div className="flex flex-col justify-between gap-2 rounded-[14px] bg-azul-900 px-[18px] py-4 text-white">
          <p className="text-[13px] font-semibold text-slate-300">Itens afetados</p>
          <p
            className="font-titulo text-6xl font-bold leading-none tabular-nums sm:text-7xl"
            aria-live="off"
          >
            {Math.floor(itens)}
          </p>
          <div className="flex flex-wrap items-center justify-between gap-2 text-[13px] font-bold">
            <span className={`rounded-full px-2.5 py-1 ${status[1]}`}>{status[0]}</span>
            <span className="tabular-nums text-slate-300">Tempo {relogio(agora)}</span>
          </div>
        </div>
        <div className="rounded-[14px] bg-slate-50 px-4 py-3.5">
          <h3 className="mb-2 text-[15px] font-bold text-slate-900">A ordem certa de agir</h3>
          <p className="-mt-1 mb-2.5 text-[13px] text-slate-600">
            Siga esta ordem: encontre abaixo a carta de cada passo. Atenção: alguns passos têm
            mais de uma carta.
          </p>
          <ol className="grid gap-1.5">
            {jogo.etapas.map((etapa, indice) => {
              const completa = etapa.feitas === etapa.total_cartas
              const atual = indice === jogo.etapa_atual && !completa
              return (
                <li
                  key={etapa.nome}
                  className={`flex min-h-9 items-center gap-2.5 rounded-[10px] px-2.5 py-1.5 text-sm ${
                    completa
                      ? 'border border-emerald-600 bg-emerald-50 font-semibold text-slate-900'
                      : atual
                        ? 'border-2 border-laranja-500 bg-white text-slate-900'
                        : 'border border-dashed border-slate-200 text-slate-600'
                  }`}
                >
                  <span
                    className={`flex h-[22px] w-[22px] shrink-0 items-center justify-center rounded-full border text-xs font-bold ${
                      completa
                        ? 'border-emerald-600 bg-emerald-600 text-white'
                        : atual
                          ? 'border-laranja-500 bg-laranja-500 text-azul-900'
                          : 'border-slate-200 bg-white text-slate-900'
                    }`}
                  >
                    {indice + 1}
                  </span>
                  <span className={atual ? 'font-bold' : undefined}>
                    {completa
                      ? etapa.titulos.join(' · ')
                      : `${etapa.nome}${
                          etapa.feitas
                            ? ` (${etapa.feitas} de ${etapa.total_cartas} cartas)`
                            : etapa.total_cartas > 1
                              ? ` (${etapa.total_cartas} cartas)`
                              : ''
                        }`}
                  </span>
                </li>
              )
            })}
          </ol>
        </div>
      </div>

      <div
        className={`mt-4 rounded-xl border px-4 py-3 text-[15px] ${TOM_AVISO[aviso.tom]}`}
        role="status"
      >
        <b className="block">{aviso.titulo}</b>
        {aviso.texto}
      </div>
      {controle.erro && <p className="mt-2 text-sm text-red-700">{controle.erro}</p>}

      <p className="mb-2.5 mt-4 font-bold text-slate-900">
        Escolha a carta do passo {passo} de {jogo.etapas.length}:
      </p>
      <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
        {jogo.cartas.map((carta) => (
          <button
            key={carta.id}
            type="button"
            disabled={controle.enviando || carta.situacao !== 'disponivel'}
            onClick={() => void jogarCarta(carta.id)}
            className={`min-h-[84px] rounded-xl border-2 px-3.5 py-3 text-left text-[15px] leading-snug text-slate-900 transition-colors disabled:cursor-default ${
              carta.situacao === 'usada'
                ? 'border-emerald-600 bg-emerald-50 opacity-[.55]'
                : carta.situacao === 'armadilha'
                  ? 'border-red-600 bg-red-50 opacity-[.55]'
                  : 'border-slate-200 bg-white hover:border-laranja-500'
            }`}
          >
            {carta.texto}
          </button>
        ))}
      </div>
    </div>
  )
}
