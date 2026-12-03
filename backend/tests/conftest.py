"""Configuracao dos testes.

As variaveis de ambiente sao definidas **antes** de qualquer import de ``app``,
porque as configuracoes sao lidas e cacheadas no momento do import.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

# Uma pasta por processo: duas execuções ao mesmo tempo (a suíte inteira e um
# arquivo isolado, por exemplo) não disputam o mesmo SQLite nem os arquivos.
_DIR_TESTE = Path(tempfile.gettempdir()) / "jornada_testes" / str(os.getpid())
_DIR_TESTE.mkdir(parents=True, exist_ok=True)
_ARQUIVO_DB = _DIR_TESTE / "jornada_test.sqlite3"

os.environ["DATABASE_URL"] = f"sqlite+pysqlite:///{_ARQUIVO_DB.as_posix()}"
os.environ["SECRET_KEY"] = "chave-de-teste-apenas-para-execucao-local-0123456789"
os.environ["APP_ENV"] = "test"
os.environ["STORAGE_DIR"] = str(_DIR_TESTE / "storage")
os.environ["LOGIN_MAX_TENTATIVAS"] = "3"
os.environ["LOGIN_BLOQUEIO_MINUTOS"] = "15"
os.environ["CORS_ORIGINS"] = "http://localhost:5173"
os.environ["BASE_RH_CHAVE"] = "chave-de-teste-da-base-do-rh-0123456789abcdef"
os.environ["CADASTRO_MAX_TENTATIVAS"] = "3"

from datetime import UTC, date, datetime, time, timedelta  # noqa: E402
from decimal import Decimal  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.armazenamento import garantir_pastas  # noqa: E402
from app.core.matricula import canonica  # noqa: E402
from app.core.seguranca import gerar_hash_senha  # noqa: E402
from app.core.tempo import FUSO_LOCAL, agora_utc, hoje_local  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import (  # noqa: E402
    AtitudeEstacao,
    Base,
    Campanha,
    Estacao,
    PerfilUsuario,
    Questao,
    Setor,
    StatusConteudo,
    TipoQuestao,
    Turno,
    Usuario,
)
from app.services import campanhas  # noqa: E402

SENHA_PADRAO = "Qualidade2026"


@pytest.fixture(autouse=True)
def banco_limpo():
    """Recria o schema e esvazia o armazenamento a cada teste."""
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    _limpar_storage()
    yield
    Base.metadata.drop_all(engine)
    _limpar_storage()


def _limpar_storage() -> None:
    """Evita que arquivos de um teste vazem para o seguinte."""
    import shutil

    shutil.rmtree(_DIR_TESTE / "storage", ignore_errors=True)
    garantir_pastas()


@pytest.fixture
def db() -> Session:
    sessao = SessionLocal()
    try:
        yield sessao
    finally:
        sessao.close()


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as c:
        yield c


# --------------------------------------------------------------------------
# Fabricas
# --------------------------------------------------------------------------
@pytest.fixture
def criar_usuario(db: Session):
    def _criar(
        matricula: str = "000123",
        nome: str = "Colaborador de Teste",
        perfil: PerfilUsuario = PerfilUsuario.COLABORADOR,
        *,
        ativado: bool = True,
        ativo: bool = True,
        senha: str = SENHA_PADRAO,
        setor_id: int | None = None,
        turno_id: int | None = None,
    ) -> Usuario:
        usuario = Usuario(
            # Grava como o sistema grava: "000123" vira "0123" (sem o "00"
            # do crachá antigo).
            matricula=canonica(matricula),
            nome_completo=nome,
            perfil=perfil,
            ativo=ativo,
            setor_id=setor_id,
            turno_id=turno_id,
        )
        if ativado:
            usuario.senha_hash = gerar_hash_senha(senha)
            usuario.senha_definida_em = agora_utc()
        db.add(usuario)
        db.commit()
        db.refresh(usuario)
        return usuario

    return _criar


@pytest.fixture
def criar_setor(db: Session):
    def _criar(nome: str = "Producao") -> Setor:
        setor = Setor(nome=nome, ativo=True)
        db.add(setor)
        db.commit()
        db.refresh(setor)
        return setor

    return _criar


@pytest.fixture
def criar_turno(db: Session):
    def _criar(nome: str = "1o Turno") -> Turno:
        turno = Turno(nome=nome, ativo=True)
        db.add(turno)
        db.commit()
        db.refresh(turno)
        return turno

    return _criar


# Dados fictícios de teste: a base do RH nunca guarda nascimento nem CPF.
NASCIMENTO_TESTE = "1990-05-17"
CPF_TESTE = "123.456.789-01"


@pytest.fixture
def na_base_rh(db: Session):
    """Põe uma pessoa na base do RH, como faria o comando de carga."""
    from app.services import base_rh

    def _incluir(
        matricula: str = "000777",
        nome: str = "Ana Souza",
        *,
        setor: str = "Produção",
        turno: str = "1o Turno",
        nascimento: str = NASCIMENTO_TESTE,
        cpf: str = CPF_TESTE,
    ) -> None:
        base_rh.carregar(
            db,
            [
                {
                    "matricula": matricula,
                    "nome": nome,
                    "setor": setor,
                    "turno": turno,
                    "data_nascimento": nascimento,
                    "cpf": cpf,
                }
            ],
            criar_faltantes=True,
        )
        db.commit()

    return _incluir


@pytest.fixture
def criar_campanha(db: Session):
    """Campanha em rascunho com estações e calendário já programados."""

    def _criar(
        gestor: Usuario,
        *,
        nome: str = "Semana da Qualidade 2026",
        inicio: date | None = None,
        fim: date | None = None,
        estacoes: int = 2,
        hora_local: int = 8,
        com_questoes: bool = False,
    ) -> Campanha:
        primeiro_dia = inicio or hoje_local()
        # Sem `fim` explícito, a campanha segue aberta ao menos até hoje. É o
        # cenário que todo teste de atraso pressupõe: começar no passado para
        # responder atrasado, mas com a campanha ainda em andamento. Encerrar
        # no último dia de estação faria o "atraso" cair fora do período.
        ultimo_dia = fim or max(
            primeiro_dia + timedelta(days=max(estacoes - 1, 0)), hoje_local()
        )
        campanha = campanhas.criar_campanha(
            db,
            autor=gestor,
            nome=nome,
            data_inicio=primeiro_dia,
            data_fim=ultimo_dia,
            tema="Qualidade: impulsionando o desempenho",
            hashtag="#SDQ26",
        )

        for ordem in range(1, estacoes + 1):
            estacao = Estacao(
                campanha_id=campanha.id,
                ordem=ordem,
                nome=f"Estação {ordem}",
                atitude=list(AtitudeEstacao)[(ordem - 1) % 6],
                mensagem_educativa=f"Mensagem educativa da estação {ordem}.",
                ativa=True,
            )
            db.add(estacao)
            db.flush()

            dia = primeiro_dia + timedelta(days=ordem - 1)
            campanhas.definir_desafio(
                db,
                estacao,
                dia=ordem,
                liberar_em=datetime.combine(
                    dia, time(hora_local, 0), tzinfo=FUSO_LOCAL
                ).astimezone(UTC),
                pontuacao_maxima=Decimal("100.00"),
            )

            if com_questoes:
                db.add(
                    Questao(
                        campanha_id=campanha.id,
                        estacao_id=estacao.id,
                        tipo=TipoQuestao.MULTIPLA_ESCOLHA,
                        titulo=f"Pergunta da estação {ordem}",
                        enunciado="Qual alternativa está correta?",
                        obrigatoria=True,
                        pontuacao_maxima=Decimal("20.00"),
                        status=StatusConteudo.PUBLICADA,
                    )
                )

        db.commit()
        db.refresh(campanha)
        return campanha

    return _criar


@pytest.fixture
def autenticar(client: TestClient):
    """Faz login e devolve o cabecalho Authorization pronto."""

    def _autenticar(matricula: str, senha: str = SENHA_PADRAO) -> dict[str, str]:
        resposta = client.post(
            "/api/v1/auth/login", json={"matricula": matricula, "senha": senha}
        )
        assert resposta.status_code == 200, resposta.text
        return {"Authorization": f"Bearer {resposta.json()['access_token']}"}

    return _autenticar
