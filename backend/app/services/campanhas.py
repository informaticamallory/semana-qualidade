"""Regras de negócio de campanhas, estações e calendário.

Acesso: Superadmin e Gestor da Qualidade administram **todas** as campanhas.
O vínculo em ``campanha_gestores`` só indica o responsável; não restringe.

Participação: só o perfil participante é inscrito, faz a jornada e entra no
ranking e nos indicadores. Perfis de gestão são exclusivamente
administrativos. As duas regras são aplicadas aqui, no servidor.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.erros import Conflito, NaoEncontrado, SemPermissao
from app.core.tempo import FUSO_LOCAL, agora_utc, garantir_utc, para_local
from app.models.campanha import (
    Campanha,
    CampanhaGestor,
    DesafioDiario,
    Estacao,
    Inscricao,
    Passaporte,
)
from app.models.enums import (
    AtitudeEstacao,
    PerfilUsuario,
    StatusCampanha,
    StatusConteudo,
)
from app.models.questao import Questao
from app.models.usuario import Usuario

TOTAL_ESTACOES_JORNADA = 6


# --------------------------------------------------------------------------
# Visibilidade e autorização
# --------------------------------------------------------------------------
def consulta_visivel(usuario: Usuario) -> Select:
    """Consulta de campanhas que este usuário pode administrar.

    Perfis de gestão veem todas; o participante não administra nenhuma.
    """
    consulta = select(Campanha)
    if usuario.administrativo:
        return consulta
    return consulta.where(Campanha.id.is_(None))


def e_gestor(db: Session, campanha_id: int, usuario: Usuario) -> bool:
    """Superadmin e Gestor da Qualidade administram qualquer campanha."""
    return usuario.administrativo


def obter_para_gestao(db: Session, campanha_id: int, usuario: Usuario) -> Campanha:
    """Campanha que o usuário pode administrar, ou erro."""
    if not usuario.administrativo:
        raise SemPermissao("Esta área é exclusiva da gestão da qualidade.")
    campanha = db.get(Campanha, campanha_id)
    if campanha is None:
        raise NaoEncontrado("Campanha não encontrada.")
    return campanha


def consulta_participantes(campanha_id: int) -> Select:
    """Participantes da campanha: inscrição ativa e perfil de participante.

    É a base de ranking, indicadores, relatórios e elegibilidade. O filtro de
    perfil repete o que as inscrições já garantem, de propósito: uma
    inscrição antiga esquecida ativa não coloca um gestor no ranking.

    Na campanha de teste a regra se inverte (``permissoes.participa_da``):
    quem joga é a gestão, e nenhum colaborador conta.
    """
    return (
        select(Usuario)
        .join(Inscricao, Inscricao.usuario_id == Usuario.id)
        .join(Campanha, Campanha.id == Inscricao.campanha_id)
        .where(
            Inscricao.campanha_id == campanha_id,
            Inscricao.ativa.is_(True),
            or_(
                and_(
                    Campanha.eh_teste.is_(False),
                    Usuario.perfil == PerfilUsuario.COLABORADOR,
                ),
                and_(
                    Campanha.eh_teste.is_(True),
                    Usuario.perfil.in_((PerfilUsuario.ADMIN, PerfilUsuario.SGQ)),
                ),
            ),
        )
    )


def ids_participantes(campanha_id: int) -> Select:
    """Subconsulta com os ids de ``consulta_participantes``."""
    return consulta_participantes(campanha_id).with_only_columns(Usuario.id)


def garantir_editavel(campanha: Campanha, acao: str = "alterar") -> None:
    """Campanhas encerradas ou arquivadas viram histórico e não mudam mais."""
    if campanha.status in (StatusCampanha.ENCERRADA, StatusCampanha.ARQUIVADA):
        raise Conflito(
            f"Não é possível {acao}: a campanha está {campanha.status.value.lower()} "
            "e seu conteúdo é histórico."
        )
    if campanha.homologada:
        raise Conflito(
            f"Não é possível {acao}: o ranking desta campanha já foi homologado."
        )


# --------------------------------------------------------------------------
# Campanhas
# --------------------------------------------------------------------------
def criar_campanha(
    db: Session,
    *,
    autor: Usuario,
    nome: str,
    data_inicio: date,
    data_fim: date,
    **extras: object,
) -> Campanha:
    """Cria a campanha e vincula quem criou como gestor responsável (seção 3.2)."""
    if data_fim < data_inicio:
        raise Conflito("A data de encerramento não pode ser anterior à de início.")

    campanha = Campanha(
        nome=nome,
        data_inicio=data_inicio,
        data_fim=data_fim,
        status=StatusCampanha.RASCUNHO,
        criado_por_id=autor.id,
        **extras,
    )
    db.add(campanha)
    db.flush()

    vincular_gestor(db, campanha, autor, responsavel=True)
    return campanha


def vincular_gestor(
    db: Session, campanha: Campanha, usuario: Usuario, *, responsavel: bool = False
) -> CampanhaGestor:
    if usuario.perfil not in (PerfilUsuario.ADMIN, PerfilUsuario.SGQ):
        raise Conflito(
            f"{usuario.nome_completo} não tem perfil de gestão e não pode ser "
            "responsável por uma campanha."
        )

    existente = db.scalar(
        select(CampanhaGestor).where(
            CampanhaGestor.campanha_id == campanha.id,
            CampanhaGestor.usuario_id == usuario.id,
        )
    )
    if existente is not None:
        if responsavel and not existente.responsavel:
            existente.responsavel = True
        return existente

    vinculo = CampanhaGestor(
        campanha_id=campanha.id,
        usuario_id=usuario.id,
        responsavel=responsavel,
        criado_em=agora_utc(),
    )
    db.add(vinculo)
    db.flush()
    return vinculo


def desvincular_gestor(db: Session, campanha: Campanha, usuario_id: int) -> None:
    vinculo = db.scalar(
        select(CampanhaGestor).where(
            CampanhaGestor.campanha_id == campanha.id,
            CampanhaGestor.usuario_id == usuario_id,
        )
    )
    if vinculo is None:
        raise NaoEncontrado("Este usuário não é gestor da campanha.")

    restantes = db.scalar(
        select(func.count(CampanhaGestor.id)).where(
            CampanhaGestor.campanha_id == campanha.id,
            CampanhaGestor.usuario_id != usuario_id,
        )
    )
    if not restantes:
        raise Conflito(
            "Esta campanha ficaria sem gestor. Vincule outro gestor antes de remover este."
        )
    db.delete(vinculo)


# --------------------------------------------------------------------------
# Validação para publicação (seção 18.2)
# --------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Pendencia:
    campo: str
    mensagem: str


def pendencias_para_publicar(db: Session, campanha: Campanha) -> list[Pendencia]:
    """Lista o que falta para a campanha poder ser publicada.

    Lista vazia significa pronta. A checagem é a mesma usada no botão de
    publicar e na tela de conferência, para que não divirjam.
    """
    pendencias: list[Pendencia] = []

    if campanha.data_fim < campanha.data_inicio:
        pendencias.append(
            Pendencia("datas", "A data de encerramento é anterior à de início.")
        )

    if not db.scalar(
        select(func.count(CampanhaGestor.id)).where(CampanhaGestor.campanha_id == campanha.id)
    ):
        pendencias.append(Pendencia("gestores", "A campanha não tem nenhum gestor vinculado."))

    estacoes = list(
        db.scalars(
            select(Estacao)
            .where(Estacao.campanha_id == campanha.id, Estacao.ativa.is_(True))
            .order_by(Estacao.ordem)
        )
    )

    if not estacoes:
        pendencias.append(Pendencia("estacoes", "A campanha não tem nenhuma estação ativa."))
        return pendencias

    for estacao in estacoes:
        rotulo = f"Estação {estacao.ordem} ({estacao.nome})"

        desafio = db.scalar(select(DesafioDiario).where(DesafioDiario.estacao_id == estacao.id))
        if desafio is None:
            pendencias.append(
                Pendencia(f"estacao-{estacao.id}", f"{rotulo} não tem data de liberação.")
            )
        else:
            dia_liberacao = para_local(desafio.liberar_em).date()
            if not (campanha.data_inicio <= dia_liberacao <= campanha.data_fim):
                pendencias.append(
                    Pendencia(
                        f"estacao-{estacao.id}",
                        f"{rotulo} libera em {dia_liberacao:%d/%m/%Y}, fora do período da campanha.",
                    )
                )
            if desafio.encerrar_em is not None and garantir_utc(
                desafio.encerrar_em
            ) <= garantir_utc(desafio.liberar_em):
                pendencias.append(
                    Pendencia(
                        f"estacao-{estacao.id}",
                        f"{rotulo} encerra antes de ser liberada.",
                    )
                )

        publicadas = db.scalar(
            select(func.count(Questao.id)).where(
                Questao.estacao_id == estacao.id,
                Questao.status == StatusConteudo.PUBLICADA,
            )
        )
        # A estação MELHORAR tem a sugestão de melhoria como atividade
        # (seção 12): ela é válida mesmo sem nenhuma pergunta cadastrada.
        if not publicadas and estacao.atitude is not AtitudeEstacao.MELHORAR:
            pendencias.append(
                Pendencia(f"estacao-{estacao.id}", f"{rotulo} não tem perguntas publicadas.")
            )

        pendente_revisao = db.scalar(
            select(func.count(Questao.id)).where(
                Questao.estacao_id == estacao.id,
                Questao.status == StatusConteudo.PUBLICADA,
                Questao.revisar_sgq.is_(True),
            )
        )
        if pendente_revisao:
            pendencias.append(
                Pendencia(
                    f"estacao-{estacao.id}",
                    f"{rotulo} tem {pendente_revisao} pergunta(s) com gabarito aguardando "
                    "revisão do SGQ.",
                )
            )

    return pendencias


def publicar(db: Session, campanha: Campanha) -> list[Usuario]:
    """Publica a campanha e inscreve os colaboradores ativos.

    Devolve quem foi inscrito agora. Reexecutar é seguro: quem já tem inscrição
    é ignorado, graças à restrição única (campanha, usuário).
    """
    if campanha.status is StatusCampanha.PUBLICADA:
        raise Conflito("Esta campanha já está publicada.")
    garantir_editavel(campanha, "publicar")

    pendencias = pendencias_para_publicar(db, campanha)
    if pendencias:
        raise Conflito(
            "A campanha ainda não está pronta para publicação: "
            + " ".join(item.mensagem for item in pendencias)
        )

    campanha.status = StatusCampanha.PUBLICADA

    # O catálogo de medalhas nasce junto com a campanha publicada; o gestor
    # pode editá-lo depois.
    from app.services.conquistas import semear_catalogo

    semear_catalogo(db, campanha)

    return inscrever_ativos(db, campanha)


def encerrar(db: Session, campanha: Campanha) -> None:
    """Encerra a campanha. Passaportes e históricos seguem consultáveis."""
    if campanha.status is not StatusCampanha.PUBLICADA:
        raise Conflito("Somente uma campanha publicada pode ser encerrada.")
    campanha.status = StatusCampanha.ENCERRADA


def arquivar(db: Session, campanha: Campanha) -> None:
    """Tira a campanha de circulação, preservando todo o histórico.

    É o destino seguro de uma campanha que já teve participação e por isso não
    pode ser excluída.
    """
    if campanha.status is StatusCampanha.ARQUIVADA:
        raise Conflito("Esta campanha já está arquivada.")
    if campanha.status is StatusCampanha.PUBLICADA:
        raise Conflito(
            "Encerre a campanha antes de arquivá-la: ela ainda está recebendo participação."
        )
    campanha.status = StatusCampanha.ARQUIVADA


def registros_de_participacao(db: Session, campanha_id: int) -> dict[str, int]:
    """O que a exclusão apagaria e não pode ser recuperado.

    Só conta o que alguém produziu ao participar. Inscrições e passaportes
    vazios nascem sozinhos na publicação e não pesam aqui.
    """
    from app.models.gamificacao import ConquistaUsuario
    from app.models.pontuacao import LancamentoPonto, RankingHomologado
    from app.models.resposta import ProgressoEstacao, Resposta
    from app.models.sugestao import Sugestao

    def contar(modelo, *condicoes) -> int:  # noqa: ANN001
        return db.scalar(
            select(func.count()).select_from(modelo).where(
                modelo.campanha_id == campanha_id, *condicoes
            )
        ) or 0

    # As chaves são o texto mostrado ao gestor ("4 respostas", "1 sugestões"...).
    return {
        "respostas": contar(Resposta),
        "sugestões": contar(Sugestao),
        "lançamentos de pontos": contar(LancamentoPonto),
        "medalhas": contar(ConquistaUsuario),
        "estações iniciadas": contar(
            ProgressoEstacao, ProgressoEstacao.iniciado_em.isnot(None)
        ),
        "posições no ranking homologado": contar(RankingHomologado),
    }


def excluir(db: Session, campanha: Campanha) -> list[str]:
    """Exclui definitivamente uma campanha **sem participação**.

    Com qualquer resposta, sugestão, ponto, medalha ou estação iniciada, a
    exclusão é recusada e a campanha deve ser arquivada. Uma campanha
    publicada também é recusada: primeiro é preciso encerrá-la ou devolvê-la
    ao rascunho, para que ninguém apague por engano a campanha em andamento.

    Devolve os arquivos de imagem das perguntas, para o chamador apagar do
    disco depois do commit — os que outras campanhas não usem.
    """
    from app.models.questao import Alternativa

    if campanha.status is StatusCampanha.PUBLICADA:
        raise Conflito(
            "Esta campanha está publicada. Encerre-a ou devolva-a ao rascunho antes de excluir."
        )

    registros = {nome: total for nome, total in registros_de_participacao(db, campanha.id).items() if total}
    if registros:
        detalhe = ", ".join(f"{total} {nome}" for nome, total in registros.items())
        raise Conflito(
            "Esta campanha já tem participação registrada "
            f"({detalhe}) e não pode ser excluída. Arquive-a para tirá-la de "
            "circulação sem perder respostas, pontuações e históricos."
        )

    caminhos = set(
        db.scalars(
            select(Questao.imagem_path).where(
                Questao.campanha_id == campanha.id, Questao.imagem_path.isnot(None)
            )
        )
    )
    caminhos |= set(
        db.scalars(
            select(Alternativa.imagem_path)
            .join(Questao, Questao.id == Alternativa.questao_id)
            .where(Questao.campanha_id == campanha.id, Alternativa.imagem_path.isnot(None))
        )
    )

    db.delete(campanha)
    db.flush()
    return sorted(caminhos)


def arquivos_sem_uso(db: Session, caminhos: list[str]) -> list[str]:
    """Dos caminhos informados, os que nenhuma pergunta ou alternativa usa."""
    from app.models.questao import Alternativa

    livres: list[str] = []
    for caminho in caminhos:
        em_questao = db.scalar(
            select(func.count(Questao.id)).where(Questao.imagem_path == caminho)
        )
        em_alternativa = db.scalar(
            select(func.count(Alternativa.id)).where(Alternativa.imagem_path == caminho)
        )
        if not em_questao and not em_alternativa:
            livres.append(caminho)
    return livres


def reabrir(db: Session, campanha: Campanha) -> None:
    """Devolve a campanha ao rascunho, enquanto não houver homologação."""
    if campanha.status is not StatusCampanha.PUBLICADA:
        raise Conflito("Somente uma campanha publicada pode voltar para rascunho.")
    if campanha.homologada:
        raise Conflito("O ranking já foi homologado: a campanha não pode voltar ao rascunho.")
    campanha.status = StatusCampanha.RASCUNHO


# --------------------------------------------------------------------------
# Inscrições e passaportes
# --------------------------------------------------------------------------
def inscrever(db: Session, campanha: Campanha, usuario: Usuario) -> Inscricao:
    """Inscreve um participante e cria seu passaporte (um por campanha)."""
    from app.services.permissoes import participa_da

    if not participa_da(usuario, campanha):
        if campanha.eh_teste:
            raise Conflito(
                f"{usuario.nome_completo} não é da gestão: a campanha de teste é só "
                "para a gestão ensaiar."
            )
        raise Conflito(
            f"{usuario.nome_completo} tem perfil de gestão e não participa da campanha."
        )
    inscricao = db.scalar(
        select(Inscricao).where(
            Inscricao.campanha_id == campanha.id, Inscricao.usuario_id == usuario.id
        )
    )
    if inscricao is None:
        inscricao = Inscricao(
            campanha_id=campanha.id,
            usuario_id=usuario.id,
            ativa=True,
            criado_em=agora_utc(),
        )
        db.add(inscricao)

    passaporte = db.scalar(
        select(Passaporte).where(
            Passaporte.campanha_id == campanha.id, Passaporte.usuario_id == usuario.id
        )
    )
    if passaporte is None:
        db.add(
            Passaporte(
                campanha_id=campanha.id,
                usuario_id=usuario.id,
                criado_em=agora_utc(),
            )
        )

    db.flush()
    return inscricao


def inscrever_ativos(db: Session, campanha: Campanha) -> list[Usuario]:
    """Inscreve os participantes ativos que ainda não estão na campanha.

    Superadmin e gestores ficam de fora: são perfis administrativos. Na
    campanha de teste é o contrário: entram só eles.
    """
    perfis = (
        (PerfilUsuario.ADMIN, PerfilUsuario.SGQ)
        if campanha.eh_teste
        else (PerfilUsuario.COLABORADOR,)
    )
    ja_inscritos = select(Inscricao.usuario_id).where(Inscricao.campanha_id == campanha.id)
    novos = list(
        db.scalars(
            select(Usuario).where(
                Usuario.ativo.is_(True),
                Usuario.perfil.in_(perfis),
                Usuario.id.not_in(ja_inscritos),
            )
        )
    )
    for usuario in novos:
        inscrever(db, campanha, usuario)
    return novos


def inscrever_gestor_nas_publicadas(db: Session, usuario: Usuario) -> bool:
    """Inscrição e passaporte do Gestor da Qualidade nas campanhas reais.

    Acontece quando ele entra no modo colaborador, e não na publicação: só
    quem quer jogar ganha passaporte. Reativa a inscrição que a troca de
    perfil desligou. Devolve se algo mudou. Ninguém o vê nos números: eles
    contam só o perfil participante (``consulta_participantes``).
    """
    if not usuario.pode_modo_colaborador:
        return False
    mudou = False
    for campanha in db.scalars(
        select(Campanha).where(
            Campanha.status == StatusCampanha.PUBLICADA, Campanha.eh_teste.is_(False)
        )
    ):
        inscricao = db.scalar(
            select(Inscricao).where(
                Inscricao.campanha_id == campanha.id, Inscricao.usuario_id == usuario.id
            )
        )
        if inscricao is not None and inscricao.ativa:
            continue
        inscrever(db, campanha, usuario).ativa = True
        mudou = True
    if mudou:
        db.flush()
    return mudou


def campanha_do_participante(db: Session, usuario: Usuario) -> Campanha | None:
    """Campanha publicada em que o participante está inscrito.

    Havendo mais de uma, devolve a que começou mais recentemente. O
    colaborador nunca cai numa campanha de teste. A gestão só cai nela, a não
    ser o Gestor da Qualidade no modo colaborador, que joga a campanha real.
    """
    if usuario.participa or usuario.modo_colaborador:
        de_teste = False
    elif usuario.administrativo:
        de_teste = True
    else:
        return None
    return db.scalar(
        select(Campanha)
        .join(Inscricao, Inscricao.campanha_id == Campanha.id)
        .where(
            Inscricao.usuario_id == usuario.id,
            Inscricao.ativa.is_(True),
            Campanha.status == StatusCampanha.PUBLICADA,
            Campanha.eh_teste.is_(de_teste),
        )
        .order_by(Campanha.data_inicio.desc(), Campanha.id.desc())
    )


def campanha_de_teste_aberta(db: Session) -> Campanha | None:
    """A campanha de teste publicada mais recente, se houver."""
    return db.scalar(
        select(Campanha)
        .where(Campanha.eh_teste.is_(True), Campanha.status == StatusCampanha.PUBLICADA)
        .order_by(Campanha.id.desc())
    )


def entrar_no_teste(db: Session, usuario: Usuario) -> Campanha | None:
    """Inscreve a conta de gestão na campanha de teste aberta, se faltar.

    O teste inscreve a gestão ativa quando é criado; quem virou gestor depois
    entra aqui, na primeira vez que abre a jornada do teste.
    """
    if not usuario.administrativo or not usuario.ativo:
        return None
    teste = campanha_de_teste_aberta(db)
    if teste is None:
        return None
    inscrever(db, teste, usuario)
    return teste


# --------------------------------------------------------------------------
# Estações e calendário
# --------------------------------------------------------------------------
def listar_estacoes(db: Session, campanha_id: int) -> list[Estacao]:
    return list(
        db.scalars(
            select(Estacao).where(Estacao.campanha_id == campanha_id).order_by(Estacao.ordem)
        )
    )


def obter_estacao(db: Session, campanha: Campanha, estacao_id: int) -> Estacao:
    estacao = db.get(Estacao, estacao_id)
    if estacao is None or estacao.campanha_id != campanha.id:
        raise NaoEncontrado("Estação não encontrada nesta campanha.")
    return estacao


def proxima_ordem(db: Session, campanha_id: int) -> int:
    maior = db.scalar(
        select(func.max(Estacao.ordem)).where(Estacao.campanha_id == campanha_id)
    )
    return (maior or 0) + 1


def definir_desafio(
    db: Session,
    estacao: Estacao,
    *,
    dia: int,
    liberar_em: datetime,
    encerrar_em: datetime | None = None,
    **extras: object,
) -> DesafioDiario:
    """Cria ou atualiza a programação de liberação da estação."""
    if encerrar_em is not None and garantir_utc(encerrar_em) <= garantir_utc(liberar_em):
        raise Conflito("O encerramento precisa ser posterior à liberação.")

    desafio = db.scalar(select(DesafioDiario).where(DesafioDiario.estacao_id == estacao.id))
    if desafio is None:
        desafio = DesafioDiario(
            estacao_id=estacao.id,
            campanha_id=estacao.campanha_id,
            dia=dia,
            liberar_em=liberar_em,
            encerrar_em=encerrar_em,
            **extras,
        )
        db.add(desafio)
    else:
        # Uma nova data de liberação é um novo plano: desfaz o bloqueio pela
        # gestão, e a estação abre na data nova. Salvar o calendário com a
        # mesma data (para mudar o encerramento, por exemplo) mantém o bloqueio.
        if desafio.bloqueado_manualmente_em is not None and garantir_utc(
            liberar_em
        ) != garantir_utc(desafio.liberar_em):
            desafio.bloqueado_manualmente_em = None
        desafio.dia = dia
        desafio.liberar_em = liberar_em
        desafio.encerrar_em = encerrar_em
        for campo, valor in extras.items():
            setattr(desafio, campo, valor)

    db.flush()
    return desafio


# As seis estações da Semana da Qualidade #SDQ26, com os nomes e o calendário
# do Diário de Bordo aprovado (dossiê, seções 3 e 5): segunda a estação 1,
# terça as estações 2 e 3, quarta as 4 e 5, quinta a 6 e sexta o encerramento.
# "dia" é contado a partir do início da campanha. Ficam aqui, e não no comando
# de servidor, porque a tela também as cria: sem isso, uma campanha criada
# pela interface nascia sem estações e o gestor não tinha onde vincular
# perguntas.
ESTACOES_PADRAO: tuple[dict[str, str | int], ...] = (
    {
        "ordem": 1,
        "dia": 1,
        "nome": "Olhar de Qualidade",
        "atitude": "PERCEBER",
        "icone": "eye",
        "descricao": "Encontre as situações fora do padrão na fábrica ou no escritório.",
        "mensagem_educativa": "Qualidade começa quando alguém percebe.",
    },
    {
        "ordem": 2,
        "dia": 2,
        "nome": "Jeito Certo de Fazer",
        "atitude": "FAZER",
        "icone": "clipboard-check",
        "descricao": "Dez situações do dia a dia: qual é o jeito certo de fazer?",
        "mensagem_educativa": "Fazer certo da primeira vez é seguir o padrão.",
    },
    {
        "ordem": 3,
        "dia": 2,
        "nome": "Caminhos da Decisão",
        "atitude": "DECIDIR",
        "icone": "check-circle",
        "descricao": "O erro que ninguém viu: qual caminho você escolhe?",
        "mensagem_educativa": "Qualidade também está nas decisões que tomamos.",
    },
    {
        "ordem": 4,
        "dia": 3,
        "nome": "Contra o Relógio",
        "atitude": "AGIR",
        "icone": "wrench",
        "descricao": "Um problema apareceu: coloque as ações na ordem certa, rápido.",
        "mensagem_educativa": (
            "Problemas não melhoram quando são escondidos. Qualidade exige atitude."
        ),
    },
    {
        "ordem": 5,
        "dia": 3,
        "nome": "Fato ou Achismo?",
        "atitude": "AVALIAR",
        "icone": "trending-up",
        "descricao": "Separe fatos e dados de impressões.",
        "mensagem_educativa": "Decisão boa se apoia em fato, não em achismo.",
    },
    {
        "ordem": 6,
        "dia": 4,
        "nome": "Melhoria em Cadeia",
        "atitude": "MELHORAR",
        "icone": "lightbulb",
        "descricao": "Encontre a causa do problema e mande a sua Ideia que Vale.",
        "mensagem_educativa": "Quem vive o processo também pode ajudar a melhorá-lo.",
    },
)
# Segunda a sexta: a sexta é o encerramento, sem estação nova.
DIAS_DA_SEMANA_SDQ26 = 5


def criar_estacoes_padrao(db: Session, campanha: Campanha, horario: time) -> list[Estacao]:
    """Cria as seis estações e programa cada uma no seu dia do Diário de Bordo.

    Só vale para campanha sem estações: completar uma jornada parcial
    duplicaria ordens e atitudes. Nenhuma data fica fixa no código (seção 8.2):
    o dia vem do início da campanha e tudo pode ser editado depois.
    """
    existentes = db.scalar(
        select(func.count(Estacao.id)).where(Estacao.campanha_id == campanha.id)
    )
    if existentes:
        raise Conflito(
            "Esta campanha já tem estações. Adicione as que faltam uma a uma."
        )

    criadas: list[Estacao] = []
    for modelo in ESTACOES_PADRAO:
        estacao = Estacao(
            campanha_id=campanha.id,
            ordem=int(modelo["ordem"]),
            nome=str(modelo["nome"]),
            atitude=AtitudeEstacao(modelo["atitude"]),
            descricao=str(modelo["descricao"]),
            mensagem_educativa=str(modelo["mensagem_educativa"]),
            icone=str(modelo["icone"]),
            ativa=True,
        )
        db.add(estacao)
        db.flush()

        dia = int(modelo["dia"])
        dia_local = campanha.data_inicio + timedelta(days=dia - 1)
        liberar_em = datetime.combine(dia_local, horario, tzinfo=FUSO_LOCAL)
        definir_desafio(
            db,
            estacao,
            dia=dia,
            liberar_em=liberar_em.astimezone(UTC),
            encerrar_em=None,
            mensagem_apresentacao=estacao.descricao,
            feedback_educativo=estacao.mensagem_educativa,
        )
        criadas.append(estacao)
    return criadas


def liberar_manualmente(db: Session, desafio: DesafioDiario) -> DesafioDiario:
    """Abre o desafio agora (seção 8.1).

    Serve a dois casos: antecipar um desafio ainda programado para o futuro, e
    reabrir um desafio bloqueado pela gestão. Nos dois, o atraso nunca começa
    antes do dia programado (ver ``calendario.inicio_do_prazo``).
    """
    from app.services import calendario

    agora = agora_utc()
    if calendario.esta_liberado(desafio, agora):
        raise Conflito("Este desafio já está liberado.")
    desafio.bloqueado_manualmente_em = None
    desafio.liberado_manualmente_em = agora
    db.flush()
    return desafio


def bloquear_manualmente(db: Session, desafio: DesafioDiario) -> str:
    """Fecha um desafio liberado. Devolve como ele volta a abrir.

    * Liberado antes da hora e com o dia programado ainda por vir: desfaz a
      antecipação — o desafio volta a abrir sozinho no dia programado.
    * Liberado pela própria data (ou reaberto): fica fechado até alguém usar
      "Liberar agora" ou programar uma nova data de liberação.

    Respostas já enviadas, pontos e progresso ficam como estão.
    """
    from app.services import calendario

    agora = agora_utc()
    if not calendario.esta_liberado(desafio, agora):
        raise Conflito("Este desafio já está bloqueado.")

    if garantir_utc(desafio.liberar_em) > agora:
        desafio.liberado_manualmente_em = None
        db.flush()
        return "PROGRAMADO"

    desafio.liberado_manualmente_em = None
    desafio.bloqueado_manualmente_em = agora
    db.flush()
    return "SUSPENSO"
