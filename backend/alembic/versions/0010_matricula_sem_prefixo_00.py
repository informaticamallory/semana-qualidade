"""matrícula sem o prefixo "00" do crachá antigo

O crachá novo não traz mais o "00" na frente: "000174" passou a ser "0174".
O sistema agora guarda a matrícula nessa forma (``app.core.matricula``) e esta
migração leva os dados que já existiam para ela:

* ``usuarios`` e ``base_colaboradores``: RE numérico de 6 dígitos começando
  com "00" perde esses dois caracteres. A conta continua a mesma (senha,
  pontos, respostas e conquistas ficam ligados pelo id, não pela matrícula);
* conflito: se a forma nova já existe na mesma tabela, nada é apagado. Na
  base do RH a linha antiga é só desativada (a nova vale); em ``usuarios`` a
  conta antiga fica como está e o caso é avisado no log, para a gestão
  resolver à mão. A migração nunca falha por causa disso, porque roda na
  subida do container.

A regra está repetida aqui de propósito: a migração precisa continuar dando o
mesmo resultado mesmo que o código do app mude depois.

Revision ID: 0010_matricula_sem_prefixo_00
Revises: 0009_tripulacoes_editaveis
Create Date: 2026-12-03 10:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0010_matricula_sem_prefixo_00"
down_revision: str | None = "0009_tripulacoes_editaveis"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _sem_prefixo(matricula: str) -> str | None:
    """Forma nova da matrícula, ou ``None`` se ela já está certa."""
    if len(matricula) == 6 and matricula.isdigit() and matricula.startswith("00"):
        return matricula[2:]
    return None


def _migrar(tabela: str, *, desativar_em_conflito: bool) -> None:
    conexao = op.get_bind()
    linhas = conexao.execute(sa.text(f"SELECT id, matricula FROM {tabela}")).all()
    existentes = {matricula for _, matricula in linhas}

    for id_, matricula in linhas:
        nova = _sem_prefixo(matricula)
        if nova is None:
            continue
        if nova in existentes:
            if desativar_em_conflito:
                conexao.execute(
                    sa.text(f"UPDATE {tabela} SET ativo = :falso WHERE id = :id"),
                    {"falso": False, "id": id_},
                )
                print(
                    f"[0010] {tabela} id={id_}: a forma sem '00' já existe; "
                    "a linha antiga foi desativada."
                )
            else:
                print(
                    f"[0010] {tabela} id={id_}: a forma sem '00' já existe; "
                    "a conta antiga ficou como estava. Confira à mão."
                )
            continue
        conexao.execute(
            sa.text(f"UPDATE {tabela} SET matricula = :nova WHERE id = :id"),
            {"nova": nova, "id": id_},
        )
        existentes.discard(matricula)
        existentes.add(nova)


def upgrade() -> None:
    _migrar("usuarios", desativar_em_conflito=False)
    _migrar("base_colaboradores", desativar_em_conflito=True)


def downgrade() -> None:
    # Sem volta: não há como saber quais matrículas tinham o "00" antes. Os
    # dados continuam válidos na versão anterior (só exigem digitar a forma
    # curta).
    pass
