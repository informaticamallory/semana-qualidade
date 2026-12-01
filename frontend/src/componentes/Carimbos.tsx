import agir from '@/assets/carimbos/agir.svg?raw'
import avaliar from '@/assets/carimbos/avaliar.svg?raw'
import decidir from '@/assets/carimbos/decidir.svg?raw'
import fazer from '@/assets/carimbos/fazer.svg?raw'
import melhorar from '@/assets/carimbos/melhorar.svg?raw'
import perceber from '@/assets/carimbos/perceber.svg?raw'
import { ROTULO_ATITUDE } from '@/lib/rotulos'
import type { AtitudeEstacao } from '@/lib/tipos'

/**
 * Os seis carimbos do Passaporte da Qualidade, tirados do pacote da campanha
 * (05_Fontes_Canvas/Passaporte_da_Qualidade/Selos). São arquivos estáticos do
 * próprio projeto, por isso podem entrar como SVG no meio da página — e assim
 * herdam as fontes da campanha, o que não aconteceria numa <img>.
 */
const CARIMBOS: Record<AtitudeEstacao, string> = {
  PERCEBER: perceber,
  FAZER: fazer,
  DECIDIR: decidir,
  AGIR: agir,
  AVALIAR: avaliar,
  MELHORAR: melhorar,
}

export function Carimbo({
  atitude,
  className = 'h-32 w-32',
}: {
  atitude: AtitudeEstacao
  className?: string
}) {
  return (
    <span
      className={`block [&>svg]:h-full [&>svg]:w-full ${className}`}
      // Conteúdo fixo do repositório, sem nada vindo do usuário ou da API.
      dangerouslySetInnerHTML={{ __html: CARIMBOS[atitude] }}
    />
  )
}

/** Espaço do carimbo que ainda não foi conquistado. */
export function CarimboVazio({
  ordem,
  atitude,
  className = 'h-32 w-32',
}: {
  ordem: number
  atitude: AtitudeEstacao
  className?: string
}) {
  return (
    <span
      className={`flex flex-col items-center justify-center rounded-full border-2 border-dashed border-papel-marinho/25 text-center ${className}`}
    >
      <span className="font-mono text-[10px] uppercase tracking-[0.2em] text-papel-marinho/50">
        Estação {String(ordem).padStart(2, '0')}
      </span>
      <span className="mt-1 font-titulo text-sm font-bold text-papel-marinho/60">
        {ROTULO_ATITUDE[atitude]}
      </span>
    </span>
  )
}
