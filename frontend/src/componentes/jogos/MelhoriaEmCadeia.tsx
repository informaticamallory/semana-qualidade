import { ArrowDown, Play } from 'lucide-react'
import { Fragment, useState, type ReactNode } from 'react'
import { Botao } from '@/componentes/ui'
import { formatarDuracao, formatarPontos } from '@/lib/formato'
import { TOM_AVISO, type Aviso, type ControleDoJogo } from './controle'
import {
  ETIQUETA,
  LETRA,
  LICAO,
  NUMERO_GRANDE,
  OPCAO,
  OPCAO_CERTA,
  OPCAO_ERRADA,
  OPCAO_LIVRE,
  PLACAR,
} from './estilo'

interface VisivelCadeia {
  problema: string
  niveis_total: number
  nivel: number
  causas: string[]
  pontos: number
  etapa: 'porques' | 'melhoria' | 'fim'
  pergunta?: string
  opcoes?: { texto: string; descartada?: boolean }[]
  melhoria?: {
    pergunta: string
    opcoes: { texto: string; tipo: 'no' | 'part' | 'ok' }[]
    escolhida: number
    explicacao: string
  }
  classificacao?: { titulo: string; texto: string }
  licao?: string | null
}

const LETRAS = 'ABC'

/** A seta entre dois degraus da escada, como no original. */
function Seta() {
  return (
    <li aria-hidden className="flex h-6 items-center pl-4 text-slate-600">
      <ArrowDown className="h-5 w-5" />
    </li>
  )
}

function Degrau({
  rotulo,
  tom,
  children,
}: {
  rotulo?: string
  tom: 'problema' | 'porque' | 'proximo' | 'causa'
  children: ReactNode
}) {
  const estilo = {
    problema: 'bg-azul-900 text-white',
    porque: 'border-2 border-emerald-600 bg-emerald-50 text-slate-900',
    proximo: 'border-2 border-dashed border-slate-200 font-semibold text-slate-600',
    causa: 'bg-amarelo-400 text-azul-900',
  }[tom]
  const corRotulo = {
    problema: 'opacity-80',
    porque: 'text-emerald-700',
    proximo: '',
    causa: 'text-azul-900',
  }[tom]
  return (
    <li className={`rounded-xl px-3.5 py-2.5 text-[15px] leading-snug ${estilo}`}>
      {rotulo && <small className={`mb-0.5 block text-xs font-bold ${corRotulo}`}>{rotulo}</small>}
      {children}
    </li>
  )
}

/**
 * Melhorar · Melhoria em Cadeia, parte 1: "Por quê, por quê?".
 *
 * Duas versões, pelo conteúdo da estação: o banco de casos (especificação de
 * 08/12/2026) e a simples, das campanhas antigas.
 */
export function MelhoriaEmCadeia({ controle }: { controle: ControleDoJogo }) {
  if ((controle.jogo as { versao?: string }).versao === 'banco') {
    return <CadeiaBanco controle={controle} />
  }
  return <CadeiaSimples controle={controle} />
}

/**
 * Versão simples: a causa errada fica desabilitada e a pessoa tenta de novo;
 * o nível só vale pontos se acertar de primeira — quem confere é o servidor.
 */
function CadeiaSimples({ controle }: { controle: ControleDoJogo }) {
  const jogo = controle.jogo as unknown as VisivelCadeia
  const [aviso, setAviso] = useState<Aviso | null>(null)

  async function escolher(indice: number) {
    const tipo = jogo.etapa === 'melhoria' ? 'melhoria' : 'causa'
    const resposta = await controle.jogar({ tipo, opcao: indice })
    const retorno = resposta?.retorno
    if (!retorno) return
    if (retorno.resultado === 'certa') {
      const pontos = Number(retorno.pontos ?? 0)
      setAviso({
        tom: 'ok',
        titulo: pontos ? `Isso! +${pontos} pontos` : 'Agora sim!',
        texto: pontos
          ? 'Você chegou mais perto da causa.'
          : 'Sem pontos desta vez, porque não foi na primeira tentativa.',
      })
    } else if (retorno.resultado === 'errada') {
      setAviso({
        tom: 'erro',
        titulo: 'Esse porquê não leva à causa.',
        texto: `${retorno.feedback ?? ''} Tente outra opção.`,
      })
    } else {
      setAviso(null)
    }
  }

  const escada = (final: boolean) => (
    <ol>
      <Degrau rotulo="Problema" tom="problema">
        {jogo.problema}
      </Degrau>
      {jogo.causas.map((causa, indice) => {
        const raiz = final && indice === jogo.causas.length - 1
        return (
          <Fragment key={causa}>
            <Seta />
            <Degrau rotulo={raiz ? 'Causa' : `Por quê ${indice + 1}`} tom={raiz ? 'causa' : 'porque'}>
              {causa}
            </Degrau>
          </Fragment>
        )
      })}
      {!final && (
        <>
          <Seta />
          <Degrau tom="proximo">
            {jogo.nivel < jogo.niveis_total ? `Por quê ${jogo.nivel + 1}?` : 'Melhoria'}
          </Degrau>
        </>
      )}
    </ol>
  )

  if (jogo.etapa === 'fim' && jogo.melhoria) {
    const { melhoria } = jogo
    return (
      <div>
        <span className={ETIQUETA}>Resultado · Por quê, por quê?</span>
        <h2 className="mt-2 text-2xl font-bold text-slate-900">{jogo.classificacao?.titulo}</h2>
        <p className="mt-1 text-[15px] text-slate-600">{jogo.classificacao?.texto}</p>
        <p className={`mt-3 ${NUMERO_GRANDE}`}>
          {jogo.pontos}
          <span className="text-xl text-slate-600"> / 100 pontos</span>
        </p>
        <div className="mt-5 grid items-start gap-5 md:grid-cols-[minmax(0,.9fr)_minmax(0,1.1fr)]">
          {escada(true)}
          <div>
            <p className="mb-3 font-titulo text-xl font-bold text-slate-900">{melhoria.pergunta}</p>
            <ul className="grid gap-2.5">
              {melhoria.opcoes.map((opcao, indice) => (
                <li
                  key={opcao.texto}
                  className={`rounded-xl border-2 px-4 py-3.5 text-base leading-snug text-slate-900 ${
                    opcao.tipo === 'ok'
                      ? OPCAO_CERTA
                      : indice === melhoria.escolhida
                        ? opcao.tipo === 'part'
                          ? 'border-amarelo-400 bg-amarelo-50'
                          : OPCAO_ERRADA
                        : 'border-transparent bg-slate-50'
                  }`}
                >
                  {opcao.texto}
                </li>
              ))}
            </ul>
            <p className="mt-3 text-[15px] text-slate-900">{melhoria.explicacao}</p>
          </div>
        </div>
        {jogo.licao && (
          <p className={`mt-4 ${LICAO}`}>
            <b className="text-amarelo-400">Para levar para a rotina:</b> {jogo.licao}
          </p>
        )}
      </div>
    )
  }

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-2.5">
        <span className={ETIQUETA}>
          {jogo.etapa === 'melhoria'
            ? 'Parte 1 · Melhoria'
            : `Parte 1 · Por quê ${jogo.nivel + 1} de ${jogo.niveis_total}`}
        </span>
        <span className={PLACAR}>
          <b className="text-amarelo-400">{jogo.pontos}</b> pts
        </span>
      </div>
      <div className="mt-4 grid items-start gap-5 md:grid-cols-[minmax(0,.9fr)_minmax(0,1.1fr)]">
        {escada(jogo.etapa === 'melhoria')}
        <div>
          <p className="mb-3 font-titulo text-xl font-bold text-slate-900">{jogo.pergunta}</p>
          <div className="grid gap-2.5">
            {(jogo.opcoes ?? []).map((opcao, indice) => (
              <button
                key={opcao.texto}
                type="button"
                disabled={controle.enviando || opcao.descartada}
                onClick={() => void escolher(indice)}
                className={`${OPCAO} ${opcao.descartada ? OPCAO_ERRADA : OPCAO_LIVRE}`}
              >
                <span className={LETRA}>{LETRAS[indice]}</span>
                <span className="pt-0.5">{opcao.texto}</span>
              </button>
            ))}
          </div>
          {aviso && (
            <div
              className={`mt-3.5 rounded-xl border px-4 py-3 text-[15px] ${TOM_AVISO[aviso.tom]}`}
              role="status"
            >
              <b className="block">{aviso.titulo}</b>
              {aviso.texto}
            </div>
          )}
          {controle.erro && <p className="mt-2 text-sm text-red-700">{controle.erro}</p>}
        </div>
      </div>
    </div>
  )
}

// --------------------------------------------------------------------------
// Banco de casos (especificação de 08/12/2026)
// --------------------------------------------------------------------------
interface VisivelBanco {
  versao: 'banco'
  casos_total: number
  caso_numero: number
  caso: { nome: string; problema: string; pistas: string[] }
  passos_por_caso: number[]
  passos_total: number
  passo: number
  achados: string[]
  decisoes: number
  decisoes_total: number
  pontos: string
  etapa: 'porques' | 'melhoria' | 'caso_concluido' | 'fim'
  pergunta?: string
  opcoes?: { texto: string; descartada: boolean }[]
  proximo?: string
  acertos_de_primeira?: number
  classificacao?: { titulo: string; texto: string }
  licao?: string | null
}

const LETRAS_BANCO = 'ABCD'

/** Os pontos como no original: 12,5 com vírgula. */
function pontosDoJogo(valor: string | number): string {
  return formatarPontos(valor)
}

/**
 * A partida do banco: o problema, as pistas e a escada de porquês à
 * esquerda; a pergunta e as 4 opções à direita, como no original. A ordem
 * das opções, o acerto e os pontos vêm do servidor.
 */
function CadeiaBanco({ controle }: { controle: ControleDoJogo }) {
  const jogo = controle.jogo as unknown as VisivelBanco
  const [aviso, setAviso] = useState<Aviso | null>(null)

  async function escolher(posicao: number) {
    const resposta = await controle.jogar({ tipo: 'escolher', opcao: posicao })
    const retorno = resposta?.retorno
    if (!retorno) return
    const melhoria = retorno.melhoria === true
    if (retorno.resultado === 'certa') {
      const ganhou = Number(retorno.pontos ?? 0) > 0
      setAviso({
        tom: 'ok',
        titulo: ganhou ? `Isso! +${pontosDoJogo(String(retorno.pontos))} pontos` : 'Agora sim!',
        texto: ganhou
          ? melhoria
            ? 'Essa melhoria acaba com a causa.'
            : 'Você desceu mais um nível.'
          : 'Sem pontos nesta decisão, porque não foi no primeiro clique.',
      })
    } else if (retorno.resultado === 'errada') {
      setAviso({
        tom: 'erro',
        titulo: melhoria ? 'Essa melhoria não resolve a causa.' : 'Esse porquê não leva à causa.',
        texto: `${String(retorno.explicacao ?? '')} Tente outra opção.`,
      })
    }
  }

  async function proximoCaso() {
    const resposta = await controle.jogar({ tipo: 'proximo' })
    if (resposta) setAviso(null)
  }

  if (jogo.etapa === 'fim') {
    return (
      <div>
        <span className={ETIQUETA}>Resultado · Melhoria em Cadeia</span>
        <h2 className="mt-2 text-2xl font-bold text-slate-900">{jogo.classificacao?.titulo}</h2>
        <p className="mt-1 text-[15px] text-slate-600">{jogo.classificacao?.texto}</p>
        <p className={`mt-3 ${NUMERO_GRANDE}`}>
          {pontosDoJogo(jogo.pontos)}
          <span className="text-xl text-slate-600"> / 100 pontos</span>
        </p>
        <p className="mt-2 text-[15px] text-slate-600">
          {jogo.acertos_de_primeira} de {jogo.decisoes_total} decisões certas no primeiro clique.
        </p>
        {jogo.licao && (
          <p className={`mt-4 ${LICAO}`}>
            <b className="text-amarelo-400">Para levar para a rotina:</b> {jogo.licao}
          </p>
        )}
      </div>
    )
  }

  const casoConcluido = jogo.etapa === 'caso_concluido'
  const indiceCaso = jogo.caso_numero - 1

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-2.5">
        <span className={ETIQUETA}>
          {jogo.caso.nome} ·{' '}
          {casoConcluido
            ? 'Concluído'
            : jogo.etapa === 'melhoria'
              ? 'Melhoria'
              : `Por quê ${jogo.passo + 1} de ${jogo.passos_total - 1}`}
        </span>
        <span className={PLACAR}>
          <b className="text-amarelo-400">{pontosDoJogo(jogo.pontos)}</b> pts
        </span>
      </div>

      {/* A barra das decisões dos dois casos (.casebar). */}
      <div className="mt-3 flex gap-1.5" aria-hidden>
        {jogo.passos_por_caso.map((total, caso) =>
          Array.from({ length: total }, (_, passo) => (
            <span
              key={`${caso}-${passo}`}
              className={`h-1.5 flex-1 rounded-full ${
                caso < indiceCaso || (caso === indiceCaso && passo < jogo.passo)
                  ? 'bg-laranja-500'
                  : 'bg-slate-200'
              }`}
            />
          )),
        )}
      </div>
      <p className="sr-only">
        Decisão {Math.min(jogo.decisoes + 1, jogo.decisoes_total)} de {jogo.decisoes_total}
      </p>

      <div className="mt-4 grid items-start gap-5 md:grid-cols-[minmax(0,.9fr)_minmax(0,1.1fr)]">
        <div>
          <ol>
            <Degrau rotulo="Problema" tom="problema">
              {jogo.caso.problema}
            </Degrau>
          </ol>
          <div className="mt-3 rounded-xl border-2 border-amarelo-400 bg-amarelo-50 px-3.5 py-3">
            <b className="mb-1 block text-[13px] text-slate-900">🔎 Pistas do caso</b>
            <ul className="list-disc space-y-0.5 pl-[18px] text-sm leading-snug text-slate-800">
              {jogo.caso.pistas.map((pista) => (
                <li key={pista}>{pista}</li>
              ))}
            </ul>
          </div>
          <ol className="mt-3">
            {jogo.achados.map((achado, indice) => (
              <Fragment key={achado}>
                {indice > 0 && <Seta />}
                <Degrau
                  rotulo={indice < jogo.passos_total - 1 ? `Por quê ${indice + 1}` : 'Melhoria'}
                  tom="porque"
                >
                  {achado}
                </Degrau>
              </Fragment>
            ))}
            {!casoConcluido && (
              <>
                {jogo.achados.length > 0 && <Seta />}
                <Degrau tom="proximo">
                  {jogo.etapa === 'melhoria' ? 'Melhoria' : `Por quê ${jogo.passo + 1}?`}
                </Degrau>
              </>
            )}
          </ol>
        </div>

        <div>
          {casoConcluido ? (
            <>
              <p className="mb-3 font-titulo text-xl font-bold text-slate-900">
                Caso {jogo.caso_numero} concluído!
              </p>
              {aviso && (
                <div
                  className={`mb-3.5 rounded-xl border px-4 py-3 text-[15px] ${TOM_AVISO[aviso.tom]}`}
                  role="status"
                >
                  <b className="block">{aviso.titulo}</b>
                  {aviso.texto}
                </div>
              )}
              <Botao
                variante="secundario"
                carregando={controle.enviando}
                onClick={() => void proximoCaso()}
              >
                Ir para o {jogo.proximo}
              </Botao>
            </>
          ) : (
            <>
              <p className="mb-3 font-titulo text-xl font-bold text-slate-900">{jogo.pergunta}</p>
              <div className="grid gap-2.5">
                {(jogo.opcoes ?? []).map((opcao, indice) => (
                  <button
                    key={opcao.texto}
                    type="button"
                    disabled={controle.enviando || opcao.descartada}
                    onClick={() => void escolher(indice)}
                    className={`${OPCAO} ${opcao.descartada ? OPCAO_ERRADA : OPCAO_LIVRE}`}
                  >
                    <span className={LETRA}>{LETRAS_BANCO[indice]}</span>
                    <span className="pt-0.5">{opcao.texto}</span>
                  </button>
                ))}
              </div>
              {aviso && (
                <div
                  className={`mt-3.5 rounded-xl border px-4 py-3 text-[15px] ${TOM_AVISO[aviso.tom]}`}
                  role="status"
                >
                  <b className="block">{aviso.titulo}</b>
                  {aviso.texto}
                </div>
              )}
            </>
          )}
          {controle.erro && <p className="mt-2 text-sm text-red-700">{controle.erro}</p>}
        </div>
      </div>
    </div>
  )
}

const COMO_JOGAR_CADEIA = [
  [
    'Leia as pistas',
    'Cada caso traz fatos sobre o problema. Use as pistas para escolher: algumas opções parecem certas, mas não combinam com os fatos.',
  ],
  ['Desça os porquês', 'Em cada caso, três perguntas “por quê?” levam até a causa.'],
  [
    'Escolha a melhoria',
    'No fim de cada caso, escolha a melhoria que acaba com a causa, e não só com o sintoma.',
  ],
  [
    'Vale o primeiro clique',
    'São 8 decisões, de 12,5 pontos cada. Errou? Tente de novo, mas aquela decisão não pontua.',
  ],
] as const

/**
 * A tela de início do original (intro): a frase do desafio, os quatro
 * cartões numerados, a regra da tentativa única e o "Começar". O tempo da
 * estação, quando houver, só corre depois do clique.
 */
export function InicioCadeia({
  carregando,
  desabilitado,
  tempoSegundos,
  aoComecar,
}: {
  carregando: boolean
  desabilitado: boolean
  tempoSegundos: number | null
  aoComecar: () => void
}) {
  return (
    <div className="mt-4 rounded-2xl bg-azul-900 p-4 text-white sm:p-6">
      <h2 className="font-titulo text-xl font-bold leading-snug sm:text-[26px]">
        Você vai receber dois problemas que se repetem, um da fábrica e um do escritório.
        Pergunte “por quê?” até achar a causa e escolha a melhoria que resolve de verdade.
      </h2>
      <ol className="mt-4 grid gap-2.5 sm:grid-cols-2 sm:gap-3">
        {COMO_JOGAR_CADEIA.map(([titulo, texto], indice) => (
          <li
            key={titulo}
            className="flex gap-3 rounded-xl bg-white/10 px-4 py-3 text-sm leading-snug text-slate-300 sm:block sm:py-3.5"
          >
            <span
              className="w-5 shrink-0 font-titulo text-[26px] font-bold leading-none text-laranja-400 sm:mb-1.5 sm:block sm:w-auto"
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
      <p className="mt-4 text-[15px] text-slate-300">
        Uma tentativa só.
        {tempoSegundos !== null
          ? ` Você tem ${formatarDuracao(tempoSegundos)}, e o tempo começa quando você clica em Começar.`
          : ''}
      </p>
      <div className="mt-4">
        <Botao
          variante="secundario"
          carregando={carregando}
          disabled={desabilitado}
          onClick={aoComecar}
          iconeEsquerda={<Play className="h-4 w-4" aria-hidden />}
        >
          Começar
        </Botao>
      </div>
    </div>
  )
}
