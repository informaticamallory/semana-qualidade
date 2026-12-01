/**
 * Peças comuns às estações do pacote SDQ26 (03_Estacoes), para os jogos e o
 * quiz usarem o desenho do original. As cores são as da paleta do pacote
 * (tailwind.config.js): slate-50 é o fundo de opção (--opt), slate-200 a linha
 * (--line), emerald e red o certo e o errado (--ok e --bad).
 */

/** .tag: etiqueta discreta com contorno ("Resultado · …", título da cena). */
export const ETIQUETA =
  'inline-block rounded-full border border-slate-200 px-2.5 py-0.5 text-[13px] font-bold text-slate-600'

/** .score: placar marinho; os pontos vão num <b> amarelo. */
export const PLACAR =
  'whitespace-nowrap rounded-xl bg-azul-900 px-3.5 py-1.5 font-titulo text-xl font-bold text-white'

/** .big: o número grande do resultado. */
export const NUMERO_GRANDE = 'font-titulo text-6xl font-bold leading-none text-slate-900'

/** .lesson: "Para levar para a rotina", marinho, com o título em amarelo. */
export const LICAO = 'rounded-xl bg-azul-900 px-4 py-4 text-sm leading-relaxed text-white'

/** .opt: alternativa; o estado (livre, certa, errada) vem à parte. */
export const OPCAO =
  'flex min-h-14 w-full items-start gap-3 rounded-xl border-2 px-4 py-3.5 text-left text-base leading-snug text-slate-900 transition-colors disabled:cursor-default'
export const OPCAO_LIVRE = 'border-transparent bg-slate-50 hover:border-slate-200'
export const OPCAO_CERTA = 'border-emerald-600 bg-emerald-50'
export const OPCAO_ERRADA = 'border-red-600 bg-red-50'
export const OPCAO_APAGADA = 'border-transparent bg-slate-50 opacity-60'

/** .opt .l: a letra da alternativa. */
export const LETRA =
  'mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-slate-200 bg-white text-sm font-bold text-slate-900'
