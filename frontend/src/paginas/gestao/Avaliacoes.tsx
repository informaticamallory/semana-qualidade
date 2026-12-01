import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Clock, Inbox } from 'lucide-react'
import { useState } from 'react'
import { Avatar } from '@/componentes/Avatar'
import { Alerta, Botao, Campo, Carregando, Cartao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { formatarDataHora, formatarPontos } from '@/lib/formato'
import type { RespostaPendente, ResultadoAvaliacao } from '@/lib/tipos'

/**
 * Respostas abertas aguardando nota — a aba "A avaliar" de Respostas.
 *
 * Respostas descritivas não recebem nota automática: quem avalia é a gestão.
 */
export function ListaAvaliacoes({ campanhaId }: { campanhaId: number }) {
  const clienteQuery = useQueryClient()
  const [aviso, setAviso] = useState<string | null>(null)
  const [erro, setErro] = useState<string | null>(null)

  const pendentes = useQuery({
    queryKey: ['campanha', campanhaId, 'pendentes'],
    queryFn: async () =>
      (
        await api.get<RespostaPendente[]>(
          `/api/v1/campanhas/${campanhaId}/pontuacao/pendentes`,
        )
      ).data,
  })

  return (
    <div className="space-y-4">
      {aviso && <Alerta tipo="sucesso">{aviso}</Alerta>}
      {erro && <Alerta tipo="erro">{erro}</Alerta>}

      {pendentes.isPending ? (
        <Carregando texto="Carregando respostas…" />
      ) : pendentes.isError ? (
        <Alerta tipo="erro">{mensagemDeErro(pendentes.error)}</Alerta>
      ) : pendentes.data.length === 0 ? (
        <Cartao>
          <div className="flex flex-col items-center gap-3 py-8 text-center">
            <Inbox className="h-10 w-10 text-slate-300" aria-hidden />
            <p className="text-sm text-slate-500">Nenhuma resposta aguardando nota.</p>
          </div>
        </Cartao>
      ) : (
        pendentes.data.map((pendente) => (
          <CartaoAvaliacao
            key={pendente.resposta_id}
            campanhaId={campanhaId}
            pendente={pendente}
            aoAvaliar={(resultado) => {
              setErro(null)
              setAviso(resultado.mensagem)
              void clienteQuery.invalidateQueries({ queryKey: ['campanha', campanhaId] })
            }}
            aoFalhar={(mensagem) => {
              setAviso(null)
              setErro(mensagem)
            }}
          />
        ))
      )}
    </div>
  )
}

// --------------------------------------------------------------------------
interface CartaoProps {
  campanhaId: number
  pendente: RespostaPendente
  aoAvaliar: (resultado: ResultadoAvaliacao) => void
  aoFalhar: (mensagem: string) => void
}

function CartaoAvaliacao({ campanhaId, pendente, aoAvaliar, aoFalhar }: CartaoProps) {
  const [nota, setNota] = useState('')
  const [feedback, setFeedback] = useState('')

  const avaliar = useMutation({
    mutationFn: async () => {
      const resposta = await api.post<ResultadoAvaliacao>(
        `/api/v1/campanhas/${campanhaId}/pontuacao/respostas/${pendente.resposta_id}/avaliar`,
        { nota, feedback: feedback || null },
      )
      return resposta.data
    },
    onSuccess: aoAvaliar,
    onError: (falha) => aoFalhar(mensagemDeErro(falha)),
  })

  const notaNumero = Number(nota)
  const valida =
    nota !== '' &&
    Number.isFinite(notaNumero) &&
    notaNumero >= 0 &&
    notaNumero <= Number(pendente.pontuacao_maxima)

  // Prévia do que o participante vai receber depois da regra de atraso.
  const previsto = valida
    ? (notaNumero * Number(pendente.fator_reducao)).toFixed(2)
    : null

  return (
    <Cartao>
      <div className="flex flex-wrap items-center gap-3">
        <Avatar
          nome={pendente.participante.nome_completo}
          fotoUrl={pendente.participante.foto_url}
          tamanho="p"
        />
        <div className="min-w-0 flex-1">
          <p className="truncate font-semibold text-slate-800">
            {pendente.participante.nome_completo}
          </p>
          <p className="truncate text-xs text-slate-500">
            {pendente.participante.matricula}
            {pendente.participante.setor && ` · ${pendente.participante.setor.nome}`}
            {pendente.participante.turno && ` · ${pendente.participante.turno.nome}`}
          </p>
        </div>

        {/* Só quando o atraso de fato reduz os pontos (campanha com desconto). */}
        {pendente.dias_atraso > 0 && Number(pendente.percentual_disponivel) < 100 && (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-amarelo-400/20 px-2.5 py-1 text-[11px] font-semibold text-laranja-700">
            <Clock className="h-3 w-3" aria-hidden />
            {pendente.dias_atraso} dia(s) · recebe {pendente.percentual_disponivel}%
          </span>
        )}
      </div>

      <div className="mt-4 rounded-xl bg-slate-50 p-4">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
          {pendente.estacao && `${pendente.estacao} · `}
          {pendente.questao}
        </p>
        <p className="mt-1 text-xs text-slate-500">{pendente.enunciado}</p>
        <p className="mt-3 whitespace-pre-line text-sm leading-relaxed text-slate-800">
          {pendente.texto}
        </p>
        <p className="mt-3 text-xs text-slate-400">
          Enviada em {formatarDataHora(pendente.enviado_em)}
        </p>
      </div>

      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <Campo
          rotulo={`Nota (0 a ${formatarPontos(pendente.pontuacao_maxima)})`}
          type="number"
          min={0}
          max={Number(pendente.pontuacao_maxima)}
          step="0.01"
          value={nota}
          onChange={(e) => setNota(e.target.value)}
          auxiliar={
            previsto !== null && Number(pendente.percentual_disponivel) < 100
              ? `O participante receberá ${formatarPontos(previsto)} pontos após a redução.`
              : undefined
          }
          erro={
            nota !== '' && !valida
              ? `Informe um valor entre 0 e ${formatarPontos(pendente.pontuacao_maxima)}.`
              : undefined
          }
        />
        <Campo
          rotulo="Devolutiva ao colaborador (opcional)"
          value={feedback}
          onChange={(e) => setFeedback(e.target.value)}
        />
      </div>

      <div className="mt-4">
        <Botao
          variante="secundario"
          carregando={avaliar.isPending}
          disabled={!valida}
          onClick={() => avaliar.mutate()}
          iconeEsquerda={<Check className="h-4 w-4" aria-hidden />}
        >
          Confirmar avaliação
        </Botao>
      </div>
    </Cartao>
  )
}
