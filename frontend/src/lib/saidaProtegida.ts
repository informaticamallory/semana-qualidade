/**
 * Saída protegida da estação: enquanto a partida está em andamento, a tela do
 * desafio registra aqui o aviso a mostrar antes de sair. A navegação dentro do
 * app é barrada pelo próprio desafio (``useBlocker``); o Sair da conta, que
 * fica no cabeçalho, consulta este registro antes de encerrar a sessão.
 */
let mensagemAtual: string | null = null

export function protegerSaida(mensagem: string | null): void {
  mensagemAtual = mensagem
}

/** O aviso a mostrar, ou ``null`` quando a saída está livre. */
export function saidaProtegida(): string | null {
  return mensagemAtual
}
