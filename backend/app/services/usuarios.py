"""Regras de negocio de usuarios e codigos de ativacao."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.erros import Conflito, NaoEncontrado, SemPermissao
from app.core.matricula import canonica
from app.core.seguranca import gerar_codigo_ativacao, hash_opaco, normalizar_codigo
from app.core.tempo import agora_utc, garantir_utc
from app.models.enums import PerfilUsuario
from app.models.organizacao import Setor, Turno
from app.models.usuario import CodigoAtivacao, Usuario


def buscar_por_matricula(db: Session, matricula: str) -> Usuario | None:
    return db.scalar(select(Usuario).where(Usuario.matricula == canonica(matricula)))


def obter_ou_404(db: Session, usuario_id: int) -> Usuario:
    usuario = db.get(Usuario, usuario_id)
    if usuario is None:
        raise NaoEncontrado("Colaborador não encontrado.")
    return usuario


def contar_admins_ativos(db: Session, excluindo_id: int | None = None) -> int:
    consulta = select(func.count(Usuario.id)).where(
        Usuario.perfil == PerfilUsuario.ADMIN,
        Usuario.ativo.is_(True),
    )
    if excluindo_id is not None:
        consulta = consulta.where(Usuario.id != excluindo_id)
    return db.scalar(consulta) or 0


def garantir_nao_e_ultimo_admin(db: Session, usuario: Usuario, acao: str) -> None:
    """Protege o ultimo administrador ativo (secao 3.1).

    Chamado antes de desativar um administrador ou rebaixar seu perfil.
    """
    if usuario.perfil is not PerfilUsuario.ADMIN or not usuario.ativo:
        return
    if contar_admins_ativos(db, excluindo_id=usuario.id) == 0:
        raise Conflito(
            f"Não é possível {acao}: este é o único administrador ativo do sistema. "
            "Promova outro administrador antes."
        )


def validar_setor_turno(db: Session, setor_id: int | None, turno_id: int | None) -> None:
    if setor_id is not None and db.get(Setor, setor_id) is None:
        raise NaoEncontrado("Setor informado não existe.")
    if turno_id is not None and db.get(Turno, turno_id) is None:
        raise NaoEncontrado("Turno informado não existe.")


def criar_usuario(
    db: Session,
    *,
    matricula: str,
    nome_completo: str,
    perfil: PerfilUsuario = PerfilUsuario.COLABORADOR,
    setor_id: int | None = None,
    turno_id: int | None = None,
) -> Usuario:
    """Cria um colaborador sem senha. A senha e definida no primeiro acesso."""
    if buscar_por_matricula(db, matricula) is not None:
        raise Conflito(f"Já existe um cadastro para a matrícula {matricula}.")
    validar_setor_turno(db, setor_id, turno_id)

    usuario = Usuario(
        matricula=canonica(matricula),
        nome_completo=nome_completo,
        perfil=perfil,
        setor_id=setor_id,
        turno_id=turno_id,
        ativo=True,
    )
    db.add(usuario)
    db.flush()
    return usuario


def garantir_superadmin(autor: Usuario) -> None:
    """Defesa extra nos serviços: as rotas já exigem o Superadmin."""
    if autor.perfil is not PerfilUsuario.ADMIN:
        raise SemPermissao("Somente o Superadmin administra usuários e permissões.")


# --------------------------------------------------------------------------
# Perfis e bloqueios (somente Superadmin)
# --------------------------------------------------------------------------
ROTULO_PERFIL = {
    PerfilUsuario.ADMIN: "Superadmin",
    PerfilUsuario.SGQ: "Gestor da Qualidade",
    PerfilUsuario.COLABORADOR: "Participante",
}


def _ajustar_inscricoes(db: Session, usuario: Usuario) -> None:
    """Liga ou desliga a participação conforme o perfil novo.

    Nada é apagado: quem vira gestor tem as inscrições desativadas, e os
    pontos continuam no ledger. Se voltar a participante, as inscrições são
    reativadas e ele é inscrito nas campanhas publicadas que ainda não tinha.
    """
    from app.models.campanha import Campanha, Inscricao
    from app.models.enums import StatusCampanha
    from app.services import campanhas

    inscricoes = db.scalars(select(Inscricao).where(Inscricao.usuario_id == usuario.id)).all()
    # Campanha de teste é o contrário: só a gestão joga (permissoes.participa_da).
    de_teste = set(
        db.scalars(select(Campanha.id).where(Campanha.eh_teste.is_(True)))
    )
    if not usuario.participa:
        for inscricao in inscricoes:
            inscricao.ativa = inscricao.campanha_id in de_teste and usuario.administrativo
        db.flush()
        return

    for inscricao in inscricoes:
        inscricao.ativa = inscricao.campanha_id not in de_teste
    for campanha in db.scalars(
        select(Campanha).where(
            Campanha.status == StatusCampanha.PUBLICADA, Campanha.eh_teste.is_(False)
        )
    ):
        campanhas.inscrever(db, campanha, usuario)
    db.flush()


def alterar_perfil(
    db: Session, *, autor: Usuario, usuario: Usuario, perfil: PerfilUsuario
) -> PerfilUsuario:
    """Promove ou rebaixa uma conta. Devolve o perfil anterior.

    Ninguém altera o próprio perfil — nem o Superadmin —, e o último
    Superadmin ativo não pode ser rebaixado.
    """
    garantir_superadmin(autor)
    if usuario.id == autor.id:
        raise Conflito("Você não pode alterar o próprio perfil.")
    if usuario.perfil is perfil:
        raise Conflito(f"{usuario.nome_completo} já tem o perfil {ROTULO_PERFIL[perfil]}.")
    if perfil is not PerfilUsuario.ADMIN:
        garantir_nao_e_ultimo_admin(db, usuario, "rebaixar este usuário")

    anterior = usuario.perfil
    usuario.perfil = perfil
    _ajustar_inscricoes(db, usuario)
    return anterior


def bloquear(db: Session, *, autor: Usuario, usuario: Usuario) -> None:
    """Bloqueia o acesso. O cadastro e o histórico são preservados."""
    from app.services.autenticacao import revogar_todas

    garantir_superadmin(autor)
    if usuario.id == autor.id:
        raise Conflito("Você não pode bloquear a própria conta.")
    if not usuario.ativo:
        raise Conflito(f"O acesso de {usuario.nome_completo} já está bloqueado.")
    garantir_nao_e_ultimo_admin(db, usuario, "bloquear este usuário")

    usuario.ativo = False
    revogar_todas(db, usuario.id)


def desbloquear(db: Session, *, autor: Usuario, usuario: Usuario) -> None:
    garantir_superadmin(autor)
    if usuario.ativo:
        raise Conflito(f"O acesso de {usuario.nome_completo} não está bloqueado.")
    usuario.ativo = True
    # Desbloquear também zera o bloqueio temporário por tentativas de login.
    usuario.tentativas_login = 0
    usuario.bloqueado_ate = None


def participacao(db: Session, usuario: Usuario) -> dict[str, int]:
    """O que a pessoa já fez na jornada. Só os itens com registro aparecem.

    Excluir a conta apagaria tudo isto em cascata e mudaria o ranking; por
    isso a exclusão só vale para quem não tem nada aqui.
    """
    from app.models.gamificacao import ConquistaUsuario, ElegibilidadePremiacao
    from app.models.partida import Partida
    from app.models.pontuacao import HistoricoRanking, LancamentoPonto, RankingHomologado
    from app.models.resposta import ProgressoEstacao, Resposta, RespostaRevisao
    from app.models.sugestao import Sugestao

    itens = {
        "resposta(s)": Resposta,
        "revisão(ões) de resposta": RespostaRevisao,
        "sugestão(ões)": Sugestao,
        "lançamento(s) de pontos": LancamentoPonto,
        "partida(s)": Partida,
        "medalha(s)": ConquistaUsuario,
        "registro(s) no histórico do ranking": HistoricoRanking,
        "posição(ões) em ranking homologado": RankingHomologado,
        "registro(s) de elegibilidade a prêmio": ElegibilidadePremiacao,
    }
    contagem = {
        rotulo: db.scalar(select(func.count()).where(modelo.usuario_id == usuario.id)) or 0
        for rotulo, modelo in itens.items()
    }
    # Só abrir a estação cria o progresso, vazio. Como no painel da gestão,
    # isso não é participação; responder ou concluir é. A partida começada
    # já entra acima.
    contagem["estação(ões) com resposta"] = (
        db.scalar(
            select(func.count()).where(
                ProgressoEstacao.usuario_id == usuario.id,
                (ProgressoEstacao.questoes_respondidas > 0)
                | ProgressoEstacao.concluido_em.isnot(None),
            )
        )
        or 0
    )
    return {rotulo: total for rotulo, total in contagem.items() if total}


def excluir(db: Session, *, autor: Usuario, usuario: Usuario, matricula_confirmada: str) -> None:
    """Exclui uma conta que nunca participou.

    Nunca a própria conta nem um Superadmin (o principal fica protegido). Quem
    tem participação continua só com Bloquear: nada da jornada é apagado.
    Vão junto só itens sem valor próprio — inscrições, passaporte vazio,
    notificações, sessões e códigos. O histórico administrativo fica; os
    registros feitos por essa conta perdem o vínculo com o autor.
    """
    garantir_superadmin(autor)
    if usuario.id == autor.id:
        raise Conflito("Você não pode excluir a própria conta.")
    if usuario.perfil is PerfilUsuario.ADMIN:
        raise Conflito("Conta de Superadmin não pode ser excluída. Rebaixe antes, se for o caso.")
    if canonica(matricula_confirmada) != usuario.matricula:
        raise Conflito("Digite a matrícula da conta para confirmar a exclusão.")

    # Quem é o único responsável por uma campanha não sai sem passar o bastão:
    # sem responsável, a campanha não pode ser publicada.
    from app.models.campanha import Campanha, CampanhaGestor

    sozinho_em = [
        campanha.nome
        for campanha in db.scalars(
            select(Campanha)
            .join(CampanhaGestor, CampanhaGestor.campanha_id == Campanha.id)
            .where(CampanhaGestor.usuario_id == usuario.id)
        )
        if not db.scalar(
            select(func.count(CampanhaGestor.id)).where(
                CampanhaGestor.campanha_id == campanha.id,
                CampanhaGestor.usuario_id != usuario.id,
            )
        )
    ]
    if sozinho_em:
        raise Conflito(
            f"{usuario.nome_completo} é a única pessoa responsável pela campanha "
            f"{', '.join(sozinho_em)}. Outra pessoa da gestão precisa assumir antes (no "
            "detalhe da campanha, em “Pronta para publicar?”)."
        )

    feito = participacao(db, usuario)
    if feito:
        lista = ", ".join(f"{total} {rotulo}" for rotulo, total in feito.items())
        raise Conflito(
            f"{usuario.nome_completo} já participou da jornada ({lista}). Excluir apagaria "
            "esse histórico e mudaria o ranking. Use Bloquear."
        )

    db.delete(usuario)
    db.flush()


# --------------------------------------------------------------------------
# Codigos de ativacao
# --------------------------------------------------------------------------
def gerar_codigo(db: Session, usuario: Usuario, criado_por: Usuario) -> tuple[str, CodigoAtivacao]:
    """Gera um novo codigo de uso unico e invalida os anteriores.

    Devolve o codigo **em claro** junto com o registro. Esse e o unico momento
    em que o valor existe fora do hash.
    """
    agora = agora_utc()
    pendentes = db.scalars(
        select(CodigoAtivacao).where(
            CodigoAtivacao.usuario_id == usuario.id,
            CodigoAtivacao.usado_em.is_(None),
            CodigoAtivacao.invalidado_em.is_(None),
        )
    ).all()
    for pendente in pendentes:
        pendente.invalidado_em = agora

    codigo = gerar_codigo_ativacao()
    registro = CodigoAtivacao(
        usuario_id=usuario.id,
        codigo_hash=hash_opaco(normalizar_codigo(codigo)),
        expira_em=agora + timedelta(days=settings.codigo_ativacao_validade_dias),
        criado_por_id=criado_por.id,
        criado_em=agora,
    )
    db.add(registro)
    db.flush()
    return codigo, registro


def validar_codigo(db: Session, usuario: Usuario, codigo: str) -> CodigoAtivacao:
    """Confere um codigo de ativacao. Levanta erro generico se invalido."""
    registro = db.scalar(
        select(CodigoAtivacao).where(
            CodigoAtivacao.usuario_id == usuario.id,
            CodigoAtivacao.codigo_hash == hash_opaco(normalizar_codigo(codigo)),
        )
    )
    erro = Conflito("Código de ativação inválido, já utilizado ou expirado.")
    if registro is None or registro.usado_em is not None or registro.invalidado_em is not None:
        raise erro
    if garantir_utc(registro.expira_em) < agora_utc():
        raise erro
    return registro
