/**
 * Fundo de segurança das páginas do passaporte, como no modelo aprovado
 * (pacote SDQ26, Passaporte_da_Qualidade/Main): uma rosácea de elipses
 * giradas e linhas onduladas, em traço fino e quase transparente.
 *
 * Só decoração: fica atrás do conteúdo, não recebe clique e some para leitores
 * de tela. As medidas são em pixels, não em proporção, para a rosácea não
 * achatar quando a página é larga (carimbos) ou estreita (celular).
 */

interface Props {
  /** Posição horizontal do centro da rosácea, em % da largura. */
  centroX?: number
  /** Raios da elipse base da rosácea, em pixels. */
  rx?: number
  ry?: number
  /** Quantas elipses formam a rosácea (giram juntas meia volta). */
  elipses?: number
  /** Linhas onduladas: quantas, altura da onda e comprimento de cada onda. */
  ondas?: number
  amplitude?: number
  periodo?: number
  opacidade?: number
  className?: string
}

/** Largura desenhada das ondas: sobra para a página mais larga; o resto é cortado. */
const LARGURA_ONDAS = 1600

function onda(amplitude: number, periodo: number, fase: number): string {
  const pontos: string[] = []
  for (let x = 0; x <= LARGURA_ONDAS; x += 10) {
    const y = amplitude * Math.sin((2 * Math.PI * x) / periodo + fase)
    pontos.push(`${x},${y.toFixed(1)}`)
  }
  return pontos.join(' ')
}

export function Guilloche({
  centroX = 50,
  rx = 235,
  ry = 126,
  elipses = 40,
  ondas = 9,
  amplitude = 6,
  periodo = 187,
  opacidade = 0.07,
  className = '',
}: Props) {
  const passo = 180 / elipses
  return (
    <svg
      aria-hidden
      focusable="false"
      className={`pointer-events-none absolute inset-0 h-full w-full ${className}`}
    >
      <g fill="none" stroke="currentColor" strokeWidth={0.7} opacity={opacidade}>
        <svg x={`${centroX}%`} y="50%" overflow="visible">
          {Array.from({ length: elipses }, (_, i) => (
            <ellipse key={i} rx={rx} ry={ry} transform={`rotate(${(i * passo).toFixed(2)})`} />
          ))}
        </svg>
        {Array.from({ length: ondas }, (_, i) => (
          // Linhas espaçadas por igual de cima a baixo, cada uma com a onda
          // um pouco deslocada, como no modelo.
          <svg key={i} x={0} y={`${((i + 0.5) / ondas) * 100}%`} overflow="visible">
            <polyline points={onda(amplitude, periodo, i * 1.3)} />
          </svg>
        ))}
      </g>
    </svg>
  )
}
