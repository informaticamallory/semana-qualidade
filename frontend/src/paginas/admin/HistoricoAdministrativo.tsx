import { useQuery } from '@tanstack/react-query'
import { Search } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Alerta, Botao, Campo, Carregando, Cartao, Selecao } from '@/componentes/ui'
import { api, mensagemDeErro } from '@/lib/api'
import { formatarDataHora } from '@/lib/formato'
import type { Pagina, RegistroAuditoria } from '@/lib/tipos'

const TAMANHO_PAGINA = 50

/** Nomes legíveis das ações mais comuns; as demais aparecem pelo código. */
const ROTULO_ACAO: Record<string, string> = {
  // Campanhas e calendário
  CAMPANHA_CRIADA: 'Campanha criada',
  CAMPANHA_ATUALIZADA: 'Campanha alterada',
  CAMPANHA_PUBLICADA: 'Campanha publicada',
  CAMPANHA_ENCERRADA: 'Campanha encerrada',
  CAMPANHA_REABERTA: 'Campanha devolvida ao rascunho',
  CAMPANHA_ARQUIVADA: 'Campanha arquivada',
  CAMPANHA_EXCLUIDA: 'Campanha excluída',
  ESTACAO_CRIADA: 'Estação criada',
  ESTACAO_ATUALIZADA: 'Estação alterada',
  ESTACOES_PADRAO_CRIADAS: 'Seis estações padrão criadas',
  CALENDARIO_DEFINIDO: 'Liberação / encerramento programados',
  DESAFIO_LIBERADO_MANUALMENTE: 'Desafio liberado manualmente',
  DESAFIO_BLOQUEADO_MANUALMENTE: 'Desafio bloqueado manualmente',
  GESTOR_VINCULADO: 'Gestor vinculado à campanha',
  GESTOR_DESVINCULADO: 'Gestor desvinculado da campanha',
  INSCRICOES_SINCRONIZADAS: 'Novos participantes inscritos',
  JOGO_SDQ26_ATUALIZADO: 'Jogo da estação atualizado pelo pacote',
  // Perguntas
  QUESTAO_CRIADA: 'Pergunta criada',
  QUESTAO_ATUALIZADA: 'Pergunta alterada',
  QUESTAO_PUBLICADA: 'Pergunta publicada',
  QUESTAO_ARQUIVADA: 'Pergunta arquivada',
  QUESTAO_EXCLUIDA: 'Pergunta excluída',
  QUESTAO_DUPLICADA: 'Pergunta duplicada',
  QUESTAO_VERSIONADA: 'Nova versão de pergunta',
  QUESTAO_IMAGEM_ATUALIZADA: 'Imagem de pergunta trocada',
  QUESTAO_IMAGEM_REMOVIDA: 'Imagem de pergunta removida',
  QUESTAO_NOVA_VERSAO_IMAGEM: 'Nova versão para trocar a imagem',
  QUESTOES_REORDENADAS: 'Perguntas reordenadas',
  // Respostas, sugestões e pontos
  RESPOSTA_ENVIADA: 'Resposta enviada',
  RESPOSTA_AVALIADA: 'Resposta avaliada',
  RESPOSTA_REAVALIADA: 'Resposta reavaliada',
  SUGESTAO_ENVIADA: 'Ideia enviada',
  SUGESTAO_AVALIADA: 'Ideia avaliada',
  SUGESTAO_REAVALIADA: 'Ideia reavaliada',
  SUGESTAO_STATUS_ALTERADO: 'Situação de ideia alterada',
  SUGESTAO_DESTAQUE_REMOVIDO: 'Destaque de ideia removido',
  SUGESTAO_EXCLUIDA: 'Ideia excluída',
  SUGESTAO_ANEXO: 'Anexo de ideia enviado',
  TRIPULACAO_PONTUACAO: 'Pontuação de tripulação preenchida',
  TRIPULACAO_PARAMETROS: 'Prazos e pesos das tripulações',
  PONTOS_AJUSTADOS: 'Pontos ajustados',
  ESTACAO_RECOMECADA: 'Estação recomeçada para um participante',
  RANKING_FOTOGRAFADO: 'Posições do ranking registradas',
  RANKING_HOMOLOGADO: 'Ranking homologado',
  RANKING_REABERTO: 'Homologação revertida',
  // Contas e permissões
  USUARIO_PROMOVIDO: 'Usuário promovido',
  USUARIO_REBAIXADO: 'Usuário rebaixado',
  AVALIADOR_IDEIAS_LIGADO: 'Virou avaliador de ideias',
  AVALIADOR_IDEIAS_DESLIGADO: 'Deixou de ser avaliador de ideias',
  USUARIO_BLOQUEADO: 'Acesso bloqueado',
  USUARIO_DESBLOQUEADO: 'Acesso desbloqueado',
  USUARIO_ATUALIZADO: 'Dados do usuário alterados',
  ACESSO_RECUPERADO: 'Acesso recuperado',
  CODIGO_ATIVACAO_GERADO: 'Código de primeiro acesso gerado',
  ATIVACAO_CONCLUIDA: 'Primeiro acesso concluído',
  CADASTRO_PROPRIO: 'Cadastro próprio',
  CADASTRO_ASSUMIDO: 'Cadastro existente assumido',
  ADMIN_CRIADO: 'Superadmin criado pelo servidor',
  SENHA_ALTERADA: 'Senha alterada',
  PERFIL_ATUALIZADO: 'Dados pessoais alterados',
  FOTO_ATUALIZADA: 'Foto atualizada',
  FOTO_REMOVIDA: 'Foto removida',
  COLABORADORES_IMPORTADOS: 'Colaboradores importados (planilha)',
  BASE_RH_EDITADO: 'Pessoa corrigida na base do RH',
  // Organização
  SETOR_CRIADO: 'Setor criado',
  SETOR_ATUALIZADO: 'Setor alterado',
  TURNO_CRIADO: 'Turno criado',
  TURNO_ATUALIZADO: 'Turno alterado',
}

function rotuloAcao(codigo: string): string {
  if (ROTULO_ACAO[codigo]) return ROTULO_ACAO[codigo]
  const texto = codigo.replaceAll('_', ' ').toLowerCase()
  return texto.charAt(0).toUpperCase() + texto.slice(1)
}

/** Histórico administrativo — só leitura, exclusivo do Superadmin. */
export default function HistoricoAdministrativo() {
  const [filtros, setFiltros] = useState({ acao: '', responsavel: '', desde: '', ate: '' })
  const [aplicados, setAplicados] = useState(filtros)
  const [pagina, setPagina] = useState(1)

  const acoes = useQuery({
    queryKey: ['auditoria-acoes'],
    queryFn: async () => (await api.get<string[]>('/api/v1/auditoria/acoes')).data,
  })

  const registros = useQuery({
    queryKey: ['auditoria', aplicados, pagina],
    queryFn: async () =>
      (
        await api.get<Pagina<RegistroAuditoria>>('/api/v1/auditoria', {
          params: {
            acao: aplicados.acao || undefined,
            responsavel: aplicados.responsavel || undefined,
            desde: aplicados.desde || undefined,
            ate: aplicados.ate || undefined,
            pagina,
            tamanho: TAMANHO_PAGINA,
          },
        })
      ).data,
  })

  function aoFiltrar(evento: FormEvent) {
    evento.preventDefault()
    setPagina(1)
    setAplicados(filtros)
  }

  const totalPaginas = registros.data
    ? Math.max(1, Math.ceil(registros.data.total / TAMANHO_PAGINA))
    : 1

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-azul-900">Histórico Administrativo</h1>
        <p className="mt-1 text-sm text-slate-600">
          Quem fez o quê, e quando: campanhas, perguntas, calendário, avaliações e contas. O
          histórico é gravado junto com cada operação e não pode ser alterado.
        </p>
      </div>

      <Cartao>
        <form onSubmit={aoFiltrar} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-[1.2fr_1fr_auto_auto_auto] lg:items-end">
          <Selecao
            rotulo="Ação"
            value={filtros.acao}
            onChange={(evento) => setFiltros({ ...filtros, acao: evento.target.value })}
          >
            <option value="">Todas</option>
            {acoes.data?.map((codigo) => (
              <option key={codigo} value={codigo}>
                {rotuloAcao(codigo)}
              </option>
            ))}
          </Selecao>
          <Campo
            rotulo="Responsável"
            value={filtros.responsavel}
            onChange={(evento) => setFiltros({ ...filtros, responsavel: evento.target.value })}
            placeholder="Nome ou matrícula"
          />
          <Campo
            rotulo="De"
            type="date"
            value={filtros.desde}
            onChange={(evento) => setFiltros({ ...filtros, desde: evento.target.value })}
          />
          <Campo
            rotulo="Até"
            type="date"
            value={filtros.ate}
            onChange={(evento) => setFiltros({ ...filtros, ate: evento.target.value })}
          />
          <Botao type="submit" iconeEsquerda={<Search className="h-4 w-4" aria-hidden />}>
            Filtrar
          </Botao>
        </form>
      </Cartao>

      {registros.isPending ? (
        <Carregando texto="Carregando o histórico…" />
      ) : registros.isError ? (
        <Alerta tipo="erro">{mensagemDeErro(registros.error)}</Alerta>
      ) : registros.data.itens.length === 0 ? (
        <Cartao>
          <p className="py-6 text-center text-sm text-slate-500">
            Nenhum registro com esses filtros.
          </p>
        </Cartao>
      ) : (
        <Cartao>
          <ul className="divide-y divide-slate-200">
            {registros.data.itens.map((item) => (
              <li key={item.id} className="py-3">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <p className="font-semibold text-slate-800">{rotuloAcao(item.acao)}</p>
                  <time className="text-xs text-slate-500" dateTime={item.criado_em}>
                    {formatarDataHora(item.criado_em)}
                  </time>
                </div>
                <p className="mt-0.5 text-sm text-slate-600">
                  {item.responsavel
                    ? `${item.responsavel.nome_completo} (RE ${item.responsavel.matricula})`
                    : 'Sistema'}
                  {item.alvo && ` → ${item.alvo}`}
                  {item.campanha_id !== null && ` · campanha nº ${item.campanha_id}`}
                </p>
                {item.descricao && (
                  <p className="mt-1 text-sm text-slate-700">{item.descricao}</p>
                )}
                {(item.dados_anteriores || item.dados_novos) && (
                  <details className="mt-1.5 text-xs text-slate-600">
                    <summary className="cursor-pointer font-semibold text-azul-900">
                      Ver detalhes
                    </summary>
                    <div className="mt-2 grid gap-2 sm:grid-cols-2">
                      {item.dados_anteriores && (
                        <Dados titulo="Antes" dados={item.dados_anteriores} />
                      )}
                      {item.dados_novos && <Dados titulo="Depois" dados={item.dados_novos} />}
                    </div>
                  </details>
                )}
              </li>
            ))}
          </ul>

          <div className="mt-5 flex flex-wrap items-center justify-between gap-3 text-sm">
            <p className="text-slate-500">
              {registros.data.total} registro{registros.data.total === 1 ? '' : 's'}
            </p>
            <div className="flex items-center gap-2">
              <Botao
                variante="contorno"
                disabled={pagina <= 1}
                onClick={() => setPagina((atual) => atual - 1)}
              >
                Anterior
              </Botao>
              <span className="text-slate-600">
                {pagina} / {totalPaginas}
              </span>
              <Botao
                variante="contorno"
                disabled={pagina >= totalPaginas}
                onClick={() => setPagina((atual) => atual + 1)}
              >
                Próxima
              </Botao>
            </div>
          </div>
        </Cartao>
      )}
    </div>
  )
}

function Dados({ titulo, dados }: { titulo: string; dados: Record<string, unknown> }) {
  return (
    <div className="rounded-lg bg-slate-50 p-3">
      <p className="mb-1 font-semibold text-slate-700">{titulo}</p>
      <dl className="space-y-0.5">
        {Object.entries(dados).map(([chave, valor]) => (
          <div key={chave} className="flex gap-2">
            <dt className="shrink-0 text-slate-500">{chave}:</dt>
            <dd className="min-w-0 break-words text-slate-800">
              {Array.isArray(valor) ? valor.join(', ') : String(valor ?? '—')}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  )
}
