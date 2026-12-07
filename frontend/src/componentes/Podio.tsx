import { Medal } from 'lucide-react'
import { Avatar } from '@/componentes/Avatar'
import { formatarDuracao, formatarPontos } from '@/lib/formato'
import type { LinhaDoRanking } from '@/lib/tipos'

/** A medalha segue a colocação: empatados em 1º levam ouro, mesmo no degrau do lado. */
const MEDALHAS: Record<number, { cor: string; rotulo: string }> = {
  1: { cor: 'text-amarelo-500', rotulo: 'Ouro' },
  2: { cor: 'text-slate-400', rotulo: 'Prata' },
  3: { cor: 'text-laranja-600', rotulo: 'Bronze' },
}

/** Altura de cada degrau, do mais alto (1ª pessoa da lista) ao mais baixo. */
const ALTURAS = ['h-28', 'h-20', 'h-16']

/** Os degraus na tela: segunda pessoa à esquerda, primeira ao centro, terceira à direita. */
const ORDEM_VISUAL = [1, 0, 2]

/**
 * Pódio com a quantidade de colocações configurada na campanha.
 *
 * Os degraus mostram sempre as três primeiras pessoas da lista, cada uma com a
 * colocação real (decisão do cliente, 04/12/2026): com empate, dois ou três
 * degraus podem mostrar "1º". O restante do pódio (4º em diante e empatados)
 * vem logo abaixo. O servidor manda o pódio só com quem tem pontos.
 * A ordem no DOM segue a classificação, para o leitor de tela ouvir na ordem.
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

  const degraus = linhas.slice(0, 3).map((linha, degrau) => ({ linha, degrau }))
  const demais = linhas.slice(degraus.length)

  return (
    <div className="space-y-6">
      <DegrausDoPodio degraus={degraus} tamanho={tamanho} />
      {demais.length > 0 && (
        // grid-cols-1 no celular: sem ele a coluna cresce até o nome inteiro
        // caber e estica a página (e a barra de baixo) além da tela.
        <ol
          aria-label="Demais posições do pódio"
          className="grid grid-cols-1 gap-2 sm:grid-cols-2"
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
              <span className="min-w-0 flex-1 break-words text-sm font-semibold leading-snug">
                {linha.participante.nome_completo}
              </span>
              <span className="shrink-0 text-right text-xs font-bold">
                {formatarPontos(linha.pontos)} pts
                {linha.tempo_segundos !== null && (
                  <span className="block text-[11px] font-semibold opacity-75">
                    {formatarDuracao(linha.tempo_segundos, 2)}
                  </span>
                )}
              </span>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}

function DegrausDoPodio({
  degraus,
  tamanho,
}: {
  degraus: { linha: LinhaDoRanking; degrau: number }[]
  tamanho: 'm' | 'g'
}) {
  return (
    <ol className="flex items-end justify-center gap-2 sm:gap-6">
      {degraus.map(({ linha, degrau }) => {
        const medalha = MEDALHAS[linha.posicao] ?? MEDALHAS[3]
        return (
          <li
            key={linha.participante.id}
            style={{ order: ORDEM_VISUAL.indexOf(degrau) }}
            // Até 3 colunas iguais; num pódio de uma ou duas pessoas, cada uma
            // não passa de um terço da largura.
            className="flex min-w-0 max-w-[33.333%] flex-1 basis-0 flex-col items-center text-center"
          >
            <Avatar
              nome={linha.participante.nome_completo}
              fotoUrl={linha.participante.foto_url}
              tamanho={degrau === 0 ? (tamanho === 'g' ? 'g' : 'm') : 'm'}
              // No celular o grande (112 px) não cabe no degrau (~100 px) e achata.
              className={`${degrau === 0 && tamanho === 'g' ? 'max-sm:h-20 max-sm:w-20 max-sm:text-2xl' : ''} ${
                linha.eu ? 'ring-4 ring-laranja-400' : ''
              }`}
            />

            <Medal className={`mt-2 h-6 w-6 shrink-0 ${medalha.cor}`} aria-hidden />
            <span className="sr-only">{medalha.rotulo}</span>

            {/* Até duas linhas: no celular cada degrau tem só ~100 px. */}
            <p className="mt-1 line-clamp-2 w-full break-words text-xs font-bold leading-snug text-azul-900 sm:text-sm">
              {linha.participante.nome_completo}
            </p>
            {linha.participante.setor && (
              <p className="w-full truncate text-[11px] text-slate-500 sm:text-xs">
                {linha.participante.setor}
              </p>
            )}

            <div
              className={`mt-2 flex w-full ${ALTURAS[degrau]} animate-sobe-suave items-start justify-center rounded-t-xl bg-gradient-to-b from-azul-900 to-azul-800 pt-2`}
            >
              <div className="text-center">
                <p className="text-2xl font-titulo font-bold text-amarelo-400">
                  {linha.posicao}º
                </p>
                <p className="text-xs font-semibold text-white">
                  {formatarPontos(linha.pontos)} pts
                </p>
                {linha.tempo_segundos !== null && (
                  <p
                    className="text-[11px] text-slate-300"
                    title="Tempo somado nas estações com tempo (desempate)"
                  >
                    {formatarDuracao(linha.tempo_segundos, 2)}
                  </p>
                )}
              </div>
            </div>
          </li>
        )
      })}
    </ol>
  )
}
