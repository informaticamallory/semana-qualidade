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

/** Publicada antes de rascunho; dentro de cada grupo, a que começa mais tarde. */
function campanhaPadrao(campanhas: CampanhaResumo[]): CampanhaResumo | undefined {
  return (
    campanhas.find((item) => item.status === 'PUBLICADA') ??
    campanhas.find((item) => item.status === 'RASCUNHO') ??
    campanhas[0]
  )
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

  const lista = useQuery({
    queryKey: ['campanhas', 'geridas'],
    queryFn: async () =>
      (await api.get<Pagina<CampanhaResumo>>('/api/v1/campanhas', { params: { tamanho: 100 } }))
        .data.itens,
  })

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
