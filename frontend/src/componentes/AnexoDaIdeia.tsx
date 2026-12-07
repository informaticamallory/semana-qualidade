import { FileText, Paperclip, X } from 'lucide-react'
import { useId, useRef } from 'react'
import { urlArquivo } from '@/lib/api'
import type { AnexoDaIdeia } from '@/lib/tipos'

/** O mesmo limite do servidor (services.anexos_ideia.LIMITE_MB). */
export const LIMITE_ANEXO_MB = 10
const LIMITE_ANEXO_BYTES = LIMITE_ANEXO_MB * 1024 * 1024
const EXTENSOES = ['.jpg', '.jpeg', '.png', '.webp', '.pdf']
export const ACEITA_ANEXO = 'image/jpeg,image/png,image/webp,application/pdf,.jpg,.jpeg,.png,.webp,.pdf'

export function formatarTamanho(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  return `${(bytes / (1024 * 1024)).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} MB`
}

/**
 * Confere o arquivo antes de enviar, só para avisar cedo. Quem decide é o
 * servidor, que olha o conteúdo e não a extensão.
 */
export function problemaDoAnexo(arquivo: File): string | null {
  const nome = arquivo.name.toLowerCase()
  if (!EXTENSOES.some((extensao) => nome.endsWith(extensao))) {
    return 'Escolha uma imagem (JPG, PNG ou WebP) ou um PDF.'
  }
  if (arquivo.size > LIMITE_ANEXO_BYTES) {
    return `O arquivo tem ${formatarTamanho(arquivo.size)}: o limite é ${LIMITE_ANEXO_MB} MB.`
  }
  return null
}

/** Escolher (ou trocar) o arquivo: botão "Anexar imagem ou PDF". */
export function EscolherAnexo({
  arquivo,
  aoEscolher,
  rotulo = 'Anexar imagem ou PDF',
  desabilitado = false,
}: {
  arquivo: File | null
  aoEscolher: (arquivo: File | null) => void
  rotulo?: string
  desabilitado?: boolean
}) {
  const entrada = useRef<HTMLInputElement>(null)
  const id = useId()
  return (
    <div className="flex flex-wrap items-center gap-2">
      <input
        ref={entrada}
        id={id}
        type="file"
        accept={ACEITA_ANEXO}
        className="sr-only"
        disabled={desabilitado}
        onChange={(evento) => {
          aoEscolher(evento.target.files?.[0] ?? null)
          // Permite escolher o mesmo arquivo de novo depois de tirar.
          evento.target.value = ''
        }}
      />
      <label
        htmlFor={id}
        className={`inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-xl border-2 border-slate-200 bg-white px-4 text-sm font-bold text-slate-900 hover:border-slate-300 hover:bg-slate-50 ${
          desabilitado ? 'pointer-events-none opacity-60' : ''
        }`}
      >
        <Paperclip className="h-4 w-4" aria-hidden />
        {arquivo ? 'Trocar arquivo' : rotulo}
      </label>
      {arquivo && (
        <span className="inline-flex min-w-0 items-center gap-1.5 rounded-full bg-azul-50 px-3 py-1.5 text-xs font-semibold text-azul-900">
          <span className="max-w-[14rem] truncate">{arquivo.name}</span>
          <span className="font-normal text-slate-500">· {formatarTamanho(arquivo.size)}</span>
          <button
            type="button"
            onClick={() => aoEscolher(null)}
            className="ml-0.5 rounded-full p-0.5 text-slate-500 hover:bg-white hover:text-slate-800"
            aria-label={`Tirar o arquivo ${arquivo.name}`}
          >
            <X className="h-3.5 w-3.5" aria-hidden />
          </button>
        </span>
      )}
    </div>
  )
}

/** O anexo de uma ideia já enviada: miniatura da imagem ou link do PDF. */
export function VerAnexo({ anexo }: { anexo: AnexoDaIdeia }) {
  // O link vem relativo à API, que em desenvolvimento roda em outra porta.
  const url = urlArquivo(anexo.url) ?? anexo.url
  if (anexo.tipo === 'IMAGEM') {
    return (
      <a
        href={url}
        target="_blank"
        rel="noopener noreferrer"
        className="group inline-block"
        title="Abrir a imagem em outra aba"
      >
        <img
          src={url}
          alt={`Anexo: ${anexo.nome}`}
          className="max-h-48 max-w-full rounded-lg border border-slate-200 object-contain group-hover:border-azul-700"
          loading="lazy"
        />
        <span className="mt-1 block text-xs text-slate-500 group-hover:text-azul-900">
          {anexo.nome} · {formatarTamanho(anexo.tamanho)}
        </span>
      </a>
    )
  }
  return (
    <a
      href={url}
      className="inline-flex min-h-11 items-center gap-2 rounded-xl border-2 border-slate-200 bg-white px-4 text-sm font-semibold text-azul-900 hover:border-azul-700"
      download={anexo.nome}
    >
      <FileText className="h-4 w-4 text-red-600" aria-hidden />
      <span className="max-w-[16rem] truncate">{anexo.nome}</span>
      <span className="text-xs font-normal text-slate-500">PDF · {formatarTamanho(anexo.tamanho)}</span>
    </a>
  )
}
