"""Partida: a única passagem de um participante por uma estação.

O dossiê SDQ26 define que cada colaborador joga uma única vez em cada estação
e que a estação conta como concluída para os brindes do dia quando a partida
começa, mesmo que a pessoa feche a página antes do fim (vale o último
progresso). A restrição única (campanha, usuário, estação) garante a partida
única no banco, não só na tela.

Nas estações de perguntas (Fazer, Avaliar) a partida marca o começo e o fim;
cada pergunta continua sendo uma ``Resposta``. Nas estações-jogo (Perceber,
Decidir, Agir, Melhorar) ``estado`` guarda o jogo **no servidor**: o gabarito,
a ordem sorteada das cartas e o relógio nunca saem daqui.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, DataHora, JSONPortavel


class Partida(Base):
    __tablename__ = "partidas"
    __table_args__ = (
        UniqueConstraint("campanha_id", "usuario_id", "estacao_id", name="uq_partida_estacao"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campanha_id: Mapped[int] = mapped_column(
        ForeignKey("campanhas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    estacao_id: Mapped[int] = mapped_column(
        ForeignKey("estacoes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Pergunta-jogo da estação; vazio nas estações de perguntas comuns.
    questao_id: Mapped[int | None] = mapped_column(ForeignKey("questoes.id", ondelete="SET NULL"))

    iniciada_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)
    atualizada_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)
    encerrada_em: Mapped[datetime | None] = mapped_column(DataHora)
    # concluida | abandonada (encerrada na homologação com o último progresso)
    # | tempo_esgotado (o tempo da estação acabou; vale o que foi feito)
    motivo_fim: Mapped[str | None] = mapped_column(String(40))

    # Tempo da estação que valeu para esta partida e quando o relógio começou
    # (no "Começar"). Vazios = partida sem tempo. Gravados aqui para que mudar
    # a estação depois não mude uma partida já começada.
    tempo_limite_segundos: Mapped[int | None] = mapped_column(Integer)
    cronometro_desde: Mapped[datetime | None] = mapped_column(DataHora)

    # Estado do jogo, só no servidor. Nunca é enviado inteiro ao navegador:
    # cada motor de jogo decide o que a tela pode ver (``visivel``).
    estado: Mapped[dict[str, Any]] = mapped_column(JSONPortavel, default=dict, nullable=False)
    # Jogadas com o horário do servidor: a trilha que explica a pontuação.
    eventos: Mapped[list[Any]] = mapped_column(JSONPortavel, default=list, nullable=False)

    @property
    def encerrada(self) -> bool:
        return self.encerrada_em is not None
