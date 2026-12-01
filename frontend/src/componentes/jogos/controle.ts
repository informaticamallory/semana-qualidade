import { useEffect, useRef, useState } from 'react'
import { api, mensagemDeErro } from '@/lib/api'
import type { JogadaSaida } from '@/lib/tipos'

/** Parte visível de um jogo, como o servidor a manda. */
export type Visivel = Record<string, unknown>

export interface RespostaDaJogada {
  retorno: Record<string, unknown> | null
  jogo: Visivel
  encerrada: boolean
  pontos?: string | null
}

/**
 * O que um jogo precisa para funcionar: o estado visível e um jeito de jogar.
 * O participante joga pela partida dele; a gestão, pelo teste sem gravação.
 * O componente do jogo não sabe a diferença.
 */
export interface ControleDoJogo {
  jogo: Visivel
  jogar: (acao: Record<string, unknown>) => Promise<RespostaDaJogada | null>
  enviando: boolean
  erro: string | null
  /** Teste da gestão: nada é gravado. */
  teste?: boolean
}

export function useJogoDaEstacao(
  estacaoId: number,
  inicial: Visivel,
  aoTerminar: (resultado: JogadaSaida) => void,
): ControleDoJogo {
  const [jogo, setJogo] = useState<Visivel>(inicial)
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)

  async function jogar(acao: Record<string, unknown>) {
    setEnviando(true)
    setErro(null)
    try {
      const resposta = (
        await api.post<JogadaSaida>(`/api/v1/jornada/estacoes/${estacaoId}/jogada`, { acao })
      ).data
      setJogo(resposta.jogo)
      if (resposta.encerrada) aoTerminar(resposta)
      return resposta
    } catch (falha) {
      setErro(mensagemDeErro(falha))
      return null
    } finally {
      setEnviando(false)
    }
  }

  return { jogo, jogar, enviando, erro }
}

interface RespostaDoTeste {
  estado: Record<string, unknown>
  jogo: Visivel
  retorno: Record<string, unknown> | null
  terminou: boolean
  pontos: string | null
}

/** "Testar como colaborador" de uma estação-jogo: nada vai para o banco. */
export function useJogoDeTeste(
  campanhaId: number,
  questaoId: number,
): ControleDoJogo & { carregando: boolean; recomecar: () => void } {
  const estado = useRef<Record<string, unknown> | null>(null)
  const [jogo, setJogo] = useState<Visivel | null>(null)
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const [rodada, setRodada] = useState(0)
  const url = `/api/v1/campanhas/${campanhaId}/questoes/${questaoId}/testar-jogo`

  useEffect(() => {
    let ativo = true
    estado.current = null
    setJogo(null)
    api
      .post<RespostaDoTeste>(url, {})
      .then(({ data }) => {
        if (!ativo) return
        estado.current = data.estado
        setJogo(data.jogo)
      })
      .catch((falha) => ativo && setErro(mensagemDeErro(falha)))
    return () => {
      ativo = false
    }
  }, [url, rodada])

  async function jogar(acao: Record<string, unknown>) {
    setEnviando(true)
    setErro(null)
    try {
      const { data } = await api.post<RespostaDoTeste>(url, { estado: estado.current, acao })
      estado.current = data.estado
      setJogo(data.jogo)
      return { retorno: data.retorno, jogo: data.jogo, encerrada: data.terminou, pontos: data.pontos }
    } catch (falha) {
      setErro(mensagemDeErro(falha))
      return null
    } finally {
      setEnviando(false)
    }
  }

  return {
    jogo: jogo ?? {},
    jogar,
    enviando,
    erro,
    teste: true,
    carregando: jogo === null && erro === null,
    recomecar: () => setRodada((atual) => atual + 1),
  }
}

/** Mensagem curta de retorno de uma jogada, com o tom certo. */
export interface Aviso {
  tom: 'ok' | 'erro' | 'neutro'
  titulo: string
  texto?: string
}

// A caixa de retorno das estações (.fb e .msg do pacote): fundo neutro, verde
// ou vermelho claro, com o título (o <b> de dentro) na cor do resultado.
export const TOM_AVISO: Record<Aviso['tom'], string> = {
  ok: 'border-transparent bg-emerald-50 text-slate-900 [&>b]:text-emerald-700',
  erro: 'border-transparent bg-red-50 text-slate-900 [&>b]:text-red-700',
  neutro: 'border-transparent bg-slate-50 text-slate-700 [&>b]:text-slate-900',
}
