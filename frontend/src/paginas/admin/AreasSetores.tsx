import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Pencil, Plus, Trash2, X } from 'lucide-react'
import { useState, type FormEvent, type ReactNode } from 'react'
import { Modal } from '@/componentes/Modal'
import { Alerta, Botao, Campo, Carregando, Cartao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { useAreas } from '@/lib/consultas'
import type { AreaDetalhe, SetorComArea } from '@/lib/tipos'

/**
 * Áreas do ranking — exclusiva do Superadmin.
 *
 * A planilha do RH traz só o setor. Aqui o Superadmin cria as áreas
 * (Administrativo, Fábrica, Logística…) e liga cada setor a uma delas. O
 * ranking por área e a comparação da gestão usam esse agrupamento. Setor novo
 * que chega na planilha aparece como "sem área" até ser encaixado.
 */
export default function AreasSetores() {
  const clienteQuery = useQueryClient()
  const areas = useAreas()
  const setores = useQuery({
    queryKey: ['setores'],
    queryFn: async () => (await api.get<SetorComArea[]>('/api/v1/setores')).data,
  })

  const [novaArea, setNovaArea] = useState('')
  const [editando, setEditando] = useState<{ id: number; nome: string } | null>(null)
  const [excluir, setExcluir] = useState<AreaDetalhe | null>(null)
  const [soSemArea, setSoSemArea] = useState(false)
  const [aviso, setAviso] = useState<string | null>(null)
  const [erro, setErro] = useState<string | null>(null)

  function atualizar(mensagem?: string) {
    setErro(null)
    setAviso(mensagem ?? null)
    void clienteQuery.invalidateQueries({ queryKey: ['areas'] })
    void clienteQuery.invalidateQueries({ queryKey: ['setores'] })
    void clienteQuery.invalidateQueries({ queryKey: ['ranking-areas'] })
  }

  function falhar(falha: unknown) {
    setAviso(null)
    setErro(mensagemDeErro(falha))
  }

  const criar = useMutation({
    mutationFn: async (nome: string) => (await api.post<AreaDetalhe>('/api/v1/areas', { nome })).data,
    onSuccess: (area) => {
      setNovaArea('')
      atualizar(`Área ${area.nome} criada. Agora ligue os setores a ela.`)
    },
    onError: falhar,
  })

  const renomear = useMutation({
    mutationFn: async ({ id, nome }: { id: number; nome: string }) =>
      (await api.patch<AreaDetalhe>(`/api/v1/areas/${id}`, { nome })).data,
    onSuccess: (area) => {
      setEditando(null)
      atualizar(`Área renomeada para ${area.nome}.`)
    },
    onError: falhar,
  })

  const apagar = useMutation({
    mutationFn: async (area: AreaDetalhe) =>
      (await api.delete<{ mensagem: string }>(`/api/v1/areas/${area.id}`)).data,
    onSuccess: (dados) => {
      setExcluir(null)
      atualizar(dados.mensagem)
    },
    onError: (falha) => {
      setExcluir(null)
      falhar(falha)
    },
  })

  const ligar = useMutation({
    mutationFn: async ({ setor, areaId }: { setor: SetorComArea; areaId: number | null }) =>
      (await api.put<SetorComArea>(`/api/v1/setores/${setor.id}/area`, { area_id: areaId }))
        .data,
    onSuccess: () => atualizar(),
    onError: falhar,
  })

  function aoCriar(evento: FormEvent) {
    evento.preventDefault()
    if (novaArea.trim().length >= 2) criar.mutate(novaArea.trim())
  }

  const listaSetores = setores.data ?? []
  const semArea = listaSetores.filter((setor) => setor.area_id === null).length
  const visiveis = soSemArea ? listaSetores.filter((setor) => setor.area_id === null) : listaSetores

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-azul-900">Áreas e Setores</h1>
        <p className="mt-1 text-sm text-slate-600">
          A planilha do RH traz só o setor. Crie as áreas — Administrativo, Fábrica, Logística… — e
          ligue cada setor a uma delas: o ranking por área e a comparação da gestão usam esse
          agrupamento. Setor sem área fica fora do ranking por área.
        </p>
      </div>

      {aviso && <Alerta tipo="sucesso">{aviso}</Alerta>}
      {erro && <Alerta tipo="erro">{erro}</Alerta>}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,20rem)_1fr] xl:items-start">
        {/* Áreas ----------------------------------------------------- */}
        <Cartao className="space-y-4">
          <h2 className="font-semibold text-azul-900">Áreas</h2>
          <form onSubmit={aoCriar} className="flex items-end gap-2">
            <div className="min-w-0 flex-1">
              <Campo
                rotulo="Nova área"
                value={novaArea}
                onChange={(evento) => setNovaArea(evento.target.value)}
                placeholder="Ex.: Fábrica"
                maxLength={120}
              />
            </div>
            <Botao
              type="submit"
              carregando={criar.isPending}
              disabled={novaArea.trim().length < 2}
              iconeEsquerda={<Plus className="h-4 w-4" aria-hidden />}
            >
              Criar
            </Botao>
          </form>

          {areas.isPending ? (
            <Carregando texto="Carregando áreas…" />
          ) : !areas.data?.length ? (
            <p className="text-sm text-slate-500">Nenhuma área criada ainda.</p>
          ) : (
            <ul className="divide-y divide-slate-200">
              {areas.data.map((area) => (
                <li key={area.id} className="flex items-center gap-2 py-2.5">
                  {editando?.id === area.id ? (
                    <form
                      className="flex min-w-0 flex-1 items-center gap-1"
                      onSubmit={(evento) => {
                        evento.preventDefault()
                        renomear.mutate(editando)
                      }}
                    >
                      <input
                        aria-label="Novo nome da área"
                        value={editando.nome}
                        onChange={(evento) =>
                          setEditando({ id: area.id, nome: evento.target.value })
                        }
                        autoFocus
                        maxLength={120}
                        className="min-h-11 min-w-0 flex-1 rounded-xl border border-slate-300 px-3 text-sm"
                      />
                      <BotaoIcone rotulo="Salvar nome" tipo="submit">
                        <Check className="h-4 w-4" aria-hidden />
                      </BotaoIcone>
                      <BotaoIcone rotulo="Cancelar" onClick={() => setEditando(null)}>
                        <X className="h-4 w-4" aria-hidden />
                      </BotaoIcone>
                    </form>
                  ) : (
                    <>
                      <div className="min-w-0 flex-1">
                        <p className="truncate font-semibold text-slate-900">{area.nome}</p>
                        <p className="text-xs text-slate-500">
                          {area.setores.length} setor{area.setores.length === 1 ? '' : 'es'}
                        </p>
                      </div>
                      <BotaoIcone
                        rotulo={`Renomear ${area.nome}`}
                        onClick={() => setEditando({ id: area.id, nome: area.nome })}
                      >
                        <Pencil className="h-4 w-4" aria-hidden />
                      </BotaoIcone>
                      <BotaoIcone rotulo={`Excluir ${area.nome}`} perigo onClick={() => setExcluir(area)}>
                        <Trash2 className="h-4 w-4" aria-hidden />
                      </BotaoIcone>
                    </>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Cartao>

        {/* Setores --------------------------------------------------- */}
        <Cartao className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-semibold text-azul-900">Setores</h2>
              <p className="text-xs text-slate-500">
                {semArea === 0
                  ? 'Todos os setores têm área.'
                  : `${semArea} setor${semArea === 1 ? '' : 'es'} sem área.`}
              </p>
            </div>
            <label className="flex items-center gap-2 text-sm text-slate-700">
              <input
                type="checkbox"
                checked={soSemArea}
                onChange={(evento) => setSoSemArea(evento.target.checked)}
                className="h-5 w-5 rounded border-slate-300"
              />
              Só os sem área
            </label>
          </div>

          {setores.isPending ? (
            <Carregando texto="Carregando setores…" />
          ) : visiveis.length === 0 ? (
            <p className="py-6 text-center text-sm text-slate-500">
              {soSemArea ? 'Nenhum setor sem área.' : 'Nenhum setor cadastrado.'}
            </p>
          ) : (
            <ul className="divide-y divide-slate-200">
              {visiveis.map((setor) => (
                <li
                  key={setor.id}
                  className="grid gap-2 py-2.5 sm:grid-cols-[minmax(0,1fr)_13rem] sm:items-center"
                >
                  <p className="min-w-0 break-words font-medium text-slate-800">
                    {setor.nome}
                    {setor.area_id === null && (
                      <span className="ml-2 rounded-md bg-amarelo-50 px-2 py-0.5 text-[11px] font-semibold text-amarelo-900">
                        sem área
                      </span>
                    )}
                  </p>
                  <select
                    aria-label={`Área do setor ${setor.nome}`}
                    value={setor.area_id ?? ''}
                    disabled={!areas.data?.length || ligar.isPending}
                    onChange={(evento) =>
                      ligar.mutate({
                        setor,
                        areaId: evento.target.value ? Number(evento.target.value) : null,
                      })
                    }
                    className="min-h-11 w-full rounded-xl border border-slate-300 bg-white px-3 text-base text-slate-900 transition-colors focus:border-laranja-500 disabled:bg-slate-50"
                  >
                    <option value="">Sem área</option>
                    {areas.data?.map((area) => (
                      <option key={area.id} value={area.id}>
                        {area.nome}
                      </option>
                    ))}
                  </select>
                </li>
              ))}
            </ul>
          )}
          {!areas.data?.length && (
            <p className="text-xs text-slate-500">Crie uma área para começar a ligar os setores.</p>
          )}
        </Cartao>
      </div>

      {excluir && (
        <Modal titulo="Excluir área" aoFechar={() => setExcluir(null)}>
          <p className="text-sm text-slate-700">
            A área <strong>{excluir.nome}</strong> será excluída e os {excluir.setores.length}{' '}
            setor(es) dela ficam sem área até você ligá-los de novo. Nenhum dado de pessoa,
            ponto ou resposta muda.
          </p>
          <div className="mt-6 flex flex-wrap justify-end gap-2">
            <Botao variante="sutil" onClick={() => setExcluir(null)}>
              Cancelar
            </Botao>
            <Botao
              carregando={apagar.isPending}
              className="!bg-red-600 hover:!bg-red-800"
              onClick={() => apagar.mutate(excluir)}
            >
              Excluir área
            </Botao>
          </div>
        </Modal>
      )}
    </div>
  )
}

function BotaoIcone({
  rotulo,
  perigo = false,
  tipo = 'button',
  onClick,
  children,
}: {
  rotulo: string
  perigo?: boolean
  tipo?: 'button' | 'submit'
  onClick?: () => void
  children: ReactNode
}) {
  return (
    <button
      type={tipo}
      title={rotulo}
      aria-label={rotulo}
      onClick={onClick}
      className={`inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl text-slate-500 transition-colors ${
        perigo ? 'hover:bg-red-50 hover:text-red-700' : 'hover:bg-slate-100 hover:text-azul-900'
      }`}
    >
      {children}
    </button>
  )
}
