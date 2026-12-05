import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowDownCircle,
  ArrowUpCircle,
  Eye,
  KeyRound,
  Lightbulb,
  Lock,
  Pencil,
  Search,
  ShieldCheck,
  Trash2,
  Unlock,
} from 'lucide-react'
import { useState, type FormEvent, type ReactNode } from 'react'
import { Avatar } from '@/componentes/Avatar'
import { Modal } from '@/componentes/Modal'
import { ModalCodigo } from '@/componentes/ModalCodigo'
import { Alerta, Botao, Campo, Carregando, Cartao, Selecao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { useSetores, useTurnos } from '@/lib/consultas'
import { formatarData } from '@/lib/formato'
import {
  DESCRICAO_PERFIL_EXIBIDO,
  PERFIS_EXIBIDOS,
  ROTULO_PERFIL_EXIBIDO,
  perfilExibido,
  perfilGravado,
  rotuloPermissao,
  type PerfilExibido,
} from '@/lib/perfis'
import type { CodigoAtivacaoGerado, Pagina, PerfilComPermissoes, Usuario } from '@/lib/tipos'

const TAMANHO_PAGINA = 20

type Acao =
  | { tipo: 'ver'; usuario: Usuario }
  | { tipo: 'editar'; usuario: Usuario }
  | { tipo: 'perfil'; usuario: Usuario; perfil: PerfilExibido }
  | { tipo: 'bloquear'; usuario: Usuario }
  | { tipo: 'desbloquear'; usuario: Usuario }
  | { tipo: 'codigo'; usuario: Usuario }
  | { tipo: 'excluir'; usuario: Usuario }

/**
 * Administração de Usuários e Permissões — exclusiva do Superadmin.
 *
 * Não há cadastro de contas aqui: cada pessoa se cadastra e nasce como
 * participante. O Superadmin administra as contas existentes. As permissões
 * vêm do perfil; o servidor recusa tudo isto a quem não for Superadmin.
 */
export default function UsuariosPermissoes() {
  const { usuario: eu } = useAuth()
  const clienteQuery = useQueryClient()

  const [busca, setBusca] = useState('')
  const [termo, setTermo] = useState('')
  const [perfil, setPerfil] = useState<PerfilExibido | ''>('')
  const [situacao, setSituacao] = useState<'' | 'ativos' | 'bloqueados'>('')
  const [pagina, setPagina] = useState(1)
  const [acao, setAcao] = useState<Acao | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)
  const [erro, setErro] = useState<string | null>(null)
  const [codigoGerado, setCodigoGerado] = useState<CodigoAtivacaoGerado | null>(null)

  const lista = useQuery({
    queryKey: ['admin-usuarios', termo, perfil, situacao, pagina],
    queryFn: async () =>
      (
        await api.get<Pagina<Usuario>>('/api/v1/usuarios', {
          params: {
            busca: termo || undefined,
            perfil: perfil ? perfilGravado(perfil) : undefined,
            // Participante e Avaliador são o mesmo perfil gravado; a marcação separa.
            avalia_ideias:
              perfil === 'AVALIADOR' ? true : perfil === 'COLABORADOR' ? false : undefined,
            ativo: situacao === '' ? undefined : situacao === 'ativos',
            pagina,
            tamanho: TAMANHO_PAGINA,
          },
        })
      ).data,
  })

  const perfis = useQuery({
    queryKey: ['admin-perfis'],
    queryFn: async () =>
      (await api.get<PerfilComPermissoes[]>('/api/v1/usuarios/perfis')).data,
    staleTime: Infinity,
  })

  function concluir(mensagem: string) {
    setErro(null)
    setAviso(mensagem)
    setAcao(null)
    void clienteQuery.invalidateQueries({ queryKey: ['admin-usuarios'] })
  }

  function falhar(falha: unknown) {
    setAviso(null)
    setErro(mensagemDeErro(falha))
    setAcao(null)
  }

  // Entre Participante e Avaliador o perfil gravado não muda: só a marcação.
  const alterarPerfil = useMutation({
    mutationFn: async ({ usuario, novo }: { usuario: Usuario; novo: PerfilExibido }) => {
      const avalia = novo === 'AVALIADOR'
      const resposta =
        perfilGravado(novo) === usuario.perfil
          ? await api.put<Usuario>(`/api/v1/usuarios/${usuario.id}/avaliador-ideias`, {
              ativo: avalia,
            })
          : await api.put<Usuario>(`/api/v1/usuarios/${usuario.id}/perfil`, {
              perfil: perfilGravado(novo),
              avalia_ideias: avalia,
            })
      return resposta.data
    },
    onSuccess: (atualizado) =>
      concluir(
        `${atualizado.nome_completo} agora é ${ROTULO_PERFIL_EXIBIDO[perfilExibido(atualizado)]}.`,
      ),
    onError: falhar,
  })

  const bloquear = useMutation({
    mutationFn: async ({ usuario, bloquear }: { usuario: Usuario; bloquear: boolean }) =>
      (
        await api.post<Usuario>(
          `/api/v1/usuarios/${usuario.id}/${bloquear ? 'bloquear' : 'desbloquear'}`,
        )
      ).data,
    onSuccess: (atualizado) =>
      concluir(
        `Acesso de ${atualizado.nome_completo} ${atualizado.ativo ? 'desbloqueado' : 'bloqueado'}.`,
      ),
    onError: falhar,
  })

  const gerarCodigo = useMutation({
    mutationFn: async (usuario: Usuario) =>
      (await api.post<CodigoAtivacaoGerado>(`/api/v1/usuarios/${usuario.id}/codigo-ativacao`))
        .data,
    onSuccess: (dados) => {
      setCodigoGerado(dados)
      concluir(`Acesso de ${dados.nome_completo} liberado para uma nova senha.`)
    },
    onError: falhar,
  })

  function aoBuscar(evento: FormEvent) {
    evento.preventDefault()
    setPagina(1)
    setTermo(busca.trim())
  }

  const totalPaginas = lista.data ? Math.max(1, Math.ceil(lista.data.total / TAMANHO_PAGINA)) : 1
  const permissoesDe = (alvo: PerfilExibido) => [
    ...(perfis.data?.find((item) => item.perfil === perfilGravado(alvo))?.permissoes ?? []),
    ...(alvo === 'AVALIADOR' ? ['AVALIAR_IDEIAS'] : []),
  ]

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-azul-900">Usuários e Permissões</h1>
        <p className="mt-1 text-sm text-slate-600">
          Cada pessoa cria a própria conta em “Iniciar minha jornada” e começa como{' '}
          <strong>Participante</strong>. Aqui você corrige nome, setor e turno, promove, rebaixa,
          bloqueia e desbloqueia contas existentes, e exclui as que nunca participaram da
          jornada. Toda alteração fica
          no histórico administrativo.
        </p>
      </div>

      {aviso && <Alerta tipo="sucesso">{aviso}</Alerta>}
      {erro && <Alerta tipo="erro">{erro}</Alerta>}

      <Cartao>
        <form onSubmit={aoBuscar} className="grid gap-3 sm:grid-cols-[1fr_auto_auto_auto] sm:items-end">
          <Campo
            rotulo="Buscar"
            value={busca}
            onChange={(evento) => setBusca(evento.target.value)}
            placeholder="Nome ou matrícula"
          />
          <Selecao
            rotulo="Perfil"
            value={perfil}
            onChange={(evento) => {
              setPagina(1)
              setPerfil(evento.target.value as PerfilExibido | '')
            }}
          >
            <option value="">Todos</option>
            {PERFIS_EXIBIDOS.map((item) => (
              <option key={item} value={item}>
                {ROTULO_PERFIL_EXIBIDO[item]}
              </option>
            ))}
          </Selecao>
          <Selecao
            rotulo="Situação"
            value={situacao}
            onChange={(evento) => {
              setPagina(1)
              setSituacao(evento.target.value as typeof situacao)
            }}
          >
            <option value="">Todas</option>
            <option value="ativos">Ativas</option>
            <option value="bloqueados">Bloqueadas</option>
          </Selecao>
          <Botao type="submit" iconeEsquerda={<Search className="h-4 w-4" aria-hidden />}>
            Buscar
          </Botao>
        </form>

        {lista.isPending ? (
          <Carregando texto="Carregando usuários…" />
        ) : lista.isError ? (
          <div className="mt-4">
            <Alerta tipo="erro">{mensagemDeErro(lista.error)}</Alerta>
          </div>
        ) : lista.data.itens.length === 0 ? (
          <p className="py-10 text-center text-sm text-slate-500">Nenhum usuário encontrado.</p>
        ) : (
          <>
            <ul className="mt-5 divide-y divide-slate-200">
              {lista.data.itens.map((item) => {
                const souEu = item.id === eu?.id
                return (
                  <li key={item.id} className="flex flex-wrap items-center gap-3 py-4">
                    <Avatar nome={item.nome_completo} fotoUrl={item.foto_url} tamanho="p" />

                    <div className="min-w-[12rem] flex-1">
                      <p className="font-semibold text-slate-800">
                        {item.nome_completo}
                        {souEu && <span className="ml-2 text-xs text-slate-500">(você)</span>}
                      </p>
                      <p className="text-xs text-slate-500">
                        RE {item.matricula}
                        {item.setor && ` · ${item.setor.nome}`}
                        {item.turno && ` · ${item.turno.nome}`}
                        {` · cadastro em ${formatarData(item.criado_em)}`}
                      </p>
                      <div className="mt-1.5 flex flex-wrap gap-1.5">
                        <EtiquetaPerfil perfil={perfilExibido(item)} />
                        <EtiquetaSituacao usuario={item} />
                        <span className="rounded-full bg-slate-100 px-2.5 py-1 text-[11px] font-semibold text-slate-600">
                          {item.permissoes.length} permissões
                        </span>
                      </div>
                    </div>

                    <div className="flex flex-wrap gap-1">
                      <Botao
                        variante="sutil"
                        onClick={() => setAcao({ tipo: 'ver', usuario: item })}
                        iconeEsquerda={<Eye className="h-4 w-4" aria-hidden />}
                      >
                        Ver
                      </Botao>
                      <Botao
                        variante="sutil"
                        onClick={() => setAcao({ tipo: 'editar', usuario: item })}
                        iconeEsquerda={<Pencil className="h-4 w-4" aria-hidden />}
                      >
                        Editar dados
                      </Botao>
                      {!souEu && item.perfil === 'COLABORADOR' && (
                        <Botao
                          variante="sutil"
                          onClick={() => setAcao({ tipo: 'perfil', usuario: item, perfil: 'SGQ' })}
                          iconeEsquerda={<ArrowUpCircle className="h-4 w-4" aria-hidden />}
                        >
                          Promover a gestor
                        </Botao>
                      )}
                      {!souEu && item.perfil !== 'COLABORADOR' && (
                        <Botao
                          variante="sutil"
                          onClick={() =>
                            setAcao({ tipo: 'perfil', usuario: item, perfil: 'COLABORADOR' })
                          }
                          iconeEsquerda={<ArrowDownCircle className="h-4 w-4" aria-hidden />}
                        >
                          Rebaixar
                        </Botao>
                      )}
                      {!souEu &&
                        (item.ativo ? (
                          <Botao
                            variante="sutil"
                            className="text-red-600 hover:bg-red-50"
                            onClick={() => setAcao({ tipo: 'bloquear', usuario: item })}
                            iconeEsquerda={<Lock className="h-4 w-4" aria-hidden />}
                          >
                            Bloquear
                          </Botao>
                        ) : (
                          <Botao
                            variante="sutil"
                            onClick={() => setAcao({ tipo: 'desbloquear', usuario: item })}
                            iconeEsquerda={<Unlock className="h-4 w-4" aria-hidden />}
                          >
                            Desbloquear
                          </Botao>
                        ))}
                      {/* Superadmin não se exclui; o servidor também recusa. */}
                      {!souEu && item.perfil !== 'ADMIN' && (
                        <Botao
                          variante="sutil"
                          className="text-red-700 hover:bg-red-50"
                          onClick={() => setAcao({ tipo: 'excluir', usuario: item })}
                          iconeEsquerda={<Trash2 className="h-4 w-4" aria-hidden />}
                        >
                          Excluir
                        </Botao>
                      )}
                    </div>
                  </li>
                )
              })}
            </ul>

            <div className="mt-5 flex flex-wrap items-center justify-between gap-3 text-sm">
              <p className="text-slate-500">
                {lista.data.total} usuário{lista.data.total === 1 ? '' : 's'}
              </p>
              <div className="flex items-center gap-2">
                <Botao
                  variante="contorno"
                  disabled={pagina <= 1}
                  onClick={() => setPagina((atual) => atual - 1)}
                >
                  Anterior
                </Botao>
                <span className="text-slate-600">
                  {pagina} / {totalPaginas}
                </span>
                <Botao
                  variante="contorno"
                  disabled={pagina >= totalPaginas}
                  onClick={() => setPagina((atual) => atual + 1)}
                >
                  Próxima
                </Botao>
              </div>
            </div>
          </>
        )}
      </Cartao>

      <p className="text-xs text-slate-500">
        O cadastro não coleta e-mail; por isso a coluna não aparece.
      </p>

      {/* ------------------------------------------------------------------ */}
      {acao?.tipo === 'ver' && (
        <Modal titulo={acao.usuario.nome_completo} aoFechar={() => setAcao(null)} largura="lg">
          <DetalheUsuario
            usuario={acao.usuario}
            souEu={acao.usuario.id === eu?.id}
            aoAlterarPerfil={(novo) => setAcao({ tipo: 'perfil', usuario: acao.usuario, perfil: novo })}
            aoBloquear={() =>
              setAcao({ tipo: acao.usuario.ativo ? 'bloquear' : 'desbloquear', usuario: acao.usuario })
            }
            aoGerarCodigo={() => setAcao({ tipo: 'codigo', usuario: acao.usuario })}
          />
        </Modal>
      )}

      {acao?.tipo === 'editar' && (
        <Modal titulo="Editar dados da conta" aoFechar={() => setAcao(null)} largura="lg">
          <EditarConta
            usuario={acao.usuario}
            aoConcluir={(atualizado) =>
              concluir(`Dados de ${atualizado.nome_completo} atualizados.`)
            }
            aoCancelar={() => setAcao(null)}
          />
        </Modal>
      )}

      {acao?.tipo === 'perfil' && (
        <Modal titulo="Alterar perfil" aoFechar={() => setAcao(null)} largura="lg">
          <ConfirmarPerfil
            usuario={acao.usuario}
            novo={acao.perfil}
            ganha={permissoesDe(acao.perfil).filter(
              (codigo) => !acao.usuario.permissoes.includes(codigo),
            )}
            perde={acao.usuario.permissoes.filter(
              (codigo) => !permissoesDe(acao.perfil).includes(codigo),
            )}
            carregando={alterarPerfil.isPending}
            aoConfirmar={() => alterarPerfil.mutate({ usuario: acao.usuario, novo: acao.perfil })}
            aoCancelar={() => setAcao(null)}
          />
        </Modal>
      )}

      {(acao?.tipo === 'bloquear' || acao?.tipo === 'desbloquear') && (
        <Modal
          titulo={acao.tipo === 'bloquear' ? 'Bloquear acesso' : 'Desbloquear acesso'}
          aoFechar={() => setAcao(null)}
        >
          <p className="text-sm text-slate-700">
            {acao.tipo === 'bloquear' ? (
              <>
                <strong>{acao.usuario.nome_completo}</strong> (RE {acao.usuario.matricula}) não
                conseguirá mais entrar, e as sessões abertas serão encerradas. Nada é apagado:
                respostas, pontos e histórico ficam preservados.
              </>
            ) : (
              <>
                <strong>{acao.usuario.nome_completo}</strong> (RE {acao.usuario.matricula}) volta a
                poder entrar com a senha que já tinha.
              </>
            )}
          </p>
          <div className="mt-6 flex flex-wrap justify-end gap-2">
            <Botao variante="sutil" onClick={() => setAcao(null)}>
              Cancelar
            </Botao>
            <Botao
              carregando={bloquear.isPending}
              className={acao.tipo === 'bloquear' ? '!bg-red-600 hover:!bg-red-800' : ''}
              onClick={() =>
                bloquear.mutate({ usuario: acao.usuario, bloquear: acao.tipo === 'bloquear' })
              }
            >
              {acao.tipo === 'bloquear' ? 'Bloquear acesso' : 'Desbloquear acesso'}
            </Botao>
          </div>
        </Modal>
      )}

      {acao?.tipo === 'codigo' && (
        <Modal titulo="Recuperar acesso" aoFechar={() => setAcao(null)}>
          <p className="text-sm text-slate-700">
            A senha atual de <strong>{acao.usuario.nome_completo}</strong> deixará de valer e as
            sessões abertas serão encerradas. Ninguém vê a senha anterior.
          </p>
          <p className="mt-3 text-sm text-slate-700">
            {acao.usuario.perfil === 'COLABORADOR'
              ? 'O participante volta em “Iniciar minha jornada”, sem código, e a senha dele passa a ser de novo os 5 primeiros dígitos do CPF.'
              : 'Contas de gestão recebem um código de uso único, mostrado uma única vez.'}
          </p>
          <div className="mt-6 flex flex-wrap justify-end gap-2">
            <Botao variante="sutil" onClick={() => setAcao(null)}>
              Cancelar
            </Botao>
            <Botao carregando={gerarCodigo.isPending} onClick={() => gerarCodigo.mutate(acao.usuario)}>
              Liberar nova senha
            </Botao>
          </div>
        </Modal>
      )}

      {acao?.tipo === 'excluir' && (
        <Modal titulo="Excluir conta" aoFechar={() => setAcao(null)}>
          <ExcluirConta
            usuario={acao.usuario}
            aoConcluir={(mensagem) => concluir(mensagem)}
            aoCancelar={() => setAcao(null)}
          />
        </Modal>
      )}

      {codigoGerado && (
        <ModalCodigo
          nome={codigoGerado.nome_completo}
          matricula={codigoGerado.matricula}
          codigo={codigoGerado.codigo}
          expiraEm={codigoGerado.expira_em}
          exigeCodigo={codigoGerado.exige_codigo}
          aviso={codigoGerado.aviso}
          aoFechar={() => setCodigoGerado(null)}
        />
      )}
    </div>
  )
}

// --------------------------------------------------------------------------
/**
 * Nome, setor e turno da conta. É o que vale no ranking, nas áreas e nas
 * tripulações; a base do RH não sobrescreve a conta depois de criada. A
 * matrícula não muda aqui, e o perfil tem a própria confirmação.
 */
function EditarConta({
  usuario,
  aoConcluir,
  aoCancelar,
}: {
  usuario: Usuario
  aoConcluir: (atualizado: Usuario) => void
  aoCancelar: () => void
}) {
  const setores = useSetores()
  const turnos = useTurnos()
  const [nome, setNome] = useState(usuario.nome_completo)
  const [setorId, setSetorId] = useState(usuario.setor ? String(usuario.setor.id) : '')
  const [turnoId, setTurnoId] = useState(usuario.turno ? String(usuario.turno.id) : '')
  const [erro, setErro] = useState<string | null>(null)

  const nomeLimpo = nome.trim().replace(/\s+/g, ' ')
  const corpo: Record<string, string | number | null> = {}
  if (nomeLimpo !== usuario.nome_completo) corpo.nome_completo = nomeLimpo
  if ((setorId ? Number(setorId) : null) !== (usuario.setor?.id ?? null))
    corpo.setor_id = setorId ? Number(setorId) : null
  if ((turnoId ? Number(turnoId) : null) !== (usuario.turno?.id ?? null))
    corpo.turno_id = turnoId ? Number(turnoId) : null
  const mudou = Object.keys(corpo).length > 0
  const valido = nomeLimpo.length >= 3

  const salvar = useMutation({
    mutationFn: async () =>
      (await api.patch<Usuario>(`/api/v1/usuarios/${usuario.id}`, corpo)).data,
    onSuccess: aoConcluir,
    onError: (falha) => setErro(mensagemDeErro(falha)),
  })

  // Setor ou turno desativado sai da lista; o atual continua aparecendo.
  const setorFora = usuario.setor && !setores.data?.some((item) => item.id === usuario.setor?.id)
  const turnoFora = usuario.turno && !turnos.data?.some((item) => item.id === usuario.turno?.id)

  return (
    <form
      className="space-y-4"
      onSubmit={(evento) => {
        evento.preventDefault()
        if (valido && mudou) salvar.mutate()
      }}
    >
      <p className="text-sm text-slate-600">
        RE <strong className="text-slate-900">{usuario.matricula}</strong>. A mudança de setor ou
        turno vale na hora para o ranking por área e as tripulações; pontos e respostas não mudam.
      </p>
      <Campo
        rotulo="Nome completo"
        value={nome}
        onChange={(evento) => setNome(evento.target.value)}
        maxLength={160}
        required
      />
      <div className="grid gap-3 sm:grid-cols-2">
        <Selecao rotulo="Setor" value={setorId} onChange={(evento) => setSetorId(evento.target.value)}>
          <option value="">Sem setor</option>
          {setorFora && usuario.setor && (
            <option value={usuario.setor.id}>{usuario.setor.nome}</option>
          )}
          {setores.data?.map((item) => (
            <option key={item.id} value={item.id}>
              {item.nome}
            </option>
          ))}
        </Selecao>
        <Selecao rotulo="Turno" value={turnoId} onChange={(evento) => setTurnoId(evento.target.value)}>
          <option value="">Sem turno</option>
          {turnoFora && usuario.turno && (
            <option value={usuario.turno.id}>{usuario.turno.nome}</option>
          )}
          {turnos.data?.map((item) => (
            <option key={item.id} value={item.id}>
              {item.nome}
            </option>
          ))}
        </Selecao>
      </div>
      {erro && <Alerta tipo="erro">{erro}</Alerta>}
      <div className="flex flex-wrap justify-end gap-2">
        <Botao variante="sutil" type="button" onClick={aoCancelar}>
          Cancelar
        </Botao>
        <Botao type="submit" disabled={!valido || !mudou} carregando={salvar.isPending}>
          Salvar
        </Botao>
      </div>
    </form>
  )
}

// --------------------------------------------------------------------------
/**
 * Exclusão de conta. Só vale para quem nunca participou da jornada; o
 * servidor confere e, se houver participação, recusa e diz o quê — o erro
 * aparece aqui mesmo, sem fechar o diálogo.
 */
function ExcluirConta({
  usuario,
  aoConcluir,
  aoCancelar,
}: {
  usuario: Usuario
  aoConcluir: (mensagem: string) => void
  aoCancelar: () => void
}) {
  const [matricula, setMatricula] = useState('')
  const [erro, setErro] = useState<string | null>(null)
  const excluir = useMutation({
    mutationFn: async () =>
      (
        await api.post<{ mensagem: string }>(`/api/v1/usuarios/${usuario.id}/excluir`, {
          matricula,
        })
      ).data,
    onSuccess: (dados) => aoConcluir(dados.mensagem),
    onError: (falha) => setErro(mensagemDeErro(falha)),
  })
  const confirmada = matricula.trim().toUpperCase() === usuario.matricula.toUpperCase()

  return (
    <div className="space-y-4 text-sm text-slate-700">
      <p>
        A conta de <strong>{usuario.nome_completo}</strong> (RE {usuario.matricula}) será apagada,
        junto com as inscrições e as sessões abertas. Isso não se desfaz. O histórico
        administrativo registra a exclusão.
      </p>
      <p>
        Só dá para excluir quem <strong>nunca participou</strong> da jornada. Quem já tem
        respostas, pontos ou estações iniciadas só pode ser bloqueado.
      </p>
      <p>
        Se a pessoa estiver na Base do RH, ela pode criar a conta de novo em “Iniciar minha
        jornada”.
      </p>
      <Campo
        rotulo={`Digite a matrícula ${usuario.matricula} para confirmar`}
        value={matricula}
        onChange={(evento) => {
          setErro(null)
          setMatricula(evento.target.value)
        }}
        autoComplete="off"
      />
      {erro && <Alerta tipo="erro">{erro}</Alerta>}
      <div className="flex flex-wrap justify-end gap-2">
        <Botao variante="sutil" onClick={aoCancelar}>
          Cancelar
        </Botao>
        <Botao
          disabled={!confirmada}
          carregando={excluir.isPending}
          className="!bg-red-600 hover:!bg-red-800"
          onClick={() => excluir.mutate()}
          iconeEsquerda={<Trash2 className="h-4 w-4" aria-hidden />}
        >
          Excluir conta
        </Botao>
      </div>
    </div>
  )
}

// --------------------------------------------------------------------------
function DetalheUsuario({
  usuario,
  souEu,
  aoAlterarPerfil,
  aoBloquear,
  aoGerarCodigo,
}: {
  usuario: Usuario
  souEu: boolean
  aoAlterarPerfil: (perfil: PerfilExibido) => void
  aoBloquear: () => void
  aoGerarCodigo: () => void
}) {
  const atual = perfilExibido(usuario)
  const [novoPerfil, setNovoPerfil] = useState<PerfilExibido>(atual)

  return (
    <div className="space-y-5">
      <dl className="grid gap-3 text-sm sm:grid-cols-2">
        <Dado rotulo="RE / matrícula">{usuario.matricula}</Dado>
        <Dado rotulo="Perfil atual">
          <EtiquetaPerfil perfil={atual} />
        </Dado>
        <Dado rotulo="Setor">{usuario.setor?.nome ?? 'Não informado'}</Dado>
        <Dado rotulo="Turno">{usuario.turno?.nome ?? 'Não informado'}</Dado>
        <Dado rotulo="Data de cadastro">{formatarData(usuario.criado_em)}</Dado>
        <Dado rotulo="Status da conta">
          <EtiquetaSituacao usuario={usuario} />
        </Dado>
      </dl>

      <div>
        <h3 className="flex items-center gap-2 text-sm font-semibold text-azul-900">
          <ShieldCheck className="h-4 w-4" aria-hidden />
          Permissões concedidas
        </h3>
        <p className="mt-1 text-xs text-slate-500">{DESCRICAO_PERFIL_EXIBIDO[atual]}</p>
        <ul className="mt-2 grid gap-1.5 text-sm text-slate-700 sm:grid-cols-2">
          {usuario.permissoes.map((codigo) => (
            <li key={codigo} className="rounded-lg bg-slate-50 px-3 py-2">
              {rotuloPermissao(codigo)}
            </li>
          ))}
        </ul>
      </div>

      {souEu ? (
        <Alerta tipo="info">
          Você não pode alterar o próprio perfil nem bloquear a própria conta. Peça a outro
          Superadmin.
        </Alerta>
      ) : (
        <div className="space-y-3 border-t border-slate-200 pt-4">
          <div className="flex flex-wrap items-end gap-2">
            <div className="min-w-[14rem] flex-1">
              <Selecao
                rotulo="Alterar perfil"
                value={novoPerfil}
                onChange={(evento) => setNovoPerfil(evento.target.value as PerfilExibido)}
              >
                {PERFIS_EXIBIDOS.map((item) => (
                  <option key={item} value={item}>
                    {ROTULO_PERFIL_EXIBIDO[item]}
                  </option>
                ))}
              </Selecao>
            </div>
            <Botao
              variante="secundario"
              disabled={novoPerfil === atual}
              onClick={() => aoAlterarPerfil(novoPerfil)}
            >
              Revisar alteração
            </Botao>
          </div>
          <div className="flex flex-wrap gap-2">
            <Botao
              variante="contorno"
              onClick={aoBloquear}
              iconeEsquerda={
                usuario.ativo ? (
                  <Lock className="h-4 w-4" aria-hidden />
                ) : (
                  <Unlock className="h-4 w-4" aria-hidden />
                )
              }
            >
              {usuario.ativo ? 'Bloquear acesso' : 'Desbloquear acesso'}
            </Botao>
            {usuario.ativo && (
              <Botao
                variante="contorno"
                onClick={aoGerarCodigo}
                iconeEsquerda={<KeyRound className="h-4 w-4" aria-hidden />}
              >
                Recuperar acesso
              </Botao>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

function ConfirmarPerfil({
  usuario,
  novo,
  ganha,
  perde,
  carregando,
  aoConfirmar,
  aoCancelar,
}: {
  usuario: Usuario
  novo: PerfilExibido
  ganha: string[]
  perde: string[]
  carregando: boolean
  aoConfirmar: () => void
  aoCancelar: () => void
}) {
  const vaiParticipar = perfilGravado(novo) === 'COLABORADOR'
  const jaParticipa = usuario.perfil === 'COLABORADOR'
  let efeito: string
  if (jaParticipa && vaiParticipar) {
    efeito =
      novo === 'AVALIADOR'
        ? 'Continua participando: jornada, pontos, ranking e premiação seguem iguais. Ganha só a tela Avaliar ideias, que abre no dia seguinte ao prazo das ideias.'
        : 'Continua participando como antes e deixa de ver a tela Avaliar ideias. As notas que já deu continuam valendo.'
  } else if (vaiParticipar) {
    efeito =
      'Volta a participar: é inscrito nas campanhas publicadas e os pontos que já tinha voltam a contar no ranking.'
  } else {
    efeito =
      'Deixa de participar: sai do ranking e dos indicadores e não responde mais desafios. Os pontos já lançados ficam guardados, sem contar.'
    if (usuario.avalia_ideias) {
      efeito += ' Na gestão, as ideias já são avaliadas pelo perfil.'
    }
  }
  return (
    <div className="space-y-4 text-sm text-slate-700">
      <p>
        <strong>{usuario.nome_completo}</strong> (RE {usuario.matricula}) passa de{' '}
        <strong>{ROTULO_PERFIL_EXIBIDO[perfilExibido(usuario)]}</strong> para{' '}
        <strong>{ROTULO_PERFIL_EXIBIDO[novo]}</strong>.
      </p>

      {ganha.length > 0 && (
        <ListaPermissoes titulo="Passa a poder" itens={ganha} tom="verde" />
      )}
      {perde.length > 0 && (
        <ListaPermissoes titulo="Deixa de poder" itens={perde} tom="vermelho" />
      )}

      <Alerta tipo="info">{efeito}</Alerta>

      <div className="flex flex-wrap justify-end gap-2">
        <Botao variante="sutil" onClick={aoCancelar}>
          Cancelar
        </Botao>
        <Botao carregando={carregando} onClick={aoConfirmar}>
          Confirmar alteração
        </Botao>
      </div>
    </div>
  )
}

function ListaPermissoes({
  titulo,
  itens,
  tom,
}: {
  titulo: string
  itens: string[]
  tom: 'verde' | 'vermelho'
}) {
  return (
    <div>
      <p className="font-semibold text-slate-800">{titulo}</p>
      <ul className="mt-1.5 space-y-1">
        {itens.map((codigo) => (
          <li
            key={codigo}
            className={`rounded-lg px-3 py-1.5 ${
              tom === 'verde' ? 'bg-emerald-50 text-emerald-800' : 'bg-red-50 text-red-700'
            }`}
          >
            {rotuloPermissao(codigo)}
          </li>
        ))}
      </ul>
    </div>
  )
}

function Dado({ rotulo, children }: { rotulo: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">{rotulo}</dt>
      <dd className="mt-1 text-slate-800">{children}</dd>
    </div>
  )
}

function EtiquetaPerfil({ perfil }: { perfil: PerfilExibido }) {
  const tons: Record<PerfilExibido, string> = {
    ADMIN: 'bg-azul-950 text-white',
    SGQ: 'bg-azul-50 text-azul-900',
    AVALIADOR: 'bg-amber-50 text-amber-800',
    COLABORADOR: 'bg-slate-100 text-slate-700',
  }
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-semibold ${tons[perfil]}`}
    >
      {perfil === 'AVALIADOR' && <Lightbulb className="h-3 w-3" aria-hidden />}
      {ROTULO_PERFIL_EXIBIDO[perfil]}
    </span>
  )
}

function EtiquetaSituacao({ usuario }: { usuario: Usuario }) {
  if (!usuario.ativo) {
    return (
      <span className="rounded-full bg-red-50 px-2.5 py-1 text-[11px] font-semibold text-red-700">
        Bloqueada
      </span>
    )
  }
  if (!usuario.conta_ativada) {
    return (
      <span className="rounded-full bg-amarelo-400/20 px-2.5 py-1 text-[11px] font-semibold text-laranja-700">
        Sem senha definida
      </span>
    )
  }
  return (
    <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-[11px] font-semibold text-emerald-700">
      Ativa
    </span>
  )
}
