import { Crosshair, Plus, Trash2 } from 'lucide-react'
import { useRef, useState, type KeyboardEvent, type MouseEvent } from 'react'
import { Botao, Campo } from '@/componentes/ui'

export interface RegiaoEditavel {
  x: number
  y: number
  raio: number
  rotulo: string
  descricao: string
  explicacao: string
  pontos: string
}

const RAIO_PADRAO = 0.06
const PASSO_TECLADO = 0.01

export function novaRegiao(x = 0.5, y = 0.5): RegiaoEditavel {
  return {
    x,
    y,
    raio: RAIO_PADRAO,
    rotulo: '',
    descricao: '',
    explicacao: '',
    pontos: '0.00',
  }
}

interface EditorRegioesProps {
  imagemUrl: string | null
  regioes: RegiaoEditavel[]
  aoMudar: (regioes: RegiaoEditavel[]) => void
  desabilitado?: boolean
}

/**
 * Marcação dos pontos de atenção sobre a imagem (seção 10.2, tipo 5).
 *
 * As coordenadas são **proporcionais** (0 a 1) em relação à imagem, então o
 * mesmo gabarito vale em qualquer resolução e continua correto se a imagem for
 * reotimizada. Os pontos também podem ser posicionados pelo teclado.
 */
export function EditorRegioes({
  imagemUrl,
  regioes,
  aoMudar,
  desabilitado = false,
}: EditorRegioesProps) {
  const [selecionada, setSelecionada] = useState<number | null>(null)
  const imagemRef = useRef<HTMLImageElement>(null)

  function atualizar(indice: number, mudanca: Partial<RegiaoEditavel>) {
    aoMudar(regioes.map((item, i) => (i === indice ? { ...item, ...mudanca } : item)))
  }

  function adicionar(x?: number, y?: number) {
    aoMudar([...regioes, novaRegiao(x, y)])
    setSelecionada(regioes.length)
  }

  function remover(indice: number) {
    aoMudar(regioes.filter((_, i) => i !== indice))
    setSelecionada(null)
  }

  function aoClicarNaImagem(evento: MouseEvent<HTMLDivElement>) {
    if (desabilitado || !imagemRef.current) return
    const area = imagemRef.current.getBoundingClientRect()
    const x = (evento.clientX - area.left) / area.width
    const y = (evento.clientY - area.top) / area.height
    if (x < 0 || x > 1 || y < 0 || y > 1) return
    adicionar(Number(x.toFixed(4)), Number(y.toFixed(4)))
  }

  function aoTeclar(evento: KeyboardEvent<HTMLDivElement>) {
    if (selecionada === null || desabilitado) return
    const passo = evento.shiftKey ? PASSO_TECLADO * 5 : PASSO_TECLADO
    const movimentos: Record<string, [number, number]> = {
      ArrowLeft: [-passo, 0],
      ArrowRight: [passo, 0],
      ArrowUp: [0, -passo],
      ArrowDown: [0, passo],
    }
    const movimento = movimentos[evento.key]
    if (!movimento) return
    evento.preventDefault()

    const atual = regioes[selecionada]
    atualizar(selecionada, {
      x: Number(Math.min(1, Math.max(0, atual.x + movimento[0])).toFixed(4)),
      y: Number(Math.min(1, Math.max(0, atual.y + movimento[1])).toFixed(4)),
    })
  }

  if (!imagemUrl) {
    return (
      <div className="rounded-xl border-2 border-dashed border-slate-300 p-8 text-center text-sm text-slate-500">
        Envie a imagem do desafio para marcar os pontos de atenção.
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-600">
        Clique na imagem para marcar cada ponto de atenção. Com um ponto selecionado, use as
        setas do teclado para ajustar a posição.
      </p>

      <div
        role="application"
        aria-label="Área de marcação dos pontos de atenção"
        tabIndex={0}
        onKeyDown={aoTeclar}
        onClick={aoClicarNaImagem}
        className="relative inline-block max-w-full overflow-hidden rounded-xl border border-slate-200"
      >
        <img
          ref={imagemRef}
          src={imagemUrl}
          alt="Imagem do desafio"
          className="block max-h-[28rem] w-auto max-w-full select-none"
          draggable={false}
        />

        {regioes.map((regiao, indice) => (
          <button
            key={indice}
            type="button"
            onClick={(evento) => {
              evento.stopPropagation()
              setSelecionada(indice)
            }}
            aria-label={`Ponto ${indice + 1}${regiao.rotulo ? `: ${regiao.rotulo}` : ''}`}
            aria-pressed={selecionada === indice}
            style={{
              left: `${regiao.x * 100}%`,
              top: `${regiao.y * 100}%`,
              width: `${regiao.raio * 200}%`,
              aspectRatio: '1',
            }}
            className={`absolute -translate-x-1/2 -translate-y-1/2 rounded-full border-4 text-xs font-bold transition-colors ${
              selecionada === indice
                ? 'border-laranja-500 bg-laranja-500/30 text-laranja-900'
                : 'border-azul-900 bg-azul-900/20 text-white'
            }`}
          >
            {indice + 1}
          </button>
        ))}
      </div>

      <div className="flex flex-wrap gap-2">
        <Botao
          variante="contorno"
          disabled={desabilitado}
          onClick={() => adicionar()}
          iconeEsquerda={<Plus className="h-4 w-4" aria-hidden />}
        >
          Adicionar ponto no centro
        </Botao>
        {regioes.length > 0 && (
          <span className="inline-flex items-center gap-1.5 text-sm text-slate-500">
            <Crosshair className="h-4 w-4" aria-hidden />
            {regioes.length} ponto(s) marcado(s)
          </span>
        )}
      </div>

      <ol className="space-y-3">
        {regioes.map((regiao, indice) => (
          <li
            key={indice}
            className={`rounded-xl border p-4 ${
              selecionada === indice ? 'border-laranja-400 bg-laranja-50/40' : 'border-slate-200'
            }`}
          >
            <div className="flex items-center justify-between gap-3">
              <button
                type="button"
                onClick={() => setSelecionada(indice)}
                className="text-sm font-bold text-azul-900"
              >
                Ponto {indice + 1}
              </button>
              <Botao
                variante="sutil"
                disabled={desabilitado}
                onClick={() => remover(indice)}
                className="text-red-600 hover:bg-red-50"
                iconeEsquerda={<Trash2 className="h-4 w-4" aria-hidden />}
              >
                <span className="sr-only">Remover ponto {indice + 1}</span>
              </Botao>
            </div>

            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <Campo
                  rotulo="O que está errado aqui"
                  value={regiao.rotulo}
                  onChange={(e) => atualizar(indice, { rotulo: e.target.value })}
                  disabled={desabilitado}
                  required
                />
              </div>
              <div className="sm:col-span-2">
                <label className="rotulo" htmlFor={`explicacao-${indice}`}>
                  Explicação mostrada depois da resposta
                </label>
                <textarea
                  id={`explicacao-${indice}`}
                  rows={2}
                  value={regiao.explicacao}
                  onChange={(e) => atualizar(indice, { explicacao: e.target.value })}
                  disabled={desabilitado}
                  className="w-full rounded-xl border border-slate-300 px-4 py-3 text-base text-slate-900 focus:border-laranja-500 disabled:bg-slate-50"
                />
              </div>
              <Campo
                rotulo="Pontos deste erro"
                type="number"
                min={0}
                step="0.01"
                value={regiao.pontos}
                onChange={(e) => atualizar(indice, { pontos: e.target.value })}
                disabled={desabilitado}
                auxiliar="Deixe zero para dividir a pontuação igualmente."
              />
              <Campo
                rotulo="Tamanho da área"
                type="number"
                min={0.02}
                max={0.5}
                step="0.01"
                value={regiao.raio}
                onChange={(e) =>
                  atualizar(indice, { raio: Number(e.target.value) || RAIO_PADRAO })
                }
                disabled={desabilitado}
                auxiliar="Raio proporcional à largura da imagem."
              />
            </div>
          </li>
        ))}
      </ol>
    </div>
  )
}
