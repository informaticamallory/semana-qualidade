/**
 * Logos da campanha SDQ26 e da Mallory (pacote da campanha, pasta 07_Marca).
 *
 * Os arquivos vêm com fundo azul-marinho #192744, o mesmo `azul-900` da
 * paleta: sobre o cabeçalho marinho eles se fundem com o fundo, e sobre fundo
 * claro aparecem como um selo marinho.
 */
export function LogoMallory({
  className = '',
  compacto = false,
}: {
  className?: string
  /** No celular, só o #SDQ26: não cabe tudo ao lado dos botões. */
  compacto?: boolean
}) {
  return (
    <span
      className={`inline-flex items-center gap-3 rounded-xl bg-azul-900 px-3 py-2 ${className}`}
    >
      <img
        src="/marca/sdq26-hashtag.jpg"
        alt="#SDQ26"
        width={700}
        height={160}
        className="h-6 w-auto sm:h-7"
      />
      <span
        className={`h-5 w-px bg-white/30 ${compacto ? 'hidden sm:block' : ''}`}
        aria-hidden
      />
      <img
        src="/marca/mallory.jpg"
        alt="Mallory"
        width={700}
        height={119}
        className={`h-4 w-auto sm:h-5 ${compacto ? 'hidden sm:block' : ''}`}
      />
    </span>
  )
}

/** Logo do tema "QUALIDADE: Impulsionando o desempenho". */
export function LogoTema({ className = 'h-28' }: { className?: string }) {
  return (
    <img
      src="/marca/sdq26-qualidade.jpg"
      alt="Qualidade: impulsionando o desempenho"
      width={900}
      height={595}
      className={`w-auto ${className}`}
    />
  )
}

export function SeloCampanha() {
  return (
    <span className="inline-flex items-center rounded-full bg-amarelo-400/30 px-3 py-1 text-xs font-bold uppercase tracking-wide text-azul-900">
      #SDQ26
    </span>
  )
}
