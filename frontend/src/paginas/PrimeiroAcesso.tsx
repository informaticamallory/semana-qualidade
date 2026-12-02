import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, KeyRound, ShieldCheck } from 'lucide-react'
import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { LogoMallory } from '@/componentes/Marca'
import { Alerta, Botao, Campo } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import type { DadosIdentificacao, Identificacao, OpcoesCadastro } from '@/lib/tipos'

/**
 * Primeiro acesso, no modelo do sistema de sorteios.
 *
 * Primeira tela: matrícula, data de nascimento e os 5 primeiros dígitos do
 * CPF, que o servidor confere com a base do RH (`/auth/identificar`). Só
 * depois disso aparecem o nome, o setor e o turno, para a pessoa conferir e
 * criar a senha. A data e o CPF não são gravados: servem só para confirmar
 * que é a própria pessoa, já que a matrícula está no crachá.
 */
export default function PrimeiroAcesso() {
  const { autenticado, carregando } = useAuth()
  const [dados, setDados] = useState<DadosIdentificacao | null>(null)
  const [identificacao, setIdentificacao] = useState<Identificacao | null>(null)

  if (!carregando && autenticado) {
    return <Navigate to="/painel" replace />
  }

  return (
    <div className="flex min-h-dvh flex-col bg-slate-100">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto w-full max-w-3xl px-4 py-4">
          <Link to="/" aria-label="Voltar para a página inicial" className="inline-block">
            <LogoMallory />
          </Link>
        </div>
      </header>

      <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-8 sm:py-12">
        {dados && identificacao ? (
          <TelaSenha
            dados={dados}
            identificacao={identificacao}
            aoVoltar={() => setIdentificacao(null)}
          />
        ) : (
          <TelaDados
            inicial={dados}
            aoContinuar={(novos, resultado) => {
              setDados(novos)
              setIdentificacao(resultado)
            }}
          />
        )}
      </main>
    </div>
  )
}

// --------------------------------------------------------------------------
// Moldura comum às duas telas
// --------------------------------------------------------------------------
function CartaoEntrada({
  sobretitulo,
  titulo,
  texto,
  children,
}: {
  sobretitulo: string
  titulo: string
  texto: ReactNode
  children: ReactNode
}) {
  return (
    <section className="animate-sobe-suave rounded-3xl border border-slate-200 bg-white p-6 shadow-cartao sm:p-8">
      <p className="text-xs font-bold uppercase tracking-[0.2em] text-azul-950">
        {sobretitulo}
      </p>
      <h1 className="mt-3 text-2xl font-bold text-azul-950 sm:text-3xl">{titulo}</h1>
      <p className="mt-3 text-base leading-relaxed text-slate-500">{texto}</p>
      {/* Rótulos maiores e em azul-marinho, como no modelo, só nesta tela. */}
      <div className="mt-6 [&_.rotulo]:text-base [&_.rotulo]:font-semibold [&_.rotulo]:text-azul-950">
        {children}
      </div>
    </section>
  )
}

// `!`: o botão base já define cor e tamanho de fonte, e a ordem das classes
// no CSS gerado não garante que a sobrescrita vença sem ele.
const BOTAO_MARINHO = '!bg-azul-950 hover:!bg-azul-900 min-h-12 px-6 !text-base'
const CAMPO_GRANDE = 'min-h-14'

/** "17051990" ou "17/05/1990" → "17/05/1990", conforme a pessoa digita. */
function mascararData(texto: string): string {
  const digitos = texto.replace(/\D/g, '').slice(0, 8)
  if (digitos.length <= 2) return digitos
  if (digitos.length <= 4) return `${digitos.slice(0, 2)}/${digitos.slice(2)}`
  return `${digitos.slice(0, 2)}/${digitos.slice(2, 4)}/${digitos.slice(4)}`
}

/** "17/05/1990" → "1990-05-17", ou null se a data não existir. */
function paraIso(texto: string): string | null {
  const partes = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(texto)
  if (!partes) return null
  const [, dia, mes, ano] = partes
  const data = new Date(Number(ano), Number(mes) - 1, Number(dia))
  const existe =
    data.getFullYear() === Number(ano) &&
    data.getMonth() === Number(mes) - 1 &&
    data.getDate() === Number(dia)
  return existe && Number(ano) >= 1900 && data <= new Date() ? `${ano}-${mes}-${dia}` : null
}

function paraTela(iso: string): string {
  const [ano, mes, dia] = iso.split('-')
  return `${dia}/${mes}/${ano}`
}

// --------------------------------------------------------------------------
// Primeira tela: conferência com a base do RH
// --------------------------------------------------------------------------
function TelaDados({
  inicial,
  aoContinuar,
}: {
  inicial: DadosIdentificacao | null
  aoContinuar: (dados: DadosIdentificacao, resultado: Identificacao) => void
}) {
  const [matricula, setMatricula] = useState(inicial?.matricula ?? '')
  const [nascimento, setNascimento] = useState(
    inicial ? paraTela(inicial.data_nascimento) : '',
  )
  // O CPF não volta preenchido: nem na memória da tela ele fica além do envio.
  const [cpf, setCpf] = useState('')
  const [erro, setErro] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)

  const dataIso = paraIso(nascimento)
  const dataIncompleta = nascimento.length === 10 && dataIso === null

  async function continuar(evento: FormEvent) {
    evento.preventDefault()
    setErro(null)
    if (!dataIso) {
      setErro('Informe a data de nascimento no formato DD/MM/AAAA.')
      return
    }
    if (!/^\d{5}$/.test(cpf)) {
      setErro('Informe os 5 primeiros dígitos do CPF.')
      return
    }

    setEnviando(true)
    const dados: DadosIdentificacao = {
      matricula: matricula.trim(),
      data_nascimento: dataIso,
      cpf_inicio: cpf,
    }
    try {
      const resposta = await api.post<Identificacao>('/api/v1/auth/identificar', dados)
      setCpf('')
      aoContinuar(dados, resposta.data)
    } catch (falha) {
      setErro(mensagemDeErro(falha, 'Não foi possível conferir seus dados.'))
    } finally {
      setEnviando(false)
    }
  }

  return (
    <CartaoEntrada
      sobretitulo="Seu primeiro passo"
      titulo="Meu Passaporte da Qualidade"
      texto="Preencha seus dados para conferirmos com a base de colaboradores."
    >
      {erro && (
        <div className="mb-5">
          <Alerta tipo="erro">{erro}</Alerta>
        </div>
      )}

      {/* Sem noValidate: o navegador avisa o campo vazio, como no modelo. */}
      <form onSubmit={continuar} className="space-y-5">
        <Campo
          rotulo="Matrícula"
          value={matricula}
          onChange={(evento) => setMatricula(evento.target.value)}
          // Teclado numérico no celular. Continua campo de texto (não
          // type="number") para não perder os zeros à esquerda do crachá.
          inputMode="numeric"
          autoComplete="username"
          required
          autoFocus
          className={CAMPO_GRANDE}
          auxiliar="Como consta no crachá, inclusive os zeros à esquerda."
        />
        <Campo
          rotulo="Data de nascimento"
          value={nascimento}
          onChange={(evento) => setNascimento(mascararData(evento.target.value))}
          inputMode="numeric"
          autoComplete="bday"
          placeholder="DD/MM/AAAA"
          maxLength={10}
          required
          className={CAMPO_GRANDE}
          erro={dataIncompleta ? 'Esta data não existe. Confira o dia e o mês.' : undefined}
        />
        <Campo
          rotulo="CPF (5 primeiros dígitos)"
          value={cpf}
          onChange={(evento) => setCpf(evento.target.value.replace(/\D/g, '').slice(0, 5))}
          inputMode="numeric"
          autoComplete="off"
          placeholder="00000"
          maxLength={5}
          required
          className={`${CAMPO_GRANDE} tracking-[0.3em]`}
        />

        <p className="flex gap-2 rounded-xl bg-slate-50 px-4 py-3 text-sm leading-relaxed text-slate-600">
          <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-azul-900" aria-hidden />
          Usado só para confirmar que é você. O sistema não guarda seu CPF nem sua data de
          nascimento.
        </p>

        <Botao type="submit" carregando={enviando} className={BOTAO_MARINHO}>
          Continuar →
        </Botao>
      </form>

      <p className="mt-6 text-sm text-slate-500">
        Já tem cadastro?{' '}
        <Link to="/login" className="font-semibold text-azul-950 underline">
          Entrar com matrícula e senha
        </Link>
      </p>
    </CartaoEntrada>
  )
}

// --------------------------------------------------------------------------
// Segunda tela: conferir os dados e criar a senha (ou informar a que existe)
// --------------------------------------------------------------------------
function TelaSenha({
  dados,
  identificacao,
  aoVoltar,
}: {
  dados: DadosIdentificacao
  identificacao: Identificacao
  aoVoltar: () => void
}) {
  const { entrar, cadastrar } = useAuth()
  const navegar = useNavigate()
  const matricula = dados.matricula

  const criando = identificacao.etapa === 'CRIAR_SENHA'
  // Participante: como no sistema de sorteios, só confere os dados e confirma;
  // a senha é o início do CPF. Gestão sem senha cria uma senha própria.
  const senhaDoCpf = criando && !identificacao.exige_codigo
  const conferidos = identificacao.dados
  const escolheTurno = criando && conferidos !== null && conferidos.turno === null

  // Só quem não tem turno na base escolhe; a lista vem da rota pública.
  const opcoes = useQuery({
    queryKey: ['opcoes-cadastro'],
    queryFn: async () =>
      (await api.get<OpcoesCadastro>('/api/v1/auth/opcoes-cadastro')).data,
    staleTime: 10 * 60 * 1000,
    enabled: escolheTurno,
  })

  const [turnoId, setTurnoId] = useState('')
  const [senha, setSenha] = useState('')
  const [confirmacao, setConfirmacao] = useState('')
  const [codigo, setCodigo] = useState('')
  const [erro, setErro] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)

  async function enviar(evento: FormEvent) {
    evento.preventDefault()
    setErro(null)
    setEnviando(true)
    try {
      if (criando && identificacao.ficha) {
        await cadastrar(
          senhaDoCpf
            ? {
                ficha: identificacao.ficha,
                turno_id: escolheTurno ? Number(turnoId) : undefined,
                data_nascimento: dados.data_nascimento,
                cpf_inicio: dados.cpf_inicio,
              }
            : {
                ficha: identificacao.ficha,
                turno_id: escolheTurno ? Number(turnoId) : undefined,
                senha,
                confirmacao_senha: confirmacao,
                codigo,
              },
        )
      } else {
        // Quem já tem senha entra pela rota de login, com o bloqueio por
        // tentativas de sempre.
        await entrar(matricula, senha)
      }
      navegar('/painel', { replace: true })
    } catch (falha) {
      setErro(
        mensagemDeErro(
          falha,
          criando ? 'Não foi possível criar sua senha.' : 'Não foi possível entrar.',
        ),
      )
    } finally {
      setEnviando(false)
    }
  }

  return (
    <CartaoEntrada
      sobretitulo={criando ? 'Seu primeiro passo' : 'Retomar passaporte'}
      titulo={
        senhaDoCpf
          ? 'Confira seus dados'
          : criando
            ? 'Confira seus dados e crie sua senha'
            : 'Você já tem cadastro'
      }
      texto={
        senhaDoCpf
          ? 'Se estiver tudo certo, confirme para entrar.'
          : criando
            ? 'Use no mínimo 8 caracteres, com pelo menos uma letra e um número.'
            : 'Informe sua senha para continuar de onde parou. Se você não trocou, ela é os 5 primeiros dígitos do seu CPF.'
      }
    >
      {erro && (
        <div className="mb-5">
          <Alerta tipo="erro">{erro}</Alerta>
        </div>
      )}

      {criando && conferidos && (
        <dl className="mb-6 grid gap-x-6 gap-y-3 rounded-2xl bg-slate-50 p-4 text-sm sm:grid-cols-2">
          <div className="sm:col-span-2">
            <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Nome
            </dt>
            <dd className="mt-0.5 text-base font-semibold text-azul-950">
              {conferidos.nome_completo}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Matrícula
            </dt>
            <dd className="mt-0.5 font-semibold text-slate-800">{conferidos.matricula}</dd>
          </div>
          <div>
            <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Área / setor
            </dt>
            <dd className="mt-0.5 font-semibold text-slate-800">{conferidos.setor ?? '—'}</dd>
          </div>
          {conferidos.turno && (
            <div>
              <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Turno
              </dt>
              <dd className="mt-0.5 font-semibold text-slate-800">{conferidos.turno.nome}</dd>
            </div>
          )}
          <p className="text-xs text-slate-500 sm:col-span-2">
            Algum dado errado? Procure a gestão da qualidade antes de continuar.
          </p>
        </dl>
      )}

      <form onSubmit={enviar} className="space-y-5">
        {/* Campo oculto para o gerenciador de senhas associar a matrícula. */}
        <input
          type="text"
          name="username"
          autoComplete="username"
          value={matricula}
          readOnly
          hidden
        />

        {escolheTurno && (
          /*
            Botões de opção, e não lista suspensa: são poucos turnos, e a lista
            nativa abria com a aparência do sistema operacional, destoando da
            tela. Continua sendo um grupo de rádio — teclado, leitor de tela e a
            validação "obrigatório" do navegador funcionam como antes.
          */
          <fieldset>
            <legend className="rotulo">Turno</legend>
            <div className="mt-1 flex flex-wrap gap-2">
              {opcoes.data?.turnos.map((turno) => {
                const marcado = turnoId === String(turno.id)
                return (
                  <label
                    key={turno.id}
                    className={`relative flex min-h-12 cursor-pointer items-center rounded-xl border px-4 text-base font-semibold transition-colors focus-within:ring-2 focus-within:ring-azul-600 focus-within:ring-offset-1 ${
                      marcado
                        ? 'border-azul-950 bg-azul-950 text-white'
                        : 'border-slate-300 bg-white text-slate-700 hover:border-azul-950 hover:text-azul-950'
                    }`}
                  >
                    <input
                      type="radio"
                      name="turno"
                      value={turno.id}
                      checked={marcado}
                      onChange={(evento) => setTurnoId(evento.target.value)}
                      required
                      className="sr-only"
                    />
                    {turno.nome}
                  </label>
                )
              })}
            </div>
            {opcoes.isError && (
              <p className="mt-2 text-sm text-red-700">
                Não foi possível carregar os turnos. Recarregue a página.
              </p>
            )}
          </fieldset>
        )}

        {identificacao.exige_codigo && (
          <Campo
            rotulo="Código do administrador"
            value={codigo}
            onChange={(evento) => setCodigo(evento.target.value.toUpperCase())}
            required
            autoFocus
            placeholder="XXXX-XXXX"
            className={`${CAMPO_GRANDE} font-mono tracking-widest`}
            auxiliar="Cadastros de gestão precisam do código entregue pelo administrador."
          />
        )}

        {senhaDoCpf ? (
          <p className="flex gap-3 rounded-2xl border-2 border-amarelo-400 bg-amarelo-50 px-4 py-3.5 text-base leading-relaxed text-azul-950">
            <KeyRound className="mt-1 h-5 w-5 shrink-0" aria-hidden />
            <span>
              Sua senha será os <strong>5 primeiros dígitos do seu CPF</strong>. Para entrar das
              próximas vezes, use a matrícula e essa senha. Se quiser, troque depois em Meu
              Perfil.
            </span>
          </p>
        ) : (
          <Campo
            rotulo={criando ? 'Nova senha' : 'Senha'}
            type="password"
            value={senha}
            onChange={(evento) => setSenha(evento.target.value)}
            autoComplete={criando ? 'new-password' : 'current-password'}
            required
            autoFocus={!identificacao.exige_codigo}
            className={CAMPO_GRANDE}
          />
        )}

        {criando && !senhaDoCpf && (
          <Campo
            rotulo="Confirme a senha"
            type="password"
            value={confirmacao}
            onChange={(evento) => setConfirmacao(evento.target.value)}
            autoComplete="new-password"
            required
            className={CAMPO_GRANDE}
            erro={
              confirmacao && confirmacao !== senha
                ? 'A confirmação não confere com a senha.'
                : undefined
            }
          />
        )}

        <div className="flex flex-wrap items-center gap-3">
          <Botao type="submit" carregando={enviando} className={BOTAO_MARINHO}>
            {senhaDoCpf ? 'Confirmar →' : criando ? 'Criar senha e entrar →' : 'Entrar →'}
          </Botao>
          <Botao
            type="button"
            variante="sutil"
            onClick={aoVoltar}
            iconeEsquerda={<ArrowLeft className="h-4 w-4" aria-hidden />}
          >
            Voltar
          </Botao>
        </div>
      </form>

      {!criando && (
        <p className="mt-6 text-sm text-slate-500">
          Esqueceu a senha?{' '}
          <Link to="/recuperar-acesso" className="font-semibold text-azul-950 underline">
            Recuperar acesso
          </Link>
        </p>
      )}
    </CartaoEntrada>
  )
}
