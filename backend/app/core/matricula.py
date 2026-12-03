"""Forma canônica da matrícula (RE).

A matrícula é texto: zeros à esquerda contam ("0174" e "174" são pessoas
diferentes). A única exceção é o prefixo "00" do crachá antigo, que saiu: um
RE numérico de 6 dígitos começando com "00" é guardado sem ele ("000174" vira
"0174"). Assim quem digita do jeito antigo ou do novo chega à mesma conta.

A migração ``0010_matricula_sem_prefixo_00`` aplica a mesma regra aos dados
que já estavam no banco.
"""

from __future__ import annotations

PREFIXO_ANTIGO = "00"


def canonica(valor: str) -> str:
    """Limpa espaços, põe em maiúsculas e tira o prefixo "00" do crachá antigo."""
    limpo = valor.strip().upper()
    if len(limpo) == 6 and limpo.isdigit() and limpo.startswith(PREFIXO_ANTIGO):
        return limpo[len(PREFIXO_ANTIGO) :]
    return limpo
