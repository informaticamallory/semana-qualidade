import { ChevronRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { ITENS_ADMINISTRACAO, ITENS_GESTAO, type ItemNavegacao } from '@/componentes/Layout'
import { useAuth } from '@/lib/auth'

/**
 * Índice da área de gestão.
 *
 * No desktop o menu lateral já lista tudo; esta página é o atalho do celular,
 * onde a barra inferior não comporta todas as áreas.
 */
export default function Gestao() {
  const { ehAdmin } = useAuth()

  return (
    <div className="space-y-8">
      <section className="space-y-4">
        <h1 className="text-2xl font-bold text-azul-900">Gestão da qualidade</h1>
        <ListaDeAreas itens={ITENS_GESTAO} />
      </section>

      {ehAdmin && (
        <section className="space-y-4">
          <h2 className="text-lg font-bold text-azul-900">Administração</h2>
          <ListaDeAreas itens={ITENS_ADMINISTRACAO} />
        </section>
      )}
    </div>
  )
}

function ListaDeAreas({ itens }: { itens: ItemNavegacao[] }) {
  return (
    <ul className="grid gap-4 sm:grid-cols-2">
      {itens.map(({ rotulo, destino, Icone, descricao }) => (
        <li key={destino}>
          <Link to={destino} className="cartao flex items-center gap-4 p-5 hover:bg-slate-50">
            <span
              className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-azul-50 text-azul-900"
              aria-hidden
            >
              <Icone className="h-5 w-5" />
            </span>
            <div className="min-w-0 flex-1">
              <p className="font-semibold text-slate-800">{rotulo}</p>
              {descricao && <p className="mt-0.5 text-xs text-slate-500">{descricao}</p>}
            </div>
            <ChevronRight className="h-4 w-4 shrink-0 text-slate-400" aria-hidden />
          </Link>
        </li>
      ))}
    </ul>
  )
}
