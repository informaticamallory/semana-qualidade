import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Bell, CheckCheck } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '@/lib/api'
import { formatarDataHora } from '@/lib/formato'
import type { ResumoNotificacoes } from '@/lib/tipos'

const INTERVALO_ATUALIZACAO = 60_000

/**
 * Centro de notificações (seção 22).
 *
 * As notificações ficam no banco e são lidas aqui dentro — nenhum serviço
 * externo de mensagens é necessário.
 */
export function Notificacoes() {
  const clienteQuery = useQueryClient()
  const [aberto, setAberto] = useState(false)
  const containerRef = useRef<HTMLDivElement>(null)

  const resumo = useQuery({
    queryKey: ['notificacoes'],
    queryFn: async () =>
      (await api.get<ResumoNotificacoes>('/api/v1/jornada/notificacoes')).data,
    refetchInterval: INTERVALO_ATUALIZACAO,
  })

  const lerTodas = useMutation({
    mutationFn: async () => {
      await api.post('/api/v1/jornada/notificacoes/ler-todas')
    },
    onSuccess: () => clienteQuery.invalidateQueries({ queryKey: ['notificacoes'] }),
  })

  const lerUma = useMutation({
    mutationFn: async (id: number) => {
      await api.post(`/api/v1/jornada/notificacoes/${id}/ler`)
    },
    onSuccess: () => clienteQuery.invalidateQueries({ queryKey: ['notificacoes'] }),
  })

  // Fecha ao clicar fora ou ao pressionar Esc.
  useEffect(() => {
    if (!aberto) return

    function aoClicarFora(evento: MouseEvent) {
      if (!containerRef.current?.contains(evento.target as Node)) setAberto(false)
    }
    function aoTeclar(evento: KeyboardEvent) {
      if (evento.key === 'Escape') setAberto(false)
    }

    document.addEventListener('mousedown', aoClicarFora)
    document.addEventListener('keydown', aoTeclar)
    return () => {
      document.removeEventListener('mousedown', aoClicarFora)
      document.removeEventListener('keydown', aoTeclar)
    }
  }, [aberto])

  const naoLidas = resumo.data?.nao_lidas ?? 0

  return (
    <div className="relative" ref={containerRef}>
      <button
        type="button"
        onClick={() => setAberto((atual) => !atual)}
        aria-expanded={aberto}
        aria-label={
          naoLidas > 0 ? `Notificações: ${naoLidas} não lidas` : 'Notificações'
        }
        className="relative inline-flex min-h-11 min-w-11 items-center justify-center rounded-xl text-white transition-colors hover:bg-white/10"
      >
        <Bell className="h-5 w-5" aria-hidden />
        {naoLidas > 0 && (
          <span className="absolute right-1.5 top-1.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-laranja-500 px-1 text-[10px] font-bold text-azul-950">
            {naoLidas > 9 ? '9+' : naoLidas}
          </span>
        )}
      </button>

      {aberto && (
        <div
          role="dialog"
          aria-label="Notificações"
          // No celular o sino não fica na borda da tela: ancorado nele, o
          // painel de 320px vazava pela esquerda. Ali ele ocupa a largura da
          // tela, com margem, logo abaixo do cabeçalho; do tablet para cima
          // volta a ficar preso ao sino.
          className="fixed inset-x-3 top-[4.5rem] z-40 max-h-[70vh] overflow-y-auto rounded-xl2 border border-slate-200 bg-white shadow-xl sm:absolute sm:inset-x-auto sm:right-0 sm:top-full sm:mt-2 sm:w-80"
        >
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
            <p className="font-bold text-azul-900">Notificações</p>
            {naoLidas > 0 && (
              <button
                type="button"
                onClick={() => lerTodas.mutate()}
                className="inline-flex items-center gap-1 text-xs font-semibold text-azul-900 hover:underline"
              >
                <CheckCheck className="h-3.5 w-3.5" aria-hidden />
                Marcar todas
              </button>
            )}
          </div>

          {resumo.data && resumo.data.itens.length > 0 ? (
            <ul className="divide-y divide-slate-100">
              {resumo.data.itens.map((item) => {
                const conteudo = (
                  <>
                    <p className="text-sm font-semibold text-slate-800">{item.titulo}</p>
                    <p className="mt-0.5 text-xs text-slate-600">{item.mensagem}</p>
                    <p className="mt-1 text-[11px] text-slate-400">
                      {formatarDataHora(item.criado_em)}
                    </p>
                  </>
                )

                return (
                  <li
                    key={item.id}
                    className={item.lida_em === null ? 'bg-azul-50/50' : ''}
                    onClick={() => {
                      if (item.lida_em === null) lerUma.mutate(item.id)
                    }}
                  >
                    {item.link ? (
                      <Link
                        to={item.link}
                        onClick={() => setAberto(false)}
                        className="block px-4 py-3 transition-colors hover:bg-slate-50"
                      >
                        {conteudo}
                      </Link>
                    ) : (
                      <div className="px-4 py-3">{conteudo}</div>
                    )}
                  </li>
                )
              })}
            </ul>
          ) : (
            <p className="px-4 py-8 text-center text-sm text-slate-500">
              Nenhuma notificação por enquanto.
            </p>
          )}
        </div>
      )}
    </div>
  )
}
