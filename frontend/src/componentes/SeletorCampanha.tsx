import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Alerta, Botao, Carregando, Cartao, Selecao } from '@/componentes/ui'
import { mensagemDeErro } from '@/lib/api'
import { useCampanhaEmFoco } from '@/lib/campanhaEmFoco'
import { formatarData } from '@/lib/formato'
import { ROTULO_STATUS_CAMPANHA } from '@/lib/rotulos'
import type { CampanhaResumo } from '@/lib/tipos'

/**
 * Rótulo que distingue campanhas de mesmo nome.
 *
 * Duas campanhas chamadas "Semana da Qualidade 2026" — uma publicada e outra
 * em rascunho — eram indistinguíveis numa lista só de nomes.
 */
export function rotuloCampanha(campanha: CampanhaResumo): string {
  return (
    `${campanha.nome} — ${ROTULO_STATUS_CAMPANHA[campanha.status]} — ` +
    `${formatarData(campanha.data_inicio)} a ${formatarData(campanha.data_fim)} (nº ${campanha.id})`
  )
}

/**
 * Moldura das telas do menu de gestão que trabalham sobre uma campanha.
 *
 * Mostra o seletor e só renderiza o conteúdo quando há campanha escolhida.
 */
export function ComCampanhaEmFoco({
  titulo,
  children,
}: {
  titulo: string
  children: (campanhaId: number) => ReactNode
}) {
  const foco = useCampanhaEmFoco()

  if (foco.carregando) return <Carregando texto="Carregando campanhas…" />
  if (foco.erro) return <Alerta tipo="erro">{mensagemDeErro(foco.erro)}</Alerta>

  if (foco.campanhas.length === 0) {
    return (
      <div className="space-y-6">
        <h1 className="text-2xl font-bold text-azul-900">{titulo}</h1>
        <Cartao>
          <p className="text-sm text-slate-600">
            Você ainda não gerencia nenhuma campanha. Crie uma para começar.
          </p>
          <div className="mt-4">
            <Link to="/gestao/campanhas">
              <Botao>Ir para Campanhas</Botao>
            </Link>
          </div>
        </Cartao>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <Cartao className="py-4">
        <Selecao
          rotulo="Campanha"
          value={foco.campanhaId ?? ''}
          onChange={(evento) => foco.definir(Number(evento.target.value))}
        >
          {foco.campanhas.map((campanha) => (
            <option key={campanha.id} value={campanha.id}>
              {rotuloCampanha(campanha)}
            </option>
          ))}
        </Selecao>
      </Cartao>
      {foco.campanhaId !== null && children(foco.campanhaId)}
    </div>
  )
}
