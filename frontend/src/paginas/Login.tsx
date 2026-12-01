import { LogIn } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { LogoMallory } from '@/componentes/Marca'
import { Alerta, Botao, Campo } from '@/componentes/ui'
import { mensagemDeErro } from '@/lib/api'
import { useAuth } from '@/lib/auth'

export default function Login() {
  const { entrar, autenticado, carregando } = useAuth()
  const navegar = useNavigate()
  const local = useLocation()

  const [matricula, setMatricula] = useState('')
  const [senha, setSenha] = useState('')
  const [erro, setErro] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)

  if (!carregando && autenticado) {
    return <Navigate to="/painel" replace />
  }

  const destino = (local.state as { de?: string } | null)?.de ?? '/painel'

  async function aoEnviar(evento: FormEvent) {
    evento.preventDefault()
    setErro(null)
    setEnviando(true)
    try {
      await entrar(matricula, senha)
      navegar(destino, { replace: true })
    } catch (falha) {
      setErro(mensagemDeErro(falha, 'Não foi possível entrar.'))
    } finally {
      setEnviando(false)
    }
  }

  return (
    <div className="flex min-h-dvh flex-col bg-gradient-to-b from-azul-50/50 to-white">
      <header className="mx-auto w-full max-w-md px-4 py-6">
        <Link to="/" aria-label="Voltar para a página inicial">
          <LogoMallory />
        </Link>
      </header>

      <main className="mx-auto w-full max-w-md flex-1 px-4 pb-12">
        <div className="cartao animate-sobe-suave p-6 sm:p-8">
          <h1 className="text-2xl font-bold text-azul-900">Entrar</h1>
          <p className="mt-1 text-sm text-slate-600">
            Use sua matrícula e sua senha. Se você não trocou, a senha é os 5 primeiros dígitos
            do seu CPF.
          </p>

          <form onSubmit={aoEnviar} className="mt-6 space-y-4" noValidate>
            {erro && <Alerta tipo="erro">{erro}</Alerta>}

            <Campo
              rotulo="Matrícula (RE)"
              name="matricula"
              value={matricula}
              onChange={(e) => setMatricula(e.target.value)}
              autoComplete="username"
              inputMode="text"
              required
              autoFocus
              auxiliar="Informe exatamente como consta no crachá, inclusive os zeros à esquerda."
            />

            <Campo
              rotulo="Senha"
              name="senha"
              type="password"
              value={senha}
              onChange={(e) => setSenha(e.target.value)}
              autoComplete="current-password"
              required
            />

            <Botao
              type="submit"
              larguraTotal
              carregando={enviando}
              iconeEsquerda={<LogIn className="h-4 w-4" aria-hidden />}
            >
              Entrar
            </Botao>
          </form>

          <div className="mt-6 space-y-2 border-t border-slate-200 pt-5 text-sm">
            <p className="text-slate-600">
              Primeira vez aqui?{' '}
              <Link to="/primeiro-acesso" className="font-semibold text-azul-900 underline">
                Criar meu passaporte
              </Link>
            </p>
            <p className="text-slate-600">
              Esqueceu a senha?{' '}
              <Link to="/recuperar-acesso" className="font-semibold text-azul-900 underline">
                Recuperar acesso
              </Link>
            </p>
          </div>
        </div>
      </main>
    </div>
  )
}
