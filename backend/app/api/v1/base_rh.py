"""Base de colaboradores do RH — área do Superadmin.

A mesma carga do comando ``carregar-base-rh``, pela tela: o Superadmin envia
a planilha do RH, confere o resultado e confirma. O arquivo é lido na memória
e descartado; data de nascimento e CPF viram só o código de conferência e
nunca são gravados, devolvidos ou escritos em log.

Isto não cria contas: a base só diz quem pode criar a própria no primeiro
acesso (não há um segundo fluxo de cadastro).
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, Query, UploadFile
from sqlalchemy import Select, func, or_, select

from app.api.deps import IpCliente, SessaoDB, UsuarioSuperadmin
from app.core.config import settings
from app.core.erros import Conflito, NaoEncontrado
from app.core.tempo import agora_utc, garantir_utc
from app.models.base_rh import BaseColaborador
from app.models.usuario import Usuario
from app.schemas.base_rh import (
    BaseApagada,
    ColaboradorBase,
    ConfirmacaoApagar,
    EdicaoBase,
    PaginaBase,
    ResultadoCarga,
    ResumoBase,
)
from app.services import auditoria, base_rh

router = APIRouter(prefix="/base-rh", tags=["Base do RH"])

PALAVRA_APAGAR = "APAGAR"


def _conta_criada():
    """Condição de "já criou a senha" para a pessoa da base."""
    return (
        select(Usuario.id)
        .where(Usuario.matricula == BaseColaborador.matricula, Usuario.senha_hash.isnot(None))
        .exists()
    )


def _saida(db: SessaoDB, pessoa: BaseColaborador) -> ColaboradorBase:
    conta = db.scalar(
        select(func.count(Usuario.id)).where(
            Usuario.matricula == pessoa.matricula, Usuario.senha_hash.isnot(None)
        )
    )
    return _montar(pessoa, bool(conta))


def _montar(pessoa: BaseColaborador, conta_criada: bool) -> ColaboradorBase:
    bloqueado = pessoa.bloqueado_ate is not None and garantir_utc(pessoa.bloqueado_ate) > (
        agora_utc()
    )
    return ColaboradorBase(
        id=pessoa.id,
        matricula=pessoa.matricula,
        nome_completo=pessoa.nome_completo,
        setor=pessoa.setor.nome if pessoa.setor else None,
        turno=pessoa.turno.nome if pessoa.turno else None,
        setor_id=pessoa.setor_id,
        turno_id=pessoa.turno_id,
        ativo=pessoa.ativo,
        bloqueado=bloqueado,
        conta_criada=conta_criada,
        carregado_em=pessoa.carregado_em,
        atualizado_em=pessoa.atualizado_em,
    )


@router.get("", response_model=PaginaBase)
def listar(
    db: SessaoDB,
    autor: UsuarioSuperadmin,
    busca: Annotated[str | None, Query(description="Nome ou matrícula")] = None,
    setor_id: int | None = None,
    situacao: Literal["ativos", "inativos", "bloqueados"] | None = None,
    conta: Literal["criada", "pendente"] | None = None,
    pagina: Annotated[int, Query(ge=1)] = 1,
    tamanho: Annotated[int, Query(ge=1, le=200)] = 25,
) -> PaginaBase:
    conta_criada = _conta_criada()
    consulta: Select = select(BaseColaborador, conta_criada.label("conta_criada"))

    if busca and busca.strip():
        termo = f"%{busca.strip()}%"
        consulta = consulta.where(
            or_(BaseColaborador.nome_completo.ilike(termo), BaseColaborador.matricula.ilike(termo))
        )
    if setor_id is not None:
        consulta = consulta.where(BaseColaborador.setor_id == setor_id)
    if situacao == "ativos":
        consulta = consulta.where(BaseColaborador.ativo.is_(True))
    elif situacao == "inativos":
        consulta = consulta.where(BaseColaborador.ativo.is_(False))
    elif situacao == "bloqueados":
        consulta = consulta.where(BaseColaborador.bloqueado_ate > agora_utc())
    if conta == "criada":
        consulta = consulta.where(conta_criada)
    elif conta == "pendente":
        consulta = consulta.where(~conta_criada)

    total = db.scalar(select(func.count()).select_from(consulta.subquery())) or 0
    linhas = db.execute(
        consulta.order_by(BaseColaborador.nome_completo, BaseColaborador.matricula)
        .offset((pagina - 1) * tamanho)
        .limit(tamanho)
    ).all()

    resumo = ResumoBase(
        total=db.scalar(select(func.count(BaseColaborador.id))) or 0,
        ativos=db.scalar(
            select(func.count(BaseColaborador.id)).where(BaseColaborador.ativo.is_(True))
        )
        or 0,
        contas_criadas=db.scalar(select(func.count(BaseColaborador.id)).where(conta_criada)) or 0,
    )
    return PaginaBase(
        itens=[_montar(pessoa, bool(criada)) for pessoa, criada in linhas],
        total=total,
        pagina=pagina,
        tamanho=tamanho,
        resumo=resumo,
    )


def _ler_envio(arquivo: UploadFile) -> list[dict[str, str]]:
    conteudo = arquivo.file.read(settings.max_upload_bytes + 1)
    if len(conteudo) > settings.max_upload_bytes:
        raise Conflito(f"O arquivo passa de {settings.max_upload_mb} MB.")
    return base_rh.ler_conteudo(conteudo, arquivo.filename)


def _resultado(resumo: base_rh.ResumoCarga, gravado: bool) -> ResultadoCarga:
    return ResultadoCarga(
        gravado=gravado,
        lidas=resumo.lidas,
        novos=resumo.novos,
        atualizados=resumo.atualizados,
        desativados=resumo.desativados,
        criados=resumo.criados,
    )


@router.post("/conferir", response_model=ResultadoCarga)
def conferir(
    db: SessaoDB,
    autor: UsuarioSuperadmin,
    arquivo: UploadFile = File(..., description="Planilha do RH (.xlsx ou .csv)"),
    criar_faltantes: Annotated[bool, Form()] = False,
    desativar_ausentes: Annotated[bool, Form()] = False,
) -> ResultadoCarga:
    """Mostra o que a importação faria, sem gravar nada."""
    linhas = _ler_envio(arquivo)
    resumo = base_rh.conferir(
        db, linhas, criar_faltantes=criar_faltantes, desativar_ausentes=desativar_ausentes
    )
    db.rollback()
    return _resultado(resumo, gravado=False)


@router.post("/importar", response_model=ResultadoCarga)
def importar(
    db: SessaoDB,
    autor: UsuarioSuperadmin,
    ip: IpCliente,
    arquivo: UploadFile = File(..., description="Planilha do RH (.xlsx ou .csv)"),
    criar_faltantes: Annotated[bool, Form()] = False,
    desativar_ausentes: Annotated[bool, Form()] = False,
) -> ResultadoCarga:
    """Grava a base. Tudo ou nada: com uma linha errada, nada é gravado."""
    linhas = _ler_envio(arquivo)
    try:
        resumo = base_rh.carregar(
            db, linhas, criar_faltantes=criar_faltantes, desativar_ausentes=desativar_ausentes
        )
    except Conflito:
        db.rollback()
        raise

    tipo = "completa" if desativar_ausentes else "complemento"
    auditoria.registrar(
        db,
        acao="BASE_RH_CARREGADA",
        entidade="base_colaboradores",
        usuario_id=autor.id,
        descricao=(
            f"Carga pela tela ({tipo}): {resumo.novos} novo(s), "
            f"{resumo.atualizados} atualizado(s), {resumo.desativados} desativado(s)"
            + (f"; criados: {', '.join(resumo.criados)}" if resumo.criados else "")
            + "."
        ),
        ip=ip,
    )
    db.commit()
    return _resultado(resumo, gravado=True)


def _pessoa(db: SessaoDB, pessoa_id: int) -> BaseColaborador:
    pessoa = db.get(BaseColaborador, pessoa_id)
    if pessoa is None:
        raise NaoEncontrado("Pessoa não encontrada na base do RH.")
    return pessoa


def _alterar(
    db: SessaoDB,
    autor: Usuario,
    ip: str | None,
    pessoa: BaseColaborador,
    acao: str,
    descricao: str,
) -> ColaboradorBase:
    pessoa.atualizado_em = agora_utc()
    auditoria.registrar(
        db,
        acao=acao,
        entidade="base_colaboradores",
        entidade_id=pessoa.id,
        usuario_id=autor.id,
        descricao=f"{descricao}: matrícula {pessoa.matricula}.",
        ip=ip,
    )
    db.commit()
    db.refresh(pessoa)
    return _saida(db, pessoa)


@router.patch("/{pessoa_id}", response_model=ColaboradorBase)
def editar(
    pessoa_id: int, dados: EdicaoBase, db: SessaoDB, autor: UsuarioSuperadmin, ip: IpCliente
) -> ColaboradorBase:
    """Corrige matrícula, nome, setor, turno ou refaz a conferência.

    Nome, setor e turno mudam só na base (a conta se corrige em Usuários e
    Permissões). A matrícula muda também na conta de quem já se cadastrou.
    """
    pessoa = _pessoa(db, pessoa_id)
    antes, novos, conta = base_rh.editar(
        db, pessoa, alteracoes=dados.model_dump(exclude_unset=True)
    )
    if conta is not None:
        auditoria.registrar(
            db,
            acao="USUARIO_ATUALIZADO",
            entidade="usuarios",
            entidade_id=conta.id,
            usuario_id=autor.id,
            descricao="Matrícula corrigida pela base do RH.",
            dados_anteriores={"matricula": antes["matricula"]},
            dados_novos={"matricula": novos["matricula"]},
            ip=ip,
        )
    auditoria.registrar(
        db,
        acao="BASE_RH_EDITADO",
        entidade="base_colaboradores",
        entidade_id=pessoa.id,
        usuario_id=autor.id,
        descricao=f"Corrigido na base do RH: matrícula {pessoa.matricula}.",
        dados_anteriores=antes or None,
        dados_novos=novos,
        ip=ip,
    )
    db.commit()
    db.refresh(pessoa)
    return _saida(db, pessoa)


@router.post("/{pessoa_id}/desativar", response_model=ColaboradorBase)
def desativar(
    pessoa_id: int, db: SessaoDB, autor: UsuarioSuperadmin, ip: IpCliente
) -> ColaboradorBase:
    """Tira da base: a pessoa deixa de poder criar o cadastro.

    Quem já criou a senha continua entrando — para isso, bloqueie a conta em
    Usuários e Permissões.
    """
    pessoa = _pessoa(db, pessoa_id)
    if not pessoa.ativo:
        raise Conflito("Esta pessoa já está desativada na base.")
    pessoa.ativo = False
    return _alterar(db, autor, ip, pessoa, "BASE_RH_DESATIVADO", "Desativado na base do RH")


@router.post("/{pessoa_id}/reativar", response_model=ColaboradorBase)
def reativar(
    pessoa_id: int, db: SessaoDB, autor: UsuarioSuperadmin, ip: IpCliente
) -> ColaboradorBase:
    pessoa = _pessoa(db, pessoa_id)
    if pessoa.ativo:
        raise Conflito("Esta pessoa já está ativa na base.")
    pessoa.ativo = True
    return _alterar(db, autor, ip, pessoa, "BASE_RH_REATIVADO", "Reativado na base do RH")


@router.post("/{pessoa_id}/liberar-tentativas", response_model=ColaboradorBase)
def liberar_tentativas(
    pessoa_id: int, db: SessaoDB, autor: UsuarioSuperadmin, ip: IpCliente
) -> ColaboradorBase:
    """Zera as tentativas erradas de conferência dessa matrícula.

    O limite por aparelho continua valendo: ele protege contra quem testa
    várias matrículas do mesmo lugar.
    """
    pessoa = _pessoa(db, pessoa_id)
    if not pessoa.tentativas and pessoa.bloqueado_ate is None:
        raise Conflito("Esta matrícula não tem tentativas erradas para liberar.")
    pessoa.tentativas = 0
    pessoa.bloqueado_ate = None
    return _alterar(
        db, autor, ip, pessoa, "BASE_RH_TENTATIVAS_LIBERADAS", "Tentativas liberadas"
    )


@router.post("/apagar", response_model=BaseApagada)
def apagar(
    dados: ConfirmacaoApagar, db: SessaoDB, autor: UsuarioSuperadmin, ip: IpCliente
) -> BaseApagada:
    """Apaga a base inteira (fim da campanha). Contas já criadas continuam."""
    if dados.confirmacao.strip().upper() != PALAVRA_APAGAR:
        raise Conflito(f'Para apagar, digite "{PALAVRA_APAGAR}".')
    total = base_rh.limpar(db)
    auditoria.registrar(
        db,
        acao="BASE_RH_LIMPA",
        entidade="base_colaboradores",
        usuario_id=autor.id,
        descricao=f"Base do RH apagada pela tela ({total} registro(s)).",
        ip=ip,
    )
    db.commit()
    return BaseApagada(removidos=total)
