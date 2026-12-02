"""Primeiro acesso do colaborador, conferido com a base do RH.

O modelo é o do sistema de sorteios. Na primeira tela, a pessoa informa a
matrícula, a data de nascimento e os 5 primeiros dígitos do CPF. O servidor
confere esses dados com a base que o RH fornece (``services.base_rh``) e só
então mostra a segunda tela, com o nome, o setor e o turno vindos da base,
para a pessoa conferir e criar a senha.

Antes, bastavam nome e matrícula, que não são segredo: a matrícula está no
crachá e o nome aparece no ranking. Qualquer colega podia criar o cadastro
de outro. Com a base do RH, quem cria é quem sabe a própria data de
nascimento e o início do CPF.

==================================  ========================================
Matrícula conferida                 O que acontece
==================================  ========================================
sem cadastro                        cria o cadastro com os dados da base;
                                    a senha é o início do CPF
já tem senha                        entra com a senha (rota de login)
colaborador sem senha               assume o cadastro existente; a senha
                                    volta a ser o início do CPF
gestão sem senha                    exige o código do administrador e
                                    uma senha própria
==================================  ========================================

O último caso existe porque conta de gestão pode avaliar, ajustar pontos e
exportar dados pessoais: a conferência do RH sozinha não basta.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.erros import Conflito, NaoEncontrado, SemPermissao
from app.core.seguranca import (
    conferir_verificador,
    criar_ficha_cadastro,
    gerar_hash_senha,
    ler_ficha_cadastro,
)
from app.core.tempo import agora_utc
from app.models.base_rh import BaseColaborador
from app.models.campanha import Campanha
from app.models.enums import PerfilUsuario, StatusCampanha, TipoNotificacao
from app.models.organizacao import Setor, Turno
from app.models.usuario import CodigoAtivacao, Usuario
from app.services import auditoria, base_rh, campanhas, notificacoes, usuarios


class Etapa(StrEnum):
    CRIAR_SENHA = "CRIAR_SENHA"
    INFORMAR_SENHA = "INFORMAR_SENHA"


@dataclass(frozen=True, slots=True)
class DadosConferidos:
    """O que a segunda tela mostra para a pessoa conferir."""

    matricula: str
    nome_completo: str
    setor: Setor | None
    turno: Turno | None


@dataclass(frozen=True, slots=True)
class Identificacao:
    etapa: Etapa
    exige_codigo: bool = False
    ficha: str | None = None
    dados: DadosConferidos | None = None


FICHA_INVALIDA = (
    "A confirmação dos seus dados expirou ou não é válida. Comece de novo pela "
    "matrícula, data de nascimento e CPF."
)


def _e_gestao(usuario: Usuario) -> bool:
    return usuario.perfil in (PerfilUsuario.ADMIN, PerfilUsuario.SGQ)


def _garantir_ativo(usuario: Usuario) -> None:
    if not usuario.ativo:
        raise SemPermissao("Este cadastro está desativado. Procure a gestão da qualidade.")


# --------------------------------------------------------------------------
# Primeira tela
# --------------------------------------------------------------------------
def identificar(
    db: Session,
    *,
    matricula: str,
    data_nascimento: date,
    cpf_inicio: str,
    ip: str | None,
) -> Identificacao:
    """Confere a pessoa com a base do RH e decide a segunda tela.

    Só depois da conferência a resposta traz dados do cadastro, e uma ficha
    curta que a segunda tela devolve no lugar do CPF.
    """
    pessoa = base_rh.conferir_identidade(
        db,
        matricula=matricula,
        data_nascimento=data_nascimento,
        cpf_inicio=cpf_inicio,
        ip=ip,
    )
    usuario = usuarios.buscar_por_matricula(db, pessoa.matricula)

    if usuario is not None:
        _garantir_ativo(usuario)
        if usuario.conta_ativada:
            return Identificacao(Etapa.INFORMAR_SENHA)
        # Cadastro existente sem senha: os dados dele valem, não os da base.
        return Identificacao(
            Etapa.CRIAR_SENHA,
            exige_codigo=_e_gestao(usuario),
            ficha=criar_ficha_cadastro(pessoa.matricula),
            dados=DadosConferidos(
                matricula=usuario.matricula,
                nome_completo=usuario.nome_completo,
                setor=usuario.setor,
                turno=usuario.turno,
            ),
        )

    return Identificacao(
        Etapa.CRIAR_SENHA,
        ficha=criar_ficha_cadastro(pessoa.matricula),
        dados=DadosConferidos(
            matricula=pessoa.matricula,
            nome_completo=pessoa.nome_completo,
            setor=pessoa.setor,
            # A pessoa sempre escolhe o turno no cadastro (decisão do cliente):
            # o da planilha do RH não é usado nem mostrado.
            turno=None,
        ),
    )


# --------------------------------------------------------------------------
# Segunda tela
# --------------------------------------------------------------------------
def inscrever_nas_campanhas_publicadas(db: Session, usuario: Usuario) -> None:
    """Garante inscrição e passaporte nas campanhas em andamento.

    A publicação inscreve só quem já está ativo naquele momento. Quem chega
    depois precisa ser inscrito quando passa a ter acesso, ou ficaria sem
    passaporte.

    Contas de gestão não são inscritas: não participam da jornada.
    """
    if not usuario.participa:
        return
    for campanha in db.scalars(
        select(Campanha).where(
            Campanha.status == StatusCampanha.PUBLICADA, Campanha.eh_teste.is_(False)
        )
    ):
        campanhas.inscrever(db, campanha, usuario)


def _invalidar_codigos_pendentes(db: Session, usuario: Usuario) -> None:
    agora = agora_utc()
    for pendente in db.scalars(
        select(CodigoAtivacao).where(
            CodigoAtivacao.usuario_id == usuario.id,
            CodigoAtivacao.usado_em.is_(None),
            CodigoAtivacao.invalidado_em.is_(None),
        )
    ):
        pendente.invalidado_em = agora


def _definir_senha(usuario: Usuario, senha: str) -> None:
    agora = agora_utc()
    usuario.senha_hash = gerar_hash_senha(senha)
    usuario.senha_definida_em = agora
    usuario.ultimo_acesso_em = agora
    usuario.tentativas_login = 0
    usuario.bloqueado_ate = None


def _turno_escolhido(db: Session, turno_id: int | None) -> int:
    """O turno que a pessoa escolheu na tela.

    Decisão do cliente: todo mundo escolhe o turno no cadastro, mesmo quando a
    planilha do RH traz um — o da base pode estar desatualizado. Só turnos
    ativos valem.
    """
    if turno_id is None:
        raise Conflito("Escolha o seu turno.")
    turno = db.get(Turno, turno_id)
    if turno is None or not turno.ativo:
        raise NaoEncontrado("Selecione um turno válido.")
    return turno.id


def _senha_inicial(
    pessoa: BaseColaborador, data_nascimento: date | None, cpf_inicio: str | None
) -> str:
    """A senha inicial do participante: os 5 primeiros dígitos do CPF.

    A tela reenvia a data e o CPF da primeira tela; eles são conferidos de
    novo com a base. Sem isso, quem tivesse a ficha poderia escolher a senha.
    """
    if data_nascimento is None or not cpf_inicio:
        raise Conflito(FICHA_INVALIDA)
    if not conferir_verificador(
        base_rh._chave(), data_nascimento.isoformat(), cpf_inicio, pessoa.verificador_hash
    ):
        raise Conflito(FICHA_INVALIDA)
    return cpf_inicio


def cadastrar(
    db: Session,
    *,
    ficha: str,
    senha: str | None,
    turno_id: int | None,
    codigo: str | None,
    ip: str | None,
    data_nascimento: date | None = None,
    cpf_inicio: str | None = None,
) -> Usuario:
    """Cria o cadastro (ou assume um existente sem senha) e define a senha.

    A ficha prova que a primeira tela foi vencida há poucos minutos. Mesmo
    assim a base é consultada de novo: a pessoa pode ter sido desativada no
    meio do caminho. Nada que o navegador mande substitui o que está na base.

    Participante: a senha inicial é o início do CPF (modelo do sistema de
    sorteios), e uma notificação sugere trocar. Gestão sem senha: código do
    administrador e senha própria, como antes.
    """
    matricula = ler_ficha_cadastro(ficha)
    if matricula is None:
        raise Conflito(FICHA_INVALIDA)
    pessoa = base_rh.obter_ativo(db, matricula)
    if pessoa is None:
        raise Conflito(FICHA_INVALIDA)

    usuario = usuarios.buscar_por_matricula(db, matricula)
    senha_do_cpf = usuario is None or not _e_gestao(usuario)
    # Confere a data e o CPF antes de tudo: nada é criado sem eles.
    senha_inicial = _senha_inicial(pessoa, data_nascimento, cpf_inicio) if senha_do_cpf else None

    if usuario is None:
        usuario = usuarios.criar_usuario(
            db,
            matricula=pessoa.matricula,
            nome_completo=pessoa.nome_completo,
            perfil=PerfilUsuario.COLABORADOR,
            setor_id=pessoa.setor_id,
            turno_id=_turno_escolhido(db, turno_id),
        )
        acao, descricao = "CADASTRO_PROPRIO", "Colaborador criou o próprio cadastro."
    else:
        _garantir_ativo(usuario)
        if usuario.conta_ativada:
            raise Conflito("Esta matrícula já tem senha. Informe sua senha para entrar.")

        if _e_gestao(usuario):
            if not (codigo or "").strip():
                raise Conflito(
                    "Cadastros de gestão precisam do código fornecido pelo administrador."
                )
            usuarios.validar_codigo(db, usuario, codigo).usado_em = agora_utc()

        _invalidar_codigos_pendentes(db, usuario)
        acao, descricao = "CADASTRO_ASSUMIDO", "Primeiro acesso concluído pelo cadastro."

    if senha_inicial is not None:
        _definir_senha(usuario, senha_inicial)
    else:
        if not senha:
            raise Conflito("Crie uma senha para a conta de gestão.")
        _definir_senha(usuario, senha)
    inscrever_nas_campanhas_publicadas(db, usuario)
    if senha_do_cpf:
        db.flush()
        notificacoes.criar(
            db,
            usuario_id=usuario.id,
            tipo=TipoNotificacao.SEGURANCA_CONTA,
            titulo="Sua senha é o início do seu CPF",
            mensagem=(
                "Você entra com a matrícula e os 5 primeiros dígitos do CPF. Para mais "
                "segurança, crie uma senha só sua em Meu Perfil."
            ),
            link="/perfil",
        )

    auditoria.registrar(
        db,
        acao=acao,
        entidade="usuarios",
        entidade_id=usuario.id,
        usuario_id=usuario.id,
        descricao=descricao + " Dados conferidos com a base do RH.",
        ip=ip,
    )
    return usuario
