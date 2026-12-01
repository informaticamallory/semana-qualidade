import { LifeBuoy } from 'lucide-react'
import { Link } from 'react-router-dom'
import { LogoMallory } from '@/componentes/Marca'
import { Alerta, Botao } from '@/componentes/ui'

/**
 * Recuperação assistida (seção 4).
 *
 * Não existe autoatendimento por e-mail: quem libera um novo acesso é a gestão
 * da qualidade, gerando um código de ativação. A senha anterior nunca é
 * revelada a ninguém, nem ao administrador.
 */
export default function RecuperarAcesso() {
  return (
    <div className="flex min-h-dvh flex-col bg-gradient-to-b from-azul-50/50 to-white">
      <header className="mx-auto w-full max-w-md px-4 py-6">
        <Link to="/" aria-label="Voltar para a página inicial">
          <LogoMallory />
        </Link>
      </header>

      <main className="mx-auto w-full max-w-md flex-1 px-4 pb-12">
        <div className="cartao animate-sobe-suave p-6 sm:p-8">
          <div
            className="flex h-12 w-12 items-center justify-center rounded-xl bg-azul-50 text-azul-900"
            aria-hidden
          >
            <LifeBuoy className="h-6 w-6" />
          </div>

          <h1 className="mt-4 text-2xl font-bold text-azul-900">Recuperar acesso</h1>
          <p className="mt-2 text-sm leading-relaxed text-slate-600">
            Por segurança, a redefinição de senha é feita com apoio da gestão da qualidade. Nenhuma
            senha anterior pode ser consultada, nem por administradores.
          </p>

          <ol className="mt-6 space-y-4 text-sm text-slate-700">
            {[
              'Procure o gestor da qualidade da sua área e informe sua matrícula.',
              'Ele libera a redefinição da sua senha.',
              'Volte em "Iniciar minha jornada", informe matrícula, data de nascimento e os 5 primeiros dígitos do CPF, e crie uma nova senha.',
            ].map((passo, indice) => (
              <li key={passo} className="flex gap-3">
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-azul-900 text-xs font-bold text-white">
                  {indice + 1}
                </span>
                <span>{passo}</span>
              </li>
            ))}
          </ol>

          <div className="mt-6">
            <Alerta tipo="info">
              Seu histórico, pontos e passaporte continuam preservados. Apenas a senha é redefinida.
              Perfis de gestão também informam o código entregue pelo administrador.
            </Alerta>
          </div>

          <div className="mt-6 space-y-3">
            <Link to="/primeiro-acesso">
              <Botao larguraTotal>Criar nova senha</Botao>
            </Link>
            <Link to="/login">
              <Botao variante="sutil" larguraTotal>
                Voltar para o login
              </Botao>
            </Link>
          </div>
        </div>
      </main>
    </div>
  )
}
