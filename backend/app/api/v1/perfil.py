"""Área Meu Perfil: dados do colaborador e foto."""

from __future__ import annotations

from fastapi import APIRouter, File, UploadFile, status

from app.api.deps import IpCliente, SessaoDB, UsuarioAtual
from app.core import armazenamento
from app.schemas.comum import Mensagem
from app.schemas.perfil import FotoSaida, PerfilAtualizacao, PerfilSaida
from app.services import auditoria
from app.services.imagens import salvar_foto_perfil

router = APIRouter(prefix="/perfil", tags=["Meu Perfil"])


@router.get("", response_model=PerfilSaida)
def meu_perfil(usuario: UsuarioAtual) -> PerfilSaida:
    return PerfilSaida.model_validate(usuario)


@router.patch("", response_model=PerfilSaida)
def atualizar_perfil(
    dados: PerfilAtualizacao,
    usuario: UsuarioAtual,
    db: SessaoDB,
    ip: IpCliente,
) -> PerfilSaida:
    alteracoes = dados.model_dump(exclude_unset=True, exclude_none=True)
    if not alteracoes:
        return PerfilSaida.model_validate(usuario)

    antes = {campo: getattr(usuario, campo) for campo in alteracoes}
    for campo, valor in alteracoes.items():
        setattr(usuario, campo, valor)

    auditoria.registrar(
        db,
        acao="PERFIL_ATUALIZADO",
        entidade="usuarios",
        entidade_id=usuario.id,
        usuario_id=usuario.id,
        dados_anteriores=antes,
        dados_novos=alteracoes,
        ip=ip,
    )
    db.commit()
    db.refresh(usuario)
    return PerfilSaida.model_validate(usuario)


@router.put("/foto", response_model=FotoSaida, status_code=status.HTTP_201_CREATED)
def enviar_foto(
    usuario: UsuarioAtual,
    db: SessaoDB,
    ip: IpCliente,
    arquivo: UploadFile = File(..., description="Imagem JPG, PNG ou WebP"),
) -> FotoSaida:
    """Substitui a foto de perfil.

    A imagem é sempre reprocessada no servidor (quadrada, 400 px, WebP, sem
    metadados). Serve tanto para upload de arquivo quanto para a captura pela
    câmera, que o navegador envia como arquivo.
    """
    conteudo = arquivo.file.read()
    novo_caminho = salvar_foto_perfil(usuario.id, conteudo, arquivo.filename)

    caminho_anterior = usuario.foto_path
    usuario.foto_path = novo_caminho

    auditoria.registrar(
        db,
        acao="FOTO_ATUALIZADA",
        entidade="usuarios",
        entidade_id=usuario.id,
        usuario_id=usuario.id,
        ip=ip,
    )
    db.commit()
    db.refresh(usuario)

    # Só remove o arquivo antigo depois que o novo está confirmado no banco.
    if caminho_anterior and caminho_anterior != novo_caminho:
        armazenamento.remover(caminho_anterior)

    return FotoSaida(foto_url=usuario.foto_url, mensagem="Foto atualizada.")


@router.delete("/foto", response_model=Mensagem)
def remover_foto(usuario: UsuarioAtual, db: SessaoDB, ip: IpCliente) -> Mensagem:
    """Remove a foto. O colaborador volta a usar o avatar padrão."""
    if not usuario.foto_path:
        return Mensagem(mensagem="Você não possui foto cadastrada.")

    caminho_anterior = usuario.foto_path
    usuario.foto_path = None

    auditoria.registrar(
        db,
        acao="FOTO_REMOVIDA",
        entidade="usuarios",
        entidade_id=usuario.id,
        usuario_id=usuario.id,
        ip=ip,
    )
    db.commit()
    armazenamento.remover(caminho_anterior)

    return Mensagem(mensagem="Foto removida. Seu avatar padrão voltou a ser exibido.")
