import { Medal } from 'lucide-react'
import { Avatar } from '@/componentes/Avatar'
import { formatarPontos } from '@/lib/formato'
import type { LinhaDoRanking } from '@/lib/tipos'

const MEDALHAS: Record<number, { cor: string; rotulo: string; altura: string }> = {
  1: { cor: 'text-amarelo-500', rotulo: 'Ouro', altura: 'h-28' },
  2: { cor: 'text-slate-400', rotulo: 'Prata', altura: 'h-20' },
  3: { cor: 'text-laranja-600', rotulo: 'Bronze', altura: 'h-16' },
}

/**
 * Pódio com a quantidade de posições configurada na campanha.
 *
 * Os três primeiros sobem nos degraus. Ordem visual: segundo à esquerda,
 * primeiro ao centro, terceiro à direita — como num pódio de verdade; a ordem
 * no DOM segue a classificação, para o leitor de tela ouvir 1º, 2º, 3º. As
 * demais posições do pódio (4º em diante, e empatados) vêm logo abaixo.
 */
export function Podio({
  linhas,
  tamanho = 'g',
  escuro = false,
}: {
  linhas: LinhaDoRanking[]
  tamanho?: 'm' | 'g'
  /** Fundo escuro do telão. */
  escuro?: boolean
}) {
  if (linhas.length === 0) return null

  const porPosicao = (posicao: number) => linhas.find((linha) => linha.posicao === posicao)
  const ordemVisual = [2, 1, 3]
  const nosDegraus = new Set(
    ordemVisual.map((posicao) => porPosicao(posicao)).filter((linha) => linha !== undefined),
  )
  const demais = linhas.filter((linha) => !nosDegraus.has(linha))

  return (
    <div className="space-y-6">
      <DegrausDoPodio
        porPosicao={porPosicao}
        ordemVisual={ordemVisual}
        tamanho={tamanho}
      />
      {demais.length > 0 && (
        <ol
          aria-label="Demais posições do pódio"
          className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3"
        >
          {demais.map((linha) => (
            <li
              key={linha.participante.id}
              className={`flex items-center gap-3 rounded-xl px-3 py-2 ${
                escuro ? 'bg-white/10 text-white' : 'bg-azul-50 text-azul-900'
              } ${linha.eu ? 'ring-2 ring-laranja-400' : ''}`}
            >
              <span className="w-9 shrink-0 text-center text-lg font-titulo font-bold">
                {linha.posicao}º
              </span>
              <Avatar
                nome={linha.participante.nome_completo}
                fotoUrl={linha.participante.foto_url}
                tamanho="p"
              />
              <span className="min-w-0 flex-1 truncate text-sm font-semibold">
                {linha.participante.nome_completo}
              </span>
              <span className="shrink-0 text-xs font-bold">
                {formatarPontos(linha.pontos)} pts
              </span>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}

function DegrausDoPodio({
  porPosicao,
  ordemVisual,
  tamanho,
}: {
  porPosicao: (posicao: number) => LinhaDoRanking | undefined
  ordemVisual: number[]
  tamanho: 'm' | 'g'
}) {
  return (
    <ol className="flex items-end justify-center gap-3 sm:gap-6">
      {ordemVisual.map((posicao) => {
        const linha = porPosicao(posicao)
        if (!linha) return null

        const medalha = MEDALHAS[posicao]
        return (
          <li
            key={posicao}
            style={{ order: ordemVisual.indexOf(posicao) }}
            className="flex min-w-0 flex-1 flex-col items-center text-center"
          >
            <Avatar
              nome={linha.participante.nome_completo}
              fotoUrl={linha.participante.foto_url}
              tamanho={posicao === 1 ? (tamanho === 'g' ? 'g' : 'm') : 'm'}
              className={linha.eu ? 'ring-4 ring-laranja-400' : ''}
            />

            <Medal className={`mt-2 h-6 w-6 ${medalha.cor}`} aria-hidden />
            <span className="sr-only">{medalha.rotulo}</span>

            <p className="mt-1 w-full truncate text-sm font-bold text-azul-900">
              {linha.participante.nome_completo}
            </p>
            {linha.participante.setor && (
              <p className="w-full truncate text-xs text-slate-500">
                {linha.participante.setor}
              </p>
            )}

            <div
              className={`mt-2 flex w-full ${medalha.altura} animate-sobe-suave items-start justify-center rounded-t-xl bg-gradient-to-b from-azul-900 to-azul-800 pt-2`}
            >
              <div className="text-center">
                <p className="text-2xl font-titulo font-bold text-amarelo-400">{posicao}º</p>
                <p className="text-xs font-semibold text-white">
                  {formatarPontos(linha.pontos)} pts
                </p>
              </div>
            </div>
          </li>
        )
      })}
    </ol>
  )
}
