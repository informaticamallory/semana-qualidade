import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Flag, PartyPopper, Play, Sparkles, Timer } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useBlocker, useParams } from 'react-router-dom'
import { ConfirmarSaida } from '@/componentes/ConfirmarSaida'
import { FormularioSugestao } from '@/componentes/FormularioSugestao'
import { InicioCaminhos } from '@/componentes/jogos/CaminhosDaDecisao'
import { InicioRelogio } from '@/componentes/jogos/ContraORelogio'
import { useJogoDaEstacao, type Visivel } from '@/componentes/jogos/controle'
import { JogoDaEstacao, TIPOS_DE_JOGO } from '@/componentes/jogos/JogoDaEstacao'
import { QuizDaEstacao } from '@/componentes/QuizDaEstacao'
import { Alerta, Botao, Carregando, Cartao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import {
  formatarDataHora,
  formatarDuracao,
  formatarPontos,
  formatarRelogio,
} from '@/lib/formato'
import { ROTULO_ATITUDE } from '@/lib/rotulos'
import { protegerSaida, saidaProtegida } from '@/lib/saidaProtegida'
import type { DesafioDoDia, JogadaSaida, PartidaSaida } from '@/lib/tipos'

interface ConclusaoDaJornada {
  mensagem_final: string | null
}

export default function Desafio() {
  const { estacaoId } = useParams<{ estacaoId: string }>()
  const clienteQuery = useQueryClient()
  const [erro, setErro] = useState<string | null>(null)
  const [conclusao, setConclusao] = useState<ConclusaoDaJornada | null>(null)

  const desafio = useQuery({
    queryKey: ['desafio', estacaoId],
    queryFn: async () =>
      (await api.get<DesafioDoDia>(`/api/v1/jornada/estacoes/${estacaoId}`)).data,
  })

  // Partida em andamento: confirma antes de sair (pedido de 07/12/2026).
  const saida = useSaidaConfirmada(mensagemDeSaida(desafio.data))

  const comecar = useMutation({
    mutationFn: async () =>
      (await api.post<PartidaSaida>(`/api/v1/jornada/estacoes/${estacaoId}/comecar`)).data,
    onSuccess: () => {
      setErro(null)
      recarregar()
    },
    onError: (falha) => setErro(mensagemDeErro(falha)),
  })

  function recarregar() {
    void clienteQuery.invalidateQueries({ queryKey: ['desafio', estacaoId] })
    void clienteQuery.invalidateQueries({ queryKey: ['minha-jornada'] })
    void clienteQuery.invalidateQueries({ queryKey: ['passaporte'] })
  }

  if (desafio.isPending) return <Carregando texto="Carregando a estação…" />
  if (desafio.isError) return <Alerta tipo="erro">{mensagemDeErro(desafio.error)}</Alerta>

  const dados = desafio.data
  const algumaRespondida = dados.itens.some((item) => item.respondida)
  // Estação-jogo: a pergunta é o jogo, jogado no servidor jogada a jogada.
  const itemJogo = dados.itens.find((item) => TIPOS_DE_JOGO.has(item.questao.tipo))
  const jogoAberto = dados.partida?.jogo ?? null
  // Melhoria em Cadeia: duas partes, cada uma com seu começo; as duas são
  // obrigatórias para concluir a estação.
  const duasPartes = dados.exige_sugestao && itemJogo !== undefined
  // Partida única: sem partida e sem nada respondido, a estação mostra as
  // regras e o botão "Começar". Começar já conta como estação iniciada.
  const naoComecou = itemJogo
    ? jogoAberto === null && !duasPartes
    : dados.partida === null && !algumaRespondida && !dados.sugestao_enviada
  // Jeito Certo de Fazer: o card de início do jogo original, com o texto dentro.
  const cardDoFazer = naoComecou && !itemJogo && dados.atitude === 'FAZER'
  // Caminhos da Decisão: as caixas e o card "Começar" do jogo original.
  const cardDoDecidir = naoComecou && itemJogo?.questao.tipo === 'CAMINHOS_DECISAO'
  // Contra o Relógio: a frase, as três caixas e o "Começar" do original (08/12/2026).
  const cardDoAgir = naoComecou && itemJogo?.questao.tipo === 'CONTRA_O_RELOGIO'
  const cardProprio =
    (cardDoFazer || cardDoDecidir || cardDoAgir) && dados.estado.aceita_resposta
  // Estação com tempo (07/12/2026): a contagem da partida aberta e o fim por tempo.
  const tempoAberto =
    dados.partida && dados.partida.encerrada_em === null && dados.partida.tempo_restante !== null
      ? dados.partida
      : null
  const tempoEsgotado = dados.partida?.motivo_fim === 'tempo_esgotado'

  function aoTerminarJogo(resultado: JogadaSaida) {
    setErro(null)
    recarregar()
    if (resultado.jornada_concluida) setConclusao({ mensagem_final: resultado.mensagem_final })
  }

  return (
    <div className="space-y-6">
      {saida && (
        <ConfirmarSaida
          mensagem={saida.mensagem}
          aoFicar={() => saida.bloqueio.reset?.()}
          aoSair={() => saida.bloqueio.proceed?.()}
        />
      )}

      <Link
        to="/jornada"
        className="inline-flex items-center gap-1.5 text-sm font-semibold text-azul-900 hover:underline"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden />
        Minha Jornada
      </Link>

      {erro && <Alerta tipo="erro">{erro}</Alerta>}

      {tempoAberto && (
        <Cronometro
          key={`${tempoAberto.estacao_id}-${tempoAberto.iniciada_em}`}
          restante={Number(tempoAberto.tempo_restante)}
          aoEsgotar={recarregar}
        />
      )}

      <Cartao>
        <p className="text-xs font-bold uppercase tracking-wide text-laranja-700">
          Estação {String(dados.ordem).padStart(2, '0')} · {ROTULO_ATITUDE[dados.atitude]}
        </p>
        <h1 className="mt-1 text-2xl font-bold text-azul-900">{dados.nome}</h1>

        {dados.mensagem_apresentacao && !cardProprio && (
          <p className="mt-3 text-sm leading-relaxed text-slate-700">
            {dados.mensagem_apresentacao}
          </p>
        )}

        {dados.tempo_limite_segundos !== null && naoComecou && dados.estado.aceita_resposta && (
          <AvisoDeTempo segundos={dados.tempo_limite_segundos} />
        )}

        {dados.resultado_oculto && naoComecou && dados.estado.aceita_resposta && (
          <div className="mt-4">
            <Alerta tipo="info" titulo="O resultado sai quando a estação fechar">
              Aqui você só responde e segue. Acertos, explicações e pontos aparecem
              {dados.resultado_em ? ` em ${formatarDataHora(dados.resultado_em)}` : ' quando a estação fechar'}.
            </Alerta>
          </div>
        )}

        {tempoEsgotado && (
          <div className="mt-4">
            <Alerta tipo="info" titulo="O tempo desta estação acabou">
              Valeu o que você fez até o fim do tempo
              {itemJogo?.resultado
                ? `: ${formatarPontos(itemJogo.resultado.pontuacao_final)} ponto(s).`
                : '. As perguntas sem resposta ficaram sem pontos.'}
            </Alerta>
          </div>
        )}

        {dados.estado.atrasado && Number(dados.estado.percentual_disponivel) < 100 && (
          <div className="mt-4">
            <Alerta tipo="info" titulo={`${dados.estado.dias_atraso} dia(s) de atraso`}>
              Este desafio foi liberado em {formatarDataHora(dados.estado.liberado_em)}. Você
              ainda pode responder e receberá{' '}
              <strong>{dados.estado.percentual_disponivel}%</strong> dos pontos conquistados.
            </Alerta>
          </div>
        )}

        {!dados.estado.aceita_resposta && (
          <div className="mt-4">
            <Alerta tipo="info" titulo="Prazo encerrado">
              Este desafio não aceita mais respostas. Você pode consultar o conteúdo e as
              explicações.
            </Alerta>
          </div>
        )}

        {cardDoFazer && dados.estado.aceita_resposta && (
          <InicioDoFazer
            dados={dados}
            carregando={comecar.isPending}
            aoComecar={() => comecar.mutate()}
          />
        )}

        {cardDoDecidir && dados.estado.aceita_resposta && (
          <InicioCaminhos carregando={comecar.isPending} aoComecar={() => comecar.mutate()} />
        )}

        {cardDoAgir && dados.estado.aceita_resposta && (
          <InicioRelogio carregando={comecar.isPending} aoComecar={() => comecar.mutate()} />
        )}

        {naoComecou &&
          !cardDoFazer &&
          !cardDoDecidir &&
          !cardDoAgir &&
          dados.estado.aceita_resposta && (
          <div className="mt-5 rounded-2xl bg-azul-900 p-4 text-white sm:p-5">
            <div className="grid grid-cols-3 gap-3 text-center">
              <div>
                <p className="font-titulo text-2xl font-bold text-amarelo-400">
                  {dados.itens.length || '—'}
                </p>
                <p className="text-xs text-slate-300">
                  {dados.itens.length === 1 ? 'desafio' : 'desafios'}
                </p>
              </div>
              <div>
                <p className="font-titulo text-2xl font-bold text-amarelo-400">
                  {formatarPontos(dados.pontuacao_maxima)}
                </p>
                <p className="text-xs text-slate-300">pontos possíveis</p>
              </div>
              <div>
                <p className="font-titulo text-2xl font-bold text-amarelo-400">1</p>
                <p className="text-xs text-slate-300">partida</p>
              </div>
            </div>
            <p className="mt-4 flex items-start gap-2 text-sm text-slate-300">
              <Flag className="mt-0.5 h-4 w-4 shrink-0 text-laranja-400" aria-hidden />
              Vale só a primeira partida. Ao começar, a estação já conta para os brindes do dia;
              se a página fechar, você volta de onde parou.
            </p>
            <div className="mt-4">
              <Botao
                variante="secundario"
                carregando={comecar.isPending}
                onClick={() => comecar.mutate()}
                iconeEsquerda={<Play className="h-4 w-4" aria-hidden />}
              >
                Começar
              </Botao>
            </div>
          </div>
        )}
      </Cartao>

      {duasPartes && (
        <>
          <Cartao>
            {/* As etiquetas das duas partes no original (.ptag): marinho com
                amarelo na parte 1, amarela na parte 2. */}
            <span className="inline-flex rounded-full bg-azul-900 px-2.5 py-1 text-xs font-bold text-amarelo-400">
              Parte 1 · Obrigatória · Vale pontos
            </span>
            {jogoAberto && tempoEsgotado ? (
              <p className="mt-3 text-sm text-slate-600">
                O tempo acabou. Valeu o que você fez até ali.
              </p>
            ) : jogoAberto ? (
              <div className="mt-4">
                <PartidaDeJogo
                  key={dados.estacao_id}
                  estacaoId={dados.estacao_id}
                  inicial={jogoAberto}
                  aoTerminar={aoTerminarJogo}
                />
              </div>
            ) : (
              <>
                <h2 className="mt-3 text-xl font-bold text-azul-900">Por quê, por quê?</h2>
                <p className="mt-1 text-sm text-slate-600">
                  Um problema se repete. Pergunte “por quê?” até achar a causa e escolha a
                  melhoria certa. Até 100 pontos; uma tentativa só, cerca de 3 minutos.
                </p>
                <div className="mt-4">
                  <Botao
                    variante="secundario"
                    carregando={comecar.isPending}
                    disabled={!dados.estado.aceita_resposta}
                    onClick={() => comecar.mutate()}
                    iconeEsquerda={<Play className="h-4 w-4" aria-hidden />}
                  >
                    Começar
                  </Botao>
                </div>
              </>
            )}
          </Cartao>
          {dados.estado.aceita_resposta && (
            <FormularioSugestao
              parte={2}
              pontuacaoMaxima={dados.pontuacao_maxima_sugestao}
              jaEnviou={dados.sugestao_enviada}
              aoEnviar={() => {
                setErro(null)
                recarregar()
              }}
            />
          )}
        </>
      )}

      {itemJogo && !duasPartes && jogoAberto && !tempoEsgotado && (
        <Cartao>
          <PartidaDeJogo
            key={dados.estacao_id}
            estacaoId={dados.estacao_id}
            inicial={jogoAberto}
            aoTerminar={aoTerminarJogo}
          />
        </Cartao>
      )}

      {!itemJogo && !naoComecou && (
        <>
          {/* Na estação MELHORAR a atividade também é a sugestão (seção 12). */}
          {dados.exige_sugestao && (
            <FormularioSugestao
              pontuacaoMaxima={dados.pontuacao_maxima_sugestao}
              jaEnviou={dados.sugestao_enviada}
              aoEnviar={() => {
                setErro(null)
                recarregar()
              }}
            />
          )}

          <QuizDaEstacao
            key={dados.estacao_id}
            dados={dados}
            podeResponder={dados.estado.aceita_resposta && !tempoEsgotado}
            tempoEsgotado={tempoEsgotado}
            aoResponder={(resultado) => {
              setErro(null)
              recarregar()
              if (resultado.jornada_concluida) {
                setConclusao({ mensagem_final: resultado.mensagem_final })
              }
            }}
            aoFalhar={setErro}
          />
        </>
      )}

      {dados.progresso.concluido_em && dados.itens.length === 0 && (
        <Cartao className="border-amarelo-400 bg-amarelo-400/10">
          <div className="flex items-start gap-3">
            <Sparkles className="mt-0.5 h-6 w-6 shrink-0 text-laranja-700" aria-hidden />
            <div>
              <h2 className="text-lg font-bold text-azul-900">Estação concluída</h2>
              {dados.mensagem_educativa && (
                <p className="mt-2 text-sm leading-relaxed text-slate-700">
                  {dados.mensagem_educativa}
                </p>
              )}
              <div className="mt-4">
                <Link to="/jornada">
                  <Botao variante="secundario">Voltar para a jornada</Botao>
                </Link>
              </div>
            </div>
          </div>
        </Cartao>
      )}

      {conclusao !== null && (
        <Cartao className="border-amarelo-400 bg-amarelo-400/20">
          <div className="flex items-start gap-3">
            <PartyPopper className="mt-0.5 h-7 w-7 shrink-0 text-laranja-700" aria-hidden />
            <div>
              <h2 className="text-xl font-bold text-azul-900">Jornada concluída!</h2>
              {conclusao.mensagem_final && (
                <p className="mt-2 text-sm leading-relaxed text-slate-700">
                  {conclusao.mensagem_final}
                </p>
              )}
              <div className="mt-4 flex flex-wrap gap-3">
                <Link to="/passaporte">
                  <Botao variante="secundario">Ver meu passaporte</Botao>
                </Link>
                <Link to="/jornada">
                  <Botao variante="contorno">Minha jornada</Botao>
                </Link>
              </div>
            </div>
          </div>
        </Cartao>
      )}
    </div>
  )
}

/**
 * O aviso de saída, quando a partida está em andamento: começou, não terminou
 * e a estação ainda aceita resposta. Antes de começar e depois de terminar,
 * sair não custa nada e não há pergunta.
 */
function mensagemDeSaida(dados: DesafioDoDia | undefined): string | null {
  if (!dados?.partida || dados.partida.encerrada_em !== null) return null
  if (!dados.estado.aceita_resposta) return null
  const itemJogo = dados.itens.find((item) => TIPOS_DE_JOGO.has(item.questao.tipo))
  // Na estação-jogo, a partida pode ter sido aberta só pela Ideia que Vale:
  // conta o jogo começado.
  if (itemJogo && !dados.partida.jogo) return null

  const linhas = [
    'Sua partida nesta estação está em andamento, e vale só uma partida.',
    'Se sair agora, ela continua aberta: ao voltar, você segue de onde parou.',
  ]
  if (itemJogo?.questao.tipo === 'CONTRA_O_RELOGIO') {
    linhas.push('Atenção: o tempo do Contra o Relógio continua correndo enquanto você estiver fora.')
  } else if (dados.partida.tempo_restante !== null) {
    linhas.push(
      'Atenção: o tempo desta estação continua correndo enquanto você estiver fora. Quando acabar, vale o que você fez.',
    )
  }
  return linhas.join('\n\n')
}

/**
 * Com ``mensagem``, pede confirmação antes de sair da estação: links e menu do
 * app, botão ou gesto de voltar e o Sair da conta (pelo registro em
 * ``saidaProtegida``). Fechar ou recarregar a aba mostra o aviso do próprio
 * navegador, cujo texto não pode ser trocado.
 */
function useSaidaConfirmada(mensagem: string | null) {
  // Consulta o registro, e não só ``mensagem``: o Sair da conta, já
  // confirmado no cabeçalho, limpa o registro e segue sem nova pergunta.
  const bloqueio = useBlocker(
    ({ currentLocation, nextLocation }) =>
      saidaProtegida() !== null && currentLocation.pathname !== nextLocation.pathname,
  )

  useEffect(() => {
    protegerSaida(mensagem)
    return () => protegerSaida(null)
  }, [mensagem])

  useEffect(() => {
    if (mensagem === null) return
    function aoDescarregar(evento: BeforeUnloadEvent) {
      evento.preventDefault()
      // Navegadores antigos só mostram o aviso com returnValue preenchido.
      evento.returnValue = ''
    }
    window.addEventListener('beforeunload', aoDescarregar)
    return () => window.removeEventListener('beforeunload', aoDescarregar)
  }, [mensagem])

  // A partida terminou com uma saída pendente: não há mais o que proteger.
  useEffect(() => {
    if (bloqueio.state === 'blocked' && mensagem === null) bloqueio.reset()
  }, [bloqueio, mensagem])

  if (bloqueio.state !== 'blocked' || mensagem === null) return
  return { bloqueio, mensagem }
}

/**
 * Card de início do Jeito Certo de Fazer, como no jogo original: o desafio,
 * as três caixas (situações, pontos por acerto, pontos possíveis), o aviso da
 * partida única e o botão. Os números vêm das perguntas gravadas.
 */
function InicioDoFazer({
  dados,
  carregando,
  aoComecar,
}: {
  dados: DesafioDoDia
  carregando: boolean
  aoComecar: () => void
}) {
  const valores = dados.itens.map((item) => Number(item.questao.pontuacao_maxima))
  const menor = Math.min(...valores)
  const maior = Math.max(...valores)
  const porAcerto =
    menor === maior
      ? { valor: formatarPontos(menor), rotulo: 'pontos por acerto' }
      : {
          valor: `${formatarPontos(menor)} a ${formatarPontos(maior)}`,
          rotulo: 'pontos por acerto, conforme a dificuldade',
        }
  const caixas = [
    { valor: String(dados.itens.length), rotulo: 'situações' },
    porAcerto,
    { valor: formatarPontos(dados.pontuacao_maxima), rotulo: 'pontos possíveis' },
  ]

  return (
    <div className="mt-5 rounded-2xl bg-azul-900 p-5 text-white sm:p-7">
      <h2 className="font-titulo text-2xl font-bold leading-tight sm:text-[30px]">
        Desafio: qual é a maneira certa?
      </h2>
      {dados.mensagem_apresentacao && (
        <p className="mt-2 text-[15px] leading-relaxed text-slate-300 sm:text-base">
          {dados.mensagem_apresentacao}
        </p>
      )}
      <div className="mt-5 grid gap-3 sm:grid-cols-3">
        {caixas.map((caixa) => (
          <div key={caixa.rotulo} className="rounded-xl bg-white/10 px-4 py-3.5">
            <p className="font-titulo text-[26px] font-bold leading-tight">{caixa.valor}</p>
            <p className="text-sm text-slate-300">{caixa.rotulo}</p>
          </div>
        ))}
      </div>
      <p className="mt-4 flex items-start gap-2 text-[15px] text-slate-300">
        <Flag className="mt-0.5 h-4 w-4 shrink-0 text-laranja-400" aria-hidden />
        Atenção: vale só a primeira partida.
      </p>
      <div className="mt-5">
        <Botao
          variante="secundario"
          carregando={carregando}
          onClick={aoComecar}
          iconeEsquerda={<Play className="h-4 w-4" aria-hidden />}
        >
          Começar o desafio
        </Botao>
      </div>
    </div>
  )
}

/** Antes do "Começar": a estação tem tempo. */
function AvisoDeTempo({ segundos }: { segundos: number }) {
  return (
    <p className="mt-4 flex items-start gap-2 rounded-xl border border-amarelo-400 bg-amarelo-400/15 px-4 py-3 text-sm text-azul-900">
      <Timer className="mt-0.5 h-4 w-4 shrink-0 text-laranja-700" aria-hidden />
      <span>
        <b>Esta estação tem tempo: {formatarDuracao(segundos)}</b>, contando a partir do
        Começar. Quando o tempo acabar, a estação encerra e vale o que você fez. Em caso de
        empate no ranking, quem usou menos tempo fica na frente.
      </span>
    </p>
  )
}

/**
 * Contagem regressiva da partida com tempo, sempre à vista (canto da tela).
 *
 * Parte dos segundos que o servidor disse que faltavam; quem decide é o
 * servidor, que aceita uma jogada até poucos segundos depois do zero. No zero,
 * espera essa folga e recarrega a estação, que o servidor já encerrou.
 */
function Cronometro({ restante, aoEsgotar }: { restante: number; aoEsgotar: () => void }) {
  const [fim] = useState(() => Date.now() + restante * 1000)
  const [agora, setAgora] = useState(() => Date.now())
  // A função muda a cada render da página; o efeito do zero usa a mais nova.
  const aoEsgotarAtual = useRef(aoEsgotar)
  aoEsgotarAtual.current = aoEsgotar
  const falta = Math.max(0, (fim - agora) / 1000)
  const zerou = falta === 0

  useEffect(() => {
    if (zerou) return
    const intervalo = window.setInterval(() => setAgora(Date.now()), 250)
    return () => window.clearInterval(intervalo)
  }, [zerou])

  useEffect(() => {
    if (!zerou) return
    const espera = window.setTimeout(() => aoEsgotarAtual.current(), 4000)
    return () => window.clearTimeout(espera)
  }, [zerou])

  const cor =
    falta === 0
      ? 'bg-red-600 text-white'
      : falta <= 15
        ? 'bg-laranja-500 text-white'
        : 'bg-azul-900 text-white'

  return (
    <div
      role="timer"
      aria-label={falta === 0 ? 'Tempo esgotado' : `Faltam ${formatarDuracao(falta)}`}
      className={`fixed bottom-24 right-4 z-40 flex items-center gap-2 rounded-2xl px-4 py-2.5 shadow-lg md:bottom-6 md:right-6 ${cor}`}
    >
      <Timer className="h-5 w-5" aria-hidden />
      {falta === 0 ? (
        <span className="text-sm font-bold">Tempo esgotado</span>
      ) : (
        <span className="font-titulo text-2xl font-bold tabular-nums">{formatarRelogio(falta)}</span>
      )}
    </div>
  )
}

/** A partida da estação-jogo: o estado visível vem do servidor a cada jogada. */
function PartidaDeJogo({
  estacaoId,
  inicial,
  aoTerminar,
}: {
  estacaoId: number
  inicial: Visivel
  aoTerminar: (resultado: JogadaSaida) => void
}) {
  const controle = useJogoDaEstacao(estacaoId, inicial, aoTerminar)
  return <JogoDaEstacao controle={controle} />
}
