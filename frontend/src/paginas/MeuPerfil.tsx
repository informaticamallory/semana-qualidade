import { useMutation } from '@tanstack/react-query'
import { Camera, EyeOff, KeyRound, Save } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { Avatar } from '@/componentes/Avatar'
import { EditorFoto } from '@/componentes/EditorFoto'
import { Alerta, Botao, Campo, Cartao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { formatarDataHora } from '@/lib/formato'
import type { Usuario } from '@/lib/tipos'

export default function MeuPerfil() {
  const { usuario, atualizarUsuario, sair } = useAuth()
  const navegar = useNavigate()

  const [editorAberto, setEditorAberto] = useState(false)
  const [nome, setNome] = useState(usuario?.nome_completo ?? '')
  const [aviso, setAviso] = useState<string | null>(null)
  const [erro, setErro] = useState<string | null>(null)

  const [senhaAtual, setSenhaAtual] = useState('')
  const [senhaNova, setSenhaNova] = useState('')
  const [confirmacao, setConfirmacao] = useState('')
  const [erroSenha, setErroSenha] = useState<string | null>(null)

  if (!usuario) return null

  async function recarregarPerfil() {
    const resposta = await api.get<Usuario>('/api/v1/perfil')
    atualizarUsuario(resposta.data)
    return resposta.data
  }

  const salvarDados = useMutation({
    mutationFn: async (dados: Partial<Usuario>) => {
      const resposta = await api.patch<Usuario>('/api/v1/perfil', dados)
      return resposta.data
    },
    onSuccess: (atualizado) => {
      atualizarUsuario(atualizado)
      setErro(null)
      setAviso('Perfil atualizado.')
    },
    onError: (falha) => {
      setAviso(null)
      setErro(mensagemDeErro(falha))
    },
  })

  async function enviarFoto(blob: Blob) {
    const formulario = new FormData()
    formulario.append('arquivo', blob, 'foto.webp')
    await api.put('/api/v1/perfil/foto', formulario, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    await recarregarPerfil()
    setErro(null)
    setAviso('Foto atualizada.')
  }

  async function removerFoto() {
    await api.delete('/api/v1/perfil/foto')
    await recarregarPerfil()
    setErro(null)
    setAviso('Foto removida.')
  }

  const trocarSenha = useMutation({
    mutationFn: async () => {
      await api.post('/api/v1/auth/alterar-senha', {
        senha_atual: senhaAtual,
        senha_nova: senhaNova,
        confirmacao_senha: confirmacao,
      })
    },
    onSuccess: async () => {
      setErroSenha(null)
      // O servidor revoga as sessões na troca de senha: é preciso entrar de novo.
      await sair()
      navegar('/login', {
        replace: true,
        state: { de: '/perfil' },
      })
    },
    onError: (falha) => setErroSenha(mensagemDeErro(falha)),
  })

  function aoSalvarNome(evento: FormEvent) {
    evento.preventDefault()
    salvarDados.mutate({ nome_completo: nome })
  }

  function aoTrocarSenha(evento: FormEvent) {
    evento.preventDefault()
    trocarSenha.mutate()
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-azul-900">Meu Perfil</h1>

      {aviso && <Alerta tipo="sucesso">{aviso}</Alerta>}
      {erro && <Alerta tipo="erro">{erro}</Alerta>}

      {/* ---------------------------------------------------------------- */}
      <Cartao>
        <div className="flex flex-col items-center gap-5 sm:flex-row sm:items-start">
          <div className="flex flex-col items-center gap-3">
            <Avatar nome={usuario.nome_completo} fotoUrl={usuario.foto_url} tamanho="g" />
            <Botao
              variante="contorno"
              onClick={() => setEditorAberto(true)}
              iconeEsquerda={<Camera className="h-4 w-4" aria-hidden />}
            >
              {usuario.foto_url ? 'Alterar foto' : 'Adicionar foto'}
            </Botao>
          </div>

          <dl className="w-full divide-y divide-slate-200 text-sm">
            {[
              ['Matrícula', usuario.matricula],
              ['Setor', usuario.setor?.nome ?? 'Não informado'],
              ['Turno', usuario.turno?.nome ?? 'Não informado'],
              ['Último acesso', formatarDataHora(usuario.ultimo_acesso_em)],
            ].map(([rotulo, valor]) => (
              <div key={rotulo} className="flex justify-between gap-4 py-2.5">
                <dt className="text-slate-500">{rotulo}</dt>
                <dd className="text-right font-semibold text-slate-800">{valor}</dd>
              </div>
            ))}
          </dl>
        </div>

        <p className="mt-4 text-xs text-slate-500">
          Matrícula, setor e turno são mantidos pela gestão da qualidade. Se algo estiver
          incorreto, procure o gestor da sua área.
        </p>
      </Cartao>

      {/* ---------------------------------------------------------------- */}
      <Cartao>
        <h2 className="text-lg font-bold text-azul-900">Dados pessoais</h2>

        <form onSubmit={aoSalvarNome} className="mt-4 space-y-4" noValidate>
          <Campo
            rotulo="Nome completo"
            value={nome}
            onChange={(e) => setNome(e.target.value)}
            required
          />
          <Botao
            type="submit"
            carregando={salvarDados.isPending}
            disabled={nome.trim() === usuario.nome_completo}
            iconeEsquerda={<Save className="h-4 w-4" aria-hidden />}
          >
            Salvar alterações
          </Botao>
        </form>
      </Cartao>

      {/* ---------------------------------------------------------------- */}
      <Cartao>
        <h2 className="text-lg font-bold text-azul-900">Privacidade</h2>

        <label className="mt-4 flex cursor-pointer items-start gap-3">
          <input
            type="checkbox"
            checked={usuario.ocultar_foto_ranking}
            onChange={(e) => salvarDados.mutate({ ocultar_foto_ranking: e.target.checked })}
            className="mt-1 h-5 w-5 shrink-0 rounded border-slate-300 accent-azul-900"
          />
          <span className="text-sm">
            <span className="flex items-center gap-2 font-semibold text-slate-800">
              <EyeOff className="h-4 w-4" aria-hidden />
              Ocultar minha foto no ranking público
            </span>
            <span className="mt-0.5 block text-slate-600">
              Sua foto continua no seu perfil, mas o ranking e o telão passam a mostrar o
              avatar padrão.
            </span>
          </span>
        </label>
      </Cartao>

      {/* ---------------------------------------------------------------- */}
      <Cartao>
        <h2 className="text-lg font-bold text-azul-900">Alterar senha</h2>
        <p className="mt-1 text-sm text-slate-600">
          Por segurança, você precisará entrar novamente depois de trocar a senha.
        </p>

        <form onSubmit={aoTrocarSenha} className="mt-4 space-y-4" noValidate>
          {erroSenha && <Alerta tipo="erro">{erroSenha}</Alerta>}

          <Campo
            rotulo="Senha atual"
            type="password"
            value={senhaAtual}
            onChange={(e) => setSenhaAtual(e.target.value)}
            autoComplete="current-password"
            required
          />
          <Campo
            rotulo="Nova senha"
            type="password"
            value={senhaNova}
            onChange={(e) => setSenhaNova(e.target.value)}
            autoComplete="new-password"
            auxiliar="Mínimo de 8 caracteres, com pelo menos uma letra e um número."
            required
          />
          <Campo
            rotulo="Confirme a nova senha"
            type="password"
            value={confirmacao}
            onChange={(e) => setConfirmacao(e.target.value)}
            autoComplete="new-password"
            required
            erro={
              confirmacao && confirmacao !== senhaNova
                ? 'A confirmação não confere com a nova senha.'
                : undefined
            }
          />
          <Botao
            type="submit"
            variante="secundario"
            carregando={trocarSenha.isPending}
            iconeEsquerda={<KeyRound className="h-4 w-4" aria-hidden />}
          >
            Alterar senha
          </Botao>
        </form>
      </Cartao>

      {editorAberto && (
        <EditorFoto
          temFoto={Boolean(usuario.foto_url)}
          aoSalvar={enviarFoto}
          aoRemover={removerFoto}
          aoFechar={() => setEditorAberto(false)}
        />
      )}
    </div>
  )
}
