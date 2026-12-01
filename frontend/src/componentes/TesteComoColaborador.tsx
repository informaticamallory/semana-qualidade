import { useMutation, useQuery } from '@tanstack/react-query'
import { ArrowLeft, FlaskConical, RotateCcw, Send } from 'lucide-react'
import { useState } from 'react'
import {
  CampoResposta,
  respostaPreenchida,
  type ConteudoResposta,
} from '@/componentes/CampoResposta'
import { useJogoDeTeste } from '@/componentes/jogos/controle'
import { JogoDaEstacao, TIPOS_DE_JOGO } from '@/componentes/jogos/JogoDaEstacao'
import { ResultadoDaResposta } from '@/componentes/ResultadoDaResposta'
import { Alerta, Botao, Carregando, Cartao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { formatarPontos } from '@/lib/formato'
import type { QuestaoParticipante, ResultadoResposta } from '@/lib/tipos'

interface Props {
  campanhaId: number
  questaoId: number
  /** Posição na estação, quando o desafio inteiro é testado em sequência. */
  numero?: number
  total?: number
  aoFechar?: () => void
}

/**
 * "Testar como colaborador": a pergunta como o participante a vê, respondida
 * e corrigida de verdade, mas sem gravar nada.
 *
 * Usa os mesmos componentes do desafio real — o campo de resposta e o
 * resultado — e a mesma correção do servidor. A diferença é a rota
 * `/testar`, que não grava resposta nem lança ponto: o ranking não muda.
 */
export function TesteComoColaborador({ campanhaId, questaoId, numero, total, aoFechar }: Props) {
  const [conteudo, setConteudo] = useState<ConteudoResposta>({})
  const [resultado, setResultado] = useState<ResultadoResposta | null>(null)

  // A mesma estrutura entregue ao participante, sem gabarito.
  const questao = useQuery({
    queryKey: ['campanha', campanhaId, 'questao', questaoId, 'previa'],
    queryFn: async () =>
      (
        await api.get<QuestaoParticipante>(
          `/api/v1/campanhas/${campanhaId}/questoes/${questaoId}/previa`,
        )
      ).data,
  })

  const corrigir = useMutation({
    mutationFn: async () =>
      (
        await api.post<ResultadoResposta>(
          `/api/v1/campanhas/${campanhaId}/questoes/${questaoId}/testar`,
          { conteudo },
        )
      ).data,
    onSuccess: setResultado,
  })

  function testarDeNovo() {
    setConteudo({})
    setResultado(null)
    corrigir.reset()
  }

  if (questao.isPending) return <Carregando texto="Montando o teste…" />
  if (questao.isError) return <Alerta tipo="erro">{mensagemDeErro(questao.error)}</Alerta>

  const dados = questao.data

  if (TIPOS_DE_JOGO.has(dados.tipo)) {
    return (
      <Cartao className="border-2 border-dashed border-laranja-300">
        <p className="inline-flex items-center gap-2 rounded-full bg-laranja-500 px-3 py-1 text-[11px] font-bold uppercase tracking-wide text-azul-950">
          <FlaskConical className="h-3.5 w-3.5" aria-hidden />
          Testar como colaborador · {dados.titulo}
        </p>
        <p className="mt-2 text-xs text-slate-500">
          O jogo roda igual ao do participante, com as mesmas regras do servidor, mas nada é
          gravado: nenhuma partida, nenhum ponto, o ranking não muda.
        </p>
        <div className="mt-5">
          <TesteDeJogo campanhaId={campanhaId} questaoId={questaoId} />
        </div>
        {aoFechar && (
          <div className="mt-5">
            <Botao
              variante="sutil"
              onClick={aoFechar}
              iconeEsquerda={<ArrowLeft className="h-4 w-4" aria-hidden />}
            >
              Fechar o teste
            </Botao>
          </div>
        )}
      </Cartao>
    )
  }

  return (
    <Cartao className="border-2 border-dashed border-laranja-300">
      <p className="inline-flex items-center gap-2 rounded-full bg-laranja-500 px-3 py-1 text-[11px] font-bold uppercase tracking-wide text-azul-950">
        <FlaskConical className="h-3.5 w-3.5" aria-hidden />
        Testar como colaborador
      </p>
      <p className="mt-2 text-xs text-slate-500">
        Nada é gravado: nenhuma resposta fica registrada, nenhum ponto é lançado e o ranking
        não muda. A correção é a mesma do desafio real.
      </p>

      <div className="mt-5">
        {numero !== undefined && total !== undefined && (
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
            Pergunta {numero} de {total}
            {!dados.obrigatoria && ' · opcional'}
          </p>
        )}
        <h2 className="mt-1 text-lg font-bold text-azul-900">{dados.titulo}</h2>
        <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-slate-700">
          {dados.enunciado}
        </p>
        {dados.instrucoes && <p className="mt-2 text-xs text-slate-500">{dados.instrucoes}</p>}
        {Number(dados.pontuacao_maxima) > 0 && (
          <p className="mt-2 text-xs font-semibold text-laranja-700">
            Vale até {formatarPontos(dados.pontuacao_maxima)} pontos
          </p>
        )}
      </div>

      <div className="mt-5">
        {corrigir.isError && (
          <div className="mb-4">
            <Alerta tipo="erro">{mensagemDeErro(corrigir.error)}</Alerta>
          </div>
        )}

        {resultado ? (
          <ResultadoDaResposta questao={dados} resultado={resultado} simulacao />
        ) : (
          <CampoResposta
            questao={dados}
            valor={conteudo}
            aoMudar={setConteudo}
            desabilitado={corrigir.isPending}
          />
        )}
      </div>

      <div className="mt-5 flex flex-wrap items-center gap-3">
        {resultado ? (
          <Botao
            variante="contorno"
            onClick={testarDeNovo}
            iconeEsquerda={<RotateCcw className="h-4 w-4" aria-hidden />}
          >
            Testar de novo
          </Botao>
        ) : (
          <Botao
            variante="secundario"
            carregando={corrigir.isPending}
            disabled={!respostaPreenchida(dados, conteudo)}
            onClick={() => corrigir.mutate()}
            iconeEsquerda={<Send className="h-4 w-4" aria-hidden />}
          >
            Corrigir resposta
          </Botao>
        )}
        {aoFechar && (
          <Botao
            variante="sutil"
            onClick={aoFechar}
            iconeEsquerda={<ArrowLeft className="h-4 w-4" aria-hidden />}
          >
            Voltar ao editor
          </Botao>
        )}
      </div>
    </Cartao>
  )
}

/** Partida de teste de uma estação-jogo, sem gravação. */
function TesteDeJogo({ campanhaId, questaoId }: { campanhaId: number; questaoId: number }) {
  const controle = useJogoDeTeste(campanhaId, questaoId)

  if (controle.carregando) return <Carregando texto="Preparando o jogo…" />
  if (controle.erro && Object.keys(controle.jogo).length === 0) {
    return <Alerta tipo="erro">{controle.erro}</Alerta>
  }

  return (
    <div>
      <JogoDaEstacao controle={controle} />
      <div className="mt-5">
        <Botao
          variante="contorno"
          onClick={controle.recomecar}
          iconeEsquerda={<RotateCcw className="h-4 w-4" aria-hidden />}
        >
          Recomeçar o teste
        </Botao>
      </div>
    </div>
  )
}
