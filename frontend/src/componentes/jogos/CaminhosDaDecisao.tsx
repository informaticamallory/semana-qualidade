import { ArrowRight, Flag, Search } from 'lucide-react'
import { useState } from 'react'
import { Botao } from '@/componentes/ui'
import type { ControleDoJogo } from './controle'
import {
  ETIQUETA,
  LETRA,
  LICAO,
  NUMERO_GRANDE,
  OPCAO,
  OPCAO_APAGADA,
  OPCAO_LIVRE,
} from './estilo'

interface Medidor {
  codigo: string
  nome: string
  valor: number
}

interface VisivelCaminhos {
  titulo: string
  medidores: Medidor[]
  decisao: number
  fichas: number
  fichas_total: number
  etapa: 'decidindo' | 'fim'
  cena?: {
    texto: string
    contexto: string | null
    pergunta: string
    opcoes: { texto: string }[]
    pistas: { titulo: string; texto: string | null }[]
  }
  final?: { titulo: string; texto: string }
  pontos?: number
  caminho?: string[]
  licao?: string | null
}

interface Consequencia {
  opcao: number
  texto: string
  consequencia: string
  terminou: boolean
}

const LETRAS = 'ABCD'

const COMO_JOGAR = [
  ['1. Leia a situação', 'Ela pode acontecer na produção ou no escritório.'],
  ['2. Investigue', 'Use suas fichas para buscar pistas antes de decidir.'],
  ['3. Decida', 'Veja a consequência e siga o caminho até o final.'],
] as const

/**
 * A tela antes do "Começar", como no jogo original (07/12/2026): o título do
 * caso, os medidores, as três caixas (.how) e o card do caso (.case), que é o
 * próprio botão. Começar já conta como estação iniciada (partida única).
 */
export function InicioCaminhos({
  carregando,
  aoComecar,
}: {
  carregando: boolean
  aoComecar: () => void
}) {
  return (
    <div className="mt-5">
      <h2 className="font-titulo text-xl font-bold text-slate-900 sm:text-[26px]">
        O erro que ninguém viu
      </h2>
      <p className="mt-1.5 text-[15px] text-slate-600">
        Cada escolha muda os medidores de <b className="text-slate-900">Cliente</b>,{' '}
        <b className="text-slate-900">Prazo</b>, <b className="text-slate-900">Custo</b> e{' '}
        <b className="text-slate-900">Confiança</b>. Não existe atalho sem consequência.
      </p>
      <ol className="mt-4 grid gap-3 sm:grid-cols-3">
        {COMO_JOGAR.map(([titulo, texto]) => (
          <li key={titulo} className="rounded-xl bg-slate-50 px-4 py-3.5 text-sm text-slate-600">
            <b className="mb-0.5 block text-base text-slate-900">{titulo}</b>
            {texto}
          </li>
        ))}
      </ol>
      <button
        type="button"
        disabled={carregando}
        onClick={aoComecar}
        className="mt-4 block w-full max-w-[460px] rounded-2xl border-2 border-azul-900 bg-azul-900 px-5 py-[18px] text-left text-white transition-colors hover:border-amarelo-400 focus-visible:outline focus-visible:outline-[3px] focus-visible:outline-offset-2 focus-visible:outline-amarelo-400 disabled:cursor-wait disabled:opacity-80"
      >
        <b className="mb-1.5 block font-titulo text-[22px] leading-tight text-amarelo-400">
          {carregando ? 'Começando…' : 'Começar'}
        </b>
        <span className="text-sm text-slate-300">
          Você descobre um erro seu que já seguiu adiante. Contar ou deixar quieto?
        </span>
      </button>
      <p className="mt-4 flex items-start gap-2 text-sm text-slate-600">
        <Flag className="mt-0.5 h-4 w-4 shrink-0 text-laranja-500" aria-hidden />
        Vale só a primeira partida. Ao começar, a estação já conta para os brindes do dia; se a
        página fechar, você volta de onde parou.
      </p>
    </div>
  )
}

/** As faixas do jogo original: verde a partir de 65, amarelo a partir de 40. */
function corDoMedidor(valor: number): string {
  if (valor >= 65) return 'bg-emerald-400'
  if (valor >= 40) return 'bg-amarelo-400'
  return 'bg-red-400'
}

/**
 * Decidir · Caminhos da Decisão: até três decisões em árvore. A ordem das
 * alternativas vem sorteada do servidor; a tela manda a posição clicada.
 *
 * A pontuação de cada opção só aparece no fim; durante o jogo, a tela mostra
 * os medidores e a consequência de cada escolha, como no jogo original.
 */
export function CaminhosDaDecisao({ controle }: { controle: ControleDoJogo }) {
  const jogo = controle.jogo as unknown as VisivelCaminhos
  const [consequencia, setConsequencia] = useState<Consequencia | null>(null)
  const [efeito, setEfeito] = useState<Record<string, number>>({})
  // A cena mostrada fica parada na consequência até a pessoa continuar.
  const [cenaAnterior, setCenaAnterior] = useState<VisivelCaminhos['cena'] | null>(null)

  async function pista(indice: number) {
    const resposta = await controle.jogar({ tipo: 'pista', indice })
    if (resposta?.retorno) setEfeito((resposta.retorno.efeito as Record<string, number>) ?? {})
  }

  async function escolher(indice: number) {
    const anterior = jogo.cena ?? null
    const resposta = await controle.jogar({ tipo: 'escolher', opcao: indice })
    const retorno = resposta?.retorno
    if (!retorno) return
    setCenaAnterior(anterior)
    setEfeito((retorno.efeito as Record<string, number>) ?? {})
    setConsequencia({
      opcao: indice,
      texto: String(retorno.texto),
      consequencia: String(retorno.consequencia),
      terminou: Boolean(retorno.terminou),
    })
  }

  const medidores = (
    <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
      {jogo.medidores.map((medidor) => {
        const delta = efeito[medidor.codigo]
        return (
          <div key={medidor.codigo} className="rounded-xl bg-azul-900 px-3 py-2.5 text-white">
            <div className="flex items-baseline justify-between text-[13px] font-semibold text-slate-300">
              <span>{medidor.nome}</span>
              <b className="font-titulo text-lg text-white">{medidor.valor}</b>
            </div>
            <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-azul-600">
              <div
                className={`h-full rounded-full transition-all duration-500 ${corDoMedidor(medidor.valor)}`}
                style={{ width: `${medidor.valor}%` }}
              />
            </div>
            <p
              className={`mt-0.5 min-h-4 text-xs font-bold ${
                delta === undefined ? '' : delta > 0 ? 'text-emerald-300' : 'text-red-300'
              }`}
            >
              {delta === undefined ? '' : `${delta > 0 ? '+' : ''}${delta}`}
            </p>
          </div>
        )
      })}
    </div>
  )

  if (jogo.etapa === 'fim' && !consequencia) {
    return (
      <div>
        <span className={ETIQUETA}>Final · {jogo.titulo}</span>
        <h2 className="mt-2 text-2xl font-bold text-slate-900">{jogo.final?.titulo}</h2>
        <p className="mt-1 text-[15px] text-slate-600">{jogo.final?.texto}</p>
        <p className={`mt-3 ${NUMERO_GRANDE}`}>
          {jogo.pontos}
          <span className="text-xl text-slate-600"> / 100 pontos</span>
        </p>
        <div className="mt-4">{medidores}</div>
        <p className="mt-4 font-bold text-slate-900">Seu caminho:</p>
        <ol className="mt-2 grid gap-1.5 text-[15px] text-slate-900">
          {(jogo.caminho ?? []).map((passo) => (
            <li key={passo} className="rounded-[10px] bg-slate-50 px-3 py-2">
              {passo}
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

  const cena = consequencia ? cenaAnterior : jogo.cena
  if (!cena) return null

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className={ETIQUETA}>{jogo.titulo}</span>
        <span className={ETIQUETA}>
          Decisão {consequencia ? jogo.decisao - (consequencia.terminou ? 0 : 1) : jogo.decisao}
        </span>
      </div>
      <div className="mt-3.5">{medidores}</div>

      <h2 className="mt-5 text-xl font-bold leading-snug text-slate-900 sm:text-2xl">{cena.texto}</h2>
      {cena.contexto && <p className="mt-1.5 text-[15px] text-slate-600">{cena.contexto}</p>}

      {cena.pistas.length > 0 && !consequencia && (
        <div className="mt-4 rounded-xl border-2 border-dashed border-slate-200 px-4 py-3.5">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-[15px] font-bold text-slate-900">Investigar antes de decidir</h3>
            <span className="flex gap-1.5" aria-label={`${jogo.fichas} ficha(s) restante(s)`}>
              {Array.from({ length: jogo.fichas_total }, (_, indice) => (
                <i
                  key={indice}
                  className={`h-3.5 w-3.5 rounded-full ${indice < jogo.fichas ? 'bg-laranja-500' : 'bg-slate-200'}`}
                />
              ))}
            </span>
          </div>
          <p className="mb-2.5 mt-1 text-sm text-slate-600">
            Você tem {jogo.fichas} ficha{jogo.fichas === 1 ? '' : 's'}. Cada pista consome tempo (−3
            no medidor de Prazo), mas não tira pontos.
          </p>
          <div className="flex flex-wrap gap-2">
            {cena.pistas.map((item, indice) => (
              <button
                key={item.titulo}
                type="button"
                disabled={controle.enviando || item.texto !== null || jogo.fichas < 1}
                onClick={() => void pista(indice)}
                className="inline-flex min-h-11 items-center gap-1.5 rounded-[10px] border-2 border-laranja-500 px-3.5 text-sm font-semibold text-slate-900 transition-colors hover:bg-laranja-50 disabled:cursor-default disabled:opacity-[.45]"
              >
                <Search className="h-3.5 w-3.5" aria-hidden />
                {item.titulo}
              </button>
            ))}
          </div>
          {cena.pistas.some((item) => item.texto) && (
            <ul className="mt-3 grid gap-2 text-[15px] text-slate-900">
              {cena.pistas
                .filter((item) => item.texto)
                .map((item) => (
                  <li key={item.titulo} className="rounded-[10px] bg-slate-50 px-3 py-2.5">
                    <b className="text-laranja-700">{item.titulo}:</b> {item.texto}
                  </li>
                ))}
            </ul>
          )}
        </div>
      )}

      <p className="mb-2.5 mt-5 font-bold text-slate-900">{cena.pergunta}</p>
      <div className="grid gap-2.5">
        {cena.opcoes.map((opcao, indice) => {
          const escolhida = consequencia?.opcao === indice
          return (
            <button
              key={opcao.texto}
              type="button"
              disabled={controle.enviando || consequencia !== null}
              onClick={() => void escolher(indice)}
              className={`${OPCAO} ${
                escolhida
                  ? 'border-amarelo-400 bg-slate-50'
                  : consequencia
                    ? OPCAO_APAGADA
                    : OPCAO_LIVRE
              }`}
            >
              <span className={LETRA}>{LETRAS[indice]}</span>
              <span className="pt-0.5">{opcao.texto}</span>
            </button>
          )
        })}
      </div>

      {consequencia && (
        <div className="mt-4 space-y-4">
          <div className="rounded-xl bg-slate-50 px-[18px] py-4">
            <h3 className="text-[17px] font-bold text-slate-900">Consequência</h3>
            <p className="mt-1.5 text-[15px] text-slate-900">{consequencia.consequencia}</p>
          </div>
          <Botao
            variante="secundario"
            autoFocus
            onClick={() => {
              setConsequencia(null)
              setCenaAnterior(null)
              setEfeito({})
            }}
            iconeDireita={<ArrowRight className="h-4 w-4" aria-hidden />}
          >
            {consequencia.terminou ? 'Ver o final' : 'Continuar'}
          </Botao>
        </div>
      )}
      {controle.erro && <p className="mt-2 text-sm text-red-700">{controle.erro}</p>}
    </div>
  )
}
