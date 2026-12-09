# Arquitetura — Jornada da Qualidade Mallory 2026

Documento de decisões técnicas. O `README.md` cobre instalação e operação.

---

## 1. Premissas assumidas

Estas premissas foram adotadas na ausência de definição explícita. Se alguma
estiver errada, avise antes da Etapa 2 — depois fica mais caro mudar.

1. **Banco: PostgreSQL.** O escopo cita MySQL na seção 2 e PostgreSQL na seção
   29. Adotamos PostgreSQL: JSONB nativo (essencial para os 8 tipos de questão e
   as regiões interativas), índices únicos parciais e melhor suporte no
   Alembic/SQLAlchemy.
2. **Logotipo.** *(Resolvida na Etapa 11.)* Os logos vieram no pacote SDQ26
   (pasta 07_Marca) e estão em `frontend/public/marca/`, usados por
   `frontend/src/componentes/Marca.tsx`.
3. **Código de ativação.** É exibido **uma única vez** a quem o gera. No banco
   fica apenas o hash. Isso atende à seção 20.5 (não exportar códigos), mas
   significa que um código perdido exige gerar outro.
4. **Sugestões de melhoria.** O colaborador pode enviar várias, mas apenas a
   **primeira da campanha é pontuável**. Sem esse limite a pontuação por
   sugestões seria ilimitada e quebraria a equidade do ranking (seção 15).
5. **Perfis.** Enum fechado `ADMIN` / `SGQ` / `COLABORADOR`, conforme a seção 3,
   mais o vínculo `campanha_gestores`. Não há ACL granular por permissão
   individual — seria complexidade sem demanda declarada.
6. **Gabaritos técnicos.** As estações 3 e 5 dependem de critérios de aceitação
   da Mallory que não constam do escopo. A coluna `questoes.revisar_sgq` marca
   esses conteúdos e deve bloquear a publicação até revisão (seção 32).

---

## 2. Visão geral

```
Navegador ──HTTPS──► Nginx (SPA React)
                         │
                         └──► FastAPI ──► PostgreSQL
                                   │
                                   └──► volume /app/storage (imagens)
```

Monorepo com `backend/` e `frontend/` independentes, cada um com seu Dockerfile.

---

## 3. Decisões e seus motivos

### 3.1 Autenticação

JWT de acesso curto (20 min) guardado **apenas em memória**, mais refresh token
opaco em cookie `httpOnly` com rotação.

| Alternativa | Por que não |
|---|---|
| Token em `localStorage` | Qualquer XSS rouba a sessão inteira. |
| Sessão só em cookie | Dificulta o consumo da API pelo telão e por integrações futuras. |
| JWT longo sem refresh | Revogar vira impossível; um rebaixamento de perfil só valeria quando o token expirasse. |

A rotação detecta reuso: reapresentar um refresh já consumido revoga **todas** as
sessões do usuário, porque isso indica token vazado.

O perfil é lido do **banco** a cada requisição, não do token. Rebaixar um gestor
tem efeito imediato.

### 3.2 Senhas

Argon2id via `argon2-cffi`, sem passlib — que tem histórico de incompatibilidade
com bcrypt 4.x. `check_needs_rehash` atualiza o hash no login quando os
parâmetros mudam.

Códigos de ativação e refresh tokens usam HMAC-SHA256 com a chave da aplicação,
não Argon2: são segredos de alta entropia, onde o custo do Argon2 não compra nada.

### 3.3 Pontuação: ledger imutável

A tabela `lancamentos_pontos` é a **única fonte** do ranking. Nenhum total
mutável é armazenado.

- Correções entram como lançamento de `AJUSTE`, positivo ou negativo. Nada é
  sobrescrito (seção 13.5).
- Um índice único **parcial** sobre `(campanha, usuário, origem, referência)`
  restrito a `origem IN ('QUESTAO','SUGESTAO')` impede pontuação duplicada
  (seção 15.5), sem impedir múltiplos ajustes sobre a mesma referência.

### 3.4 Atraso e regressão

```
pontos_finais = pontos_conquistados / (dias_de_atraso + 1)
```

Implementada em `app/services/pontuacao.py`, módulo **puro**: não toca no banco,
não lê o relógio e não aceita nada vindo do navegador.

- O atraso compara **datas de calendário em America/Sao_Paulo**, não instantes.
  Liberado na segunda, respondido terça às 00h05 → 1 dia (seção 9.2).
- Nunca é negativo.
- A divisão usa o valor exato; só o resultado final é arredondado para duas
  casas com `ROUND_HALF_UP`.
- A resposta grava `politica_atraso`, `dias_atraso`, `fator_reducao`,
  `pontuacao_bruta` e `pontuacao_final`. Mudar a política de uma campanha futura
  **não** altera o que já foi registrado (seção 9.5).

### 3.5 Primeira resposta é a que vale

`UNIQUE (campanha_id, usuario_id, questao_id)` em `respostas`. A regra 15.2 é
garantida pelo banco, não por código de aplicação.

Revisões para aprendizado vão para `respostas_revisao` e nunca pontuam.
Atividades iniciadas e não enviadas ficam em `rascunhos_resposta`.

### 3.6 Versionamento de conteúdo

Editar estruturalmente uma questão já respondida **não** altera a linha
existente: cria-se uma nova versão (`versao` + `questao_origem_id`) e a anterior
é arquivada. Cada resposta grava a `questao_versao` usada na correção, então
históricos não mudam retroativamente (seção 19.1).

### 3.7 Tempo real: SSE, não WebSocket

O ranking é **broadcast unidirecional** servidor → cliente. SSE resolve com
reconexão automática nativa do navegador e atravessa proxies HTTP sem
configuração extra. WebSocket seria infraestrutura a mais sem ganho.

### 3.8 Portabilidade PostgreSQL ↔ SQLite

Produção usa PostgreSQL; os testes rodam em SQLite, sem Docker. Para o mesmo
mapeamento servir aos dois:

- `JSONPortavel` é um `TypeDecorator` que vira JSONB no PostgreSQL e JSON nos
  demais. Ser uma classe nomeada (e não uma variante anônima) é o que permite ao
  Alembic renderizá-lo corretamente nas migrações.
- Enums são `VARCHAR` com `CHECK` (`native_enum=False`), evitando os tipos ENUM
  nativos do PostgreSQL.
- O índice parcial declara `postgresql_where` **e** `sqlite_where`.

### 3.9 Imagens privadas por URL assinada

A tag `<img>` do navegador não envia cabeçalhos personalizados, então o token de
acesso não serve para buscar uma foto. Nome de arquivo aleatório também não
resolve: obscuridade não é controle de acesso (seção 25).

Cada foto é servida por uma URL com assinatura HMAC e prazo de validade:

```
/api/v1/arquivos/fotos/{id}?exp=...&sig=...&v=...
```

A assinatura cobre o recurso, o identificador e o vencimento — trocar o `id` na
URL invalida o link. O `v` fica de fora da assinatura: serve só para quebrar o
cache do navegador, e muda a cada upload porque o nome do arquivo é sorteado.

### 3.10 Imagens são sempre reprocessadas

Extensão e `Content-Type` vêm do cliente e não valem como prova. O arquivo é
decodificado pelo Pillow, com limite de pixels declarados (contra *decompression
bombs*), e **reescrito** em WebP 400 × 400. A reescrita descarta os metadados
EXIF — inclusive coordenadas de GPS, que não têm por que entrar no sistema
(LGPD).

O recorte feito no navegador é conveniência para o colaborador ver o resultado;
o enquadramento final é garantido no servidor.

### 3.11 Importação em dois passos

A prévia classifica cada linha e **não é persistida**. A confirmação revalida
tudo no servidor — matrículas repetidas no lote, matrículas já existentes,
setor e turno inexistentes — então adulterar o resultado da prévia no navegador
não contorna nenhuma regra.

Setor ou turno não cadastrado é **aviso**, não erro: a linha entra sem o campo.
Recusar a importação inteira por causa de um nome de setor divergente seria
rigor sem benefício, já que o gestor SGQ não pode criar setores.

Matrículas chegam de planilhas como `float` (`1234.0`). A leitura converte
inteiros de volta para texto; zeros à esquerda só sobrevivem se a célula estiver
formatada como texto, e é isso que o modelo `.xlsx` baixável já faz.

**Prefixo "00" do crachá antigo.** O crachá novo não traz mais o "00" na
frente: "000174" passou a ser "0174". `app.core.matricula.canonica` guarda a
matrícula nessa forma: RE numérico de **6 dígitos começando com "00"** perde
esses dois caracteres; nenhum outro zero sai ("0017", "0174" e "174" ficam como
estão, e "0174" e "174" continuam sendo pessoas diferentes). A regra vale no
login, no primeiro acesso, na ativação, na carga da base, na exclusão e no
`criar-admin`, então quem digita do jeito antigo ou do novo chega à mesma conta.
A migração `0010_matricula_sem_prefixo_00` levou os dados existentes para essa
forma sem apagar nada: a conta segue a mesma (tudo é ligado pelo id); se a
forma curta já existia, a linha antiga da base é desativada e a conta antiga em
`usuarios` fica como estava, com aviso no log para conferir à mão.

### 3.12 Tolerância na rotação do refresh token

Rotação com detecção de reuso tem um efeito colateral conhecido: duas chamadas
concorrentes do **próprio cliente** mandam o mesmo token duas vezes, e a segunda
parece roubo. Acontece com o StrictMode do React, com retransmissões de rede e
com duas abas abrindo juntas.

A correção é dos dois lados:

* **Cliente** — existe uma única requisição de refresh em voo, compartilhada por
  todos os chamadores (`renovarSessao` em `frontend/src/lib/api.ts`).
* **Servidor** — reapresentar um token revogado há menos de 20 segundos, cuja
  sucessora ainda está viva, é tratado como repetição benigna. Fora dessa
  janela, continua sendo alarme: todas as sessões do usuário caem.

Sem isso, o usuário era deslogado a cada recarregamento da página em
desenvolvimento.

### 3.13 Datas sempre com fuso explícito

`DataHoraUTC`, em `app/db/base.py`, normaliza toda coluna de data/hora para UTC
com `tzinfo` na entrada e na saída.

Sem isso, o PostgreSQL devolveria datetimes com fuso e o SQLite sem — e o JSON
sairia como `2026-11-03T03:01:00` em um banco e `2026-11-03T03:01:00+00:00` no
outro. O navegador lê a primeira forma como horário **local**, o que exibia a
hora errada (ver 6.2).

No sentido inverso, o horário que o gestor digita (`datetime-local`, sem fuso) é
interpretado como São Paulo e convertido para UTC em `schemas/campanha.py`. É o
que ele quis dizer ao escrever "08:00".

### 3.14 Publicação validada, não confiada

`pendencias_para_publicar` é a única fonte da regra: a mesma função atende ao
endpoint de checklist e à verificação dentro de `publicar`. Desabilitar o botão
no navegador é conveniência; quem recusa a publicação é o servidor.

A campanha só publica quando cada estação ativa tem data de liberação dentro do
período e ao menos uma pergunta publicada, sem gabarito pendente de revisão do
SGQ. Uma campanha sem perguntas não tem o que entregar ao participante.

### 3.22 Tempo real: SSE consultando o banco

A seção 14.5 pede atualização em tempo real. A escolha foi SSE, não WebSocket:
o ranking é broadcast de mão única, e SSE atravessa proxies HTTP sem
configuração extra.

A detecção de mudança **consulta o banco**, não uma fila em memória do
processo: `ranking.assinatura` devolve contagem e maior id dos lançamentos da
campanha, duas agregações baratas. Um barramento em memória seria mais
imediato, mas só funcionaria com um worker — e a aplicação roda atrás de
Uvicorn, que pode ter vários.

A latência fica em torno de dois segundos, o que é suficiente para um ranking
projetado num telão.

No navegador, o `EventSource` nativo não serve: ele não envia cabeçalhos, e
colocar o token na URL o deixaria em logs de proxy e no histórico. O fluxo é
consumido com `fetch` e `ReadableStream`, que aceitam `Authorization`.

### 3.23 Ajuste herda a natureza do que corrige

No desempate, um lançamento de AJUSTE conta como objetivo quando aponta para
uma resposta e como sugestão quando aponta para uma sugestão.

Sem essa regra, revisar a nota de alguém mudaria silenciosamente o critério de
desempate daquela pessoa: os pontos continuariam os mesmos, mas migrariam de
categoria.

### 3.21 A estação MELHORAR não precisa de perguntas

A atividade dessa estação é a sugestão de melhoria, não um questionário. Duas
consequências que a Etapa 7 precisou acertar:

* O checklist de publicação (3.14) passou a aceitar a estação MELHORAR sem
  nenhuma pergunta cadastrada. Antes, a regra criada na Etapa 3 impediria
  publicar a campanha de 2026 com a estação 6 como o escopo a descreve.
* O progresso dessa estação conta a sugestão como atividade obrigatória: sem
  ela a estação não fecha, e com ela fecha mesmo que não haja perguntas.

A checagem é feita pela atitude da estação, dentro de `respostas.py`, e não
importando o módulo de sugestões — que depende de `respostas.py` e criaria um
ciclo.

### 3.19 Critério de pontuação parcial

Resposta única é tudo ou nada: não existe meia escolha.

Múltipla seleção, ordenação, associação e identificação de erros pagam
proporcionalmente ao acerto. Zerar quem encontrou 6 de 7 erros ensinaria a
desistir, e reconhecer parte do problema tem valor real em qualidade. O gestor
desliga isso com `config.pontuacao_parcial = false`.

Nunca há pontuação negativa (§10.2), mesmo com a penalidade por marcação
incorreta ligada no checkbox.

### 3.20 Resposta e pontos na mesma transação

`respostas.enviar` grava a resposta, o lançamento no ledger, o progresso da
estação e a conclusão do passaporte dentro de uma transação só (§24.1). Ou tudo
entra, ou nada entra — não existe resposta registrada sem os pontos
correspondentes, nem o contrário.

A regressão por atraso é aplicada **uma vez**, no momento da gravação, usando a
data desta primeira resposta. Uma avaliação posterior do gestor não recalcula o
atraso (§9.3).

### 3.16 O gabarito nunca sai antes da resposta

Há dois conjuntos de schemas de saída para a mesma pergunta:

* `QuestaoGestor` carrega alternativa correta, posições, pesos, coordenadas dos
  erros e feedbacks.
* `QuestaoParticipante` não carrega nada disso, e é o único formato entregue ao
  navegador do colaborador — inclusive na pré-visualização do gestor.

Esconder campos no frontend não seria proteção: qualquer pessoa abre a aba de
rede. Por isso a separação é de **endpoint e serializador**, não de interface.
Os testes conferem o JSON bruto da prévia em busca de marcas de gabarito.

Dois casos exigiram cuidado extra:

* **Ordenar etapas** — a ordem cadastrada *é* a resposta, então a lista sai
  embaralhada.
* **Associação** — a coluna B sai embaralhada e identificada por posição
  (`p0`, `p1`, …), nunca pelo id da alternativa que a originou, que entregaria
  o par. O espaço de identificação é propositalmente distinto do da coluna A,
  para que um cliente não possa confundir os dois.

A permutação é derivada de HMAC sobre (pergunta, participante) com a chave da
aplicação: estável entre recarregamentos, diferente para cada participante,
recomputável na correção sem guardar estado, e não adivinhável — saber a
permutação da associação equivaleria a saber o gabarito.

### 3.17 Versionamento só quando muda o que foi perguntado

`CAMPOS_ESTRUTURAIS` define o que exige nova versão: tipo, enunciado,
pontuação, obrigatoriedade, configuração, estação — além de qualquer mudança em
alternativas ou regiões. Corrigir um feedback ou uma explicação não versiona.

A nova versão copia alternativas e regiões, aponta `questao_origem_id` para a
primeira versão e arquiva a anterior. Quem já respondeu continua vinculado à
versão que respondeu, com o gabarito que valia na hora (§19.1 e §15.9).

### 3.18 Acessibilidade do desafio em imagem

Clicar numa imagem não funciona para quem navega por teclado. A alternativa é
uma grade de zonas (6 × 6) nomeadas por linha e coluna, navegável por teclado,
que produz as mesmas coordenadas proporcionais do clique.

A grade foi escolhida em vez de uma lista de descrições porque a lista exigiria
que o gestor escrevesse distratores — conteúdo que o escopo não define — e
qualquer lista derivada das regiões reais entregaria o gabarito.

### 3.15 Coordenadas proporcionais

As regiões clicáveis do desafio "encontre os erros" usam coordenadas de 0 a 1
relativas à imagem. O mesmo gabarito funciona em qualquer resolução, no desktop
e no celular, e continua válido se a imagem for reotimizada.

### 3.25 Campanha em foco, para as telas do menu

Banco de Questões, Calendário e Respostas Recebidas nasceram dentro da página
de cada campanha (`/gestao/campanhas/:id/...`). O menu do gestor não tem
campanha na rota, então essas telas ganharam uma "campanha em foco": vem de
`?campanha=` na URL, da última escolha neste navegador ou da campanha mais
provável de estar em uso — publicada antes de rascunho.

As telas do menu **reaproveitam** os painéis da campanha
(`PainelBancoQuestoes`, `CartaoEstacoes`); o menu só acrescenta o seletor. A
preferência local é conveniência: o servidor continua decidindo o que cada um
pode ver.

### 3.26 Testar como colaborador sem gravar

`/questoes/{id}/testar` faz a mesma validação e a mesma correção do envio real
(`validar_conteudo` e `corrigir`), e devolve o mesmo formato de resultado — por
isso a tela usa os componentes do participante (`CampoResposta` e
`ResultadoDaResposta`). A diferença é que nada é gravado: nem resposta, nem
lançamento, nem rascunho, nem revisão.

Como a rota devolve o gabarito na correção, ela é exclusiva da gestão — o mesmo
critério de `/questoes/{id}`. A ordem embaralhada de etapas e colunas usa o id
do gestor, a mesma que a pré-visualização mostrou a ele.

### 3.24 Cadastro próprio, sem código de ativação

> **Substituída em parte pela 3.29.** A primeira tela não pede mais nome,
> setor e turno: confere matrícula, data de nascimento e início do CPF com a
> base do RH, e só então devolve os dados. Continuam valendo a senha na
> segunda tela e o código para conta de gestão sem senha.

Pedido do negócio: o colaborador entra sozinho, informando nome, matrícula,
setor e turno, sem depender de um código entregue pela gestão. Isso substituiu
o fluxo original do §4 (cadastro pela gestão, código de uso único, confirmação
e senha).

O modelo visual de referência não tinha senha nenhuma. Implementado assim,
digitar a matrícula de qualquer pessoa daria acesso à conta dela — inclusive a
do administrador. Por decisão do negócio, a senha ficou numa segunda tela, e é
ela que protege cada passaporte.

O servidor decide a segunda tela (`services.cadastro`). Dois cuidados:

- **`/auth/identificar` não devolve nenhum dado do cadastro.** Revela só se a
  matrícula já existe — o que o crachá já revela.
- **Conta de gestão sem senha exige o código.** Nome e matrícula são públicos;
  para colaborador sem senha, conferir o nome é aceitável, mas para quem avalia
  e lança pontos não é.

`/auth/cadastrar` repete todas as conferências da primeira tela, porque o
navegador pode chamá-la direto. As rotas antigas de ativação por código seguem
válidas e testadas, mas a tela não as usa mais.

As listas de setor e turno vêm de `/auth/opcoes-cadastro`, pública e restrita a
`id` e `nome` dos itens ativos. As rotas gerais `/setores` e `/turnos` seguem
exigindo login. Setor é lista, e não texto livre, para não criar "Produção",
"producao" e "Prod." como setores diferentes nos relatórios.

### 3.27 Três perfis, e a gestão fora da jornada

Pedido do negócio, que inverteu uma regra original (§3.3, §26.21): Superadmin
e Gestor da Qualidade são perfis **exclusivamente administrativos**. Antes,
todo usuário também participava, e a regra de conflito de interesse (§6.7)
existia justamente para impedir que quem avalia pontuasse a si mesmo.

Decisões, com o motivo:

- **Os valores do enum não mudaram** (`ADMIN`, `SGQ`, `COLABORADOR`). Só os
  nomes exibidos: Superadmin, Gestor da Qualidade, Participante. Renomear o
  valor gravado exigiria migrar dados e não muda nada para quem usa.
- **Permissões derivadas do perfil**, não concedidas uma a uma. O catálogo
  fica em `services.permissoes`, vai junto em `/auth/eu` e na listagem de
  usuários, e a tela mostra o que muda antes de confirmar. Permissões
  individuais exigiriam uma tabela, uma checagem por rota e trariam
  combinações incoerentes (gestor que avalia mas não vê respostas). A
  verificação real continua nas dependências de `api/deps.py`:
  `exigir_superadmin`, `exigir_gestao` e `exigir_participante`.
- **Gestão administra todas as campanhas.** O isolamento por vínculo
  (`campanha_gestores`) saiu; o vínculo ficou como indicação de responsável.
  A Mallory tem uma equipe da qualidade só, e a tela de vincular gestores
  nunca tinha existido.
- **A participação é controlada pela inscrição.** Ranking, indicadores,
  elegibilidade, homologação e listas de pontuação partem de
  `campanhas.consulta_participantes`: inscrição **ativa** e perfil
  participante. O filtro de perfil repete o que a inscrição já garante, de
  propósito — uma inscrição antiga esquecida ativa não põe um gestor no
  ranking.
- **Promover desativa, rebaixar reativa.** Nada é apagado. O ledger é
  append-only (§3.3), então os pontos de quem participou e foi promovido
  continuam gravados, fora das somas; se a pessoa voltar a participante, eles
  voltam a contar. A migração `0002` aplicou isso às inscrições que já existiam.
- **Barreiras em camadas.** As rotas da jornada recusam perfis de gestão
  (403). Os serviços recusam pontos, ajustes, medalhas e avaliação de
  respostas ou sugestões de quem não participa. `inscrever` recusa perfil de
  gestão. Respostas antigas de quem foi promovido saem da fila de avaliação e
  da prontidão da homologação — senão travariam a homologação para sempre.
- **"Iniciou" passou a ser atividade**: ao menos uma resposta ou sugestão
  enviada — e, desde a SDQ26, uma partida começada (3.30). Antes bastava
  abrir a estação. Isso muda também a situação "em andamento" do relatório de
  participação.
- **Excluir campanha só sem participação.** Tudo cascateia a partir de
  `campanhas` — respostas, ledger, ranking homologado. Com qualquer registro de
  participação, a exclusão é recusada e o caminho é arquivar. A confirmação
  exige o nome exato, e o histórico guarda o resumo da campanha apagada
  (`logs_auditoria.campanha_id` não é chave estrangeira, por isso sobrevive).
- **Importação desligada, não apagada.** O router deixou de ser registrado; o
  código e os testes ficaram. Sem git no projeto, apagar seria irreversível.
- **Proteção do Superadmin**: o último Superadmin ativo não pode ser rebaixado
  nem bloqueado, e ninguém altera o próprio perfil ou bloqueia a própria conta.
  Não há uma conta "principal" marcada; a regra protege qualquer que seja o
  último.

### 3.28 Bloquear desafio, e o atraso que nunca começa antes do dia

Pedido a partir de um caso real: a estação 6 foi liberada antes da hora (por um
teste meu no banco de desenvolvimento, nunca desfeito) e participantes viam
"2 dias de atraso · você recebe 33,33%" num desafio cujo dia ainda não tinha
chegado. Duas decisões do negócio:

- **"Bloquear" vale para qualquer estação liberada.** Liberada antes da hora,
  o bloqueio só desfaz a antecipação (`liberado_manualmente_em = NULL`) e ela
  abre no dia programado. Aberta pela própria data, ganha
  `bloqueado_manualmente_em` e fica fechada até "Liberar agora" ou uma nova
  data de liberação. Um campo próprio, e não mexer em `liberar_em`, porque a
  data programada é o "dia do desafio" e continua sendo a referência do atraso.
- **O atraso nunca começa antes do dia programado.** `calendario.inicio_do_prazo`
  = o mais tarde entre o dia programado e a última liberação manual. Antecipar
  não encurta o prazo; reabrir depois de um bloqueio recomeça a contagem. O
  §9.2 fala em "data local de liberação", o que a regra anterior lia como a
  liberação efetiva; a leitura nova é a decidida pelo negócio.

Respostas e sugestões gravam em `liberado_em` essa referência (e não mais a
liberação antecipada), para `enviado_em − liberado_em` reproduzir os
`dias_atraso` registrados. O que já estava gravado não foi recalculado: o
ledger é imutável (§3.3). No banco de desenvolvimento não havia resposta de
participante na estação 6, então nada precisou de ajuste.

Liberar e bloquear passaram a exigir campanha editável (não encerrada nem
homologada), como já valia para o calendário.

### 3.29 Primeiro acesso pela base do RH

Pedido do cliente: um cadastro "parecido com o do sistema de sorteios", que
confere matrícula, data de nascimento e os 5 primeiros dígitos do CPF. A 3.24
aceitava nome e matrícula, que são públicos; a §7 registrava o risco (itens 38
a 40).

- **A base entrava só por comando no servidor.** *(Revista — ver 3.36: hoje
  também entra pela tela do Superadmin.)* O arquivo do RH tem data de
  nascimento e CPF; o comando lê o arquivo, gera o código de conferência de
  cada linha e descarta o resto. A base não é um cadastro de contas — é a
  lista de quem pode criar a própria —, então não abre um segundo fluxo de
  cadastro administrativo.
- **Código de conferência: Argon2 sobre um HMAC-SHA256 da data e do início do
  CPF, com a `BASE_RH_CHAVE`.** A combinação tem pouca variedade (alguns
  bilhões de valores): só o Argon2 cairia num ataque fora do ar com o banco
  vazado. A chave fica no `.env`, fora do banco; sem ela não dá nem para
  começar a testar. Trocar a chave invalida todos os códigos — é preciso
  recarregar a base.
- **Nada da base vaza pela resposta.** Matrícula fora da base, desativada ou
  com dados errados recebem a mesma mensagem, e a conferência gasta o mesmo
  tempo nos três casos (sem código real, confere um fictício). As mensagens da
  carga citam linha e matrícula, nunca a data nem o CPF.
- **Limites.** Cinco erros numa matrícula bloqueiam a conferência dela por 15
  minutos; 30 erros por IP em 15 minutos bloqueiam o aparelho. As tentativas
  por IP ficam em `tentativas_identificacao` (só IP e hora) e são apagadas
  depois de um dia.
- **Ficha em vez de dados.** A primeira tela devolve uma ficha assinada (JWT do
  tipo `cadastro`, 10 minutos) com a matrícula. A segunda manda a ficha e a
  senha; o servidor consulta a base de novo — a pessoa pode ter sido
  desativada no meio — e grava nome e setor da base. *(Revisto em
  01/12/2026, decisão do cliente.)* O turno a pessoa **sempre escolhe** na
  segunda tela, entre os turnos ativos (1º, 2º, 3º Turno e Comercial); o da
  planilha não é mostrado nem usado na conta, porque pode estar
  desatualizado. Ele continua guardado na base, que a tela Base do RH mostra.
- Cadastro já existente sem senha mantém os próprios dados; conta de gestão
  sem senha ainda exige o código do Superadmin (3.24). O login não mudou.

No fim da campanha, `limpar-base-rh` apaga a base e as tentativas. Quem já tem
senha continua entrando.

### 3.30 Partida única por estação

Regra 6 do dossiê: uma partida por colaborador em cada estação, para ninguém
ver o gabarito e jogar de novo.

- Tabela `partidas`, com `UNIQUE (campanha, usuário, estação)`. Dois cliques
  simultâneos em "Começar" esbarram na restrição: a segunda inserção é
  desfeita num savepoint e devolve a primeira partida.
- **Começar é o que conta.** "Estação concluída = partida iniciada" (dossiê,
  seção 4): a partida começada habilita o brinde do dia e conta como estação
  concluída no desempate, mesmo que a pessoa feche a página.
- **Reabrir continua a mesma partida** — diferença deliberada. No original,
  fechar a página encerrava a estação com o último progresso. Aqui a pessoa
  volta do ponto em que parou: uma conexão caída no meio do turno não custa a
  estação, e voltar não dá vantagem, porque o estado (e o relógio do Contra o
  Relógio) está no servidor e o que foi respondido não se refaz. Partidas
  deixadas em aberto são encerradas na homologação, com o último progresso.
- Fazer e Avaliar também abrem partida ao começar: a regra é por estação, não
  só por jogo. A Ideia que Vale abre a partida de Melhorar ao ser enviada,
  mas Melhorar só conta como iniciada com o jogo começado **e** a ideia
  enviada (3.33; `partidas.inicios`).

### 3.31 Estações-jogo: a regra no servidor

Os jogos aprovados eram páginas HTML isoladas, com gabarito e pontuação em
JavaScript. Levá-los como estavam violaria duas restrições do pedido: não
enviar gabarito ao navegador e não confiar em cálculo feito nele. Foram
refeitos: cada jogo tem um **motor** em `services/jogos/` (`iniciar`, `jogar`,
`visivel`, `terminou`, `pontos`, `detalhe`), e a tela só desenha o que o motor
devolve.

- O conteúdo, com o gabarito, foi transcrito dos HTML para
  `app/conteudo/sdq26/*.json` e entra em `questoes.conteudo_jogo` pelo comando
  `carregar-estacoes-sdq26`. Esse campo nunca é serializado para o
  participante, e a publicação exige que ele exista.
- O estado da partida fica em `partidas.estado`; cada jogada, em
  `partidas.eventos`, com a hora do servidor (até 400 por partida, para uma
  tela com defeito não encher o banco).
- O resultado é gravado pelo mesmo caminho das perguntas
  (`respostas.gravar_resposta`): resposta, ledger, progresso, passaporte e
  carimbo. O envio comum de resposta recusa os tipos de jogo — só `/jogar`
  chega até eles.
- O atraso de um jogo conta do começo da partida, que é a "primeira resposta".
  Na SDQ26 a campanha é sem redução, então isso só pesa em outra campanha.
- Fazer e Avaliar viraram perguntas de múltipla escolha comuns. As
  alternativas são embaralhadas por pessoa, com semente HMAC: a mesma ordem a
  cada recarga, outra para cada colega.
- **Testar como colaborador** de um jogo devolve o estado à tela a cada
  jogada (a gestão já conhece o gabarito) e não grava partida, resposta nem
  ponto.

Diferenças deliberadas em relação aos HTML:

1. **Perceber:** clicar na faixa de tolerância de um erro já achado não gasta
   clique. No original gastava, contrariando a regra do próprio jogo.
2. **Agir:** os itens afetados são a integral exata das taxas (0,3 + 0,004·t
   por segundo até "parar", 0,05 por segundo até "corrigir", depois zero), no
   relógio do servidor; o original somava passos de 100 ms no navegador. A
   latência da rede entra no tempo de cada carta — décimos de segundo,
   frações de item. Os códigos das cartas são sorteados por partida; no
   original, o código revelava qual carta era armadilha.
3. **Reabrir continua a partida** (3.30).
4. **Avaliar e Melhorar na versão simples**, para todos. A versão completa do
   pacote não foi implementada.

### 3.32 Desempate do dossiê e sorteio registrado

O §15.1 do escopo desempatava por pontos objetivos, pontos de sugestão e
conclusão mais antiga. O dossiê SDQ26, aprovado pela Qualidade, troca isso
por: estações concluídas, estações com nota máxima e menos itens afetados no
Contra o Relógio. "Quem concluiu primeiro" saiu de propósito: penalizaria os
turnos da fábrica.

- **Estações concluídas** usa partida iniciada (3.30), mais as estações
  concluídas sem partida (respostas anteriores às partidas). Melhorar só
  conta com o jogo começado e a ideia enviada (3.33).
- **Notas máximas** conta a estação concluída, sem resposta aguardando
  avaliação, em que a soma das notas finais das **respostas** alcança a soma
  das máximas. A nota da Ideia que Vale não entra nesse critério: ele mede os
  jogos, e a nota da ideia é uma avaliação da organização, sem gabarito. Uma
  estação sem resposta que pontue não conta.
- **Itens afetados** vem do resultado gravado do Contra o Relógio. Quem não
  terminou o jogo não tem valor e fica atrás de quem terminou.
- **Sorteio.** Persistindo o empate, a colocação é dividida. No pódio, e só
  entre quem tem pontos, a homologação exige o resultado do sorteio do
  encerramento: a gestão sorteia fora do sistema e informa a ordem. O servidor
  confere que o sorteio cobre exatamente os empates atuais — um sorteio feito
  sobre um ranking que mudou depois é recusado — e grava a ordem no ranking
  homologado (`desempate_por_sorteio`) e na auditoria.

A migração `0004` acrescentou os critérios ao `ranking_homologado`, para a
classificação congelada guardar o que decidiu cada posição.

*Depois (07/12/2026):* o tempo somado nas estações com tempo entrou entre as
notas máximas e o Contra o Relógio (3.49).

### 3.33 Ideia que Vale obrigatória e com nota

> Substituída em 04/12/2026: a ideia voltou a ser opcional (3.42). A nota
> continua; o prêmio deixou de ser anunciado.

O dossiê previa a Ideia que Vale opcional e sem pontos, e deixava como
pendência da Qualidade se ela sozinha concluía Melhorar. **A Qualidade
decidiu diferente** (30/11/2026): a ideia é obrigatória, a organização avalia
cada uma e a nota soma no ranking. A melhor ideia continua ganhando o prêmio.

- **As duas partes são obrigatórias.** Melhorar só conclui (carimbo, medalha,
  passaporte) com o "Por quê, por quê?" respondido e a ideia enviada; o
  progresso mostra 1 de 2 até lá. No desempate e no brinde do dia, onde vale
  "partida iniciada", Melhorar conta com o jogo começado e a ideia enviada —
  como mandar a ideia também abre a partida, a partida sozinha não prova que
  o jogo começou (`partidas.inicios` olha a pergunta do jogo na partida ou uma
  resposta). Numa estação de melhoria sem pergunta obrigatória, a ideia é a
  única parte. Estação já concluída pela regra anterior continua concluída.
- **A nota usa a avaliação que já existia** (tela da gestão, sem nota
  automática): só a primeira ideia de cada pessoa é pontuável, e sugestão
  aguardando avaliação trava a homologação. O teto é o
  `pontuacao_maxima_sugestao` da campanha, editável na tela da campanha. O
  comando que cria a campanha SDQ26 passou a usar **100** (o valor de uma
  estação), por falta de um número definido; campanhas já criadas mantêm o
  teto que têm.
- A tela mostra "Parte 2 · Obrigatória · Vale até N pontos" com o teto da
  campanha (o desafio passou a devolver `pontuacao_maxima_sugestao`). Com teto
  zero, a etiqueta fica só "Obrigatória" e a faixa volta ao texto do prêmio.
- O texto de apresentação de Melhorar (`conteudo/sdq26/melhorar.json`) foi
  reescrito; numa campanha já carregada, ele muda ao rodar de novo
  `carregar-estacoes-sdq26`.
- Os ganhos ficaram opcionais, e os campos onde e problema entraram como
  colunas novas, vazias nas sugestões antigas. Os códigos de benefício
  anteriores continuam reconhecidos, para as sugestões já gravadas.

### 3.34 Brinde do dia

Concorre quem **iniciou todas as estações programadas para aquele dia**, até a
hora em que a lista é gerada. O dia é o programado da estação, não o de uma
liberação antecipada — a mesma referência do atraso (3.28). Melhorar exige o
jogo começado e a ideia enviada (3.33). A lista fica com a
gestão (tela e planilha); o sorteio é feito no sorteador da Mallory, fora
deste sistema.

### 3.35 Identidade visual SDQ26

Logos, passaporte e carimbos vêm do pacote aprovado (pastas 04, 05 e 07). As
fontes e a paleta seguem as estações (03_Estacoes), que declaram os mesmos
tokens em todas as páginas, e as peças da campanha (05_Fontes_Canvas).

**Fontes.** Inter no texto (400 a 700), Space Grotesk nos títulos, números e
placares (500 a 700), Space Mono e Caveat no passaporte (Caveat 600, como nas
peças), pelo Google Fonts, que a CSP do site já libera. Números de destaque
(pontos, pódio, telão) usam Space Grotesk 700, como o `.big` e o `.score` das
estações.

O PNG do passaporte é desenhado no servidor (Pillow), que precisa dos
arquivos: eles estão em `backend/app/fontes/`, uma pasta por família, com o
`OFL.txt` de cada uma — a licença (SIL Open Font License) permite
redistribuir e exige que o texto dela vá junto. Vieram do repositório oficial
do Google Fonts (`github.com/google/fonts`, pasta `ofl/`) e foram conferidos
contra o hash publicado de cada arquivo. Inter, Space Grotesk e Caveat são
variáveis: o peso entra pelo eixo "Weight" (o padrão do Space Grotesk é o
fino, 300), e o tamanho óptico da Inter acompanha o tamanho do texto. Os
papéis seguem o desenho do passaporte no pacote: Space Grotesk 700 na
saudação, nos valores e nas iniciais; Inter nos rótulos e no texto; Space Mono
nas linhas de máquina e na contagem; Caveat 600 na assinatura, que o PNG
passou a ter. Sem os arquivos, ou sem suporte a fontes variáveis, o PNG sai
com as fontes do sistema (DejaVu no contêiner), no mesmo desenho.

**Paleta.** Os nomes do Tailwind foram mantidos e os tons trocados pelos do
pacote em `tailwind.config.js`, para o sistema inteiro — participante e
gestão — usar a mesma paleta sem reescrever cada tela:

| Token do pacote | Valor | No sistema |
|---|---|---|
| `--bg` | `#EEF1F6` | fundo da página (`slate-100`) |
| `--opt` | `#F5F7FA` | fundo de opção e de caixa (`slate-50`) |
| `--line` | `#D7DDE6` | linhas e bordas (`slate-200`) |
| `--muted` | `#4A5568` | texto secundário (`slate-600`) |
| `--ink` | `#14213A` | texto (`slate-900`) |
| `--band` | `#192744` | marinho (`azul-900`) |
| `--accent` | `#FCCB30` | botão de ação, barras de progresso (`amarelo-400`) |
| `--orange` | `#FE8F33` | destaques, passo da vez, selos (`laranja-500`) |
| `--ok` / `--okbg` | `#1E7A4A` / `#E3F4EA` | certo (`emerald-600/700` e `emerald-50`) |
| `--bad` / `--badbg` | `#B42318` / `#FDE8E6` | errado (`red-600/700` e `red-50`) |

Os demais tons de cada escala vêm das peças (marinhos `#1F3566`, `#2C3F68`,
`#33466F`; laranja-escuro `#D9631E`) ou dos jogos (verdes e vermelhos sobre o
marinho, `#5BD08F`, `#7BE0A6`, `#FF8A7A`, `#FF9B8C`).

Decisões:

- **Botão de ação amarelo com texto marinho**, como o `.btn` das estações. O
  laranja ficou para destaques, como nas estações; o botão secundário é o
  `.btn.ghost` (borda de 2px na cor das linhas), com fundo branco para aparecer
  também sobre o fundo da página.
- **Errado é vermelho, não laranja.** As estações usam `--bad`; o laranja
  antigo dos erros saiu dos jogos, do quiz e do resultado das respostas.
- **Texto laranja sobre fundo claro usa `#B9560C`** (`laranja-700`). O
  `#FE8F33` das estações aparece sobre o marinho; em letra pequena sobre o
  branco ele não passa no contraste mínimo (WCAG AA). O mesmo vale para o
  título das pistas do Decidir, que no original é laranja sobre `--opt`.
- **Os jogos reproduzem as cores de cada elemento do original**: placar
  marinho com os pontos em amarelo, etiqueta `.tag`, lição em marinho com o
  título amarelo, medidores do Decidir verdes, amarelos ou vermelhos nas
  mesmas faixas (65 e 40), estado do relógio do Agir, escada da Melhoria em
  Cadeia, marcadores do Perceber, frase do Fato ou Achismo em cartão marinho e
  o "depois" da comparação em marinho. As peças comuns ficam em
  `componentes/jogos/estilo.ts`.
- **Sem modo escuro.** As estações têm um (`light-dark()`); o sistema
  continua só claro (§7, item 61).

As cenas do Perceber entram no bundle como HTML estático, sem script.

A regra 5 do dossiê — a campanha de expectativa não revela o tema antes da
Revelação — vale para as peças da campanha. A página inicial do sistema, que é
pública, mostra o logo do tema; por isso o endereço só deve ser divulgado a
partir do check-in, que vem depois da Revelação (§7, item 52).

### 3.36 Base do RH pela tela do Superadmin

Pedido do cliente: importar a lista de colaboradores na área do admin, como
no sistema de sorteios. A tela **Base do RH** (`/admin/base-rh`, rotas em
`/api/v1/base-rh`) usa o mesmo carregador do comando `carregar-base-rh`.

- **Revisão da 3.29.** Lá a carga ficou só no servidor para a planilha com
  CPF não passar pelo navegador. Pela tela, ela vai do computador do
  Superadmin ao servidor por HTTPS — o mesmo caminho que ela já faria para
  ser copiada para o servidor. No servidor, o arquivo fica só na memória da
  requisição: não é salvo em disco, e nada dele vai para log, resposta ou
  auditoria além de linha e matrícula nos erros.
- **Só o Superadmin**, conferido no servidor (`UsuarioSuperadmin`) em todas
  as rotas. Gestor da Qualidade e participante recebem 403.
- **Dois passos.** *Conferir* faz todas as validações sem gerar os códigos e
  sem gravar (quantos novos, atualizados e desativados, e que setores e
  turnos seriam criados). *Confirmar* reenvia o arquivo e grava, tudo ou
  nada. A tela exige conferir de novo se o arquivo ou uma opção mudar.
- **Complemento ou carga completa**, escolhido a cada importação; a completa
  desativa quem não veio. Criar setores e turnos que faltam é opção
  explícita, como `--criar-faltantes`. Os nomes são comparados sem acento,
  sem caixa e com o sinal de grau igual ao ordinal: a planilha real do RH
  escreve "1° Turno", e o sistema tem "1º Turno".
- **.xlsx e .csv.** No Excel a data vem como data e o CPF pode vir como
  número sem o zero da frente: com 9 ou 10 dígitos ele é completado até 11. A
  matrícula numérica perde os zeros à esquerda sem como recuperar; a tela
  orienta a formatar a coluna como texto. O "00" do crachá antigo sai sozinho
  ("000174" é gravado como "0174", ver 3.11). Limite de 20 000 linhas e do
  `MAX_UPLOAD_MB`.
- **Tempo.** O código de conferência é Argon2 (~60 ms e 64 MiB cada). A carga
  calcula 4 em paralelo (o Argon2 solta o GIL; a sessão do banco fica na
  thread da requisição): algumas centenas de pessoas levam segundos, e a tela
  espera até 10 minutos. O comando ganhou o mesmo paralelismo.
- **Lista** com busca, setor, situação (ativa, desativada, tentativas
  bloqueadas) e conta (já criou a senha ou não). Ações por pessoa: tirar da
  base, voltar para a base, liberar as tentativas erradas da matrícula e
  corrigir os dados. Não há cadastro manual de uma pessoa: incluir alguém é
  por planilha.
- **Corrigir uma pessoa** (`PATCH /base-rh/{id}`, lápis na lista): matrícula,
  nome, setor, turno e, opcionalmente, refazer a conferência digitando data de
  nascimento e os 5 primeiros dígitos do CPF **juntos** (o código é calculado
  dos dois; meio par é 422). Data e CPF não são gravados nem devolvidos, e a
  auditoria registra só `"conferencia": "redefinida"`. Refazer a conferência
  zera as tentativas erradas, como a carga. **Matrícula:** segue a regra do
  "00" e não pode ser de outra pessoa (na base ou numa conta). Base e conta
  se ligam por ela, então a conta de quem já se cadastrou muda junto (com
  `USUARIO_ATUALIZADO` na auditoria) — mudar só a base deixaria a pessoa criar
  uma segunda conta. O login passa a ser a matrícula nova; senha, pontos e
  respostas seguem (tudo é ligado pelo id). Conta de Superadmin não muda por
  aqui (409). Nome, setor e turno mudam só na base — os da conta se corrigem
  em Usuários e Permissões, que agora tem **Editar dados**
  (nome, setor e turno, pela rota `PATCH /usuarios/{id}` que já existia; é a
  conta que vale no ranking por área e nas tripulações).
- **Apagar a base** pede a palavra APAGAR e repete o `limpar-base-rh`: contas
  já criadas continuam entrando.
- Cada ação fica na auditoria (`BASE_RH_CARREGADA`, `BASE_RH_DESATIVADO`,
  `BASE_RH_REATIVADO`, `BASE_RH_TENTATIVAS_LIBERADAS`, `BASE_RH_EDITADO`,
  `BASE_RH_LIMPA`), com
  o autor e o IP.

### 3.37 Excluir conta só de quem nunca participou

Pedido do cliente: um botão Excluir em Usuários e Permissões, para refazer o
cadastro de alguém (no teste, a própria conta de gestor). Até aqui só havia
Bloquear, que não apaga nada.

- **Só sem participação.** O servidor recusa se a conta tem resposta,
  revisão, sugestão, lançamento de pontos, partida, medalha, histórico ou
  posição homologada de ranking, elegibilidade a prêmio, ou estação com
  resposta ou concluída — e diz o quê. Excluir quem participou apagaria isso
  em cascata e mudaria o ranking; para essa pessoa, continua valendo Bloquear.
- **Estação só aberta não conta.** Abrir uma estação cria o progresso vazio.
  É a mesma regra do painel da gestão: só abrir não é ter iniciado.
- **Nunca o Superadmin nem a própria conta.** Superadmin precisa ser
  rebaixado antes; com isso o principal fica protegido também aqui.
- **Confirmação digitando a matrícula**, conferida no servidor.
- **O que vai junto:** inscrições, passaporte vazio, progresso vazio,
  notificações, sessões e códigos de ativação. Campanhas e perguntas criadas
  pela conta ficam, sem o autor.
- **Auditoria.** `USUARIO_EXCLUIDO` guarda nome, matrícula, perfil, setor e
  turno da conta, com o Superadmin e o IP. Os registros que a própria conta
  fez continuam, mas perdem o vínculo com o autor (a chave é `SET NULL`).
- Quem está na Base do RH pode criar a conta de novo no primeiro acesso.

### 3.38 Senha inicial do participante: o início do CPF

Pedido do cliente: a segunda tela do primeiro acesso igual à do sistema de
sorteios — mostra os dados, avisa que a senha é os 5 primeiros dígitos do
CPF e tem só o botão Confirmar. Antes, a pessoa criava uma senha de pelo menos
8 caracteres, com letra e número.

- **Risco aceito pelo cliente** (30/11/2026), registrado aqui: quem souber a
  matrícula (está no crachá) e o início do CPF de um colega entra por ele e
  joga no lugar dele. No sorteador isso pesa pouco; aqui há pontos e
  prêmios. O limite de tentativas do login (por conta) segura quem tenta
  adivinhar — 100 mil combinações —, mas não quem já conhece o CPF. A troca
  por uma senha própria fica opcional em Meu Perfil, e uma notificação
  (`SEGURANCA_CONTA`, link para o perfil) sugere a troca logo no cadastro.
- **O navegador não escolhe a senha.** A segunda tela reenvia a data de
  nascimento e o CPF da primeira (ficam só na memória da página), e o
  servidor os confere de novo com o código da base antes de qualquer
  gravação. A ficha continua sem CPF. Com outro CPF, ou sem ele, nada é
  criado. Uma senha enviada pelo participante é ignorada.
- Vale para conta nova e para participante sem senha (acesso recuperado pelo
  Superadmin): a senha volta a ser o início do CPF.
- **Gestão sem senha não muda:** código do Superadmin e senha própria, com a
  regra de força. Conta de gestão administra dados pessoais e pontos.
- O hash continua Argon2. Com o banco vazado, 5 dígitos caem rápido num
  ataque fora do ar — mais um motivo para o aviso de troca.
- Login e "Você já tem cadastro" lembram: se não trocou, a senha é o início
  do CPF.

### 3.39 Ranking por setor e por área; comparação de áreas

Pedido do cliente: o gestor acompanhar quais pessoas e quais áreas mais
participam; depois, trocar o turno pela **área** — um agrupamento de setores
como Administrativo, Fábrica e Logística (3.40).

- **Visões.** Participante: Geral, Meu setor, Minha área. Gestão: Geral, Por
  setor, Por área e Comparar áreas. O turno saiu da tela para todos (decisão
  do cliente); a rota ainda aceita `escopo=turno`.
- **Gestão escolhe qualquer setor ou área** (sem escolha, a rota recusa). Os
  interruptores da campanha (`ranking_por_setor`, `exibe_setor_no_ranking`)
  são preferências do que o participante vê; não limitam a gestão, que já vê
  o setor de cada pessoa nos relatórios.
- **Minha área** é a área do setor do participante; ele não escolhe outra. Com
  o setor ainda sem área, a rota recusa com uma mensagem para procurar a
  gestão.
- **Comparar áreas** (`GET /campanhas/{id}/ranking-areas`, só gestão): as
  áreas ordenadas pela **participação** = iniciaram ÷ colaboradores, e, dentro
  de cada uma, os setores dela comparados entre si. Escolha do cliente entre
  participação sobre a base, sobre os cadastrados, média e total de pontos.
  - Colaboradores = base do RH ativa do setor **somada** (sem repetir
    matrícula) a quem tem cadastro no setor; a área soma os seus setores. Assim
    o grupo cuja maioria nem criou a conta não parece engajado. Depois que a
    base é apagada, sobram os cadastrados.
  - "Iniciou" é a regra do painel: partida, resposta ou sugestão.
  - Empate na participação: vale a conclusão (concluíram ÷ colaboradores);
    persistindo, divide a posição. A comparação usa frações exatas.
  - Setores ainda sem área vão para o grupo **Sem área**, no fim e sem
    posição: compará-lo com as áreas de verdade não diria nada.
  - Também mostra cadastrados, concluintes, pontos e pontos por colaborador.
  - O setor de cada pessoa é o do cadastro (para quem tem conta) ou o da base.
- "Ver pessoas" abre o ranking da área ou do setor. As visões acompanham o
  "ao vivo" do ranking.

### 3.40 Áreas: agrupamento de setores

A planilha do RH traz só o setor (38 na carga real). A área agrupa setores
para o ranking.

- Tabela `areas` e `setores.area_id` (migração `0007_areas`, que só
  acrescenta: os setores existentes ficam sem área). Excluir a área deixa os
  setores dela sem área (`SET NULL`); nenhum dado de pessoa muda.
- **Tela Áreas e Setores** (`/admin/areas`), só do Superadmin: criar,
  renomear e excluir áreas, e escolher a área de cada setor, com o filtro
  "só os sem área". Setor novo vindo da planilha aparece sem área até alguém
  encaixar. As rotas de escrita (`POST/PATCH/DELETE /areas`,
  `PUT /setores/{id}/area`) exigem Superadmin; a lista (`GET /areas`) é de
  qualquer usuário logado, para os filtros do ranking.
- Nomes de área não se repetem, sem diferenciar maiúsculas. Cada mudança vai
  para a auditoria (`AREA_CRIADA`, `AREA_ATUALIZADA`, `AREA_EXCLUIDA`,
  `SETOR_AREA_DEFINIDA`).


### 3.41 Gestão reorganizada

Pedido do cliente: revisar a área de gestão — ver as respostas de todos,
escolher a melhor ideia e dar a nota, navegação intuitiva, tirar o que sobra.
O levantamento achou indicadores repetidos em quatro telas, Ideias, avaliações,
pontuação e relatórios escondidos atrás de botões no detalhe da campanha, jogos
aparecendo como "—" nas respostas e telas mortas.

- **Menu** (todas sobre a campanha em foco): Visão geral, Respostas, Ideias,
  Pontuação, Campanhas, Perguntas, Estações, Relatórios. Saíram "Criar
  Pergunta" (o banco já tem o botão), "Editor de Desafios" e "Calendário"
  (viraram as abas da tela Estações) e "Acompanhar Jornada" (virou a seção
  "Por estação" da Visão geral). O detalhe da campanha ficou com atalhos para
  Visão geral, Respostas e Ideias, além de Telão e das ações de situação.
- **Endereços antigos redirecionam** para a tela nova, levando a campanha
  (`?campanha=`). Nenhum link salvo quebra.
- **Respostas**: abas Por pessoa, Por pergunta, A avaliar e Todas.
  - A rota `/respostas` ganhou o filtro `usuario_id`; a de sugestões, `usuario_id` e `area_id`.
  - O relatório de participação devolve `usuario_id` e a área. As planilhas
    não mudaram: as colunas são explícitas.
  - O resumo de um jogo vem do `detalhe_correcao` gravado pelo servidor.
  - Em campanha sem desconto, o atraso sai como zero na lista, porque não muda ponto.
- **Ideias**:
  - Situações visíveis reduzidas a A avaliar, Avaliadas e Escolhidas. As sete
    do banco continuam aceitas, para não perder o que já estava gravado.
  - `POST /sugestoes/{id}/destaque` escolhe a ideia entre as melhores com um
    clique: exige nota quando a campanha tem teto, concede a medalha e entra
    na auditoria (`SUGESTAO_DESTAQUE_ESCOLHIDO`).
  - Tirar da escolha devolve a situação a Avaliada.
  - A tela de avaliação antiga saiu.
- **Visão geral**: "Por turno" virou "Por área" (`por_area` no painel).
- **Removido** (com cópia guardada fora do projeto):
  - as telas mortas `Participantes.tsx`, `ImportarColaboradores.tsx` e `AvaliacaoSugestoes.tsx`;
  - o backend da importação de contas por planilha, que estava desligado
    (rota, esquema, serviço e os 19 testes que eram pulados).
  - O teste que garante que a rota antiga responde 404 continua.
- **Responsável pela campanha**:
  - A exclusão de conta agora recusa quem é o único responsável por alguma
    campanha (3.37); sem responsável, a campanha não pode ser publicada.
  - No "Pronta para publicar?", a pendência ganhou o botão **Assumir como
    responsável**, que usa a rota de gestores já existente.
  - Foi o caso da campanha de teste, cujo responsável era a conta 4171, excluída antes da correção.
- **Verificação.** Telas percorridas no navegador (computador e 375 px). Suíte
  completa: 576 testes passando, nenhum pulado (os 19 pulados eram os da
  importação removida); ruff e build do front limpos.

### 3.42 Ideia que Vale opcional

Pedido do cliente (04/12/2026): a Ideia que Vale não é obrigatória, e a frase
"a melhor ganha um produto Mallory" sai; fica só que uma equipe vai avaliar.

- **Melhorar conclui com o jogo.** `respostas.atualizar_progresso` só conta a
  ideia como atividade quando a estação não tem pergunta obrigatória (estação
  de melhoria sem jogo); com o "Por quê, por quê?", o progresso é 1 de 1.
- **Iniciada = jogo começado** (`partidas.inicios`), para o desempate e o
  brinde do dia. A ideia sozinha abre a partida mas não conta, porque não
  começou o jogo.
- **A nota continua:** quem manda a ideia é avaliado pela gestão, e a primeira
  ideia soma no ranking até o teto da campanha.
- **Telas:** a etiqueta virou "Opcional"; a faixa diz "Uma equipe vai avaliar
  todas as ideias." (e "A nota soma no ranking." quando a campanha tem teto).
  O campo `exige_sugestao` do desafio ficou com o nome, mas quer dizer que a
  estação *tem* a ideia.
- **Texto de apresentação de Melhorar:** a migração `0014_ideia_opcional`
  troca o texto antigo ("as duas obrigatórias… a melhor ideia ainda ganha um
  prêmio") no desafio e na pergunta, só onde ainda é o original.
- Estação já concluída continua concluída. Quem jogou sem mandar ideia fica
  com a estação concluída quando o progresso for recalculado; na produção a
  campanha ainda não tinha começado.
- **Prazo das ideias** (`campanhas.sugestoes_ate`, migração
  `0015_prazo_das_ideias`): último dia de envio, inteiro (até 23h59 de
  Brasília). Na SDQ26 é 10/12, porque no dia 11 a equipe avalia; a migração
  já põe esse dia nas campanhas que terminam em 11/12/2026, e a gestão muda em
  "Ideias aceitas até" na tela da campanha (só datas dentro do período). Depois
  do prazo o servidor recusa o envio (`sugestoes.prazo_encerrado`), a tela
  fecha o formulário e avisa; antes, mostra "Envie sua ideia até …". O jogo da
  Melhorar não muda. `GET /jornada/sugestoes/prazo` informa a tela.
- *Depois (07/12/2026):* a ideia passou a valer antes de a estação abrir (3.50).

### 3.43 Olhar de Qualidade: nova pontuação

Especificação TI (03/12/2026), aplicada em `services/jogos/cena.py`:

- Peso por nível (fácil 1, médio 2, difícil 3; Fábrica soma 12, Escritório
  16). Clique errado gasta uma tentativa e tira 2 pontos.
- Pontos = máx(0, pesos achados ÷ pesos da cena × 100 − 2 × cliques errados),
  com 1 casa, meio para cima (`Decimal`). "Olhar de Qualidade!" só com os 7 e
  nenhum clique errado.
- O detalhe gravado traz `cliques_errados`, `dificeis_encontrados`,
  `dificeis_total`, `erros_ids` e o `motivo_fim` do motor (todos_encontrados,
  cliques_esgotados, finalizado_pelo_colaborador; "abandonada" quando a
  homologação fecha a partida). Ficam guardados para o desempate; a regra de
  desempate em si ainda não foi definida.
- A migração `0013_olhar_pesos` põe os pesos e o desconto no conteúdo já
  gravado das campanhas (o `perceber.json` vale só para as novas).
- O passaporte carimba a estação ao escolher a cena (`_cenas_escolhidas` em
  `api/v1/jornada.py`); a estação em si só conclui no fim do jogo.
- Pontos em todo o sistema aparecem com até 1 casa decimal (`formatarPontos`).

O Contra o Relógio ganhou, antes do "Começar", as três caixas do original (o
relógio corre, siga a ordem certa, cuidado com as armadilhas): uma embaixo da
outra no celular e no tablet, três colunas a partir de 1024 px.

### 3.44 Avaliador de ideias

Pedido do cliente (04/12/2026): uma pessoa que participa da jornada e também
dá nota nas ideias, sem ser gestora.

- **Marcação, não perfil.** `usuarios.avalia_ideias` (migração
  `0016_avaliador_de_ideias`, padrão falso). Um perfil novo mexeria em todas as
  regras que perguntam "participa?" (inscrição, ranking, indicadores,
  elegibilidade, homologação); com a marcação a pessoa continua `COLABORADOR`
  e nada disso muda. `Usuario.avaliador_de_ideias` só é verdadeiro com a
  marcação **e** o perfil participante.
- **Só o Superadmin liga e desliga:** `PUT /usuarios/{id}/avaliador-ideias
  {ativo}`, só para participante (409 para gestão, que já avalia pelo
  perfil). Fica no histórico administrativo (`AVALIADOR_IDEIAS_LIGADO` /
  `_DESLIGADO`). Qualquer troca de perfil desliga a marcação. A permissão
  aparece na ficha como `AVALIAR_IDEIAS`.
- ~~Abre no dia seguinte ao prazo das ideias.~~ **Desde 07/12/2026 abre
  assim que as ideias chegam** (ver 3.55). `GET /jornada/sugestoes/avaliacao`
  diz à tela qual campanha ele avalia (403 para quem não é avaliador).
- **Mesmas rotas da gestão, com a dependência `campanha_das_ideias`:** resumo,
  lista, detalhe, histórico e avaliar aceitam a gestão como antes, e o
  avaliador só na campanha em que está inscrito e depois da abertura. Escolher
  as melhores (destaque) e mudar status continuam `CampanhaGerida`, só gestão.
- **Na nota do avaliador o servidor ignora** destaque, status e observação
  interna enviados: mantém o destaque e a observação que já existiam. A
  observação interna volta em branco para ele na lista, no detalhe e no
  histórico.
- **A própria ideia, não:** `servico.avaliar` já recusa decidir sobre si mesmo
  (403); a tela mostra a ideia dele trancada ("Sua ideia: outra pessoa
  avalia").
- **Telas:** item **Avaliar ideias** no menu (computador e celular) só para
  quem tem a marcação; `/avaliar-ideias` reaproveita o painel de Ideias da
  gestão (`PainelIdeias` com `modoAvaliador`), sem o bloco de escolher e sem a
  observação interna.
- **Quarto perfil na tela** (pedido do cliente, 05/12/2026): em Usuários e
  Permissões, "Avaliador de ideias" aparece em Alterar perfil, no filtro e na
  etiqueta, com a revisão do que ganha e perde (`PerfilExibido` em
  `lib/perfis.ts`). Entre Participante e Avaliador a tela chama
  `avaliador-ideias`; vindo da gestão, `PUT /usuarios/{id}/perfil` aceita
  `avalia_ideias: true` junto com `COLABORADOR`, numa operação só (409 com
  perfil de gestão). A lista filtra por `avalia_ideias`. Continua sendo
  marcação no banco, pelo motivo do primeiro item.

### 3.45 Jeito Certo de Fazer: situações novas e peso por nível

Especificação TI (04/12/2026) e pacote `Jeito_Certo_de_Fazer_TI`:

- **Conteúdo:** as 10 situações do `index.html` novo, cada uma com 4
  alternativas, em `conteudo/sdq26/fazer.json`. Continuam perguntas de
  múltipla escolha corrigidas no servidor; o gabarito não vai ao navegador.
- **Pontos por nível:** fácil 5, médio 10, difícil 20 (total 100), na
  `pontuacao_maxima` de cada pergunta. O nível fica em `config["nivel"]` para o
  desempate por difíceis acertadas; as respostas por situação já ficam
  gravadas (`respostas`). A regra de desempate ainda não foi definida.
- **Ordem:** situações em ordem fixa; alternativas embaralhadas por pessoa
  (a partida é uma só, então é o mesmo que sortear por partida).
- **Telas:** o card de início do jogo original ("Desafio: qual é a maneira
  certa?", 10 situações, 5 a 20 pontos por acerto, 100 pontos, "vale só a
  primeira partida", botão "Começar o desafio"), com os números tirados das
  perguntas gravadas; durante o jogo, "Situação N de 10" e a etiqueta "Vale X
  pontos".
- **Campanhas existentes:** a migração `0017_fazer_por_nivel` troca, no lugar,
  as perguntas da estação Fazer que ainda são as originais e que ninguém
  respondeu; com resposta gravada, nada muda.
- Testes de aceite da especificação em `tests/test_conteudo_sdq26.py`.
- Testes em `tests/test_avaliador_ideias.py`.

### 3.46 Recomeçar a estação de um participante (gestão)

Pedido de 07/12/2026: por duas vezes alguém clicou sem querer e perdeu a
estação, que é de partida única. A regra continua valendo para todos; a
gestão ganha a saída para o caso a caso. No começo era só o Superadmin; no
mesmo dia o cliente pediu que o Gestor da Qualidade também pudesse.

- **Onde:** Respostas › Por pessoa › ficha da pessoa, botão **Recomeçar** em
  cada estação. A ficha também passa a dizer "Começou em … e não respondeu"
  quando há partida sem resposta. Participante não vê o botão, e as rotas
  exigem `UsuarioGestao` (Superadmin e Gestor; 403 para os outros). A gestão
  não recomeça a própria partida do modo colaborador: só quem conta como
  participante da campanha entra na lista.
  `GET /campanhas/{id}/participantes/{usuario}/estacoes` e
  `POST …/estacoes/{estacao}/recomecar` com `motivo` (5 a 500 caracteres).
- **O que sai** (`services/recomecar_estacao.py`): a partida, as respostas da
  estação com revisões e rascunhos, os lançamentos de pontos ligados a essas
  respostas (inclusive ajustes), o progresso e as medalhas automáticas que
  deixaram de ter critério (o carimbo da estação). Se a jornada estava
  concluída, o passaporte volta a "em andamento". Tudo reaparece quando a pessoa
  concluir de novo.
- **O que fica:** a Ideia que Vale e os pontos dela, medalha manual e de ideia
  em destaque, e ajustes avulsos de pontos (sem resposta ligada).
- **Registro:** antes de apagar, a tentativa inteira vai para o Histórico
  Administrativo (`ESTACAO_RECOMECADA`): partida e jogadas, respostas,
  lançamentos, progresso, medalhas, pontos retirados e o motivo. O estado do
  jogo (que tem o gabarito) não é copiado. A pessoa recebe um aviso com link
  para a estação.
- **Recusado (409):** ranking homologado, campanha encerrada ou arquivada,
  estação fora do prazo (a pessoa não conseguiria jogar de novo — prorrogue
  antes) e quando não há nada a recomeçar.
- **Olhar de Qualidade recomeçado:** a nova partida não oferece a cena já
  jogada (quem jogou a Fábrica recebe o Escritório, e vice-versa), porque a
  pessoa já viu os erros dela. A cena sai do registro do recomeço no Histórico
  (`participante_id` e `partida.cena` em `dados_anteriores`), lido por
  `recomecar_estacao.cenas_ja_jogadas`; `partidas_jogo.preparar` grava
  `cenas_bloqueadas` no estado do jogo e o motor recusa a escolha (409). Na
  tela, o cartão fica cinza, com "Você já jogou esta cena". Se a pessoa não
  chegou a escolher cena, as duas ficam livres; se já jogou as duas, fica
  bloqueada só a última. Sem tabela nem migração nova.
- Testes em `tests/test_recomecar_estacao.py`.

### 3.47 "Deseja realmente sair?" com a partida em andamento

Pedido de 07/12/2026, junto com o 3.46: quem tenta sair de uma estação com a
partida em andamento (começou, não terminou, ainda no prazo) vê a pergunta
antes. Antes de começar e depois de terminar, sai sem pergunta.

- **Texto** (`mensagemDeSaida` em `paginas/Desafio.tsx`): a partida vale uma
  vez, continua aberta e a pessoa volta de onde parou; no Contra o Relógio,
  avisa que o tempo continua correndo. Botões "Continuar na estação"
  (principal) e "Sair mesmo assim" (`componentes/ConfirmarSaida.tsx`).
- **O que pergunta:** link "Minha Jornada", menu lateral e barra do celular,
  notificações, botão ou gesto de voltar (`useBlocker`) e o Sair da conta (o
  cabeçalho consulta `lib/saidaProtegida.ts`). Fechar ou recarregar a aba
  mostra o aviso do próprio navegador (`beforeunload`), cujo texto não muda.
- **Roteador:** o `useBlocker` só existe no roteador de dados, então o app
  trocou `BrowserRouter` por `createBrowserRouter` com as mesmas rotas
  (`createRoutesFromElements`). O `ProvedorAuth` ficou fora do roteador, porque
  não usa navegação.
- Só no front; o servidor não muda. Conferido no navegador (dev): Contra o
  Relógio e Jeito Certo de Fazer, sem pergunta antes de começar, link, menu,
  voltar, Sair da conta (ficar e sair) e a 375 px.

Junto com o 3.46 e o 3.47: o aviso de medalha apontava para `/conquistas`, que não
existe (página de erro). Agora leva a Minha Gamificação (`/gamificacao`), e
`/conquistas` redireciona para lá, para os avisos já gravados.

### 3.48 Caminhos da Decisão: caso reescrito e card de início

HTML `Caminhos_da_Decisao/index.html` (07/12/2026), aprovado na prévia local:

- **Conteúdo** (`app/conteudo/sdq26/decidir.json`): "O erro que ninguém viu"
  reescrito. A 1ª cena tem 4 pistas (2 fichas, −3 no Prazo cada); as cenas têm
  até 4 alternativas; há uma 3ª decisão (s3, as cópias da ficha antiga no
  posto). Pontos: 40 + 35 + 25 = 100 no melhor caminho; 18 finais possíveis
  (100, 90, 88, 87, 83, 78, 75, 71, 64, 58, 52, 48, 46, 45, 36, 30, 15, 0).
- **Final "Decisão de Qualidade" só com 100** (`final_exige_100`): quem chega
  ao fim do melhor caminho sem ter registrado o erro (88) fica com "Qualidade
  protegida, mas faltou algo", como no original.
- **Ordem sorteada** (`embaralhar_opcoes`): o motor sorteia a ordem das
  alternativas de cada cena ao começar a partida (semente da partida) e guarda
  em `estado["ordens"]`. A tela manda a posição clicada; o servidor traduz para
  a opção do conteúdo. Recarregar não muda a ordem. Partidas sem `ordens`
  (anteriores) seguem a ordem do conteúdo.
- **Card de início** (`InicioCaminhos`): título do caso, medidores, as três
  caixas (Leia, Investigue, Decida) e o card "Começar" com a frase do caso,
  mais o aviso da partida única.
- **Migração `0018_decidir_caso_novo`:** troca o `conteudo_jogo` no lugar só
  onde ainda é o original e ninguém começou partida nem respondeu (a partida
  guarda índices do conteúdo); com partida, mantém e avisa no log. Troca
  também o "Para levar para a rotina" onde ainda é o original.

### 3.49 Tempo por estação (desempate)

Pedido do cliente (07/12/2026): a gestão põe até 2 minutos em cada estação, e
o tempo serve de desempate. Decisões dele: **critério separado** (os pontos
não mudam; nada de misturar o tempo em casas decimais da pontuação), **ao
acabar o tempo a estação encerra** e vale o que foi feito, e o tempo entra
**depois das notas máximas**.

- **Quem define:** Superadmin e Gestor, em Gestão › Estações, no seletor ao
  lado de "Adicionar pergunta": sem tempo, sugestões de 30 s a 2 min (de 15
  em 15) ou "Outro tempo…", em que o gestor digita minutos e segundos.
  Rota `PUT /campanhas/{id}/estacoes/{id}/tempo` com `UsuarioGestao`;
  o servidor aceita de 10 a 120 s (422 fora disso) e audita
  `TEMPO_DA_ESTACAO`. **Trava** (409) quando a estação já tem partida, para o
  tempo valer igual para todos; a tela mostra o cadeado.
- **Relógio no servidor** (`services/cronometro.py`): a partida copia o limite
  (`partidas.tempo_limite_segundos`) e marca `cronometro_desde` no Começar. Em
  Melhorar, a ideia enviada antes não liga o relógio; só o jogo. O navegador só
  exibe a contagem: quem decide se acabou é o servidor, com 3 s de tolerância
  para a rede.
- **Ao esgotar:** jogada ou resposta depois do prazo recebe 409. A partida é
  fechada com `motivo_fim = "tempo_esgotado"` e `encerrada_em` = início +
  limite, por `fechar_se_esgotou`, chamado ao abrir e ao começar a estação, e
  por `fechar_esgotadas` na homologação. Jogo: vale o último progresso, como
  na partida abandonada. Perguntas: valem as respondidas e a estação conclui.
  Na tela, o quiz vai direto ao resultado e marca as que faltaram como "sem
  resposta".
- **Ranking:** ordem pontos → estações concluídas → estações com 100 →
  **menos tempo** → Contra o Relógio → sorteio. O tempo é a soma, nas
  estações ativas com tempo, do tempo gasto (até o limite, em centésimos);
  estação não jogada conta o limite inteiro. *Desde 08/12/2026, só entram as
  estações que já abriram* (data de liberação, ou a antecipação manual):
  antes, a estação do dia seguinte com tempo já somava o limite inteiro para
  todos, o que não mudava a ordem, mas deixava o tempo mostrado maior que o
  jogado (`cronometro._limites_que_contam`). Sem nenhuma estação com tempo, o
  critério não existe (`tempo_segundos` nulo). Aparece no pódio e na lista
  ("1 min 19,86 s") e é congelado em `ranking_homologado.tempo_segundos`.
- **Tela do participante:** aviso antes do Começar e relógio flutuante
  (laranja abaixo de 15 s), que recarrega a estação ao zerar.
- **Migração `0019_tempo_por_estacao`:** só colunas novas, todas nulas; nada
  muda enquanto a gestão não definir tempo.
- **Verificado:** `tests/test_cronometro.py` (6 testes) e, no navegador (dev),
  gestão definindo 1 e 2 min, aviso, relógio, fim por tempo no Fazer e o tempo
  no ranking.

### 3.50 Ideia a qualquer momento e "ideia" no lugar de "sugestão"

Relato do cliente (07/12/2026): em "Sugestões de melhoria" o formulário
aparecia, mas o envio falhava com "A estação de melhorias ainda não foi
liberada", porque o servidor só aceitava a ideia com a estação Melhorar
aberta. Decisão dele: **aceitar a ideia a qualquer momento** da campanha.

- **Regra** (`sugestoes.enviar`): a ideia é aceita com a campanha publicada,
  dentro do período e até o prazo das ideias (3.42), com a estação aberta,
  fechada ou bloqueada pela gestão. Só com a estação aberta ela grava a
  referência de atraso (`liberado_em`, `dias_atraso`); antes, fica sem.
- **A estação não é tocada antes de abrir:** a rota só abre a partida e
  recalcula progresso e passaporte quando a ideia tem `liberado_em`. Assim
  nenhuma partida nasce numa estação fechada. Quando a estação abre, o jogo
  segue igual; a ideia já enviada conta para o progresso e para o desempate
  como qualquer outra (o momento usado é o do jogo, se for depois).
- **Textos:** "sugestão" virou "ideia" em tudo que aparece para as pessoas
  (formulário, página "Ideias de melhoria", botão em Minha Jornada, gestão, relatórios e planilha,
  histórico, notificações, extrato). Rotas, tabelas, campos e nomes no código
  continuam `sugestao`/`sugestoes`, para não exigir migração. Lançamentos de
  pontos já gravados guardam o texto antigo ("Sugestão de melhoria").
- **Teste:** `test_ideia_antes_de_a_estacao_abrir_e_aceita_sem_mexer_na_estacao`
  substitui o que exigia a recusa (403).
- **Janela da ideia na gestão:** em duas colunas no computador (ideia à
  esquerda, nota à direita), sem rolagem em 1366×768. A nota vem antes da
  escolha, e o botão "Salvar e escolher como melhor" faz as duas coisas numa
  chamada (`/avaliar` com `destaque`, que o servidor só aceita da gestão). A
  escolha separada continua exigindo nota salva quando a campanha tem teto.

### 3.51 Excluir ideia (só o Superadmin)

Pedido do cliente (07/12/2026): um botão para o admin excluir a ideia,
"mas somente para o admin". Escolha dele: **excluir de vez**, não esconder.

- **Quem:** só o perfil ADMIN (`UsuarioSuperadmin` na rota
  `POST /campanhas/{id}/sugestoes/{sugestao_id}/excluir`). Gestor SGQ,
  avaliador e participante recebem 403; na tela o botão só aparece com
  `ehAdmin` e fora do modo avaliador. Campanha encerrada, arquivada ou com
  ranking homologado recusa (409, `garantir_editavel`).
- **Motivo obrigatório** (5 a 500 caracteres). Vai para o Histórico
  Administrativo (`SUGESTAO_EXCLUIDA`), com uma cópia da ideia em
  `dados_anteriores`: autor, textos, nota, situação, quantas avaliações e os
  lançamentos de pontos retirados. É o único lugar onde o conteúdo fica.
- **O que sai** (`sugestoes.excluir`): a ideia, as avaliações dela e os
  lançamentos de pontos ligados a ela (o ranking cai na mesma hora). Se era a
  ideia que contava pontos e a pessoa mandou outra, a mais antiga das
  restantes passa a contar, e a nota que ela já tinha é creditada. A medalha
  de ideia escolhida sai se a pessoa deixar de ter ideia escolhida.
- **O que fica:** a partida e o progresso da estação Melhorar. Quem jogou a
  estação não volta a vê-la como pendente.
- **Testes:** `test_so_o_superadmin_exclui_ideia_e_com_motivo`,
  `test_excluir_ideia_avaliada_tira_os_pontos_e_registra`,
  `test_excluir_a_primeira_ideia_faz_a_seguinte_valer_nota`,
  `test_nao_exclui_ideia_com_ranking_homologado`.
- **Anexo:** o arquivo do anexo (3.53) é apagado depois do commit; o
  histórico guarda só o nome dele.

### 3.52 Tempo da estação sem teto e aviso de atraso

Pedidos do cliente (07/12/2026):

- **Tempo:** o limite de 2 minutos (3.49) saiu: "limite quem determina é o
  gestor". `cronometro.LIMITE_MAXIMO` passou a 24 horas, só para barrar erro
  de digitação (o mínimo continua 10 s). Na tela, "Outro tempo…" aceita
  qualquer número de minutos, e a lista sugere de 30 s a 30 min. Migração 0019
  sem mudança: a coluna já é um inteiro de segundos.
- **"aceita resposta atrasada":** a tela Estações mostrava o valor do desafio
  sozinho, mas o atraso só vale com a campanha **e** o desafio aceitando
  (`calendario.py`). Com "Aceitar respostas atrasadas" desligado na campanha,
  a frase some; com ele ligado, a tela diz o que vale para cada desafio.

### 3.53 Anexo da ideia (imagem ou PDF)

Pedido do cliente (07/12/2026): um botão para anexar imagem ou PDF ao sugerir
um projeto. Opcional, até 10 MB (migração 0020).

- **Um anexo por ideia**, mandado pelo autor logo depois da ideia
  (`POST /jornada/sugestoes/{id}/anexo`). Em "Suas ideias" dá para anexar ou
  trocar enquanto a ideia não foi avaliada; avaliada, recusa (409).
- **Conferido pelo conteúdo** (`services.anexos_ideia`): PDF precisa da
  assinatura `%PDF-`; imagem (JPG, PNG, WebP) é aberta pelo Pillow e
  reescrita em WebP, o que tira o EXIF e a localização da foto (LGPD). Outro
  tipo ou extensão que não confere com o conteúdo: 400. O servidor lê no
  máximo 10 MB + 1 byte.
- **Acesso:** link assinado que expira em 1 hora (`/arquivos/ideias/{id}`),
  que só sai nas respostas para o autor, a gestão e os avaliadores. Imagem
  abre no navegador; PDF vem como download, para não abrir como página do
  sistema.
- **Testes:** `test_autor_anexa_pdf_e_gestao_recebe_o_link`,
  `test_anexo_recusa_tipo_errado_grande_e_de_outra_pessoa`.

### 3.54 Pontuação das tripulações (a planilha na plataforma)

Pedido do cliente (07/12/2026): na área da gestão, uma página de tripulação
preenchida com as realizações das dinâmicas das equipes, com a planilha
"Pontuação das Tripulações · #SDQ26" como modelo (migração 0021). Decisões
dele: **tudo digitado**, como na planilha, e **só a gestão** preenche e vê.

- **Tela:** Gestão → Tripulações (`/gestao/pontuacao-tripulacoes`), por
  campanha. Tabela com as 19 tripulações em ordem de ranking (as 3 primeiras
  em amarelo) e, ao clicar em "Preencher", os campos da planilha: nº de
  colaboradores, estações realizadas, soma dos pontos; SEGUNDOU e dinâmica
  (postou com #TRIPxx?, data, ≥ 50%?); responsável / observações. A tela de
  nomes e setores (`/gestao/tripulacoes`) continua separada, com link.
- **Cálculo no servidor** (`services.pontuacao_tripulacoes`), com as fórmulas
  da planilha: participação = mín(1, estações ÷ (colaboradores × 6)) × 50,
  arredondada a 1 casa; status na ordem da planilha (Pendente, Não realizada,
  Falta a data, Fora do prazo, Menos de 50%, Validada, Falta conferir 50%),
  só "Validada" pontua; total = participação + SEGUNDOU + dinâmica; ranking
  por total, depois % de participação, depois média de pontos por
  colaborador; empate em tudo divide a posição.
- **Parâmetros por campanha** (prazos, pesos, estações por colaborador).
  Antes de salvar, valem os da planilha: 50/30/20, 6 estações, início da
  dinâmica no 1º dia da campanha, prazo do SEGUNDOU no 2º e da dinâmica no 4º.
- **Histórico:** cada gravação vai ao Histórico Administrativo
  (`TRIPULACAO_PONTUACAO`, `TRIPULACAO_PARAMETROS`) com antes e depois.
  Campanha arquivada recusa (409); encerrada aceita, porque a dinâmica pode
  ser conferida depois do fim.
- **Testes:** `tests/test_pontuacao_tripulacoes.py`.

### 3.55 Avaliador de ideias sem espera pelo prazo

Pedido do cliente (07/12/2026): o avaliador de ideias vê e dá nota nas ideias
a partir de hoje, sem esperar o dia seguinte ao prazo de envio (10/12 na
#SDQ26). Entre "data configurável na campanha" e "tirar a trava de vez", ele
escolheu **tirar a trava de vez**, sabendo que o avaliador ainda pode enviar a
própria ideia depois de ler as dos colegas.

- **Saíram** `abertura_para_avaliadores` e `avaliacao_aberta_para_avaliadores`
  (`services/sugestoes`), a recusa 403 "A avaliação das ideias abre em…" de
  `campanha_das_ideias` e os campos `aberta` / `abre_em` de
  `GET /jornada/sugestoes/avaliacao`. A tela "A avaliação abre em…" também saiu.
- **Continua igual:** só na campanha em que ele está inscrito, nunca a própria
  ideia, sem escolher as melhores, sem status e sem a observação interna.
- **A nota vale na hora**, como a da gestão: entra no ranking ao salvar (ledger
  `SUGESTAO`), exceto ideia não pontuável, e o autor é notificado.
- **Testes:** `test_dentro_do_prazo_o_avaliador_ja_le_e_da_a_nota` em
  `tests/test_avaliador_ideias.py`.

### 3.56 Contra o Relógio revisado e troca de jogo em campanha publicada

Pedido do cliente (08/12/2026): o Contra o Relógio (Agir) fica igual à versão
revisada do HTML do pacote (o arquivo veio com o nome "Caminhos da
decisão.html", mas é o Agir; o cliente confirmou).

- **Conteúdo (`conteudo/sdq26/agir.json`):** novos textos das 7 cartas de
  etapa, **14 armadilhas** (eram 9; saíram "recado para o próximo turno" e
  "guardo de cabeça", entraram ritmo, colega, só o que vi, foto, certeza,
  como antes e encerrado), novo texto do papel "Avisar, separar e anotar".
  Relógio, penalidades e faixas não mudaram. O motor não depende do número
  de cartas.
- **Tela:** a caixa de início do original (`InicioRelogio`): a frase do
  desafio, as três caixas de como jogar (com "alguns passos têm mais de uma
  carta"), "Você começa com 100 pontos. Cada item afetado tira 1 ponto." e o
  Começar. No jogo, a dica abaixo de "A ordem certa de agir".
- **Campanha já publicada:** o jogo fica copiado em `questoes.conteudo_jogo`,
  então mudar o arquivo não muda a campanha. O comando
  `python -m app.cli atualizar-jogo-sdq26 --campanha N --atitude AGIR` troca o
  conteúdo pela versão do pacote (e a apresentação do desafio). **Recusa se
  a estação já tem partida ou resposta**, para o jogo valer igual para todos.
  Fica no histórico como `JOGO_SDQ26_ATUALIZADO`.
- **Testes:** `test_agir_versao_revisada_tem_7_cartas_de_etapa_e_14_armadilhas`
  (`tests/test_jogos.py`) e os dois `test_atualizar_jogo_*`
  (`tests/test_conteudo_sdq26.py`).

### 3.57 Tempo do desempate só para a gestão (08/12/2026)

- **Pedido:** o participante não vê o tempo no ranking; a gestão e o relatório
  veem.
- **Como:** `tempo_segundos` sai preenchido em `/ranking` e `/ranking-homologado`
  só para quem é gestor da campanha e não está no modo colaborador. Para o
  participante e no telão ele vai **nulo do servidor**: não é só a tela que
  esconde. A ordem do ranking continua usando o tempo.
- **Relatório:** Relatórios → Participação ganhou a coluna "Tempo" (e a
  planilha, "Tempo nas estações com tempo (segundos)"), com a mesma soma do
  ranking (3.49): só estações com tempo já abertas; quem não jogou conta o
  limite inteiro.
- **Teste:** `test_tempo_so_para_a_gestao_e_no_relatorio` (`tests/test_cronometro.py`).

### 3.58 Resultado só depois do fechamento (Fato ou Achismo, 09/12/2026)

- **Pedido:** pessoas passavam as respostas umas para as outras. No Fato ou
  Achismo, durante o jogo a pessoa só responde e segue; acerto, explicação e
  pontos aparecem quando a estação fecha (10/12, 7h30). Decisões do cliente:
  **segurar os pontos no ranking até fechar** e **não aceitar resposta depois
  do fechamento**.
- **Marca sem migração:** `config.resultado_apos_encerrar` nas perguntas da
  estação (`services.resultado_oculto`). Liga com
  `python -m app.cli ocultar-resultado-ate-fechar --campanha N --atitude AVALIAR --encerrar "2026-12-10 07:30"`,
  que também põe o fechamento no desafio, desliga a resposta atrasada e
  embaralha por pessoa a fase 2 (`grupo_embaralhar: "fase2"`; a fase 1 já era
  embaralhada). Fica no histórico como `RESULTADO_APOS_FECHAR`.
- **O que espera o fechamento (no servidor, não só na tela):** certo/errado,
  explicação, pontos e a alternativa correta na resposta e na reabertura da
  estação; a lição final; a revisão (409); o placar do jogo; os pontos da
  estação no ranking, telão, Minha Gamificação, passaporte e extrato; a "nota
  máxima" do desempate. O ledger grava normalmente: só a soma espera
  (`condicao_lancamento`). A gestão vê tudo em Pontuação (`com_ocultos=True`);
  o ranking, inclusive o da gestão, espera, para valer igual para todos.
- **Testes:** `tests/test_resultado_oculto.py`.

### 3.59 Melhoria em Cadeia com banco de casos (especificação de 08/12/2026)

- **Pedido:** nova versão do index.html da Estação 6 e a especificação da
  Qualidade. Abre em 10/12, 8h.
- **Conteúdo:** `app/conteudo/sdq26/melhorar.json` transcreve o `BANCO` do
  arquivo: 6 casos (F1–F3 da fábrica, E1–E3 do escritório), cada um com 5
  pistas e 4 decisões (3 "por quês" e 1 melhoria) de 4 opções, com a
  explicação de cada errada. A versão simples ficou em `melhorar_simples.json`.
- **Regras no servidor** (`services/jogos/cadeia.py`, `_CadeiaBanco`): no
  Começar, sorteio de 1 caso de cada tipo (fábrica primeiro) e da ordem das
  opções, gravados na partida. Errou: a explicação daquela opção, a opção
  fica desabilitada e a decisão não pontua. 12,5 pontos por decisão certa de
  primeira, máximo 100. Ao terminar o caso 1, a ação `proximo` (botão "Ir para
  o Caso 2") passa ao caso do escritório. Partida fechada no meio (página ou
  tempo) vale as decisões já certas de primeira.
- **Versões convivem:** o motor escolhe pela forma do conteúdo gravado na
  pergunta (`casos` ou `niveis`), então campanhas e partidas antigas seguem na
  versão simples.
- **Sorteio variado:** a semente da partida inclui o início dela, e o "Testar
  como colaborador" da gestão usa semente nova a cada teste. Estação
  recomeçada sorteia de novo.
- **Tela:** a tela de início do arquivo (`InicioCadeia`): a frase, os quatro
  cartões numerados, "Uma tentativa só" com o tempo da estação, quando houver,
  e o Começar. No jogo: problema, pistas, escada de porquês, barra das 8
  decisões e placar; no fim, a faixa, os pontos e "X de 8 decisões certas no
  primeiro clique". A Ideia que Vale continua separada, como Parte 2.
- **Tempo:** os 5 minutos da especificação são definidos pela gestão no
  Editor de desafios, como nas outras estações (3.52).
- **Campanha já publicada:**
  `python -m app.cli atualizar-jogo-sdq26 --campanha N --atitude MELHORAR`.
  A troca passou a ignorar a partida aberta só pela Ideia que Vale (sem
  jogo); continua recusando se alguém já começou o jogo.
- **Relatório de respostas:** "7 de 8 decisões de primeira · casos F2 e E3".
- **Testes:** `tests/test_jogos.py` (banco completo, sorteio, pontos, ordem
  fixa na partida, gabarito fora da tela), `tests/test_conteudo_sdq26.py`
  (troca com a Ideia já enviada) e `tests/test_partidas_jogo.py` (partida pela
  API).

### 3.60 Ranking oculto para os participantes (09/12/2026)

Na aba Ranking, a gestão tem o cartão "Ranking para os participantes":

- **Visível**: como sempre foi;
- **Oculto**: some agora, até a gestão mudar;
- **Programar**: some a partir de uma data e hora e, se quiser, volta em
  outra (em branco, fica oculto até a gestão mudar). Quem decide é o relógio
  do servidor; a hora digitada é de São Paulo.

Campos em `campanhas`: `ranking_oculto`, `ranking_ocultar_em`,
`ranking_mostrar_em` (migração 0022). A regra fica em
`services/visibilidade_ranking.py`.

- **O que some (no servidor, não só na tela):** pódio, lista e a própria
  posição em `GET /ranking`; posição, variação e "quanto falta" em
  `GET /jornada/gamificacao` (os pontos da pessoa continuam); a classificação
  homologada para o participante; e o telão, que segue o mesmo controle até
  quando quem abre é a gestão, porque fica na TV.
- **Gestão:** continua vendo tudo, menos no modo colaborador.
- **Tempo real:** a assinatura do fluxo SSE inclui se o ranking está oculto,
  então as telas abertas se atualizam na hora programada sem recarregar.
- **Controle:** `GET`/`PUT /campanhas/{id}/ranking/visibilidade`, só gestão,
  com auditoria `RANKING_VISIBILIDADE_ALTERADA`.
- **Testes:** `tests/test_ranking_oculto.py`.

**Incidente do deploy (09/12/2026).** A migração 0022 (`ALTER TABLE
campanhas`) ficou esperando a tabela, e toda consulta de campanha entrou na
fila atrás dela: o sistema parou em "Carregando campanhas…". Quem segurava a
tabela era o ranking ao vivo: a sessão da requisição do SSE, usada para
checar o acesso, ficava aberta enquanto a tela estivesse aberta ("idle in
transaction", uma delas por 56 minutos). Correções:

- `GET /ranking/stream` fecha a sessão da requisição antes de transmitir; o
  laço já usa sessões curtas próprias
  (`tests/test_ranking.py::test_ranking_ao_vivo_nao_segura_conexao_do_banco`);
- `alembic/env.py` faz `SET lock_timeout = '15s'` no PostgreSQL: se a tabela
  estiver presa, a migração desiste com erro, em vez de travar o sistema, e o
  container tenta de novo.

---

## 4. Modelo de dados

31 tabelas, agrupadas por domínio.

| Domínio | Tabelas |
|---|---|
| Organização | `setores`, `turnos` |
| Identidade | `usuarios`, `codigos_ativacao`, `sessoes_refresh`, `logs_auditoria` |
| Base do RH | `base_colaboradores`, `tentativas_identificacao` |
| Campanha | `campanhas`, `campanha_gestores`, `inscricoes`, `passaportes`, `estacoes`, `desafios_diarios` |
| Conteúdo | `questoes`, `alternativas`, `regioes_interativas` |
| Participação | `partidas`, `respostas`, `respostas_revisao`, `rascunhos_resposta`, `progresso_estacoes` |
| Sugestões | `sugestoes`, `avaliacoes_sugestao` |
| Pontuação | `lancamentos_pontos`, `historico_ranking`, `ranking_homologado` |
| Gamificação | `conquistas`, `conquistas_usuario`, `notificacoes`, `elegibilidade_premiacao` |

### Restrições que sustentam as regras de negócio

| Restrição | Regra do escopo |
|---|---|
| `usuarios.matricula` único (texto) | 26.1 — uma matrícula, um colaborador; zeros à esquerda preservados, exceto o prefixo "00" do crachá antigo |
| `UNIQUE (campanha, usuario)` em `passaportes` | 26.2 — um passaporte por campanha |
| `UNIQUE (campanha, usuario, questao)` em `respostas` | 15.2 — a primeira resposta é a que vale |
| Índice único parcial em `lancamentos_pontos` | 15.5 — sem pontuação duplicada |
| `UNIQUE (campanha, ordem)` em `estacoes` | ordem estável das seis estações |
| `UNIQUE (estacao_id)` em `desafios_diarios` | uma programação por estação |
| `UNIQUE (campanha, usuario, estacao)` em `partidas` | dossiê SDQ26, regra 6 — uma partida por estação |
| `base_colaboradores.matricula` único | uma linha da base do RH por matrícula |

A tabela `alternativas` serve aos oito tipos de questão: `correta` para múltipla
escolha, checkbox, V/F e decisão situacional; `posicao_correta` para ordenação;
`texto_par` para associação; `peso` para pontuação parcial.

---

## 5. O que as etapas entregaram

### Modo colaborador do Gestor da Qualidade

- **Quem:** só o perfil SGQ (`Usuario.pode_modo_colaborador`). O Superadmin
  continua com o ambiente de teste, que segue separado.
- **Como liga:** o frontend guarda o modo no `sessionStorage` da aba e manda o
  cabeçalho `X-Modo-Jornada: colaborador`. `deps.usuario_atual` só aceita o
  cabeçalho de quem é SGQ e marca `usuario.modo_colaborador` (atributo da
  requisição, nunca gravado). O perfil no banco não muda.
- **O que libera:** as rotas da jornada (`exigir_participante`) e
  `permissoes.participa_da`. Na primeira requisição o gestor ganha inscrição
  nas campanhas publicadas que não são de teste
  (`campanhas.inscrever_gestor_nas_publicadas`). Com isso ele tem passaporte,
  responde e recebe pontos no ledger.
- **Por que fica fora do ranking:** `consulta_participantes` e
  `ids_participantes` seguem filtrando perfil COLABORADOR, e são a base de
  ranking, indicadores, relatórios, elegibilidade, telão e tripulações. As
  leituras da gestão que ainda não usavam esse filtro passaram a usar:
  respostas por questão, pontuação detalhada, sugestões, respostas recebidas,
  fila de pendentes, extrato (404 para quem não participa) e a contagem de
  respostas no editor de questões.
- **Consequências:** respostas abertas e ideias do gestor nunca entram nas
  filas de avaliação, então não recebem nota. Se um SGQ for rebaixado a
  participante, os pontos ganhos no modo colaborador passam a contar, como já
  acontece com quem é rebaixado.
- **Testes:** `tests/test_modo_colaborador.py`.

### Ranking das tripulações (só gestão)

- **Onde:** Ranking › aba **Tripulações**, que só aparece para a gestão. A rota
  `GET /campanhas/{id}/ranking-tripulacoes` exige `UsuarioGestao`, então
  participante recebe 403. Não vai para o telão.
- **Quem é de cada tripulação:** as 19 tripulações da arte "Conheça as
  tripulações da #SDQ26" ficam fixas em `app/services/tripulacoes.py`. O vínculo
  é **derivado** do setor, sem cadastro paralelo; reimportar a base do RH já
  reflete na hora.
  - A comparação de nomes ignora acento, caixa e pontuação ("ADM. DE VENDAS" =
    "Adm de Vendas").
  - Só Injeção / Moinho / Abastecimento (TRIP01–03) e Montagem (TRIP04–05)
    dependem do turno. Temporários Montagem vai com a Montagem.
- **Integrantes:** a base do RH (ativos) mais os inscritos. Para quem tem conta
  valem o setor e o turno da conta; gestão e Superadmin ficam fora.
- **Classificação:** média de pontos confirmados por integrante. Quem não criou
  a conta ou não jogou conta como zero. Empate: participação; empate total
  divide a posição. Tripulação sem integrante fica sem posição.
- **Sem tripulação:** grupo no fim, fora da classificação, com o motivo visível
  por setor. Os casos são:
  - setor fora da arte (Qualidade, Afastados);
  - turno que não se encaixa: Injeção ou Montagem em turno "Comercial", sem
    turno na base do RH, ou Montagem no 3º turno.
- **Ajuste pela gestão** (tela `/gestao/tripulacoes`, botão "Ajustar nomes e
  setores" na aba). Superadmin e Gestor podem:
  - renomear qualquer uma das 19. A tabela `tripulacoes` guarda só as
    renomeadas, e voltar ao nome da arte apaga a linha;
  - escolher a tripulação de um setor em `setores.tripulacao`: um código,
    `FORA` ou vazio (segue a arte). Escolher o mesmo que a arte grava vazio.
  - Setores divididos por turno não têm escolha (409). A tripulação deles vem
    do turno de cada pessoa, e quem está sem turno na base entra sozinho ao
    escolher o turno no primeiro acesso.
  - Vale para todas as campanhas e reflete na hora no ranking.
  - Auditoria: `TRIPULACAO_RENOMEADA` e `TRIPULACAO_SETOR_DEFINIDO`.
  - Rotas `GET /tripulacoes/configuracao`, `PATCH /tripulacoes/{codigo}` e
    `PUT /tripulacoes/setores/{id}`, todas com `UsuarioGestao`. Migração
    `0009_tripulacoes_editaveis`.

### Cartão "Contas criadas" na Visão geral

Pedido do cliente: acompanhar quantos já se cadastraram antes de publicar —
com a campanha em rascunho, "Inscritos" fica em 0, porque a inscrição só
acontece na publicação. O cartão mostra a adesão ao sistema, a mesma em
qualquer campanha: contas de colaborador ativas (`PainelGestor.contas_criadas`)
e quem está na base do RH ativa sem nenhuma conta com a matrícula
(`sem_conta`). Gestão e contas desativadas ficam de fora. Ao tocar, abre a
lista "Com conta" (RE, setor, turno, data da conta e último acesso) ou "Ainda
sem conta" (RE, setor e turno da base), por
`GET /campanhas/{id}/relatorios/contas?situacao=COM_CONTA|SEM_CONTA`, só
gestão. Verificado: 3 testes (`tests/test_contas_criadas.py`) e, no navegador
(dev), 6 contas e 455 sem conta, iguais à contagem direta no banco.

### Ambiente de teste da campanha

Pedido do cliente: ensaiar a campanha antes de liberar, "como o Ambiente de
teste do sorteador", copiando o que já existe. Decisões dele: quem joga é a
própria gestão, e todas as estações abrem na hora.

- **Modelo:** `campanhas.eh_teste` e `campanhas.campanha_origem_id`
  (migração `0008_campanha_teste`, FK com `ON DELETE SET NULL`).
- **Quem participa** passa a depender da campanha
  (`permissoes.participa_da`): na real, só `COLABORADOR`; no teste, só
  `ADMIN`/`SGQ` ativos. Pontos, avaliação, medalhas, ranking, sincronização de
  inscrições e o encerramento de partidas usam essa regra. O cadastro e a
  reinscrição de colaboradores ignoram campanhas de teste;
  `campanha_do_participante` só devolve teste para a gestão e só real para
  colaborador. `exigir_participante` deixa a gestão passar apenas com um teste
  publicado.
- **Cópia** (`services/campanha_teste.criar`): configuração, estações,
  desafios (`liberar_em` = agora − 1 min, sem encerramento), perguntas não
  arquivadas com alternativas, regiões e conteúdo do jogo, e o catálogo de
  medalhas. Nasce publicada, de hoje a hoje + 30 dias, e inscreve a gestão
  ativa. Não copia nenhuma participação. Um teste por campanha; teste de teste
  é recusado.
- **Recomeçar** apaga a participação na ordem das FKs (lançamentos,
  históricos e homologação do ranking, elegibilidade, medalhas, notificações,
  rascunhos, sugestões, respostas, partidas, progresso, passaportes,
  inscrições), reabre as estações e reinscreve. **Excluir** faz o mesmo e
  apaga a campanha. As duas recusam campanha real (409). Imagens são
  compartilhadas com a real: só é removido arquivo que nenhuma questão usa.
- **Rotas:** `POST /campanhas/{id}/teste`, `POST /campanhas/{id}/teste/recomecar`
  e `DELETE /campanhas/{id}/teste`, só gestão, com registro no histórico
  (`CAMPANHA_TESTE_CRIADA`, `_RECOMECADA`, `_EXCLUIDA`). A lista de campanhas
  põe as reais primeiro, e o foco padrão do menu de gestão nunca é o teste.
- **Telas:** cartão "Ambiente de teste" na página da campanha (criar, ou abrir
  o existente; no teste: Jogar, Recomeçar, Excluir), selo **Teste** na página e
  na lista, atalho **Jogar o teste** no menu (também no celular) enquanto houver
  teste aberto, e faixa "Você está jogando a campanha de teste" nas telas da
  jornada. No teste, os botões de status e o Excluir comum ficam escondidos; o
  servidor recusa o que importa de qualquer forma.

**Verificado:** 10 testes novos (`tests/test_campanha_teste.py`): cópia e
inscrição só da gestão, a gestão joga e pontua no teste sem tocar a real,
gestão recusada sem teste e em pergunta da real, colaborador nunca vê nem é
inscrito no teste (nem por sincronização nem pelo primeiro acesso),
recomeçar, excluir, 409 em campanha real, 403 para colaborador, imagens
compartilhadas preservadas e ajuste de pontos entre gestores no teste. No
navegador (dev): criar pelo modal, jogar (jornada, passaporte, abrir uma
estação), recomeçar, excluir e o redirecionamento da gestão sem teste aberto.
**Não conferido no navegador:** o lado do colaborador (coberto pelos testes
da API).

### Etapa 11 — Modelo SDQ26

Pedido do cliente: seguir o pacote de migração SDQ26 (dossiê e estações
aprovadas) e fazer o primeiro acesso como o do sorteador. Onde o dossiê e o
escopo original divergem, valeu o dossiê.

**Operacional e verificado:**

- Regras do dossiê: desempate e sorteio registrado na homologação (3.32),
  Ideia que Vale obrigatória e com nota (3.33), revisão desligável por campanha e, na
  SDQ26, sem desconto por atraso
- Primeiro acesso pela base do RH, com os comandos de carga e limpeza (3.29)
- Identidade SDQ26: cores, logos, página inicial, passaporte e carimbos,
  também no PNG (3.35)
- Partida única por estação (3.30) e as quatro estações-jogo com a regra no
  servidor (3.31); Fazer e Avaliar como perguntas de múltipla escolha
- Conteúdo das seis estações carregado do pacote, por comando
- Brinde do dia: lista na tela e planilha (3.34)
- No navegador, a 375 px, com uma conta de teste criada pelo primeiro acesso
  da base do RH: página inicial, primeiro acesso de ponta a ponta,
  passaporte, os quatro jogos até o fim e a primeira pergunta do Fazer. A
  resposta do servidor ao começar o Caminhos da Decisão foi conferida: sem
  pontos nem efeitos das opções, e pistas sem texto até serem abertas
- Suíte completa: 533 testes passando, 19 pulados (a importação desligada),
  nenhuma falha; `ruff check` e build do front (`tsc -b` e `vite build`)
  limpos
- Depois, fontes e paleta do pacote em todo o front e nos jogos (3.35),
  conferidas no navegador a 375 px, e o PNG do passaporte com as fontes do
  pacote: 10 testes novos (`test_passaporte_imagem.py`), rodados à parte junto
  com o teste da rota do PNG
- Em 30/11/2026: Ideia que Vale obrigatória e com nota (3.33) e tela Base do
  RH (3.36), com testes novos (`test_base_rh_admin.py` e casos em
  `test_partidas_jogo.py`, `test_brinde_do_dia.py` e `test_sugestoes.py`).
  Suíte completa repetida depois das duas: nenhuma falha, 19 pulados; ruff e
  build do front limpos

**Não aberto no navegador** (coberto só pelos testes da API): Avaliar, a
Ideia que Vale enviada pela tela e as telas da gestão — Testar como
colaborador de um jogo, cartão do brinde do dia e sorteio na homologação.

### Banco de Questões e Construtor de Desafios

Pedido a partir de "o Banco de Questões aparece vazio". O construtor já existia
desde a Etapa 4; a tela vazia vinha de outro lugar (§6.10).

**Operacional e verificado**, com os 20 testes de aceitação do pedido rodados
no navegador e conferidos no banco:

- Criar as seis estações da jornada, ou uma avulsa, pela página da campanha
- Testar como colaborador: correção real, sem gravar nada (§3.26)
- Busca por título ou enunciado; filtros por tipo e status; datas na lista
- Excluir pergunta nunca respondida e sem histórico de versões
- Menu do gestor: Banco de Questões, Criar Pergunta, Editor de Desafios,
  Calendário de Desafios e Respostas Recebidas, sobre a campanha em foco (§3.25)
- Teste da estação inteira, em sequência, no Editor de Desafios
- Campanhas de mesmo nome distinguidas por situação, período e número
- 27 testes novos (436 no total)

**Defeito encontrado e corrigido:** o editor herdava os dados da pergunta
anterior (§6.11).

### Revisão das 10 etapas

Auditoria feita contra a íntegra do escopo, e não contra a memória dele.

**Corrigido** — dois defeitos, ambos confirmados executando antes da correção:

- Gestores e administradores podiam pontuar a si mesmos (§6.7)
- A participação seguia aberta depois do fim da campanha (§6.8)
- 16 testes novos (378 no total)

**Corrigido na documentação**: o conteúdo inicial da §12 era tratado como
trabalho do SGQ; o escopo o atribui à entrega (§7, item 30).

**Ausente ou incompleto** — listado em §7, itens 31 a 37, sem implementar.

### Etapa 10 — Finalização

**Operacional e verificado**

- A API recusa subir com `APP_ENV=production` e configuração insegura: chave de
  exemplo ou curta, cookie sem `Secure`, CORS vazio ou com curinga, SQLite
- Cabeçalhos de segurança em toda resposta da API, mais `Cache-Control:
  no-store` e `Strict-Transport-Security` em produção
- Content-Security-Policy no site, com a origem da API substituída no build
- PostgreSQL deixou de ser publicado no host pelo Compose
- 19 testes novos de endurecimento (362 no total)
- Varredura de responsividade: 23 rotas a 375 px, nenhuma com rolagem lateral
- Painel do participante deixou de anunciar "Etapa 3 de 10" e de listar áreas
  já entregues como indisponíveis
- Seletores de relatório e de escopo do ranking deixaram de se anunciar como
  abas ARIA: o padrão exige navegação por setas, que eles não têm. Agora são
  botões de alternância com `aria-pressed`, que é o que de fato são

**Não executado**: Docker e PostgreSQL. Ver §7, item 1.

### Etapa 9 — Painel, relatórios, exportações e elegibilidade

**Operacional e verificado**

- Painel do gestor com os indicadores do §18.1, agrupados por setor e turno
- Relatório de participação, com filtros de setor, turno e situação da jornada
- Relatório de respostas por pergunta, com alternativas marcadas e dificuldade
- Relatório de pontuação com a memória de cálculo de cada lançamento
- Relatório de sugestões com autor, avaliador, penalidade e pontos finais
- Exportação em Excel dos quatro relatórios e da lista de elegíveis
- Elegibilidade do §21: seis estações concluídas dentro do período, sem
  pontuação mínima, uma participação por matrícula
- Consulta da própria elegibilidade pelo participante, no Passaporte
- 21 testes novos (343 no total)

**Sem migração**: nenhum dos relatórios cria tabela; todos derivam do que já
existia no schema da Etapa 1.

### Etapa 8 — Gamificação, ranking e telão

**Operacional e verificado**

- Ranking derivado do ledger, com os quatro critérios de desempate do §15.1
- Colocação de competição: empate total divide a posição
- Rankings geral, por setor e por turno, ligáveis por campanha
- Pódio, minha colocação e distância para a posição acima
- Privacidade: sem matrícula, foto oculta respeitada, setor conforme a campanha
- Tempo real por SSE com reconexão automática
- Telão em tela cheia, com modo público opcional
- Seis conquistas concedidas automaticamente, sem somar pontos
- Centro de notificações no cabeçalho
- Homologação com checklist, congelamento e reabertura só pelo administrador
- Fotografia do ranking, que alimenta o indicador de evolução
- 32 testes novos (322 no total)

**Sem migração**: histórico de ranking, ranking homologado, conquistas e
notificações já existiam no schema da Etapa 1.

### Etapa 7 — Sugestões de melhoria

**Operacional e verificado**

- Envio com descrição e benefícios, concluindo a estação MELHORAR
- Só a primeira sugestão da campanha é pontuável
- Avaliação manual com nota, justificativa, situação, destaque e observação
  interna
- Regra de atraso aplicada sobre a nota do gestor (§9.4)
- Histórico de avaliações preservado; revisão exige motivo e gera ajuste
- Notificação ao colaborador na avaliação
- Filtros por situação, destaque, setor, turno e texto
- Separação entre justificativa (vai ao autor) e observação interna
- 26 testes novos (290 no total)

**Sem migração**: sugestões, avaliações e notificações já existiam no schema
da Etapa 1.

### Etapa 6 — Pontuação, avaliação e ajustes

**Operacional e verificado**

- Avaliação manual de respostas descritivas, com a redução do atraso do envio
- Reavaliação com motivo obrigatório, lançando ajuste com a diferença
- Ajuste administrativo avulso, com motivo e auditoria
- Extrato do participante separando confirmado, pendente e perdido por atraso
- Gestão de pontuação por participante, com extrato completo
- Correção de um erro de contabilidade no ledger (ver 6.4)
- 22 testes novos (264 no total)

**Sem migração**: o ledger e os campos de avaliação já existiam desde a
Etapa 1.

### Etapa 5 — Jornada e respostas

**Operacional e verificado**

- Correção automática dos sete tipos objetivos, com pontuação parcial
- Resposta descritiva registrada como pendente, sem nota automática
- Primeira resposta preservada; segunda tentativa recusada
- Atraso calculado no envio e pontuação regressiva aplicada uma única vez
- Lançamento no ledger na mesma transação da resposta
- Rascunho salvo sozinho e descartado após o envio
- Revisão de aprendizado, que não altera pontuação
- Progresso por estação, conclusão da jornada e selo no passaporte
- Feedback pós-envio com gabarito, explicações e, na imagem, os pontos
  encontrados e os perdidos
- Passaporte em PNG gerado no servidor
- 42 testes novos (242 no total)

**Sem migração**: o schema da Etapa 1 já previa respostas, rascunhos,
progresso, passaportes e lançamentos de pontos.

### Etapa 4 — Banco de Questões

**Operacional e verificado**

- Oito tipos de pergunta, com validação específica de cada um
- Publicação bloqueada por pendências e por gabarito marcado para revisão
- Versionamento automático em alteração estrutural de pergunta já respondida
- Duplicar, arquivar, reordenar e filtrar por estação e tipo
- Imagem do desafio com envio, troca e remoção; troca bloqueada quando já há
  respostas marcadas sobre ela
- Editor de pontos de atenção na imagem, por clique e por teclado
- Pré-visualização com o payload real do participante
- Separação de serialização gestor × participante (ver 3.16)
- 33 testes novos (200 no total)

**Sem migração**: o schema da Etapa 1 já previa questões, alternativas e
regiões interativas.

### Etapa 3 — Campanhas, estações e calendário

**Operacional e verificado**

- CRUD de campanhas com escopo por gestor: o SGQ só enxerga e só altera as suas
  *(depois substituído: a gestão administra todas — ver 3.27)*
- Vínculo de gestores, com proteção contra campanha sem nenhum responsável
- Checklist de prontidão para publicação, com a mesma regra usada pelo botão
- Publicação inscrevendo os ativos e criando passaportes; encerramento e
  retorno ao rascunho
- Estações e calendário diário, com liberação programada e liberação manual
- Estado de cada desafio calculado no servidor: bloqueado, liberado, encerrado,
  dias de atraso e percentual de pontos ainda disponível
- `GET /jornada/minha`: passaporte do participante, sem revelar nada de desafio
  bloqueado
- Comando `criar-campanha-2026` com as seis estações do escopo
- Telas: lista de campanhas, detalhe com checklist e calendário, Minha Jornada,
  índice da gestão para celular
- Correção de duas falhas de fuso horário (ver 6.1 e 6.2)
- 54 testes novos (167 no total)

**Sem migração**: o schema da Etapa 1 já previa campanhas, estações, desafios
diários, inscrições e passaportes.

### Etapa 2 — Colaboradores

**Operacional e verificado**

- Área **Meu Perfil**: dados, foto, privacidade e troca de senha
- Foto de perfil: envio de arquivo, captura pela câmera, recorte com zoom e
  arraste, ajuste pelo teclado, substituição e remoção
- Processamento no servidor: validação real do conteúdo, recorte 400 × 400,
  WebP, remoção de EXIF
- Entrega de imagens por URL assinada, com expiração
- Gestão de participantes: lista com busca e paginação, cadastro, geração de
  código, desativação e reativação *(depois substituída por Usuários e
  Permissões, só do Superadmin, e a importação foi desligada — ver 3.27)*
- Importação por planilha (`.xlsx` e `.csv`) com prévia classificada e
  confirmação; códigos exportáveis em CSV
- Modelo de planilha para download, com a matrícula formatada como texto
- Shell de navegação: menu lateral no desktop, barra inferior no celular
- Correção da rotação de refresh token sob chamadas concorrentes
- 40 testes novos (114 no total)

**Sem migração**: o schema da Etapa 1 já previa `foto_path` e
`ocultar_foto_ranking`.

### Etapa 1 — Fundação

**Operacional e verificado**

- 28 tabelas, migração Alembic inicial consistente com o ORM (`alembic check` limpo)
- Login, refresh com rotação, logout, troca de senha
- Primeiro acesso em três passos (código → conferência → senha)
- Recuperação assistida de acesso
- Bloqueio progressivo por tentativas de login
- CRUD de usuários com escopo por perfil
- Cadastro de setores e turnos
- Trilha de auditoria
- CLI: `criar-admin`, `seed-basico`, `listar-admins`
- Telas: inicial, login, primeiro acesso, recuperação, painel, 404
- Health check, Dockerfiles, Compose, migração automática na subida
- 74 testes automatizados

**Pronto mas ainda não integrado**

- `app/services/pontuacao.py` — regra regressiva completa e testada. Será
  consumida na Etapa 6.

**Ainda não entregue**

Tudo das Etapas 3 a 10: campanhas, calendário, construtor de questões, jornada,
passaporte, sugestões, ranking, telão, relatórios e homologação.

---

## 6. Falhas encontradas e corrigidas

Registradas porque a causa reaparece com facilidade em outras telas.

### 6.1 Data de calendário exibida um dia antes

`2026-11-03` é uma data **sem hora e sem fuso**. Passada por `new Date()`, virava
meia-noite UTC; convertida para São Paulo (UTC−3), voltava para 02/11.

`formatarData` agora reconhece o formato `AAAA-MM-DD` e apenas reordena o texto,
sem conversão. Datas com hora continuam convertidas normalmente.

### 6.2 Horário de liberação exibido três horas adiantado

O SQLite devolvia datetimes sem `tzinfo`, então o JSON saía sem offset e o
navegador lia o instante como horário local: 00:01 virava 03:01. Corrigido com
`DataHoraUTC` (ver 3.13), que fixa a serialização nos dois bancos, mais um teste
que exige o offset explícito na resposta da API.

### 6.3 Reuso de refresh token derrubando a sessão

Descrito em 3.12. Duas chamadas concorrentes do próprio cliente eram lidas como
roubo de token.

### 6.4 Reavaliações inflando o saldo de pontos

Ao reavaliar uma resposta, o cálculo da diferença olhava apenas o lançamento
original de origem QUESTAO, ignorando os ajustes já lançados sobre a mesma
resposta.

Com três avaliações seguidas — 30, depois 50, depois 70 — o ledger somava
**90** em vez de 70: cada revisão recomeçava do valor inicial. O erro é
silencioso e cresce a cada revisão, e teria inflado o ranking sem deixar
rastro visível.

Corrigido em `saldo_da_resposta`, que soma **todos** os lançamentos apontando
para a resposta antes de calcular o delta. O teste que o pegou cobre
exatamente a sequência de três avaliações.

### 6.5 Relatório de pontuação que não fechava com o ranking

A primeira versão do §20.3 montava as linhas a partir das **respostas** e das
sugestões avaliadas. Na verificação com dados reais, o gestor via 236,67 em
linhas contra um total de 230: faltavam os lançamentos de ajuste e de
conquista, que existem só no ledger.

Um relatório de pontuação que não fecha com o total é pior que nenhum — leva a
gestão a desconfiar do número certo. Corrigido percorrendo o **ledger**, que é
a fonte do ranking, e enriquecendo cada linha com a memória de cálculo da
resposta ou da sugestão que a originou. Assim a soma das linhas de um
participante é, por construção, o total dele. Há teste que lança um ajuste e
exige que a soma bata.

### 6.6 Cabeçalhos de segurança sumindo justamente no `index.html`

No Nginx, um bloco `location` que declara qualquer `add_header` **deixa de
herdar** todos os `add_header` do nível acima. A configuração tinha os
cabeçalhos no `server` e um `Cache-Control` próprio em `/assets/` e em
`= /index.html`.

O efeito: o documento HTML — a única resposta que realmente precisa de CSP e de
`X-Frame-Options` — seria servido **sem nenhum dos dois**. Testar a raiz do site
não mostraria nada, porque `/` casa com `location /`, que não tinha
`add_header`; só o acesso direto a `/index.html` revelaria.

Corrigido extraindo os cabeçalhos para `seguranca.conf` e incluindo o arquivo em
cada `location`. O `nginx -t` no build passa a validar a configuração final.

### 6.7 Gestores podiam pontuar a si mesmos

Encontrado na revisão das 10 etapas, a partir dos próprios dados de
desenvolvimento: a sugestão do gestor tinha sido avaliada — com 90 pontos e
destaque — pelo próprio gestor.

Gestores e administradores também disputam o ranking (§3.3), e nenhum dos
caminhos de pontuação manual conferia se quem lança é quem recebe. Um gestor
conseguia avaliar a própria sugestão, dar nota à própria resposta aberta,
aprovar a própria ideia e lançar ajuste para si mesmo — positivo ou negativo.
Isso fere diretamente a regra 22 do §26: privilégios administrativos não geram
pontos pessoais.

Corrigido com `garantir_que_nao_decide_sobre_si_mesmo`, chamado nos quatro
pontos de entrada da camada de serviço, de modo que qualquer chamador fica
coberto. A avaliação não trava: passa para outro gestor da campanha ou para um
administrador, que enxerga todas as campanhas. Os testes confirmaram a falha
antes da correção — os cinco caminhos respondiam 200.

Os lançamentos que já existem no banco de desenvolvimento foram feitos antes
da regra e não são desfeitos por ela.

*Depois:* com a gestão fora da jornada (3.27), o caso deixou de existir na
origem. A barreira continua como defesa, e respostas antigas de quem foi
promovido não podem mais ser avaliadas.

### 6.8 Participação depois do fim da campanha

`calendario.estado` recebia a campanha, mas nunca consultava `data_fim`. O
único encerramento era o do próprio desafio (`encerrar_em`), que o comando
`criar-campanha-2026` deixa vazio. Uma campanha esquecida como publicada
seguia aceitando respostas e sugestões indefinidamente: no teste, uma resposta
enviada um dia depois do fim foi aceita com 201 e pontuou 14,29%.

Responder atrasado vale dentro do período (§8.3), não depois dele (§19). O
corte entrou em `estado`, por onde passam respostas, sugestões e a própria
tela da jornada, então os três ficam coerentes. A comparação usa a data local:
às 23h59 do último dia em São Paulo, em UTC já é o dia seguinte, e comparar em
UTC encerraria a participação três horas antes. A consulta ao conteúdo
continua aberta depois do fim.

### 6.9 Quem chegava depois da publicação ficava sem passaporte

Encontrado ao implementar o cadastro próprio. A publicação inscreve quem está
ativo naquele momento, e era o único lugar que inscrevia alguém. Um
colaborador cadastrado, importado ou ativado depois da publicação nunca ganhava
inscrição nem passaporte, e a jornada dele "ainda não tinha começado".

No cadastro próprio isso seria fatal: "criar passaporte" não criaria passaporte
nenhum. Corrigido inscrevendo nas campanhas publicadas no momento em que a
senha é definida — pelo cadastro e também pela rota antiga de ativação.
Verificado no navegador: um colaborador criado com a campanha já em andamento
caiu direto no dia 2 da jornada.

### 6.10 Banco de Questões vazio, sem caminho para sair

Relatado como "o Banco de Questões aparece vazio". O banco de desenvolvimento
tinha **duas campanhas de mesmo nome**: a nº 1, publicada, com oito perguntas, e
a nº 2, em rascunho, criada pela tela — **sem nenhuma estação**.

Criar campanha pela tela não criava estações, e nenhuma tela criava: a rota
existia, mas só o comando de servidor `criar-campanha-2026` a usava. O estado
vazio da página da campanha dizia ao gestor para "usar o comando ou cadastrar
pela API". Sem estação, o editor só oferecia "Sem estação", e a pergunta criada
não entrava em jornada nenhuma.

Corrigido com **Criar as seis estações da jornada** e **Adicionar estação** na
página da campanha, e com avisos que levam até lá a partir do Banco, do Criar
Pergunta e do Editor de Desafios. As seis estações padrão saíram do comando
para o serviço (`ESTACOES_PADRAO`), e comando e tela usam a mesma definição.

### 6.11 A pergunta nova herdava os textos da anterior

Encontrado durante os testes de aceitação. Ao abrir uma pergunta nova a partir
do editor de outra, sem sair da tela, o React reaproveitava o formulário: os
campos só eram sobrescritos ao carregar uma pergunta **existente**. A nova
herdava o que estava na tela — e foi salva assim. Três perguntas de teste
saíram com o feedback "Isso: sempre a versão vigente.", que pertencia a outra.

O participante veria um feedback de outra pergunta, sem nenhum aviso.

Corrigido recriando o editor a cada pergunta (`key={questaoId}`): nenhum campo
sobrevive de uma pergunta para outra, inclusive campos que vierem a ser
acrescentados. A mensagem de sucesso, que antes se perderia na recriação, passa
pelo estado da navegação. Verificado repetindo a sequência exata que provocou o
erro.

### 6.12 Trocar a imagem de pergunta respondida era um beco sem saída

A troca era recusada com "troque a imagem em uma nova versão", mas nenhuma
tela criava versão só para a imagem: o gestor não conseguia pôr outra foto numa
pergunta que alguém já tinha respondido.

Agora a troca segue o versionamento (§19.1), com uma diferença em relação às
demais alterações: a versão nova nasce **incompleta**, porque as marcações
antigas pertencem a outra foto e são descartadas. Por isso
(`nova_versao_para_trocar_imagem`):

- a versão nova nasce em **rascunho**, sem pontos;
- a respondida **continua no ar** e só é arquivada quando a nova é publicada —
  `publicar` passou a arquivar as outras versões vivas da mesma pergunta.

Arquivar na hora, como nas outras edições, deixaria a estação sem a pergunta
até o gestor terminar de marcar: quem a percorresse nesse intervalo concluiria
com um conjunto diferente dos demais (§15, regra 1).

### 6.13 Trocar a imagem de uma cópia apagava a do original

Encontrado junto com o 6.12. `duplicar` e a criação de versão **compartilham o
arquivo** da imagem com a pergunta de origem. Trocar, remover a imagem ou
excluir a cópia apagava o arquivo — e o original, às vezes publicado e
respondido, ficava com a imagem quebrada. Os testes confirmaram os três casos
antes da correção.

Agora o arquivo só é apagado quando nenhuma outra pergunta ou alternativa o usa
(`imagem_em_uso`).

### 6.14 Imagem escolhida antes de salvar a pergunta

O editor exigia salvar a pergunta "Encontre os erros" antes de enviar a imagem,
porque o upload é `PUT /questoes/{id}/imagem` e uma pergunta nova ainda não tem
id. Agora o arquivo fica pendente no navegador (`URL.createObjectURL`), o
gestor marca os pontos sobre essa prévia, e o salvar faz duas chamadas: cria a
pergunta (com as regiões) e em seguida envia a imagem.

As regiões marcadas na prévia continuam corretas porque o processamento no
servidor só aplica `exif_transpose` e redução proporcional — não há recorte. A
prévia local usa a orientação EXIF que o navegador aplica, a mesma que o
servidor grava. Se a segunda chamada falhar, a pergunta já existe; o editor
navega até ela e avisa para reenviar a imagem. Não há rota única "criar com
imagem": seria um segundo caminho de criação para manter igual ao primeiro.

## 7. Limitações conhecidas

1. **Docker não foi executado.** Não há Docker nesta máquina. Os Dockerfiles, o
   Compose e o `entrypoint.sh` foram escritos mas **não** foram construídos nem
   rodados. Primeiro `docker compose up --build` deve ser acompanhado.
2. **PostgreSQL não foi exercitado.** A migração foi validada em SQLite. O
   mapeamento é portável por construção (JSONB, índice parcial e enums tratados
   explicitamente), mas o primeiro `alembic upgrade head` contra PostgreSQL
   ainda precisa ser observado.
3. **Recuperação de acesso sem fila de solicitações, e só pelo Superadmin.** O
   participante procura o Superadmin por fora do sistema — o gestor não
   administra contas. Uma fila de pedidos pode entrar mais adiante.
4. **Login sem rate limit por IP.** O bloqueio do login é por conta. Um ataque
   distribuído contra muitas matrículas não é contido pela aplicação — isso é
   trabalho do proxy reverso (Easypanel/Traefik). O primeiro acesso pela base
   do RH tem limite por IP (3.29).
5. **Front-end sem testes automatizados.** A verificação é `tsc` no build, a
   varredura de responsividade a 375 px e a conferência manual no navegador, a
   cada etapa. Não há teste de componente nem de ponta a ponta: uma regressão
   visual ou de interação depende de alguém abrir a tela.
6. **Câmera exige contexto seguro.** Funciona em `localhost` e em HTTPS. Em HTTP
   o navegador bloqueia, e a tela cai para o envio de arquivo. Em produção isso
   torna o TLS obrigatório na prática, não apenas recomendado.
7. *(Resolvida — ver 3.41.)* A importação de contas por planilha, que estava
   desligada, saiu do projeto.
8. **Nome, setor e turno de outra pessoa só pela API.** A tela Usuários e
   Permissões promove, rebaixa, bloqueia, desbloqueia e recupera acesso; corrigir
   dados cadastrais de alguém ainda é `PATCH /api/v1/usuarios/{id}`, exclusivo do
   Superadmin.
9. **Estações são criadas pela tela, mas não reordenadas nem excluídas.** As
   seis da jornada (ou uma avulsa) vêm da página da campanha; a ordem de uma
   estação avulsa é a próxima livre. Mudar a ordem ou apagar uma estação ainda
   não tem tela.
10. **Inscrição é por campanha inteira**, não por grupo. Publicar inscreve todos
    os participantes ativos. Recortes por setor ou turno exigiriam uma tela de
    seleção, que o escopo não pede.
11. **Sem notificação de mudança de calendário.** A alteração é auditada
    (§19.1), mas o aviso ao participante depende do centro de notificações, que
    chega na Etapa 8.
12. *(Resolvida — ver 3.31.)* O conteúdo das seis estações vem do pacote SDQ26
    aprovado pelo cliente, pelo comando `carregar-estacoes-sdq26`.
13. *(Resolvida — ver 6.14.)* A imagem de `ENCONTRE_ERROS` já pode ser
    escolhida e marcada antes do primeiro salvamento.
14. **Vídeo é apenas um endereço.** `video_url` é guardado e exibido, sem upload
    nem validação de provedor.
15. **Reordenação é por estação**, com botões de subir e descer. Não há arrastar
    e soltar — que exigiria um equivalente por teclado para continuar acessível.
16. **Reavaliar resposta descritiva não tem tela.** A regra está pronta e
    testada, mas a tela lista só as pendentes. Na avaliação de **sugestões**,
    por outro lado, revisar já é possível pela interface.
17. **Sem comparação lado a lado de sugestões.** O §13.3 sugere comparar
    sugestões entre si; a tela atual lista e filtra, mas não coloca duas lado a
    lado.
18. **Conquistas só pelo catálogo inicial.** As seis medalhas do escopo são
    criadas na publicação e avaliadas automaticamente, mas não há tela para o
    gestor criar ou editar medalhas (§18, menu 14). O critério `MANUAL` existe
    no modelo e nunca é concedido sozinho. Na campanha da SDQ26 só os seis
    carimbos ficam ativos.
19. **"Minhas Conquistas" não é uma tela separada.** As medalhas aparecem
    dentro de Minha Gamificação; o §27 as lista como telas distintas.
20. **Fotografia do ranking é manual.** O indicador de evolução compara com a
    última fotografia, que o gestor dispara pela API. Agendar isso exigiria um
    processo periódico, que o escopo não pede.
21. **Latência de ~2 segundos no tempo real**, por ser detecção via banco (3.22).
22. **Campanha publicada antes da Etapa 8 não tem catálogo de medalhas.** A
    criação acontece na publicação; campanhas já publicadas precisam de uma
    execução única do semeador.
23. *(Resolvida — ver 3.35.)* As fontes do PNG vêm no código
    (`backend/app/fontes/`), sem depender do ambiente. A `fonts-dejavu-core`
    do Dockerfile ficou só como reserva — e o contêiner continua sem ter sido
    rodado (item 1).
24. **Os relatórios não são paginados.** Participação, pontuação e sugestões
    carregam a campanha inteira numa requisição. Com as centenas de pessoas
    previstas isso é rápido; para milhares, os relatórios precisariam de
    paginação ou de geração assíncrona da planilha.
25. **Sem filtro de período dentro da campanha.** O §20 cita período entre os
    filtros; como cada campanha já tem início e fim próprios, o recorte
    disponível é por campanha, estação, setor, turno e situação.
26. **O relatório de respostas abertas mostra as 50 primeiras na tela.** A
    exportação traz todas; o limite existe só para a página não ficar
    impraticável em campanhas grandes.
27. **A dificuldade das questões usa faixas fixas** (≥80% fácil, ≥50% média,
    abaixo difícil). São faixas razoáveis, mas arbitrárias: o escopo não define
    o critério, e o SGQ deve revisá-lo (§32).
28. **A CSP exige `style-src 'unsafe-inline'`.** As barras de progresso e de
    gráfico definem a largura em atributo `style`, calculado a cada render.
    Remover isso exigiria classes utilitárias para cada largura possível ou um
    nonce por requisição, o que um site estático servido pelo Nginx não tem.
    `script-src` continua sem `unsafe-inline` nem `unsafe-eval`.
29. **A origem da API entra na CSP em tempo de build.** Trocar o endereço da API
    exige reconstruir a imagem do site, não só reiniciar o contêiner — a mesma
    restrição que o Vite já impõe ao `VITE_API_URL`.
30. *(Resolvida — ver 3.31.)* O conteúdo inicial agora é o do pacote SDQ26,
    aprovado pelo cliente: `criar-campanha-2026` cria a campanha e as
    estações, e `carregar-estacoes-sdq26` carrega perguntas e jogos. O conteúdo
    da §12 do escopo original foi substituído pelo do pacote.
31. **Seis das nove notificações do §22 nunca são emitidas.** O enum declara as
    nove, mas só medalha, sugestão avaliada e ranking homologado são criadas.
    Faltam pontuação recebida, jornada concluída e campanha encerrada (por
    evento) e desafio disponível, pendente e atrasado (por tempo, que exigiria
    gerar sob demanda ou um processo agendado). Pelo mesmo motivo, alterações de
    calendário são auditadas mas não comunicadas aos participantes (§19).
32. **Meu Perfil não mostra o desempenho.** O §5 pede campanha, pontuação,
    posição, estações, medalhas e histórico; a tela mostra dados cadastrais,
    foto e senha. Os dados existem — Minha Gamificação já os exibe.
33. **O painel inicial não tem o bloco de gamificação do §7** (pontos, posição,
    distância, medalhas) nem a lista de desafios de hoje, anteriores e futuros.
34. **A tela de jornada concluída está incompleta frente ao §17.1**: falta
    "Parabéns, [Nome]! Você concluiu sua Jornada da Qualidade." e os botões para
    conquistas e para o ranking.
35. **Setores e turnos ainda sem tela** (§3.1, §27). A administração de
    usuários e permissões e o histórico administrativo ganharam telas (3.27);
    cadastrar ou renomear setor e turno continua só pela API, para o
    Superadmin.
36. **Desafios extras (§8.1) não existem.**
37. **Sem teste automatizado** para navegação por teclado e persistência após
    reiniciar os serviços (§28, itens 34 e 35). A responsividade foi varrida à
    mão (23 rotas).
38. *(Resolvida — ver 3.29.)* Assumir um cadastro sem senha agora exige a data
    de nascimento e o início do CPF da pessoa, conferidos com a base do RH.
39. *(Resolvida — ver 3.29.)* Só quem está na base do RH cria cadastro, e o
    primeiro acesso tem limite por matrícula e por aparelho.
40. *(Resolvida — ver 3.29.)* A primeira tela dá a mesma resposta para
    matrícula fora da base, desativada ou com dados errados. A segunda tela,
    que muda conforme o caso, só aparece para quem acertou os dados.
41. **O teste usa a versão salva.** Alterações ainda não salvas no editor não
    entram no "Testar como colaborador"; a tela avisa isso.
42. **Reordenar perguntas só no Banco de Questões**, filtrando uma estação e sem
    outros filtros. O Editor de Desafios mostra a ordem e leva até lá.
43. **Avaliação manual da descritiva não é opcional.** O pedido lista
    "necessidade de avaliação manual" como configurável; aqui ela é sempre
    manual, porque o escopo veda nota automática para texto livre (§10.2).
44. **Desafios extras (§8.1) continuam sem implementação.** O conteúdo inicial
    foi resolvido (item 30).
45. **Ambiente de desenvolvimento com dois servidores na porta 5173.** Se outro
    projeto também usar a 5173, `localhost` pode abrir o outro. Acessar por
    `127.0.0.1` evita isso, mas a sessão não sobrevive a recarregar a página: a
    API está configurada como `localhost` e o cookie da sessão não viaja entre os
    dois nomes. O certo é não ter dois servidores na mesma porta.
46. **Permissões não são individuais** (3.27). Um gestor tem todas as
    permissões de gestão; não há como dar a alguém só "avaliar respostas".
47. **"Solicitar correção de resposta" não existe.** O documento de perfis cita
    aprovar, reprovar ou pedir correção "quando aplicável"; o modelo tem nota
    na descritiva e situação na sugestão, mas não um pedido para o participante
    refazer. Exigiria uma situação nova na resposta e o fluxo de reenvio.
48. **Estações continuam sem reordenação nem exclusão pela tela** (item 9), e o
    pedido de perfis lista "organizar estações" entre as funções do gestor.
49. **O cadastro não coleta e-mail**, então a administração de usuários não tem
    essa coluna.
50. **Arquivos fora de uso**: `paginas/gestao/Participantes.tsx` (substituída
    por `admin/UsuariosPermissoes.tsx`) e `paginas/gestao/ImportarColaboradores.tsx`
    não são mais roteados. Ficaram no projeto porque não há git para recuperar;
    podem ser apagados quando houver controle de versão.
51. **Os atalhos do Acompanhar Jornada abrem as telas gerais** (perguntas,
    teste, respostas) sem filtrar pela estação do cartão clicado.
52. **O tema aparece na página inicial, que é pública.** O logo "Qualidade:
    impulsionando o desempenho" está na página de entrada, sem login. A regra 5
    do dossiê (não revelar o tema antes da Revelação) só fica cumprida se o
    endereço for divulgado a partir do check-in. Esconder o logo até uma data
    exigiria uma configuração nova.
53. **Formato do arquivo do RH não confirmado.** O carregador aceita as colunas
    e variações listadas no README; uma exportação real do RH ainda não foi
    vista.
54. **Quem não está na base do RH não cria o cadastro** — terceiros,
    recém-admitidos, quem tem dado errado na base. A inclusão é por planilha
    complementar, pela tela Base do RH (3.36) ou pelo comando; não há cadastro
    manual de uma pessoa só.
55. **Sem e-mail.** O dossiê descreve a plataforma anterior mandando o
    passaporte e cada selo por e-mail. Aqui o cadastro não coleta e-mail (item
    49): passaporte e carimbos ficam em Meu Passaporte, com download em PNG.
56. **Versão completa de Avaliar e Melhorar não implementada** (3.31).
57. **Data da Semana a definir.** Os comandos estão prontos, mas a campanha
    real depende dessa data.
58. **Telas dos jogos sem teste automatizado**, como o resto do front-end (item
    5). Os quatro jogos foram jogados até o fim no navegador, a 375 px; os
    motores têm testes no servidor.
59. **Empate fora do pódio continua dividido**, sem sorteio: o dossiê só pede
    sorteio onde ele decide prêmio.
60. *(Resolvida — ver 3.35.)* O PNG do passaporte usa as fontes do pacote,
    guardadas em `backend/app/fontes/` com as licenças.
61. **Sem modo escuro.** As estações do pacote têm tema escuro (`light-dark()`);
    o sistema só tem o claro. Levar o escuro exigiria rever todas as telas.
62. **Ideia como última atividade não abre a mensagem final.** Com a ideia
    obrigatória (3.33), ela pode ser o que fecha a jornada. O envio da ideia
    não devolve `jornada_concluida`, então a tela não mostra a mensagem final
    de conclusão; a jornada fica concluída e o passaporte mostra os seis
    carimbos.
63. **Hora do brinde em Melhorar.** Quando a ideia veio antes do jogo, a
    partida não guarda a hora do jogo, e a lista mostra a hora da ideia como
    o momento em que a pessoa completou o dia. Quem concorre não muda.
