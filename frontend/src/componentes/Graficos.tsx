import type { ReactNode } from 'react'

function juntar(...classes: (string | false | null | undefined)[]): string {
  return classes.filter(Boolean).join(' ')
}

// --------------------------------------------------------------------------
// Indicador
// --------------------------------------------------------------------------
/**
 * Um número do painel, com rótulo e contexto.
 *
 * O `detalhe` existe para que nenhum número apareça sozinho: "18" não diz
 * nada, "18 de 42 inscritos" diz (seção 18.1).
 */
export function Indicador({
  rotulo,
  valor,
  detalhe,
  icone,
  destaque = false,
}: {
  rotulo: string
  valor: string | number
  detalhe?: string
  icone?: ReactNode
  destaque?: boolean
}) {
  return (
    <div
      className={juntar(
        'cartao flex flex-col gap-1 p-4',
        destaque && 'border-laranja-300 bg-laranja-50/60',
      )}
    >
      <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
        {icone}
        <span>{rotulo}</span>
      </div>
      <p className="text-2xl font-bold text-azul-900">{valor}</p>
      {detalhe && <p className="text-xs text-slate-500">{detalhe}</p>}
    </div>
  )
}

// --------------------------------------------------------------------------
// Barras
// --------------------------------------------------------------------------
export interface Barra {
  rotulo: string
  valor: number
  total?: number
  detalhe?: string
}

/**
 * Gráfico de barras horizontais.
 *
 * As barras são decorativas (`aria-hidden`): o rótulo e o número ficam como
 * texto ao lado, de modo que leitores de tela e telas estreitas entregam a
 * mesma informação sem depender da imagem.
 */
export function Barras({
  itens,
  vazio = 'Ainda não há dados para este gráfico.',
  cor = 'bg-azul-700',
}: {
  itens: Barra[]
  vazio?: string
  cor?: string
}) {
  if (itens.length === 0) {
    return <p className="py-6 text-sm text-slate-500">{vazio}</p>
  }

  const maior = Math.max(...itens.map((item) => item.total ?? item.valor), 1)

  return (
    <ul className="space-y-3">
      {itens.map((item) => {
        const largura = Math.round((item.valor / maior) * 100)
        return (
          <li key={item.rotulo} className="space-y-1">
            <div className="flex items-baseline justify-between gap-3 text-sm">
              <span className="font-medium text-slate-700">{item.rotulo}</span>
              <span className="shrink-0 text-slate-500">
                {item.detalhe ?? item.valor}
              </span>
            </div>
            <div className="h-2.5 overflow-hidden rounded-full bg-slate-100" aria-hidden>
              <div
                className={juntar('h-full rounded-full transition-all', cor)}
                style={{ width: `${Math.max(largura, item.valor > 0 ? 3 : 0)}%` }}
              />
            </div>
          </li>
        )
      })}
    </ul>
  )
}

// --------------------------------------------------------------------------
// Progresso
// --------------------------------------------------------------------------
export function Progresso({
  percentual,
  rotulo,
}: {
  percentual: number
  rotulo: string
}) {
  const valor = Math.min(Math.max(percentual, 0), 100)
  return (
    <div
      role="progressbar"
      aria-valuenow={valor}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-label={rotulo}
      className="h-3 overflow-hidden rounded-full bg-slate-100"
    >
      <div
        className="h-full rounded-full bg-gradient-to-r from-azul-700 to-laranja-500"
        style={{ width: `${valor}%` }}
      />
    </div>
  )
}
