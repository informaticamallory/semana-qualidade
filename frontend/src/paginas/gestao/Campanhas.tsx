import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarPlus, Eye, Pencil, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { SeloTeste } from '@/componentes/AmbienteDeTeste'
import { ExcluirCampanha } from '@/componentes/ExcluirCampanha'
import { Alerta, Botao, Campo, Carregando, Cartao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { formatarData } from '@/lib/formato'
import { ROTULO_STATUS_CAMPANHA, TOM_STATUS_CAMPANHA } from '@/lib/rotulos'
import type { CampanhaDetalhe, CampanhaResumo, Pagina } from '@/lib/tipos'

function hojeISO(): string {
  return new Date().toISOString().slice(0, 10)
}

function somarDias(iso: string, dias: number): string {
  const data = new Date(`${iso}T12:00:00`)
  data.setDate(data.getDate() + dias)
  return data.toISOString().slice(0, 10)
}

export default function Campanhas() {
  const clienteQuery = useQueryClient()
  const [formularioAberto, setFormularioAberto] = useState(false)
  const local = useLocation()
  const [erro, setErro] = useState<string | null>(null)
  // A exclusão feita na página da campanha volta para cá com o aviso.
  const [aviso, setAviso] = useState<string | null>(
    (local.state as { aviso?: string } | null)?.aviso ?? null,
  )
  const [excluindo, setExcluindo] = useState<CampanhaResumo | null>(null)

  const [nome, setNome] = useState('Semana da Qualidade Mallory 2026')
  const [inicio, setInicio] = useState(hojeISO())
  const [fim, setFim] = useState(somarDias(hojeISO(), 5))

  const lista = useQuery({
    queryKey: ['campanhas'],
    queryFn: async () =>
      (await api.get<Pagina<CampanhaResumo>>('/api/v1/campanhas')).data,
  })

  const criar = useMutation({
    mutationFn: async () => {
      const resposta = await api.post<CampanhaDetalhe>('/api/v1/campanhas', {
        nome,
        data_inicio: inicio,
        data_fim: fim,
        tema: 'Qualidade: impulsionando o desempenho',
        subtitulo: 'Cada atitude faz a diferença nos nossos resultados.',
        hashtag: '#SDQ26',
      })
      return resposta.data
    },
    onSuccess: () => {
      setErro(null)
      setFormularioAberto(false)
      void clienteQuery.invalidateQueries({ queryKey: ['campanhas'] })
    },
    onError: (falha) => setErro(mensagemDeErro(falha)),
  })

  function aoCriar(evento: FormEvent) {
    evento.preventDefault()
    criar.mutate()
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-azul-900">Campanhas</h1>
        <Botao
          variante="secundario"
          onClick={() => setFormularioAberto((aberto) => !aberto)}
          iconeEsquerda={<CalendarPlus className="h-4 w-4" aria-hidden />}
        >
          {formularioAberto ? 'Fechar' : 'Nova campanha'}
        </Botao>
      </div>

      {aviso && <Alerta tipo="sucesso">{aviso}</Alerta>}
      {erro && <Alerta tipo="erro">{erro}</Alerta>}

      {formularioAberto && (
        <Cartao>
          <h2 className="text-lg font-bold text-azul-900">Nova campanha</h2>
          <p className="mt-1 text-sm text-slate-600">
            A campanha nasce em rascunho. Você define estações, calendário e perguntas antes de
            publicar.
          </p>

          <form onSubmit={aoCriar} className="mt-4 grid gap-4 sm:grid-cols-2" noValidate>
            <div className="sm:col-span-2">
              <Campo
                rotulo="Nome da campanha"
                value={nome}
                onChange={(e) => setNome(e.target.value)}
                required
              />
            </div>
            <Campo
              rotulo="Início"
              type="date"
              value={inicio}
              onChange={(e) => setInicio(e.target.value)}
              required
            />
            <Campo
              rotulo="Encerramento"
              type="date"
              value={fim}
              onChange={(e) => setFim(e.target.value)}
              required
              erro={fim < inicio ? 'O encerramento não pode vir antes do início.' : undefined}
            />
            <div className="sm:col-span-2">
              <Botao type="submit" carregando={criar.isPending} disabled={fim < inicio}>
                Criar campanha
              </Botao>
            </div>
          </form>
        </Cartao>
      )}

      <Cartao>
        {lista.isPending ? (
          <Carregando texto="Carregando campanhas…" />
        ) : lista.isError ? (
          <Alerta tipo="erro">{mensagemDeErro(lista.error)}</Alerta>
        ) : lista.data.itens.length === 0 ? (
          <p className="py-10 text-center text-sm text-slate-500">
            Nenhuma campanha ainda. Crie a primeira para montar a jornada.
          </p>
        ) : (
          <ul className="divide-y divide-slate-200">
            {lista.data.itens.map((campanha) => (
              <li key={campanha.id} className="flex flex-wrap items-center gap-3 py-4">
                <span
                  className="h-10 w-1.5 shrink-0 rounded-full"
                  style={{ backgroundColor: campanha.cor_primaria }}
                  aria-hidden
                />
                <div className="min-w-[12rem] flex-1">
                  <Link
                    to={`/gestao/campanhas/${campanha.id}`}
                    className="font-semibold text-slate-800 hover:text-azul-900 hover:underline"
                  >
                    {campanha.nome}
                  </Link>
                  <p className="text-xs text-slate-500">
                    {/* O número distingue campanhas de mesmo nome e mesmo período. */}
                    nº {campanha.id} · {formatarData(campanha.data_inicio)} a{' '}
                    {formatarData(campanha.data_fim)}
                    {campanha.hashtag && ` · ${campanha.hashtag}`}
                  </p>
                </div>
                <span
                  className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ${
                    TOM_STATUS_CAMPANHA[campanha.status]
                  }`}
                >
                  {ROTULO_STATUS_CAMPANHA[campanha.status]}
                </span>
                {campanha.eh_teste && <SeloTeste />}
                <div className="flex flex-wrap gap-1">
                  <Link to={`/gestao/campanhas/${campanha.id}`}>
                    <Botao variante="sutil" iconeEsquerda={<Eye className="h-4 w-4" aria-hidden />}>
                      Detalhes
                    </Botao>
                  </Link>
                  <Link to={`/gestao/campanhas/${campanha.id}#dados`}>
                    <Botao
                      variante="sutil"
                      iconeEsquerda={<Pencil className="h-4 w-4" aria-hidden />}
                    >
                      Editar
                    </Botao>
                  </Link>
                  {/* O teste se exclui pela página dele ("Excluir teste"). */}
                  {!campanha.eh_teste && (
                    <Botao
                      variante="sutil"
                      className="text-red-600 hover:bg-red-50"
                      onClick={() => setExcluindo(campanha)}
                      iconeEsquerda={<Trash2 className="h-4 w-4" aria-hidden />}
                    >
                      Excluir
                    </Botao>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </Cartao>

      {excluindo && (
        <ExcluirCampanha
          campanha={excluindo}
          aoFechar={() => setExcluindo(null)}
          aoConcluir={(mensagem) => {
            setExcluindo(null)
            setErro(null)
            setAviso(mensagem)
            void clienteQuery.invalidateQueries({ queryKey: ['campanhas'] })
            void clienteQuery.invalidateQueries({ queryKey: ['campanha', excluindo.id] })
          }}
        />
      )}
    </div>
  )
}
