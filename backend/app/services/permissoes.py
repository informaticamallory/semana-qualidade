"""Permissões de cada perfil e a regra de quem participa da jornada.

As permissões são **derivadas do perfil**. Conceder ou retirar permissões
administrativas é trocar o perfil da conta, o que só o Superadmin faz. A única
concessão individual é o avaliador de ideias (``PERMISSAO_AVALIAR_IDEIAS``),
que não é administrativa. Este catálogo é a lista que a tela de administração mostra; a
verificação de fato acontece nas dependências de ``app.api.deps``.
"""

from __future__ import annotations

from app.core.erros import Conflito
from app.models.campanha import Campanha
from app.models.enums import PerfilUsuario
from app.models.usuario import Usuario

# Códigos estáveis; os rótulos de exibição ficam no frontend.
PERMISSOES_GESTAO: tuple[str, ...] = (
    "GERIR_CAMPANHAS",
    "GERIR_QUESTOES",
    "PROGRAMAR_DESAFIOS",
    "AVALIAR_RESPOSTAS",
    "ACOMPANHAR_RESULTADOS",
    "CONSULTAR_RANKING",
    "CONFIGURAR_RANKING",
)

PERMISSOES_POR_PERFIL: dict[PerfilUsuario, tuple[str, ...]] = {
    PerfilUsuario.ADMIN: (
        "ADMINISTRAR_USUARIOS",
        "ALTERAR_PERFIS",
        "BLOQUEAR_CONTAS",
        "CONSULTAR_HISTORICO",
        "CONFIGURACOES_GERAIS",
        *PERMISSOES_GESTAO,
    ),
    PerfilUsuario.SGQ: PERMISSOES_GESTAO,
    PerfilUsuario.COLABORADOR: (
        "PARTICIPAR_JORNADA",
        "ACUMULAR_PONTOS",
        "CONSULTAR_RANKING",
    ),
}

# A única permissão que não vem do perfil: o Superadmin liga no participante
# (``Usuario.avalia_ideias``). Ele continua participante e ganha só a nota da
# Ideia que Vale; as regras ficam em ``services.sugestoes``.
PERMISSAO_AVALIAR_IDEIAS = "AVALIAR_IDEIAS"

MENSAGEM_GESTAO_NAO_PARTICIPA = (
    "Perfis de gestão acompanham a campanha, mas não participam: não respondem "
    "desafios, não pontuam e não aparecem no ranking."
)


def permissoes(perfil: PerfilUsuario) -> list[str]:
    return list(PERMISSOES_POR_PERFIL[perfil])


def participa_da(usuario: Usuario, campanha: Campanha) -> bool:
    """Quem joga esta campanha.

    Na campanha real, o participante e o Gestor da Qualidade enquanto joga no
    modo colaborador. O gestor joga só para ter o próprio passaporte: ranking,
    indicadores, relatórios e premiação contam apenas o perfil participante
    (``campanhas.consulta_participantes``). Na campanha de teste é o
    contrário: só a gestão joga, para ensaiar antes de liberar, e nenhum
    colaborador entra nela.

    ``modo_colaborador`` só é ligado em quem faz a requisição
    (``deps.usuario_atual``). Quando outra pessoa avalia, ajusta ou premia um
    gestor, ele é lido do banco sem o modo e continua recusado: as respostas
    abertas e as ideias dele não recebem nota, e ninguém lança pontos para ele.
    """
    if campanha.eh_teste:
        return usuario.administrativo and usuario.ativo
    return usuario.participa or usuario.modo_colaborador


def garantir_participante(
    usuario: Usuario, acao: str | None = None, campanha: Campanha | None = None
) -> None:
    """Recusa pontos, medalhas e respostas para perfis administrativos.

    Com a campanha informada e sendo de teste, vale a regra invertida de
    ``participa_da``: a gestão joga, o colaborador não.
    """
    if campanha is not None and campanha.eh_teste:
        if participa_da(usuario, campanha):
            return
        raise Conflito(
            f"Não é possível {acao or 'continuar'}: a campanha de teste é só da gestão."
        )
    if usuario.participa:
        return
    if campanha is not None and participa_da(usuario, campanha):
        # Gestor da Qualidade no modo colaborador: os pontos ficam só no
        # passaporte dele; nenhum número da gestão os soma.
        return
    if acao is None:
        raise Conflito(MENSAGEM_GESTAO_NAO_PARTICIPA)
    raise Conflito(
        f"Não é possível {acao}: {usuario.nome_completo} tem perfil de gestão "
        "e não participa da campanha."
    )
