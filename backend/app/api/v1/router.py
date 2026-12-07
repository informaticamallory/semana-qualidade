"""Agregador das rotas da versão 1 da API."""

from fastapi import APIRouter

from app.api.v1 import (
    arquivos,
    auditoria,
    auth,
    base_rh,
    campanhas,
    gamificacao,
    jornada,
    organizacao,
    perfil,
    pontuacao,
    questoes,
    recomecar,
    relatorios,
    sugestoes,
    tripulacoes,
    usuarios,
)

router = APIRouter(prefix="/api/v1")
router.include_router(auth.router)
router.include_router(perfil.router)
router.include_router(arquivos.router)
router.include_router(sugestoes.participante)
router.include_router(gamificacao.pessoal)
router.include_router(jornada.router)
router.include_router(sugestoes.gestao)
router.include_router(gamificacao.router)
router.include_router(gamificacao.homologacao)
router.include_router(questoes.router)
router.include_router(pontuacao.router)
router.include_router(recomecar.router)
# Antes de /campanhas: "painel", "relatorios" e "premiacao" são rotas fixas e
# não podem ser lidas como identificadores de estação ou desafio.
router.include_router(relatorios.router)
router.include_router(campanhas.router)
# Não há importação de contas por planilha: contas só nascem pelo cadastro
# próprio (a planilha da Base do RH só diz quem pode criar a conta).
router.include_router(usuarios.router)
router.include_router(base_rh.router)
router.include_router(auditoria.router)
router.include_router(organizacao.router)
router.include_router(tripulacoes.router)
router.include_router(tripulacoes.pontuacao)
