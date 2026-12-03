import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  FileSpreadsheet,
  KeyRound,
  Pencil,
  Search,
  Trash2,
  Upload,
  UserCheck,
  UserX,
} from 'lucide-react'
import { useState, type FormEvent, type ReactNode } from 'react'
import { Modal } from '@/componentes/Modal'
import { Alerta, Botao, Campo, Carregando, Cartao, Selecao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { useSetores, useTurnos } from '@/lib/consultas'
import { formatarData } from '@/lib/formato'
import type { ColaboradorBase, PaginaBase, ResultadoCargaBase } from '@/lib/tipos'

const TAMANHO_PAGINA = 25
const MULTIPART = { 'Content-Type': 'multipart/form-data' }

type Situacao = '' | 'ativos' | 'inativos' | 'bloqueados'
type Conta = '' | 'criada' | 'pendente'
type Acao =
  | { tipo: 'desativar' | 'reativar' | 'liberar' | 'editar'; pessoa: ColaboradorBase }
  | { tipo: 'importar' }
  | { tipo: 'apagar' }

/**
 * Base de colaboradores do RH — exclusiva do Superadmin.
 *
 * Quem está na base pode criar a própria conta no primeiro acesso, conferindo
 * matrícula, data de nascimento e os 5 primeiros dígitos do CPF. Esta tela não
 * cria contas. A planilha é lida no servidor e descartada: data e CPF nunca
 * voltam para a tela.
 */
export default function BaseRH() {
  const clienteQuery = useQueryClient()
  const setores = useSetores()

  const [busca, setBusca] = useState('')
  const [termo, setTermo] = useState('')
  const [setor, setSetor] = useState('')
  const [situacao, setSituacao] = useState<Situacao>('')
  const [conta, setConta] = useState<Conta>('')
  const [pagina, setPagina] = useState(1)
  const [acao, setAcao] = useState<Acao | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)
  const [erro, setErro] = useState<string | null>(null)

  const lista = useQuery({
    queryKey: ['admin-base-rh', termo, setor, situacao, conta, pagina],
    queryFn: async () =>
      (
        await api.get<PaginaBase>('/api/v1/base-rh', {
          params: {
            busca: termo || undefined,
            setor_id: setor || undefined,
            situacao: situacao || undefined,
            conta: conta || undefined,
            pagina,
            tamanho: TAMANHO_PAGINA,
          },
        })
      ).data,
  })

  function concluir(mensagem: string) {
    setErro(null)
    setAviso(mensagem)
    setAcao(null)
    void clienteQuery.invalidateQueries({ queryKey: ['admin-base-rh'] })
  }

  function falhar(falha: unknown) {
    setAviso(null)
    setErro(mensagemDeErro(falha))
    setAcao(null)
  }

  const alterar = useMutation({
    mutationFn: async ({ pessoa, rota }: { pessoa: ColaboradorBase; rota: string }) =>
      (await api.post<ColaboradorBase>(`/api/v1/base-rh/${pessoa.id}/${rota}`)).data,
    onSuccess: (pessoa, { rota }) =>
      concluir(
        rota === 'liberar-tentativas'
          ? `${pessoa.nome_completo} pode tentar o primeiro acesso de novo.`
          : `${pessoa.nome_completo} ${pessoa.ativo ? 'voltou para' : 'saiu da'} base.`,
      ),
    onError: falhar,
  })

  function aoBuscar(evento: FormEvent) {
    evento.preventDefault()
    setPagina(1)
    setTermo(busca.trim())
  }

  function filtrar<T>(definir: (valor: T) => void) {
    return (valor: T) => {
      setPagina(1)
      definir(valor)
    }
  }

  const resumo = lista.data?.resumo
  const totalPaginas = lista.data ? Math.max(1, Math.ceil(lista.data.total / TAMANHO_PAGINA)) : 1

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-azul-900">Base do RH</h1>
        <p className="mt-1 text-sm text-slate-600">
          Quem está nesta lista pode criar a própria conta em “Iniciar minha jornada”, conferindo
          matrícula, data de nascimento e os 5 primeiros dígitos do CPF. Esta tela não cria
          contas, e a data e o CPF não ficam guardados.
        </p>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-600">
          {resumo ? (
            <>
              <strong className="text-slate-900">{resumo.total}</strong> pessoa(s) na base ·{' '}
              <strong className="text-slate-900">{resumo.ativos}</strong> ativa(s) ·{' '}
              <strong className="text-slate-900">{resumo.contas_criadas}</strong> já criaram a
              senha
            </>
          ) : (
            ' '
          )}
        </p>
        <div className="flex flex-wrap gap-2">
          {!!resumo?.total && (
            <Botao
              variante="sutil"
              className="text-red-700 hover:bg-red-50"
              onClick={() => setAcao({ tipo: 'apagar' })}
              iconeEsquerda={<Trash2 className="h-4 w-4" aria-hidden />}
            >
              Apagar base
            </Botao>
          )}
          <Botao
            variante="secundario"
            onClick={() => {
              setAviso(null)
              setErro(null)
              setAcao({ tipo: 'importar' })
            }}
            iconeEsquerda={<Upload className="h-4 w-4" aria-hidden />}
          >
            Importar planilha
          </Botao>
        </div>
      </div>

      {aviso && <Alerta tipo="sucesso">{aviso}</Alerta>}
      {erro && <Alerta tipo="erro">{erro}</Alerta>}

      <Cartao>
        <form
          onSubmit={aoBuscar}
          className="grid gap-3 sm:grid-cols-2 lg:grid-cols-[1.4fr_1fr_1fr_1fr_auto] lg:items-end"
        >
          <Campo
            rotulo="Nome ou matrícula"
            value={busca}
            onChange={(evento) => setBusca(evento.target.value)}
            placeholder="Ex.: Maria ou 0123"
          />
          <Selecao
            rotulo="Setor"
            value={setor}
            onChange={(evento) => filtrar(setSetor)(evento.target.value)}
          >
            <option value="">Todos</option>
            {setores.data?.map((item) => (
              <option key={item.id} value={item.id}>
                {item.nome}
              </option>
            ))}
          </Selecao>
          <Selecao
            rotulo="Situação"
            value={situacao}
            onChange={(evento) => filtrar(setSituacao)(evento.target.value as Situacao)}
          >
            <option value="">Todas</option>
            <option value="ativos">Ativas</option>
            <option value="inativos">Desativadas</option>
            <option value="bloqueados">Com tentativas bloqueadas</option>
          </Selecao>
          <Selecao
            rotulo="Conta"
            value={conta}
            onChange={(evento) => filtrar(setConta)(evento.target.value as Conta)}
          >
            <option value="">Todas</option>
            <option value="criada">Já criou a senha</option>
            <option value="pendente">Ainda não criou</option>
          </Selecao>
          <Botao type="submit" iconeEsquerda={<Search className="h-4 w-4" aria-hidden />}>
            Buscar
          </Botao>
        </form>
      </Cartao>

      <Cartao className="!p-0">
        {lista.isPending ? (
          <Carregando texto="Carregando a base…" />
        ) : lista.isError ? (
          <div className="p-5">
            <Alerta tipo="erro">{mensagemDeErro(lista.error)}</Alerta>
          </div>
        ) : lista.data.itens.length === 0 ? (
          <p className="px-5 py-12 text-center text-sm text-slate-500">
            {resumo?.total
              ? 'Ninguém encontrado com esses filtros.'
              : 'A base está vazia. Importe a planilha do RH para liberar o primeiro acesso.'}
          </p>
        ) : (
          <ul className="divide-y divide-slate-200">
            {lista.data.itens.map((pessoa) => (
              <LinhaPessoa
                key={pessoa.id}
                pessoa={pessoa}
                aoAgir={(tipo) => setAcao({ tipo, pessoa })}
              />
            ))}
          </ul>
        )}
      </Cartao>

      {lista.data && lista.data.total > TAMANHO_PAGINA && (
        <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
          <p className="text-slate-500">{lista.data.total} resultado(s)</p>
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
      )}

      {/* ------------------------------------------------------------------ */}
      {acao?.tipo === 'importar' && (
        <Modal titulo="Importar planilha do RH" aoFechar={() => setAcao(null)} largura="lg">
          <ImportarPlanilha
            aoConcluir={(resultado) =>
              concluir(
                `Base importada: ${resultado.novos} nova(s), ${resultado.atualizados} ` +
                  `atualizada(s), ${resultado.desativados} desativada(s). Apague a planilha do ` +
                  'seu computador: ela tem data de nascimento e CPF.',
              )
            }
            aoCancelar={() => setAcao(null)}
          />
        </Modal>
      )}

      {acao?.tipo === 'editar' && (
        <Modal titulo="Corrigir dados da base" aoFechar={() => setAcao(null)} largura="lg">
          <EditarPessoa
            pessoa={acao.pessoa}
            aoConcluir={(pessoa) => concluir(`Dados de ${pessoa.nome_completo} corrigidos na base.`)}
            aoCancelar={() => setAcao(null)}
          />
        </Modal>
      )}

      {acao?.tipo === 'apagar' && (
        <Modal titulo="Apagar a base do RH" aoFechar={() => setAcao(null)}>
          <ApagarBase
            total={resumo?.total ?? 0}
            aoConcluir={(removidos) =>
              concluir(`Base apagada: ${removidos} pessoa(s). As contas já criadas continuam.`)
            }
            aoFalhar={falhar}
            aoCancelar={() => setAcao(null)}
          />
        </Modal>
      )}

      {(acao?.tipo === 'desativar' || acao?.tipo === 'reativar' || acao?.tipo === 'liberar') && (
        <Modal
          titulo={
            acao.tipo === 'desativar'
              ? 'Tirar da base'
              : acao.tipo === 'reativar'
                ? 'Voltar para a base'
                : 'Liberar tentativas'
          }
          aoFechar={() => setAcao(null)}
        >
          <p className="text-sm text-slate-700">
            <strong>{acao.pessoa.nome_completo}</strong> (matrícula {acao.pessoa.matricula}){' '}
            {acao.tipo === 'desativar' &&
              'deixa de poder criar a conta no primeiro acesso. Se já criou a senha, continua entrando — para impedir, bloqueie a conta em Usuários e Permissões.'}
            {acao.tipo === 'reativar' && 'volta a poder criar a conta no primeiro acesso.'}
            {acao.tipo === 'liberar' &&
              'errou a conferência várias vezes e está esperando para tentar de novo. Liberar zera as tentativas desta matrícula.'}
          </p>
          <div className="mt-6 flex flex-wrap justify-end gap-2">
            <Botao variante="sutil" onClick={() => setAcao(null)}>
              Cancelar
            </Botao>
            <Botao
              carregando={alterar.isPending}
              className={acao.tipo === 'desativar' ? '!bg-red-600 hover:!bg-red-800' : ''}
              onClick={() =>
                alterar.mutate({
                  pessoa: acao.pessoa,
                  rota: acao.tipo === 'liberar' ? 'liberar-tentativas' : acao.tipo,
                })
              }
            >
              {acao.tipo === 'desativar'
                ? 'Tirar da base'
                : acao.tipo === 'reativar'
                  ? 'Voltar para a base'
                  : 'Liberar tentativas'}
            </Botao>
          </div>
        </Modal>
      )}
    </div>
  )
}

function LinhaPessoa({
  pessoa,
  aoAgir,
}: {
  pessoa: ColaboradorBase
  aoAgir: (tipo: 'desativar' | 'reativar' | 'liberar' | 'editar') => void
}) {
  const inicial = pessoa.nome_completo.trim().charAt(0).toUpperCase()
  return (
    <li className="flex flex-wrap items-center gap-3 px-4 py-3.5 sm:px-5">
      <span
        aria-hidden
        className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full font-bold ${
          pessoa.ativo ? 'bg-slate-100 text-slate-600' : 'bg-slate-50 text-slate-400'
        }`}
      >
        {inicial}
      </span>
      <div className="min-w-[12rem] flex-1">
        <p className={`font-semibold ${pessoa.ativo ? 'text-slate-900' : 'text-slate-500'}`}>
          {pessoa.nome_completo}
        </p>
        <p className="text-xs text-slate-500">
          Matrícula {pessoa.matricula}
          {pessoa.setor && ` · ${pessoa.setor}`}
          {pessoa.turno && ` · ${pessoa.turno}`}
          {` · na base desde ${formatarData(pessoa.carregado_em)}`}
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-1.5">
        {!pessoa.ativo && <Etiqueta tom="cinza">Desativada</Etiqueta>}
        {pessoa.bloqueado && <Etiqueta tom="vermelho">Tentativas bloqueadas</Etiqueta>}
        {pessoa.conta_criada ? (
          <Etiqueta tom="verde">Conta criada</Etiqueta>
        ) : (
          <Etiqueta tom="cinza">Sem conta</Etiqueta>
        )}
        <BotaoIcone rotulo="Corrigir dados" onClick={() => aoAgir('editar')}>
          <Pencil className="h-4 w-4" aria-hidden />
        </BotaoIcone>
        {pessoa.bloqueado && (
          <BotaoIcone rotulo="Liberar tentativas" onClick={() => aoAgir('liberar')}>
            <KeyRound className="h-4 w-4" aria-hidden />
          </BotaoIcone>
        )}
        {pessoa.ativo ? (
          <BotaoIcone rotulo="Tirar da base" perigo onClick={() => aoAgir('desativar')}>
            <UserX className="h-4 w-4" aria-hidden />
          </BotaoIcone>
        ) : (
          <BotaoIcone rotulo="Voltar para a base" onClick={() => aoAgir('reativar')}>
            <UserCheck className="h-4 w-4" aria-hidden />
          </BotaoIcone>
        )}
      </div>
    </li>
  )
}

function Etiqueta({
  tom,
  children,
}: {
  tom: 'verde' | 'cinza' | 'vermelho'
  children: string
}) {
  const cores = {
    verde: 'bg-emerald-50 text-emerald-700',
    cinza: 'bg-slate-100 text-slate-600',
    vermelho: 'bg-red-50 text-red-700',
  }
  return (
    <span className={`rounded-md px-2.5 py-1 text-xs font-semibold ${cores[tom]}`}>
      {children}
    </span>
  )
}

function BotaoIcone({
  rotulo,
  perigo = false,
  onClick,
  children,
}: {
  rotulo: string
  perigo?: boolean
  onClick: () => void
  children: ReactNode
}) {
  return (
    <button
      type="button"
      title={rotulo}
      aria-label={rotulo}
      onClick={onClick}
      className={`inline-flex h-11 w-11 items-center justify-center rounded-xl text-slate-500 transition-colors ${
        perigo ? 'hover:bg-red-50 hover:text-red-700' : 'hover:bg-slate-100 hover:text-azul-900'
      }`}
    >
      {children}
    </button>
  )
}

/** A mesma regra do servidor (app.core.matricula): só o "00" do crachá antigo sai. */
function matriculaCanonica(texto: string): string {
  const limpo = texto.trim().toUpperCase()
  return /^00\d{4}$/.test(limpo) ? limpo.slice(2) : limpo
}

/**
 * Corrige uma pessoa da base sem subir a planilha de novo. Se ela já tem
 * conta, a matrícula muda lá também (o servidor faz as duas juntas). Data de
 * nascimento e CPF não voltam do servidor (só existe o código de
 * conferência): para refazer a conferência, digita-se os dois de novo.
 */
function EditarPessoa({
  pessoa,
  aoConcluir,
  aoCancelar,
}: {
  pessoa: ColaboradorBase
  aoConcluir: (pessoa: ColaboradorBase) => void
  aoCancelar: () => void
}) {
  const setores = useSetores()
  const turnos = useTurnos()
  const [matricula, setMatricula] = useState(pessoa.matricula)
  const [nome, setNome] = useState(pessoa.nome_completo)
  const [setorId, setSetorId] = useState(pessoa.setor_id ? String(pessoa.setor_id) : '')
  const [turnoId, setTurnoId] = useState(pessoa.turno_id ? String(pessoa.turno_id) : '')
  const [nascimento, setNascimento] = useState('')
  const [cpf, setCpf] = useState('')
  const [erro, setErro] = useState<string | null>(null)

  const nomeLimpo = nome.trim().replace(/\s+/g, ' ')
  const refazConferencia = nascimento !== '' || cpf !== ''
  const conferenciaCompleta = nascimento !== '' && /^\d{5}$/.test(cpf)

  const matriculaNova = matriculaCanonica(matricula)
  const mudaMatricula = matriculaNova !== pessoa.matricula
  const matriculaValida = /^[A-Z0-9]+$/.test(matriculaNova) && matriculaNova.length <= 32

  const corpo: Record<string, string | number | null> = {}
  if (mudaMatricula) corpo.matricula = matriculaNova
  if (nomeLimpo !== pessoa.nome_completo) corpo.nome_completo = nomeLimpo
  if (setorId && Number(setorId) !== pessoa.setor_id) corpo.setor_id = Number(setorId)
  if ((turnoId ? Number(turnoId) : null) !== pessoa.turno_id)
    corpo.turno_id = turnoId ? Number(turnoId) : null
  if (conferenciaCompleta) {
    corpo.data_nascimento = nascimento
    corpo.cpf_inicio = cpf
  }
  const mudou = Object.keys(corpo).length > 0
  const valido =
    matriculaValida &&
    nomeLimpo.length >= 3 &&
    setorId !== '' &&
    (!refazConferencia || conferenciaCompleta)

  const salvar = useMutation({
    mutationFn: async () =>
      (await api.patch<ColaboradorBase>(`/api/v1/base-rh/${pessoa.id}`, corpo)).data,
    onSuccess: aoConcluir,
    onError: (falha) => setErro(mensagemDeErro(falha)),
  })

  // O setor ou turno atual pode estar desativado e fora da lista: mantém visível.
  const setorFora = pessoa.setor_id && !setores.data?.some((item) => item.id === pessoa.setor_id)
  const turnoFora = pessoa.turno_id && !turnos.data?.some((item) => item.id === pessoa.turno_id)

  return (
    <form
      className="space-y-4"
      onSubmit={(evento) => {
        evento.preventDefault()
        if (valido && mudou) salvar.mutate()
      }}
    >
      {pessoa.conta_criada && (
        <Alerta tipo="info">
          Esta pessoa já criou a senha. Nome, setor e turno mudam só na base; os da conta (que
          valem no ranking) se corrigem em <strong>Usuários e Permissões</strong>. A matrícula
          muda nos dois.
        </Alerta>
      )}

      <Campo
        rotulo="Matrícula"
        value={matricula}
        onChange={(evento) => setMatricula(evento.target.value)}
        maxLength={32}
        autoComplete="off"
        required
        erro={matricula.trim() && !matriculaValida ? 'Só letras e números.' : undefined}
        auxiliar={
          mudaMatricula && matriculaValida
            ? `Passa de ${pessoa.matricula} para ${matriculaNova}.`
            : 'Como consta no crachá.'
        }
      />
      {mudaMatricula && matriculaValida && pessoa.conta_criada && (
        <Alerta tipo="erro">
          A conta dela também passa para a matrícula <strong>{matriculaNova}</strong>: o login
          com {pessoa.matricula} deixa de funcionar. A senha, os pontos e as respostas continuam.
          Avise a pessoa.
        </Alerta>
      )}

      <Campo
        rotulo="Nome completo"
        value={nome}
        onChange={(evento) => setNome(evento.target.value)}
        maxLength={160}
        required
      />
      <div className="grid gap-3 sm:grid-cols-2">
        <Selecao rotulo="Setor" value={setorId} onChange={(evento) => setSetorId(evento.target.value)}>
          <option value="" disabled>
            Escolha o setor
          </option>
          {setorFora && <option value={pessoa.setor_id ?? ''}>{pessoa.setor}</option>}
          {setores.data?.map((item) => (
            <option key={item.id} value={item.id}>
              {item.nome}
            </option>
          ))}
        </Selecao>
        <Selecao rotulo="Turno" value={turnoId} onChange={(evento) => setTurnoId(evento.target.value)}>
          <option value="">Sem turno (a pessoa escolhe no primeiro acesso)</option>
          {turnoFora && <option value={pessoa.turno_id ?? ''}>{pessoa.turno}</option>}
          {turnos.data?.map((item) => (
            <option key={item.id} value={item.id}>
              {item.nome}
            </option>
          ))}
        </Selecao>
      </div>

      <fieldset className="rounded-xl bg-slate-50 p-4">
        <legend className="sr-only">Refazer a conferência do primeiro acesso</legend>
        <p className="text-sm font-semibold text-slate-900">
          Refazer a conferência do primeiro acesso (opcional)
        </p>
        <p className="mt-1 text-xs text-slate-500">
          Use se a data de nascimento ou o CPF vieram errados do RH. Os dados atuais não aparecem
          porque não ficam guardados: digite os dois. Deixe em branco para manter.
        </p>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <Campo
            rotulo="Data de nascimento"
            type="date"
            value={nascimento}
            onChange={(evento) => setNascimento(evento.target.value)}
            autoComplete="off"
          />
          <Campo
            rotulo="5 primeiros dígitos do CPF"
            value={cpf}
            onChange={(evento) => setCpf(evento.target.value.replace(/\D/g, '').slice(0, 5))}
            inputMode="numeric"
            autoComplete="off"
          />
        </div>
        {refazConferencia && !conferenciaCompleta && (
          <p className="mt-2 text-xs font-semibold text-laranja-700">
            Preencha a data e os 5 dígitos do CPF juntos.
          </p>
        )}
      </fieldset>

      {erro && <Alerta tipo="erro">{erro}</Alerta>}

      <div className="flex flex-wrap justify-end gap-2">
        <Botao variante="sutil" type="button" onClick={aoCancelar}>
          Cancelar
        </Botao>
        <Botao type="submit" disabled={!valido || !mudou} carregando={salvar.isPending}>
          Salvar correção
        </Botao>
      </div>
    </form>
  )
}

function ImportarPlanilha({
  aoConcluir,
  aoCancelar,
}: {
  aoConcluir: (resultado: ResultadoCargaBase) => void
  aoCancelar: () => void
}) {
  const [arquivo, setArquivo] = useState<File | null>(null)
  const [completa, setCompleta] = useState(false)
  const [criar, setCriar] = useState(false)
  const [previa, setPrevia] = useState<ResultadoCargaBase | null>(null)
  const [erro, setErro] = useState<string | null>(null)

  function formulario(): FormData {
    const dados = new FormData()
    dados.append('arquivo', arquivo as File)
    dados.append('criar_faltantes', String(criar))
    dados.append('desativar_ausentes', String(completa))
    return dados
  }

  const conferir = useMutation({
    mutationFn: async () =>
      (
        await api.post<ResultadoCargaBase>('/api/v1/base-rh/conferir', formulario(), {
          headers: MULTIPART,
        })
      ).data,
    onSuccess: (dados) => {
      setErro(null)
      setPrevia(dados)
    },
    onError: (falha) => {
      setPrevia(null)
      setErro(mensagemDeErro(falha))
    },
  })

  const importar = useMutation({
    mutationFn: async () =>
      (
        await api.post<ResultadoCargaBase>('/api/v1/base-rh/importar', formulario(), {
          headers: MULTIPART,
          // Cada pessoa leva um cálculo de segurança; bases grandes demoram.
          timeout: 10 * 60 * 1000,
        })
      ).data,
    onSuccess: aoConcluir,
    onError: (falha) => setErro(mensagemDeErro(falha)),
  })

  // Mudou o arquivo ou uma opção: a conferência anterior não vale mais.
  function mudou<T>(definir: (valor: T) => void) {
    return (valor: T) => {
      setPrevia(null)
      setErro(null)
      definir(valor)
    }
  }

  return (
    <div className="space-y-5">
      <div className="rounded-xl bg-slate-50 p-4 text-sm text-slate-700">
        <p className="flex items-center gap-2 font-semibold text-slate-900">
          <FileSpreadsheet className="h-4 w-4" aria-hidden />
          Planilha .xlsx ou .csv, com estas colunas
        </p>
        <p className="mt-1.5">
          matrícula · nome · setor · turno (pode ficar vazio) · data de nascimento · CPF
        </p>
        <p className="mt-1.5 text-xs text-slate-500">
          Formate a coluna de matrícula como <strong>texto</strong> no Excel: como número, ela
          perde os zeros à esquerda (0174 viraria 174). O “00” do crachá antigo sai sozinho:
          000174 é gravado como 0174. A planilha é lida e descartada; só fica um código de
          conferência.
        </p>
      </div>

      <div>
        <label className="rotulo" htmlFor="planilha-rh">
          Arquivo
        </label>
        <input
          id="planilha-rh"
          type="file"
          accept=".xlsx,.csv"
          onChange={(evento) => mudou(setArquivo)(evento.target.files?.[0] ?? null)}
          className="block w-full rounded-xl border-2 border-dashed border-slate-200 bg-white px-4 py-3 text-sm text-slate-700 file:mr-3 file:rounded-lg file:border-0 file:bg-azul-900 file:px-3 file:py-2 file:text-sm file:font-semibold file:text-white"
        />
      </div>

      <fieldset>
        <legend className="rotulo">Quem já está na base e não veio na planilha</legend>
        <div className="mt-1 grid gap-2 sm:grid-cols-2">
          <Opcao
            marcada={!completa}
            titulo="Complemento"
            texto="Só inclui e atualiza. Ninguém sai da base."
            aoMarcar={() => mudou(setCompleta)(false)}
          />
          <Opcao
            marcada={completa}
            titulo="Carga completa"
            texto="Quem não veio deixa de poder criar a conta. Quem já tem senha continua entrando."
            aoMarcar={() => mudou(setCompleta)(true)}
          />
        </div>
      </fieldset>

      <label className="flex items-start gap-3 text-sm text-slate-700">
        <input
          type="checkbox"
          checked={criar}
          onChange={(evento) => mudou(setCriar)(evento.target.checked)}
          className="mt-0.5 h-5 w-5 rounded border-slate-300"
        />
        <span>
          Criar setores e turnos que ainda não existem no sistema. Sem isso, um nome escrito
          diferente recusa a planilha.
        </span>
      </label>

      {erro && (
        <Alerta tipo="erro">
          <span className="whitespace-pre-line">{erro}</span>
        </Alerta>
      )}

      {previa && (
        <Alerta tipo="info" titulo="Conferido. Nada foi gravado ainda.">
          {previa.lidas} linha(s) lida(s): {previa.novos} nova(s), {previa.atualizados}{' '}
          atualizada(s)
          {completa && `, ${previa.desativados} desativada(s)`}.
          {previa.criados.length > 0 && <> Vão ser criados: {previa.criados.join(', ')}.</>}
        </Alerta>
      )}

      <div className="flex flex-wrap justify-end gap-2">
        <Botao variante="sutil" onClick={aoCancelar}>
          Cancelar
        </Botao>
        {previa ? (
          <Botao
            variante="secundario"
            carregando={importar.isPending}
            onClick={() => importar.mutate()}
          >
            {importar.isPending ? 'Importando…' : 'Confirmar importação'}
          </Botao>
        ) : (
          <Botao disabled={!arquivo} carregando={conferir.isPending} onClick={() => conferir.mutate()}>
            Conferir planilha
          </Botao>
        )}
      </div>
    </div>
  )
}

function Opcao({
  marcada,
  titulo,
  texto,
  aoMarcar,
}: {
  marcada: boolean
  titulo: string
  texto: string
  aoMarcar: () => void
}) {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={marcada}
      onClick={aoMarcar}
      className={`rounded-xl border-2 p-3 text-left transition-colors ${
        marcada ? 'border-azul-900 bg-azul-50' : 'border-slate-200 bg-white hover:border-slate-300'
      }`}
    >
      <span className="block text-sm font-bold text-slate-900">{titulo}</span>
      <span className="mt-0.5 block text-xs text-slate-600">{texto}</span>
    </button>
  )
}

function ApagarBase({
  total,
  aoConcluir,
  aoFalhar,
  aoCancelar,
}: {
  total: number
  aoConcluir: (removidos: number) => void
  aoFalhar: (falha: unknown) => void
  aoCancelar: () => void
}) {
  const [palavra, setPalavra] = useState('')
  const apagar = useMutation({
    mutationFn: async () =>
      (await api.post<{ removidos: number }>('/api/v1/base-rh/apagar', { confirmacao: palavra }))
        .data,
    onSuccess: (dados) => aoConcluir(dados.removidos),
    onError: aoFalhar,
  })
  const confirmado = palavra.trim().toUpperCase() === 'APAGAR'

  return (
    <div className="space-y-4 text-sm text-slate-700">
      <p>
        As <strong>{total}</strong> pessoa(s) da base serão apagadas, junto com as tentativas de
        conferência. Isso não se desfaz. Quem ainda não criou a senha não consegue mais fazer o
        primeiro acesso até uma nova importação. <strong>Contas já criadas continuam.</strong>
      </p>
      <p>Use no fim da campanha, como pede a LGPD.</p>
      <Campo
        rotulo='Digite "APAGAR" para confirmar'
        value={palavra}
        onChange={(evento) => setPalavra(evento.target.value)}
        autoComplete="off"
      />
      <div className="flex flex-wrap justify-end gap-2">
        <Botao variante="sutil" onClick={aoCancelar}>
          Cancelar
        </Botao>
        <Botao
          disabled={!confirmado}
          carregando={apagar.isPending}
          className="!bg-red-600 hover:!bg-red-800"
          onClick={() => apagar.mutate()}
        >
          Apagar a base
        </Botao>
      </div>
    </div>
  )
}
