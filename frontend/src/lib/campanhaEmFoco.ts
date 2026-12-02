import { useQuery } from '@tanstack/react-query'
import { useCallback, useMemo } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from './api'
import type { CampanhaResumo, Pagina } from './tipos'

const CHAVE_LOCAL = 'jornada.campanhaEmFoco'

function lerLocal(): number | null {
  try {
    const valor = Number(window.localStorage.getItem(CHAVE_LOCAL))
    return Number.isInteger(valor) && valor > 0 ? valor : null
  } catch {
    return null
  }
}

function gravarLocal(id: number): void {
  try {
    window.localStorage.setItem(CHAVE_LOCAL, String(id))
  } catch {
    // Sem armazenamento local, a escolha vale só nesta página.
  }
}

/**
 * Publicada antes de rascunho; dentro de cada grupo, a que começa mais tarde.
 * Campanha de teste só entra em foco se o gestor escolher: o padrão é a real.
 */
function campanhaPadrao(campanhas: CampanhaResumo[]): CampanhaResumo | undefined {
  const reais = campanhas.filter((item) => !item.eh_teste)
  return (
    reais.find((item) => item.status === 'PUBLICADA') ??
    reais.find((item) => item.status === 'RASCUNHO') ??
    reais[0] ??
    campanhas[0]
  )
}

/** Lista das campanhas que a gestão enxerga (mesma chave do seletor). */
export function useCampanhasGeridas(habilitada = true) {
  return useQuery({
    queryKey: ['campanhas', 'geridas'],
    enabled: habilitada,
    queryFn: async () =>
      (await api.get<Pagina<CampanhaResumo>>('/api/v1/campanhas', { params: { tamanho: 100 } }))
        .data.itens,
  })
}

/** A campanha de teste aberta, se houver: é ela que a gestão joga. */
export function useTesteAberto(habilitada = true) {
  const lista = useCampanhasGeridas(habilitada)
  return lista.data?.find((item) => item.eh_teste && item.status === 'PUBLICADA') ?? null
}

/**
 * A campanha sobre a qual as telas do menu de gestão trabalham.
 *
 * Banco de Questões, Editor de Desafios, Calendário e Respostas Recebidas são
 * abertos pelo menu, sem uma campanha na rota. A escolha vem, nesta ordem, de
 * `?campanha=` na URL, da última escolha neste navegador ou da campanha mais
 * provável de estar em uso. A preferência local é só conveniência: quem
 * decide o que o usuário pode ver continua sendo o servidor.
 */
export function useCampanhaEmFoco() {
  const [parametros, setParametros] = useSearchParams()

  const lista = useCampanhasGeridas()

  const campanhas = useMemo(() => lista.data ?? [], [lista.data])

  const campanhaId = useMemo(() => {
    if (campanhas.length === 0) return null
    const existe = (id: number | null) =>
      id !== null && campanhas.some((item) => item.id === id) ? id : null
    return (
      existe(Number(parametros.get('campanha')) || null) ??
      existe(lerLocal()) ??
      campanhaPadrao(campanhas)?.id ??
      null
    )
  }, [campanhas, parametros])

  const definir = useCallback(
    (id: number) => {
      gravarLocal(id)
      setParametros(
        (atuais) => {
          const novos = new URLSearchParams(atuais)
          novos.set('campanha', String(id))
          return novos
        },
        { replace: true },
      )
    },
    [setParametros],
  )

  return {
    campanhaId,
    campanha: campanhas.find((item) => item.id === campanhaId) ?? null,
    campanhas,
    definir,
    carregando: lista.isPending,
    erro: lista.error,
  }
}
