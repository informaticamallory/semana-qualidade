"""Comandos administrativos executados no servidor.

Uso:
    python -m app.cli criar-admin
    python -m app.cli seed-basico
    python -m app.cli carregar-base-rh arquivo.csv [--simular]
    python -m app.cli limpar-base-rh
    python -m app.cli listar-admins
    python -m app.cli criar-campanha-2026
    python -m app.cli carregar-estacoes-sdq26 --campanha ID

Nenhuma credencial fica no codigo: a senha e sempre digitada no terminal
(secao 3.1).
"""

from __future__ import annotations

import sys
from datetime import date, time, timedelta
from decimal import Decimal
from pathlib import Path

import typer
from sqlalchemy import select

from app.core.erros import Conflito
from app.core.matricula import canonica
from app.core.seguranca import gerar_hash_senha, validar_forca_senha
from app.core.tempo import agora_utc
from app.db.session import SessionLocal
from app.models.enums import PerfilUsuario, PoliticaAtraso
from app.models.organizacao import Setor, Turno
from app.models.usuario import Usuario
from app.services import auditoria, campanhas, conquistas
from app.services import usuarios as servico

app = typer.Typer(help="Administração da Jornada da Qualidade", no_args_is_help=True)

SETORES_PADRAO = [
    "Produção",
    "Qualidade",
    "Manutenção",
    "Logística",
    "Engenharia",
    "Suprimentos",
    "Comercial",
    "Administrativo",
    "Recursos Humanos",
    "Segurança do Trabalho",
]

# Os turnos da Mallory (decisão do cliente): o expediente administrativo
# entra como "Comercial".
TURNOS_PADRAO = ["1º Turno", "2º Turno", "3º Turno", "Comercial"]

@app.command("criar-admin")
def criar_admin(
    matricula: str = typer.Option(..., prompt="Matricula (RE)", help="RE do administrador"),
    nome: str = typer.Option(..., prompt="Nome completo"),
    senha: str = typer.Option(
        ..., prompt="Senha", hide_input=True, confirmation_prompt="Confirme a senha"
    ),
) -> None:
    """Cria o primeiro administrador, ou promove um cadastro existente."""
    problemas = validar_forca_senha(senha)
    if problemas:
        for problema in problemas:
            typer.secho(f"  - {problema}", fg=typer.colors.RED)
        raise typer.Exit(code=1)

    matricula_limpa = canonica(matricula)
    if not matricula_limpa.isalnum():
        typer.secho("A matrícula deve conter apenas letras e números.", fg=typer.colors.RED)
        raise typer.Exit(code=1)

    with SessionLocal() as db:
        usuario = servico.buscar_por_matricula(db, matricula_limpa)

        if usuario is None:
            usuario = Usuario(
                matricula=matricula_limpa,
                nome_completo=" ".join(nome.split()),
                perfil=PerfilUsuario.ADMIN,
                ativo=True,
            )
            db.add(usuario)
            acao = "ADMIN_CRIADO"
            resumo = "Administrador criado"
        else:
            confirmar = typer.confirm(
                f"Já existe o cadastro {usuario.matricula} ({usuario.nome_completo}). "
                "Promover a administrador e redefinir a senha?"
            )
            if not confirmar:
                typer.secho("Operação cancelada.", fg=typer.colors.YELLOW)
                raise typer.Exit(code=1)
            usuario.perfil = PerfilUsuario.ADMIN
            usuario.ativo = True
            acao = "ADMIN_PROMOVIDO"
            resumo = "Cadastro promovido a administrador"

        usuario.senha_hash = gerar_hash_senha(senha)
        usuario.senha_definida_em = agora_utc()
        usuario.tentativas_login = 0
        usuario.bloqueado_ate = None
        db.flush()

        auditoria.registrar(
            db,
            acao=acao,
            entidade="usuarios",
            entidade_id=usuario.id,
            usuario_id=usuario.id,
            descricao="Executado pelo comando de administracao no servidor.",
        )
        db.commit()

        typer.secho(f"{resumo}: {usuario.matricula} - {usuario.nome_completo}", fg=typer.colors.GREEN)


@app.command("seed-basico")
def seed_basico() -> None:
    """Cadastra setores e turnos padrao, sem duplicar o que ja existe."""
    with SessionLocal() as db:
        criados_setores = 0
        for nome in SETORES_PADRAO:
            if db.scalar(select(Setor).where(Setor.nome == nome)) is None:
                db.add(Setor(nome=nome, ativo=True))
                criados_setores += 1

        criados_turnos = 0
        for nome in TURNOS_PADRAO:
            if db.scalar(select(Turno).where(Turno.nome == nome)) is None:
                db.add(Turno(nome=nome, ativo=True))
                criados_turnos += 1

        db.commit()

    typer.secho(
        f"Setores criados: {criados_setores} | Turnos criados: {criados_turnos}",
        fg=typer.colors.GREEN,
    )


@app.command("carregar-base-rh")
def carregar_base_rh(
    arquivo: Path = typer.Argument(
        ..., exists=True, dir_okay=False, readable=True, help="CSV exportado pelo RH"
    ),
    simular: bool = typer.Option(
        False, "--simular", help="Confere o arquivo e mostra o resultado, sem gravar"
    ),
    criar_faltantes: bool = typer.Option(
        False, "--criar-faltantes", help="Cria setores e turnos que ainda não existem"
    ),
    desativar_ausentes: bool = typer.Option(
        False,
        "--desativar-ausentes",
        help="Carga completa: quem não está no arquivo deixa de poder criar cadastro",
    ),
) -> None:
    """Carrega a base de colaboradores do RH para o primeiro acesso.

    Colunas: matricula; nome; setor; turno; data_nascimento; cpf (o turno pode
    ficar vazio). A data de nascimento e o CPF não são gravados: o comando
    guarda só o código de conferência e descarta o resto. Apague o arquivo
    depois da carga.
    """
    from app.services import base_rh

    with SessionLocal() as db:
        try:
            linhas = base_rh.ler_arquivo(arquivo)
            typer.echo(f"{len(linhas)} linha(s) lida(s). Gerando os códigos de conferência…")

            def progresso(feitas: int, total: int) -> None:
                if feitas == total or feitas % 200 == 0:
                    typer.echo(f"  {feitas}/{total}")

            resumo = base_rh.carregar(
                db,
                linhas,
                criar_faltantes=criar_faltantes,
                desativar_ausentes=desativar_ausentes,
                ao_progresso=progresso,
            )
        except Conflito as falha:
            db.rollback()
            typer.secho(str(falha.detail), fg=typer.colors.RED)
            raise typer.Exit(code=1) from None

        typer.echo(
            f"Novos: {resumo.novos} | Atualizados: {resumo.atualizados} | "
            f"Desativados: {resumo.desativados}"
        )
        for item in resumo.criados:
            typer.echo(f"  criado: {item}")

        if simular:
            db.rollback()
            typer.secho("Simulação: nada foi gravado.", fg=typer.colors.YELLOW)
            return

        auditoria.registrar(
            db,
            acao="BASE_RH_CARREGADA",
            entidade="base_colaboradores",
            descricao=(
                f"Carga pelo comando no servidor: {resumo.novos} novo(s), "
                f"{resumo.atualizados} atualizado(s), {resumo.desativados} desativado(s)."
            ),
        )
        db.commit()

    typer.secho(
        "Base carregada. Apague o arquivo do RH: ele tem data de nascimento e CPF.",
        fg=typer.colors.GREEN,
    )


@app.command("limpar-base-rh")
def limpar_base_rh(
    confirmar: bool = typer.Option(
        False, "--sim", help="Confirma sem perguntar"
    ),
) -> None:
    """Apaga a base do RH (fim da campanha). Quem já tem senha continua entrando."""
    from app.services import base_rh

    if not confirmar and not typer.confirm(
        "Apagar toda a base de colaboradores do RH? Novos primeiros acessos deixam de funcionar."
    ):
        typer.secho("Operação cancelada.", fg=typer.colors.YELLOW)
        raise typer.Exit(code=1)

    with SessionLocal() as db:
        total = base_rh.limpar(db)
        auditoria.registrar(
            db,
            acao="BASE_RH_LIMPA",
            entidade="base_colaboradores",
            descricao=f"Base do RH apagada pelo comando no servidor ({total} registro(s)).",
        )
        db.commit()

    typer.secho(f"Base do RH apagada: {total} registro(s).", fg=typer.colors.GREEN)


@app.command("carregar-estacoes-sdq26")
def carregar_estacoes_sdq26(
    campanha_id: int = typer.Option(..., "--campanha", help="Id da campanha (rascunho)"),
) -> None:
    """Carrega o conteúdo das estações da SDQ26 (pacote aprovado pelo cliente).

    Só preenche estações vazias: o que já foi cadastrado não é alterado. As
    perguntas entram publicadas, mas a campanha segue em rascunho até a
    gestão conferir tudo em "Testar como colaborador" e publicar.
    """
    from app.models.campanha import Campanha
    from app.models.enums import StatusCampanha
    from app.services import conteudo_sdq26

    with SessionLocal() as db:
        campanha = db.get(Campanha, campanha_id)
        if campanha is None:
            typer.secho(f"Campanha {campanha_id} não encontrada.", fg=typer.colors.RED)
            raise typer.Exit(code=1)
        if campanha.status is not StatusCampanha.RASCUNHO:
            typer.secho(
                "A carga só é feita em campanha em rascunho: conteúdo de campanha publicada "
                "já pode ter respostas.",
                fg=typer.colors.RED,
            )
            raise typer.Exit(code=1)

        resultado = conteudo_sdq26.carregar_estacoes(db, campanha)
        for estacao, total in resultado.criadas.items():
            typer.echo(f"  {estacao}: {total} item(ns) carregado(s)")
        for estacao, motivo in resultado.puladas.items():
            typer.secho(f"  {estacao}: pulada ({motivo})", fg=typer.colors.YELLOW)

        auditoria.registrar(
            db,
            acao="CONTEUDO_SDQ26_CARREGADO",
            entidade="campanhas",
            entidade_id=campanha.id,
            campanha_id=campanha.id,
            descricao=(
                f"Carga pelo comando no servidor: {len(resultado.criadas)} estação(ões) "
                "preenchida(s)."
            ),
        )
        db.commit()

    typer.secho("Conteúdo carregado.", fg=typer.colors.GREEN)


@app.command("atualizar-jogo-sdq26")
def atualizar_jogo_sdq26(
    campanha_id: int = typer.Option(..., "--campanha", help="Id da campanha"),
    atitude: str = typer.Option(
        ..., "--atitude", help="PERCEBER, DECIDIR, AGIR ou MELHORAR"
    ),
) -> None:
    """Troca o conteúdo de uma estação-jogo pela versão atual do pacote.

    Serve para campanha já publicada, quando o jogo foi revisado antes de
    abrir. Recusa se alguém já tem partida ou resposta na estação.
    """
    from app.core.erros import ErroDominio
    from app.models.campanha import Campanha
    from app.models.enums import AtitudeEstacao
    from app.services import conteudo_sdq26

    try:
        escolhida = AtitudeEstacao(atitude.strip().upper())
    except ValueError:
        typer.secho(f"Atitude inválida: {atitude}.", fg=typer.colors.RED)
        raise typer.Exit(code=1) from None

    with SessionLocal() as db:
        campanha = db.get(Campanha, campanha_id)
        if campanha is None:
            typer.secho(f"Campanha {campanha_id} não encontrada.", fg=typer.colors.RED)
            raise typer.Exit(code=1)
        try:
            troca = conteudo_sdq26.atualizar_jogo(db, campanha, escolhida)
        except ErroDominio as erro:
            db.rollback()
            typer.secho(str(erro.detail), fg=typer.colors.RED)
            raise typer.Exit(code=1) from None

        auditoria.registrar(
            db,
            acao="JOGO_SDQ26_ATUALIZADO",
            entidade="campanhas",
            entidade_id=campanha.id,
            campanha_id=campanha.id,
            descricao=(
                f"Jogo da estação {troca.estacao} trocado pela versão atual do pacote, "
                "pelo comando no servidor."
            ),
            dados_anteriores={"cartas": troca.cartas_antes},
            dados_novos={"cartas": troca.cartas_depois},
        )
        db.commit()

    unidade = "caso(s)" if escolhida is AtitudeEstacao.MELHORAR else "cartas"
    typer.secho(
        f"{troca.estacao}: jogo atualizado "
        f"({troca.cartas_antes} → {troca.cartas_depois} {unidade}).",
        fg=typer.colors.GREEN,
    )


@app.command("ocultar-resultado-ate-fechar")
def ocultar_resultado_ate_fechar(
    campanha_id: int = typer.Option(..., "--campanha", help="Id da campanha"),
    atitude: str = typer.Option("AVALIAR", "--atitude", help="Atitude da estação"),
    encerrar: str = typer.Option(
        None,
        "--encerrar",
        help='Fechamento, horário de São Paulo: "2026-12-10 07:30". Sem resposta atrasada.',
    ),
) -> None:
    """Acerto, explicação e pontos da estação só depois que ela fechar.

    Pedido de 09/12/2026 (respostas passadas entre colegas no Fato ou
    Achismo). Também embaralha por pessoa as perguntas da fase 2.
    """
    from datetime import datetime as _datetime

    from app.core.erros import ErroDominio
    from app.core.tempo import para_local
    from app.models.campanha import Campanha
    from app.models.enums import AtitudeEstacao
    from app.services import resultado_oculto

    try:
        escolhida = AtitudeEstacao(atitude.strip().upper())
    except ValueError:
        typer.secho(f"Atitude inválida: {atitude}.", fg=typer.colors.RED)
        raise typer.Exit(code=1) from None
    fechamento = None
    if encerrar:
        try:
            fechamento = _datetime.strptime(encerrar.strip(), "%Y-%m-%d %H:%M")
        except ValueError:
            typer.secho('Use o formato "2026-12-10 07:30".', fg=typer.colors.RED)
            raise typer.Exit(code=1) from None

    with SessionLocal() as db:
        campanha = db.get(Campanha, campanha_id)
        if campanha is None:
            typer.secho(f"Campanha {campanha_id} não encontrada.", fg=typer.colors.RED)
            raise typer.Exit(code=1)
        try:
            marca = resultado_oculto.marcar(db, campanha, escolhida, fechamento)
        except ErroDominio as erro:
            db.rollback()
            typer.secho(str(erro.detail), fg=typer.colors.RED)
            raise typer.Exit(code=1) from None

        def _texto(valor):
            return para_local(valor).strftime("%d/%m/%Y %H:%M") if valor else "sem fechamento"

        auditoria.registrar(
            db,
            acao="RESULTADO_APOS_FECHAR",
            entidade="campanhas",
            entidade_id=campanha.id,
            campanha_id=campanha.id,
            descricao=(
                f"Estação {marca.estacao}: resultado só depois do fechamento, pelo comando "
                "no servidor."
            ),
            dados_anteriores={"encerrar_em": _texto(marca.encerrar_antes)},
            dados_novos={
                "encerrar_em": _texto(marca.encerrar_em),
                "perguntas": marca.perguntas,
                "fase2_embaralhada": marca.embaralhadas_fase2,
            },
        )
        db.commit()

    typer.secho(
        f"{marca.estacao}: {marca.perguntas} pergunta(s) com o resultado só depois do "
        f"fechamento ({_texto(marca.encerrar_em)}); {marca.embaralhadas_fase2} da fase 2 "
        "passam a ser embaralhadas.",
        fg=typer.colors.GREEN,
    )


@app.command("listar-admins")
def listar_admins() -> None:
    """Lista os administradores ativos."""
    with SessionLocal() as db:
        admins = db.scalars(
            select(Usuario)
            .where(Usuario.perfil == PerfilUsuario.ADMIN, Usuario.ativo.is_(True))
            .order_by(Usuario.nome_completo)
        ).all()

    if not admins:
        typer.secho(
            "Nenhum administrador ativo. Execute: python -m app.cli criar-admin",
            fg=typer.colors.RED,
        )
        sys.exit(1)

    for admin in admins:
        ativada = "ativada" if admin.conta_ativada else "aguardando primeiro acesso"
        typer.echo(f"  {admin.matricula:<12} {admin.nome_completo}  ({ativada})")


@app.command("criar-campanha-2026")
def criar_campanha_2026(
    inicio: str = typer.Option(
        ..., prompt="Data do primeiro desafio (AAAA-MM-DD)", help="Dia da estação 1"
    ),
    hora: str = typer.Option("08:00", help="Horário de liberação diária (HH:MM)"),
    gestor: str = typer.Option(
        ..., prompt="Matrícula do gestor responsável", help="RE do gestor SGQ ou administrador"
    ),
    nome: str = typer.Option("Semana da Qualidade Mallory 2026", help="Nome da campanha"),
) -> None:
    """Cria a campanha de 2026 com as seis estações da jornada.

    A campanha nasce em **rascunho**: as perguntas ainda precisam ser criadas
    no Banco de Questões antes da publicação. Nenhuma data fica fixa no código
    (seção 8.2) — tudo vem dos parâmetros e pode ser editado depois.
    """
    try:
        primeiro_dia = date.fromisoformat(inicio)
    except ValueError:
        typer.secho("Data inválida. Use o formato AAAA-MM-DD.", fg=typer.colors.RED)
        raise typer.Exit(code=1) from None

    try:
        horario = time.fromisoformat(hora)
    except ValueError:
        typer.secho("Horário inválido. Use o formato HH:MM.", fg=typer.colors.RED)
        raise typer.Exit(code=1) from None

    with SessionLocal() as db:
        responsavel = servico.buscar_por_matricula(db, gestor)
        if responsavel is None:
            typer.secho(f"Matrícula {gestor} não encontrada.", fg=typer.colors.RED)
            raise typer.Exit(code=1)
        if responsavel.perfil not in (PerfilUsuario.ADMIN, PerfilUsuario.SGQ):
            typer.secho(
                f"{responsavel.nome_completo} não tem perfil de gestão.", fg=typer.colors.RED
            )
            raise typer.Exit(code=1)

        # Segunda a sexta: as estações vão de segunda a quinta e a sexta é o
        # encerramento (premiação, ideia vencedora e ranking final).
        ultimo_dia = primeiro_dia + timedelta(days=campanhas.DIAS_DA_SEMANA_SDQ26 - 1)

        campanha = campanhas.criar_campanha(
            db,
            autor=responsavel,
            nome=nome,
            data_inicio=primeiro_dia,
            data_fim=ultimo_dia,
            tema="Qualidade: impulsionando o desempenho",
            subtitulo="Cada atitude faz a diferença nos nossos resultados.",
            hashtag="#SDQ26",
            mensagem_inicial=(
                "Ao longo da jornada, você será convidado a perceber situações, tomar "
                "decisões, agir diante de problemas, avaliar resultados e pensar em melhorias."
            ),
            mensagem_final=(
                "Qualidade não acontece em um único momento. Ela está presente em cada "
                "atitude, em cada decisão e em cada processo."
            ),
            # Regras do dossiê SDQ26: nada depende do horário de participação
            # e cada estação vale uma única partida. A Ideia que Vale é
            # obrigatória e a organização dá a nota, que soma no ranking
            # (decisão da Qualidade, contra o dossiê). O teto começa igual ao
            # de uma estação e a gestão ajusta na tela da campanha.
            politica_atraso=PoliticaAtraso.SEM_REDUCAO,
            pontuacao_maxima_sugestao=Decimal("100.00"),
            permite_revisao=False,
            posicoes_podio=3,
            cor_primaria="#192744",
            cor_secundaria="#FE8F33",
            cor_destaque="#FCCB30",
        )

        campanhas.criar_estacoes_padrao(db, campanha, horario)
        conquistas.manter_so_carimbos(db, campanha)

        auditoria.registrar(
            db,
            acao="CAMPANHA_CRIADA",
            entidade="campanhas",
            entidade_id=campanha.id,
            campanha_id=campanha.id,
            usuario_id=responsavel.id,
            descricao="Criada pelo comando criar-campanha-2026.",
        )
        db.commit()

        typer.secho(
            f"Campanha '{campanha.nome}' criada em rascunho (id {campanha.id}).",
            fg=typer.colors.GREEN,
        )
        typer.echo(f"  Período: {primeiro_dia:%d/%m/%Y} a {ultimo_dia:%d/%m/%Y}")
        typer.echo(f"  Liberação às {horario:%H:%M} (America/Sao_Paulo), conforme o dia de cada estação")
        typer.echo(f"  Gestor responsável: {responsavel.matricula} - {responsavel.nome_completo}")
        typer.echo(
            "\nPróximo passo: carregue o conteúdo das estações e confira cada uma em "
            "'Testar como colaborador' antes de publicar."
        )


if __name__ == "__main__":
    app()
