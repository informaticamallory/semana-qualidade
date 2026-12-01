import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import {
  api,
  definirTokenAcesso,
  registrarExpiracaoDeSessao,
  renovarSessao,
} from './api'
import type { DadosCadastro, RespostaToken, Usuario } from './tipos'

interface ContextoAuth {
  usuario: Usuario | null
  carregando: boolean
  autenticado: boolean
  /** Superadmin: usuários, permissões, histórico e tudo da gestão. */
  ehAdmin: boolean
  /** Superadmin ou Gestor da Qualidade: administração das campanhas. */
  ehGestao: boolean
  /** Só o participante faz a jornada, pontua e aparece no ranking. */
  participa: boolean
  entrar: (matricula: string, senha: string) => Promise<Usuario>
  cadastrar: (dados: DadosCadastro) => Promise<Usuario>
  sair: () => Promise<void>
  atualizarUsuario: (usuario: Usuario) => void
}

const Contexto = createContext<ContextoAuth | null>(null)

export function ProvedorAuth({ children }: { children: ReactNode }) {
  const [usuario, setUsuario] = useState<Usuario | null>(null)
  const [carregando, setCarregando] = useState(true)

  const aplicarSessao = useCallback((dados: RespostaToken) => {
    definirTokenAcesso(dados.access_token)
    setUsuario(dados.usuario)
    return dados.usuario
  }, [])

  const limparSessao = useCallback(() => {
    definirTokenAcesso(null)
    setUsuario(null)
  }, [])

  // Na abertura da pagina tenta restaurar a sessao pelo cookie de refresh.
  // E o que mantem o usuario logado depois de um F5 (secao 26.27).
  useEffect(() => {
    let ativo = true

    // renovarSessao compartilha uma única requisição em voo. Chamar a rota
    // diretamente aqui faria o StrictMode enviar o mesmo refresh token duas
    // vezes, e a segunda vez o servidor leria como reuso de token roubado.
    renovarSessao()
      .then((sessao) => {
        if (!ativo) return
        if (sessao) {
          aplicarSessao(sessao)
        } else {
          limparSessao()
        }
      })
      .finally(() => {
        if (ativo) setCarregando(false)
      })

    return () => {
      ativo = false
    }
  }, [aplicarSessao, limparSessao])

  useEffect(() => {
    registrarExpiracaoDeSessao(limparSessao)
  }, [limparSessao])

  const entrar = useCallback(
    async (matricula: string, senha: string) => {
      const resposta = await api.post<RespostaToken>('/api/v1/auth/login', { matricula, senha })
      return aplicarSessao(resposta.data)
    },
    [aplicarSessao],
  )

  const cadastrar = useCallback(
    async (dados: DadosCadastro) => {
      const resposta = await api.post<RespostaToken>('/api/v1/auth/cadastrar', dados)
      return aplicarSessao(resposta.data)
    },
    [aplicarSessao],
  )

  const sair = useCallback(async () => {
    try {
      await api.post('/api/v1/auth/logout')
    } finally {
      limparSessao()
    }
  }, [limparSessao])

  const valor = useMemo<ContextoAuth>(
    () => ({
      usuario,
      carregando,
      autenticado: usuario !== null,
      ehAdmin: usuario?.perfil === 'ADMIN',
      ehGestao: usuario?.perfil === 'ADMIN' || usuario?.perfil === 'SGQ',
      participa: usuario?.perfil === 'COLABORADOR',
      entrar,
      cadastrar,
      sair,
      atualizarUsuario: setUsuario,
    }),
    [usuario, carregando, entrar, cadastrar, sair],
  )

  return <Contexto.Provider value={valor}>{children}</Contexto.Provider>
}

export function useAuth(): ContextoAuth {
  const contexto = useContext(Contexto)
  if (!contexto) {
    throw new Error('useAuth precisa estar dentro de <ProvedorAuth>.')
  }
  return contexto
}
