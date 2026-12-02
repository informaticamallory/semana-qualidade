import axios, {
  AxiosError,
  type AxiosInstance,
  type InternalAxiosRequestConfig,
} from 'axios'
import type { ProblemaValidacao, RespostaToken } from './tipos'

export const URL_BASE = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

/**
 * Converte um caminho relativo devolvido pela API em URL absoluta.
 * As fotos chegam como `/api/v1/arquivos/...` com assinatura na query string.
 */
export function urlArquivo(caminho: string | null | undefined): string | null {
  if (!caminho) return null
  return caminho.startsWith('http') ? caminho : `${URL_BASE}${caminho}`
}

/**
 * O token de acesso vive apenas em memoria. O refresh token fica em cookie
 * httpOnly, inacessivel ao JavaScript: um XSS nao consegue roubar a sessao.
 */
let tokenAcesso: string | null = null
let aoExpirarSessao: (() => void) | null = null

export function definirTokenAcesso(token: string | null): void {
  tokenAcesso = token
}

export function obterTokenAcesso(): string | null {
  return tokenAcesso
}

export function registrarExpiracaoDeSessao(callback: () => void): void {
  aoExpirarSessao = callback
}

/**
 * Modo colaborador do Gestor da Qualidade: com ele ligado, as rotas da
 * jornada devolvem a campanha real em vez da de teste. O servidor só aceita
 * o cabeçalho para o perfil SGQ e continua deixando o gestor fora dos números.
 */
let modoColaborador = false

export function definirModoColaborador(ativo: boolean): void {
  modoColaborador = ativo
}

export const api: AxiosInstance = axios.create({
  baseURL: URL_BASE,
  withCredentials: true,
  headers: { 'Content-Type': 'application/json' },
})

api.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  if (tokenAcesso) {
    config.headers.Authorization = `Bearer ${tokenAcesso}`
  }
  if (modoColaborador) {
    config.headers['X-Modo-Jornada'] = 'colaborador'
  }
  return config
})

interface ConfigComRetry extends InternalAxiosRequestConfig {
  _jaTentouRenovar?: boolean
}

/**
 * Renovação compartilhada.
 *
 * O refresh token é rotativo: reapresentar um token já consumido faz o servidor
 * revogar todas as sessões, por suspeita de roubo. Duas chamadas concorrentes
 * — o StrictMode dispara os efeitos duas vezes em desenvolvimento, e um 401
 * pode coincidir com a restauração da sessão — mandariam o mesmo token duas
 * vezes. Por isso existe **uma única** requisição em voo, compartilhada por
 * todos os chamadores.
 */
let renovacaoEmAndamento: Promise<RespostaToken | null> | null = null

export async function renovarSessao(): Promise<RespostaToken | null> {
  if (!renovacaoEmAndamento) {
    renovacaoEmAndamento = axios
      .post<RespostaToken>(`${URL_BASE}/api/v1/auth/refresh`, {}, { withCredentials: true })
      .then((resposta) => {
        definirTokenAcesso(resposta.data.access_token)
        return resposta.data
      })
      .catch(() => {
        definirTokenAcesso(null)
        return null
      })
      .finally(() => {
        renovacaoEmAndamento = null
      })
  }
  return renovacaoEmAndamento
}

api.interceptors.response.use(
  (resposta) => resposta,
  async (erro: AxiosError) => {
    const config = erro.config as ConfigComRetry | undefined
    const ehRotaDeAuth = config?.url?.includes('/auth/refresh') || config?.url?.includes('/auth/login')

    if (erro.response?.status === 401 && config && !config._jaTentouRenovar && !ehRotaDeAuth) {
      config._jaTentouRenovar = true
      const sessao = await renovarSessao()
      if (sessao) {
        config.headers.Authorization = `Bearer ${sessao.access_token}`
        return api.request(config)
      }
      aoExpirarSessao?.()
    }

    return Promise.reject(erro)
  },
)

/**
 * Baixa um arquivo protegido.
 *
 * Não dá para apontar um `<a href>` direto para a API: o token de acesso vive
 * só em memória e não viaja na URL. A planilha vem pelo axios, com o cabeçalho
 * de autorização de sempre, e só então vira um link temporário no navegador.
 */
export async function baixarArquivo(
  caminho: string,
  nomeSugerido: string,
  params?: Record<string, unknown>,
): Promise<void> {
  const resposta = await api.get<Blob>(caminho, { params, responseType: 'blob' })

  const url = URL.createObjectURL(resposta.data)
  const link = document.createElement('a')
  link.href = url
  link.download = nomeArquivoDaResposta(resposta.headers) ?? nomeSugerido
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

function nomeArquivoDaResposta(cabecalhos: unknown): string | null {
  const bruto = (cabecalhos as Record<string, string> | undefined)?.[
    'content-disposition'
  ]
  if (!bruto) return null

  const utf8 = /filename\*=UTF-8''([^;]+)/i.exec(bruto)
  if (utf8) return decodeURIComponent(utf8[1])

  const simples = /filename="?([^";]+)"?/i.exec(bruto)
  return simples ? decodeURIComponent(simples[1]) : null
}

interface CorpoErro {
  detail?: string
  problemas?: ProblemaValidacao[]
}

/** Extrai uma mensagem legivel em portugues de qualquer erro da API. */
export function mensagemDeErro(
  erro: unknown,
  padrao = 'Não foi possível completar a operação.',
): string {
  if (!axios.isAxiosError(erro)) {
    return padrao
  }

  const corpo = erro.response?.data as CorpoErro | undefined

  if (corpo?.problemas?.length) {
    return corpo.problemas.map((problema) => problema.mensagem).join(' ')
  }
  if (typeof corpo?.detail === 'string') {
    return corpo.detail
  }
  if (erro.code === 'ERR_NETWORK') {
    return 'Não foi possível falar com o servidor. Verifique sua conexão.'
  }
  return padrao
}
