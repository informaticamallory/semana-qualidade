import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { useQueryClient } from '@tanstack/react-query'
import {
  api,
  definirModoColaborador,
  definirTokenAcesso,
  registrarExpiracaoDeSessao,
  renovarSessao,
} from './api'
import type { DadosCadastro, RespostaToken, Usuario } from './tipos'

const CHAVE_MODO = 'jornada:modo-colaborador'

function lerModoGuardado(): boolean {
  try {
    return window.sessionStorage.getItem(CHAVE_MODO) === '1'
  } catch {
    return false
  }
}

function guardarModo(ativo: boolean): void {
  try {
    if (ativo) window.sessionStorage.setItem(CHAVE_MODO, '1')
    else window.sessionStorage.removeItem(CHAVE_MODO)
  } catch {
    // Sem armazenamento (aba anônima, bloqueio): o modo dura só até o F5.
  }
}

interface ContextoAuth {
  usuario: Usuario | null
  carregando: boolean
  autenticado: boolean
  /** Superadmin: usuários, permissões, histórico e tudo da gestão. */
  ehAdmin: boolean
  /**
   * Superadmin ou Gestor da Qualidade, com a área de gestão à mostra. Fica
   * falso enquanto o gestor está no modo colaborador.
   */
  ehGestao: boolean
  /**
   * Vê as telas de quem joga: o participante e o gestor no modo colaborador.
   * Ranking e números da campanha contam só o participante (no servidor).
   */
  participa: boolean
  /** Só o Gestor da Qualidade (SGQ) tem o modo colaborador. */
  podeModoColaborador: boolean
  modoColaborador: boolean
  alternarModoColaborador: (ativo: boolean) => void
  entrar: (matricula: string, senha: string) => Promise<Usuario>
  cadastrar: (dados: DadosCadastro) => Promise<Usuario>
  sair: () => Promise<void>
  atualizarUsuario: (usuario: Usuario) => void
}

const Contexto = createContext<ContextoAuth | null>(null)

export function ProvedorAuth({ children }: { children: ReactNode }) {
  const clienteQuery = useQueryClient()
  const [usuario, setUsuario] = useState<Usuario | null>(null)
  const [carregando, setCarregando] = useState(true)
  // Guardado na aba (sessionStorage) para sobreviver ao F5. Só vale para o
  // perfil SGQ: para os outros o cabeçalho nem é enviado.
  const [modoGuardado, setModoGuardado] = useState(lerModoGuardado)
  const podeModoColaborador = usuario?.perfil === 'SGQ'
  const modoColaborador = podeModoColaborador && modoGuardado
  // Síncrono, antes das consultas desta renderização saírem.
  definirModoColaborador(modoColaborador)

  const alternarModoColaborador = useCallback(
    (ativo: boolean) => {
      guardarModo(ativo)
      definirModoColaborador(ativo)
      setModoGuardado(ativo)
      // Jornada, passaporte e ranking mudam de campanha: nada do modo
      // anterior pode aparecer do cache.
      clienteQuery.clear()
    },
    [clienteQuery],
  )

  const aplicarSessao = useCallback((dados: RespostaToken) => {
    definirTokenAcesso(dados.access_token)
    setUsuario(dados.usuario)
    return dados.usuario
  }, [])

  const limparSessao = useCallback(() => {
    definirTokenAcesso(null)
    setUsuario(null)
    guardarModo(false)
    setModoGuardado(false)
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
      ehGestao:
        (usuario?.perfil === 'ADMIN' || usuario?.perfil === 'SGQ') && !modoColaborador,
      participa: usuario?.perfil === 'COLABORADOR' || modoColaborador,
      podeModoColaborador,
      modoColaborador,
      alternarModoColaborador,
      entrar,
      cadastrar,
      sair,
      atualizarUsuario: setUsuario,
    }),
    [
      usuario,
      carregando,
      entrar,
      cadastrar,
      sair,
      podeModoColaborador,
      modoColaborador,
      alternarModoColaborador,
    ],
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
