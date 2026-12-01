import { urlArquivo } from '@/lib/api'
import { iniciais } from '@/lib/formato'

const TAMANHOS = {
  pp: 'h-8 w-8 text-xs',
  p: 'h-10 w-10 text-sm',
  m: 'h-16 w-16 text-xl',
  g: 'h-28 w-28 text-3xl',
} as const

interface AvatarProps {
  nome: string
  fotoUrl?: string | null
  tamanho?: keyof typeof TAMANHOS
  className?: string
}

/**
 * Foto do colaborador, ou as iniciais quando não há foto cadastrada.
 *
 * A foto é opcional (seção 5.1): quem não enviar nenhuma usa o avatar padrão,
 * sem que isso apareça como pendência ou falta.
 */
export function Avatar({ nome, fotoUrl, tamanho = 'm', className = '' }: AvatarProps) {
  const url = urlArquivo(fotoUrl)

  if (url) {
    return (
      <img
        src={url}
        alt={`Foto de ${nome}`}
        loading="lazy"
        className={`${TAMANHOS[tamanho]} shrink-0 rounded-full border-2 border-white object-cover shadow-sm ${className}`}
      />
    )
  }

  return (
    <div
      className={`${TAMANHOS[tamanho]} flex shrink-0 items-center justify-center rounded-full bg-azul-900 font-bold text-white ${className}`}
      role="img"
      aria-label={`Avatar de ${nome}`}
    >
      {iniciais(nome)}
    </div>
  )
}
