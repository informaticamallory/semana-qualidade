import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarClock, Send, Users } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { EscolherAnexo, LIMITE_ANEXO_MB, problemaDoAnexo } from '@/componentes/AnexoDaIdeia'
import { Alerta, Botao, Campo, Cartao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { formatarData, formatarPontos } from '@/lib/formato'
import type { BeneficioDisponivel, MinhaSugestao, PrazoDasIdeias } from '@/lib/tipos'

const MIN_CARACTERES = 10

interface Props {
  aoEnviar?: (sugestao: MinhaSugestao) => void
  jaEnviou?: boolean
  /** Nota máxima da campanha; "0.00" (ou ausente) = a ideia não soma pontos. */
  pontuacaoMaxima?: string
  /** Na Melhoria em Cadeia a ideia é a parte 2; fora dela, sem número. */
  parte?: number
}

/**
 * Ideia que Vale (estação Melhorar, dossiê SDQ26).
 *
 * Onde, qual o problema ou oportunidade, qual a sugestão e o que ela traz.
 * Opcional: a estação conclui com o jogo (decisão da Qualidade, 04/12/2026).
 * Uma equipe avalia e dá a nota, que soma no ranking até o teto da campanha.
 * Nenhuma nota é atribuída automaticamente. Com prazo na campanha
 * (``sugestoes_ate``), a tela avisa o último dia e, depois dele, fecha o
 * formulário; quem recusa o envio é o servidor.
 */
export function FormularioSugestao({ aoEnviar, jaEnviou = false, pontuacaoMaxima, parte }: Props) {
  const valePontos = Number(pontuacaoMaxima ?? 0) > 0
  const clienteQuery = useQueryClient()
  const [onde, setOnde] = useState('')
  const [problema, setProblema] = useState('')
  const [descricao, setDescricao] = useState('')
  const [beneficios, setBeneficios] = useState<string[]>([])
  // Anexo opcional: imagem ou PDF para sugerir um projeto (pedido de 07/12/2026).
  const [arquivo, setArquivo] = useState<File | null>(null)
  const [erro, setErro] = useState<string | null>(null)
  const [avisoAnexo, setAvisoAnexo] = useState<string | null>(null)
  const [enviadas, setEnviadas] = useState(0)

  const disponiveis = useQuery({
    queryKey: ['beneficios-sugestao'],
    queryFn: async () =>
      (await api.get<BeneficioDisponivel[]>('/api/v1/jornada/sugestoes/beneficios')).data,
    staleTime: 10 * 60 * 1000,
  })

  const prazo = useQuery({
    queryKey: ['prazo-ideias'],
    queryFn: async () => (await api.get<PrazoDasIdeias>('/api/v1/jornada/sugestoes/prazo')).data,
    staleTime: 60 * 1000,
  })
  const encerrado = prazo.data?.encerrado ?? false
  const ultimoDia = prazo.data?.sugestoes_ate ?? null

  const enviar = useMutation({
    // A ideia vai primeiro; o anexo, em seguida, para a mesma ideia. Se só o
    // anexo falhar, a ideia já está salva e a pessoa pode anexar de novo na
    // lista "Suas ideias".
    mutationFn: async () => {
      const ideia = (
        await api.post<MinhaSugestao>('/api/v1/jornada/sugestoes', {
          onde,
          problema,
          descricao,
          beneficios,
        })
      ).data
      if (!arquivo) return { ideia, falhaAnexo: null }
      try {
        const formulario = new FormData()
        formulario.append('arquivo', arquivo)
        const comAnexo = (
          await api.post<MinhaSugestao>(`/api/v1/jornada/sugestoes/${ideia.id}/anexo`, formulario)
        ).data
        return { ideia: comAnexo, falhaAnexo: null }
      } catch (falha) {
        return { ideia, falhaAnexo: mensagemDeErro(falha) }
      }
    },
    onSuccess: ({ ideia: dados, falhaAnexo }) => {
      setErro(null)
      setAvisoAnexo(
        falhaAnexo
          ? `A ideia foi enviada, mas o anexo não: ${falhaAnexo} Você pode anexar de novo em "Suas ideias".`
          : null,
      )
      setEnviadas((atual) => atual + 1)
      setOnde('')
      setProblema('')
      setDescricao('')
      setBeneficios([])
      setArquivo(null)
      void clienteQuery.invalidateQueries({ queryKey: ['minhas-sugestoes'] })
      void clienteQuery.invalidateQueries({ queryKey: ['minha-jornada'] })
      void clienteQuery.invalidateQueries({ queryKey: ['desafio'] })
      aoEnviar?.(dados)
    },
    onError: (falha) => {
      setErro(mensagemDeErro(falha))
      // Se o prazo venceu com a página aberta, a tela fecha o formulário.
      void clienteQuery.invalidateQueries({ queryKey: ['prazo-ideias'] })
    },
  })

  function alternar(codigo: string) {
    setBeneficios((atual) =>
      atual.includes(codigo) ? atual.filter((item) => item !== codigo) : [...atual, codigo],
    )
  }

  const tamanhoIdeia = descricao.trim().length

  /** Diz exatamente o que falta, em vez de uma mensagem única para tudo. */
  function oQueFalta(): string | null {
    const vazios = [
      onde.trim() ? null : 'onde',
      problema.trim() ? null : 'o problema',
      tamanhoIdeia ? null : 'a sua ideia',
    ].filter(Boolean)
    if (vazios.length > 0) {
      const lista =
        vazios.length === 1
          ? vazios[0]
          : `${vazios.slice(0, -1).join(', ')} e ${vazios[vazios.length - 1]}`
      return `Preencha ${lista}.`
    }
    if (tamanhoIdeia < MIN_CARACTERES) {
      return `Conte um pouco mais da sua ideia: pelo menos ${MIN_CARACTERES} caracteres (agora tem ${tamanhoIdeia}).`
    }
    return null
  }

  function aoSubmeter(evento: FormEvent) {
    evento.preventDefault()
    const falta = oQueFalta()
    if (falta) {
      setErro(falta)
      return
    }
    const problemaAnexo = arquivo ? problemaDoAnexo(arquivo) : null
    if (problemaAnexo) {
      setErro(problemaAnexo)
      return
    }
    enviar.mutate()
  }

  return (
    <Cartao>
      <span className="inline-flex rounded-full bg-amarelo-400 px-2.5 py-1 text-xs font-bold text-azul-900">
        {[
          parte ? `Parte ${parte}` : null,
          'Opcional',
          valePontos ? `Vale até ${formatarPontos(pontuacaoMaxima)} pontos` : null,
        ]
          .filter(Boolean)
          .join(' · ')}
      </span>
      <h2 className="mt-3 text-xl font-bold text-slate-900">Ideia que Vale</h2>
      <p className="mt-1 text-[15px] leading-relaxed text-slate-600">
        Sugira uma ideia que contribua para melhorar nossos produtos e processos, reduzir custos ou
        até criar um novo produto. Pode ser simples: muitas das melhores ideias são.
      </p>
      {/* A faixa do original (.prize), amarela com texto marinho; sem o
          anúncio de prêmio, só que a equipe avalia. */}
      <p className="mt-3 flex items-center gap-3.5 rounded-[14px] bg-amarelo-400 px-[18px] py-3.5 text-sm font-semibold text-azul-900">
        <Users className="h-5 w-5 shrink-0" aria-hidden />
        {valePontos
          ? 'Uma equipe vai avaliar todas as ideias. A nota soma no ranking.'
          : 'Uma equipe vai avaliar todas as ideias.'}
      </p>

      {ultimoDia && !encerrado && (
        <p className="mt-3 flex items-start gap-2 text-sm font-semibold text-azul-900">
          <CalendarClock className="mt-0.5 h-4 w-4 shrink-0 text-laranja-500" aria-hidden />
          Envie sua ideia até {formatarData(ultimoDia)}, às 23h59.
        </p>
      )}

      {encerrado && (
        <div className="mt-4">
          <Alerta tipo="info" titulo="Prazo encerrado">
            O envio de ideias terminou em {formatarData(ultimoDia)}. Agora a equipe está avaliando
            as ideias.
          </Alerta>
        </div>
      )}

      {enviadas > 0 && (
        <div className="mt-4">
          <Alerta tipo="sucesso" titulo="Ideia enviada! Obrigado.">
            Ela entrou no banco de ideias da SDQ26 e vai ser avaliada pela equipe. Se quiser, mande
            outra.
          </Alerta>
        </div>
      )}
      {jaEnviou && enviadas === 0 && !encerrado && (
        <div className="mt-4">
          <Alerta tipo="info">
            Você já enviou uma ideia nesta campanha. Pode mandar outra
            {valePontos ? ', mas só a primeira recebe nota no ranking' : ''}.
          </Alerta>
        </div>
      )}
      {avisoAnexo && (
        <div className="mt-4">
          <Alerta tipo="info">{avisoAnexo}</Alerta>
        </div>
      )}
      {erro && (
        <div className="mt-4">
          <Alerta tipo="erro">{erro}</Alerta>
        </div>
      )}

      {!encerrado && (
        <form onSubmit={aoSubmeter} className="mt-5 space-y-4" noValidate>
          <Campo
            rotulo="Onde? (processo, produto, setor ou outro)"
            value={onde}
            onChange={(e) => setOnde(e.target.value)}
            maxLength={200}
            placeholder="Ex.: processo de montagem, embalagem do produto, Expedição"
            autoComplete="off"
          />
          <div>
            <label className="rotulo" htmlFor="problema-ideia">
              Qual é o problema ou oportunidade?
            </label>
            <textarea
              id="problema-ideia"
              rows={3}
              value={problema}
              onChange={(e) => setProblema(e.target.value)}
              maxLength={4000}
              placeholder="O que acontece hoje que poderia ser melhor?"
              className="w-full rounded-xl border border-slate-300 px-4 py-3 text-base text-slate-900 focus:border-laranja-500"
            />
          </div>
          <div>
            <label className="rotulo" htmlFor="sugestao-ideia">
              Qual é a sua ideia?
            </label>
            <textarea
              id="sugestao-ideia"
              rows={4}
              value={descricao}
              onChange={(e) => setDescricao(e.target.value)}
              maxLength={4000}
              placeholder="O que você mudaria? Como?"
              aria-describedby="sugestao-ideia-ajuda"
              className="w-full rounded-xl border border-slate-300 px-4 py-3 text-base text-slate-900 focus:border-laranja-500"
            />
            <p id="sugestao-ideia-ajuda" className="mt-1 text-xs text-slate-500">
              Pelo menos {MIN_CARACTERES} caracteres.
              {tamanhoIdeia > 0 && tamanhoIdeia < MIN_CARACTERES &&
                ` Faltam ${MIN_CARACTERES - tamanhoIdeia}.`}
            </p>
          </div>

          <fieldset>
            <legend className="rotulo">
              O que essa melhoria traz?{' '}
              <span className="font-normal text-slate-500">(pode marcar mais de um)</span>
            </legend>
            <div className="mt-1 flex flex-wrap gap-2">
              {disponiveis.data?.map((beneficio) => {
                const marcado = beneficios.includes(beneficio.codigo)
                return (
                  <button
                    key={beneficio.codigo}
                    type="button"
                    aria-pressed={marcado}
                    onClick={() => alternar(beneficio.codigo)}
                    className={`min-h-11 rounded-full border-2 px-4 text-sm font-semibold transition-colors ${
                      marcado
                        ? 'border-azul-900 bg-azul-900 text-white'
                        : 'border-slate-200 bg-white text-slate-900 hover:border-slate-300'
                    }`}
                  >
                    {beneficio.rotulo}
                  </button>
                )
              })}
            </div>
          </fieldset>

          <div>
            <p className="rotulo">
              Quer mostrar um projeto?{' '}
              <span className="font-normal text-slate-500">
                (opcional: uma imagem ou um PDF, até {LIMITE_ANEXO_MB} MB)
              </span>
            </p>
            <div className="mt-1">
              <EscolherAnexo
                arquivo={arquivo}
                desabilitado={enviar.isPending}
                aoEscolher={(escolhido) => {
                  setArquivo(escolhido)
                  setErro(escolhido ? problemaDoAnexo(escolhido) : null)
                }}
              />
            </div>
          </div>

          <Botao
            type="submit"
            variante="secundario"
            carregando={enviar.isPending}
            iconeEsquerda={<Send className="h-4 w-4" aria-hidden />}
          >
            {enviadas > 0 ? 'Enviar outra ideia' : 'Enviar minha ideia'}
          </Botao>
        </form>
      )}
    </Cartao>
  )
}
