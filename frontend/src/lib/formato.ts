const FUSO = 'America/Sao_Paulo'

/** Datas chegam em UTC e sao exibidas no fuso de Sao Paulo (secao 2). */
export function formatarDataHora(iso: string | null | undefined): string {
  if (!iso) return '-'
  return new Intl.DateTimeFormat('pt-BR', {
    timeZone: FUSO,
    dateStyle: 'short',
    timeStyle: 'short',
  }).format(new Date(iso))
}

const SOMENTE_DATA = /^\d{4}-\d{2}-\d{2}$/

/**
 * Formata uma data.
 *
 * Um valor `AAAA-MM-DD` é uma data de calendário, sem hora e sem fuso: o
 * período de uma campanha, por exemplo. Passá-lo por `new Date()` o trataria
 * como meia-noite UTC e, convertido para São Paulo, exibiria o dia anterior.
 * Por isso ele é reordenado como texto, não convertido.
 */
export function formatarData(iso: string | null | undefined): string {
  if (!iso) return '-'
  if (SOMENTE_DATA.test(iso)) {
    const [ano, mes, dia] = iso.split('-')
    return `${dia}/${mes}/${ano}`
  }
  return new Intl.DateTimeFormat('pt-BR', {
    timeZone: FUSO,
    dateStyle: 'short',
  }).format(new Date(iso))
}

export function formatarPontos(valor: number | string | null | undefined): string {
  if (valor === null || valor === undefined) return '0'
  const numero = typeof valor === 'string' ? Number(valor) : valor
  return new Intl.NumberFormat('pt-BR', {
    minimumFractionDigits: 0,
    maximumFractionDigits: 1,
  }).format(numero)
}

/**
 * Duração em minutos e segundos: "2 min", "1 min 30 s", "45 s".
 * Com `casas`, os segundos levam decimais ("1 min 23,45 s"): é o tempo do
 * desempate, que conta centésimos.
 */
export function formatarDuracao(
  segundos: number | string | null | undefined,
  casas = 0,
): string {
  if (segundos === null || segundos === undefined) return '-'
  const total = Math.max(0, typeof segundos === 'string' ? Number(segundos) : segundos)
  const minutos = Math.floor(total / 60)
  const resto = total - minutos * 60
  const textoResto = new Intl.NumberFormat('pt-BR', {
    minimumFractionDigits: casas,
    maximumFractionDigits: casas,
  }).format(casas ? resto : Math.round(resto))
  if (minutos === 0) return `${textoResto} s`
  if (Number(resto.toFixed(casas)) === 0) return `${minutos} min`
  return `${minutos} min ${textoResto} s`
}

/** Contagem regressiva no formato de relógio: "1:05", "0:09". */
export function formatarRelogio(segundos: number): string {
  const inteiro = Math.max(0, Math.ceil(segundos))
  return `${Math.floor(inteiro / 60)}:${String(inteiro % 60).padStart(2, '0')}`
}

/**
 * Converte um instante UTC para o valor de um campo `datetime-local`.
 *
 * O locale sueco é usado de propósito: produz "2026-05-11 08:00", que vira
 * o formato ISO curto com uma troca de espaço por "T".
 */
export function paraEntradaDataHora(iso: string | null | undefined): string {
  if (!iso) return ''
  return new Intl.DateTimeFormat('sv-SE', {
    timeZone: FUSO,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
    .format(new Date(iso))
    .replace(' ', 'T')
}

export function paraEntradaData(iso: string | null | undefined): string {
  if (!iso) return ''
  // Datas puras (AAAA-MM-DD) já chegam prontas.
  return iso.length === 10 ? iso : paraEntradaDataHora(iso).slice(0, 10)
}

export function primeiroNome(nomeCompleto: string): string {
  return nomeCompleto.trim().split(/\s+/)[0] ?? nomeCompleto
}

export function iniciais(nomeCompleto: string): string {
  const partes = nomeCompleto.trim().split(/\s+/)
  if (partes.length === 0) return '?'
  if (partes.length === 1) return partes[0].slice(0, 2).toUpperCase()
  return (partes[0][0] + partes[partes.length - 1][0]).toUpperCase()
}

export function saudacao(agora: Date = new Date()): string {
  const hora = Number(
    new Intl.DateTimeFormat('pt-BR', { timeZone: FUSO, hour: 'numeric', hour12: false }).format(agora),
  )
  if (hora < 12) return 'Bom dia'
  if (hora < 18) return 'Boa tarde'
  return 'Boa noite'
}
