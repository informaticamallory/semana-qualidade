import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useLocation, useParams } from 'react-router-dom'
import { FaixaDoTeste } from '@/componentes/AmbienteDeTeste'
import { Layout } from '@/componentes/Layout'
import { Carregando } from '@/componentes/ui'
import { ProvedorAuth, useAuth } from '@/lib/auth'
import { useCampanhasGeridas, useTesteAberto } from '@/lib/campanhaEmFoco'
import Inicio from '@/paginas/Inicio'
import Login from '@/paginas/Login'
import Desafio from '@/paginas/Desafio'
import Gamificacao from '@/paginas/Gamificacao'
import HistoricoPontuacao from '@/paginas/HistoricoPontuacao'
import MeuPerfil from '@/paginas/MeuPerfil'
import MinhaJornada from '@/paginas/MinhaJornada'
import MinhasSugestoes from '@/paginas/MinhasSugestoes'
import Passaporte from '@/paginas/Passaporte'
import NaoEncontrada from '@/paginas/NaoEncontrada'
import Painel from '@/paginas/Painel'
import PrimeiroAcesso from '@/paginas/PrimeiroAcesso'
import Ranking from '@/paginas/Ranking'
import RecuperarAcesso from '@/paginas/RecuperarAcesso'
import Telao from '@/paginas/Telao'
import CampanhaDetalhe from '@/paginas/gestao/CampanhaDetalhe'
import Campanhas from '@/paginas/gestao/Campanhas'
import EditorQuestao from '@/paginas/gestao/EditorQuestao'
import Ideias from '@/paginas/gestao/Ideias'
import AvaliarIdeias from '@/paginas/AvaliarIdeias'
import Gestao from '@/paginas/gestao/Gestao'
import {
  BancoQuestoesMenu,
  CriarPergunta,
  EstacoesMenu,
  PainelMenu,
  PontuacaoMenu,
  RelatoriosMenu,
} from '@/paginas/gestao/MenuGestao'
import HistoricoAdministrativo from '@/paginas/admin/HistoricoAdministrativo'
import UsuariosPermissoes from '@/paginas/admin/UsuariosPermissoes'
import AreasSetores from '@/paginas/admin/AreasSetores'
import BaseRH from '@/paginas/admin/BaseRH'
import RespostasRecebidas from '@/paginas/gestao/RespostasRecebidas'
import Tripulacoes from '@/paginas/gestao/Tripulacoes'

const clienteQuery = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
      staleTime: 30_000,
    },
  },
})

/**
 * Guarda de rota. É conveniência de navegação, não segurança: toda autorização
 * real acontece no servidor (seção 25).
 */
function RotaProtegida({
  children,
  exigeGestao = false,
  exigeAdmin = false,
  exigeParticipante = false,
}: {
  children: ReactNode
  exigeGestao?: boolean
  /** Superadmin: usuários, permissões e histórico. */
  exigeAdmin?: boolean
  /** Áreas pessoais de quem participa; a gestão vai para o acompanhamento. */
  exigeParticipante?: boolean
}) {
  const { autenticado, carregando, ehGestao, ehAdmin, participa } = useAuth()
  const local = useLocation()
  // A gestão só entra nas telas da jornada para jogar a campanha de teste.
  const jogaOTeste = exigeParticipante && autenticado && ehGestao
  const listaGeridas = useCampanhasGeridas(jogaOTeste)
  const testeAberto = useTesteAberto(jogaOTeste)

  if (carregando) {
    return <Carregando texto="Verificando sua sessão…" />
  }
  if (!autenticado) {
    return <Navigate to="/login" replace state={{ de: local.pathname }} />
  }
  if (exigeGestao && !ehGestao) {
    return <Navigate to="/painel" replace />
  }
  if (exigeAdmin && !ehAdmin) {
    return <Navigate to={ehGestao ? '/gestao' : '/painel'} replace />
  }
  if (jogaOTeste) {
    if (listaGeridas.isPending) return <Carregando texto="Procurando a campanha de teste…" />
    if (!testeAberto) return <Navigate to="/gestao/painel" replace />
    return (
      <>
        <FaixaDoTeste />
        {children}
      </>
    )
  }
  if (exigeParticipante && !participa) {
    return <Navigate to="/jornada" replace />
  }
  return <>{children}</>
}

/**
 * Endereço antigo de uma tela que ficava dentro da campanha e agora está no
 * menu: leva para a tela nova com a mesma campanha em foco.
 */
function ParaTelaDoMenu({ destino }: { destino: string }) {
  const { id } = useParams<{ id: string }>()
  const separador = destino.includes('?') ? '&' : '?'
  return <Navigate to={`${destino}${separador}campanha=${id ?? ''}`} replace />
}


export default function App() {
  return (
    <QueryClientProvider client={clienteQuery}>
      <BrowserRouter>
        <ProvedorAuth>
          <Routes>
            <Route path="/" element={<Inicio />} />
            <Route path="/login" element={<Login />} />
            <Route path="/primeiro-acesso" element={<PrimeiroAcesso />} />
            <Route path="/recuperar-acesso" element={<RecuperarAcesso />} />

            {/* O telão fica fora do layout: projeção em tela cheia, sem menu. */}
            <Route
              path="/telao/:campanhaId"
              element={
                <RotaProtegida>
                  <Telao />
                </RotaProtegida>
              }
            />

            <Route
              element={
                <RotaProtegida>
                  <Layout />
                </RotaProtegida>
              }
            >
              <Route path="/painel" element={<Painel />} />
              <Route path="/jornada" element={<MinhaJornada />} />
              <Route
                path="/jornada/estacoes/:estacaoId"
                element={
                  <RotaProtegida exigeParticipante>
                    <Desafio />
                  </RotaProtegida>
                }
              />
              <Route
                path="/jornada/pontuacao"
                element={
                  <RotaProtegida exigeParticipante>
                    <HistoricoPontuacao />
                  </RotaProtegida>
                }
              />
              <Route
                path="/passaporte"
                element={
                  <RotaProtegida exigeParticipante>
                    <Passaporte />
                  </RotaProtegida>
                }
              />
              <Route
                path="/sugestoes"
                element={
                  <RotaProtegida exigeParticipante>
                    <MinhasSugestoes />
                  </RotaProtegida>
                }
              />
              <Route
                path="/avaliar-ideias"
                element={
                  <RotaProtegida exigeParticipante>
                    <AvaliarIdeias />
                  </RotaProtegida>
                }
              />
              <Route path="/ranking" element={<Ranking />} />
              <Route
                path="/gamificacao"
                element={
                  <RotaProtegida exigeParticipante>
                    <Gamificacao />
                  </RotaProtegida>
                }
              />
              <Route path="/perfil" element={<MeuPerfil />} />
              <Route
                path="/gestao"
                element={
                  <RotaProtegida exigeGestao>
                    <Gestao />
                  </RotaProtegida>
                }
              />
              <Route
                path="/gestao/tripulacoes"
                element={
                  <RotaProtegida exigeGestao>
                    <Tripulacoes />
                  </RotaProtegida>
                }
              />
              <Route
                path="/gestao/painel"
                element={
                  <RotaProtegida exigeGestao>
                    <PainelMenu />
                  </RotaProtegida>
                }
              />
              <Route
                path="/gestao/respostas"
                element={
                  <RotaProtegida exigeGestao>
                    <RespostasRecebidas />
                  </RotaProtegida>
                }
              />
              <Route
                path="/gestao/ideias"
                element={
                  <RotaProtegida exigeGestao>
                    <Ideias />
                  </RotaProtegida>
                }
              />
              <Route
                path="/gestao/pontuacao"
                element={
                  <RotaProtegida exigeGestao>
                    <PontuacaoMenu />
                  </RotaProtegida>
                }
              />
              <Route
                path="/gestao/campanhas"
                element={
                  <RotaProtegida exigeGestao>
                    <Campanhas />
                  </RotaProtegida>
                }
              />
              <Route
                path="/gestao/campanhas/:id"
                element={
                  <RotaProtegida exigeGestao>
                    <CampanhaDetalhe />
                  </RotaProtegida>
                }
              />
              <Route
                path="/gestao/questoes"
                element={
                  <RotaProtegida exigeGestao>
                    <BancoQuestoesMenu />
                  </RotaProtegida>
                }
              />
              <Route
                path="/gestao/questoes/nova"
                element={
                  <RotaProtegida exigeGestao>
                    <CriarPergunta />
                  </RotaProtegida>
                }
              />
              <Route
                path="/gestao/campanhas/:id/questoes/:questaoId"
                element={
                  <RotaProtegida exigeGestao>
                    <EditorQuestao />
                  </RotaProtegida>
                }
              />
              <Route
                path="/gestao/estacoes"
                element={
                  <RotaProtegida exigeGestao>
                    <EstacoesMenu />
                  </RotaProtegida>
                }
              />
              <Route
                path="/gestao/relatorios"
                element={
                  <RotaProtegida exigeGestao>
                    <RelatoriosMenu />
                  </RotaProtegida>
                }
              />
              {/* Endereços antigos: as telas passaram para o menu, com a campanha
                  escolhida no topo. Quem tinha o link salvo cai na tela nova. */}
              <Route path="/gestao/campanhas/:id/painel" element={<ParaTelaDoMenu destino="/gestao/painel" />} />
              <Route path="/gestao/campanhas/:id/relatorios" element={<ParaTelaDoMenu destino="/gestao/relatorios" />} />
              <Route path="/gestao/campanhas/:id/questoes" element={<ParaTelaDoMenu destino="/gestao/questoes" />} />
              <Route path="/gestao/campanhas/:id/avaliacoes" element={<ParaTelaDoMenu destino="/gestao/respostas?aba=avaliar" />} />
              <Route path="/gestao/campanhas/:id/sugestoes" element={<ParaTelaDoMenu destino="/gestao/ideias" />} />
              <Route path="/gestao/campanhas/:id/pontuacao" element={<ParaTelaDoMenu destino="/gestao/pontuacao" />} />
              <Route path="/gestao/desafios" element={<Navigate to="/gestao/estacoes" replace />} />
              <Route path="/gestao/calendario" element={<Navigate to="/gestao/estacoes?aba=calendario" replace />} />
              <Route path="/gestao/participantes" element={<Navigate to="/gestao/painel" replace />} />
              <Route path="/gestao/importar" element={<Navigate to="/gestao" replace />} />

              <Route
                path="/admin/usuarios"
                element={
                  <RotaProtegida exigeAdmin>
                    <UsuariosPermissoes />
                  </RotaProtegida>
                }
              />
              <Route
                path="/admin/base-rh"
                element={
                  <RotaProtegida exigeAdmin>
                    <BaseRH />
                  </RotaProtegida>
                }
              />
              <Route
                path="/admin/areas"
                element={
                  <RotaProtegida exigeAdmin>
                    <AreasSetores />
                  </RotaProtegida>
                }
              />
              <Route
                path="/admin/historico"
                element={
                  <RotaProtegida exigeAdmin>
                    <HistoricoAdministrativo />
                  </RotaProtegida>
                }
              />
            </Route>

            <Route path="*" element={<NaoEncontrada />} />
          </Routes>
        </ProvedorAuth>
      </BrowserRouter>
    </QueryClientProvider>
  )
}
