import type { TipoQuestao } from '@/lib/tipos'
import { CaminhosDaDecisao } from './CaminhosDaDecisao'
import { ContraORelogio } from './ContraORelogio'
import type { ControleDoJogo } from './controle'
import { MelhoriaEmCadeia } from './MelhoriaEmCadeia'
import { OlharDeQualidade } from './OlharDeQualidade'

/** Tipos de pergunta que são estações-jogo (jogadas uma a uma no servidor). */
export const TIPOS_DE_JOGO: ReadonlySet<TipoQuestao> = new Set<TipoQuestao>([
  'CENA_COM_ERROS',
  'CAMINHOS_DECISAO',
  'CONTRA_O_RELOGIO',
  'CADEIA_PORQUES',
])

export function JogoDaEstacao({ controle }: { controle: ControleDoJogo }) {
  switch (controle.jogo.jogo) {
    case 'CENA_COM_ERROS':
      return <OlharDeQualidade controle={controle} />
    case 'CAMINHOS_DECISAO':
      return <CaminhosDaDecisao controle={controle} />
    case 'CONTRA_O_RELOGIO':
      return <ContraORelogio controle={controle} />
    case 'CADEIA_PORQUES':
      return <MelhoriaEmCadeia controle={controle} />
    default:
      return null
  }
}
