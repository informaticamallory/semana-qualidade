import { useMutation, useQuery } from '@tanstack/react-query'
import { Archive, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Modal } from '@/componentes/Modal'
import { Alerta, Botao, Campo, Carregando } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { formatarData } from '@/lib/formato'
import { ROTULO_STATUS_CAMPANHA } from '@/lib/rotulos'
import type { CampanhaResumo, ExclusaoCampanha, Mensagem } from '@/lib/tipos'

/**
 * Exclusão de campanha com as travas do servidor à vista.
 *
 * Antes de pedir confirmação, consulta o que impede a exclusão: campanha
 * publicada ou com participação registrada não é excluída — o caminho seguro
 * é encerrar e arquivar. Sem impedimento, exige digitar o nome exato.
 */
export function ExcluirCampanha({
  campanha,
  aoConcluir,
  aoFechar,
}: {
  campanha: CampanhaResumo
  aoConcluir: (mensagem: string, resultado: 'excluida' | 'arquivada') => void
  aoFechar: () => void
}) {
  const [confirmacao, setConfirmacao] = useState('')
  const [erro, setErro] = useState<string | null>(null)

  const conferencia = useQuery({
    queryKey: ['campanha', campanha.id, 'exclusao'],
    queryFn: async () =>
      (await api.get<ExclusaoCampanha>(`/api/v1/campanhas/${campanha.id}/exclusao`)).data,
    staleTime: 0,
  })

  const excluir = useMutation({
    mutationFn: async () =>
      (
        await api.delete<Mensagem>(`/api/v1/campanhas/${campanha.id}`, {
          params: { confirmacao },
        })
      ).data,
    onSuccess: (dados) => aoConcluir(dados.mensagem, 'excluida'),
    onError: (falha) => setErro(mensagemDeErro(falha)),
  })

  const arquivar = useMutation({
    mutationFn: async () =>
      (await api.post<Mensagem>(`/api/v1/campanhas/${campanha.id}/arquivar`)).data,
    onSuccess: (dados) => aoConcluir(dados.mensagem, 'arquivada'),
    onError: (falha) => setErro(mensagemDeErro(falha)),
  })

  const nomeConfere = confirmacao.trim() === campanha.nome.trim()
  const podeArquivar = campanha.status === 'RASCUNHO' || campanha.status === 'ENCERRADA'

  return (
    <Modal titulo="Excluir campanha" aoFechar={aoFechar}>
      <div className="space-y-4 text-sm text-slate-700">
        <div className="rounded-xl bg-slate-50 p-3">
          <p className="font-semibold text-slate-800">{campanha.nome}</p>
          <p className="text-xs text-slate-500">
            nº {campanha.id} · {ROTULO_STATUS_CAMPANHA[campanha.status]} ·{' '}
            {formatarData(campanha.data_inicio)} a {formatarData(campanha.data_fim)}
          </p>
        </div>

        {erro && <Alerta tipo="erro">{erro}</Alerta>}

        {conferencia.isPending ? (
          <Carregando texto="Conferindo o que a exclusão apagaria…" />
        ) : conferencia.isError ? (
          <Alerta tipo="erro">{mensagemDeErro(conferencia.error)}</Alerta>
        ) : !conferencia.data.pode_excluir ? (
          <>
            <Alerta tipo="info" titulo="Esta campanha não pode ser excluída">
              {conferencia.data.motivo}
            </Alerta>
            {Object.keys(conferencia.data.participacao).length > 0 && (
              <ul className="space-y-1">
                {Object.entries(conferencia.data.participacao).map(([nome, total]) => (
                  <li key={nome} className="rounded-lg bg-amarelo-400/15 px-3 py-1.5">
                    {total} {nome}
                  </li>
                ))}
              </ul>
            )}
            <div className="flex flex-wrap justify-end gap-2">
              <Botao variante="sutil" onClick={aoFechar}>
                Fechar
              </Botao>
              {podeArquivar && (
                <Botao
                  variante="secundario"
                  carregando={arquivar.isPending}
                  onClick={() => arquivar.mutate()}
                  iconeEsquerda={<Archive className="h-4 w-4" aria-hidden />}
                >
                  Arquivar campanha
                </Botao>
              )}
            </div>
          </>
        ) : (
          <>
            <Alerta tipo="erro">
              A exclusão é definitiva: estações, calendário e perguntas desta campanha serão
              apagados. A operação fica registrada no histórico administrativo.
            </Alerta>
            <Campo
              rotulo="Para confirmar, digite o nome da campanha"
              value={confirmacao}
              onChange={(evento) => setConfirmacao(evento.target.value)}
              placeholder={campanha.nome}
              autoComplete="off"
            />
            <div className="flex flex-wrap justify-end gap-2">
              <Botao variante="sutil" onClick={aoFechar}>
                Cancelar
              </Botao>
              <Botao
                disabled={!nomeConfere}
                carregando={excluir.isPending}
                onClick={() => excluir.mutate()}
                className="!bg-red-600 hover:!bg-red-800"
                iconeEsquerda={<Trash2 className="h-4 w-4" aria-hidden />}
              >
                Excluir definitivamente
              </Botao>
            </div>
          </>
        )}
      </div>
    </Modal>
  )
}
