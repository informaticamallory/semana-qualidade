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
    maximumFractionDigits: 2,
  }).format(numero)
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
