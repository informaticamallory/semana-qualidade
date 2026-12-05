import { useQuery } from '@tanstack/react-query'
import { Lock } from 'lucide-react'
import { Navigate } from 'react-router-dom'
import { Alerta, Carregando, Cartao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import type { AvaliacaoDoAvaliador } from '@/lib/tipos'
import { PainelIdeias } from '@/paginas/gestao/Ideias'

/** "2026-12-11" → "11/12". */
function diaEMes(iso: string): string {
  const [, mes, dia] = iso.split('-')
  return `${dia}/${mes}`
}

/**
 * Avaliar ideias — a tela do avaliador de ideias (participante marcado pelo
 * Superadmin). É a mesma tela de Ideias da gestão, só com a nota: abre no dia
 * seguinte ao prazo das ideias, sem escolher as melhores e sem a própria
 * ideia. Quem decide é o servidor; aqui só se mostra o que ele permite.
 */
export default function AvaliarIdeias() {
  const { usuario } = useAuth()
  const avalia = Boolean(usuario?.avalia_ideias)
  const situacao = useQuery({
    queryKey: ['avaliacao-do-avaliador'],
    queryFn: async () =>
      (await api.get<AvaliacaoDoAvaliador>('/api/v1/jornada/sugestoes/avaliacao')).data,
    enabled: avalia,
  })

  if (!avalia) return <Navigate to="/painel" replace />
  if (situacao.isPending) return <Carregando texto="Carregando a avaliação das ideias…" />
  if (situacao.isError) return <Alerta tipo="erro">{mensagemDeErro(situacao.error)}</Alerta>

  const { aberta, abre_em: abreEm, campanha_id: campanhaId } = situacao.data
  if (!aberta) {
    return (
      <div className="space-y-5">
        <h1 className="text-2xl font-bold text-azul-900">Avaliar ideias</h1>
        <Cartao>
          <div className="flex flex-col items-center gap-3 py-8 text-center">
            <span className="flex h-12 w-12 items-center justify-center rounded-full bg-slate-100 text-slate-500">
              <Lock className="h-6 w-6" aria-hidden />
            </span>
            <p className="text-lg font-bold text-azul-900">A avaliação abre em {diaEMes(abreEm)}</p>
            <p className="max-w-md text-sm leading-relaxed text-slate-600">
              Enquanto ainda dá para enviar ideias, elas ficam fechadas para todo mundo que
              também participa — inclusive para você. No dia {diaEMes(abreEm)} a lista aparece
              aqui para você dar as notas.
            </p>
          </div>
        </Cartao>
      </div>
    )
  }

  return <PainelIdeias campanhaId={campanhaId} modoAvaliador meuId={usuario?.id} />
}
