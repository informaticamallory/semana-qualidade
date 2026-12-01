"""Permissões de cada perfil e a regra de quem participa da jornada.

As permissões são **derivadas do perfil**: não há concessão individual. Conceder
ou retirar permissões administrativas é trocar o perfil da conta, o que só o
Superadmin faz. Este catálogo é a lista que a tela de administração mostra; a
verificação de fato acontece nas dependências de ``app.api.deps``.
"""

from __future__ import annotations

from app.core.erros import Conflito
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

MENSAGEM_GESTAO_NAO_PARTICIPA = (
    "Perfis de gestão acompanham a campanha, mas não participam: não respondem "
    "desafios, não pontuam e não aparecem no ranking."
)


def permissoes(perfil: PerfilUsuario) -> list[str]:
    return list(PERMISSOES_POR_PERFIL[perfil])


def garantir_participante(usuario: Usuario, acao: str | None = None) -> None:
    """Recusa pontos, medalhas e respostas para perfis administrativos."""
    if usuario.participa:
        return
    if acao is None:
        raise Conflito(MENSAGEM_GESTAO_NAO_PARTICIPA)
    raise Conflito(
        f"Não é possível {acao}: {usuario.nome_completo} tem perfil de gestão "
        "e não participa da campanha."
    )
