import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Check, FlaskConical, Gamepad2, RotateCcw, Trash2, X } from 'lucide-react'
import { type ReactNode, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Modal } from '@/componentes/Modal'
import { Alerta, Botao, Cartao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { useCampanhasGeridas } from '@/lib/campanhaEmFoco'
import type { CampanhaDetalhe, CampanhaResumo, Mensagem } from '@/lib/tipos'

/**
 * Ambiente de teste da campanha: uma cópia que só a gestão joga.
 *
 * Na campanha real, mostra o teste que já existe ou o botão para criar. Na
 * própria cópia, dá "Jogar o teste", "Recomeçar teste" e "Excluir teste".
 * Quem decide o que pode ser feito é o servidor; aqui é só o atalho.
 */
export function AmbienteDeTeste({ campanha }: { campanha: CampanhaDetalhe }) {
  return campanha.eh_teste ? <PainelDoTeste campanha={campanha} /> : <CriarTeste campanha={campanha} />
}

function CriarTeste({ campanha }: { campanha: CampanhaDetalhe }) {
  const clienteQuery = useQueryClient()
  const navegar = useNavigate()
  const [confirmando, setConfirmando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)

  const lista = useCampanhasGeridas()
  const existente = lista.data?.find(
    (item) => item.eh_teste && item.campanha_origem_id === campanha.id,
  )

  const criar = useMutation({
    mutationFn: async () =>
      (await api.post<CampanhaResumo>(`/api/v1/campanhas/${campanha.id}/teste`)).data,
    onSuccess: (teste) => {
      void clienteQuery.invalidateQueries({ queryKey: ['campanhas'] })
      void clienteQuery.invalidateQueries({ queryKey: ['minha-jornada'] })
      setConfirmando(false)
      navegar(`/gestao/campanhas/${teste.id}`)
    },
    onError: (falha) => setErro(mensagemDeErro(falha)),
  })

  return (
    <Cartao>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 text-lg font-bold text-azul-900">
            <FlaskConical className="h-5 w-5 text-laranja-500" aria-hidden />
            Ambiente de teste
          </h2>
          <p className="mt-1 max-w-2xl text-sm text-slate-600">
            {existente
              ? 'Esta campanha já tem um teste. Lá a gestão joga, pontua e vê o ranking sem que nenhum colaborador veja.'
              : 'Crie uma cópia para ensaiar antes de liberar: a gestão joga, pontua e vê o ranking, e nenhum colaborador vê nada.'}
          </p>
        </div>
        {existente ? (
          <Link to={`/gestao/campanhas/${existente.id}`}>
            <Botao variante="contorno" iconeEsquerda={<FlaskConical className="h-4 w-4" aria-hidden />}>
              Abrir o teste
            </Botao>
          </Link>
        ) : (
          <Botao
            variante="contorno"
            disabled={lista.isPending}
            onClick={() => {
              setErro(null)
              setConfirmando(true)
            }}
            iconeEsquerda={<FlaskConical className="h-4 w-4" aria-hidden />}
          >
            Criar ambiente de teste
          </Botao>
        )}
      </div>

      {confirmando && (
        <Modal titulo="Criar ambiente de teste" aoFechar={() => setConfirmando(false)}>
          <div className="space-y-4 text-sm text-slate-700">
            <p>
              Cria a campanha <strong>TESTE — {campanha.nome}</strong> para ensaiar. A campanha
              real não é alterada.
            </p>
            <ul className="space-y-2">
              <ItemLista sim>Configuração, cores, regras de pontuação e de ranking</ItemLista>
              <ItemLista sim>As estações e as perguntas, com os jogos e os gabaritos</ItemLista>
              <ItemLista sim>Todas as estações abertas na hora, sem esperar o calendário</ItemLista>
              <ItemLista sim>Quem joga: as contas da gestão (Superadmin e Gestor da Qualidade)</ItemLista>
              <ItemLista>
                Não copia respostas, pontos, ideias nem medalhas, e nenhum colaborador é inscrito
              </ItemLista>
            </ul>
            <p className="rounded-xl bg-slate-50 p-3 text-xs text-slate-600">
              O teste não aparece para os colaboradores: nem na jornada, nem no passaporte, nem no
              ranking. Para jogar, use <strong>Jogar o teste</strong> no menu. Para ensaiar de novo,
              use <strong>Recomeçar teste</strong>; quando não precisar mais, exclua o teste.
            </p>
            {erro && <Alerta tipo="erro">{erro}</Alerta>}
            <div className="flex flex-wrap justify-end gap-2">
              <Botao variante="sutil" onClick={() => setConfirmando(false)}>
                Cancelar
              </Botao>
              <Botao
                variante="secundario"
                carregando={criar.isPending}
                onClick={() => criar.mutate()}
                iconeEsquerda={<FlaskConical className="h-4 w-4" aria-hidden />}
              >
                Criar ambiente de teste
              </Botao>
            </div>
          </div>
        </Modal>
      )}
    </Cartao>
  )
}

function ItemLista({ sim = false, children }: { sim?: boolean; children: ReactNode }) {
  const Icone = sim ? Check : X
  return (
    <li className="flex gap-2">
      <Icone
        className={`mt-0.5 h-4 w-4 shrink-0 ${sim ? 'text-laranja-500' : 'text-slate-400'}`}
        aria-hidden
      />
      <span className={sim ? '' : 'text-slate-500'}>{children}</span>
    </li>
  )
}

function PainelDoTeste({ campanha }: { campanha: CampanhaDetalhe }) {
  const clienteQuery = useQueryClient()
  const navegar = useNavigate()
  const [aviso, setAviso] = useState<string | null>(null)
  const [erro, setErro] = useState<string | null>(null)

  function recarregar() {
    void clienteQuery.invalidateQueries({ queryKey: ['campanha', campanha.id] })
    void clienteQuery.invalidateQueries({ queryKey: ['campanhas'] })
    void clienteQuery.invalidateQueries({ queryKey: ['minha-jornada'] })
  }

  const recomecar = useMutation({
    mutationFn: async () =>
      (await api.post<Mensagem>(`/api/v1/campanhas/${campanha.id}/teste/recomecar`)).data,
    onSuccess: (dados) => {
      setErro(null)
      setAviso(dados.mensagem)
      // Pontos, jornada e ranking do teste mudaram todos de uma vez.
      void clienteQuery.invalidateQueries()
    },
    onError: (falha) => {
      setAviso(null)
      setErro(mensagemDeErro(falha))
    },
  })

  const excluir = useMutation({
    mutationFn: async () =>
      (await api.delete<Mensagem>(`/api/v1/campanhas/${campanha.id}/teste`)).data,
    onSuccess: (dados) => {
      clienteQuery.removeQueries({ queryKey: ['campanha', campanha.id] })
      recarregar()
      navegar('/gestao/campanhas', { replace: true, state: { aviso: dados.mensagem } })
    },
    onError: (falha) => {
      setAviso(null)
      setErro(mensagemDeErro(falha))
    },
  })

  return (
    <Cartao className="border-amarelo-300 bg-amarelo-50">
      <h2 className="flex items-center gap-2 text-lg font-bold text-azul-900">
        <FlaskConical className="h-5 w-5 text-laranja-500" aria-hidden />
        Esta é uma campanha de teste
      </h2>
      <p className="mt-1 max-w-2xl text-sm text-slate-700">
        Só a gestão joga aqui, e nenhum colaborador vê esta campanha. Respostas, pontos e ranking
        daqui não contam na campanha real
        {campanha.campanha_origem_id ? (
          <>
            {' '}
            (
            <Link
              to={`/gestao/campanhas/${campanha.campanha_origem_id}`}
              className="font-semibold text-azul-900 underline"
            >
              ver a real
            </Link>
            )
          </>
        ) : null}
        .
      </p>

      {aviso && (
        <div className="mt-3">
          <Alerta tipo="sucesso">{aviso}</Alerta>
        </div>
      )}
      {erro && (
        <div className="mt-3">
          <Alerta tipo="erro">{erro}</Alerta>
        </div>
      )}

      <div className="mt-4 flex flex-wrap gap-2">
        <Link to="/jornada">
          <Botao variante="secundario" iconeEsquerda={<Gamepad2 className="h-4 w-4" aria-hidden />}>
            Jogar o teste
          </Botao>
        </Link>
        <Botao
          variante="contorno"
          carregando={recomecar.isPending}
          onClick={() => {
            if (
              window.confirm(
                'Recomeçar o teste? Apaga as respostas, pontos, ideias, medalhas e o ranking do teste e abre todas as estações de novo. A campanha real não é tocada.',
              )
            ) {
              recomecar.mutate()
            }
          }}
          iconeEsquerda={<RotateCcw className="h-4 w-4" aria-hidden />}
        >
          Recomeçar teste
        </Botao>
        <Botao
          variante="sutil"
          className="text-red-600 hover:bg-red-50"
          carregando={excluir.isPending}
          onClick={() => {
            if (
              window.confirm(
                `Excluir "${campanha.nome}"? O teste some com tudo o que foi jogado nele. A campanha real não é tocada.`,
              )
            ) {
              excluir.mutate()
            }
          }}
          iconeEsquerda={<Trash2 className="h-4 w-4" aria-hidden />}
        >
          Excluir teste
        </Botao>
      </div>
    </Cartao>
  )
}

/** Selo ao lado do nome de uma campanha de teste. */
export function SeloTeste() {
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-amarelo-100 px-2.5 py-1 text-[11px] font-semibold text-amarelo-900">
      <FlaskConical className="h-3 w-3" aria-hidden />
      Teste
    </span>
  )
}

/** Faixa no topo das telas da jornada quando quem joga é a gestão, no teste. */
export function FaixaDoTeste() {
  return (
    <div className="mb-4 flex items-start gap-2 rounded-xl border border-amarelo-300 bg-amarelo-50 px-4 py-3 text-sm text-azul-900">
      <FlaskConical className="mt-0.5 h-4 w-4 shrink-0 text-laranja-500" aria-hidden />
      <p>
        <strong>Você está jogando a campanha de teste.</strong> Nada aqui conta na campanha real, e
        nenhum colaborador vê este teste.
      </p>
    </div>
  )
}
