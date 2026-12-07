import { LogOut, Play } from 'lucide-react'
import { Modal } from '@/componentes/Modal'
import { Botao } from '@/componentes/ui'

/**
 * "Deseja realmente sair?" — mostrado quando a pessoa tenta deixar uma
 * estação com a partida em andamento. Ficar é o botão principal.
 */
export function ConfirmarSaida({
  mensagem,
  rotuloSair = 'Sair mesmo assim',
  aoFicar,
  aoSair,
}: {
  mensagem: string
  rotuloSair?: string
  aoFicar: () => void
  aoSair: () => void
}) {
  return (
    <Modal titulo="Deseja realmente sair?" aoFechar={aoFicar}>
      <p className="whitespace-pre-line text-sm leading-relaxed text-slate-700">{mensagem}</p>
      <div className="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
        <Botao
          type="button"
          variante="contorno"
          onClick={aoSair}
          iconeEsquerda={<LogOut className="h-4 w-4" aria-hidden />}
        >
          {rotuloSair}
        </Botao>
        <Botao
          type="button"
          onClick={aoFicar}
          iconeEsquerda={<Play className="h-4 w-4" aria-hidden />}
          autoFocus
        >
          Continuar na estação
        </Botao>
      </div>
    </Modal>
  )
}
