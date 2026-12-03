"""Base de colaboradores do RH: carga, conferência no primeiro acesso e limpeza.

O primeiro acesso segue o modelo do sistema de sorteios: matrícula, data de
nascimento e os 5 primeiros dígitos do CPF, conferidos com a base que o RH
fornece. Isso impede que alguém crie o cadastro de um colega só por saber a
matrícula dele, que está no crachá.

LGPD: a data e o CPF nunca são gravados nem escritos em log. A carga lê o
arquivo, gera o código de conferência e descarta o resto; ``limpar`` apaga a
base inteira quando a campanha termina.
"""

from __future__ import annotations

import csv
import io
import unicodedata
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from openpyxl import load_workbook
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.erros import Conflito, ExcessoDeTentativas, NaoEncontrado
from app.core.matricula import canonica
from app.core.seguranca import conferir_verificador, gerar_verificador
from app.core.tempo import agora_utc, garantir_utc
from app.models.base_rh import BaseColaborador, TentativaIdentificacao
from app.models.enums import PerfilUsuario
from app.models.organizacao import Setor, Turno
from app.models.usuario import Usuario
from app.schemas.usuario import _normalizar_matricula

ERRO_NAO_CONFERE = (
    "Os dados não conferem com a base de colaboradores. Confira a matrícula, a "
    "data de nascimento e os 5 primeiros dígitos do CPF, ou procure a gestão da "
    "qualidade."
)

# Cabeçalhos aceitos no arquivo do RH, já normalizados (sem acento, minúsculos).
COLUNAS_OBRIGATORIAS = ("matricula", "nome", "setor", "data_nascimento", "cpf")
SINONIMOS = {
    "re": "matricula",
    "nome_completo": "nome",
    "area": "setor",
    "area_setor": "setor",
    "nascimento": "data_nascimento",
    "data_de_nascimento": "data_nascimento",
}
FORMATOS_DATA = ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y")
LIMITE_ERROS_LISTADOS = 20
LIMITE_LINHAS = 20000
# O Argon2 do código de conferência leva ~60 ms e usa 64 MiB por cálculo. Em
# paralelo, a carga de algumas centenas de pessoas cabe numa requisição; o
# limite segura a memória do servidor.
CALCULOS_EM_PARALELO = 4


def _chave() -> str:
    if not settings.base_rh_chave:
        raise Conflito(
            "O primeiro acesso pela base do RH ainda não foi configurado "
            "(BASE_RH_CHAVE). Procure a gestão da qualidade."
        )
    return settings.base_rh_chave


def _sem_acento(texto: str) -> str:
    return "".join(
        letra
        for letra in unicodedata.normalize("NFKD", texto)
        if not unicodedata.combining(letra)
    )


def _chave_nome(texto: str) -> str:
    """Nome comparável de setor ou turno: sem acento, sem caixa, espaços únicos.

    O RH escreve "1° Turno" com o sinal de grau; o sistema tem "1º Turno" com
    o ordinal. O ordinal vira "o" sem acento, então o grau vira "o" também —
    senão a carga criaria turnos repetidos.
    """
    return " ".join(_sem_acento(texto.replace("°", "º")).casefold().split())


def normalizar_cpf_inicio(texto: str) -> str:
    """Os 5 primeiros dígitos, aceitando CPF completo e com pontuação."""
    digitos = "".join(caractere for caractere in texto if caractere.isdigit())
    if len(digitos) < 5:
        raise ValueError("CPF com menos de 5 dígitos.")
    return digitos[:5]


def ler_data(texto: str) -> date:
    limpo = texto.strip()
    for formato in FORMATOS_DATA:
        try:
            return datetime.strptime(limpo, formato).date()
        except ValueError:
            continue
    raise ValueError("data de nascimento em formato desconhecido.")


# --------------------------------------------------------------------------
# Leitura do arquivo
# --------------------------------------------------------------------------
def _cabecalho(nome: str) -> str:
    limpo = "_".join(_sem_acento(nome).strip().lower().replace("/", " ").split())
    return SINONIMOS.get(limpo, limpo)


def ler_arquivo(caminho: Path) -> list[dict[str, str]]:
    """Lê o arquivo do RH do disco (comando no servidor)."""
    return ler_conteudo(caminho.read_bytes(), caminho.name)


def ler_conteudo(conteudo: bytes, nome_arquivo: str | None) -> list[dict[str, str]]:
    """Lê o arquivo do RH: CSV (vírgula ou ponto e vírgula) ou Excel (.xlsx).

    O conteúdo fica só na memória: nada do arquivo é gravado em disco.
    """
    if not conteudo:
        raise Conflito("O arquivo está vazio.")
    nome = (nome_arquivo or "").lower()
    if nome.endswith(".xls"):
        raise Conflito("O formato .xls (Excel antigo) não é aceito. Salve como .xlsx ou .csv.")
    # O .xlsx é um zip: começa por "PK".
    if nome.endswith((".xlsx", ".xlsm")) or conteudo[:2] == b"PK":
        tabela = _tabela_do_xlsx(conteudo)
    else:
        tabela = _tabela_do_csv(conteudo)

    if not tabela or not any(tabela[0]):
        raise Conflito("O arquivo está vazio.")
    cabecalho, *corpo = tabela
    if len(corpo) > LIMITE_LINHAS:
        raise Conflito(f"O arquivo tem {len(corpo)} linhas. O limite é {LIMITE_LINHAS}.")

    colunas = [_cabecalho(str(titulo or "")) for titulo in cabecalho]
    faltando = [coluna for coluna in COLUNAS_OBRIGATORIAS if coluna not in colunas]
    if faltando:
        raise Conflito(
            "Faltam colunas no arquivo: " + ", ".join(faltando) + ". "
            "Use: matricula; nome; setor; turno; data_nascimento; cpf."
        )

    linhas: list[dict[str, str]] = []
    for valores in corpo:
        if not any(str(valor or "").strip() for valor in valores):
            continue  # linha em branco no meio ou no fim da planilha
        linha: dict[str, str] = {}
        for posicao, coluna in enumerate(colunas):
            if coluna and coluna not in linha:
                valor = valores[posicao] if posicao < len(valores) else ""
                linha[coluna] = str(valor or "").strip()
        linhas.append(linha)
    return linhas


def _tabela_do_csv(conteudo: bytes) -> list[list[str]]:
    for codificacao in ("utf-8-sig", "cp1252"):
        try:
            texto = conteudo.decode(codificacao)
            break
        except UnicodeDecodeError:
            continue
    else:  # pragma: no cover - cp1252 decodifica quase qualquer byte
        raise Conflito("Não foi possível ler o arquivo: codificação desconhecida.")

    amostra = texto[:4096]
    separador = ";" if amostra.count(";") >= amostra.count(",") else ","
    return [list(linha) for linha in csv.reader(io.StringIO(texto), delimiter=separador)]


def _celula_xlsx(valor: object, coluna: str) -> str:
    """Converte a célula do Excel no texto que o CSV traria.

    Data vira ISO. Número inteiro vem como float (1234.0) e vira "1234". O CPF
    digitado como número perde o zero da frente: com 9 ou 10 dígitos, ele é
    completado até 11. A matrícula não tem como ser recuperada — por isso a
    tela pede a coluna formatada como texto.
    """
    if valor is None:
        return ""
    if isinstance(valor, datetime):
        return valor.date().isoformat()
    if isinstance(valor, date):
        return valor.isoformat()
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    if isinstance(valor, int) and not isinstance(valor, bool):
        texto = str(valor)
        if coluna == "cpf" and 9 <= len(texto) < 11:
            texto = texto.zfill(11)
        return texto
    return str(valor).strip()


def _tabela_do_xlsx(conteudo: bytes) -> list[list[str]]:
    try:
        livro = load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True)
    except Exception as exc:  # openpyxl levanta tipos variados em arquivo corrompido
        raise Conflito("Não foi possível ler a planilha. Envie um .xlsx ou .csv válido.") from exc
    try:
        linhas = livro.worksheets[0].iter_rows(values_only=True)
        cabecalho = next(linhas, None)
        if cabecalho is None:
            return []
        colunas = [_cabecalho(str(titulo or "")) for titulo in cabecalho]
        tabela = [[str(titulo or "") for titulo in cabecalho]]
        for numero, valores in enumerate(linhas, start=1):
            if numero > LIMITE_LINHAS + 1:
                break  # a contagem de linhas acima recusa o arquivo
            tabela.append(
                [
                    _celula_xlsx(valor, colunas[posicao] if posicao < len(colunas) else "")
                    for posicao, valor in enumerate(valores)
                ]
            )
        return tabela
    finally:
        livro.close()


# --------------------------------------------------------------------------
# Carga
# --------------------------------------------------------------------------
@dataclass(slots=True)
class LinhaValida:
    numero: int
    matricula: str
    nome: str
    setor: str
    turno: str
    data_nascimento: date
    cpf_inicio: str


@dataclass(slots=True)
class ResumoCarga:
    lidas: int = 0
    novos: int = 0
    atualizados: int = 0
    desativados: int = 0
    criados: list[str] = field(default_factory=list)


def _validar(linhas: list[dict[str, str]]) -> list[LinhaValida]:
    """Confere todas as linhas antes de gravar qualquer uma.

    As mensagens citam só o número da linha e a matrícula: nunca a data nem o
    CPF, que não podem aparecer em tela nem em log.
    """
    validas: list[LinhaValida] = []
    erros: list[str] = []
    vistas: set[str] = set()
    hoje = date.today()

    for indice, linha in enumerate(linhas, start=2):  # linha 1 é o cabeçalho
        problemas: list[str] = []
        try:
            matricula = _normalizar_matricula(linha.get("matricula", ""))
        except ValueError as falha:
            matricula = ""
            problemas.append(str(falha).lower())

        nome = " ".join(linha.get("nome", "").split())
        setor = " ".join(linha.get("setor", "").split())
        turno = " ".join(linha.get("turno", "").split())
        if len(nome) < 3:
            problemas.append("nome vazio")
        if not setor:
            problemas.append("setor vazio")

        nascimento: date | None = None
        try:
            nascimento = ler_data(linha.get("data_nascimento", ""))
            if not date(1900, 1, 1) <= nascimento <= hoje:
                problemas.append("data de nascimento fora do intervalo possível")
        except ValueError as falha:
            problemas.append(str(falha))

        cpf = ""
        try:
            cpf = normalizar_cpf_inicio(linha.get("cpf", ""))
        except ValueError as falha:
            problemas.append(str(falha).lower())

        if matricula and matricula in vistas:
            problemas.append("matrícula repetida no arquivo")

        if problemas:
            rotulo = f"linha {indice}" + (f" (matrícula {matricula})" if matricula else "")
            erros.append(f"{rotulo}: " + "; ".join(problemas))
            continue

        vistas.add(matricula)
        validas.append(
            LinhaValida(indice, matricula, nome, setor, turno, nascimento, cpf)  # type: ignore[arg-type]
        )

    if erros:
        listados = erros[:LIMITE_ERROS_LISTADOS]
        resto = len(erros) - len(listados)
        raise Conflito(
            f"O arquivo tem {len(erros)} linha(s) com problema. Nada foi gravado.\n- "
            + "\n- ".join(listados)
            + (f"\n- e mais {resto} linha(s)." if resto else "")
        )
    return validas


def _faltantes(
    db: Session, validas: list[LinhaValida], criar_faltantes: bool
) -> tuple[dict[str, Setor], dict[str, Turno], list[str], list[str]]:
    """Setores e turnos citados no arquivo que ainda não existem no sistema."""
    setores = {_chave_nome(item.nome): item for item in db.scalars(select(Setor))}
    turnos = {_chave_nome(item.nome): item for item in db.scalars(select(Turno))}

    novos_setores = sorted(
        {linha.setor for linha in validas if _chave_nome(linha.setor) not in setores},
        key=_chave_nome,
    )
    novos_turnos = sorted(
        {
            linha.turno
            for linha in validas
            if linha.turno and _chave_nome(linha.turno) not in turnos
        },
        key=_chave_nome,
    )
    # Variantes do mesmo nome ("Produção" e "PRODUCAO") viram um só.
    novos_setores = list({_chave_nome(nome): nome for nome in novos_setores}.values())
    novos_turnos = list({_chave_nome(nome): nome for nome in novos_turnos}.values())

    if (novos_setores or novos_turnos) and not criar_faltantes:
        partes = []
        if novos_setores:
            partes.append("setores: " + ", ".join(novos_setores))
        if novos_turnos:
            partes.append("turnos: " + ", ".join(novos_turnos))
        raise Conflito(
            "O arquivo cita nomes que não existem no sistema ("
            + "; ".join(partes)
            + "). Corrija os nomes ou autorize a criação dos que faltam (opção na "
            "tela ou --criar-faltantes no comando). Nada foi gravado."
        )
    return setores, turnos, novos_setores, novos_turnos


def _organizacao(
    db: Session, validas: list[LinhaValida], criar_faltantes: bool, resumo: ResumoCarga
) -> tuple[dict[str, Setor], dict[str, Turno]]:
    setores, turnos, novos_setores, novos_turnos = _faltantes(db, validas, criar_faltantes)

    for nome in novos_setores:
        if _chave_nome(nome) in setores:
            continue
        setor = Setor(nome=nome, ativo=True)
        db.add(setor)
        setores[_chave_nome(nome)] = setor
        resumo.criados.append(f"setor {nome}")
    for nome in novos_turnos:
        if _chave_nome(nome) in turnos:
            continue
        turno = Turno(nome=nome, ativo=True)
        db.add(turno)
        turnos[_chave_nome(nome)] = turno
        resumo.criados.append(f"turno {nome}")
    db.flush()
    return setores, turnos


def carregar(
    db: Session,
    linhas: list[dict[str, str]],
    *,
    criar_faltantes: bool = False,
    desativar_ausentes: bool = False,
    ao_progresso: Callable[[int, int], None] | None = None,
) -> ResumoCarga:
    """Inclui ou atualiza a base pela matrícula. Tudo ou nada.

    ``desativar_ausentes`` serve à carga completa: quem não está no arquivo
    deixa de poder criar o cadastro (quem já tem senha continua entrando).
    Sem ele, o arquivo pode ser só um complemento — terceiros, admitidos.
    """
    chave = _chave()
    resumo = ResumoCarga(lidas=len(linhas))
    validas = _validar(linhas)
    setores, turnos = _organizacao(db, validas, criar_faltantes, resumo)

    existentes = {item.matricula: item for item in db.scalars(select(BaseColaborador))}
    agora = agora_utc()

    def calcular(linha: LinhaValida) -> str:
        return gerar_verificador(chave, linha.data_nascimento.isoformat(), linha.cpf_inicio)

    # Só o cálculo vai para as threads (o Argon2 solta o GIL); a sessão do
    # banco continua nesta, em ordem.
    with ThreadPoolExecutor(max_workers=CALCULOS_EM_PARALELO) as executor:
        verificadores = executor.map(calcular, validas)
        for posicao, (linha, verificador) in enumerate(
            zip(validas, verificadores, strict=True), start=1
        ):
            _gravar_linha(db, linha, verificador, setores, turnos, existentes, agora, resumo)
            if ao_progresso is not None:
                ao_progresso(posicao, len(validas))

    if desativar_ausentes:
        resumo.desativados = _desativar_ausentes(validas, existentes, agora)

    db.flush()
    return resumo


def _desativar_ausentes(
    validas: list[LinhaValida], existentes: dict[str, BaseColaborador], agora: datetime | None
) -> int:
    """Desativa quem está na base e não veio no arquivo. Sem ``agora``, só conta."""
    no_arquivo = {linha.matricula for linha in validas}
    total = 0
    for matricula, pessoa in existentes.items():
        if matricula not in no_arquivo and pessoa.ativo:
            total += 1
            if agora is not None:
                pessoa.ativo = False
                pessoa.atualizado_em = agora
    return total


def conferir(
    db: Session,
    linhas: list[dict[str, str]],
    *,
    criar_faltantes: bool = False,
    desativar_ausentes: bool = False,
) -> ResumoCarga:
    """O que a carga faria, sem gravar nada e sem gerar os códigos.

    Faz as mesmas validações da carga — um arquivo que passa aqui só falha na
    carga se a base mudar entre os dois passos.
    """
    _chave()  # sem a chave configurada, a carga também não andaria
    resumo = ResumoCarga(lidas=len(linhas))
    validas = _validar(linhas)
    _, _, novos_setores, novos_turnos = _faltantes(db, validas, criar_faltantes)
    resumo.criados = [f"setor {nome}" for nome in novos_setores] + [
        f"turno {nome}" for nome in novos_turnos
    ]

    existentes = {item.matricula: item for item in db.scalars(select(BaseColaborador))}
    for linha in validas:
        if linha.matricula in existentes:
            resumo.atualizados += 1
        else:
            resumo.novos += 1
    if desativar_ausentes:
        resumo.desativados = _desativar_ausentes(validas, existentes, None)
    return resumo


def _gravar_linha(
    db: Session,
    linha: LinhaValida,
    verificador: str,
    setores: dict[str, Setor],
    turnos: dict[str, Turno],
    existentes: dict[str, BaseColaborador],
    agora: datetime,
    resumo: ResumoCarga,
) -> None:
    setor = setores[_chave_nome(linha.setor)]
    turno = turnos.get(_chave_nome(linha.turno)) if linha.turno else None

    pessoa = existentes.get(linha.matricula)
    if pessoa is None:
        pessoa = BaseColaborador(matricula=linha.matricula, carregado_em=agora, tentativas=0)
        db.add(pessoa)
        existentes[linha.matricula] = pessoa
        resumo.novos += 1
    else:
        resumo.atualizados += 1

    pessoa.nome_completo = linha.nome
    pessoa.setor_id = setor.id
    pessoa.turno_id = turno.id if turno else None
    pessoa.verificador_hash = verificador
    pessoa.ativo = True
    pessoa.tentativas = 0
    pessoa.bloqueado_ate = None
    pessoa.atualizado_em = agora


def limpar(db: Session) -> int:
    """Apaga a base inteira e as tentativas registradas (fim da campanha)."""
    total = db.scalar(select(func.count(BaseColaborador.id))) or 0
    db.execute(delete(BaseColaborador))
    db.execute(delete(TentativaIdentificacao))
    db.flush()
    return total


def editar(
    db: Session,
    pessoa: BaseColaborador,
    *,
    alteracoes: dict[str, object],
) -> tuple[dict[str, object], dict[str, object], Usuario | None]:
    """Corrige matrícula, nome, setor, turno ou a conferência de uma pessoa.

    Devolve o antes e o depois para a auditoria — sem data nem CPF: quando a
    conferência é refeita, o registro diz só que ela foi redefinida. Refazer
    a conferência também zera as tentativas erradas, como faz a carga.

    Nome, setor e turno mudam só na base (a conta se corrige em Usuários). A
    matrícula é diferente: base e conta se ligam por ela, então a conta de
    quem já se cadastrou muda junto — senão a pessoa poderia criar uma
    segunda conta com a matrícula nova. Essa conta é devolvida para a
    auditoria. A conta de um Superadmin não muda por aqui.
    """
    conta: Usuario | None = None
    nova_matricula = alteracoes.get("matricula")
    if isinstance(nova_matricula, str) and nova_matricula != pessoa.matricula:
        if db.scalar(
            select(BaseColaborador.id).where(BaseColaborador.matricula == nova_matricula)
        ):
            raise Conflito(f"A matrícula {nova_matricula} já está na base, em outra pessoa.")
        if db.scalar(select(Usuario.id).where(Usuario.matricula == nova_matricula)):
            raise Conflito(f"Já existe uma conta com a matrícula {nova_matricula}.")
        conta = db.scalar(select(Usuario).where(Usuario.matricula == pessoa.matricula))
        if conta is not None and conta.perfil is PerfilUsuario.ADMIN:
            raise Conflito(
                "Esta matrícula é de um Superadmin; a matrícula dele não muda por aqui."
            )
    else:
        nova_matricula = None

    if "setor_id" in alteracoes:
        if alteracoes["setor_id"] is None:
            raise Conflito("Escolha o setor: toda pessoa da base tem um.")
        if db.get(Setor, alteracoes["setor_id"]) is None:
            raise NaoEncontrado("Setor informado não existe.")
    if alteracoes.get("turno_id") is not None and db.get(Turno, alteracoes["turno_id"]) is None:
        raise NaoEncontrado("Turno informado não existe.")

    antes: dict[str, object] = {}
    novos: dict[str, object] = {}
    if nova_matricula is not None:
        antes["matricula"] = pessoa.matricula
        novos["matricula"] = nova_matricula
        pessoa.matricula = nova_matricula
        if conta is not None:
            conta.matricula = nova_matricula
            novos["conta_atualizada"] = True
    for campo in ("nome_completo", "setor_id", "turno_id"):
        if campo in alteracoes and alteracoes[campo] != getattr(pessoa, campo):
            antes[campo] = getattr(pessoa, campo)
            novos[campo] = alteracoes[campo]
            setattr(pessoa, campo, alteracoes[campo])

    data_nascimento = alteracoes.get("data_nascimento")
    cpf_inicio = alteracoes.get("cpf_inicio")
    if isinstance(data_nascimento, date) and isinstance(cpf_inicio, str):
        pessoa.verificador_hash = gerar_verificador(
            _chave(), data_nascimento.isoformat(), cpf_inicio
        )
        pessoa.tentativas = 0
        pessoa.bloqueado_ate = None
        novos["conferencia"] = "redefinida"

    if not novos:
        raise Conflito("Nada mudou.")
    pessoa.atualizado_em = agora_utc()
    db.flush()
    return antes, novos, conta


# --------------------------------------------------------------------------
# Conferência no primeiro acesso
# --------------------------------------------------------------------------
def obter_ativo(db: Session, matricula: str) -> BaseColaborador | None:
    pessoa = db.scalar(
        select(BaseColaborador).where(BaseColaborador.matricula == canonica(matricula))
    )
    return pessoa if pessoa is not None and pessoa.ativo else None


def _limitar_aparelho(db: Session, ip: str | None, agora: datetime) -> None:
    if not ip:
        return
    desde = agora - timedelta(minutes=settings.cadastro_bloqueio_minutos)
    recentes = (
        db.scalar(
            select(func.count(TentativaIdentificacao.id)).where(
                TentativaIdentificacao.ip == ip, TentativaIdentificacao.criado_em >= desde
            )
        )
        or 0
    )
    if recentes >= settings.cadastro_max_tentativas_ip:
        raise ExcessoDeTentativas(
            "Muitas tentativas a partir deste aparelho. Aguarde alguns minutos e tente de "
            "novo, ou procure a gestão da qualidade."
        )


def _registrar_falha(
    db: Session, pessoa: BaseColaborador | None, ip: str | None, agora: datetime
) -> None:
    if pessoa is not None:
        pessoa.tentativas += 1
        if pessoa.tentativas >= settings.cadastro_max_tentativas:
            pessoa.bloqueado_ate = agora + timedelta(minutes=settings.cadastro_bloqueio_minutos)
            pessoa.tentativas = 0
    if ip:
        db.add(TentativaIdentificacao(ip=ip, criado_em=agora))
    db.execute(
        delete(TentativaIdentificacao).where(
            TentativaIdentificacao.criado_em < agora - timedelta(days=1)
        )
    )


def conferir_identidade(
    db: Session,
    *,
    matricula: str,
    data_nascimento: date,
    cpf_inicio: str,
    ip: str | None,
) -> BaseColaborador:
    """Confere os dados com a base. A falha é gravada antes do erro.

    A mesma mensagem serve para matrícula fora da base, desativada ou dados
    errados: a resposta não diz qual dos três aconteceu.
    """
    chave = _chave()
    agora = agora_utc()
    _limitar_aparelho(db, ip, agora)

    pessoa = db.scalar(
        select(BaseColaborador).where(BaseColaborador.matricula == canonica(matricula))
    )
    if (
        pessoa is not None
        and pessoa.bloqueado_ate is not None
        and garantir_utc(pessoa.bloqueado_ate) > agora
    ):
        raise ExcessoDeTentativas(
            "Muitas tentativas para esta matrícula. Tente de novo em "
            f"{settings.cadastro_bloqueio_minutos} minutos ou procure a gestão da qualidade."
        )

    verificador = pessoa.verificador_hash if pessoa is not None and pessoa.ativo else None
    confere = conferir_verificador(chave, data_nascimento.isoformat(), cpf_inicio, verificador)
    if pessoa is None or not confere:
        _registrar_falha(db, pessoa, ip, agora)
        # A sessão da requisição não grava nada sozinha: sem este commit, o
        # erro abaixo descartaria a contagem e o limite nunca chegaria.
        db.commit()
        raise Conflito(ERRO_NAO_CONFERE)

    pessoa.tentativas = 0
    pessoa.bloqueado_ate = None
    return pessoa
