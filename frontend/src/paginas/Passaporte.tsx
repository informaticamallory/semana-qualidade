import { useMutation, useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { Award, CalendarClock, Download, Gift, Rocket } from 'lucide-react'
import { Carimbo, CarimboVazio } from '@/componentes/Carimbos'
import { Guilloche } from '@/componentes/Guilloche'
import { Alerta, Botao, Carregando, Cartao } from '@/componentes/ui'
import { api, mensagemDeErro, urlArquivo } from '@/lib/api'
import { formatarData, formatarPontos, primeiroNome } from '@/lib/formato'
import { ROTULO_STATUS_ESTACAO } from '@/lib/rotulos'
import type { MinhaElegibilidade, Passaporte as PassaporteDados } from '@/lib/tipos'

/**
 * Passaporte da Qualidade, no modelo aprovado da campanha (pacote SDQ26,
 * Passaporte_da_Qualidade/Plataforma): capa, página de identificação e os
 * carimbos das seis estações. Tudo vem do servidor; a tela só desenha.
 */
export default function Passaporte() {
  const passaporte = useQuery({
    queryKey: ['passaporte'],
    queryFn: async () =>
      (await api.get<PassaporteDados>('/api/v1/jornada/passaporte')).data,
    retry: (tentativas, erro) =>
      axios.isAxiosError(erro) && erro.response?.status === 404 ? false : tentativas < 1,
  })

  const baixar = useMutation({
    mutationFn: async () => {
      const resposta = await api.get('/api/v1/jornada/passaporte/imagem', {
        responseType: 'blob',
      })
      const url = URL.createObjectURL(resposta.data as Blob)
      const link = document.createElement('a')
      link.href = url
      link.download = 'passaporte-da-qualidade.png'
      link.click()
      URL.revokeObjectURL(url)
    },
  })

  if (passaporte.isPending) return <Carregando texto="Carregando seu passaporte…" />

  if (passaporte.isError) {
    const semCampanha =
      axios.isAxiosError(passaporte.error) && passaporte.error.response?.status === 404
    return (
      <Alerta
        tipo={semCampanha ? 'info' : 'erro'}
        titulo={semCampanha ? 'Ainda não há passaporte' : undefined}
      >
        {mensagemDeErro(passaporte.error)}
      </Alerta>
    )
  }

  const dados = passaporte.data
  // Mesma regra do servidor: todas as estações ativas com carimbo.
  const concluiu = dados.total_estacoes > 0 && dados.estacoes_concluidas === dados.total_estacoes

  return (
    <div className="space-y-6">
      {baixar.isError && <Alerta tipo="erro">{mensagemDeErro(baixar.error)}</Alerta>}

      <section className="animate-sobe-suave overflow-hidden rounded-3xl bg-azul-900 p-5 text-white sm:p-8">
        <p className="text-xs font-bold uppercase tracking-[0.25em] text-amarelo-400">
          Meu Passaporte da Qualidade
        </p>
        <h1 className="mt-2 text-2xl font-bold sm:text-3xl">
          {concluiu
            ? 'Jornada concluída'
            : dados.dias_para_comecar > 0
              ? 'Falta pouco'
              : 'Boa jornada'}
          , {primeiroNome(dados.nome_completo)}!
        </h1>
        {dados.dias_para_comecar > 0 && dados.data_inicio && (
          <AvisoDeInicio dias={dados.dias_para_comecar} dataInicio={dados.data_inicio} />
        )}
        <p className="mt-2 max-w-xl text-sm leading-relaxed text-white/75 sm:text-base">
          {concluiu
            ? `Você completou as ${dados.total_estacoes} estações e carimbou o passaporte inteiro!`
            : `A cada estação concluída, seu passaporte ganha um carimbo. Complete os ${dados.total_estacoes}!`}
        </p>

        <div className="mt-5 flex items-center gap-3">
          <div
            className="h-2.5 flex-1 overflow-hidden rounded-full bg-white/15"
            role="progressbar"
            aria-valuenow={dados.percentual_progresso}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-label="Carimbos conquistados"
          >
            <div
              className="h-full rounded-full bg-amarelo-400 transition-all"
              style={{ width: `${dados.percentual_progresso}%` }}
            />
          </div>
          <span className="shrink-0 font-titulo text-sm font-bold">
            {dados.estacoes_concluidas} de {dados.total_estacoes}
          </span>
        </div>
        <p className="mt-2 text-sm text-white/75">
          <strong className="font-titulo text-amarelo-400">
            {formatarPontos(dados.pontos_confirmados)}
          </strong>{' '}
          pontos no ranking
        </p>

        <div className="mt-6 grid gap-5 lg:grid-cols-[0.8fr_1.2fr]">
          <Capa />
          <PaginaIdentificacao dados={dados} />
        </div>

        <PaginaCarimbos dados={dados} />

        <p className="mt-5 text-center text-xs leading-relaxed text-white/60">
          A cada estação concluída, você concorre aos brindes do dia. Os pontos somam no ranking
          da semana, premiado no encerramento.
        </p>
      </section>

      <div className="flex flex-wrap gap-3">
        <Botao
          carregando={baixar.isPending}
          onClick={() => baixar.mutate()}
          iconeEsquerda={<Download className="h-4 w-4" aria-hidden />}
        >
          Baixar passaporte
        </Botao>
      </div>

      {dados.selo && (
        <Cartao className="border-amarelo-400 bg-amarelo-400/20">
          <div className="flex items-start gap-3">
            <Award className="mt-0.5 h-8 w-8 shrink-0 text-laranja-700" aria-hidden />
            <div>
              <h2 className="text-xl font-bold text-azul-900">Jornada concluída!</h2>
              <p className="mt-1 text-sm text-slate-700">
                {dados.estacoes_concluidas} de {dados.total_estacoes} estações concluídas
                {dados.concluido_em && ` em ${formatarData(dados.concluido_em)}`}.
              </p>
              {dados.mensagem_final && (
                <p className="mt-3 text-sm leading-relaxed text-slate-700">
                  {dados.mensagem_final}
                </p>
              )}
            </div>
          </div>
        </Cartao>
      )}

      <CartaoElegibilidade />
    </div>
  )
}

// --------------------------------------------------------------------------
// Aviso antes do primeiro dia
// --------------------------------------------------------------------------
/**
 * Contagem regressiva até o primeiro dia da campanha. Só aparece enquanto a
 * campanha não começou; os dias vêm do servidor, no fuso da fábrica.
 */
function AvisoDeInicio({ dias, dataInicio }: { dias: number; dataInicio: string }) {
  const [ano, mes, dia] = dataInicio.split('-').map(Number)
  // Data local, sem fuso: "2026-12-07" como meia-noite UTC cairia no dia 06.
  const inicio = new Date(ano, mes - 1, dia)
  const diaDaSemana = inicio.toLocaleDateString('pt-BR', { weekday: 'long' })
  const dataCurta = inicio.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' })

  return (
    <div className="mt-4 flex items-center gap-4 rounded-2xl bg-amarelo-400 px-4 py-3 text-azul-950 sm:px-5">
      <CalendarClock className="h-7 w-7 shrink-0" aria-hidden />
      <div className="min-w-0 flex-1">
        <p className="font-bold">
          {dias === 1
            ? `Sua jornada começa amanhã, ${dataCurta}`
            : `Sua jornada começa ${diaDaSemana}, ${dataCurta}`}
        </p>
        <p className="mt-0.5 text-sm">
          As estações abrem conforme o calendário. Seu passaporte já está pronto para os
          carimbos.
        </p>
      </div>
      {dias > 1 && (
        <div className="shrink-0 text-center" aria-label={`Faltam ${dias} dias`}>
          <p className="font-titulo text-3xl font-bold leading-none">{dias}</p>
          <p className="text-xs font-semibold">dias</p>
        </div>
      )}
    </div>
  )
}

// --------------------------------------------------------------------------
// Capa
// --------------------------------------------------------------------------
/**
 * A arte da capa aprovada pela Qualidade: borda dourada dupla, guilhoché,
 * foguete do tema, o símbolo de passaporte eletrônico e a marca Mallory.
 * Cantos transparentes, então a sombra acompanha o arredondado.
 */
function Capa() {
  return (
    <img
      src="/marca/passaporte-capa.webp"
      alt="Passaporte da Qualidade · Semana da Qualidade 2026 · Mallory"
      width={900}
      height={1282}
      className="mx-auto h-auto w-full max-w-sm self-start drop-shadow-[0_18px_24px_rgb(0_0_0/0.45)] lg:max-w-none"
    />
  )
}

// --------------------------------------------------------------------------
// Página de identificação
// --------------------------------------------------------------------------
/** Linha de máquina, como a dos passaportes: sem acento, espaços viram "<". */
function paraMrz(texto: string, tamanho: number): string {
  const limpo = texto
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toUpperCase()
    .replace(/[^A-Z0-9]+/g, '<')
  return limpo.padEnd(tamanho, '<').slice(0, tamanho)
}

function Campo({ rotulo, valor }: { rotulo: string; valor: string }) {
  return (
    <div className="min-w-0">
      {/* Como no desenho do passaporte do pacote: rótulo em negrito espaçado
          e valor em Space Grotesk 700. */}
      <p className="text-[9px] font-bold uppercase tracking-[0.18em] text-papel-marinho/55">
        {rotulo}
      </p>
      {/* Quebra em vez de cortar: no notebook a coluna fica estreita e o
          "…" escondia Validade e Destino. */}
      <p className="break-words font-titulo text-sm font-bold leading-snug text-papel-marinho">
        {valor}
      </p>
    </div>
  )
}

function PaginaIdentificacao({ dados }: { dados: PassaporteDados }) {
  return (
    <div className="overflow-hidden rounded-2xl bg-papel text-papel-marinho shadow-[0_18px_40px_-18px_rgb(0_0_0/0.6)]">
      <div className="flex items-center justify-between bg-azul-900 px-4 py-2.5 ring-1 ring-inset ring-white/10">
        <p className="text-[10px] font-semibold uppercase tracking-[0.25em] text-papel-dourado">
          Passaporte da Qualidade
        </p>
        <img
          src="/marca/sdq26-hashtag.jpg"
          alt="#SDQ26"
          width={700}
          height={160}
          className="h-4 w-auto"
        />
      </div>

      {/* O fundo de segurança cobre dados e assinatura; a linha de máquina,
          mais clara, fica lisa como no modelo. */}
      <div className="relative">
        <Guilloche centroX={62} />
        <div className="relative grid gap-4 p-4 sm:grid-cols-[auto_1fr] sm:p-5">
          <div className="flex flex-col items-center gap-1.5">
            <div className="relative flex h-28 w-24 items-center justify-center overflow-hidden rounded-lg border border-papel-marinho/30 bg-white/60">
              {/* Guilhoché laranja da moldura: só aparece enquanto não há foto. */}
              <Guilloche
                className="text-papel-tinta"
                rx={40}
                ry={19}
                elipses={28}
                amplitude={3.5}
                periodo={38}
                opacidade={0.2}
              />
              {dados.foto_url ? (
                // A API devolve o caminho relativo da foto assinada; sem a base
                // da API, o navegador buscaria a imagem no servidor do front.
                <img
                  src={urlArquivo(dados.foto_url) ?? undefined}
                  alt={`Foto de ${dados.nome_completo}`}
                  className="relative h-full w-full object-cover"
                />
              ) : (
                <Rocket
                  className="relative h-12 w-12 text-papel-tinta"
                  strokeWidth={1.6}
                  aria-hidden
                />
              )}
            </div>
            <p className="text-[9px] font-semibold uppercase tracking-[0.2em] text-papel-marinho/60">
              Tripulante{dados.turno ? ` · ${dados.turno}` : ''}
            </p>
          </div>

          <div className="grid grid-cols-2 gap-x-4 gap-y-2.5">
            <Campo rotulo="Tipo" valor="P" />
            <Campo rotulo="Código" valor="SDQ26" />
            <div className="col-span-2">
              <Campo rotulo="Passaporte nº" valor={`SDQ26-${dados.matricula}`} />
            </div>
            <div className="col-span-2">
              <Campo rotulo="Nome completo" valor={dados.nome_completo} />
            </div>
            <Campo rotulo="RE" valor={dados.matricula} />
            <Campo rotulo="Turno" valor={dados.turno ?? '—'} />
            <div className="col-span-2">
              <Campo rotulo="Área / setor" valor={dados.setor ?? '—'} />
            </div>
            <Campo
              rotulo="Emissão"
              valor={dados.iniciado_em ? formatarData(dados.iniciado_em) : '—'}
            />
            <Campo rotulo="Validade" valor="Por toda a jornada" />
            <div className="col-span-2">
              <Campo
                rotulo="Destino"
                valor={dados.tema ?? 'Qualidade: impulsionando o desempenho'}
              />
            </div>
          </div>
        </div>

        <div className="relative px-4 pb-3 sm:px-5">
          <p className="truncate font-assinatura text-2xl leading-none text-papel-marinho">
            {dados.nome_completo}
          </p>
          <div className="mt-1 border-t border-papel-marinho/40 pt-1 text-[9px] font-semibold uppercase tracking-[0.2em] text-papel-marinho/55">
            Assinatura do titular
          </div>
        </div>
      </div>

      <div
        className="overflow-hidden border-t border-papel-marinho/15 bg-white/40 px-4 py-2.5 font-mono text-[10px] leading-relaxed tracking-[0.12em] text-papel-marinho/80 sm:px-5 sm:text-xs"
        aria-hidden
      >
        <p className="truncate">P&lt;SDQ26{paraMrz(dados.nome_completo, 30)}</p>
        <p className="truncate">
          {paraMrz(dados.matricula, 9)}&lt;&lt;MALLORY&lt;QUALIDADE&lt;2026&lt;&lt;&lt;&lt;&lt;0
          {dados.estacoes_concluidas}
        </p>
      </div>
    </div>
  )
}

// --------------------------------------------------------------------------
// Carimbos
// --------------------------------------------------------------------------
function PaginaCarimbos({ dados }: { dados: PassaporteDados }) {
  return (
    <div className="relative mt-5 overflow-hidden rounded-2xl bg-papel p-4 text-papel-marinho shadow-[0_18px_40px_-18px_rgb(0_0_0/0.6)] sm:p-6">
      <Guilloche centroX={40} opacidade={0.06} />
      <div className="relative flex items-center justify-between border-b border-papel-marinho/15 pb-2">
        <h2 className="font-sans text-[11px] font-semibold uppercase tracking-[0.25em]">
          Carimbos da jornada
        </h2>
        <span className="font-mono text-xs text-papel-marinho/70">
          {dados.estacoes_concluidas}/{dados.total_estacoes}
        </span>
      </div>

      <ul className="relative mt-4 grid grid-cols-2 gap-x-3 gap-y-5 sm:grid-cols-3">
        {dados.estacoes.map((estacao) => {
          const concluida = estacao.status === 'CONCLUIDA'
          return (
            <li key={estacao.ordem} className="flex flex-col items-center text-center">
              {concluida ? (
                <Carimbo atitude={estacao.atitude} className="h-28 w-28 sm:h-32 sm:w-32" />
              ) : (
                <CarimboVazio
                  ordem={estacao.ordem}
                  atitude={estacao.atitude}
                  className="h-28 w-28 sm:h-32 sm:w-32"
                />
              )}
              <p className="mt-1.5 line-clamp-2 text-xs font-semibold text-papel-marinho">
                {estacao.nome}
              </p>
              <p className="text-[11px] text-papel-marinho/60">
                {concluida
                  ? `${formatarPontos(estacao.pontos)} pts`
                  : ROTULO_STATUS_ESTACAO[estacao.status]}
              </p>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

/**
 * Elegibilidade à premiação do próprio participante (seção 21).
 *
 * O critério e o motivo vêm prontos do servidor; a tela só os apresenta, para
 * que nenhuma regra de elegibilidade fique duplicada aqui.
 */
function CartaoElegibilidade() {
  const elegibilidade = useQuery({
    queryKey: ['minha-elegibilidade'],
    queryFn: async () =>
      (await api.get<MinhaElegibilidade>('/api/v1/jornada/elegibilidade')).data,
    retry: false,
  })

  const dados = elegibilidade.data
  if (!dados || !dados.premiacao_habilitada) return null

  return (
    <Cartao
      className={
        dados.elegivel ? 'border-emerald-200 bg-emerald-50/60' : 'border-slate-200'
      }
    >
      <div className="flex gap-3">
        <Gift
          className={`mt-0.5 h-5 w-5 shrink-0 ${
            dados.elegivel ? 'text-emerald-700' : 'text-slate-400'
          }`}
          aria-hidden
        />
        <div>
          <h2 className="font-semibold text-azul-900">
            {dados.elegivel
              ? 'Você está elegível à premiação'
              : 'Você ainda não está elegível à premiação'}
          </h2>
          <p className="mt-1 text-sm text-slate-600">{dados.motivo}</p>
          <p className="mt-1 text-xs text-slate-500">
            {dados.estacoes_concluidas} de {dados.total_estacoes} estações concluídas.
            Não há pontuação mínima: basta concluir a jornada dentro do período.
          </p>
        </div>
      </div>
    </Cartao>
  )
}
