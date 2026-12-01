import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Gift, Send } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Alerta, Botao, Campo, Cartao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { formatarPontos } from '@/lib/formato'
import type { BeneficioDisponivel, MinhaSugestao } from '@/lib/tipos'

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
 * Obrigatória para concluir a estação. A organização avalia e dá a nota, que
 * soma no ranking até o teto da campanha; a melhor ideia ainda ganha um
 * prêmio. Nenhuma nota é atribuída automaticamente.
 */
export function FormularioSugestao({ aoEnviar, jaEnviou = false, pontuacaoMaxima, parte }: Props) {
  const valePontos = Number(pontuacaoMaxima ?? 0) > 0
  const clienteQuery = useQueryClient()
  const [onde, setOnde] = useState('')
  const [problema, setProblema] = useState('')
  const [descricao, setDescricao] = useState('')
  const [beneficios, setBeneficios] = useState<string[]>([])
  const [erro, setErro] = useState<string | null>(null)
  const [enviadas, setEnviadas] = useState(0)

  const disponiveis = useQuery({
    queryKey: ['beneficios-sugestao'],
    queryFn: async () =>
      (await api.get<BeneficioDisponivel[]>('/api/v1/jornada/sugestoes/beneficios')).data,
    staleTime: 10 * 60 * 1000,
  })

  const enviar = useMutation({
    mutationFn: async () =>
      (
        await api.post<MinhaSugestao>('/api/v1/jornada/sugestoes', {
          onde,
          problema,
          descricao,
          beneficios,
        })
      ).data,
    onSuccess: (dados) => {
      setErro(null)
      setEnviadas((atual) => atual + 1)
      setOnde('')
      setProblema('')
      setDescricao('')
      setBeneficios([])
      void clienteQuery.invalidateQueries({ queryKey: ['minhas-sugestoes'] })
      void clienteQuery.invalidateQueries({ queryKey: ['minha-jornada'] })
      void clienteQuery.invalidateQueries({ queryKey: ['desafio'] })
      aoEnviar?.(dados)
    },
    onError: (falha) => setErro(mensagemDeErro(falha)),
  })

  function alternar(codigo: string) {
    setBeneficios((atual) =>
      atual.includes(codigo) ? atual.filter((item) => item !== codigo) : [...atual, codigo],
    )
  }

  const valido =
    onde.trim().length > 0 &&
    problema.trim().length > 0 &&
    descricao.trim().length >= MIN_CARACTERES

  function aoSubmeter(evento: FormEvent) {
    evento.preventDefault()
    if (!valido) {
      setErro('Preencha onde, o problema e a sua sugestão.')
      return
    }
    enviar.mutate()
  }

  return (
    <Cartao>
      <span className="inline-flex rounded-full bg-amarelo-400 px-2.5 py-1 text-xs font-bold text-azul-900">
        {[
          parte ? `Parte ${parte}` : null,
          'Obrigatória',
          valePontos ? `Vale até ${formatarPontos(pontuacaoMaxima)} pontos` : null,
        ]
          .filter(Boolean)
          .join(' · ')}
      </span>
      <h2 className="mt-3 text-xl font-bold text-slate-900">Ideia que Vale</h2>
      <p className="mt-1 text-[15px] leading-relaxed text-slate-600">
        Sugira uma ideia que contribua para melhorar nossos produtos e processos, reduzir custos
        ou até criar um novo produto. Pode ser simples: muitas das melhores ideias são.
      </p>
      {/* A faixa do prêmio do original (.prize): amarela, texto marinho. */}
      <p className="mt-3 flex items-center gap-3.5 rounded-[14px] bg-amarelo-400 px-[18px] py-3.5 text-sm font-semibold text-azul-900">
        <Gift className="h-5 w-5 shrink-0" aria-hidden />
        {valePontos
          ? 'A organização avalia cada ideia e dá a nota, que soma no ranking. A melhor ainda ganha um produto Mallory!'
          : 'Uma equipe vai avaliar todas as ideias. A melhor ganha um produto Mallory!'}
      </p>

      {enviadas > 0 && (
        <div className="mt-4">
          <Alerta tipo="sucesso" titulo="Ideia enviada! Obrigado.">
            Ela entrou no banco de ideias da SDQ26 e vai ser avaliada pela equipe. Se quiser,
            mande outra.
          </Alerta>
        </div>
      )}
      {jaEnviou && enviadas === 0 && (
        <div className="mt-4">
          <Alerta tipo="info">
            Você já enviou uma ideia nesta campanha. Pode mandar outra
            {valePontos ? ', mas só a primeira recebe nota no ranking' : ''}.
          </Alerta>
        </div>
      )}
      {erro && (
        <div className="mt-4">
          <Alerta tipo="erro">{erro}</Alerta>
        </div>
      )}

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
            Qual é a sua sugestão?
          </label>
          <textarea
            id="sugestao-ideia"
            rows={4}
            value={descricao}
            onChange={(e) => setDescricao(e.target.value)}
            maxLength={4000}
            placeholder="O que você mudaria? Como?"
            className="w-full rounded-xl border border-slate-300 px-4 py-3 text-base text-slate-900 focus:border-laranja-500"
          />
        </div>

        <fieldset>
          <legend className="rotulo">
            O que essa melhoria traz? <span className="font-normal text-slate-500">(pode marcar mais de um)</span>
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

        <Botao
          type="submit"
          variante="secundario"
          carregando={enviar.isPending}
          iconeEsquerda={<Send className="h-4 w-4" aria-hidden />}
        >
          {enviadas > 0 ? 'Enviar outra ideia' : 'Enviar minha ideia'}
        </Botao>
      </form>
    </Cartao>
  )
}
