import { CheckCircle2, Clock, HelpCircle, Lightbulb, XCircle } from 'lucide-react'
import { urlArquivo } from '@/lib/api'
import { formatarDataHora, formatarPontos } from '@/lib/formato'
import type { PontoRevelado, QuestaoParticipante, ResultadoResposta } from '@/lib/tipos'

interface Props {
  questao: QuestaoParticipante
  resultado: ResultadoResposta
  /** Modo "Testar como colaborador": nada foi gravado, então nada foi "registrado". */
  simulacao?: boolean
}

/**
 * Feedback mostrado **depois** do envio.
 *
 * Aqui o gabarito pode aparecer: a resposta já foi registrada e não pode mais
 * ser alterada.
 */
export function ResultadoDaResposta({ questao, resultado, simulacao = false }: Props) {
  if (resultado.resultado_oculto) {
    // Resultado só depois do fechamento: nada de certo/errado nem pontos.
    return (
      <div className="rounded-xl border border-azul-200 bg-azul-50 p-5">
        <div className="flex items-start gap-3">
          <Clock className="mt-0.5 h-6 w-6 shrink-0 text-azul-900" aria-hidden />
          <div className="min-w-0 flex-1">
            <p className="font-bold text-azul-900">Resposta registrada</p>
            <p className="mt-1 text-sm leading-relaxed text-slate-700">
              O resultado e a explicação aparecem quando a estação fechar
              {resultado.resultado_em ? `, em ${formatarDataHora(resultado.resultado_em)}` : ''}.
            </p>
          </div>
        </div>
      </div>
    )
  }

  const pendente = resultado.avaliacao_pendente
  const acertou = resultado.correta === true

  // A caixa de retorno das estações (.fb): verde para o certo, vermelho claro
  // para o errado, com o título na cor do resultado.
  const tom = pendente
    ? 'border-azul-200 bg-azul-50'
    : acertou
      ? 'border-transparent bg-emerald-50'
      : 'border-transparent bg-red-50'

  const Icone = pendente ? HelpCircle : acertou ? CheckCircle2 : XCircle
  const corIcone = pendente
    ? 'text-azul-900'
    : acertou
      ? 'text-emerald-700'
      : 'text-red-700'

  const titulo = simulacao
    ? pendente
      ? 'No desafio real, iria para a avaliação do gestor'
      : acertou
        ? 'Resposta correta (teste — nada foi gravado)'
        : 'Resultado do teste — nada foi gravado'
    : pendente
      ? 'Resposta registrada'
      : acertou
        ? 'Resposta correta'
        : 'Resposta registrada'

  // Sem desconto por atraso (regra da SDQ26), não há redução a explicar.
  const houveReducao =
    resultado.dias_atraso > 0 &&
    Number(resultado.pontuacao_final) < Number(resultado.pontuacao_bruta)

  return (
    <div className={`rounded-xl border p-5 ${tom}`}>
      <div className="flex items-start gap-3">
        <Icone className={`mt-0.5 h-6 w-6 shrink-0 ${corIcone}`} aria-hidden />
        <div className="min-w-0 flex-1">
          <p className={`font-bold ${corIcone}`}>{titulo}</p>

          {!pendente && (
            <p className="mt-1 text-sm text-slate-900">
              <strong>{formatarPontos(resultado.pontuacao_final)}</strong> de{' '}
              {formatarPontos(resultado.pontuacao_maxima)} pontos
            </p>
          )}

          {houveReducao && !pendente && (
            <p className="mt-2 inline-flex items-start gap-2 rounded-lg bg-white/70 px-3 py-2 text-xs text-slate-700">
              <Clock className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
              <span>
                {resultado.dias_atraso} dia(s) de atraso: você acertou{' '}
                {formatarPontos(resultado.pontuacao_bruta)} pontos e recebeu{' '}
                {formatarPontos(resultado.pontuacao_final)} depois da redução.
              </span>
            </p>
          )}

          {resultado.feedback && (
            <p className="mt-3 text-sm leading-relaxed text-slate-700">{resultado.feedback}</p>
          )}

          {resultado.explicacao && (
            <p className="mt-3 inline-flex items-start gap-2 rounded-lg bg-white/70 px-3 py-2 text-sm text-slate-700">
              <Lightbulb className="mt-0.5 h-4 w-4 shrink-0 text-amarelo-500" aria-hidden />
              {resultado.explicacao}
            </p>
          )}

          <DetalhePorTipo questao={questao} resultado={resultado} />
        </div>
      </div>
    </div>
  )
}

function DetalhePorTipo({ questao, resultado }: Props) {
  const detalhe = resultado.detalhe ?? {}

  if (questao.tipo === 'ENCONTRE_ERROS') {
    const encontrados = (detalhe.encontrados as PontoRevelado[]) ?? []
    const perdidos = (detalhe.nao_encontrados as PontoRevelado[]) ?? []
    const imagem = urlArquivo(questao.imagem_url)

    return (
      <div className="mt-4 space-y-3">
        <p className="text-sm font-semibold text-slate-700">
          {encontrados.length} de {encontrados.length + perdidos.length} ponto(s)
          encontrado(s)
        </p>

        {imagem && (
          <div className="relative inline-block max-w-full overflow-hidden rounded-xl border border-slate-200">
            <img src={imagem} alt="Imagem do desafio com os pontos revelados" className="block w-full" />
            {[...encontrados, ...perdidos].map((ponto, indice) => {
              const achou = indice < encontrados.length
              return (
                <span
                  key={`${ponto.ordem}-${indice}`}
                  style={{ left: `${ponto.x * 100}%`, top: `${ponto.y * 100}%` }}
                  className={`absolute flex h-9 w-9 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full border-4 text-xs font-bold text-white ${
                    achou
                      ? 'border-emerald-500 bg-emerald-500/40'
                      : 'border-red-500 bg-red-500/40'
                  }`}
                  aria-hidden
                >
                  {ponto.ordem}
                </span>
              )
            })}
          </div>
        )}

        <ul className="space-y-2">
          {encontrados.map((ponto) => (
            <li
              key={`ok-${ponto.ordem}`}
              className="flex gap-2 rounded-lg bg-white/70 px-3 py-2 text-sm"
            >
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" aria-hidden />
              <span>
                <strong className="text-slate-800">{ponto.rotulo}</strong>
                {ponto.explicacao && (
                  <span className="mt-0.5 block text-slate-600">{ponto.explicacao}</span>
                )}
              </span>
            </li>
          ))}
          {perdidos.map((ponto) => (
            <li
              key={`faltou-${ponto.ordem}`}
              className="flex gap-2 rounded-lg bg-white/70 px-3 py-2 text-sm"
            >
              <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-500" aria-hidden />
              <span>
                <strong className="text-slate-800">{ponto.rotulo}</strong>
                <span className="block text-xs text-slate-500">Você não marcou este ponto.</span>
                {ponto.explicacao && (
                  <span className="mt-0.5 block text-slate-600">{ponto.explicacao}</span>
                )}
              </span>
            </li>
          ))}
        </ul>
      </div>
    )
  }

  if (questao.tipo === 'ORDENAR_ETAPAS') {
    const certas = Number(detalhe.posicoes_certas ?? 0)
    const total = Number(detalhe.total_etapas ?? 0)
    const ordemCorreta = (detalhe.ordem_correta as number[]) ?? []
    const textos = new Map(questao.alternativas.map((item) => [item.id, item.texto]))

    return (
      <div className="mt-4">
        <p className="text-sm font-semibold text-slate-700">
          {certas} de {total} etapa(s) na posição certa
        </p>
        <ol className="mt-2 space-y-1.5">
          {ordemCorreta.map((id, indice) => (
            <li key={id} className="flex gap-2 rounded-lg bg-white/70 px-3 py-2 text-sm">
              <span className="font-bold text-azul-900">{indice + 1}.</span>
              <span className="text-slate-700">{textos.get(id)}</span>
            </li>
          ))}
        </ol>
      </div>
    )
  }

  if (questao.tipo === 'CHECKBOX') {
    const corretas = (detalhe.corretas as number[]) ?? []
    const acertadas = (detalhe.acertadas as number[]) ?? []
    const aMais = (detalhe.marcadas_a_mais as number[]) ?? []
    const textos = new Map(questao.alternativas.map((item) => [item.id, item.texto]))

    return (
      <div className="mt-4">
        <p className="text-sm font-semibold text-slate-700">
          {acertadas.length} de {corretas.length} alternativa(s) correta(s) marcada(s)
          {aMais.length > 0 && ` · ${aMais.length} marcada(s) a mais`}
        </p>
        <ul className="mt-2 space-y-1.5">
          {corretas.map((id) => (
            <li key={id} className="flex gap-2 rounded-lg bg-white/70 px-3 py-2 text-sm">
              <CheckCircle2
                className={`mt-0.5 h-4 w-4 shrink-0 ${
                  acertadas.includes(id) ? 'text-emerald-600' : 'text-slate-300'
                }`}
                aria-hidden
              />
              <span className="text-slate-700">{textos.get(id)}</span>
            </li>
          ))}
        </ul>
      </div>
    )
  }

  return null
}
