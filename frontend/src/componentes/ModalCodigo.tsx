import { Copy, KeyRound, X } from 'lucide-react'
import { useState } from 'react'
import { Alerta, Botao } from '@/componentes/ui'
import { formatarDataHora } from '@/lib/formato'

interface ModalCodigoProps {
  nome: string
  matricula: string
  codigo: string
  expiraEm: string
  exigeCodigo: boolean
  aviso: string
  aoFechar: () => void
}

/**
 * Exibe um código de ativação recém-gerado.
 *
 * O código aparece **uma única vez**: no banco fica apenas o hash. Se for
 * perdido, o caminho é gerar outro.
 *
 * Colaboradores não usam código — entram pelo cadastro próprio —, então para
 * eles o modal só confirma que a senha pode ser criada de novo.
 */
export function ModalCodigo({
  nome,
  matricula,
  codigo,
  expiraEm,
  exigeCodigo,
  aviso,
  aoFechar,
}: ModalCodigoProps) {
  const [copiado, setCopiado] = useState(false)

  async function copiar() {
    try {
      await navigator.clipboard.writeText(codigo)
      setCopiado(true)
      setTimeout(() => setCopiado(false), 2500)
    } catch {
      // Sem permissão de área de transferência: o código continua visível.
      setCopiado(false)
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="titulo-codigo"
    >
      <div className="w-full max-w-md rounded-xl2 bg-white p-6 shadow-xl">
        <div className="mb-4 flex items-start justify-between gap-4">
          <h2 id="titulo-codigo" className="flex items-center gap-2 text-lg font-bold text-azul-900">
            <KeyRound className="h-5 w-5" aria-hidden />
            {exigeCodigo ? 'Código de ativação' : 'Acesso liberado'}
          </h2>
          <button
            type="button"
            onClick={aoFechar}
            aria-label="Fechar"
            className="rounded-lg p-1.5 text-slate-500 transition-colors hover:bg-slate-100"
          >
            <X className="h-5 w-5" aria-hidden />
          </button>
        </div>

        <p className="text-sm text-slate-600">
          Para <strong>{nome}</strong> (matrícula {matricula}).
        </p>

        {exigeCodigo ? (
          <>
            <p className="my-5 rounded-xl border-2 border-dashed border-azul-200 bg-azul-50 py-5 text-center font-mono text-2xl font-bold tracking-[0.2em] text-azul-900">
              {codigo}
            </p>

            <Alerta tipo="info">
              Este código não poderá ser consultado novamente. Entregue-o agora a quem vai
              acessar. Válido até {formatarDataHora(expiraEm)}.
            </Alerta>

            <div className="mt-5 flex gap-3">
              <Botao
                larguraTotal
                onClick={copiar}
                iconeEsquerda={<Copy className="h-4 w-4" aria-hidden />}
              >
                {copiado ? 'Copiado!' : 'Copiar código'}
              </Botao>
              <Botao variante="sutil" onClick={aoFechar}>
                Fechar
              </Botao>
            </div>
          </>
        ) : (
          <>
            <div className="my-5">
              <Alerta tipo="sucesso">{aviso}</Alerta>
            </div>
            <Botao larguraTotal onClick={aoFechar}>
              Entendi
            </Botao>
          </>
        )}
      </div>
    </div>
  )
}
