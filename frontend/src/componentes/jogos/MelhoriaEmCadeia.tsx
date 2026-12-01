import { ArrowDown } from 'lucide-react'
import { Fragment, useState, type ReactNode } from 'react'
import { TOM_AVISO, type Aviso, type ControleDoJogo } from './controle'
import {
  ETIQUETA,
  LETRA,
  LICAO,
  NUMERO_GRANDE,
  OPCAO,
  OPCAO_CERTA,
  OPCAO_ERRADA,
  OPCAO_LIVRE,
  PLACAR,
} from './estilo'

interface VisivelCadeia {
  problema: string
  niveis_total: number
  nivel: number
  causas: string[]
  pontos: number
  etapa: 'porques' | 'melhoria' | 'fim'
  pergunta?: string
  opcoes?: { texto: string; descartada?: boolean }[]
  melhoria?: {
    pergunta: string
    opcoes: { texto: string; tipo: 'no' | 'part' | 'ok' }[]
    escolhida: number
    explicacao: string
  }
  classificacao?: { titulo: string; texto: string }
  licao?: string | null
}

const LETRAS = 'ABC'

/** A seta entre dois degraus da escada, como no original. */
function Seta() {
  return (
    <li aria-hidden className="flex h-6 items-center pl-4 text-slate-600">
      <ArrowDown className="h-5 w-5" />
    </li>
  )
}

function Degrau({
  rotulo,
  tom,
  children,
}: {
  rotulo?: string
  tom: 'problema' | 'porque' | 'proximo' | 'causa'
  children: ReactNode
}) {
  const estilo = {
    problema: 'bg-azul-900 text-white',
    porque: 'border-2 border-emerald-600 bg-emerald-50 text-slate-900',
    proximo: 'border-2 border-dashed border-slate-200 font-semibold text-slate-600',
    causa: 'bg-amarelo-400 text-azul-900',
  }[tom]
  const corRotulo = {
    problema: 'opacity-80',
    porque: 'text-emerald-700',
    proximo: '',
    causa: 'text-azul-900',
  }[tom]
  return (
    <li className={`rounded-xl px-3.5 py-2.5 text-[15px] leading-snug ${estilo}`}>
      {rotulo && <small className={`mb-0.5 block text-xs font-bold ${corRotulo}`}>{rotulo}</small>}
      {children}
    </li>
  )
}

/**
 * Melhorar · Melhoria em Cadeia, parte 1: "Por quê, por quê?".
 *
 * A causa errada fica desabilitada e a pessoa tenta de novo; o nível só vale
 * pontos se acertar de primeira — quem confere é o servidor.
 */
export function MelhoriaEmCadeia({ controle }: { controle: ControleDoJogo }) {
  const jogo = controle.jogo as unknown as VisivelCadeia
  const [aviso, setAviso] = useState<Aviso | null>(null)

  async function escolher(indice: number) {
    const tipo = jogo.etapa === 'melhoria' ? 'melhoria' : 'causa'
    const resposta = await controle.jogar({ tipo, opcao: indice })
    const retorno = resposta?.retorno
    if (!retorno) return
    if (retorno.resultado === 'certa') {
      const pontos = Number(retorno.pontos ?? 0)
      setAviso({
        tom: 'ok',
        titulo: pontos ? `Isso! +${pontos} pontos` : 'Agora sim!',
        texto: pontos
          ? 'Você chegou mais perto da causa.'
          : 'Sem pontos desta vez, porque não foi na primeira tentativa.',
      })
    } else if (retorno.resultado === 'errada') {
      setAviso({
        tom: 'erro',
        titulo: 'Esse porquê não leva à causa.',
        texto: `${retorno.feedback ?? ''} Tente outra opção.`,
      })
    } else {
      setAviso(null)
    }
  }

  const escada = (final: boolean) => (
    <ol>
      <Degrau rotulo="Problema" tom="problema">
        {jogo.problema}
      </Degrau>
      {jogo.causas.map((causa, indice) => {
        const raiz = final && indice === jogo.causas.length - 1
        return (
          <Fragment key={causa}>
            <Seta />
            <Degrau rotulo={raiz ? 'Causa' : `Por quê ${indice + 1}`} tom={raiz ? 'causa' : 'porque'}>
              {causa}
            </Degrau>
          </Fragment>
        )
      })}
      {!final && (
        <>
          <Seta />
          <Degrau tom="proximo">
            {jogo.nivel < jogo.niveis_total ? `Por quê ${jogo.nivel + 1}?` : 'Melhoria'}
          </Degrau>
        </>
      )}
    </ol>
  )

  if (jogo.etapa === 'fim' && jogo.melhoria) {
    const { melhoria } = jogo
    return (
      <div>
        <span className={ETIQUETA}>Resultado · Por quê, por quê?</span>
        <h2 className="mt-2 text-2xl font-bold text-slate-900">{jogo.classificacao?.titulo}</h2>
        <p className="mt-1 text-[15px] text-slate-600">{jogo.classificacao?.texto}</p>
        <p className={`mt-3 ${NUMERO_GRANDE}`}>
          {jogo.pontos}
          <span className="text-xl text-slate-600"> / 100 pontos</span>
        </p>
        <div className="mt-5 grid items-start gap-5 md:grid-cols-[minmax(0,.9fr)_minmax(0,1.1fr)]">
          {escada(true)}
          <div>
            <p className="mb-3 font-titulo text-xl font-bold text-slate-900">{melhoria.pergunta}</p>
            <ul className="grid gap-2.5">
              {melhoria.opcoes.map((opcao, indice) => (
                <li
                  key={opcao.texto}
                  className={`rounded-xl border-2 px-4 py-3.5 text-base leading-snug text-slate-900 ${
                    opcao.tipo === 'ok'
                      ? OPCAO_CERTA
                      : indice === melhoria.escolhida
                        ? opcao.tipo === 'part'
                          ? 'border-amarelo-400 bg-amarelo-50'
                          : OPCAO_ERRADA
                        : 'border-transparent bg-slate-50'
                  }`}
                >
                  {opcao.texto}
                </li>
              ))}
            </ul>
            <p className="mt-3 text-[15px] text-slate-900">{melhoria.explicacao}</p>
          </div>
        </div>
        {jogo.licao && (
          <p className={`mt-4 ${LICAO}`}>
            <b className="text-amarelo-400">Para levar para a rotina:</b> {jogo.licao}
          </p>
        )}
      </div>
    )
  }

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-2.5">
        <span className={ETIQUETA}>
          {jogo.etapa === 'melhoria'
            ? 'Parte 1 · Melhoria'
            : `Parte 1 · Por quê ${jogo.nivel + 1} de ${jogo.niveis_total}`}
        </span>
        <span className={PLACAR}>
          <b className="text-amarelo-400">{jogo.pontos}</b> pts
        </span>
      </div>
      <div className="mt-4 grid items-start gap-5 md:grid-cols-[minmax(0,.9fr)_minmax(0,1.1fr)]">
        {escada(jogo.etapa === 'melhoria')}
        <div>
          <p className="mb-3 font-titulo text-xl font-bold text-slate-900">{jogo.pergunta}</p>
          <div className="grid gap-2.5">
            {(jogo.opcoes ?? []).map((opcao, indice) => (
              <button
                key={opcao.texto}
                type="button"
                disabled={controle.enviando || opcao.descartada}
                onClick={() => void escolher(indice)}
                className={`${OPCAO} ${opcao.descartada ? OPCAO_ERRADA : OPCAO_LIVRE}`}
              >
                <span className={LETRA}>{LETRAS[indice]}</span>
                <span className="pt-0.5">{opcao.texto}</span>
              </button>
            ))}
          </div>
          {aviso && (
            <div
              className={`mt-3.5 rounded-xl border px-4 py-3 text-[15px] ${TOM_AVISO[aviso.tom]}`}
              role="status"
            >
              <b className="block">{aviso.titulo}</b>
              {aviso.texto}
            </div>
          )}
          {controle.erro && <p className="mt-2 text-sm text-red-700">{controle.erro}</p>}
        </div>
      </div>
    </div>
  )
}
