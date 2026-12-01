import { ArrowDown, ArrowUp, Grid3x3, Undo2 } from 'lucide-react'
import { useRef, useState, type MouseEvent } from 'react'
import { Botao, Selecao } from '@/componentes/ui'
import { urlArquivo } from '@/lib/api'
import type { QuestaoParticipante } from '@/lib/tipos'

export type ConteudoResposta = Record<string, unknown>

/**
 * Se a resposta já pode ser enviada.
 *
 * A mesma regra vale no desafio real e no modo de teste do gestor: o teste não
 * deve aceitar o que o participante não conseguiria enviar.
 */
export function respostaPreenchida(
  questao: QuestaoParticipante,
  conteudo: ConteudoResposta,
): boolean {
  switch (questao.tipo) {
    case 'CHECKBOX':
      return ((conteudo.alternativas_ids as number[]) ?? []).length > 0
    case 'DESCRITIVA': {
      const texto = ((conteudo.texto as string) ?? '').trim()
      return texto.length >= (questao.min_caracteres ?? 1)
    }
    case 'ORDENAR_ETAPAS':
      return true
    case 'ASSOCIACAO':
      return ((conteudo.pares as unknown[]) ?? []).length === questao.alternativas.length
    case 'ENCONTRE_ERROS':
      return ((conteudo.cliques as unknown[]) ?? []).length > 0
    default:
      return conteudo.alternativa_id !== undefined
  }
}

interface CampoRespostaProps {
  questao: QuestaoParticipante
  valor: ConteudoResposta
  aoMudar: (conteudo: ConteudoResposta) => void
  desabilitado?: boolean
}

/**
 * Formulário de resposta, por tipo de pergunta.
 *
 * Nenhum tipo usa arrastar e soltar como único caminho: ordenação tem botões
 * de subir e descer, associação usa listas de seleção e a identificação de
 * erros oferece uma grade de zonas navegável por teclado (seção 23.1).
 */
export function CampoResposta({
  questao,
  valor,
  aoMudar,
  desabilitado = false,
}: CampoRespostaProps) {
  switch (questao.tipo) {
    case 'MULTIPLA_ESCOLHA':
    case 'VERDADEIRO_FALSO':
    case 'DECISAO_SITUACIONAL':
      return (
        <EscolhaUnica
          questao={questao}
          valor={valor}
          aoMudar={aoMudar}
          desabilitado={desabilitado}
        />
      )
    case 'CHECKBOX':
      return (
        <MultiplaSelecao
          questao={questao}
          valor={valor}
          aoMudar={aoMudar}
          desabilitado={desabilitado}
        />
      )
    case 'DESCRITIVA':
      return (
        <Descritiva
          questao={questao}
          valor={valor}
          aoMudar={aoMudar}
          desabilitado={desabilitado}
        />
      )
    case 'ORDENAR_ETAPAS':
      return (
        <Ordenacao
          questao={questao}
          valor={valor}
          aoMudar={aoMudar}
          desabilitado={desabilitado}
        />
      )
    case 'ASSOCIACAO':
      return (
        <Associacao
          questao={questao}
          valor={valor}
          aoMudar={aoMudar}
          desabilitado={desabilitado}
        />
      )
    case 'ENCONTRE_ERROS':
      return (
        <EncontreErros
          questao={questao}
          valor={valor}
          aoMudar={aoMudar}
          desabilitado={desabilitado}
        />
      )
  }
}

// --------------------------------------------------------------------------
function EscolhaUnica({ questao, valor, aoMudar, desabilitado }: CampoRespostaProps) {
  const escolhida = valor.alternativa_id as number | undefined
  const justificativa = (valor.justificativa as string) ?? ''
  const pedeJustificativa =
    questao.tipo === 'DECISAO_SITUACIONAL' && questao.justificativa !== 'NENHUMA'

  return (
    <div className="space-y-3">
      {questao.alternativas.map((alternativa) => (
        <label
          key={alternativa.id}
          className={`flex cursor-pointer items-start gap-3 rounded-xl border px-4 py-3 text-sm transition-colors ${
            escolhida === alternativa.id
              ? 'border-azul-600 bg-azul-50'
              : 'border-slate-200 hover:bg-slate-50'
          }`}
        >
          <input
            type="radio"
            name={`questao-${questao.id}`}
            checked={escolhida === alternativa.id}
            disabled={desabilitado}
            onChange={() => aoMudar({ ...valor, alternativa_id: alternativa.id })}
            className="mt-0.5 h-5 w-5 shrink-0 accent-azul-900"
          />
          <span className="text-slate-700">{alternativa.texto}</span>
        </label>
      ))}

      {pedeJustificativa && (
        <div className="pt-2">
          <label className="rotulo" htmlFor={`justificativa-${questao.id}`}>
            Justifique sua escolha
            {questao.justificativa === 'OPCIONAL' && ' (opcional)'}
          </label>
          <textarea
            id={`justificativa-${questao.id}`}
            rows={3}
            value={justificativa}
            disabled={desabilitado}
            onChange={(e) => aoMudar({ ...valor, justificativa: e.target.value })}
            className="w-full rounded-xl border border-slate-300 px-4 py-3 text-base text-slate-900 focus:border-laranja-500 disabled:bg-slate-50"
          />
        </div>
      )}
    </div>
  )
}

// --------------------------------------------------------------------------
function MultiplaSelecao({ questao, valor, aoMudar, desabilitado }: CampoRespostaProps) {
  const escolhidas = (valor.alternativas_ids as number[]) ?? []

  function alternar(id: number) {
    const novas = escolhidas.includes(id)
      ? escolhidas.filter((item) => item !== id)
      : [...escolhidas, id]
    aoMudar({ alternativas_ids: novas })
  }

  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-600">Marque todas as alternativas que se aplicam.</p>
      {questao.alternativas.map((alternativa) => (
        <label
          key={alternativa.id}
          className={`flex cursor-pointer items-start gap-3 rounded-xl border px-4 py-3 text-sm transition-colors ${
            escolhidas.includes(alternativa.id)
              ? 'border-azul-600 bg-azul-50'
              : 'border-slate-200 hover:bg-slate-50'
          }`}
        >
          <input
            type="checkbox"
            checked={escolhidas.includes(alternativa.id)}
            disabled={desabilitado}
            onChange={() => alternar(alternativa.id)}
            className="mt-0.5 h-5 w-5 shrink-0 accent-azul-900"
          />
          <span className="text-slate-700">{alternativa.texto}</span>
        </label>
      ))}
    </div>
  )
}

// --------------------------------------------------------------------------
function Descritiva({ questao, valor, aoMudar, desabilitado }: CampoRespostaProps) {
  const texto = (valor.texto as string) ?? ''
  const minimo = questao.min_caracteres ?? 0
  const maximo = questao.max_caracteres ?? 0
  const curto = minimo > 0 && texto.trim().length > 0 && texto.trim().length < minimo

  return (
    <div>
      <textarea
        rows={7}
        value={texto}
        disabled={desabilitado}
        maxLength={maximo || undefined}
        onChange={(e) => aoMudar({ texto: e.target.value })}
        aria-label="Sua resposta"
        className="w-full rounded-xl border border-slate-300 px-4 py-3 text-base text-slate-900 focus:border-laranja-500 disabled:bg-slate-50"
      />
      <p className={`mt-1.5 text-xs ${curto ? 'font-semibold text-laranja-700' : 'text-slate-500'}`}>
        {texto.trim().length} caractere(s)
        {minimo ? ` · mínimo de ${minimo}` : ''}
        {maximo ? ` · máximo de ${maximo}` : ''}
      </p>
    </div>
  )
}

// --------------------------------------------------------------------------
function Ordenacao({ questao, valor, aoMudar, desabilitado }: CampoRespostaProps) {
  // A ordem inicial é a que o servidor entregou, já embaralhada.
  const ordem =
    (valor.ordem as number[]) ?? questao.alternativas.map((item) => item.id)
  const textos = new Map(questao.alternativas.map((item) => [item.id, item.texto]))

  function mover(indice: number, direcao: -1 | 1) {
    const destino = indice + direcao
    if (destino < 0 || destino >= ordem.length) return
    const nova = [...ordem]
    ;[nova[indice], nova[destino]] = [nova[destino], nova[indice]]
    aoMudar({ ordem: nova })
  }

  return (
    <div>
      <p className="mb-3 text-sm text-slate-600">
        Coloque as etapas na ordem correta, da primeira para a última.
      </p>
      <ol className="space-y-2">
        {ordem.map((id, indice) => (
          <li
            key={id}
            className="flex items-center gap-3 rounded-xl border border-slate-200 px-4 py-3"
          >
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-azul-900 text-sm font-bold text-white">
              {indice + 1}
            </span>
            <span className="min-w-0 flex-1 text-sm text-slate-700">{textos.get(id)}</span>
            <div className="flex shrink-0 gap-1">
              <button
                type="button"
                onClick={() => mover(indice, -1)}
                disabled={desabilitado || indice === 0}
                aria-label={`Mover "${textos.get(id)}" para cima`}
                className="rounded-lg p-2 text-slate-500 transition-colors hover:bg-slate-100 disabled:opacity-30"
              >
                <ArrowUp className="h-4 w-4" aria-hidden />
              </button>
              <button
                type="button"
                onClick={() => mover(indice, 1)}
                disabled={desabilitado || indice === ordem.length - 1}
                aria-label={`Mover "${textos.get(id)}" para baixo`}
                className="rounded-lg p-2 text-slate-500 transition-colors hover:bg-slate-100 disabled:opacity-30"
              >
                <ArrowDown className="h-4 w-4" aria-hidden />
              </button>
            </div>
          </li>
        ))}
      </ol>
    </div>
  )
}

// --------------------------------------------------------------------------
function Associacao({ questao, valor, aoMudar, desabilitado }: CampoRespostaProps) {
  const pares = (valor.pares as { a: number; b: string }[]) ?? []
  const escolhaDe = (alternativaId: number) =>
    pares.find((par) => par.a === alternativaId)?.b ?? ''

  function definir(alternativaId: number, slot: string) {
    const semEste = pares.filter((par) => par.a !== alternativaId && par.b !== slot)
    aoMudar({ pares: slot ? [...semEste, { a: alternativaId, b: slot }] : semEste })
  }

  const usados = new Set(pares.map((par) => par.b))

  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-600">
        Para cada item da esquerda, escolha o par correspondente.
      </p>
      {questao.alternativas.map((alternativa) => (
        <div
          key={alternativa.id}
          className="grid gap-3 rounded-xl border border-slate-200 p-4 sm:grid-cols-2 sm:items-center"
        >
          <p className="text-sm font-semibold text-slate-700">{alternativa.texto}</p>
          <Selecao
            rotulo={`Par de "${alternativa.texto}"`}
            value={escolhaDe(alternativa.id)}
            disabled={desabilitado}
            onChange={(e) => definir(alternativa.id, e.target.value)}
          >
            <option value="">Escolha…</option>
            {questao.pares.map((par) => (
              <option
                key={par.id}
                value={par.id}
                disabled={usados.has(par.id) && escolhaDe(alternativa.id) !== par.id}
              >
                {par.texto}
              </option>
            ))}
          </Selecao>
        </div>
      ))}
    </div>
  )
}

// --------------------------------------------------------------------------
function EncontreErros({ questao, valor, aoMudar, desabilitado }: CampoRespostaProps) {
  const cliques = (valor.cliques as { x: number; y: number }[]) ?? []
  const [porZonas, setPorZonas] = useState(false)
  const imagemRef = useRef<HTMLImageElement>(null)

  const limite = questao.max_cliques ?? questao.quantidade_erros ?? 1
  const linhas = questao.grade_linhas ?? 6
  const colunas = questao.grade_colunas ?? 6
  const imagem = urlArquivo(questao.imagem_url)

  function marcar(x: number, y: number) {
    if (desabilitado || cliques.length >= limite) return
    aoMudar({ cliques: [...cliques, { x: Number(x.toFixed(4)), y: Number(y.toFixed(4)) }] })
  }

  function aoClicar(evento: MouseEvent<HTMLDivElement>) {
    if (!imagemRef.current) return
    const area = imagemRef.current.getBoundingClientRect()
    marcar((evento.clientX - area.left) / area.width, (evento.clientY - area.top) / area.height)
  }

  function desfazer() {
    aoMudar({ cliques: cliques.slice(0, -1) })
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm font-semibold text-slate-700">
          Encontre {questao.quantidade_erros} ponto(s) de atenção ·{' '}
          <span className="text-laranja-700">
            {cliques.length} de {limite} marcação(ões)
          </span>
        </p>
        <div className="flex gap-2">
          <Botao
            variante="sutil"
            disabled={desabilitado || cliques.length === 0}
            onClick={desfazer}
            iconeEsquerda={<Undo2 className="h-4 w-4" aria-hidden />}
          >
            Desfazer
          </Botao>
          <Botao
            variante="sutil"
            onClick={() => setPorZonas((ativo) => !ativo)}
            iconeEsquerda={<Grid3x3 className="h-4 w-4" aria-hidden />}
          >
            {porZonas ? 'Ocultar zonas' : 'Marcar por zonas'}
          </Botao>
        </div>
      </div>

      {imagem && (
        <div
          onClick={aoClicar}
          className="relative inline-block max-w-full overflow-hidden rounded-xl border border-slate-200"
        >
          <img
            ref={imagemRef}
            src={imagem}
            alt="Imagem do desafio"
            className="block w-full select-none"
            draggable={false}
          />
          {cliques.map((clique, indice) => (
            <span
              key={indice}
              style={{ left: `${clique.x * 100}%`, top: `${clique.y * 100}%` }}
              className="absolute flex h-9 w-9 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full border-4 border-laranja-500 bg-laranja-500/30 text-xs font-bold text-white"
              aria-hidden
            >
              {indice + 1}
            </span>
          ))}
        </div>
      )}

      {/* Alternativa acessível ao clique: zonas navegáveis por teclado. */}
      {porZonas && (
        <div>
          <p className="mb-2 text-sm text-slate-600">
            Escolha a zona onde está o ponto de atenção. A imagem está dividida em{' '}
            {linhas} × {colunas} zonas.
          </p>
          <div
            role="group"
            aria-label="Zonas da imagem"
            className="grid gap-1"
            style={{ gridTemplateColumns: `repeat(${colunas}, minmax(0, 1fr))` }}
          >
            {Array.from({ length: linhas * colunas }, (_, indice) => {
              const linha = Math.floor(indice / colunas) + 1
              const coluna = (indice % colunas) + 1
              return (
                <button
                  key={indice}
                  type="button"
                  disabled={desabilitado || cliques.length >= limite}
                  onClick={() =>
                    marcar((coluna - 0.5) / colunas, (linha - 0.5) / linhas)
                  }
                  aria-label={`Linha ${linha}, coluna ${coluna}`}
                  className="min-h-11 rounded-lg border border-slate-200 text-[10px] font-semibold text-slate-500 transition-colors hover:bg-azul-50 disabled:opacity-40"
                >
                  {linha}.{coluna}
                </button>
              )
            })}
          </div>
        </div>
      )}
    </div>
  )
}
