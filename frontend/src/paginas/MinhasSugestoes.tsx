import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Clock, Lightbulb, Star } from 'lucide-react'
import { useState } from 'react'
import { EscolherAnexo, problemaDoAnexo, VerAnexo } from '@/componentes/AnexoDaIdeia'
import { FormularioSugestao } from '@/componentes/FormularioSugestao'
import { Alerta, Carregando, Cartao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { formatarDataHora, formatarPontos } from '@/lib/formato'
import { ROTULO_STATUS_SUGESTAO, TOM_STATUS_SUGESTAO } from '@/lib/rotulos'
import type { BeneficioDisponivel, MinhaSugestao } from '@/lib/tipos'

export default function MinhasSugestoes() {
  const sugestoes = useQuery({
    queryKey: ['minhas-sugestoes'],
    queryFn: async () =>
      (await api.get<MinhaSugestao[]>('/api/v1/jornada/sugestoes')).data,
    retry: (tentativas, erro) =>
      axios.isAxiosError(erro) && erro.response?.status === 404 ? false : tentativas < 1,
  })

  const beneficios = useQuery({
    queryKey: ['beneficios-sugestao'],
    queryFn: async () =>
      (await api.get<BeneficioDisponivel[]>('/api/v1/jornada/sugestoes/beneficios')).data,
    staleTime: 10 * 60 * 1000,
  })

  const rotuloBeneficio = (codigo: string) =>
    beneficios.data?.find((item) => item.codigo === codigo)?.rotulo ?? codigo

  if (sugestoes.isPending) return <Carregando texto="Carregando suas ideias…" />

  if (sugestoes.isError) {
    const semCampanha =
      axios.isAxiosError(sugestoes.error) && sugestoes.error.response?.status === 404
    return (
      <Alerta tipo={semCampanha ? 'info' : 'erro'}>{mensagemDeErro(sugestoes.error)}</Alerta>
    )
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-azul-900">Ideias de melhoria</h1>

      <FormularioSugestao jaEnviou={sugestoes.data.length > 0} />

      {sugestoes.data.length > 0 && (
        <Cartao>
          <h2 className="text-lg font-bold text-azul-900">Suas ideias</h2>

          <ul className="mt-4 space-y-4">
            {sugestoes.data.map((sugestao) => (
              <li key={sugestao.id} className="rounded-xl border border-slate-200 p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ${
                      TOM_STATUS_SUGESTAO[sugestao.status]
                    }`}
                  >
                    {ROTULO_STATUS_SUGESTAO[sugestao.status]}
                  </span>

                  {sugestao.destaque && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-amarelo-400/30 px-2.5 py-1 text-[11px] font-semibold text-laranja-700">
                      <Star className="h-3 w-3" aria-hidden />
                      Ideia em destaque
                    </span>
                  )}

                  {!sugestao.pontuavel && (
                    <span className="rounded-full bg-slate-100 px-2.5 py-1 text-[11px] font-semibold text-slate-500">
                      Não pontuável
                    </span>
                  )}

                  <span className="ml-auto text-xs text-slate-400">
                    {formatarDataHora(sugestao.enviado_em)}
                  </span>
                </div>

                <p className="mt-3 whitespace-pre-line text-sm leading-relaxed text-slate-700">
                  {sugestao.descricao}
                </p>

                <ul className="mt-3 flex flex-wrap gap-2">
                  {sugestao.beneficios.map((codigo) => (
                    <li
                      key={codigo}
                      className="inline-flex items-center gap-1.5 rounded-full bg-azul-50 px-2.5 py-1 text-[11px] font-semibold text-azul-900"
                    >
                      <Lightbulb className="h-3 w-3" aria-hidden />
                      {rotuloBeneficio(codigo)}
                    </li>
                  ))}
                </ul>

                {sugestao.anexo && (
                  <div className="mt-3">
                    <VerAnexo anexo={sugestao.anexo} />
                  </div>
                )}
                {!sugestao.avaliado_em && (
                  <div className="mt-3">
                    <AnexarDepois sugestao={sugestao} />
                  </div>
                )}

                {sugestao.dias_atraso > 0 && (
                  <p className="mt-3 inline-flex items-center gap-1.5 text-xs text-laranja-700">
                    <Clock className="h-3.5 w-3.5" aria-hidden />
                    Enviada com {sugestao.dias_atraso} dia(s) de atraso.
                  </p>
                )}

                {sugestao.avaliado_em ? (
                  <div className="mt-4 rounded-xl bg-emerald-50 p-4">
                    <p className="text-sm font-semibold text-emerald-800">
                      {sugestao.pontuavel
                        ? `${formatarPontos(sugestao.pontuacao_final)} ponto(s) creditado(s)`
                        : 'Avaliada (sem pontos: não é a sua primeira ideia)'}
                    </p>
                    {sugestao.pontuavel && sugestao.dias_atraso > 0 && (
                      <p className="mt-0.5 text-xs text-emerald-700">
                        Nota do gestor: {formatarPontos(sugestao.nota_original)} ·{' '}
                        {sugestao.dias_atraso} dia(s) de atraso.
                      </p>
                    )}
                    {sugestao.justificativa && (
                      <p className="mt-2 text-sm text-slate-700">{sugestao.justificativa}</p>
                    )}
                  </div>
                ) : (
                  <p className="mt-4 rounded-xl bg-azul-50 px-4 py-3 text-sm text-azul-900">
                    Aguardando avaliação da gestão da qualidade. Os pontos entram no ranking
                    depois dessa confirmação.
                  </p>
                )}
              </li>
            ))}
          </ul>
        </Cartao>
      )}
    </div>
  )
}

/**
 * Anexar (ou trocar) a imagem ou o PDF de uma ideia já enviada, enquanto ela
 * não foi avaliada. Serve para quem mandou a ideia antes de existir o anexo
 * e para quando o anexo falhou no envio.
 */
function AnexarDepois({ sugestao }: { sugestao: MinhaSugestao }) {
  const clienteQuery = useQueryClient()
  const [erro, setErro] = useState<string | null>(null)
  const anexar = useMutation({
    mutationFn: async (arquivo: File) => {
      const formulario = new FormData()
      formulario.append('arquivo', arquivo)
      return (
        await api.post<MinhaSugestao>(`/api/v1/jornada/sugestoes/${sugestao.id}/anexo`, formulario)
      ).data
    },
    onSuccess: () => {
      setErro(null)
      void clienteQuery.invalidateQueries({ queryKey: ['minhas-sugestoes'] })
    },
    onError: (falha) => setErro(mensagemDeErro(falha)),
  })

  return (
    <div>
      <EscolherAnexo
        arquivo={null}
        rotulo={
          anexar.isPending
            ? 'Enviando…'
            : sugestao.anexo
              ? 'Trocar o anexo'
              : 'Anexar imagem ou PDF'
        }
        desabilitado={anexar.isPending}
        aoEscolher={(arquivo) => {
          if (!arquivo) return
          const problema = problemaDoAnexo(arquivo)
          if (problema) {
            setErro(problema)
            return
          }
          anexar.mutate(arquivo)
        }}
      />
      {erro && <p className="mt-1 text-xs text-red-700">{erro}</p>}
    </div>
  )
}
