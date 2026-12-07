import { Flag, ZoomIn, ZoomOut } from 'lucide-react'
import { useEffect, useRef, useState, type MouseEvent } from 'react'
import escritorio from '@/assets/cenas/escritorio.html?raw'
import fabrica from '@/assets/cenas/fabrica.html?raw'
import { Botao } from '@/componentes/ui'
import { formatarPontos } from '@/lib/formato'
import { TOM_AVISO, type Aviso, type ControleDoJogo } from './controle'
import { ETIQUETA, NUMERO_GRANDE } from './estilo'

/** Cenas do pacote SDQ26: só o desenho; as áreas dos erros ficam no servidor. */
const CENAS: Record<string, string> = { fabrica, escritorio }

// O placar do original (.hud): três caixas marinho, número em Space Grotesk.
const CAIXA_HUD = 'rounded-xl bg-azul-900 px-3 py-2.5 text-white sm:px-3.5'
const ROTULO_HUD = 'text-xs font-semibold leading-tight text-slate-300'
const VALOR_HUD = 'font-titulo text-xl font-bold tabular-nums sm:text-[26px]'

/** Etiqueta do nível de cada erro no resultado (o peso vem do servidor). */
const NIVEL_COR: Record<string, string> = {
  Fácil: 'bg-emerald-100 text-emerald-800',
  Médio: 'bg-amber-100 text-amber-800',
  Difícil: 'bg-red-100 text-red-800',
}

interface ErroRevelado {
  indice: number
  titulo: string
  explicacao: string
  retangulo: [number, number, number, number]
  nivel?: string
  encontrado?: boolean
}

interface VisivelCena {
  largura: number
  altura: number
  cliques: number
  /** ``bloqueada``: já jogada numa partida que o Superadmin recomeçou. */
  cenas: { codigo: string; nome: string; descricao: string | null; bloqueada?: boolean }[]
  cena: string | null
  etapa: 'escolher_cena' | 'jogando' | 'fim'
  total_erros?: number
  achados?: ErroRevelado[]
  erros_x?: [number, number][]
  cliques_restantes?: number
  cliques_errados?: number
  desconto_por_clique?: number
  desconto?: number
  pontos?: string
  todos_erros?: ErroRevelado[]
  classificacao?: { titulo: string; texto: string }
}

/**
 * Perceber · Olhar de Qualidade: encontre os 7 erros com 8 cliques.
 *
 * A tela converte o clique para as coordenadas da cena (760 × 520) e manda
 * ao servidor; é ele quem diz se ali havia um erro.
 */
export function OlharDeQualidade({ controle }: { controle: ControleDoJogo }) {
  const jogo = controle.jogo as unknown as VisivelCena
  const [aviso, setAviso] = useState<Aviso>({
    tom: 'neutro',
    titulo: 'Boa busca!',
    texto: 'Clique sobre o que você acha que está errado.',
  })
  const [ampliada, setAmpliada] = useState(false)
  const descontoPorClique = jogo.desconto_por_clique ?? 2

  if (jogo.etapa === 'escolher_cena') {
    return (
      <div>
        <h2 className="text-xl font-bold text-azul-900">Escolha seu desafio</h2>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          {[
            ['7 situações', 'que comprometem a Qualidade em cada cena.'],
            [
              `${jogo.cliques} cliques`,
              `Clicar onde não há erro gasta uma tentativa e tira ${descontoPorClique} pontos.`,
            ],
            [
              'Erros com pesos',
              'Os erros mais difíceis de perceber valem mais. Os 7 juntos, sem clique errado, valem 100.',
            ],
            ['Sem tempo', 'Observe com calma antes de clicar.'],
          ].map(([titulo, texto]) => (
            <div key={titulo} className="rounded-xl bg-slate-50 px-4 py-3 text-sm text-slate-600">
              <b className="block text-base text-slate-900">{titulo}</b>
              {texto}
            </div>
          ))}
        </div>
        <div className="mt-5 grid gap-3 sm:grid-cols-2">
          {jogo.cenas.map((cena) =>
            cena.bloqueada ? (
              // Partida recomeçada: a cena já jogada não volta (o servidor
              // também recusa).
              <div
                key={cena.codigo}
                aria-disabled="true"
                className="rounded-[14px] border-2 border-dashed border-slate-300 bg-slate-100 px-5 py-[18px] text-left"
              >
                <b className="mb-1 block font-titulo text-2xl text-slate-400">{cena.nome}</b>
                <span className="text-sm text-slate-500">
                  Você já jogou esta cena. Nesta nova partida, jogue a outra.
                </span>
              </div>
            ) : (
              <button
                key={cena.codigo}
                type="button"
                disabled={controle.enviando}
                onClick={() => controle.jogar({ tipo: 'escolher_cena', cena: cena.codigo })}
                className="rounded-[14px] border-2 border-azul-900 bg-azul-900 px-5 py-[18px] text-left text-white transition-colors hover:border-amarelo-400 disabled:opacity-60"
              >
                <b className="mb-1 block font-titulo text-2xl text-amarelo-400">{cena.nome}</b>
                <span className="text-sm text-slate-300">{cena.descricao}</span>
              </button>
            ),
          )}
        </div>
      </div>
    )
  }

  const total = jogo.total_erros ?? 7
  const achados = jogo.achados ?? []
  const errados = jogo.cliques_errados ?? jogo.erros_x?.length ?? 0

  if (jogo.etapa === 'fim') {
    const erros = jogo.todos_erros ?? []
    return (
      <div>
        <span className={ETIQUETA}>
          Resultado · {jogo.cenas.find((cena) => cena.codigo === jogo.cena)?.nome}
        </span>
        <h2 className="mt-2 text-2xl font-bold text-slate-900">{jogo.classificacao?.titulo}</h2>
        <p className="mt-1 text-[15px] text-slate-600">{jogo.classificacao?.texto}</p>
        <p className={`mt-3 ${NUMERO_GRANDE}`}>
          {formatarPontos(jogo.pontos)}
          <span className="text-xl text-slate-600"> / 100 pontos</span>
        </p>
        <p className="mt-1.5 text-sm text-slate-600">
          {achados.length} de {total} situações encontradas
          {errados > 0 &&
            ` · ${errados} ${errados === 1 ? 'clique errado' : 'cliques errados'} (−${formatarPontos(
              jogo.desconto ?? errados * descontoPorClique,
            )} pontos)`}
          .
        </p>
        <div className="mt-4">
          <Palco jogo={jogo} erros={erros} />
        </div>
        <div className="mt-3 flex flex-wrap gap-4 text-xs text-slate-600">
          <span className="inline-flex items-center gap-1.5">
            <i className="h-3 w-3 rounded-full bg-emerald-600" /> Você encontrou
          </span>
          <span className="inline-flex items-center gap-1.5">
            <i className="h-3 w-3 rounded-full bg-laranja-500" /> Passou despercebido
          </span>
        </div>
        <ol className="mt-3.5 grid gap-2">
          {erros.map((erro) => (
            <li
              key={erro.indice}
              className="flex gap-3 rounded-[10px] bg-slate-50 px-3 py-2.5 text-[15px]"
            >
              <span
                className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-[13px] font-bold ${
                  erro.encontrado ? 'bg-emerald-600 text-white' : 'bg-laranja-500 text-azul-900'
                }`}
              >
                {erro.indice + 1}
              </span>
              <span>
                <b className="block text-slate-900">
                  {erro.titulo}
                  {erro.nivel && (
                    <span
                      className={`ml-2 inline-block rounded-full px-2 py-0.5 align-middle text-[11px] font-bold uppercase tracking-wide ${
                        NIVEL_COR[erro.nivel] ?? 'bg-slate-200 text-slate-700'
                      }`}
                    >
                      {erro.nivel}
                    </span>
                  )}
                </b>
                <span className="text-slate-600">{erro.explicacao}</span>
              </span>
            </li>
          ))}
        </ol>
      </div>
    )
  }

  async function clicar(x: number, y: number) {
    const resposta = await controle.jogar({ tipo: 'clique', x, y })
    const retorno = resposta?.retorno
    if (!retorno) return
    if (retorno.resultado === 'encontrou') {
      const erro = retorno.erro as ErroRevelado
      setAviso({ tom: 'ok', titulo: `Encontrou! ${erro.titulo}`, texto: erro.explicacao })
    } else if (retorno.resultado === 'ja_encontrado') {
      setAviso({ tom: 'neutro', titulo: 'Esse você já encontrou.', texto: 'Procure outro ponto da cena.' })
    } else {
      setAviso({
        tom: 'erro',
        titulo: 'Aqui não tem erro.',
        texto: `Você perdeu uma tentativa e ${descontoPorClique} pontos.`,
      })
    }
  }

  const restantes = jogo.cliques_restantes ?? 0

  return (
    <div>
      <div className="grid grid-cols-3 gap-2.5">
        <div className={CAIXA_HUD}>
          <p className={ROTULO_HUD}>Erros encontrados</p>
          <p className={VALOR_HUD}>
            {achados.length} de {total}
          </p>
        </div>
        <div className={CAIXA_HUD}>
          <p className={ROTULO_HUD}>Cliques restantes</p>
          <p className={`${VALOR_HUD} text-amarelo-400`}>{restantes}</p>
          <div className="mt-1 flex flex-wrap gap-1" aria-hidden>
            {Array.from({ length: jogo.cliques }, (_, indice) => (
              <i
                key={indice}
                className={`h-2.5 w-2.5 rounded-full ${indice < restantes ? 'bg-amarelo-400' : 'bg-azul-600'}`}
              />
            ))}
          </div>
        </div>
        <div className={CAIXA_HUD}>
          <p className={ROTULO_HUD}>Pontos</p>
          <p className={VALOR_HUD}>{formatarPontos(jogo.pontos)}</p>
        </div>
      </div>

      <div className="mt-3 flex justify-end">
        <button
          type="button"
          onClick={() => setAmpliada((atual) => !atual)}
          className="inline-flex min-h-10 items-center gap-1.5 rounded-lg px-3 text-sm font-semibold text-azul-900 hover:bg-azul-50"
        >
          {ampliada ? (
            <ZoomOut className="h-4 w-4" aria-hidden />
          ) : (
            <ZoomIn className="h-4 w-4" aria-hidden />
          )}
          {ampliada ? 'Ver a cena inteira' : 'Ampliar a cena'}
        </button>
      </div>

      <Palco
        jogo={jogo}
        erros={achados.map((erro) => ({ ...erro, encontrado: true }))}
        errosX={jogo.erros_x ?? []}
        ampliada={ampliada}
        aoClicar={controle.enviando ? undefined : clicar}
      />

      <div className={`mt-3 rounded-xl border px-4 py-3 text-sm ${TOM_AVISO[aviso.tom]}`} role="status">
        <b className="block">{aviso.titulo}</b>
        {aviso.texto}
      </div>
      {controle.erro && <p className="mt-2 text-sm text-red-700">{controle.erro}</p>}

      <div className="mt-4">
        <Botao
          variante="contorno"
          disabled={controle.enviando}
          iconeEsquerda={<Flag className="h-4 w-4" aria-hidden />}
          onClick={() => {
            if (window.confirm('Finalizar agora? Os erros que faltam não somam pontos.')) {
              void controle.jogar({ tipo: 'finalizar' })
            }
          }}
        >
          Finalizar
        </Botao>
      </div>
    </div>
  )
}

// --------------------------------------------------------------------------
// Palco: a cena em escala, os anéis dos erros e os X dos cliques perdidos
// --------------------------------------------------------------------------
function Palco({
  jogo,
  erros,
  errosX = [],
  ampliada = false,
  aoClicar,
}: {
  jogo: VisivelCena
  erros: ErroRevelado[]
  errosX?: [number, number][]
  ampliada?: boolean
  aoClicar?: (x: number, y: number) => void
}) {
  const moldura = useRef<HTMLDivElement>(null)
  const [disponivel, setDisponivel] = useState(0)

  useEffect(() => {
    const elemento = moldura.current
    if (!elemento) return
    const observador = new ResizeObserver(() => setDisponivel(elemento.clientWidth))
    observador.observe(elemento)
    setDisponivel(elemento.clientWidth)
    return () => observador.disconnect()
  }, [])

  // Ampliada: a cena fica maior que a tela e rola para o lado.
  const largura = Math.max(disponivel, 1) * (ampliada ? 1.8 : 1)
  const escala = largura / jogo.largura

  function clique(evento: MouseEvent<HTMLDivElement>) {
    if (!aoClicar) return
    const caixa = evento.currentTarget.getBoundingClientRect()
    const x = (evento.clientX - caixa.left) / escala
    const y = (evento.clientY - caixa.top) / escala
    aoClicar(Math.round(x * 10) / 10, Math.round(y * 10) / 10)
  }

  return (
    <div ref={moldura} className="w-full overflow-x-auto rounded-xl border-2 border-slate-200">
      <div
        className={`relative ${aoClicar ? 'cursor-crosshair' : ''}`}
        style={{ width: largura, height: jogo.altura * escala }}
        onClick={clique}
        role={aoClicar ? 'button' : undefined}
        aria-label={aoClicar ? 'Cena: clique sobre os erros' : undefined}
      >
        <div
          className="pointer-events-none absolute left-0 top-0 origin-top-left"
          style={{ width: jogo.largura, height: jogo.altura, transform: `scale(${escala})` }}
          // Desenho fixo do pacote da campanha (nenhum dado de usuário).
          dangerouslySetInnerHTML={{ __html: CENAS[jogo.cena ?? ''] ?? '' }}
        />
        {erros.map((erro) => {
          const [x, y, w, h] = erro.retangulo
          return (
            <div key={erro.indice} className="pointer-events-none">
              <div
                className={`absolute rounded-lg border-[3px] ${
                  erro.encontrado ? 'border-emerald-600' : 'border-laranja-500 border-dashed'
                }`}
                style={{ left: x * escala, top: y * escala, width: w * escala, height: h * escala }}
              />
              <span
                className={`absolute flex h-8 w-8 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full border-[3px] text-sm font-bold shadow-[0_2px_8px_rgba(0,0,0,0.35)] ${
                  erro.encontrado
                    ? 'border-white bg-emerald-600 text-white'
                    : 'border-azul-900 bg-laranja-500 text-azul-900'
                }`}
                style={{ left: (x + w / 2) * escala, top: (y + h / 2) * escala }}
              >
                {erro.indice + 1}
              </span>
            </div>
          )
        })}
        {errosX.map(([x, y], indice) => (
          <span
            key={`${x}-${y}-${indice}`}
            className="pointer-events-none absolute flex h-6 w-6 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full border-2 border-white bg-red-700 text-xs font-bold text-white"
            style={{ left: x * escala, top: y * escala }}
            aria-hidden
          >
            ✕
          </span>
        ))}
      </div>
    </div>
  )
}
