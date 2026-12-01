import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Scale, Search } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Avatar } from '@/componentes/Avatar'
import { Alerta, Botao, Campo, Carregando, Cartao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { formatarDataHora, formatarPontos } from '@/lib/formato'
import { ROTULO_ORIGEM_PONTO } from '@/lib/rotulos'
import type {
  Lancamento,
  Mensagem,
  PontuacaoParticipante,
} from '@/lib/tipos'

/** Pontos por pessoa, extrato e ajuste manual — Pontuação, no menu da gestão. */
export function PainelPontuacao({ campanhaId }: { campanhaId: number }) {
  const clienteQuery = useQueryClient()

  const [busca, setBusca] = useState('')
  const [termo, setTermo] = useState('')
  const [aviso, setAviso] = useState<string | null>(null)
  const [erro, setErro] = useState<string | null>(null)
  const [ajustando, setAjustando] = useState<PontuacaoParticipante | null>(null)
  const [extratoDe, setExtratoDe] = useState<number | null>(null)


  const lista = useQuery({
    queryKey: ['campanha', campanhaId, 'pontuacao', termo],
    queryFn: async () =>
      (
        await api.get<PontuacaoParticipante[]>(
          `/api/v1/campanhas/${campanhaId}/pontuacao`,
          { params: { busca: termo || undefined } },
        )
      ).data,
  })

  const extrato = useQuery({
    queryKey: ['campanha', campanhaId, 'extrato', extratoDe],
    enabled: extratoDe !== null,
    queryFn: async () =>
      (
        await api.get<Lancamento[]>(
          `/api/v1/campanhas/${campanhaId}/pontuacao/extrato/${extratoDe}`,
        )
      ).data,
  })

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-azul-900">Pontuação</h1>
        <p className="mt-1 text-sm text-slate-600">
          Os pontos de cada pessoa, o extrato de onde vieram e o ajuste manual, com motivo.
        </p>
      </div>

      {aviso && <Alerta tipo="sucesso">{aviso}</Alerta>}
      {erro && <Alerta tipo="erro">{erro}</Alerta>}

      {ajustando && (
        <FormularioAjuste
          campanhaId={campanhaId}
          participante={ajustando}
          aoFechar={() => setAjustando(null)}
          aoConcluir={(mensagem) => {
            setErro(null)
            setAviso(mensagem)
            setAjustando(null)
            void clienteQuery.invalidateQueries({ queryKey: ['campanha', campanhaId] })
          }}
          aoFalhar={(mensagem) => {
            setAviso(null)
            setErro(mensagem)
          }}
        />
      )}

      <Cartao>
        <form
          onSubmit={(evento: FormEvent) => {
            evento.preventDefault()
            setTermo(busca.trim())
          }}
          className="flex flex-wrap items-end gap-3"
        >
          <div className="min-w-[200px] flex-1">
            <Campo
              rotulo="Buscar participante"
              value={busca}
              onChange={(e) => setBusca(e.target.value)}
              placeholder="Nome ou matrícula"
            />
          </div>
          <Botao type="submit" iconeEsquerda={<Search className="h-4 w-4" aria-hidden />}>
            Buscar
          </Botao>
        </form>

        {lista.isPending ? (
          <Carregando texto="Carregando pontuação…" />
        ) : lista.isError ? (
          <div className="mt-4">
            <Alerta tipo="erro">{mensagemDeErro(lista.error)}</Alerta>
          </div>
        ) : lista.data.length === 0 ? (
          <p className="py-10 text-center text-sm text-slate-500">
            Nenhum participante encontrado.
          </p>
        ) : (
          <ul className="mt-5 divide-y divide-slate-200">
            {lista.data.map((linha) => (
              <li key={linha.usuario.id} className="py-4">
                <div className="flex flex-wrap items-center gap-3">
                  <Avatar
                    nome={linha.usuario.nome_completo}
                    fotoUrl={linha.usuario.foto_url}
                    tamanho="p"
                  />

                  <div className="min-w-0 flex-1">
                    <p className="truncate font-semibold text-slate-800">
                      {linha.usuario.nome_completo}
                    </p>
                    <p className="truncate text-xs text-slate-500">
                      {linha.usuario.matricula} · {linha.respostas_enviadas} resposta(s) ·{' '}
                      {linha.estacoes_concluidas} estação(ões) concluída(s)
                      {Number(linha.pontos_perdidos_atraso) > 0 &&
                        ` · ${formatarPontos(linha.pontos_perdidos_atraso)} perdidos por atraso`}
                    </p>
                  </div>

                  {linha.itens_pendentes > 0 && (
                    <span className="rounded-full bg-azul-50 px-2.5 py-1 text-[11px] font-semibold text-azul-900">
                      {linha.itens_pendentes} a avaliar
                    </span>
                  )}

                  <p className="shrink-0 text-right text-lg font-bold text-azul-900">
                    {formatarPontos(linha.pontos_confirmados)}
                  </p>

                  <div className="flex gap-1">
                    <Botao
                      variante="sutil"
                      onClick={() =>
                        setExtratoDe(
                          extratoDe === linha.usuario.id ? null : linha.usuario.id,
                        )
                      }
                    >
                      {extratoDe === linha.usuario.id ? 'Fechar' : 'Extrato'}
                    </Botao>
                    <Botao
                      variante="sutil"
                      onClick={() => setAjustando(linha)}
                      iconeEsquerda={<Scale className="h-4 w-4" aria-hidden />}
                    >
                      <span className="sr-only sm:not-sr-only">Ajustar</span>
                    </Botao>
                  </div>
                </div>

                {extratoDe === linha.usuario.id && (
                  <div className="mt-3 rounded-xl bg-slate-50 p-4">
                    {extrato.isPending ? (
                      <Carregando texto="Carregando extrato…" />
                    ) : extrato.data && extrato.data.length > 0 ? (
                      <ul className="divide-y divide-slate-200">
                        {extrato.data.map((lancamento) => (
                          <li
                            key={lancamento.id}
                            className="flex flex-wrap items-center gap-3 py-2 text-sm"
                          >
                            <span className="rounded-full bg-white px-2.5 py-1 text-[11px] font-semibold text-slate-600">
                              {ROTULO_ORIGEM_PONTO[lancamento.origem]}
                            </span>
                            <div className="min-w-0 flex-1">
                              <p className="truncate text-slate-700">
                                {lancamento.descricao}
                              </p>
                              {lancamento.observacao && (
                                <p className="truncate text-xs text-slate-500">
                                  {lancamento.observacao}
                                </p>
                              )}
                              <p className="text-xs text-slate-400">
                                {formatarDataHora(lancamento.criado_em)}
                              </p>
                            </div>
                            <span
                              className={`shrink-0 font-bold ${
                                Number(lancamento.pontos) < 0
                                  ? 'text-red-600'
                                  : 'text-emerald-700'
                              }`}
                            >
                              {Number(lancamento.pontos) > 0 ? '+' : ''}
                              {formatarPontos(lancamento.pontos)}
                            </span>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="text-sm text-slate-500">Nenhum lançamento ainda.</p>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </Cartao>
    </div>
  )
}

// --------------------------------------------------------------------------
interface AjusteProps {
  campanhaId: number
  participante: PontuacaoParticipante
  aoFechar: () => void
  aoConcluir: (mensagem: string) => void
  aoFalhar: (mensagem: string) => void
}

function FormularioAjuste({
  campanhaId,
  participante,
  aoFechar,
  aoConcluir,
  aoFalhar,
}: AjusteProps) {
  const [pontos, setPontos] = useState('')
  const [motivo, setMotivo] = useState('')

  const ajustar = useMutation({
    mutationFn: async () => {
      const resposta = await api.post<Mensagem>(
        `/api/v1/campanhas/${campanhaId}/pontuacao/ajuste`,
        { usuario_id: participante.usuario.id, pontos, motivo },
      )
      return resposta.data
    },
    onSuccess: (dados) => aoConcluir(dados.mensagem),
    onError: (falha) => aoFalhar(mensagemDeErro(falha)),
  })

  const valido = pontos !== '' && Number(pontos) !== 0 && motivo.trim().length >= 5

  return (
    <Cartao>
      <h2 className="text-lg font-bold text-azul-900">
        Ajustar pontos de {participante.usuario.nome_completo}
      </h2>
      <p className="mt-1 text-sm text-slate-600">
        O ajuste entra como lançamento novo, sem alterar nem apagar os anteriores. Fica
        registrado na auditoria com o motivo informado.
      </p>

      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <Campo
          rotulo="Pontos"
          type="number"
          step="0.01"
          value={pontos}
          onChange={(e) => setPontos(e.target.value)}
          auxiliar="Positivo soma, negativo desconta."
        />
        <Campo
          rotulo="Motivo"
          value={motivo}
          onChange={(e) => setMotivo(e.target.value)}
          auxiliar="Mínimo de 5 caracteres."
        />
      </div>

      <div className="mt-4 flex flex-wrap gap-3">
        <Botao
          variante="secundario"
          carregando={ajustar.isPending}
          disabled={!valido}
          onClick={() => ajustar.mutate()}
        >
          Lançar ajuste
        </Botao>
        <Botao variante="sutil" onClick={aoFechar}>
          Cancelar
        </Botao>
      </div>
    </Cartao>
  )
}
