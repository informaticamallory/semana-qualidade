import { URL_BASE, obterTokenAcesso, renovarSessao } from './api'

/**
 * Cliente de Server-Sent Events.
 *
 * O `EventSource` nativo não envia cabeçalhos, e o token de acesso não pode
 * ir na URL — ele acabaria em logs de proxy e no histórico. Por isso o fluxo
 * é consumido com `fetch`, que aceita o `Authorization`.
 *
 * Reconecta sozinho com espera crescente, como pede a seção 14.5.
 */
export function escutarEventos(
  caminho: string,
  aoEvento: (dados: unknown) => void,
): () => void {
  const controlador = new AbortController()
  let encerrado = false
  let esperaMs = 1000

  async function conectar(): Promise<void> {
    if (encerrado) return

    try {
      let token = obterTokenAcesso()
      if (!token) {
        token = (await renovarSessao())?.access_token ?? null
      }

      const resposta = await fetch(`${URL_BASE}${caminho}`, {
        headers: {
          Accept: 'text/event-stream',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        credentials: 'include',
        signal: controlador.signal,
      })

      if (!resposta.ok || !resposta.body) {
        throw new Error(`Fluxo indisponível (${resposta.status})`)
      }

      esperaMs = 1000
      const leitor = resposta.body.getReader()
      const decodificador = new TextDecoder()
      let buffer = ''

      while (!encerrado) {
        const { done, value } = await leitor.read()
        if (done) break

        buffer += decodificador.decode(value, { stream: true })

        // Cada evento SSE termina em uma linha em branco.
        const blocos = buffer.split('\n\n')
        buffer = blocos.pop() ?? ''

        for (const bloco of blocos) {
          const linhaDados = bloco
            .split('\n')
            .find((linha) => linha.startsWith('data:'))
          if (!linhaDados) continue
          try {
            aoEvento(JSON.parse(linhaDados.slice(5).trim()))
          } catch {
            // Evento malformado não derruba a conexão.
          }
        }
      }
    } catch (falha) {
      if (encerrado || (falha as Error)?.name === 'AbortError') return
    }

    if (encerrado) return

    // Reconexão com espera crescente, até 30 segundos.
    await new Promise((resolver) => setTimeout(resolver, esperaMs))
    esperaMs = Math.min(esperaMs * 2, 30_000)
    void conectar()
  }

  void conectar()

  return () => {
    encerrado = true
    controlador.abort()
  }
}

export function escutarRanking(
  campanhaId: number,
  aoAtualizar: () => void,
): () => void {
  return escutarEventos(`/api/v1/campanhas/${campanhaId}/ranking/stream`, aoAtualizar)
}
