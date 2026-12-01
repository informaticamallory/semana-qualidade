import { ArrowRight, Eye, Lightbulb, LogIn, Route, Search, SquareCheck, Zap } from 'lucide-react'
import { Link, Navigate } from 'react-router-dom'
import { LogoMallory, LogoTema } from '@/componentes/Marca'
import { Botao } from '@/componentes/ui'
import { useAuth } from '@/lib/auth'

/**
 * As seis paradas da Semana da Qualidade #SDQ26, como no Diário de Bordo
 * (dossiê, seção 3). Os dias são os da programação aprovada; as datas reais
 * vêm do calendário da campanha, dentro do sistema.
 */
const ESTACOES = [
  { atitude: 'Perceber', nome: 'Olhar de Qualidade', dia: 'Segunda', Icone: Eye },
  { atitude: 'Fazer', nome: 'Jeito Certo de Fazer', dia: 'Terça', Icone: SquareCheck },
  { atitude: 'Decidir', nome: 'Caminhos da Decisão', dia: 'Terça', Icone: Route },
  { atitude: 'Agir', nome: 'Contra o Relógio', dia: 'Quarta', Icone: Zap },
  { atitude: 'Avaliar', nome: 'Fato ou Achismo?', dia: 'Quarta', Icone: Search },
  { atitude: 'Melhorar', nome: 'Melhoria em Cadeia', dia: 'Quinta', Icone: Lightbulb },
]

export default function Inicio() {
  const { autenticado, carregando } = useAuth()

  if (!carregando && autenticado) {
    return <Navigate to="/painel" replace />
  }

  return (
    <div className="min-h-dvh bg-slate-50">
      <div className="bg-azul-900 text-white">
        <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4 sm:px-6">
          <LogoMallory className="!px-0" />
          <Link
            to="/login"
            className="inline-flex min-h-11 items-center gap-2 rounded-xl px-4 text-sm font-semibold text-white transition-colors hover:bg-white/10"
          >
            <LogIn className="h-4 w-4" aria-hidden />
            <span className="hidden sm:inline">Já tenho acesso</span>
            <span className="sm:hidden">Entrar</span>
          </Link>
        </header>

        <section className="mx-auto grid max-w-6xl animate-sobe-suave items-center gap-8 px-4 pb-14 pt-6 sm:px-6 md:grid-cols-[1.1fr_1fr] md:pb-20 md:pt-10">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.25em] text-amarelo-400">
              Semana da Qualidade · 2026
            </p>
            <h1 className="mt-4 text-3xl font-bold leading-tight sm:text-5xl">
              Embarque na Jornada da Qualidade
            </h1>
            <p className="mt-4 max-w-xl text-base leading-relaxed text-white/80 sm:text-lg">
              Seis paradas, seis atitudes. Em cada estação, um desafio curto que vale pontos,
              carimbo no passaporte e brindes do dia.
            </p>

            <div className="mt-8 flex flex-col gap-3 sm:flex-row">
              <Link to="/primeiro-acesso" className="sm:w-auto">
                <Botao
                  variante="secundario"
                  larguraTotal
                  className="min-h-12 sm:w-auto"
                  iconeEsquerda={<ArrowRight className="h-4 w-4" aria-hidden />}
                >
                  Iniciar minha jornada
                </Botao>
              </Link>
              <Link to="/login" className="sm:w-auto">
                <Botao
                  variante="contorno"
                  larguraTotal
                  className="min-h-12 !border-white/60 !bg-transparent !text-white hover:!bg-white/10 sm:w-auto"
                >
                  Já tenho acesso
                </Botao>
              </Link>
            </div>
          </div>

          <div className="flex justify-center md:justify-end">
            <LogoTema className="h-auto max-h-72 max-w-full" />
          </div>
        </section>
      </div>

      <main className="mx-auto max-w-6xl px-4 pb-20 sm:px-6">
        <section aria-labelledby="titulo-estacoes" className="pt-10">
          <h2 id="titulo-estacoes" className="text-xl font-bold text-azul-900">
            Seis paradas, seis atitudes
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            Cada estação é liberada no seu dia. Quem concluir as estações do dia concorre aos
            brindes do dia; os pontos somam no ranking da semana.
          </p>

          <ul className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {ESTACOES.map(({ atitude, nome, dia, Icone }, indice) => (
              <li key={atitude} className="cartao flex gap-4 p-5">
                <div
                  className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-azul-900 text-amarelo-400"
                  aria-hidden
                >
                  <Icone className="h-5 w-5" />
                </div>
                <div>
                  <p className="text-xs font-bold uppercase tracking-wide text-laranja-700">
                    Estação {String(indice + 1).padStart(2, '0')} · {dia}
                  </p>
                  <p className="mt-0.5 font-titulo text-base font-bold text-azul-900">
                    {atitude}
                  </p>
                  <p className="text-sm text-slate-600">{nome}</p>
                </div>
              </li>
            ))}
          </ul>
        </section>
      </main>

      <footer className="bg-azul-900">
        <div className="mx-auto max-w-6xl px-4 py-6 text-sm text-white/70 sm:px-6">
          Semana da Qualidade Mallory 2026 &middot; #SDQ26
        </div>
      </footer>
    </div>
  )
}
