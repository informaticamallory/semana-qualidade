"""Primeiro acesso conferido com a base do RH (modelo do sistema de sorteios).

Primeira tela: matrícula, data de nascimento e 5 primeiros dígitos do CPF.
Segunda tela: conferir nome, setor e turno vindos da base e criar a senha,
ou informar a senha que já existe. Ver ``services.cadastro``.
"""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import (
    BaseColaborador,
    CodigoAtivacao,
    LogAuditoria,
    Notificacao,
    Passaporte,
    PerfilUsuario,
    TipoNotificacao,
    Turno,
    Usuario,
)
from app.services import usuarios as servico_usuarios
from app.services.base_rh import ERRO_NAO_CONFERE
from tests.conftest import NASCIMENTO_TESTE, SENHA_PADRAO
from tests.test_respostas import publicar

SENHA_NOVA = "Qualidade2026x"
CPF_INICIO = "12345"


def identificacao(**ajustes) -> dict:
    corpo = {"matricula": "0777", "data_nascimento": NASCIMENTO_TESTE, "cpf_inicio": "12345"}
    corpo.update(ajustes)
    return corpo


def identificar(client: TestClient, **ajustes):
    return client.post("/api/v1/auth/identificar", json=identificacao(**ajustes))


def criar_senha(client: TestClient, ficha: str, **ajustes):
    """Segunda tela. O participante não digita senha: a tela reenvia a data e
    o CPF da primeira, e a senha passa a ser o início do CPF."""
    corpo = {"ficha": ficha, "data_nascimento": NASCIMENTO_TESTE, "cpf_inicio": CPF_INICIO}
    if "turno_id" not in ajustes:
        # A pessoa sempre escolhe o turno; sem dizer qual, vale o primeiro.
        turnos = client.get("/api/v1/auth/opcoes-cadastro").json()["turnos"]
        corpo["turno_id"] = turnos[0]["id"] if turnos else None
    corpo.update(ajustes)
    return client.post("/api/v1/auth/cadastrar", json=corpo)


def com_senha(senha: str = SENHA_NOVA) -> dict:
    """Cadastro de gestão sem senha: código e senha própria."""
    return {"senha": senha, "confirmacao_senha": senha}


# --------------------------------------------------------------------------
# Opções da tela pública
# --------------------------------------------------------------------------
def test_opcoes_de_cadastro_dispensam_login(
    client: TestClient, db: Session, criar_setor, criar_turno
) -> None:
    """Quem não tem turno na base escolhe na tela, antes de ter senha."""
    criar_turno("1o Turno")
    inativo = criar_turno("Turno antigo")
    inativo.ativo = False
    db.commit()

    resposta = client.get("/api/v1/auth/opcoes-cadastro")

    assert resposta.status_code == 200
    assert [turno["nome"] for turno in resposta.json()["turnos"]] == ["1o Turno"]


def test_rotas_gerais_de_setores_seguem_exigindo_login(client: TestClient) -> None:
    assert client.get("/api/v1/setores").status_code == 401
    assert client.get("/api/v1/turnos").status_code == 401


# --------------------------------------------------------------------------
# Primeira tela: conferência com a base do RH
# --------------------------------------------------------------------------
def test_dados_que_conferem_seguem_para_criar_senha(client: TestClient, na_base_rh) -> None:
    na_base_rh()

    resposta = identificar(client)

    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["etapa"] == "CRIAR_SENHA"
    assert corpo["exige_codigo"] is False
    assert corpo["ficha"]
    assert corpo["dados"]["nome_completo"] == "Ana Souza"
    assert corpo["dados"]["setor"] == "Produção"
    # O turno a pessoa escolhe na segunda tela; o da planilha não vem.
    assert corpo["dados"]["turno"] is None


def test_dados_errados_recebem_a_mesma_mensagem(client: TestClient, na_base_rh) -> None:
    """A resposta não diz se errou a data, o CPF ou se a matrícula não existe."""
    na_base_rh()

    tentativas = [
        identificar(client, data_nascimento="1991-05-17"),
        identificar(client, matricula="0888", cpf_inicio="12345"),
    ]
    na_base_rh("0999", "Bruno Lima")
    tentativas.append(identificar(client, matricula="0999", cpf_inicio="54321"))

    for resposta in tentativas:
        assert resposta.status_code == 409
        assert resposta.json()["detail"] == ERRO_NAO_CONFERE


def test_aceita_matricula_com_minusculas_e_espacos(client: TestClient, na_base_rh) -> None:
    na_base_rh("AB0777")

    resposta = identificar(client, matricula="  ab0777 ")

    assert resposta.status_code == 200, resposta.text


def test_cpf_precisa_ter_cinco_digitos(client: TestClient, na_base_rh) -> None:
    na_base_rh()

    for cpf in ("1234", "123456", "12a45"):
        assert identificar(client, cpf_inicio=cpf).status_code == 422


def test_quem_saiu_da_base_nao_confere(client: TestClient, db: Session, na_base_rh) -> None:
    na_base_rh()
    db.query(BaseColaborador).update({"ativo": False})
    db.commit()

    resposta = identificar(client)

    assert resposta.status_code == 409
    assert resposta.json()["detail"] == ERRO_NAO_CONFERE


def test_tentativas_erradas_bloqueiam_a_matricula(client: TestClient, na_base_rh) -> None:
    """Três erros (configuração de teste) travam a matrícula, mesmo acertando depois."""
    na_base_rh()

    for _ in range(3):
        assert identificar(client, cpf_inicio="99999").status_code == 409

    bloqueado = identificar(client)

    assert bloqueado.status_code == 429
    assert "Muitas tentativas" in bloqueado.json()["detail"]


def test_tentativas_erradas_bloqueiam_o_aparelho(
    client: TestClient, na_base_rh, monkeypatch
) -> None:
    """Segura quem testa muitas matrículas a partir do mesmo lugar."""
    monkeypatch.setattr(settings, "cadastro_max_tentativas_ip", 2)
    na_base_rh()

    identificar(client, matricula="0801")
    identificar(client, matricula="0802")
    resposta = identificar(client)

    assert resposta.status_code == 429
    assert "aparelho" in resposta.json()["detail"]


def test_sem_chave_configurada_o_cadastro_fica_indisponivel(
    client: TestClient, na_base_rh, monkeypatch
) -> None:
    na_base_rh()
    monkeypatch.setattr(settings, "base_rh_chave", "")

    resposta = identificar(client)

    assert resposta.status_code == 409
    assert "configurado" in resposta.json()["detail"]


def test_matricula_com_senha_segue_para_informar_senha(
    client: TestClient, criar_usuario, na_base_rh
) -> None:
    na_base_rh()
    criar_usuario(matricula="0777", nome="Ana Souza")

    corpo = identificar(client).json()

    assert corpo["etapa"] == "INFORMAR_SENHA"
    assert corpo["ficha"] is None
    assert corpo["dados"] is None


def test_prefixo_00_do_cracha_antigo_nao_cria_segunda_conta(
    client: TestClient, db: Session, na_base_rh
) -> None:
    """Base com "000777" ou "0777", digitado de um jeito ou de outro: uma pessoa só."""
    na_base_rh("000777")
    assert db.query(BaseColaborador).one().matricula == "0777"

    ficha = identificar(client, matricula="000777").json()["ficha"]
    assert criar_senha(client, ficha).status_code == 201

    # Volta digitando sem o "00": já tem conta, então só pede a senha.
    assert identificar(client, matricula="0777").json()["etapa"] == "INFORMAR_SENHA"
    assert identificar(client, matricula="000777").json()["etapa"] == "INFORMAR_SENHA"
    assert db.query(Usuario).filter_by(matricula="0777").count() == 1


def test_cadastro_desativado_e_recusado(client: TestClient, criar_usuario, na_base_rh) -> None:
    na_base_rh()
    criar_usuario(matricula="0777", nome="Ana Souza", ativo=False)

    resposta = identificar(client)

    assert resposta.status_code == 403
    assert "desativado" in resposta.json()["detail"]


def test_campos_antigos_do_cadastro_sao_recusados(client: TestClient) -> None:
    """Nome e setor digitados não substituem mais a conferência do RH."""
    resposta = client.post(
        "/api/v1/auth/identificar",
        json={"nome_completo": "Ana Souza", "matricula": "0777", "setor_id": 1, "turno_id": 1},
    )

    assert resposta.status_code == 422


# --------------------------------------------------------------------------
# Segunda tela: criar a senha
# --------------------------------------------------------------------------
def test_cadastro_novo_usa_os_dados_da_base_e_ja_entra(
    client: TestClient, db: Session, na_base_rh
) -> None:
    na_base_rh()
    ficha = identificar(client).json()["ficha"]

    resposta = criar_senha(client, ficha)

    assert resposta.status_code == 201, resposta.text
    assert resposta.json()["access_token"]
    usuario = db.query(Usuario).filter_by(matricula="0777").one()
    assert usuario.nome_completo == "Ana Souza"
    assert usuario.setor.nome == "Produção"
    assert usuario.turno.nome == "1o Turno"
    assert usuario.perfil is PerfilUsuario.COLABORADOR

    # A senha é o início do CPF, e uma notificação sugere trocar.
    login = client.post("/api/v1/auth/login", json={"matricula": "0777", "senha": CPF_INICIO})
    assert login.status_code == 200
    aviso = db.query(Notificacao).filter_by(usuario_id=usuario.id).one()
    assert aviso.tipo is TipoNotificacao.SEGURANCA_CONTA
    assert aviso.link == "/perfil"
    assert CPF_INICIO not in aviso.mensagem


def test_sem_turno_na_base_a_pessoa_escolhe(
    client: TestClient, db: Session, na_base_rh, criar_turno
) -> None:
    na_base_rh(turno="")
    segundo = criar_turno("2o Turno")
    corpo = identificar(client).json()
    assert corpo["dados"]["turno"] is None

    sem_escolha = criar_senha(client, corpo["ficha"], turno_id=None)
    assert sem_escolha.status_code == 409
    assert "turno" in sem_escolha.json()["detail"]

    com_escolha = criar_senha(client, corpo["ficha"], turno_id=segundo.id)
    assert com_escolha.status_code == 201, com_escolha.text
    assert db.query(Usuario).filter_by(matricula="0777").one().turno_id == segundo.id


def test_pessoa_sempre_escolhe_o_turno_mesmo_com_ele_na_base(
    client: TestClient, db: Session, na_base_rh, criar_turno
) -> None:
    """Decisão do cliente: o turno da planilha não vale nem aparece."""
    na_base_rh()  # a base traz "1o Turno"
    outro = criar_turno("3o Turno")
    corpo = identificar(client).json()
    assert corpo["dados"]["turno"] is None

    sem_escolha = criar_senha(client, corpo["ficha"], turno_id=None)
    assert sem_escolha.status_code == 409
    criar_senha(client, corpo["ficha"], turno_id=outro.id)

    usuario = db.query(Usuario).filter_by(matricula="0777").one()
    assert usuario.turno.nome == "3o Turno"


def test_ficha_alterada_e_recusada(client: TestClient, db: Session, na_base_rh) -> None:
    na_base_rh()
    ficha = identificar(client).json()["ficha"]
    cabecalho, corpo, assinatura = ficha.split(".")
    alterada = f"{cabecalho}.{corpo}.{assinatura[:-3]}abc"

    resposta = criar_senha(client, alterada)

    assert resposta.status_code == 409
    assert db.query(Usuario).filter_by(matricula="0777").count() == 0


def test_ficha_vencida_e_recusada(client: TestClient, na_base_rh, monkeypatch) -> None:
    na_base_rh()
    monkeypatch.setattr(settings, "ficha_cadastro_minutos", -1)
    ficha = identificar(client).json()["ficha"]

    resposta = criar_senha(client, ficha)

    assert resposta.status_code == 409
    assert "expirou" in resposta.json()["detail"]


def test_ficha_de_quem_saiu_da_base_e_recusada(
    client: TestClient, db: Session, na_base_rh
) -> None:
    na_base_rh()
    ficha = identificar(client).json()["ficha"]
    db.query(BaseColaborador).update({"ativo": False})
    db.commit()

    resposta = criar_senha(client, ficha)

    assert resposta.status_code == 409


def test_token_de_acesso_nao_serve_de_ficha(
    client: TestClient, criar_usuario, autenticar, na_base_rh
) -> None:
    na_base_rh()
    criar_usuario(matricula="0123")
    token = autenticar("0123")["Authorization"].removeprefix("Bearer ")

    resposta = criar_senha(client, token)

    assert resposta.status_code == 409


def test_matricula_com_senha_nao_e_sobrescrita(
    client: TestClient, db: Session, criar_usuario, na_base_rh
) -> None:
    na_base_rh()
    ficha = identificar(client).json()["ficha"]
    criar_usuario(matricula="0777", nome="Ana Souza")

    resposta = criar_senha(client, ficha)

    assert resposta.status_code == 409
    login = client.post(
        "/api/v1/auth/login", json={"matricula": "0777", "senha": SENHA_PADRAO}
    )
    assert login.status_code == 200


def test_cadastro_sem_senha_e_assumido_e_preserva_os_dados(
    client: TestClient, db: Session, criar_usuario, criar_setor, na_base_rh
) -> None:
    """Cadastro antigo sem senha: os dados dele valem, não os da base."""
    na_base_rh()
    setor_original = criar_setor("Logística")
    existente = criar_usuario(
        matricula="0777", nome="Ana S. Souza", ativado=False, setor_id=setor_original.id
    )
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    servico_usuarios.gerar_codigo(db, existente, gestor)
    db.commit()

    corpo = identificar(client).json()
    assert corpo["dados"]["nome_completo"] == "Ana S. Souza"
    resposta = criar_senha(client, corpo["ficha"])

    assert resposta.status_code == 201, resposta.text
    db.expire_all()
    usuario = db.get(Usuario, existente.id)
    assert usuario.nome_completo == "Ana S. Souza"
    assert usuario.setor_id == setor_original.id
    assert usuario.conta_ativada
    pendentes = db.query(CodigoAtivacao).filter_by(usuario_id=existente.id, usado_em=None)
    assert all(codigo.invalidado_em is not None for codigo in pendentes)


def test_conta_de_gestao_sem_senha_exige_codigo(
    client: TestClient, db: Session, criar_usuario, na_base_rh
) -> None:
    na_base_rh("SGQ002", "Gestor Novo")
    gestor = criar_usuario(
        matricula="SGQ002", nome="Gestor Novo", perfil=PerfilUsuario.SGQ, ativado=False
    )
    admin = criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    codigo, _ = servico_usuarios.gerar_codigo(db, gestor, admin)
    db.commit()

    corpo = identificar(client, matricula="SGQ002").json()
    assert corpo["exige_codigo"] is True

    sem_codigo = criar_senha(client, corpo["ficha"])
    assert sem_codigo.status_code == 409

    errado = criar_senha(client, corpo["ficha"], codigo="ZZZZ-ZZZZ", **com_senha())
    assert errado.status_code == 409

    sem_senha = criar_senha(client, corpo["ficha"], codigo=codigo)
    assert sem_senha.status_code == 409

    certo = criar_senha(client, corpo["ficha"], codigo=codigo, **com_senha())
    assert certo.status_code == 201, certo.text
    # Gestão entra com a senha própria, não com o CPF.
    login = client.post("/api/v1/auth/login", json={"matricula": "SGQ002", "senha": SENHA_NOVA})
    assert login.status_code == 200
    db.expire_all()
    assert db.get(Usuario, gestor.id).perfil is PerfilUsuario.SGQ


def test_cadastro_nao_cria_perfil_de_gestao(
    client: TestClient, db: Session, na_base_rh
) -> None:
    na_base_rh()
    ficha = identificar(client).json()["ficha"]

    criar_senha(client, ficha, perfil="ADMIN")

    # Campo desconhecido é recusado; nada é criado.
    assert db.query(Usuario).filter_by(matricula="0777").count() == 0


def test_cadastro_novo_ganha_passaporte_da_campanha_em_andamento(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar, na_base_rh
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0, com_questoes=True)
    publicar(client, campanha.id, autenticar("SGQ001"))
    na_base_rh()

    criar_senha(client, identificar(client).json()["ficha"])

    usuario = db.query(Usuario).filter_by(matricula="0777").one()
    assert db.query(Passaporte).filter_by(
        campanha_id=campanha.id, usuario_id=usuario.id
    ).count() == 1


def test_senha_fraca_e_recusada(client: TestClient, na_base_rh) -> None:
    na_base_rh()
    ficha = identificar(client).json()["ficha"]

    resposta = criar_senha(client, ficha, senha="curta")

    assert resposta.status_code == 422


def test_confirmacao_precisa_conferir(client: TestClient, na_base_rh) -> None:
    na_base_rh()
    ficha = identificar(client).json()["ficha"]

    resposta = criar_senha(client, ficha, senha=SENHA_NOVA, confirmacao_senha="OutraSenha2026")

    assert resposta.status_code == 422


def test_cadastro_fica_na_auditoria_sem_dado_pessoal(
    client: TestClient, db: Session, na_base_rh
) -> None:
    na_base_rh()
    criar_senha(client, identificar(client).json()["ficha"])

    registro = db.query(LogAuditoria).filter_by(acao="CADASTRO_PROPRIO").one()
    texto = f"{registro.descricao} {registro.dados_novos} {registro.dados_anteriores}"
    assert "1990" not in texto
    assert "12345" not in texto


def test_respostas_nao_devolvem_senha_nem_cpf(client: TestClient, na_base_rh) -> None:
    na_base_rh()
    primeira = identificar(client)
    segunda = criar_senha(client, primeira.json()["ficha"])

    for resposta in (primeira, segunda):
        texto = resposta.text.lower()
        assert "senha_hash" not in texto
        assert "verificador" not in texto
        assert SENHA_NOVA.lower() not in texto
        assert "12345" not in texto
        assert NASCIMENTO_TESTE not in texto


# --------------------------------------------------------------------------
# Recuperação e rota antiga
# --------------------------------------------------------------------------
def test_recuperacao_pelo_superadmin_volta_a_passar_pelo_cadastro(
    client: TestClient, db: Session, criar_usuario, autenticar, na_base_rh
) -> None:
    """Esqueceu a senha: o Superadmin recupera e a pessoa cria outra pelo cadastro.

    O gestor da qualidade não administra contas, então não recupera acessos.
    """
    na_base_rh()
    criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    colaborador = criar_usuario(matricula="0777", nome="Ana Souza")

    pelo_gestor = client.post(
        f"/api/v1/usuarios/{colaborador.id}/codigo-ativacao", headers=autenticar("SGQ001")
    )
    assert pelo_gestor.status_code == 403

    recuperacao = client.post(
        f"/api/v1/usuarios/{colaborador.id}/codigo-ativacao", headers=autenticar("ADM001")
    )
    assert recuperacao.status_code == 201, recuperacao.text

    etapa = identificar(client).json()
    novo = criar_senha(client, etapa["ficha"])

    assert etapa["etapa"] == "CRIAR_SENHA"
    assert novo.status_code == 201, novo.text


def test_ativacao_antiga_por_codigo_tambem_inscreve(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """A rota antiga continua válida e ganhou a mesma inscrição."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0, com_questoes=True)
    publicar(client, campanha.id, autenticar("SGQ001"))

    novo = servico_usuarios.criar_usuario(db, matricula="0888", nome_completo="Carla Dias")
    codigo, _ = servico_usuarios.gerar_codigo(db, novo, gestor)
    db.commit()

    resposta = client.post(
        "/api/v1/auth/ativacao/concluir",
        json={
            "matricula": "0888",
            "codigo": codigo,
            "senha": SENHA_NOVA,
            "confirmacao_senha": SENHA_NOVA,
        },
    )

    assert resposta.status_code == 201, resposta.text
    assert db.query(Passaporte).filter_by(
        campanha_id=campanha.id, usuario_id=novo.id
    ).count() == 1


def test_turno_inativo_nao_e_aceito(
    client: TestClient, db: Session, na_base_rh, criar_turno
) -> None:
    na_base_rh(turno="")
    antigo = criar_turno("Turno antigo")
    antigo.ativo = False
    db.commit()
    ficha = identificar(client).json()["ficha"]

    resposta = criar_senha(client, ficha, turno_id=antigo.id)

    assert resposta.status_code == 404
    assert db.query(Turno).count() == 1


# --------------------------------------------------------------------------
# Senha inicial: o início do CPF (modelo do sistema de sorteios)
# --------------------------------------------------------------------------
def test_o_navegador_nao_escolhe_a_senha_do_participante(
    client: TestClient, db: Session, na_base_rh
) -> None:
    """A data e o CPF são conferidos de novo; outra senha enviada é ignorada."""
    na_base_rh()
    ficha = identificar(client).json()["ficha"]

    sem_cpf = criar_senha(client, ficha, cpf_inicio=None, data_nascimento=None)
    cpf_errado = criar_senha(client, ficha, cpf_inicio="54321")
    assert sem_cpf.status_code == 409
    assert cpf_errado.status_code == 409
    assert db.query(Usuario).filter_by(matricula="0777").count() == 0

    certo = criar_senha(client, ficha, **com_senha())
    assert certo.status_code == 201, certo.text
    escolhida = client.post(
        "/api/v1/auth/login", json={"matricula": "0777", "senha": SENHA_NOVA}
    )
    assert escolhida.status_code == 401
    cpf = client.post("/api/v1/auth/login", json={"matricula": "0777", "senha": CPF_INICIO})
    assert cpf.status_code == 200


def test_pessoa_troca_a_senha_do_cpf_em_meu_perfil(
    client: TestClient, db: Session, na_base_rh
) -> None:
    na_base_rh()
    token = criar_senha(client, identificar(client).json()["ficha"]).json()["access_token"]

    troca = client.post(
        "/api/v1/auth/alterar-senha",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "senha_atual": CPF_INICIO,
            "senha_nova": SENHA_NOVA,
            "confirmacao_senha": SENHA_NOVA,
        },
    )

    assert troca.status_code == 200, troca.text
    login = client.post("/api/v1/auth/login", json={"matricula": "0777", "senha": SENHA_NOVA})
    assert login.status_code == 200
