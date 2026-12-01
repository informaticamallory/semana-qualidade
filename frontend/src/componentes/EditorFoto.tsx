import { Camera, Check, Crop, RotateCcw, Trash2, Upload, X } from 'lucide-react'
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
  type KeyboardEvent,
  type PointerEvent as ReactPointerEvent,
} from 'react'
import { Alerta, Botao } from '@/componentes/ui'

/** Lado do quadro de recorte na tela, em pixels CSS. */
const LADO_VIEWPORT = 288
/** Lado da imagem enviada ao servidor. O servidor reprocessa assim mesmo. */
const LADO_SAIDA = 400
const ZOOM_MAXIMO = 4

type Etapa = 'escolha' | 'camera' | 'recorte'

interface EditorFotoProps {
  temFoto: boolean
  aoSalvar: (arquivo: Blob) => Promise<void>
  aoRemover: () => Promise<void>
  aoFechar: () => void
}

/**
 * Editor da foto de perfil: envio de arquivo, captura pela câmera, recorte e
 * ajuste de enquadramento (seção 5.1).
 *
 * O recorte feito aqui é conveniência para o colaborador enxergar o resultado;
 * o servidor reprocessa a imagem de qualquer forma.
 */
export function EditorFoto({ temFoto, aoSalvar, aoRemover, aoFechar }: EditorFotoProps) {
  const [etapa, setEtapa] = useState<Etapa>('escolha')
  const [imagem, setImagem] = useState<HTMLImageElement | null>(null)
  const [escala, setEscala] = useState(1)
  const [escalaMinima, setEscalaMinima] = useState(1)
  const [deslocamento, setDeslocamento] = useState({ x: 0, y: 0 })
  const [erro, setErro] = useState<string | null>(null)
  const [salvando, setSalvando] = useState(false)

  const canvasRef = useRef<HTMLCanvasElement>(null)
  const videoRef = useRef<HTMLVideoElement>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const arrastoRef = useRef<{ x: number; y: number } | null>(null)

  // ------------------------------------------------------------------
  // Câmera
  // ------------------------------------------------------------------
  const encerrarCamera = useCallback(() => {
    streamRef.current?.getTracks().forEach((faixa) => faixa.stop())
    streamRef.current = null
  }, [])

  useEffect(() => encerrarCamera, [encerrarCamera])

  async function abrirCamera() {
    setErro(null)

    if (!navigator.mediaDevices?.getUserMedia) {
      setErro(
        'Este navegador não permite usar a câmera. Envie um arquivo do seu dispositivo.',
      )
      return
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'user', width: { ideal: 1280 }, height: { ideal: 1280 } },
        audio: false,
      })
      streamRef.current = stream
      setEtapa('camera')
      // O elemento <video> só existe depois da troca de etapa.
      requestAnimationFrame(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream
          void videoRef.current.play()
        }
      })
    } catch (falha) {
      const nome = (falha as DOMException)?.name
      if (nome === 'NotAllowedError' || nome === 'SecurityError') {
        setErro(
          'Permissão de câmera negada. Libere o acesso nas configurações do navegador ou envie um arquivo.',
        )
      } else if (nome === 'NotFoundError' || nome === 'OverconstrainedError') {
        setErro('Nenhuma câmera foi encontrada neste dispositivo. Envie um arquivo.')
      } else {
        setErro('Não foi possível abrir a câmera. Envie um arquivo do seu dispositivo.')
      }
    }
  }

  function capturar() {
    const video = videoRef.current
    if (!video || !video.videoWidth) return

    const tela = document.createElement('canvas')
    tela.width = video.videoWidth
    tela.height = video.videoHeight
    const contexto = tela.getContext('2d')
    if (!contexto) return
    contexto.drawImage(video, 0, 0)

    encerrarCamera()
    carregarImagem(tela.toDataURL('image/png'))
  }

  // ------------------------------------------------------------------
  // Carregamento e recorte
  // ------------------------------------------------------------------
  const carregarImagem = useCallback((origem: string, aoLiberar?: () => void) => {
    const elemento = new Image()
    elemento.onload = () => {
      const minima = Math.max(
        LADO_VIEWPORT / elemento.naturalWidth,
        LADO_VIEWPORT / elemento.naturalHeight,
      )
      setImagem(elemento)
      setEscalaMinima(minima)
      setEscala(minima)
      setDeslocamento({ x: 0, y: 0 })
      setEtapa('recorte')
      aoLiberar?.()
    }
    elemento.onerror = () => {
      setErro('Não foi possível abrir esta imagem. Tente outro arquivo.')
      aoLiberar?.()
    }
    elemento.src = origem
  }, [])

  function aoEscolherArquivo(evento: ChangeEvent<HTMLInputElement>) {
    const arquivo = evento.target.files?.[0]
    evento.target.value = '' // permite reescolher o mesmo arquivo
    if (!arquivo) return

    setErro(null)
    if (!/^image\/(jpeg|png|webp)$/.test(arquivo.type)) {
      setErro('Formato não aceito. Use JPG, PNG ou WebP.')
      return
    }
    if (arquivo.size > 8 * 1024 * 1024) {
      setErro('O arquivo excede 8 MB. Escolha uma imagem menor.')
      return
    }

    const url = URL.createObjectURL(arquivo)
    carregarImagem(url, () => URL.revokeObjectURL(url))
  }

  /** Impede que as bordas da imagem entrem no quadro de recorte. */
  const limitar = useCallback(
    (proposto: { x: number; y: number }, escalaAtual: number) => {
      if (!imagem) return { x: 0, y: 0 }
      const largura = imagem.naturalWidth * escalaAtual
      const altura = imagem.naturalHeight * escalaAtual
      const folgaX = Math.max(0, (largura - LADO_VIEWPORT) / 2)
      const folgaY = Math.max(0, (altura - LADO_VIEWPORT) / 2)
      return {
        x: Math.min(folgaX, Math.max(-folgaX, proposto.x)),
        y: Math.min(folgaY, Math.max(-folgaY, proposto.y)),
      }
    },
    [imagem],
  )

  const desenhar = useCallback(
    (destino: HTMLCanvasElement, lado: number) => {
      if (!imagem) return
      const contexto = destino.getContext('2d')
      if (!contexto) return

      const proporcao = lado / LADO_VIEWPORT
      const largura = imagem.naturalWidth * escala * proporcao
      const altura = imagem.naturalHeight * escala * proporcao

      contexto.clearRect(0, 0, lado, lado)
      contexto.fillStyle = '#ffffff'
      contexto.fillRect(0, 0, lado, lado)
      contexto.drawImage(
        imagem,
        lado / 2 + deslocamento.x * proporcao - largura / 2,
        lado / 2 + deslocamento.y * proporcao - altura / 2,
        largura,
        altura,
      )
    },
    [imagem, escala, deslocamento],
  )

  useEffect(() => {
    const tela = canvasRef.current
    if (!tela || etapa !== 'recorte') return

    const densidade = Math.min(window.devicePixelRatio || 1, 2)
    tela.width = LADO_VIEWPORT * densidade
    tela.height = LADO_VIEWPORT * densidade
    desenhar(tela, LADO_VIEWPORT * densidade)
  }, [desenhar, etapa])

  function iniciarArrasto(evento: ReactPointerEvent<HTMLCanvasElement>) {
    evento.currentTarget.setPointerCapture(evento.pointerId)
    arrastoRef.current = {
      x: evento.clientX - deslocamento.x,
      y: evento.clientY - deslocamento.y,
    }
  }

  function arrastar(evento: ReactPointerEvent<HTMLCanvasElement>) {
    const inicio = arrastoRef.current
    if (!inicio) return
    setDeslocamento(
      limitar({ x: evento.clientX - inicio.x, y: evento.clientY - inicio.y }, escala),
    )
  }

  function encerrarArrasto(evento: ReactPointerEvent<HTMLCanvasElement>) {
    evento.currentTarget.releasePointerCapture(evento.pointerId)
    arrastoRef.current = null
  }

  /** Enquadramento também pelo teclado (seção 23.1). */
  function aoTeclar(evento: KeyboardEvent<HTMLCanvasElement>) {
    const passo = evento.shiftKey ? 20 : 6
    const movimentos: Record<string, { x: number; y: number }> = {
      ArrowLeft: { x: passo, y: 0 },
      ArrowRight: { x: -passo, y: 0 },
      ArrowUp: { x: 0, y: passo },
      ArrowDown: { x: 0, y: -passo },
    }
    const movimento = movimentos[evento.key]
    if (!movimento) return
    evento.preventDefault()
    setDeslocamento((atual) =>
      limitar({ x: atual.x + movimento.x, y: atual.y + movimento.y }, escala),
    )
  }

  function ajustarZoom(novaEscala: number) {
    setEscala(novaEscala)
    setDeslocamento((atual) => limitar(atual, novaEscala))
  }

  function centralizar() {
    setEscala(escalaMinima)
    setDeslocamento({ x: 0, y: 0 })
  }

  async function salvar() {
    if (!imagem) return
    setSalvando(true)
    setErro(null)
    try {
      const tela = document.createElement('canvas')
      tela.width = LADO_SAIDA
      tela.height = LADO_SAIDA
      desenhar(tela, LADO_SAIDA)

      const blob = await new Promise<Blob | null>((resolver) =>
        tela.toBlob(resolver, 'image/webp', 0.9),
      )
      if (!blob) {
        setErro('Não foi possível preparar a imagem. Tente novamente.')
        return
      }
      await aoSalvar(blob)
      aoFechar()
    } catch (falha) {
      setErro(falha instanceof Error ? falha.message : 'Não foi possível salvar a foto.')
    } finally {
      setSalvando(false)
    }
  }

  async function remover() {
    setSalvando(true)
    setErro(null)
    try {
      await aoRemover()
      aoFechar()
    } catch (falha) {
      setErro(falha instanceof Error ? falha.message : 'Não foi possível remover a foto.')
    } finally {
      setSalvando(false)
    }
  }

  function voltarParaEscolha() {
    encerrarCamera()
    setImagem(null)
    setEtapa('escolha')
  }

  // ------------------------------------------------------------------
  // Interface
  // ------------------------------------------------------------------
  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-slate-900/50 p-0 sm:items-center sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="titulo-editor-foto"
    >
      <div className="max-h-dvh w-full max-w-md overflow-y-auto rounded-t-xl2 bg-white p-6 shadow-xl sm:rounded-xl2">
        <div className="mb-4 flex items-start justify-between gap-4">
          <h2 id="titulo-editor-foto" className="text-lg font-bold text-azul-900">
            {etapa === 'camera' ? 'Tirar foto' : etapa === 'recorte' ? 'Ajustar foto' : 'Foto de perfil'}
          </h2>
          <button
            type="button"
            onClick={() => {
              encerrarCamera()
              aoFechar()
            }}
            aria-label="Fechar"
            className="rounded-lg p-1.5 text-slate-500 transition-colors hover:bg-slate-100"
          >
            <X className="h-5 w-5" aria-hidden />
          </button>
        </div>

        {erro && (
          <div className="mb-4">
            <Alerta tipo="erro">{erro}</Alerta>
          </div>
        )}

        {etapa === 'escolha' && (
          <div className="space-y-3">
            <p className="text-sm text-slate-600">
              A foto é opcional. Sem ela, suas iniciais continuam sendo exibidas.
            </p>

            <label className="block">
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                onChange={aoEscolherArquivo}
                className="sr-only"
              />
              <span className="flex min-h-11 w-full cursor-pointer items-center justify-center gap-2 rounded-xl bg-azul-900 px-5 text-sm font-semibold text-white transition-colors hover:bg-azul-800">
                <Upload className="h-4 w-4" aria-hidden />
                Enviar do dispositivo
              </span>
            </label>

            <Botao
              variante="contorno"
              larguraTotal
              onClick={abrirCamera}
              iconeEsquerda={<Camera className="h-4 w-4" aria-hidden />}
            >
              Tirar foto com a câmera
            </Botao>

            {temFoto && (
              <Botao
                variante="sutil"
                larguraTotal
                carregando={salvando}
                onClick={remover}
                className="text-red-600 hover:bg-red-50"
                iconeEsquerda={<Trash2 className="h-4 w-4" aria-hidden />}
              >
                Remover foto atual
              </Botao>
            )}
          </div>
        )}

        {etapa === 'camera' && (
          <div className="space-y-4">
            <div className="overflow-hidden rounded-xl bg-slate-900">
              {/* O espelhamento deixa a captura parecida com um espelho. */}
              <video
                ref={videoRef}
                playsInline
                muted
                className="aspect-square w-full -scale-x-100 object-cover"
              />
            </div>
            <div className="flex gap-3">
              <Botao
                variante="secundario"
                larguraTotal
                onClick={capturar}
                iconeEsquerda={<Camera className="h-4 w-4" aria-hidden />}
              >
                Capturar
              </Botao>
              <Botao variante="sutil" onClick={voltarParaEscolha}>
                Cancelar
              </Botao>
            </div>
          </div>
        )}

        {etapa === 'recorte' && (
          <div className="space-y-4">
            <p className="text-sm text-slate-600">
              Arraste para enquadrar. Com o quadro em foco, use as setas do teclado.
            </p>

            <div className="flex justify-center">
              <canvas
                ref={canvasRef}
                tabIndex={0}
                role="application"
                aria-label="Quadro de recorte. Use as setas para mover a imagem."
                onPointerDown={iniciarArrasto}
                onPointerMove={arrastar}
                onPointerUp={encerrarArrasto}
                onPointerCancel={encerrarArrasto}
                onKeyDown={aoTeclar}
                style={{ width: LADO_VIEWPORT, height: LADO_VIEWPORT }}
                className="cursor-move touch-none rounded-full border-4 border-azul-100 bg-white"
              />
            </div>

            <div>
              <label htmlFor="zoom-foto" className="rotulo">
                Aproximação
              </label>
              <input
                id="zoom-foto"
                type="range"
                min={escalaMinima}
                max={escalaMinima * ZOOM_MAXIMO}
                step={escalaMinima / 50}
                value={escala}
                onChange={(e) => ajustarZoom(Number(e.target.value))}
                className="w-full accent-laranja-500"
              />
            </div>

            <div className="flex flex-wrap gap-3">
              <Botao
                variante="secundario"
                carregando={salvando}
                onClick={salvar}
                className="flex-1"
                iconeEsquerda={<Check className="h-4 w-4" aria-hidden />}
              >
                Salvar foto
              </Botao>
              <Botao
                variante="sutil"
                onClick={centralizar}
                iconeEsquerda={<Crop className="h-4 w-4" aria-hidden />}
              >
                Centralizar
              </Botao>
              <Botao
                variante="sutil"
                onClick={voltarParaEscolha}
                iconeEsquerda={<RotateCcw className="h-4 w-4" aria-hidden />}
              >
                Trocar
              </Botao>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
