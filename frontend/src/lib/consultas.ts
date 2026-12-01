import { useQuery } from '@tanstack/react-query'
import { api } from './api'
import type { AreaDetalhe, Referencia } from './tipos'

/** Setores e turnos mudam pouco; vale manter em cache por mais tempo. */
const CACHE_LONGO = 10 * 60 * 1000

export function useSetores() {
  return useQuery({
    queryKey: ['setores'],
    queryFn: async () => (await api.get<Referencia[]>('/api/v1/setores')).data,
    staleTime: CACHE_LONGO,
  })
}

export function useTurnos() {
  return useQuery({
    queryKey: ['turnos'],
    queryFn: async () => (await api.get<Referencia[]>('/api/v1/turnos')).data,
    staleTime: CACHE_LONGO,
  })
}

/** Áreas (Administrativo, Fábrica…) com os setores de cada uma. */
export function useAreas() {
  return useQuery({
    queryKey: ['areas'],
    queryFn: async () => (await api.get<AreaDetalhe[]>('/api/v1/areas')).data,
    staleTime: CACHE_LONGO,
  })
}
