import { useQuery } from '@tanstack/react-query'
import { Navigate } from 'react-router-dom'
import { Alerta, Carregando } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import type { AvaliacaoDoAvaliador } from '@/lib/tipos'
import { PainelIdeias } from '@/paginas/gestao/Ideias'

/**
 * Avaliar ideias — a tela do avaliador de ideias (participante marcado pelo
 * Superadmin). É a mesma tela de Ideias da gestão, só com a nota: sem
 * escolher as melhores e sem a própria ideia. Abre assim que as ideias
 * chegam (desde 07/12/2026 não espera mais o fim do prazo). Quem decide é o
 * servidor; aqui só se mostra o que ele permite.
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

  return <PainelIdeias campanhaId={situacao.data.campanha_id} modoAvaliador meuId={usuario?.id} />
}
