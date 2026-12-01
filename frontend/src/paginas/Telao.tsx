import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Maximize2, Medal, Radio } from 'lucide-react'
import { useEffect } from 'react'
import { useParams } from 'react-router-dom'
import { Avatar } from '@/componentes/Avatar'
import { Alerta, Botao, Carregando } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { formatarPontos } from '@/lib/formato'
import { escutarRanking } from '@/lib/tempoReal'
import type { TelaoSaida } from '@/lib/tipos'

const MEDALHAS: Record<number, string> = {
  1: 'text-amarelo-400',
  2: 'text-slate-300',
  3: 'text-laranja-400',
}

/**
 * Projeção do ranking para eventos (seção 16).
 *
 * Fora do layout do aplicativo: sem menu, sem barra inferior e sem dado
 * administrativo. Atualiza sozinha pelo fluxo de tempo real.
 */
export default function Telao() {
  const { campanhaId } = useParams<{ campanhaId: string }>()
  const id = Number(campanhaId)
  const clienteQuery = useQueryClient()

  const telao = useQuery({
    queryKey: ['telao', id],
    queryFn: async () =>
      (await api.get<TelaoSaida>(`/api/v1/campanhas/${id}/ranking/telao`)).data,
  })

  useEffect(() => {
    const parar = escutarRanking(id, () => {
      void clienteQuery.invalidateQueries({ queryKey: ['telao', id] })
    })
    return parar
  }, [id, clienteQuery])

  async function telaCheia() {
    try {
      if (document.fullscreenElement) {
        await document.exitFullscreen()
      } else {
        await document.documentElement.requestFullscreen()
      }
    } catch {
      // Alguns navegadores exigem gesto direto; o botão já é um.
    }
  }

  if (telao.isPending) {
    return (
      <div className="min-h-dvh bg-azul-950">
        <Carregando texto="Carregando o telão…" />
      </div>
    )
  }

  if (telao.isError) {
    return (
      <div className="min-h-dvh bg-slate-50 p-8">
        <Alerta tipo="erro">{mensagemDeErro(telao.error)}</Alerta>
      </div>
    )
  }

  const dados = telao.data
  // Os degraus mostram o primeiro de cada uma das três primeiras colocações;
  // o restante do pódio configurado (e empates) aparece logo abaixo.
  const nosDegraus = new Set(
    [1, 2, 3]
      .map((posicao) => dados.podio.find((item) => item.posicao === posicao))
      .filter((linha) => linha !== undefined),
  )
  const foraDosDegraus = dados.podio.filter((linha) => !nosDegraus.has(linha))

  return (
    <div
      className="min-h-dvh text-white"
      style={{
        background: `linear-gradient(160deg, ${dados.cor_primaria} 0%, #0E1830 100%)`,
      }}
    >
      <div className="mx-auto max-w-7xl px-6 py-8">
        <header className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-sm font-bold uppercase tracking-[0.2em] text-amarelo-400">
              {dados.hashtag ?? '#SDQ26'}
            </p>
            <h1 className="mt-1 text-4xl font-titulo font-bold sm:text-5xl">{dados.campanha}</h1>
            {dados.tema && (
              <p
                className="mt-2 text-xl font-bold sm:text-2xl"
                style={{ color: dados.cor_secundaria }}
              >
                {dados.tema}
              </p>
            )}
            {dados.subtitulo && (
              <p className="mt-1 text-base text-white/70">{dados.subtitulo}</p>
            )}
          </div>

          <div className="flex items-center gap-3">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1 text-xs font-semibold">
              <Radio className="h-3.5 w-3.5 animate-pulse text-emerald-300" aria-hidden />
              {dados.homologado ? 'Resultado final' : 'Classificação provisória'}
            </span>
            <Botao
              variante="sutil"
              onClick={telaCheia}
              className="text-white hover:bg-white/10"
              iconeEsquerda={<Maximize2 className="h-4 w-4" aria-hidden />}
            >
              Tela cheia
            </Botao>
          </div>
        </header>

        {/* Pódio ----------------------------------------------------- */}
        <section className="mt-10" aria-label="Pódio">
          <ol className="flex items-end justify-center gap-6 sm:gap-12">
            {[2, 1, 3].map((posicao) => {
              const linha = dados.podio.find((item) => item.posicao === posicao)
              if (!linha) return null

              const destaque = posicao === 1
              return (
                <li
                  key={posicao}
                  style={{ order: [2, 1, 3].indexOf(posicao) }}
                  className="flex min-w-0 flex-1 flex-col items-center text-center"
                >
                  <Avatar
                    nome={linha.participante.nome_completo}
                    fotoUrl={linha.participante.foto_url}
                    tamanho={destaque ? 'g' : 'm'}
                    className="border-4 border-white/30"
                  />
                  <Medal
                    className={`mt-3 ${destaque ? 'h-10 w-10' : 'h-8 w-8'} ${MEDALHAS[posicao]}`}
                    aria-hidden
                  />
                  <p
                    className={`mt-2 w-full truncate font-bold ${
                      destaque ? 'text-2xl' : 'text-lg'
                    }`}
                  >
                    {linha.participante.nome_completo}
                  </p>
                  {linha.participante.setor && (
                    <p className="w-full truncate text-sm text-white/60">
                      {linha.participante.setor}
                    </p>
                  )}
                  <p
                    className={`mt-1 font-titulo font-bold ${destaque ? 'text-4xl' : 'text-2xl'}`}
                    style={{ color: dados.cor_secundaria }}
                  >
                    {formatarPontos(linha.pontos)}
                  </p>
                  <div
                    className={`mt-3 flex w-full items-center justify-center rounded-t-2xl bg-white/10 ${
                      destaque ? 'h-32' : posicao === 2 ? 'h-24' : 'h-16'
                    }`}
                  >
                    <span className="text-5xl font-titulo font-bold text-amarelo-400">
                      {posicao}º
                    </span>
                  </div>
                </li>
              )
            })}
          </ol>
        </section>

        {/* Demais posições do pódio (4º em diante e empates) ---------- */}
        {foraDosDegraus.length > 0 && (
          <section className="mt-10" aria-label="Demais posições do pódio">
            <ol className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {foraDosDegraus.map((linha) => (
                <li
                  key={linha.participante.id}
                  className="flex items-center gap-3 rounded-2xl bg-white/10 px-4 py-3"
                >
                  <span className="w-12 shrink-0 text-center text-3xl font-titulo font-bold text-amarelo-400">
                    {linha.posicao}º
                  </span>
                  <Avatar
                    nome={linha.participante.nome_completo}
                    fotoUrl={linha.participante.foto_url}
                    tamanho="m"
                    className="border-2 border-white/30"
                  />
                  <span className="min-w-0 flex-1 truncate text-lg font-bold">
                    {linha.participante.nome_completo}
                  </span>
                  <span
                    className="shrink-0 text-xl font-titulo font-bold"
                    style={{ color: dados.cor_secundaria }}
                  >
                    {formatarPontos(linha.pontos)}
                  </span>
                </li>
              ))}
            </ol>
          </section>
        )}

        {/* Demais colocados ------------------------------------------ */}
        {dados.demais.length > 0 && (
          <section className="mt-12" aria-label="Demais colocados">
            <ol className="grid gap-x-10 gap-y-1 sm:grid-cols-2">
              {dados.demais.map((linha) => (
                <li
                  key={linha.participante.id}
                  className="flex items-center gap-4 border-b border-white/10 py-2.5"
                >
                  <span className="w-12 shrink-0 text-right text-xl font-bold text-amarelo-400">
                    {linha.posicao}º
                  </span>
                  <Avatar
                    nome={linha.participante.nome_completo}
                    fotoUrl={linha.participante.foto_url}
                    tamanho="p"
                  />
                  <span className="min-w-0 flex-1 truncate text-lg font-semibold">
                    {linha.participante.nome_completo}
                  </span>
                  {linha.participante.setor && (
                    <span className="hidden truncate text-sm text-white/60 sm:inline">
                      {linha.participante.setor}
                    </span>
                  )}
                  <span className="w-24 shrink-0 text-right text-xl font-bold">
                    {formatarPontos(linha.pontos)}
                  </span>
                </li>
              ))}
            </ol>
          </section>
        )}

        <footer className="mt-10 text-center text-sm text-white/50">
          {dados.total_participantes} participantes · Mallory
        </footer>
      </div>
    </div>
  )
}
