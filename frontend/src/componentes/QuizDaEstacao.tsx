import { useMutation } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight, Check, Clock, Minus, Send, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  CampoResposta,
  respostaPreenchida,
  type ConteudoResposta,
} from '@/componentes/CampoResposta'
import {
  ETIQUETA,
  LETRA,
  LICAO,
  NUMERO_GRANDE,
  OPCAO,
  OPCAO_APAGADA,
  OPCAO_CERTA,
  OPCAO_ERRADA,
  OPCAO_LIVRE,
  PLACAR,
} from '@/componentes/jogos/estilo'
import { ResultadoDaResposta } from '@/componentes/ResultadoDaResposta'
import { Botao, Cartao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { formatarDataHora, formatarPontos } from '@/lib/formato'
import type {
  DesafioDoDia,
  ItemDoDesafio,
  QuestaoParticipante,
  ResultadoEnvio,
  ResultadoResposta,
} from '@/lib/tipos'

const ESPERA_RASCUNHO = 1500
const LETRAS = 'ABCDEFGH'
const ROTULO_LICAO = 'Para levar para a rotina:'

/** A lição da estação, na caixa marinho do original (.lesson). */
function Licao({ texto }: { texto: string }) {
  // Algumas lições do pacote já trazem o rótulo no começo do texto.
  const resto = texto.startsWith(ROTULO_LICAO) ? texto.slice(ROTULO_LICAO.length).trim() : texto
  return (
    <p className={`mt-4 ${LICAO}`}>
      <b className="text-amarelo-400">{ROTULO_LICAO}</b> {resto}
    </p>
  )
}

interface Props {
  dados: DesafioDoDia
  podeResponder: boolean
  /** O tempo da estação acabou: vai direto ao resultado, sem navegar pelas que faltaram. */
  tempoEsgotado?: boolean
  aoResponder: (resultado: ResultadoEnvio) => void
  aoFalhar: (mensagem: string) => void
}

/**
 * Estação de perguntas no formato dos jogos da SDQ26: uma pergunta por tela,
 * com a explicação logo depois de responder e o placar sempre à vista.
 *
 * A correção é sempre do servidor: a tela só sabe se acertou depois de
 * enviar. Múltipla escolha responde com um toque, como no jogo original.
 */
export function QuizDaEstacao({
  dados,
  podeResponder,
  tempoEsgotado = false,
  aoResponder,
  aoFalhar,
}: Props) {
  const itens = dados.itens
  const total = itens.length
  const primeiraPendente = itens.findIndex((item) => !item.respondida)
  const [indice, setIndice] = useState(primeiraPendente === -1 ? total : primeiraPendente)
  // Resultado recém-recebido, para mostrar antes de a estação recarregar.
  const [recentes, setRecentes] = useState<Record<number, ResultadoResposta>>({})

  const resultadoDe = (item: ItemDoDesafio) => item.resultado ?? recentes[item.questao.id] ?? null
  // Jeito Certo de Fazer, como o jogo original: fala em "situações" e, com o
  // peso por nível, cada situação mostra quanto vale.
  const ehFazer = dados.atitude === 'FAZER'
  const rotuloItem = ehFazer ? 'Situação' : 'Pergunta'
  const valoresDiferentes =
    ehFazer && new Set(itens.map((item) => Number(item.questao.pontuacao_maxima))).size > 1
  const pontos = itens.reduce(
    (soma, item) => soma + Number(resultadoDe(item)?.pontuacao_final ?? 0),
    0,
  )
  // Resultado só depois do fechamento (pedido de 09/12/2026): sem placar,
  // sem certo/errado; a pessoa responde e segue.
  const oculto = dados.resultado_oculto === true
  const quandoSai = dados.resultado_em ? formatarDataHora(dados.resultado_em) : null

  function registrar(resultado: ResultadoEnvio) {
    setRecentes((atual) => ({ ...atual, [resultado.questao_id]: resultado }))
    aoResponder(resultado)
  }

  function avancar() {
    const proxima = itens.findIndex((item, posicao) => posicao > indice && !resultadoDe(item))
    setIndice(proxima === -1 ? total : proxima)
  }

  if (total === 0) return null

  if ((indice >= total || tempoEsgotado) && oculto) {
    const respondidas = itens.filter((item) => resultadoDe(item) !== null).length
    return (
      <Cartao className="animate-sobe-suave">
        <span className={ETIQUETA}>Respostas registradas</span>
        <p className="mt-3 text-lg font-bold text-azul-900">
          Você respondeu {respondidas} de {total}.
        </p>
        <p className="mt-2 text-[15px] text-slate-600">
          O resultado, a explicação de cada resposta e os pontos aparecem quando a estação fechar
          {quandoSai ? `, em ${quandoSai}` : ''}.
        </p>
        <div className="mt-6">
          <Link to="/jornada">
            <Botao variante="secundario">Voltar para a jornada</Botao>
          </Link>
        </div>
      </Cartao>
    )
  }

  if (indice >= total || tempoEsgotado) {
    const acertos = itens.filter((item) => resultadoDe(item)?.correta === true).length
    return (
      <Cartao className="animate-sobe-suave">
        <span className={ETIQUETA}>Resultado</span>
        <p className={`mt-3 ${NUMERO_GRANDE}`}>
          {formatarPontos(pontos)}
          <span className="text-xl text-slate-600"> / {formatarPontos(dados.pontuacao_maxima)}</span>
        </p>
        <p className="mt-2 text-[15px] text-slate-600">
          {acertos} de {total} {total === 1 ? 'resposta certa' : 'respostas certas'}.
        </p>
        <ul className="mt-5 grid gap-2">
          {itens.map((item, posicao) => {
            const resultado = resultadoDe(item)
            const certo = resultado?.correta === true
            // Só acontece quando o tempo acabou antes: não é erro, ficou sem resposta.
            const semResposta = resultado === null
            return (
              <li
                key={item.questao.id}
                className="flex items-start gap-2.5 rounded-[10px] bg-slate-50 px-3 py-2.5 text-[15px]"
              >
                <span
                  className={`mt-px flex h-[22px] w-[22px] shrink-0 items-center justify-center rounded-full text-white ${
                    semResposta ? 'bg-slate-400' : certo ? 'bg-emerald-600' : 'bg-red-600'
                  }`}
                  aria-label={semResposta ? 'Sem resposta' : certo ? 'Acertou' : 'Errou'}
                >
                  {semResposta ? (
                    <Minus className="h-3 w-3" />
                  ) : certo ? (
                    <Check className="h-3 w-3" />
                  ) : (
                    <X className="h-3 w-3" />
                  )}
                </span>
                <span className="text-slate-900">
                  {posicao + 1}. {resumoDaPergunta(item.questao)}
                  {semResposta && <span className="text-slate-500"> (sem resposta)</span>}
                </span>
              </li>
            )
          })}
        </ul>
        {dados.feedback_educativo && <Licao texto={dados.feedback_educativo} />}
        <div className="mt-6">
          <Link to="/jornada">
            <Botao variante="secundario">Voltar para a jornada</Botao>
          </Link>
        </div>
      </Cartao>
    )
  }

  const item = itens[indice]
  const resultado = resultadoDe(item)
  const ultima = itens.every((outro, posicao) => posicao === indice || resultadoDe(outro))

  return (
    <Cartao className="animate-sobe-suave">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-[12rem] flex-1">
          <p className="mb-1.5 text-sm text-slate-600">
            {rotuloItem} {indice + 1} de {total}
          </p>
          <div
            className="h-2 overflow-hidden rounded-full bg-slate-200"
            role="progressbar"
            aria-valuenow={indice + 1}
            aria-valuemin={1}
            aria-valuemax={total}
            aria-label="Progresso da estação"
          >
            <div
              className="h-full rounded-full bg-amarelo-400 transition-all"
              style={{ width: `${(indice / total) * 100}%` }}
            />
          </div>
        </div>
        {!oculto && (
          <span className={PLACAR}>
            <b className="text-amarelo-400">{formatarPontos(pontos)}</b> pts
          </span>
        )}
      </div>
      <div className="mt-4 flex flex-wrap gap-1.5">
        <span className={ETIQUETA}>{item.questao.titulo}</span>
        {valoresDiferentes && (
          <span className={ETIQUETA}>Vale {formatarPontos(item.questao.pontuacao_maxima)} pontos</span>
        )}
      </div>

      <Enunciado questao={item.questao} />

      <div className="mt-5">
        {respondeComUmToque(item.questao) ? (
          <EscolhaRapida
            questao={item.questao}
            resultado={resultado}
            podeResponder={podeResponder}
            aoResponder={registrar}
            aoFalhar={aoFalhar}
          />
        ) : resultado ? null : (
          <PerguntaComum
            item={item}
            podeResponder={podeResponder}
            aoResponder={registrar}
            aoFalhar={aoFalhar}
          />
        )}

        {resultado && (
          <div className="mt-4 space-y-4">
            <ResultadoDaResposta questao={item.questao} resultado={resultado} />
            <Botao
              variante="secundario"
              onClick={avancar}
              iconeDireita={<ArrowRight className="h-4 w-4" aria-hidden />}
              autoFocus
            >
              {ultima ? (oculto ? 'Concluir' : 'Ver resultado') : 'Próxima'}
            </Botao>
          </div>
        )}
      </div>
    </Cartao>
  )
}

// --------------------------------------------------------------------------
// Enunciado
// --------------------------------------------------------------------------
function resumoDaPergunta(questao: QuestaoParticipante): string {
  if (questao.comparacao?.acao) return questao.comparacao.acao
  const primeira = questao.enunciado.split('\n')[0] ?? ''
  return primeira.length > 110 ? `${primeira.slice(0, 107)}…` : primeira
}

function Enunciado({ questao }: { questao: QuestaoParticipante }) {
  const comparacao = questao.comparacao
  if (comparacao) {
    // A pergunta é o último parágrafo; o resto já está nas caixas.
    const pergunta = questao.enunciado.split('\n\n').at(-1)
    return (
      <div className="mt-4">
        {comparacao.acao && (
          <p className="rounded-xl bg-slate-50 px-4 py-3 text-[15px] text-slate-900">
            <strong className="text-laranja-700">Ação:</strong> {comparacao.acao}
          </p>
        )}
        {comparacao.indicador && (
          <p className="mt-3 font-bold text-slate-900">{comparacao.indicador}</p>
        )}
        <div className="mt-2 grid grid-cols-1 items-stretch gap-3 sm:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)]">
          <CaixaNumero rotulo="Antes" valor={comparacao.antes} detalhe={comparacao.antes_detalhe} />
          <span
            className="rotate-90 self-center justify-self-center text-[28px] leading-none text-slate-600 sm:rotate-0"
            aria-hidden
          >
            →
          </span>
          <CaixaNumero
            rotulo="Depois da ação"
            valor={comparacao.depois}
            detalhe={comparacao.depois_detalhe}
            destaque
          />
        </div>
        {comparacao.meta && (
          <p className="mt-3 text-[15px] text-slate-900">
            <span className="mr-1.5 inline-block rounded-full bg-laranja-500 px-2.5 py-0.5 text-[13px] font-bold text-azul-900">
              Meta
            </span>
            {comparacao.meta}
          </p>
        )}
        {pergunta && <h2 className="mt-4 text-xl font-bold text-slate-900">{pergunta}</h2>}
      </div>
    )
  }

  if (questao.estilo === 'fato_ou_achismo') {
    return (
      // A frase no cartão marinho do jogo original (.phrase).
      <blockquote className="mx-auto mt-5 flex min-h-[200px] w-full max-w-[560px] items-center justify-center rounded-[18px] bg-azul-900 px-7 py-7 text-center font-titulo text-xl font-bold leading-snug text-white shadow-[0_10px_30px_rgba(10,20,40,0.25)] sm:text-[26px]">
        “{questao.enunciado}”
      </blockquote>
    )
  }

  return (
    <>
      <p className="mt-4 whitespace-pre-line text-base leading-relaxed text-slate-900">
        {questao.enunciado}
      </p>
      {questao.instrucoes && <p className="mt-2 text-xs text-slate-500">{questao.instrucoes}</p>}
    </>
  )
}

function CaixaNumero({
  rotulo,
  valor,
  detalhe,
  destaque = false,
}: {
  rotulo: string
  valor?: string
  detalhe?: string
  destaque?: boolean
}) {
  return (
    // Antes em caixa clara e depois em marinho, como no jogo original (.box).
    <div
      className={`flex flex-col gap-0.5 rounded-[14px] px-[18px] py-4 ${
        destaque ? 'bg-azul-900 text-white' : 'border-2 border-slate-200 bg-slate-50 text-slate-900'
      }`}
    >
      <p className="text-[13px] font-bold opacity-80">{rotulo}</p>
      <p className="font-titulo text-4xl font-bold leading-tight sm:text-5xl">{valor ?? '—'}</p>
      {detalhe && <p className="text-sm opacity-[.85]">{detalhe}</p>}
    </div>
  )
}

// --------------------------------------------------------------------------
// Resposta com um toque (múltipla escolha, V/F, Fato ou Achismo)
// --------------------------------------------------------------------------
function respondeComUmToque(questao: QuestaoParticipante): boolean {
  if (questao.alternativas.length === 0) return false
  if (questao.tipo === 'MULTIPLA_ESCOLHA' || questao.tipo === 'VERDADEIRO_FALSO') return true
  return questao.tipo === 'DECISAO_SITUACIONAL' && questao.justificativa === 'NENHUMA'
}

function EscolhaRapida({
  questao,
  resultado,
  podeResponder,
  aoResponder,
  aoFalhar,
}: {
  questao: QuestaoParticipante
  resultado: ResultadoResposta | null
  podeResponder: boolean
  aoResponder: (resultado: ResultadoEnvio) => void
  aoFalhar: (mensagem: string) => void
}) {
  const enviar = useMutation({
    mutationFn: async (alternativaId: number) =>
      (
        await api.post<ResultadoEnvio>(`/api/v1/jornada/questoes/${questao.id}/responder`, {
          conteudo: { alternativa_id: alternativaId },
        })
      ).data,
    onSuccess: aoResponder,
    onError: (falha) => aoFalhar(mensagemDeErro(falha)),
  })

  const bloqueado = !podeResponder || resultado !== null || enviar.isPending
  const escolhida = resultado?.detalhe?.alternativa_escolhida_id ?? enviar.variables
  const correta = resultado?.detalhe?.alternativa_correta_id

  // Fato ou Achismo: seta para a esquerda é achismo; para a direita, fato.
  const fatoOuAchismo = questao.estilo === 'fato_ou_achismo'
  const porTexto = (texto: string) =>
    questao.alternativas.find((item) => item.texto.trim().toLowerCase() === texto)
  const fato = porTexto('fato')
  const achismo = porTexto('achismo')

  useEffect(() => {
    if (!fatoOuAchismo || bloqueado || !fato || !achismo) return
    function aoTeclar(evento: KeyboardEvent) {
      if (evento.key === 'ArrowLeft') enviar.mutate(achismo!.id)
      if (evento.key === 'ArrowRight') enviar.mutate(fato!.id)
    }
    window.addEventListener('keydown', aoTeclar)
    return () => window.removeEventListener('keydown', aoTeclar)
    // enviar.mutate é estável; depender dele reinstalaria o atalho a cada render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fatoOuAchismo, bloqueado, fato, achismo])

  // Cores das alternativas do jogo original: certa em verde, errada em
  // vermelho. Os botões de Fato ou Achismo (.ch) têm contorno desde o início.
  function tom(id: number, contorno = false): string {
    // Resultado só depois do fechamento: marca a escolhida, sem certo/errado.
    if (resultado?.resultado_oculto) {
      return id === escolhida ? 'border-azul-900 bg-azul-50' : OPCAO_APAGADA
    }
    if (correta === undefined) {
      if (escolhida === id && enviar.isPending) return 'border-amarelo-400 bg-slate-50'
      return contorno ? 'border-slate-200 bg-slate-50 hover:border-laranja-500' : OPCAO_LIVRE
    }
    if (id === correta) return OPCAO_CERTA
    if (id === escolhida) return OPCAO_ERRADA
    return OPCAO_APAGADA
  }

  if (fatoOuAchismo && fato && achismo) {
    return (
      <div className="grid grid-cols-2 gap-3">
        {[
          { alternativa: achismo, titulo: 'Achismo', detalhe: 'opinião, impressão', Icone: ArrowLeft },
          { alternativa: fato, titulo: 'Fato', detalhe: 'dado medido, verificável', Icone: ArrowRight },
        ].map(({ alternativa, titulo, detalhe, Icone }) => (
          <button
            key={alternativa.id}
            type="button"
            disabled={bloqueado}
            onClick={() => enviar.mutate(alternativa.id)}
            className={`flex min-h-24 flex-col items-center justify-center gap-1 rounded-xl border-2 px-3 py-4 text-center transition-colors disabled:cursor-default ${tom(alternativa.id, true)}`}
          >
            <span className="inline-flex items-center gap-1.5 text-lg font-bold text-slate-900">
              {titulo === 'Achismo' && <Icone className="h-4 w-4" aria-hidden />}
              {titulo}
              {titulo === 'Fato' && <Icone className="h-4 w-4" aria-hidden />}
            </span>
            <span className="text-[13px] text-slate-600">{detalhe}</span>
          </button>
        ))}
        <p className="col-span-2 text-center text-xs text-slate-400">
          No teclado: ← achismo · fato →
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-2.5">
      {questao.alternativas.map((alternativa, posicao) => (
        <button
          key={alternativa.id}
          type="button"
          disabled={bloqueado}
          onClick={() => enviar.mutate(alternativa.id)}
          className={`${OPCAO} ${tom(alternativa.id)}`}
        >
          <span className={LETRA}>{LETRAS[posicao] ?? posicao + 1}</span>
          <span className="pt-0.5">{alternativa.texto}</span>
        </button>
      ))}
      {resultado === null && (
        <p className="inline-flex items-center gap-1.5 pt-1 text-xs text-slate-500">
          <Clock className="h-3.5 w-3.5" aria-hidden />
          Toque na resposta. A primeira escolha é a que vale.
        </p>
      )}
    </div>
  )
}

// --------------------------------------------------------------------------
// Demais tipos: campo de resposta, rascunho automático e botão de envio
// --------------------------------------------------------------------------
function PerguntaComum({
  item,
  podeResponder,
  aoResponder,
  aoFalhar,
}: {
  item: ItemDoDesafio
  podeResponder: boolean
  aoResponder: (resultado: ResultadoEnvio) => void
  aoFalhar: (mensagem: string) => void
}) {
  const { questao } = item
  const [conteudo, setConteudo] = useState<ConteudoResposta>(
    () => (item.rascunho as ConteudoResposta) ?? {},
  )
  const temporizador = useRef<number | null>(null)

  const salvarRascunho = useMutation({
    mutationFn: async (atual: ConteudoResposta) => {
      await api.put(`/api/v1/jornada/questoes/${questao.id}/rascunho`, { conteudo: atual })
    },
  })

  const enviar = useMutation({
    mutationFn: async () =>
      (
        await api.post<ResultadoEnvio>(`/api/v1/jornada/questoes/${questao.id}/responder`, {
          conteudo,
        })
      ).data,
    onSuccess: aoResponder,
    onError: (falha) => aoFalhar(mensagemDeErro(falha)),
  })

  // Guarda o rascunho sozinho, para o participante poder sair e voltar.
  useEffect(() => {
    if (item.respondida || !podeResponder) return
    if (Object.keys(conteudo).length === 0) return

    if (temporizador.current) window.clearTimeout(temporizador.current)
    temporizador.current = window.setTimeout(() => {
      salvarRascunho.mutate(conteudo)
    }, ESPERA_RASCUNHO)

    return () => {
      if (temporizador.current) window.clearTimeout(temporizador.current)
    }
    // salvarRascunho é estável o bastante; depender dele reiniciaria o timer.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [conteudo, item.respondida, podeResponder])

  const preenchida = useMemo(() => respostaPreenchida(questao, conteudo), [conteudo, questao])

  return (
    <>
      <CampoResposta
        questao={questao}
        valor={conteudo}
        aoMudar={setConteudo}
        desabilitado={!podeResponder || enviar.isPending}
      />
      <div className="mt-5 flex flex-wrap items-center gap-3">
        <Botao
          variante="secundario"
          carregando={enviar.isPending}
          disabled={!podeResponder || !preenchida}
          onClick={() => enviar.mutate()}
          iconeEsquerda={<Send className="h-4 w-4" aria-hidden />}
        >
          Enviar resposta
        </Botao>
        <p className="inline-flex items-center gap-1.5 text-xs text-slate-500">
          <Clock className="h-3.5 w-3.5" aria-hidden />
          A primeira resposta enviada é a que vale.
        </p>
      </div>
    </>
  )
}
