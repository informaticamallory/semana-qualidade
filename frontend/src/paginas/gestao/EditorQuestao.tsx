import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  Eye,
  FlaskConical,
  History,
  ImagePlus,
  Plus,
  Rocket,
  Save,
  Trash2,
} from "lucide-react";
import { useEffect, useState, type ChangeEvent } from "react";
import {
  Link,
  useLocation,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import {
  EditorRegioes,
  type RegiaoEditavel,
} from "@/componentes/EditorRegioes";
import { PreviaQuestao } from "@/componentes/PreviaQuestao";
import { TesteComoColaborador } from "@/componentes/TesteComoColaborador";
import {
  Alerta,
  Botao,
  Campo,
  Carregando,
  Cartao,
  Selecao,
} from "@/componentes/ui";
import { api, mensagemDeErro, urlArquivo } from "@/lib/api";
import { formatarDataHora } from "@/lib/formato";
import {
  DESCRICAO_TIPO_QUESTAO,
  ROTULO_ATITUDE,
  ROTULO_TIPO_QUESTAO,
  TIPOS_COM_ALTERNATIVAS,
} from "@/lib/rotulos";
import type {
  Estacao,
  QuestaoGestor,
  QuestaoParticipante,
  TipoQuestao,
  VersaoQuestao,
} from "@/lib/tipos";

interface AlternativaEditavel {
  texto: string;
  texto_par: string;
  correta: boolean;
  posicao_correta: number | null;
  peso: string;
  feedback: string;
}

function novaAlternativa(texto = ""): AlternativaEditavel {
  return {
    texto,
    texto_par: "",
    correta: false,
    posicao_correta: null,
    peso: "",
    feedback: "",
  };
}

const TIPOS: TipoQuestao[] = [
  "MULTIPLA_ESCOLHA",
  "CHECKBOX",
  "VERDADEIRO_FALSO",
  "DECISAO_SITUACIONAL",
  "ORDENAR_ETAPAS",
  "ASSOCIACAO",
  "DESCRITIVA",
  "ENCONTRE_ERROS",
];

const TIPOS_IMAGEM = ["image/jpeg", "image/png", "image/webp"];
/** O mesmo limite padrão do servidor (MAX_UPLOAD_MB). */
const LIMITE_IMAGEM_BYTES = 8 * 1024 * 1024;

function alternativasIniciais(tipo: TipoQuestao): AlternativaEditavel[] {
  if (tipo === "VERDADEIRO_FALSO") {
    return [novaAlternativa("Verdadeiro"), novaAlternativa("Falso")];
  }
  if (TIPOS_COM_ALTERNATIVAS.includes(tipo)) {
    return [novaAlternativa(), novaAlternativa()];
  }
  return [];
}

/**
 * Editor de uma pergunta, recriado a cada pergunta aberta.
 *
 * Sem a `key`, o React reaproveitava o formulário ao ir de uma pergunta para
 * outra sem sair desta tela (link direto, voltar do navegador): a pergunta
 * nova herdava os textos da anterior — inclusive o feedback, que chegava a ser
 * salvo e mostrado ao participante na pergunta errada.
 */
export default function EditorQuestao() {
  const { questaoId } = useParams<{ questaoId: string }>();
  return <FormularioQuestao key={questaoId} />;
}

function FormularioQuestao() {
  const { id, questaoId } = useParams<{ id: string; questaoId: string }>();
  const campanhaId = Number(id);
  const ehNova = questaoId === "nova";
  const navegar = useNavigate();
  const local = useLocation();
  const clienteQuery = useQueryClient();
  // ?estacao=… vem de "Criar primeira pergunta"; ?modo=testar, de "Visualizar".
  const [parametros] = useSearchParams();

  const [tipo, setTipo] = useState<TipoQuestao>("MULTIPLA_ESCOLHA");
  const [titulo, setTitulo] = useState("");
  const [enunciado, setEnunciado] = useState("");
  const [instrucoes, setInstrucoes] = useState("");
  const [estacaoId, setEstacaoId] = useState(
    ehNova ? (parametros.get("estacao") ?? "") : "",
  );
  const [pontuacao, setPontuacao] = useState("20.00");
  const [obrigatoria, setObrigatoria] = useState(true);
  const [feedbackCorreto, setFeedbackCorreto] = useState("");
  const [feedbackIncorreto, setFeedbackIncorreto] = useState("");
  const [explicacao, setExplicacao] = useState("");
  const [revisarSgq, setRevisarSgq] = useState(false);
  const [notaRevisao, setNotaRevisao] = useState("");
  const [alternativas, setAlternativas] = useState<AlternativaEditavel[]>(
    alternativasIniciais("MULTIPLA_ESCOLHA"),
  );
  const [regioes, setRegioes] = useState<RegiaoEditavel[]>([]);
  const [minCaracteres, setMinCaracteres] = useState("50");
  const [maxCaracteres, setMaxCaracteres] = useState("1500");
  const [maxCliques, setMaxCliques] = useState("10");
  const [justificativa, setJustificativa] = useState("OPCIONAL");

  // Ao criar uma pergunta (ou uma versão nova), o editor muda de endereço e é
  // recriado; a mensagem de sucesso chega pelo estado da navegação.
  const estadoNavegacao = local.state as {
    aviso?: string;
    erro?: string;
  } | null;
  const [aviso, setAviso] = useState<string | null>(
    estadoNavegacao?.aviso ?? null,
  );
  const [erro, setErro] = useState<string | null>(
    estadoNavegacao?.erro ?? null,
  );

  // Imagem escolhida numa pergunta ainda não salva: fica no navegador, com uma
  // prévia local para marcar os pontos, e sobe junto com o primeiro "Salvar".
  // As coordenadas são proporcionais e o servidor só reduz a imagem mantendo a
  // proporção, então os pontos marcados na prévia valem na imagem salva.
  const [imagemPendente, setImagemPendente] = useState<File | null>(null);
  const [previaPendente, setPreviaPendente] = useState<string | null>(null);
  useEffect(() => {
    if (!imagemPendente) {
      setPreviaPendente(null);
      return;
    }
    const url = URL.createObjectURL(imagemPendente);
    setPreviaPendente(url);
    return () => URL.revokeObjectURL(url);
  }, [imagemPendente]);
  const [previaAberta, setPreviaAberta] = useState(false);
  const [testando, setTestando] = useState(
    !ehNova && parametros.get("modo") === "testar",
  );

  const estacoes = useQuery({
    queryKey: ["campanha", campanhaId, "estacoes"],
    queryFn: async () =>
      (await api.get<Estacao[]>(`/api/v1/campanhas/${campanhaId}/estacoes`))
        .data,
  });

  const questao = useQuery({
    queryKey: ["campanha", campanhaId, "questao", questaoId],
    enabled: !ehNova,
    queryFn: async () =>
      (
        await api.get<QuestaoGestor>(
          `/api/v1/campanhas/${campanhaId}/questoes/${questaoId}`,
        )
      ).data,
  });

  const versoes = useQuery({
    queryKey: ["campanha", campanhaId, "questao", questaoId, "versoes"],
    enabled: !ehNova,
    queryFn: async () =>
      (
        await api.get<VersaoQuestao[]>(
          `/api/v1/campanhas/${campanhaId}/questoes/${questaoId}/versoes`,
        )
      ).data,
  });

  const previa = useQuery({
    queryKey: ["campanha", campanhaId, "questao", questaoId, "previa"],
    enabled: !ehNova && previaAberta,
    queryFn: async () =>
      (
        await api.get<QuestaoParticipante>(
          `/api/v1/campanhas/${campanhaId}/questoes/${questaoId}/previa`,
        )
      ).data,
  });

  // Carrega a pergunta existente nos campos do formulário.
  useEffect(() => {
    const dados = questao.data;
    if (!dados) return;

    setTipo(dados.tipo);
    setTitulo(dados.titulo);
    setEnunciado(dados.enunciado);
    setInstrucoes(dados.instrucoes ?? "");
    setEstacaoId(dados.estacao_id ? String(dados.estacao_id) : "");
    setPontuacao(dados.pontuacao_maxima);
    setObrigatoria(dados.obrigatoria);
    setFeedbackCorreto(dados.feedback_correto ?? "");
    setFeedbackIncorreto(dados.feedback_incorreto ?? "");
    setExplicacao(dados.explicacao ?? "");
    setRevisarSgq(dados.revisar_sgq);
    setNotaRevisao(dados.nota_revisao ?? "");
    setAlternativas(
      dados.alternativas.map((item) => ({
        texto: item.texto,
        texto_par: item.texto_par ?? "",
        correta: item.correta,
        posicao_correta: item.posicao_correta,
        peso: item.peso ?? "",
        feedback: item.feedback ?? "",
      })),
    );
    setRegioes(
      dados.regioes.map((item) => ({
        x: Number(item.x),
        y: Number(item.y),
        raio: Number(item.raio ?? 0.06),
        rotulo: item.rotulo,
        descricao: item.descricao ?? "",
        explicacao: item.explicacao ?? "",
        pontos: item.pontos,
      })),
    );

    const config = dados.config ?? {};
    setMinCaracteres(String(config.min_caracteres ?? 50));
    setMaxCaracteres(String(config.max_caracteres ?? 1500));
    setMaxCliques(String(config.max_cliques ?? 10));
    setJustificativa(String(config.justificativa ?? "OPCIONAL"));
  }, [questao.data]);

  function trocarTipo(novo: TipoQuestao) {
    setTipo(novo);
    setAlternativas(alternativasIniciais(novo));
    setRegioes([]);
  }

  function montarConfig(): Record<string, unknown> {
    switch (tipo) {
      case "DESCRITIVA":
        return {
          min_caracteres: Number(minCaracteres) || 0,
          max_caracteres: Number(maxCaracteres) || 0,
        };
      case "ENCONTRE_ERROS":
        return { max_cliques: Number(maxCliques) || 0 };
      case "CHECKBOX":
        return { pontuacao_parcial: true, penaliza_incorreta: false };
      case "DECISAO_SITUACIONAL":
        return { justificativa };
      default:
        return {};
    }
  }

  function montarCorpo() {
    const usaAlternativas = TIPOS_COM_ALTERNATIVAS.includes(tipo);
    return {
      tipo,
      titulo,
      enunciado,
      instrucoes: instrucoes || null,
      estacao_id: estacaoId ? Number(estacaoId) : null,
      pontuacao_maxima: pontuacao,
      obrigatoria,
      config: montarConfig(),
      feedback_correto: feedbackCorreto || null,
      feedback_incorreto: feedbackIncorreto || null,
      explicacao: explicacao || null,
      revisar_sgq: revisarSgq,
      nota_revisao: notaRevisao || null,
      alternativas: usaAlternativas
        ? alternativas.map((item) => ({
            texto: item.texto,
            texto_par: item.texto_par || null,
            correta: item.correta,
            posicao_correta: item.posicao_correta,
            peso: item.peso || null,
            feedback: item.feedback || null,
          }))
        : [],
      regioes:
        tipo === "ENCONTRE_ERROS"
          ? regioes.map((item) => ({
              forma: "CIRCULO",
              x: String(item.x),
              y: String(item.y),
              raio: String(item.raio),
              rotulo: item.rotulo,
              descricao: item.descricao || null,
              explicacao: item.explicacao || null,
              pontos: item.pontos || "0.00",
            }))
          : [],
    };
  }

  const salvar = useMutation({
    mutationFn: async (): Promise<{
      dados: QuestaoGestor;
      falhaImagem?: string;
    }> => {
      if (ehNova) {
        const criada = await api.post<QuestaoGestor>(
          `/api/v1/campanhas/${campanhaId}/questoes`,
          montarCorpo(),
        );
        // A imagem escolhida antes de salvar vai logo em seguida, na mesma ação.
        // Se só ela falhar, a pergunta já existe: o gestor tenta de novo nela.
        if (imagemPendente && tipo === "ENCONTRE_ERROS") {
          try {
            const formulario = new FormData();
            formulario.append("arquivo", imagemPendente);
            const comImagem = await api.put<QuestaoGestor>(
              `/api/v1/campanhas/${campanhaId}/questoes/${criada.data.id}/imagem`,
              formulario,
              { headers: { "Content-Type": "multipart/form-data" } },
            );
            return { dados: comImagem.data };
          } catch (falha) {
            return {
              dados: criada.data,
              falhaImagem: mensagemDeErro(
                falha,
                "Não foi possível enviar a imagem.",
              ),
            };
          }
        }
        return { dados: criada.data };
      }
      const atualizada = await api.patch<QuestaoGestor>(
        `/api/v1/campanhas/${campanhaId}/questoes/${questaoId}`,
        montarCorpo(),
      );
      return { dados: atualizada.data };
    },
    onSuccess: ({ dados, falhaImagem }) => {
      setErro(null);
      void clienteQuery.invalidateQueries({
        queryKey: ["campanha", campanhaId],
      });
      if (ehNova || dados.id !== Number(questaoId)) {
        navegar(`/gestao/campanhas/${campanhaId}/questoes/${dados.id}`, {
          replace: true,
          state: {
            aviso:
              dados.versao > 1
                ? `Nova versão ${dados.versao} criada: a anterior já tinha respostas.`
                : "Pergunta criada.",
            erro: falhaImagem
              ? `${falhaImagem} A pergunta foi salva; envie a imagem novamente.`
              : undefined,
          },
        });
      } else {
        setAviso("Pergunta salva.");
      }
    },
    onError: (falha) => {
      setAviso(null);
      setErro(mensagemDeErro(falha));
    },
  });

  const publicar = useMutation({
    mutationFn: async () => {
      await api.post(
        `/api/v1/campanhas/${campanhaId}/questoes/${questaoId}/publicar`,
      );
    },
    onSuccess: () => {
      setErro(null);
      setAviso("Pergunta publicada.");
      void clienteQuery.invalidateQueries({
        queryKey: ["campanha", campanhaId],
      });
    },
    onError: (falha) => {
      setAviso(null);
      setErro(mensagemDeErro(falha));
    },
  });

  const enviarImagem = useMutation({
    mutationFn: async (arquivo: File) => {
      const formulario = new FormData();
      formulario.append("arquivo", arquivo);
      const resposta = await api.put<QuestaoGestor>(
        `/api/v1/campanhas/${campanhaId}/questoes/${questaoId}/imagem`,
        formulario,
        { headers: { "Content-Type": "multipart/form-data" } },
      );
      return resposta.data;
    },
    onSuccess: (atualizada) => {
      setErro(null);
      void clienteQuery.invalidateQueries({
        queryKey: ["campanha", campanhaId],
      });
      // Pergunta já respondida: a imagem foi para uma versão nova, em rascunho.
      if (atualizada.id !== Number(questaoId)) {
        navegar(`/gestao/campanhas/${campanhaId}/questoes/${atualizada.id}`, {
          replace: true,
          state: {
            aviso:
              `Versão ${atualizada.versao} criada com a imagem nova. Marque os pontos de ` +
              "atenção, salve e publique — a versão anterior segue no ar até lá.",
          },
        });
        return;
      }
      setAviso("Imagem enviada.");
    },
    onError: (falha) => {
      setAviso(null);
      setErro(mensagemDeErro(falha));
    },
  });

  function aoEscolherImagem(evento: ChangeEvent<HTMLInputElement>) {
    const arquivo = evento.target.files?.[0];
    evento.target.value = "";
    if (!arquivo) return;

    if (ehNova) {
      // Validação rápida aqui; a definitiva continua no servidor, ao salvar.
      if (!TIPOS_IMAGEM.includes(arquivo.type)) {
        setErro("Envie uma imagem JPG, PNG ou WebP.");
        return;
      }
      if (arquivo.size > LIMITE_IMAGEM_BYTES) {
        setErro("A imagem passa de 8 MB. Reduza o tamanho e tente de novo.");
        return;
      }
      setErro(null);
      setImagemPendente(arquivo);
      return;
    }

    if (
      (questao.data?.total_respostas ?? 0) > 0 &&
      !window.confirm(
        "Esta pergunta já tem respostas. A imagem nova irá para uma versão nova, em " +
          "rascunho e sem pontos marcados. Continuar?",
      )
    ) {
      return;
    }
    enviarImagem.mutate(arquivo);
  }

  if (!ehNova && questao.isPending)
    return <Carregando texto="Carregando pergunta…" />;
  if (!ehNova && questao.isError) {
    return <Alerta tipo="erro">{mensagemDeErro(questao.error)}</Alerta>;
  }

  const dados = questao.data;
  const travadaPorRespostas = (dados?.total_respostas ?? 0) > 0;

  return (
    <div className="space-y-6">
      <Link
        to={`/gestao/campanhas/${campanhaId}/questoes`}
        className="inline-flex items-center gap-1.5 text-sm font-semibold text-azul-900 hover:underline"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden />
        Banco de Questões
      </Link>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-azul-900">
          {ehNova ? "Nova pergunta" : "Editar pergunta"}
        </h1>
        <div className="flex flex-wrap gap-2">
          {!ehNova && (
            <Botao
              variante="contorno"
              onClick={() => setTestando((ativo) => !ativo)}
              iconeEsquerda={<FlaskConical className="h-4 w-4" aria-hidden />}
            >
              {testando ? "Fechar teste" : "Testar como colaborador"}
            </Botao>
          )}
          {!ehNova && (
            <Botao
              variante="contorno"
              onClick={() => setPreviaAberta((aberta) => !aberta)}
              iconeEsquerda={<Eye className="h-4 w-4" aria-hidden />}
            >
              {previaAberta ? "Fechar prévia" : "Pré-visualizar"}
            </Botao>
          )}
          <Botao
            variante="secundario"
            carregando={salvar.isPending}
            onClick={() => salvar.mutate()}
            iconeEsquerda={<Save className="h-4 w-4" aria-hidden />}
          >
            Salvar
          </Botao>
        </div>
      </div>

      {aviso && <Alerta tipo="sucesso">{aviso}</Alerta>}
      {erro && <Alerta tipo="erro">{erro}</Alerta>}

      {travadaPorRespostas && (
        <Alerta tipo="info" titulo="Esta pergunta já tem respostas">
          Alterações no enunciado, no gabarito ou na pontuação criam uma nova
          versão. Quem já respondeu continua vinculado à versão que respondeu.
        </Alerta>
      )}

      {dados && dados.problemas.length > 0 && (
        <Cartao>
          <h2 className="text-lg font-bold text-azul-900">Falta resolver</h2>
          <ul className="mt-3 space-y-2">
            {dados.problemas.map((problema, indice) => (
              <li
                key={`${problema.campo}-${indice}`}
                className="flex gap-2 rounded-xl bg-amarelo-400/15 px-3 py-2 text-sm text-slate-700"
              >
                <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-laranja-500" />
                {problema.mensagem}
              </li>
            ))}
          </ul>
        </Cartao>
      )}

      {testando && !ehNova && (
        <div className="space-y-2">
          <p className="text-xs text-slate-500">
            O teste usa a versão salva. Salve antes de testar o que acabou de
            alterar.
          </p>
          <TesteComoColaborador
            // A chave reinicia o teste quando a pergunta salva muda de versão.
            key={`${questaoId}-${dados?.versao ?? 0}-${dados?.atualizado_em ?? ""}`}
            campanhaId={campanhaId}
            questaoId={Number(questaoId)}
            aoFechar={() => setTestando(false)}
          />
        </div>
      )}

      {previaAberta && previa.data && <PreviaQuestao questao={previa.data} />}

      {ehNova && (
        <Alerta tipo="info">
          Salve a pergunta para poder testá-la como colaborador.
        </Alerta>
      )}

      {/* ---------------------------------------------------------------- */}
      <Cartao>
        <h2 className="text-lg font-bold text-azul-900">Pergunta</h2>

        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          <Selecao
            rotulo="Tipo"
            value={tipo}
            disabled={!ehNova}
            onChange={(e) => trocarTipo(e.target.value as TipoQuestao)}
            auxiliar={
              ehNova
                ? DESCRICAO_TIPO_QUESTAO[tipo]
                : "O tipo não muda depois de criada. Duplique a pergunta para usar outro tipo."
            }
          >
            {TIPOS.map((item) => (
              <option key={item} value={item}>
                {ROTULO_TIPO_QUESTAO[item]}
              </option>
            ))}
          </Selecao>

          <Selecao
            rotulo="Estação"
            value={estacaoId}
            onChange={(e) => setEstacaoId(e.target.value)}
          >
            <option value="">Sem estação</option>
            {estacoes.data?.map((estacao) => (
              <option key={estacao.id} value={estacao.id}>
                {estacao.ordem}. {estacao.nome} —{" "}
                {ROTULO_ATITUDE[estacao.atitude]}
              </option>
            ))}
          </Selecao>

          <div className="sm:col-span-2">
            <Campo
              rotulo="Título interno"
              value={titulo}
              onChange={(e) => setTitulo(e.target.value)}
              required
              auxiliar="Serve para você localizar a pergunta no banco."
            />
          </div>

          <div className="sm:col-span-2">
            <label className="rotulo" htmlFor="enunciado">
              Enunciado
            </label>
            <textarea
              id="enunciado"
              rows={4}
              value={enunciado}
              onChange={(e) => setEnunciado(e.target.value)}
              required
              className="w-full rounded-xl border border-slate-300 px-4 py-3 text-base text-slate-900 focus:border-laranja-500"
            />
          </div>

          <div className="sm:col-span-2">
            <Campo
              rotulo="Instruções (opcional)"
              value={instrucoes}
              onChange={(e) => setInstrucoes(e.target.value)}
            />
          </div>

          <Campo
            rotulo="Pontuação máxima"
            type="number"
            min={0}
            step="0.01"
            value={pontuacao}
            onChange={(e) => setPontuacao(e.target.value)}
          />

          <label className="flex items-center gap-3 self-end pb-2 text-sm">
            <input
              type="checkbox"
              checked={obrigatoria}
              onChange={(e) => setObrigatoria(e.target.checked)}
              className="h-5 w-5 rounded border-slate-300 accent-azul-900"
            />
            <span className="font-semibold text-slate-800">
              Obrigatória para concluir a estação
            </span>
          </label>
        </div>
      </Cartao>

      {/* ---------------------------------------------------------------- */}
      {TIPOS_COM_ALTERNATIVAS.includes(tipo) && (
        <EditorAlternativas
          tipo={tipo}
          alternativas={alternativas}
          aoMudar={setAlternativas}
        />
      )}

      {tipo === "DESCRITIVA" && (
        <Cartao>
          <h2 className="text-lg font-bold text-azul-900">
            Resposta descritiva
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            Respostas abertas são avaliadas manualmente pelo gestor. O sistema
            não atribui nota automática.
          </p>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <Campo
              rotulo="Mínimo de caracteres"
              type="number"
              min={0}
              value={minCaracteres}
              onChange={(e) => setMinCaracteres(e.target.value)}
            />
            <Campo
              rotulo="Máximo de caracteres"
              type="number"
              min={0}
              value={maxCaracteres}
              onChange={(e) => setMaxCaracteres(e.target.value)}
            />
          </div>
        </Cartao>
      )}

      {tipo === "DECISAO_SITUACIONAL" && (
        <Cartao>
          <h2 className="text-lg font-bold text-azul-900">Justificativa</h2>
          <div className="mt-4 max-w-sm">
            <Selecao
              rotulo="O colaborador justifica a escolha?"
              value={justificativa}
              onChange={(e) => setJustificativa(e.target.value)}
              auxiliar="A alternativa é corrigida automaticamente; a justificativa é analisada à parte."
            >
              <option value="NENHUMA">Não pedir justificativa</option>
              <option value="OPCIONAL">Opcional</option>
              <option value="OBRIGATORIA">Obrigatória</option>
            </Selecao>
          </div>
        </Cartao>
      )}

      {tipo === "ENCONTRE_ERROS" && (
        <Cartao>
          <h2 className="text-lg font-bold text-azul-900">
            Imagem e pontos de atenção
          </h2>

          <>
            <div className="mt-4 flex flex-wrap items-center gap-3">
              <label>
                <input
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  onChange={aoEscolherImagem}
                  disabled={enviarImagem.isPending}
                  className="sr-only"
                />
                <span className="flex min-h-11 cursor-pointer items-center gap-2 rounded-xl bg-azul-900 px-5 text-sm font-semibold text-white transition-colors hover:bg-azul-800">
                  <ImagePlus className="h-4 w-4" aria-hidden />
                  {enviarImagem.isPending
                    ? "Enviando…"
                    : dados?.imagem_url || imagemPendente
                      ? "Trocar imagem"
                      : "Escolher imagem"}
                </span>
              </label>

              <Campo
                rotulo="Limite de marcações"
                type="number"
                min={1}
                value={maxCliques}
                onChange={(e) => setMaxCliques(e.target.value)}
                className="max-w-[10rem]"
              />
            </div>

            {travadaPorRespostas && (
              <p className="mt-2 text-xs text-slate-500">
                Esta versão já tem respostas marcadas sobre a imagem. Trocar a
                imagem cria a versão {(dados?.versao ?? 1) + 1} em rascunho, sem
                pontos marcados — para você marcar os erros da foto nova. Esta
                versão continua no ar até a nova ser publicada.
              </p>
            )}

            {ehNova && imagemPendente && (
              <p className="mt-2 text-xs text-slate-500">
                {imagemPendente.name} — a imagem será enviada quando você salvar
                a pergunta.
              </p>
            )}

            <div className="mt-5">
              <EditorRegioes
                imagemUrl={
                  ehNova
                    ? previaPendente
                    : urlArquivo(dados?.imagem_url ?? null)
                }
                regioes={regioes}
                aoMudar={setRegioes}
              />
            </div>
          </>
        </Cartao>
      )}

      {/* ---------------------------------------------------------------- */}
      <Cartao>
        <h2 className="text-lg font-bold text-azul-900">Feedback educativo</h2>
        <p className="mt-1 text-sm text-slate-600">
          Mostrado depois do envio da resposta, nunca antes.
        </p>

        <div className="mt-4 space-y-4">
          <Campo
            rotulo="Quando acerta"
            value={feedbackCorreto}
            onChange={(e) => setFeedbackCorreto(e.target.value)}
          />
          <Campo
            rotulo="Quando erra"
            value={feedbackIncorreto}
            onChange={(e) => setFeedbackIncorreto(e.target.value)}
          />
          <div>
            <label className="rotulo" htmlFor="explicacao">
              Explicação completa
            </label>
            <textarea
              id="explicacao"
              rows={3}
              value={explicacao}
              onChange={(e) => setExplicacao(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-4 py-3 text-base text-slate-900 focus:border-laranja-500"
            />
          </div>
        </div>
      </Cartao>

      {/* ---------------------------------------------------------------- */}
      <Cartao>
        <h2 className="flex items-center gap-2 text-lg font-bold text-azul-900">
          <AlertTriangle className="h-5 w-5 text-laranja-500" aria-hidden />
          Revisão do gabarito
        </h2>

        <label className="mt-4 flex cursor-pointer items-start gap-3 text-sm">
          <input
            type="checkbox"
            checked={revisarSgq}
            onChange={(e) => setRevisarSgq(e.target.checked)}
            className="mt-0.5 h-5 w-5 shrink-0 rounded border-slate-300 accent-azul-900"
          />
          <span>
            <span className="font-semibold text-slate-800">
              Gabarito depende de critério técnico a confirmar
            </span>
            <span className="mt-0.5 block text-slate-600">
              Enquanto marcada, a pergunta não pode ser publicada. Use quando o
              critério de aceitação ainda precisa ser validado pela Qualidade.
            </span>
          </span>
        </label>

        {revisarSgq && (
          <div className="mt-4">
            <Campo
              rotulo="O que precisa ser confirmado"
              value={notaRevisao}
              onChange={(e) => setNotaRevisao(e.target.value)}
            />
          </div>
        )}
      </Cartao>

      {/* ---------------------------------------------------------------- */}
      {!ehNova && dados && (
        <Cartao>
          <h2 className="flex items-center gap-2 text-lg font-bold text-azul-900">
            <History className="h-5 w-5" aria-hidden />
            Versões
          </h2>
          <ul className="mt-3 divide-y divide-slate-200 text-sm">
            {versoes.data?.map((versao) => (
              <li
                key={versao.id}
                className="flex flex-wrap items-center gap-3 py-2.5"
              >
                <span className="font-semibold text-slate-800">
                  Versão {versao.versao}
                </span>
                <span className="text-slate-500">
                  {formatarDataHora(versao.criado_em)}
                </span>
                <span className="text-slate-500">
                  {versao.total_respostas} resposta(s)
                </span>
                {versao.id === dados.id && (
                  <span className="rounded-full bg-azul-50 px-2.5 py-1 text-[11px] font-semibold text-azul-900">
                    Em edição
                  </span>
                )}
              </li>
            ))}
          </ul>
        </Cartao>
      )}

      {!ehNova && dados?.status === "RASCUNHO" && (
        <div className="flex flex-wrap gap-3">
          <Botao
            carregando={publicar.isPending}
            disabled={!dados.pronta || dados.revisar_sgq}
            onClick={() => publicar.mutate()}
            iconeEsquerda={<Rocket className="h-4 w-4" aria-hidden />}
          >
            Publicar pergunta
          </Botao>
          {(!dados.pronta || dados.revisar_sgq) && (
            <p className="self-center text-sm text-slate-500">
              {dados.revisar_sgq
                ? "Desmarque a revisão do gabarito para publicar."
                : "Resolva as pendências acima para publicar."}
            </p>
          )}
        </div>
      )}
    </div>
  );
}

// --------------------------------------------------------------------------
interface EditorAlternativasProps {
  tipo: TipoQuestao;
  alternativas: AlternativaEditavel[];
  aoMudar: (alternativas: AlternativaEditavel[]) => void;
}

function EditorAlternativas({
  tipo,
  alternativas,
  aoMudar,
}: EditorAlternativasProps) {
  const multiplaCorreta = tipo === "CHECKBOX";
  const usaCorreta = [
    "MULTIPLA_ESCOLHA",
    "CHECKBOX",
    "VERDADEIRO_FALSO",
    "DECISAO_SITUACIONAL",
  ].includes(tipo);
  const usaPosicao = tipo === "ORDENAR_ETAPAS";
  const usaPar = tipo === "ASSOCIACAO";

  function atualizar(indice: number, mudanca: Partial<AlternativaEditavel>) {
    aoMudar(
      alternativas.map((item, i) =>
        i === indice ? { ...item, ...mudanca } : item,
      ),
    );
  }

  function marcarCorreta(indice: number) {
    if (multiplaCorreta) {
      atualizar(indice, { correta: !alternativas[indice].correta });
      return;
    }
    // Tipos de resposta única: marcar uma desmarca as demais.
    aoMudar(
      alternativas.map((item, i) => ({ ...item, correta: i === indice })),
    );
  }

  const titulo = usaPar
    ? "Colunas"
    : usaPosicao
      ? "Etapas e ordem correta"
      : "Alternativas e gabarito";

  return (
    <Cartao>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-bold text-azul-900">{titulo}</h2>
        <Botao
          variante="contorno"
          onClick={() => aoMudar([...alternativas, novaAlternativa()])}
          iconeEsquerda={<Plus className="h-4 w-4" aria-hidden />}
        >
          Adicionar
        </Botao>
      </div>

      <ul className="mt-4 space-y-3">
        {alternativas.map((alternativa, indice) => (
          <li key={indice} className="rounded-xl border border-slate-200 p-4">
            <div className="flex flex-wrap items-start gap-3">
              {usaCorreta && (
                <label className="flex min-h-11 items-center gap-2 text-sm font-semibold text-slate-700">
                  <input
                    type={multiplaCorreta ? "checkbox" : "radio"}
                    name="alternativa-correta"
                    checked={alternativa.correta}
                    onChange={() => marcarCorreta(indice)}
                    className="h-5 w-5 accent-emerald-600"
                  />
                  Correta
                </label>
              )}

              {usaPosicao && (
                <div className="w-28">
                  <Campo
                    rotulo="Posição"
                    type="number"
                    min={1}
                    value={alternativa.posicao_correta ?? ""}
                    onChange={(e) =>
                      atualizar(indice, {
                        posicao_correta: e.target.value
                          ? Number(e.target.value)
                          : null,
                      })
                    }
                  />
                </div>
              )}

              <div className="min-w-[12rem] flex-1">
                <Campo
                  rotulo={
                    usaPar
                      ? `Coluna A — item ${indice + 1}`
                      : `Alternativa ${indice + 1}`
                  }
                  value={alternativa.texto}
                  onChange={(e) => atualizar(indice, { texto: e.target.value })}
                  required
                />
              </div>

              {usaPar && (
                <div className="min-w-[12rem] flex-1">
                  <Campo
                    rotulo={`Coluna B — par ${indice + 1}`}
                    value={alternativa.texto_par}
                    onChange={(e) =>
                      atualizar(indice, { texto_par: e.target.value })
                    }
                    required
                  />
                </div>
              )}

              {multiplaCorreta && alternativa.correta && (
                <div className="w-32">
                  <Campo
                    rotulo="Peso"
                    type="number"
                    min={0}
                    step="0.01"
                    value={alternativa.peso}
                    onChange={(e) =>
                      atualizar(indice, { peso: e.target.value })
                    }
                  />
                </div>
              )}

              <Botao
                variante="sutil"
                disabled={alternativas.length <= 2}
                onClick={() =>
                  aoMudar(alternativas.filter((_, i) => i !== indice))
                }
                className="self-center text-red-600 hover:bg-red-50"
                iconeEsquerda={<Trash2 className="h-4 w-4" aria-hidden />}
              >
                <span className="sr-only">
                  Remover alternativa {indice + 1}
                </span>
              </Botao>
            </div>
          </li>
        ))}
      </ul>

      {multiplaCorreta && (
        <p className="mt-3 text-xs text-slate-500">
          Deixe os pesos em branco para dividir a pontuação igualmente entre as
          corretas. Se preencher, a soma precisa ser igual à pontuação máxima.
        </p>
      )}
    </Cartao>
  );
}
