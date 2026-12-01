import { AlertCircle, CheckCircle2, Info, Loader2 } from 'lucide-react'
import {
  forwardRef,
  type ButtonHTMLAttributes,
  type HTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  useId,
} from 'react'

function juntar(...classes: (string | false | null | undefined)[]): string {
  return classes.filter(Boolean).join(' ')
}

// --------------------------------------------------------------------------
// Botao
// --------------------------------------------------------------------------
type VarianteBotao = 'primario' | 'secundario' | 'contorno' | 'sutil'

interface BotaoProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variante?: VarianteBotao
  carregando?: boolean
  iconeEsquerda?: ReactNode
  iconeDireita?: ReactNode
  larguraTotal?: boolean
}

const ESTILOS_BOTAO: Record<VarianteBotao, string> = {
  primario: 'bg-azul-900 text-white hover:bg-azul-800 active:bg-azul-950',
  // O botão de ação das estações (.btn): amarelo com texto marinho.
  secundario: 'bg-amarelo-400 text-azul-900 hover:bg-amarelo-300 active:bg-amarelo-500',
  // O botão secundário das estações (.btn.ghost): borda de 2px na cor das
  // linhas. Fundo branco para aparecer também sobre o fundo da página.
  contorno: 'border-2 border-slate-200 bg-white text-slate-900 hover:border-slate-300 hover:bg-slate-50',
  sutil: 'text-azul-900 hover:bg-azul-50',
}

export function Botao({
  variante = 'primario',
  carregando = false,
  iconeEsquerda,
  iconeDireita,
  larguraTotal = false,
  className,
  children,
  disabled,
  ...resto
}: BotaoProps) {
  return (
    <button
      {...resto}
      disabled={disabled || carregando}
      className={juntar(
        // min-h-11 garante alvo de toque adequado no celular (secao 7).
        // whitespace-nowrap evita que o rotulo quebre em duas linhas quando o
        // botao divide espaco com outros.
        'inline-flex min-h-11 items-center justify-center gap-2 whitespace-nowrap rounded-xl px-5 text-sm font-bold',
        'transition-colors disabled:cursor-not-allowed disabled:opacity-60',
        ESTILOS_BOTAO[variante],
        larguraTotal && 'w-full',
        className,
      )}
    >
      {carregando ? (
        <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
      ) : (
        iconeEsquerda
      )}
      <span>{children}</span>
      {iconeDireita}
    </button>
  )
}

// --------------------------------------------------------------------------
// Campo de formulario
// --------------------------------------------------------------------------
interface CampoProps extends InputHTMLAttributes<HTMLInputElement> {
  rotulo: string
  auxiliar?: string
  erro?: string
}

export const Campo = forwardRef<HTMLInputElement, CampoProps>(function Campo(
  { rotulo, auxiliar, erro, className, id, ...resto },
  ref,
) {
  const gerado = useId()
  const idCampo = id ?? gerado
  const idAuxiliar = `${idCampo}-auxiliar`
  const idErro = `${idCampo}-erro`

  return (
    <div>
      <label className="rotulo" htmlFor={idCampo}>
        {rotulo}
      </label>
      <input
        {...resto}
        id={idCampo}
        ref={ref}
        aria-invalid={erro ? true : undefined}
        aria-describedby={juntar(auxiliar && idAuxiliar, erro && idErro) || undefined}
        className={juntar(
          'min-h-11 w-full rounded-xl border px-4 text-base text-slate-900 placeholder:text-slate-400',
          'transition-colors focus:border-laranja-500',
          erro ? 'border-red-400 bg-red-50/40' : 'border-slate-300 bg-white',
          className,
        )}
      />
      {auxiliar && !erro && (
        <p id={idAuxiliar} className="mt-1.5 text-xs text-slate-500">
          {auxiliar}
        </p>
      )}
      {erro && (
        <p id={idErro} className="mt-1.5 text-xs font-medium text-red-600">
          {erro}
        </p>
      )}
    </div>
  )
})

// --------------------------------------------------------------------------
// Seleção
// --------------------------------------------------------------------------
interface SelecaoProps extends SelectHTMLAttributes<HTMLSelectElement> {
  rotulo: string
  auxiliar?: string
}

export function Selecao({ rotulo, auxiliar, className, id, children, ...resto }: SelecaoProps) {
  const gerado = useId()
  const idCampo = id ?? gerado

  return (
    <div>
      <label className="rotulo" htmlFor={idCampo}>
        {rotulo}
      </label>
      <select
        {...resto}
        id={idCampo}
        className={juntar(
          'min-h-11 w-full rounded-xl border border-slate-300 bg-white px-3 text-base text-slate-900',
          'transition-colors focus:border-laranja-500',
          className,
        )}
      >
        {children}
      </select>
      {auxiliar && <p className="mt-1.5 text-xs text-slate-500">{auxiliar}</p>}
    </div>
  )
}

// --------------------------------------------------------------------------
// Alerta
// --------------------------------------------------------------------------
type TipoAlerta = 'erro' | 'sucesso' | 'info'

const ESTILOS_ALERTA: Record<TipoAlerta, { caixa: string; Icone: typeof Info }> = {
  erro: { caixa: 'border-red-200 bg-red-50 text-red-800', Icone: AlertCircle },
  sucesso: { caixa: 'border-emerald-200 bg-emerald-50 text-emerald-800', Icone: CheckCircle2 },
  info: { caixa: 'border-azul-200 bg-azul-50 text-azul-900', Icone: Info },
}

export function Alerta({
  tipo = 'info',
  titulo,
  children,
}: {
  tipo?: TipoAlerta
  titulo?: string
  children: ReactNode
}) {
  const { caixa, Icone } = ESTILOS_ALERTA[tipo]
  return (
    <div
      role={tipo === 'erro' ? 'alert' : 'status'}
      className={juntar('flex gap-3 rounded-xl border px-4 py-3 text-sm', caixa)}
    >
      <Icone className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
      <div>
        {titulo && <p className="font-semibold">{titulo}</p>}
        <div>{children}</div>
      </div>
    </div>
  )
}

// --------------------------------------------------------------------------
// Carregando
// --------------------------------------------------------------------------
export function Carregando({ texto = 'Carregando…' }: { texto?: string }) {
  return (
    <div className="flex items-center justify-center gap-3 py-12 text-slate-500" role="status">
      <Loader2 className="h-5 w-5 animate-spin" aria-hidden />
      <span className="text-sm">{texto}</span>
    </div>
  )
}

// --------------------------------------------------------------------------
// Cartao
// --------------------------------------------------------------------------
export function Cartao({
  children,
  className,
  ...resto
}: {
  children: ReactNode
  className?: string
} & Omit<HTMLAttributes<HTMLDivElement>, 'children' | 'className'>) {
  return (
    <div className={juntar('cartao p-6', className)} {...resto}>
      {children}
    </div>
  )
}
