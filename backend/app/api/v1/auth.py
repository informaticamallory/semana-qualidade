"""Rotas de autenticacao, primeiro acesso e troca de senha."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import select

from app.api.deps import IpCliente, SessaoDB, UsuarioAtual
from app.core.config import settings
from app.core.erros import Conflito, NaoAutenticado
from app.core.seguranca import criar_access_token, gerar_hash_senha, verificar_senha
from app.core.tempo import agora_utc
from app.models.organizacao import Setor, Turno
from app.schemas.auth import (
    AlterarSenhaEntrada,
    AtivacaoConcluirEntrada,
    AtivacaoDadosSaida,
    AtivacaoVerificarEntrada,
    CadastroEntrada,
    DadosParaConferir,
    IdentificacaoEntrada,
    IdentificacaoSaida,
    LoginEntrada,
    OpcaoCadastro,
    OpcoesCadastro,
    TokenSaida,
)
from app.schemas.comum import Mensagem
from app.schemas.usuario import UsuarioDetalhe
from app.services import auditoria, autenticacao, cadastro, usuarios

router = APIRouter(prefix="/auth", tags=["Autenticacao"])

NOME_COOKIE_REFRESH = "jornada_refresh"


def _definir_cookie_refresh(response: Response, token: str) -> None:
    response.set_cookie(
        key=NOME_COOKIE_REFRESH,
        value=token,
        max_age=settings.refresh_token_expire_days * 24 * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        domain=settings.cookie_domain or None,
        path="/api/v1/auth",
    )


def _limpar_cookie_refresh(response: Response) -> None:
    response.delete_cookie(
        key=NOME_COOKIE_REFRESH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        domain=settings.cookie_domain or None,
        path="/api/v1/auth",
    )


def _montar_token(usuario) -> TokenSaida:  # noqa: ANN001
    return TokenSaida(
        access_token=criar_access_token(usuario.id, usuario.perfil.value),
        expira_em_segundos=settings.access_token_expire_minutes * 60,
        usuario=UsuarioDetalhe.model_validate(usuario),
    )


# --------------------------------------------------------------------------
# Cadastro próprio: dados na primeira tela, senha na segunda
# --------------------------------------------------------------------------
@router.get("/opcoes-cadastro", response_model=OpcoesCadastro)
def opcoes_cadastro(db: SessaoDB) -> OpcoesCadastro:
    """Setores e turnos ativos para a tela de cadastro, que é pública.

    As rotas gerais de setores e turnos continuam exigindo login. Esta devolve
    só o necessário para preencher a lista — id e nome — e nada de inativos.
    """
    setores = db.scalars(select(Setor).where(Setor.ativo.is_(True)).order_by(Setor.nome))
    turnos = db.scalars(select(Turno).where(Turno.ativo.is_(True)).order_by(Turno.nome))
    return OpcoesCadastro(
        setores=[OpcaoCadastro.model_validate(item) for item in setores],
        turnos=[OpcaoCadastro.model_validate(item) for item in turnos],
    )


@router.post("/identificar", response_model=IdentificacaoSaida)
def identificar(dados: IdentificacaoEntrada, db: SessaoDB, ip: IpCliente) -> IdentificacaoSaida:
    """Confere matrícula, nascimento e início do CPF com a base do RH.

    Diz qual segunda tela mostrar: criar a senha ou informar a que já existe.
    Quem já tem senha segue para ``/auth/login``, que mantém o bloqueio por
    tentativas. A data e o CPF não são gravados em lugar nenhum.
    """
    resultado = cadastro.identificar(
        db,
        matricula=dados.matricula,
        data_nascimento=dados.data_nascimento,
        cpf_inicio=dados.cpf_inicio,
        ip=ip,
    )
    db.commit()

    conferidos = resultado.dados
    return IdentificacaoSaida(
        etapa=resultado.etapa.value,
        exige_codigo=resultado.exige_codigo,
        ficha=resultado.ficha,
        dados=(
            DadosParaConferir(
                matricula=conferidos.matricula,
                nome_completo=conferidos.nome_completo,
                setor=conferidos.setor.nome if conferidos.setor else None,
                turno=(
                    OpcaoCadastro.model_validate(conferidos.turno)
                    if conferidos.turno
                    else None
                ),
            )
            if conferidos is not None
            else None
        ),
    )


@router.post("/cadastrar", response_model=TokenSaida, status_code=status.HTTP_201_CREATED)
def cadastrar(
    dados: CadastroEntrada,
    db: SessaoDB,
    response: Response,
    request: Request,
    ip: IpCliente,
) -> TokenSaida:
    """Cria o cadastro (ou assume um sem senha) com os dados da base, e autentica."""
    usuario = cadastro.cadastrar(
        db,
        ficha=dados.ficha,
        senha=dados.senha,
        data_nascimento=dados.data_nascimento,
        cpf_inicio=dados.cpf_inicio,
        turno_id=dados.turno_id,
        codigo=dados.codigo,
        ip=ip,
    )
    token_refresh = autenticacao.criar_sessao(
        db, usuario, user_agent=request.headers.get("user-agent"), ip=ip
    )
    db.commit()
    db.refresh(usuario)

    _definir_cookie_refresh(response, token_refresh)
    return _montar_token(usuario)


# --------------------------------------------------------------------------
# Ativação por código
# --------------------------------------------------------------------------
# A tela não usa mais estas rotas: o cadastro acima cobre colaboradores sem
# código e contas de gestão com código. Elas seguem válidas para quem integra
# pela API e continuam testadas.
@router.post("/ativacao/verificar", response_model=AtivacaoDadosSaida)
def verificar_ativacao(dados: AtivacaoVerificarEntrada, db: SessaoDB) -> AtivacaoDadosSaida:
    """Confere o codigo e devolve os dados para o colaborador conferir."""
    usuario = usuarios.buscar_por_matricula(db, dados.matricula)
    if usuario is None or not usuario.ativo:
        raise Conflito("Código de ativação inválido, já utilizado ou expirado.")
    if usuario.conta_ativada:
        raise Conflito(
            "Esta conta já foi ativada. Use 'Já tenho acesso' para entrar com sua senha."
        )

    usuarios.validar_codigo(db, usuario, dados.codigo)
    return AtivacaoDadosSaida(
        matricula=usuario.matricula,
        nome_completo=usuario.nome_completo,
        setor=usuario.setor.nome if usuario.setor else None,
        turno=usuario.turno.nome if usuario.turno else None,
    )


@router.post("/ativacao/concluir", response_model=TokenSaida, status_code=status.HTTP_201_CREATED)
def concluir_ativacao(
    dados: AtivacaoConcluirEntrada,
    db: SessaoDB,
    response: Response,
    request: Request,
    ip: IpCliente,
) -> TokenSaida:
    """Define a senha, consome o codigo e ja autentica o colaborador."""
    usuario = usuarios.buscar_por_matricula(db, dados.matricula)
    if usuario is None or not usuario.ativo:
        raise Conflito("Código de ativação inválido, já utilizado ou expirado.")
    if usuario.conta_ativada:
        raise Conflito("Esta conta já foi ativada.")

    codigo = usuarios.validar_codigo(db, usuario, dados.codigo)
    agora = agora_utc()

    codigo.usado_em = agora
    usuario.senha_hash = gerar_hash_senha(dados.senha)
    usuario.senha_definida_em = agora
    usuario.ultimo_acesso_em = agora
    usuario.tentativas_login = 0
    usuario.bloqueado_ate = None
    cadastro.inscrever_nas_campanhas_publicadas(db, usuario)

    auditoria.registrar(
        db,
        acao="ATIVACAO_CONCLUIDA",
        entidade="usuarios",
        entidade_id=usuario.id,
        usuario_id=usuario.id,
        descricao="Primeiro acesso concluído e senha definida.",
        ip=ip,
    )

    token_refresh = autenticacao.criar_sessao(
        db, usuario, user_agent=request.headers.get("user-agent"), ip=ip
    )
    db.commit()
    db.refresh(usuario)

    _definir_cookie_refresh(response, token_refresh)
    return _montar_token(usuario)


# --------------------------------------------------------------------------
# Login / sessao
# --------------------------------------------------------------------------
@router.post("/login", response_model=TokenSaida)
def login(
    dados: LoginEntrada,
    db: SessaoDB,
    response: Response,
    request: Request,
    ip: IpCliente,
) -> TokenSaida:
    usuario = autenticacao.autenticar(db, dados.matricula, dados.senha)
    token_refresh = autenticacao.criar_sessao(
        db, usuario, user_agent=request.headers.get("user-agent"), ip=ip
    )
    db.commit()
    db.refresh(usuario)

    _definir_cookie_refresh(response, token_refresh)
    return _montar_token(usuario)


@router.post("/refresh", response_model=TokenSaida)
def renovar(
    db: SessaoDB,
    response: Response,
    request: Request,
    ip: IpCliente,
) -> TokenSaida:
    token = request.cookies.get(NOME_COOKIE_REFRESH)
    if not token:
        raise NaoAutenticado()

    usuario, novo_token = autenticacao.rotacionar_sessao(
        db, token, user_agent=request.headers.get("user-agent"), ip=ip
    )
    db.commit()
    db.refresh(usuario)

    _definir_cookie_refresh(response, novo_token)
    return _montar_token(usuario)


@router.post("/logout", response_model=Mensagem)
def logout(db: SessaoDB, response: Response, request: Request) -> Mensagem:
    token = request.cookies.get(NOME_COOKIE_REFRESH)
    if token:
        autenticacao.revogar(db, token)
        db.commit()
    _limpar_cookie_refresh(response)
    return Mensagem(mensagem="Sessão encerrada.")


@router.get("/eu", response_model=UsuarioDetalhe)
def eu(usuario: UsuarioAtual) -> UsuarioDetalhe:
    return UsuarioDetalhe.model_validate(usuario)


@router.post("/alterar-senha", response_model=Mensagem)
def alterar_senha(
    dados: AlterarSenhaEntrada,
    usuario: UsuarioAtual,
    db: SessaoDB,
    response: Response,
    ip: IpCliente,
) -> Mensagem:
    if not verificar_senha(dados.senha_atual, usuario.senha_hash):
        raise NaoAutenticado("A senha atual está incorreta.")

    usuario.senha_hash = gerar_hash_senha(dados.senha_nova)
    usuario.senha_definida_em = agora_utc()
    autenticacao.revogar_todas(db, usuario.id)
    auditoria.registrar(
        db,
        acao="SENHA_ALTERADA",
        entidade="usuarios",
        entidade_id=usuario.id,
        usuario_id=usuario.id,
        ip=ip,
    )
    db.commit()

    _limpar_cookie_refresh(response)
    return Mensagem(
        mensagem="Senha alterada. Por segurança, entre novamente com a nova senha."
    )
