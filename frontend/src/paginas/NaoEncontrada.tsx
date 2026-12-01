import { Link } from 'react-router-dom'
import { Botao } from '@/componentes/ui'

export default function NaoEncontrada() {
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-4 px-4 text-center">
      <p className="text-5xl font-titulo font-bold text-azul-900">404</p>
      <h1 className="text-xl font-bold text-slate-800">Página não encontrada</h1>
      <p className="max-w-sm text-sm text-slate-600">
        O endereço acessado não existe ou a atividade ainda não foi liberada.
      </p>
      <Link to="/">
        <Botao>Voltar ao início</Botao>
      </Link>
    </main>
  )
}
