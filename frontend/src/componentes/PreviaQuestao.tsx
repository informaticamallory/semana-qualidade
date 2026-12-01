import { Eye, Target } from 'lucide-react'
import { urlArquivo } from '@/lib/api'
import { formatarPontos } from '@/lib/formato'
import { ROTULO_TIPO_QUESTAO } from '@/lib/rotulos'
import type { QuestaoParticipante } from '@/lib/tipos'

/**
 * Pré-visualização do desafio como o colaborador o verá.
 *
 * Recebe exatamente o mesmo payload entregue ao participante, que não contém
 * gabarito (seção 11). Os controles ficam desabilitados: isto é conferência de
 * enunciado, não um simulado.
 */
export function PreviaQuestao({ questao }: { questao: QuestaoParticipante }) {
  const imagem = urlArquivo(questao.imagem_url)

  return (
    <div className="rounded-xl border-2 border-dashed border-azul-200 bg-azul-50/30 p-5">
      <p className="mb-4 inline-flex items-center gap-2 rounded-full bg-azul-900 px-3 py-1 text-[11px] font-bold uppercase tracking-wide text-white">
        <Eye className="h-3.5 w-3.5" aria-hidden />
        Como o colaborador vê
      </p>

      <h3 className="text-lg font-bold text-azul-900">{questao.titulo}</h3>
      <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-slate-700">
        {questao.enunciado}
      </p>

      {questao.instrucoes && (
        <p className="mt-2 text-xs text-slate-500">{questao.instrucoes}</p>
      )}

      {Number(questao.pontuacao_maxima) > 0 && (
        <p className="mt-2 text-xs font-semibold text-laranja-700">
          Vale até {formatarPontos(questao.pontuacao_maxima)} pontos
        </p>
      )}

      <fieldset disabled className="mt-5 space-y-3">
        {imagem && (
          <img
            src={imagem}
            alt="Imagem do desafio"
            className="w-full rounded-xl border border-slate-200"
          />
        )}

        {questao.tipo === 'ENCONTRE_ERROS' && (
          <div className="rounded-xl bg-white p-4 text-sm text-slate-700">
            <p className="inline-flex items-center gap-2 font-semibold">
              <Target className="h-4 w-4 text-laranja-500" aria-hidden />
              Encontre {questao.quantidade_erros} ponto(s) de atenção
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Até {questao.max_cliques} marcações. Quem não puder clicar na imagem escolhe
              pela lista de zonas ({questao.grade_linhas} × {questao.grade_colunas}),
              navegável pelo teclado.
            </p>
          </div>
        )}

        {(questao.tipo === 'MULTIPLA_ESCOLHA' ||
          questao.tipo === 'VERDADEIRO_FALSO' ||
          questao.tipo === 'DECISAO_SITUACIONAL' ||
          questao.tipo === 'CHECKBOX') &&
          questao.alternativas.map((alternativa) => (
            <label
              key={alternativa.id}
              className="flex items-start gap-3 rounded-xl bg-white px-4 py-3 text-sm"
            >
              <input
                type={questao.permite_multipla_selecao ? 'checkbox' : 'radio'}
                name={`previa-${questao.id}`}
                className="mt-0.5 h-5 w-5 shrink-0 accent-azul-900"
              />
              <span className="text-slate-700">{alternativa.texto}</span>
            </label>
          ))}

        {questao.tipo === 'ORDENAR_ETAPAS' && (
          <ol className="space-y-2">
            {questao.alternativas.map((alternativa, indice) => (
              <li
                key={alternativa.id}
                className="flex items-center gap-3 rounded-xl bg-white px-4 py-3 text-sm"
              >
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-xs font-bold text-slate-500">
                  {indice + 1}
                </span>
                <span className="text-slate-700">{alternativa.texto}</span>
              </li>
            ))}
          </ol>
        )}

        {questao.tipo === 'ASSOCIACAO' && (
          <div className="grid gap-3 sm:grid-cols-2">
            <ul className="space-y-2">
              {questao.alternativas.map((alternativa) => (
                <li
                  key={alternativa.id}
                  className="rounded-xl bg-white px-4 py-3 text-sm text-slate-700"
                >
                  {alternativa.texto}
                </li>
              ))}
            </ul>
            <ul className="space-y-2">
              {questao.pares.map((par) => (
                <li
                  key={par.id}
                  className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-700"
                >
                  {par.texto}
                </li>
              ))}
            </ul>
          </div>
        )}

        {questao.tipo === 'DESCRITIVA' && (
          <div>
            <textarea
              rows={4}
              placeholder="Resposta do colaborador"
              className="w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm"
            />
            {(questao.min_caracteres || questao.max_caracteres) && (
              <p className="mt-1 text-xs text-slate-500">
                {questao.min_caracteres ? `Mínimo de ${questao.min_caracteres}` : ''}
                {questao.min_caracteres && questao.max_caracteres ? ' e ' : ''}
                {questao.max_caracteres ? `máximo de ${questao.max_caracteres}` : ''}{' '}
                caracteres.
              </p>
            )}
          </div>
        )}

        {questao.tipo === 'DECISAO_SITUACIONAL' && questao.justificativa !== 'NENHUMA' && (
          <div>
            <label className="rotulo">
              Justificativa {questao.justificativa === 'OPCIONAL' ? '(opcional)' : ''}
            </label>
            <textarea
              rows={3}
              className="w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm"
            />
          </div>
        )}
      </fieldset>

      <p className="mt-4 text-xs text-slate-500">
        {ROTULO_TIPO_QUESTAO[questao.tipo]} · nenhuma resposta correta é enviada ao navegador
        antes do envio.
      </p>
    </div>
  )
}
