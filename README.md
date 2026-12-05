# Jornada da Qualidade — Mallory 2026

Plataforma de desafios diários, pontuação e ranking da **Semana da Qualidade Mallory 2026**.

**Tema:** Qualidade: impulsionando o desempenho
**Subtítulo:** Cada atitude faz a diferença nos nossos resultados. · **#SDQ26**

---

## Estado atual

| Etapa | Escopo | Situação |
|---|---|---|
| 1 | Fundação — estrutura, banco, migrações, autenticação, perfis e permissões | **Concluída** |
| 2 | Colaboradores — importação, perfil, foto e câmera | **Concluída** |
| 3 | Campanhas, estações e calendário diário | **Concluída** |
| 4 | Construtor de atividades e os 8 tipos de questão | **Concluída** |
| 5 | Jornada, passaporte e respostas | **Concluída** |
| 6 | Pontuação regressiva e histórico | **Concluída** |
| 7 | Sugestões de melhoria e avaliação manual | **Concluída** |
| 8 | Gamificação, ranking em tempo real e telão | **Concluída** |
| 9 | Painel do gestor, relatórios, exportações e elegibilidade | **Concluída** |
| 10 | Finalização — testes, segurança, responsividade, Docker e documentação | **Concluída** |
| 11 | Modelo SDQ26 — regras do dossiê, primeiro acesso pela base do RH, identidade visual, partida única, estações-jogo e brinde do dia | **Concluída** |

O modelo de dados e a regra de pontuação por atraso estão prontos desde a
Etapa 1, e as dez etapas usaram só a migração inicial. Depois vieram:

| Migração | O que acrescenta |
|---|---|
| `0002_permissoes_e_podio` | `campanhas.posicoes_podio`; desativa as inscrições que Superadmin e gestores tinham |
| `0003_bloqueio_de_desafio` | `desafios_diarios.bloqueado_manualmente_em`, para o botão **Bloquear** |
| `0004_regras_sdq26` | Critérios de desempate do dossiê no ranking homologado; `campanhas.permite_revisao` |
| `0005_base_rh` | `base_colaboradores` e `tentativas_identificacao`, para o primeiro acesso pela base do RH |
| `0006_partidas_e_jogos` | `partidas` (uma por estação), `questoes.conteudo_jogo` e os campos da Ideia que Vale |
| `0007_areas` | `areas` e `setores.area_id`: o agrupamento de setores (Administrativo, Fábrica…) para o ranking |

São 31 tabelas. Nenhuma migração apaga dado nem muda o significado do que já
estava gravado.

> **O que ainda não foi executado:** não há Docker nesta máquina, então os
> Dockerfiles, o Compose e o Nginx foram escritos e revisados, mas **nunca
> construídos nem rodados**, e o PostgreSQL nunca foi exercitado — toda a
> verificação correu em SQLite. O primeiro `docker compose up --build` deve ser
> acompanhado. ARQUITETURA.md §7 lista as demais limitações conhecidas.

---

## Tecnologias

**Back-end** — Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic 2, PostgreSQL 16
**Front-end** — React 18, Vite 6, TypeScript, Tailwind CSS 3, React Router, TanStack Query, Lucide
**Infra** — Docker, Docker Compose, Nginx, compatível com Easypanel

Datas são **armazenadas em UTC** e **exibidas e calculadas em America/Sao_Paulo**.
Toda a interface está em português brasileiro.

---

## Execução local com Docker (recomendado)

```bash
cp .env.example .env
```

Edite o `.env` e troque, no mínimo, `POSTGRES_PASSWORD`, `SECRET_KEY` e
`BASE_RH_CHAVE` (as duas chaves precisam ser diferentes). Gere cada chave com:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Suba os serviços:

```bash
docker compose up -d --build
```

As migrações rodam sozinhas na subida da API (ver `backend/entrypoint.sh`).
Crie o primeiro administrador:

```bash
docker compose exec api python -m app.cli criar-admin
```

Cadastre setores e turnos padrão:

```bash
docker compose exec api python -m app.cli seed-basico
```

Para montar a campanha, carregar o conteúdo das estações e a base do RH, siga
**Preparar a SDQ26**, em Comandos administrativos.

| Serviço | Endereço |
|---|---|
| Aplicação | http://localhost:5173 |
| API | http://localhost:8000 |
| Documentação da API | http://localhost:8000/api/docs |
| Health check | http://localhost:8000/api/health |

A documentação interativa fica **desabilitada** quando `APP_ENV=production`.

---

## Execução local sem Docker

### Back-end

```bash
cd backend && python -m venv .venv
```

```bash
cd backend && .venv/Scripts/pip install -e ".[dev]"
```

No Linux ou macOS, troque `.venv/Scripts` por `.venv/bin`.

Crie o `backend/.env` apontando para seu banco. Para desenvolvimento rápido,
SQLite funciona sem instalar nada:

```
APP_ENV=development
DATABASE_URL=sqlite+pysqlite:///./jornada_dev.sqlite3
SECRET_KEY=troque-por-uma-chave-aleatoria-de-64-hex
BASE_RH_CHAVE=troque-por-outra-chave-aleatoria-de-64-hex
CORS_ORIGINS=http://localhost:5173
STORAGE_DIR=./storage
```

Para PostgreSQL, use:
`DATABASE_URL=postgresql+psycopg://usuario:senha@localhost:5432/jornada_qualidade`

Aplique as migrações e crie o administrador:

```bash
cd backend && .venv/Scripts/python -m alembic upgrade head
```

```bash
cd backend && .venv/Scripts/python -m app.cli seed-basico
```

```bash
cd backend && .venv/Scripts/python -m app.cli criar-admin
```

Suba a API:

```bash
cd backend && .venv/Scripts/python -m uvicorn app.main:app --reload --port 8000
```

### Front-end

```bash
cd frontend && npm install
```

```bash
cd frontend && npm run dev
```

---

## Testes

```bash
cd backend && .venv/Scripts/python -m pytest
```

Os testes rodam em SQLite, em um schema recriado a cada caso — não precisam de
PostgreSQL nem de Docker. Cada processo do pytest usa um banco próprio na pasta
temporária do sistema, então duas execuções ao mesmo tempo não se atrapalham.
Cobrem a regra de pontuação regressiva, o cálculo de atraso por fuso,
autenticação, rotação de refresh token, bloqueio por tentativas, primeiro acesso
pela base do RH, recuperação assistida, permissões por perfil, proteção do
último Superadmin, processamento e controle de acesso das fotos, o sigilo do
gabarito, o ranking e seus desempates, os relatórios e o endurecimento da
aplicação.

Da migração SDQ26: os quatro motores de jogo, um a um (`test_jogos.py`); a
partida única e o caminho inteiro de uma partida, até o ledger e o carimbo
(`test_partidas.py`, `test_partidas_jogo.py`); a carga do conteúdo do pacote
(`test_conteudo_sdq26.py`); a base do RH, o primeiro acesso e os limites de
tentativa (`test_base_rh.py`, `test_cadastro.py`); a tela Base do RH do
Superadmin, com planilha Excel (`test_base_rh_admin.py`); e a lista do brinde do dia
(`test_brinde_do_dia.py`).

`tests/test_regras_de_acesso.py` traz os **20 testes obrigatórios** do documento
de perfis e permissões, um por item (`test_01_...` a `test_20_...`), todos pela
API. O `test_20` percorre uma matriz de rotas × perfis — anônimo, participante e
gestor — e falha listando cada rota que deixar passar quem não devia.

Dois merecem destaque, porque falham em silêncio se quebrarem:

- uma varredura que abre **todas as abas de todas as planilhas exportadas**
  procurando senha, hash, código de ativação ou token;
- a recusa de subir com `APP_ENV=production` e configuração insegura, caso a
  caso.

Verificação de estilo e tipos:

```bash
cd backend && .venv/Scripts/python -m ruff check .
```

```bash
cd frontend && npm run build
```

---

## Comandos administrativos

Todos exigem acesso ao servidor. Nenhuma credencial fica no código.

| Comando | O que faz |
|---|---|
| `python -m app.cli criar-admin` | Cria o primeiro administrador ou promove um cadastro existente. A senha é digitada no terminal. |
| `python -m app.cli seed-basico` | Cadastra setores e turnos padrão, sem duplicar o que já existe. |
| `python -m app.cli listar-admins` | Lista os administradores ativos. |
| `python -m app.cli criar-campanha-2026` | Cria a campanha SDQ26 em rascunho, de segunda a sexta, com as seis estações nos dias do Diário de Bordo e as regras do dossiê. Pede a data do primeiro dia e a matrícula do gestor responsável. |
| `python -m app.cli carregar-estacoes-sdq26 --campanha <id>` | Carrega o conteúdo das seis estações a partir do pacote aprovado. Só em campanha em rascunho, e só em estação ainda sem perguntas: nada já cadastrado é alterado. |
| `python -m app.cli carregar-base-rh <arquivo.csv>` | Carrega a base de colaboradores do RH para o primeiro acesso. Tudo ou nada: com qualquer linha errada, nada é gravado. |
| `python -m app.cli limpar-base-rh` | Apaga a base do RH no fim da campanha. Quem já criou a senha continua entrando. |

Nenhuma data fica fixa no código (§8.2): o período vem dos parâmetros e pode
ser alterado depois na tela da campanha.

### Preparar a SDQ26

1. Crie a campanha. O primeiro dia é a segunda-feira da Semana (a data abaixo
   é só exemplo):

   ```bash
   python -m app.cli criar-campanha-2026 --inicio 2026-05-11 --hora 08:00 --gestor 000001
   ```

   Ela nasce com cinco dias — estações de segunda a quinta, encerramento na
   sexta —, sem desconto por atraso, Ideia que Vale valendo até 100 pontos
   (ajustável na tela da campanha), revisão desligada e, como conquistas, só
   os seis carimbos do passaporte.

2. Carregue o conteúdo das estações, com o número de campanha que o comando
   anterior mostrou:

   ```bash
   python -m app.cli carregar-estacoes-sdq26 --campanha 1
   ```

3. Carregue a base do RH. O jeito mais simples é pela tela: entre como
   Superadmin, abra **Administração › Base do RH**, clique em **Importar
   planilha** (.xlsx ou .csv), **Conferir planilha** e, se o resumo estiver
   certo, **Confirmar importação**. A tela também lista quem está na base,
   quem já criou a senha, e permite tirar ou devolver alguém, liberar
   tentativas bloqueadas e corrigir matrícula, nome, setor, turno ou data/CPF
   de uma pessoa (o lápis; a matrícula muda também na conta, se já houver). Subir outra planilha atualiza quem já está e inclui os
   novos; não altera contas já criadas, que se corrigem em Usuários e
   Permissões › Editar dados. Formate a coluna de matrícula como texto no Excel.
   O "00" do crachá antigo sai sozinho: "000174" é gravado como "0174", e a
   pessoa entra digitando de um jeito ou de outro.

   Pelo servidor, confira o arquivo sem gravar e, se estiver tudo certo, grave:

   ```bash
   python -m app.cli carregar-base-rh base_rh.csv --simular
   ```

   ```bash
   python -m app.cli carregar-base-rh base_rh.csv
   ```

   Colunas: `matricula; nome; setor; turno; data_nascimento; cpf`. O turno
   pode ficar vazio (a pessoa escolhe o turno no cadastro de qualquer jeito), e os cabeçalhos `RE`, `Nome completo`, `Área/Setor` e
   `Data de nascimento` também são aceitos. Separador `;` ou `,`; UTF-8 ou
   Windows-1252. A data vale em `dd/mm/aaaa`, `aaaa-mm-dd`, `dd-mm-aaaa` ou
   `dd.mm.aaaa`; o CPF pode vir completo, com ou sem pontuação — só os 5
   primeiros dígitos entram na conferência. As mensagens de erro citam a linha
   e a matrícula, nunca a data nem o CPF.

   Setor ou turno que não existe no sistema recusa a carga;
   `--criar-faltantes` os cria. `--desativar-ausentes` trata o arquivo como
   carga completa: quem ficou fora dele deixa de poder criar o cadastro (quem
   já tem senha continua entrando). Sem essa opção, o arquivo é um complemento
   — serve para incluir quem faltou.

   **Apague o arquivo depois da carga**: ele tem data de nascimento e CPF.

4. Confira cada estação em **Testar como colaborador** e publique a campanha.

5. No fim da campanha, apague a base do RH — pela tela (**Apagar base**,
   digitando APAGAR) ou pelo comando:

   ```bash
   python -m app.cli limpar-base-rh
   ```

---

## Perfis e permissões

Quatro perfis na tela, três no banco: o valor gravado não mudou, mudou o
nome exibido, e o Avaliador de ideias é um participante com uma marcação.

| Perfil (valor no banco) | Pode | Não pode |
|---|---|---|
| **Superadmin** (`ADMIN`) | Tudo: administrar usuários e permissões (promover, rebaixar, bloquear, desbloquear, recuperar acesso e excluir conta que nunca participou — ARQUITETURA 3.37), importar e administrar a base do RH, histórico administrativo, setores e turnos, e tudo o que o gestor faz. | Participar da jornada. |
| **Gestor da Qualidade** (`SGQ`) | Administrar **todas** as campanhas: criar, editar, publicar, encerrar, arquivar e excluir; banco de questões; estações e calendário; liberação manual; avaliar respostas e sugestões; ajustes; indicadores, respostas, ranking e pódio. | Administrar contas (nem as de participantes), participar, pontuar, aparecer no ranking ou concorrer à premiação. |
| **Avaliador de ideias** (`COLABORADOR` com `avalia_ideias`) | Tudo o que o participante faz e, a partir do dia seguinte ao prazo das ideias, dar nota nas ideias dos colegas. | Avaliar a própria ideia, escolher as melhores, mudar status, ver a observação interna ou qualquer outra função de gestão. |
| **Participante** (`COLABORADOR`) | A própria jornada: responder, enviar sugestões, acumular pontos e medalhas, ranking, passaporte, perfil e senha. | Qualquer função administrativa. |

**Toda conta nasce como Participante**, pelo cadastro próprio. Não existe
cadastro administrativo de contas nem importação de contas por planilha — a
planilha da **Base do RH** só diz quem pode criar a própria conta. Só o Superadmin
muda o perfil de uma conta — e as permissões vêm do perfil: conceder ou
retirar permissões administrativas é promover ou rebaixar. A tela
**Usuários e Permissões** mostra, para cada conta, a lista de permissões que o
perfil dá, e antes de confirmar uma troca mostra o que a pessoa passa a poder e
deixa de poder. O cadastro não coleta e-mail, por isso a coluna não existe.

**Gestão não participa.** Superadmin e gestores não são inscritos nas
campanhas, e as rotas da jornada (`/jornada/...`) recusam esses perfis. O
ranking, os indicadores, a elegibilidade e a homologação contam só
participantes. Quem participou e depois foi promovido tem as inscrições
desativadas — nada é apagado: os pontos ficam no ledger, sem contar, e voltam
a contar se a pessoa for rebaixada para participante.

**Avaliador de ideias.** Na tela **Usuários e Permissões** há um quarto
perfil, **Avaliador de ideias**, entre Participante e Gestor. No banco ele é
participante com a marcação `avalia_ideias`: continua na jornada, no ranking e
na premiação, não tem nenhuma função de gestão e ganha só o item **Avaliar
ideias** no menu, para dar nota na Ideia que Vale. A tela abre no dia seguinte ao prazo das ideias. Ela não
avalia a própria ideia, não escolhe as melhores, não muda status e não vê a
observação interna. Tudo é conferido no servidor; ARQUITETURA, 3.44.

**Modo colaborador do Gestor da Qualidade.** O gestor (SGQ, não o
Superadmin) tem no topo o botão **Modo colaborador**: ele passa a ver as telas
de quem joga, com passaporte, estações e pontos na campanha publicada. Fica
fora do ranking, dos brindes, dos indicadores, dos relatórios e das filas de
avaliação, porque tudo isso conta só perfil participante. O modo vale por aba
(cabeçalho `X-Modo-Jornada: colaborador`, conferido no servidor) e não muda o
perfil gravado.

**A exceção é o ambiente de teste.** Na página da campanha, **Criar ambiente
de teste** gera a cópia `TESTE — <nome>`: configuração, estações, perguntas
(com jogos e gabaritos) e medalhas, com todas as estações abertas na hora e
sem data de fechamento. Nessa cópia a regra se inverte: só a gestão ativa
(Superadmin e Gestor da Qualidade) é inscrita e joga, pelo atalho **Jogar o
teste** do menu, e nenhum colaborador a vê nem é inscrito nela. **Recomeçar
teste** apaga o que foi jogado e reabre tudo; **Excluir teste** apaga a cópia.
A campanha real nunca é tocada, e as imagens das perguntas são compartilhadas
(excluir o teste não apaga arquivo que a real usa). Há um teste por campanha.
Detalhes em ARQUITETURA, seção "Ambiente de teste da campanha".

Regras verificadas no servidor:

- O **último Superadmin ativo** não pode ser rebaixado nem bloqueado.
- **Ninguém altera o próprio perfil nem bloqueia a própria conta**, nem o
  Superadmin.
- O perfil é lido do banco a cada requisição: uma promoção ou rebaixamento
  vale na hora, sem esperar o token expirar.
- Perfis de gestão não recebem pontos, ajustes nem medalhas; respostas e
  sugestões antigas de quem foi promovido não podem ser avaliadas.
- Toda alteração de perfil, bloqueio e desbloqueio fica no **Histórico
  Administrativo**, com responsável, conta afetada, antes e depois.

### Acesso dos colaboradores

"Iniciar minha jornada" segue o modelo do sistema de sorteios da Mallory e é
conferido com a **base de colaboradores do RH** (ver Preparar a SDQ26). São
duas telas, **sem código de ativação**:

1. **Confirme seus dados** — matrícula (RE), data de nascimento e os 5
   primeiros dígitos do CPF.
2. **Confira seus dados** — com os dados conferidos, a tela mostra nome e
   setor vindos da base, pede para a pessoa **escolher o turno** (1º, 2º, 3º
   Turno ou Comercial — sempre, mesmo que a planilha traga um), avisa que **a
   senha será os 5 primeiros dígitos do CPF** e tem só o botão **Confirmar**,
   como no sorteador. Ao confirmar, a pessoa
   já entra e recebe uma notificação sugerindo trocar a senha em Meu Perfil.

Quem decide a segunda tela é o servidor:

| Matrícula conferida | Segunda tela |
|---|---|
| Sem cadastro | Confirmar; a senha é o início do CPF. A conta nasce como **Participante**, com nome, setor e turno da base, e já é inscrita na campanha em andamento |
| Já tem senha | Informar a senha — é o login comum, com o bloqueio por tentativas |
| Participante sem senha (acesso recuperado) | Confirmar; a senha volta a ser o início do CPF e valem os dados do cadastro existente |
| Gestor ou Superadmin sem senha | Criar uma senha própria (8 caracteres, letra e número) **e informar o código** entregue pelo Superadmin |

Matrícula e nome são públicos — a matrícula está no crachá e o nome aparece no
ranking. Data de nascimento e início do CPF, não: por isso ninguém mais cria o
cadastro de um colega só por saber a matrícula dele. Contas de gestão sem senha
ainda exigem o código, porque podem avaliar, ajustar pontos e exportar dados
pessoais.

Cuidados, todos verificados no servidor:

- **LGPD.** A data de nascimento e o CPF **não são gravados** nem escritos em
  log. A carga guarda só um código de conferência (Argon2 sobre um HMAC com a
  `BASE_RH_CHAVE`, que fica só no `.env`): sem a chave, nem quem tiver o banco
  consegue testar combinações. `limpar-base-rh` apaga a base inteira.
- **Uma só mensagem de erro** para matrícula fora da base, desativada ou dados
  errados, e o mesmo tempo de resposta nos três casos.
- **Limite de tentativas.** Cinco erros numa matrícula bloqueiam aquela
  matrícula por 15 minutos; 30 erros a partir do mesmo aparelho (IP) em 15
  minutos bloqueiam o aparelho. Os números ficam no `.env`.
- **Ficha curta.** A segunda tela não recebe o CPF de volta: recebe uma ficha
  assinada, válida por 10 minutos. Mesmo com ela, o servidor consulta a base de
  novo e grava só o que está na base — nada que o navegador mande substitui
  isso.
- **Senha do participante = início do CPF**, decisão do cliente para seguir
  o sorteador (ARQUITETURA, 3.38). O navegador não escolhe essa senha: a
  segunda tela reenvia a data e o CPF, e o servidor os confere de novo com a
  base antes de gravar. O risco aceito: quem souber a matrícula e o início do
  CPF de um colega entra por ele; o limite de tentativas do login segura
  quem tenta adivinhar, e a troca em Meu Perfil fica à disposição.
- Quem não está na base não consegue criar o cadastro. A gestão inclui a
  pessoa com uma carga complementar do RH.

Retomar nunca sobrescreve os dados já registrados.

**Recuperação de acesso** é assistida e exclusiva do Superadmin: em Usuários e
Permissões → Ver → **Recuperar acesso**, a senha anterior é invalidada e as
sessões caem. O participante volta a "Iniciar minha jornada", confirma os
dados e a senha volta a ser o início do CPF. Nenhuma senha é revelada. Como o gestor não administra contas, quem
esquecer a senha depende do Superadmin.

### Importação de contas por planilha (removida)

A importação de contas foi retirada: contas só nascem pelo cadastro próprio, e
`/gestao/importar` leva para a área de gestão. As rotas
`/usuarios/importar/...` respondem 404 (um teste garante). O código, que
estava desligado, saiu do projeto junto com os testes dele (ARQUITETURA, 3.41).
Nenhum cadastro importado antes foi alterado. A planilha da **Base do RH** é
outra coisa: ela só diz quem pode criar a própria conta.

### Campanhas e calendário

Uma campanha nasce em **rascunho** e **sem estações**. Na página da campanha,
**Criar as seis estações da jornada** cria Perceber, Fazer, Decidir, Agir,
Avaliar e Melhorar nos dias do Diário de Bordo da SDQ26, contados a partir do
início, no horário escolhido:

| Dia | Estações |
|---|---|
| 1 (segunda) | Perceber · Olhar de Qualidade |
| 2 (terça) | Fazer · Jeito Certo de Fazer; Decidir · Caminhos da Decisão |
| 3 (quarta) | Agir · Contra o Relógio; Avaliar · Fato ou Achismo? |
| 4 (quinta) | Melhorar · Melhoria em Cadeia |
| 5 (sexta) | Encerramento: premiação, ideia vencedora e ranking final (o comando `criar-campanha-2026` já inclui a sexta no período) |

**Adicionar estação** cria uma avulsa. Tudo pode ser editado depois.

O gestor define estações, calendário e
perguntas, e só então publica. A publicação é bloqueada enquanto houver
pendências — a tela lista exatamente o que falta: estações sem data de
liberação, liberação fora do período, estação sem perguntas publicadas ou
gabarito ainda aguardando revisão do SGQ.

Ao publicar, todos os **participantes** ativos são inscritos e recebem seu
passaporte; Superadmin e gestores, não. Quem chega depois é inscrito sozinho,
no momento em que cria a senha; o botão **Inscrever novos** continua
disponível.

**Lista de campanhas**: cada uma mostra o status (Rascunho, Publicada,
Encerrada, Arquivada) e as ações **Detalhes**, **Editar** (abre direto no
formulário de dados) e **Excluir**.

**Exclusão** é definitiva e tem travas, verificadas no servidor:

- campanha **publicada** não é excluída — primeiro encerre ou devolva ao
  rascunho;
- campanha com **qualquer participação** (respostas, sugestões, pontos,
  medalhas, estações iniciadas, ranking homologado) não é excluída — o caminho
  é **Arquivar**, que tira de circulação sem apagar nada;
- a confirmação exige **digitar o nome exato** da campanha;
- a exclusão fica no histórico administrativo, com nome, status e período da
  campanha apagada.

**Arquivar** vale para campanha em rascunho ou encerrada.

Participação vale **dentro do período da campanha**: depois do último dia, nem
respostas nem sugestões são aceitas, mesmo que a campanha continue publicada.

Cada estação tem um dia e horário de liberação, no fuso de São Paulo. O gestor
pode antecipar uma liberação com **Liberar agora**; o sistema nunca atrasa uma
liberação já programada. Mudanças de calendário ficam registradas na auditoria.

**Bloquear** fecha qualquer estação liberada — os colaboradores deixam de ver e
de responder o desafio:

| Estação | Depois de bloquear |
|---|---|
| Liberada **antes da hora** (com "Liberar agora") | Volta a abrir sozinha no dia programado |
| Aberta pela **própria data** | Fica fechada ("Bloqueado pela gestão") até alguém usar **Liberar agora** ou programar uma nova data em "Libera em" |

Respostas, pontos e progresso já registrados não mudam. Salvar o calendário com
a mesma data mantém o bloqueio; uma data nova desfaz.

**Atraso** (§9): conta em dias de calendário a partir do **dia programado**, e
nunca antes dele. Antecipar uma estação dá acesso mais cedo, mas quem responde
antes do dia programado recebe 100%. Se uma estação bloqueada é reaberta depois
do dia programado, o atraso recomeça na reabertura — os dias em que ela ficou
fechada não penalizam ninguém. A data de referência gravada em cada resposta e
sugestão é essa, para a memória de cálculo fechar com os dias de atraso.

Na SDQ26 a campanha usa a política **sem redução** (`criar-campanha-2026` já a
define): nada depende do horário de participação, para não penalizar os
turnos. Os dias de atraso continuam registrados, mas não tiram pontos, e as
telas só falam em atraso quando houve redução.

Uma campanha encerrada vira histórico: continua consultável, mas não aceita
mais edição.

### Ranking, pódio e telão

O ranking é **sempre derivado** do ledger de pontos: nenhum total fica guardado
como campo mutável. Só entram pontos confirmados — sugestões e descritivas
aguardando avaliação não somam (§14.6).

**Desempate**, na ordem do dossiê SDQ26, aprovada pela Qualidade:

1. maior pontuação total;
2. mais estações concluídas;
3. mais estações com a nota máxima (o "100" do dossiê);
4. menos itens afetados no Contra o Relógio, com decimais — quem não terminou
   o jogo fica atrás de quem terminou.

Não existe critério de tempo nem de ordem de participação: "quem concluiu
primeiro" penalizaria os turnos da fábrica. Persistindo o empate, os
participantes dividem a mesma colocação; no pódio, quem decide é o **sorteio
do encerramento**, registrado na homologação. Para contar estações concluídas,
como no dossiê, **estação concluída = partida iniciada**: quem começou a
estação e fechou a página antes do fim conta a estação.

Há ranking **geral, por setor e por turno**, cada um ligável por campanha. O
participante enxerga a própria posição mesmo estando fora da página exibida, e
quantos pontos faltam para a posição logo acima. O participante vê **Geral**,
**Meu setor** e **Minha área**. A gestão consulta qualquer campanha, sem
aparecer no ranking, em quatro visões: **Geral**, **Por setor** e **Por área**
(escolhendo qualquer setor ou área, sempre com o setor de cada pessoa) e
**Comparar áreas** — as áreas ordenadas pela participação (quantos iniciaram
dividido pelos colaboradores, contando a Base do RH e quem tem cadastro), cada
uma com os seus setores comparados. Empate: vale a conclusão. "Ver pessoas"
abre o ranking da área ou do setor. O turno saiu do ranking.

A **área** agrupa setores (Administrativo, Fábrica, Logística…). A planilha do
RH traz só o setor; o Superadmin cria as áreas e liga cada setor em
**Administração › Áreas e Setores**. Setor sem área fica fora do ranking por
área e aparece em "Sem área" na comparação (ARQUITETURA, 3.39 e 3.40).

**Pódio configurável**: em Dados da campanha, **Posições do pódio** (1 a 50,
padrão 3). O ranking e o telão destacam essas colocações: as três primeiras
nos degraus, as demais (e empates) logo abaixo.

**Tempo real** por Server-Sent Events: o servidor acompanha uma assinatura
barata do ledger e avisa quando ela muda, em cerca de dois segundos. O cliente
reconecta sozinho com espera crescente.

**Telão** (`/telao/<id da campanha>`) é uma tela cheia sem menu, sem matrícula
e sem dado administrativo, que se atualiza pelo mesmo fluxo. Por padrão exige
sessão de quem participa ou administra a campanha; o SGQ pode habilitar o modo
público nas configurações.

**Conquistas**: o catálogo nasce com a campanha e é concedido
automaticamente. Na SDQ26 são só os **seis carimbos do passaporte**, um por
estação concluída (perguntas respondidas até o fim, ou jogo terminado);
`criar-campanha-2026` desativa as outras medalhas do catálogo, que ficam no
banco sem ser concedidas. Carimbo e medalha são reconhecimento visual e **não
somam pontos**, salvo configuração explícita de pontos extras.

**Notificações** ficam no banco e são lidas pelo sino no cabeçalho — nenhum
serviço externo de mensagens é necessário.

### Homologação do ranking

Enquanto não houver homologação, a tela diz que a classificação é provisória.
Homologar exige que não reste nenhuma avaliação pendente e que a campanha
esteja encerrada; ao homologar, a classificação é congelada e a pontuação
deixa de aceitar alterações.

**Empate no pódio** (só entre quem tem pontos): a tela mostra os empatados, a
gestão faz o sorteio do encerramento fora do sistema e informa a ordem que
saiu. Sem esse resultado a homologação é recusada; com ele, a ordem fica
gravada no ranking homologado, marcada como decidida por sorteio, e na
auditoria. Um sorteio feito sobre um ranking que mudou depois é recusado.

Ao homologar, as partidas de jogo deixadas em aberto são encerradas com o
último progresso salvo (dossiê, seção 4). No Contra o Relógio, partida sem fim
vale 0 — senão, fechar a página pararia o relógio.

Reabrir um ranking homologado é procedimento administrativo, **exclusivo do
administrador** e registrado na auditoria.

### Painel do gestor

A **Visão geral** (`/gestao/painel`) reúne os indicadores da campanha
(§18.1): inscritos, quem iniciou, quem concluiu e o percentual de conclusão;
ativos hoje; desafios liberados e futuros; respostas recebidas; respostas e
ideias a avaliar — os dois cartões levam direto para onde se avalia; pontos
distribuídos; a participação por área e por setor, em barras; o andamento de
**cada estação** (agendada, liberada ou encerrada, quantos responderam e
concluíram); e o brinde do dia.

Todos os números vêm do banco. Quando ainda não há base para calcular, o painel
mostra zero e diz que não há dados — **nunca um valor de exemplo**.

Os três cartões principais são clicáveis e abrem a lista de pessoas:

| Cartão | Quem conta |
|---|---|
| **Inscritos** | Participantes com inscrição ativa na campanha |
| **Iniciaram** | Participantes que **começaram uma estação** (a partida única) ou enviaram uma resposta ou sugestão. Só abrir a página da estação, sem começar, não conta |
| **Concluíram** | Participantes que finalizaram todas as etapas obrigatórias |

Superadmin e gestores não entram em nenhum número — nem respostas ou pontos
antigos de quem foi promovido.

**Brinde do dia.** O cartão do painel lista, para o dia escolhido, quem
iniciou **todas** as estações programadas para aquele dia — no dossiê,
"estação concluída = partida iniciada", mesmo que a pessoa tenha fechado a
página antes do fim. Vale o que existir na hora em que a lista é gerada: gere
na hora do sorteio, para o turno da noite também entrar. O dia é o programado
da estação, não o de uma liberação antecipada. A lista exporta em Excel (nome,
matrícula, setor, turno e a hora em que a pessoa passou a concorrer), para o
sorteio no sistema de sorteios da Mallory. Lista e planilha são só da gestão.

### Respostas e Ideias (gestão)

**Respostas** mostra o que foi respondido em quatro abas:

| Aba | O que mostra |
|---|---|
| **Por pessoa** | Lista de participantes (busca, situação e área). Ao abrir uma pessoa, a jornada inteira: cada estação com o que ela respondeu, o resultado de cada jogo e a Ideia que Vale |
| **Por pergunta** | Cada pergunta com o total de respostas e o acerto (nos jogos e nas abertas, a média de pontos). Ao abrir, a distribuição das alternativas e **quem respondeu o quê** |
| **A avaliar** | As respostas abertas que esperam nota, com a nota ali mesmo |
| **Todas as respostas** | A lista completa, com filtros de participante, estação e situação |

O resultado de um jogo aparece em uma linha — por exemplo "Achou 4 de 7 erros
· 8 cliques", "Final: Decisão de Qualidade · 5 decisões", "3 porquês de
primeira · melhoria que resolve a causa". Jogo não tem certo ou errado: a
etiqueta é "Jogo", com os pontos. Em campanha sem desconto por atraso, os dias
de atraso não aparecem.

**Ideias** é a tela da Ideia que Vale: abas A avaliar, Avaliadas, Escolhidas e
Todas (com contagem), busca por nome, matrícula, onde ou texto, filtro por área
e ordem por data ou por nota. Cada ideia abre um painel com onde, problema,
sugestão e ganhos, a nota (até o teto da campanha), um comentário para quem
enviou e uma observação interna. **Escolher como melhor** é um botão, com
destaque amarelo; com teto de pontos, a ideia precisa ter nota antes. Até três
ideias podem ser comparadas lado a lado.

A gestão não tem jornada própria: **Minha Jornada** leva para a Visão geral.
Para ver uma pergunta como o colaborador vê, há o **Testar como colaborador**,
que não grava nada.

### Navegação no celular

Abaixo de 768 px, o menu vira uma **barra flutuante em vidro**, no estilo
Liquid Glass do iOS (`.barra-vidro` em `src/index.css`):

- fundo translúcido com desfoque (`backdrop-filter: blur(20px)`), cantos de
  28 px, contorno claro e sombra suave;
- 12 px das laterais e do fundo, fixa durante a rolagem, e acima do indicador
  de início do iPhone (`env(safe-area-inset-bottom)`, com
  `viewport-fit=cover` no `index.html`);
- item ativo com fundo azul-claro translúcido;
- itens de 56 px de altura, acima do mínimo de toque.

Navegador sem suporte a desfoque, ou sistema com "reduzir transparência"
ligado, recebe a mesma barra com fundo quase opaco, para o texto seguir
legível. A partir de 768 px (tablet deitado e computador) continua o menu
lateral.

### Identidade visual

Fontes e cores seguem o pacote SDQ26: Inter no texto, Space Grotesk nos
títulos e números, Space Mono e Caveat no passaporte; marinho `#192744`,
amarelo `#FCCB30` nos botões de ação e barras, laranja `#FE8F33` nos
destaques, certo em `#1E7A4A` e errado em `#B42318`, sobre o fundo `#EEF1F6`
das estações. Os tons ficam em `frontend/tailwind.config.js`; a tabela
completa e as decisões estão em ARQUITETURA.md §3.35. O PNG do passaporte usa
as mesmas fontes, com os arquivos em `backend/app/fontes/`.

> Mudou o `tailwind.config.js`? Reinicie o `npm run dev`: o servidor de
> desenvolvimento não relê a paleta sozinho.

### Relatórios e exportações

`/gestao/campanhas/:id/relatorios` concentra os quatro relatórios do §20, com
filtros por setor, turno, situação da jornada, estação e situação da sugestão:

| Relatório | O que traz |
|---|---|
| **Participação** (§20.1) | Nome, matrícula, setor, turno, início, estações concluídas, conclusão, situação e pontos |
| **Respostas** (§20.2) | Por pergunta: respostas recebidas, alternativas marcadas, percentual de acerto e dificuldade |
| **Pontuação** (§20.3) | Memória de cálculo de cada lançamento: original, dias de atraso, fator, final, total e posição |
| **Sugestões** (§20.4) | Autor, descrição, benefícios, situação, avaliador, nota, penalidade e pontos finais |

Dois cuidados valem a leitura:

- **Percentuais só sobre respostas válidas.** Cada percentual vem acompanhado
  da quantidade considerada; sem base, o relatório mostra "—" e "Sem base para
  classificar" em vez de um número inventado.
- **Respostas abertas não são classificadas.** Texto livre nunca recebe certo
  ou errado automático: aparece como texto, para leitura e avaliação manual.

O relatório de pontuação parte do **ledger**, não das respostas: assim a soma
das linhas de cada participante fecha exatamente com o total do ranking,
incluindo ajustes manuais e conquistas.

Cada relatório exporta em Excel pelo botão **Exportar em Excel**, respeitando
os filtros aplicados. Nenhuma planilha carrega senha, hash, código de ativação
ou token (§20.5) — há teste que varre todas as abas geradas procurando esses
termos.

### Elegibilidade para premiação

É elegível quem **concluiu as seis estações dentro do período da campanha**.
Não há pontuação mínima e a elegibilidade não depende da posição no ranking;
a restrição de um passaporte por campanha garante uma participação elegível por
matrícula (§21).

A aba **Premiação** lista elegíveis e não elegíveis com o motivo, permite
filtrar só os elegíveis e exporta a lista. O participante consulta a própria
situação no Passaporte, quando a premiação está habilitada na campanha.

Na SDQ26 a premiação segue o dossiê: **brindes do dia** (cartão no Painel do
gestor), **ranking da semana** (homologação, com sorteio em caso de empate no
pódio) e **melhor ideia** (Ideia que Vale). A aba Premiação continua
disponível, mas o dossiê não prevê prêmio por concluir as seis estações.

### Ideia que Vale (sugestões de melhoria)

Na SDQ26 a estação **Melhorar** tem duas partes: o jogo **Por quê, por
quê?** (até 100 pontos), que conclui a estação, e a **Ideia que Vale**, que é
**opcional** (decisão da Qualidade de 04/12/2026; ARQUITETURA, 3.42).

Uma equipe avalia cada ideia enviada e dá a nota, que **soma no ranking** até
o teto da campanha (só a primeira ideia de cada pessoa). Na campanha criada
por `criar-campanha-2026` o teto começa em 100 pontos e a gestão muda na tela
da campanha.

As ideias têm prazo próprio, "Ideias aceitas até" na tela da campanha: na
SDQ26, até 10/12 às 23h59, porque no dia 11 a equipe avalia. Depois disso o
envio fecha; o jogo da estação continua valendo.

O formulário pede onde (processo, produto, setor ou outro), qual é o problema
ou a oportunidade e qual é a sugestão (pelo menos 10 caracteres). Os seis
ganhos — qualidade, segurança, menos tempo, menos custo, organização e
satisfação do cliente — são opcionais, como no jogo original.

O colaborador pode enviar mais de uma ideia, mas **só a primeira da campanha
é pontuável** — sem esse limite a pontuação por sugestões seria ilimitada.
Ideia aguardando avaliação trava a homologação do ranking.

Na avaliação, quem decide o valor da ideia é o gestor da qualidade, ou um
participante marcado como **avaliador de ideias** (só a nota, a partir do dia
seguinte ao prazo, nunca na própria ideia; ver "Perfis e permissões"). O sistema
não atribui nota automática nem classifica sugestões por inteligência
artificial. A tela mostra os critérios orientativos do escopo, os dias de
atraso já registrados e a prévia de quanto será creditado.

Várias sugestões podem ser marcadas como **ideia em destaque**. Pontos, quando
a campanha os prevê, só entram no ranking depois da confirmação da avaliação
(§13.4).

Cada avaliação vira uma linha nova no histórico: revisar exige motivo, a
avaliação anterior continua gravada e a diferença entra como ajuste (§13.5).

> A **justificativa** é devolutiva ao autor e aparece para ele. A **observação
> interna** fica restrita à gestão.

### Pontuação e avaliação manual

O ranking lê um **ledger append-only**: nenhum lançamento é alterado ou
apagado. Correções entram como lançamento de ajuste, com o motivo registrado na
auditoria.

O colaborador vê em **Meus pontos** o que já está confirmado, o que ainda
aguarda avaliação (sem somar ao total) e quanto a regra de atraso tirou de cada
resposta.

O gestor tem duas telas no menu:

- **Respostas › A avaliar** — as descritivas pendentes, com o texto completo e,
  quando a campanha tem desconto por atraso, a prévia de quanto o participante
  vai receber depois da redução. Reavaliar exige motivo e gera um ajuste com a
  diferença.
- **Pontuação** — pontos por participante, extrato de cada um e ajuste
  administrativo com motivo obrigatório.

> A redução por atraso usa a data do **envio**, não a da avaliação. Avaliar
> semanas depois não penaliza o participante de novo.

### Fazendo a jornada

O colaborador abre a estação liberada, toca em **Começar**, responde e recebe
o resultado na hora.

- **Uma partida por estação** (dossiê, regra 6). Começar abre a partida única
  daquela pessoa naquela estação — garantida por restrição única no banco, não
  só pela tela — e já conta para o brinde do dia. Atualizar ou reabrir a
  página volta para a mesma partida, do ponto em que parou; não existe jogar
  de novo.
- A **primeira resposta é a que vale** — a segunda tentativa é recusada.
- A **revisão de aprendizado** (refazer só para aprender, sem mudar a
  pontuação) pode ser desligada por campanha. Na SDQ26 ela vem desligada, para
  valer a partida única.
- Respostas em andamento são **salvas sozinhas** como rascunho, para retomar
  depois de sair.
- Respondendo atrasado, a tela mostra antes do envio quantos por cento dos
  pontos ainda valem — quando a campanha reduz pontos por atraso.
- Errar **não impede** concluir a estação nem a jornada.
- Respostas descritivas ficam **pendentes de avaliação** do gestor e não lançam
  pontos até lá.

**Pontuação parcial:** resposta única é tudo ou nada. Múltipla seleção,
ordenação, associação e identificação de erros pagam proporcionalmente ao que
foi acertado — quem encontra 2 de 3 erros recebe dois terços. O gestor pode
desligar isso por pergunta.

**Estações-jogo.** Perceber, Decidir, Agir e a parte 1 de Melhorar são os
jogos aprovados no pacote SDQ26, refeitos com a regra no servidor: o navegador
manda só a jogada ("cliquei aqui", "escolhi a opção 2") e o servidor decide se
acertou, quanto vale e o que mostrar. A resposta de cada passo só aparece
depois da jogada. Fazer e Avaliar são perguntas de múltipla escolha comuns,
corrigidas no servidor. Avaliar e Melhorar têm, no pacote, uma versão simples
e uma completa; o sistema usa a simples, para todos.

| Estação | Jogo | Pontos (0 a 100) |
|---|---|---|
| Perceber | Olhar de Qualidade: cena da Fábrica ou do Escritório, 7 erros, 8 cliques | achados ÷ 7 × 100 |
| Fazer | Jeito Certo de Fazer: 10 situações em ordem fixa, 4 alternativas sorteadas, uma resposta por situação | fácil 5, médio 10, difícil 20 por acerto |
| Decidir | Caminhos da Decisão: duas decisões em árvore; pistas custam Prazo, não pontos | soma das opções escolhidas |
| Agir | Contra o Relógio: 16 cartas, a ordem certa de agir e o contador de itens afetados | 100 − itens afetados |
| Melhorar | Por quê, por quê?: três níveis de causa e a escolha da melhoria | 20 por nível acertado de primeira + 0, 15 ou 40 |

Quem fecha a página no meio de um jogo fica com o último progresso, gravado na
homologação. No Contra o Relógio o relógio é o do servidor, e a partida sem fim
vale 0.

**Passaporte:** no visual da SDQ26 — capa, página de identificação no estilo
de passaporte e os seis carimbos, um por estação concluída, com os pontos de
cada uma. Pode ser baixado em PNG, gerado no servidor com as fontes do pacote
(`backend/app/fontes/`, licença OFL), assinatura em Caveat incluída.

### Banco de Questões

Oito tipos de pergunta, todos criados pela tela, sem programação:

| Tipo | Correção |
|---|---|
| Múltipla escolha | Automática |
| Múltipla seleção (checkbox) | Automática, com pontuação parcial |
| Verdadeiro ou falso | Automática |
| Decisão situacional | Automática na alternativa; justificativa analisada à parte |
| Ordenar etapas | Automática |
| Associação entre colunas | Automática |
| Encontre os erros na imagem | Automática |
| Resposta descritiva | **Manual**, pelo gestor |

As quatro **estações-jogo** da SDQ26 não são criadas pelo editor: o conteúdo,
com o gabarito, vem do pacote aprovado pelo comando `carregar-estacoes-sdq26` e
fica em `questoes.conteudo_jogo`, que nunca é enviado ao participante. No
Banco de Questões elas aparecem como "Jogo · …", e o **Testar como
colaborador** delas joga a partida inteira, com a correção real, sem gravar
nada.

Cada pergunta nasce em rascunho e só publica quando passa na validação do seu
tipo — alternativa correta marcada, posições em sequência, par para cada item,
soma dos pesos igual à pontuação, imagem e pontos marcados. A tela lista o que
falta.

**Gabarito marcado para revisão:** quando o critério técnico ainda depende de
validação da Qualidade, o gestor marca a pergunta e ela fica retida até a
confirmação (§32).

**Versionamento:** editar enunciado, gabarito ou pontuação de uma pergunta que
já tem respostas cria uma **nova versão**. A anterior é arquivada e continua
sendo a referência de quem já respondeu. Ajustes de feedback e explicação não
criam versão.

**Encontre os erros:** o gestor envia a imagem e clica para marcar cada ponto de
atenção, com descrição, explicação e pontuação. As coordenadas são
proporcionais, então o mesmo gabarito vale em qualquer resolução. Os pontos
também podem ser posicionados pelo teclado.

Numa pergunta nova, a imagem pode ser escolhida **antes do primeiro salvamento**:
o editor mostra uma prévia local, o gestor já marca os pontos sobre ela, e o
arquivo sobe ao servidor logo depois que a pergunta é criada. Isso é seguro
porque o servidor só corrige a orientação (EXIF) e reduz proporcionalmente,
sem recortar — as coordenadas marcadas na prévia continuam valendo. Se o envio
da imagem falhar, a pergunta fica salva e o editor avisa para reenviá-la.

**Trocar a imagem** funciona sempre. Sem respostas, a troca é na própria
pergunta. Com respostas, os cliques já enviados são coordenadas sobre a imagem
antiga, então a troca cria uma **versão nova em rascunho, sem pontos marcados**:
o gestor marca os erros da foto nova, testa e publica. A versão respondida
continua no ar até essa publicação — ninguém percorre a estação sem a pergunta
— e só então é arquivada, com a imagem, os pontos e as respostas intactos.

**Pré-visualização:** mostra a pergunta exatamente como o colaborador a verá,
usando o mesmo payload que vai para o navegador dele — que nunca contém
gabarito.

**Testar como colaborador:** no editor (ou em **Visualizar**, na lista), o
gestor responde a pergunta com os mesmos controles do participante — marca
alternativas, ordena etapas, clica nas regiões da imagem — e recebe a correção
real, com feedback e pontos. **Nada é gravado**: nenhuma resposta, nenhum
ponto, nenhuma alteração no ranking. Funciona também em rascunho, que é quando
mais importa. O teste usa a versão salva da pergunta.

**Excluir** só aparece para pergunta que nunca foi respondida e não tem
histórico de versões. As demais se arquivam: apagá-las levaria junto o que os
participantes responderam.

#### Menu do gestor

| Item | O que faz |
|---|---|
| **Visão geral** | Indicadores, o que falta avaliar, participação por área e setor, cada estação e o brinde do dia |
| **Respostas** | Por pessoa, por pergunta, as que esperam nota e a lista completa |
| **Ideias** | Ideia que Vale: ler, dar a nota, escolher as melhores e comparar |
| **Pontuação** | Pontos por pessoa, extrato e ajuste manual |
| **Campanhas** | Criar, configurar, publicar, encerrar e homologar o ranking |
| **Perguntas** | O banco de questões: busca por título ou enunciado; filtros por estação, tipo e status; visualizar, editar, publicar, duplicar, arquivar e excluir; botão **Nova pergunta** |
| **Estações** | Aba **Perguntas e teste** (cada estação com as perguntas em ordem e **Testar a estação**, sem gravar) e aba **Calendário** (liberação, encerramento e pontuação) |
| **Relatórios** | Participação, respostas, pontuação, ideias e premiação, com planilha |

Todas trabalham sobre a **campanha em foco**, escolhida num seletor no topo.
Os endereços antigos (dentro da campanha, Editor de Desafios, Calendário)
levam para a tela nova com a mesma campanha. No celular, a barra de baixo da
gestão tem Início, Respostas, Ideias e Gestão (a lista completa). O seletor mostra nome, situação, período e número de cada campanha —
duas campanhas de mesmo nome deixam de ser confundidas.

### Foto de perfil

O colaborador pode enviar um arquivo ou **tirar a foto com a câmera**, recortar
e ajustar o enquadramento antes de salvar. A foto é opcional — sem ela, as
iniciais são exibidas — e pode ser ocultada do ranking público.

A câmera exige contexto seguro: funciona em `localhost` e em **HTTPS**. Em HTTP
o navegador bloqueia o acesso, e a tela oferece o envio de arquivo.

Toda imagem é reprocessada no servidor: decodificada de verdade (extensão e
`Content-Type` não são aceitos como prova), recortada para 400 × 400, convertida
em WebP e gravada **sem metadados EXIF**.

---

## Implantação no Easypanel

Crie três serviços no mesmo projeto.

**1. PostgreSQL** — use o template de banco do Easypanel. Anote host, porta,
usuário, senha e nome do banco.

**2. API** — serviço do tipo App, a partir deste repositório:

- Build: Dockerfile em `backend/`
- Porta interna: `8000`
- Volume persistente montado em `/app/storage` (fotos e imagens dos desafios)
- Health check: `/api/health`
- Variáveis de ambiente:

```
DATABASE_URL=postgresql+psycopg://USUARIO:SENHA@HOST_DO_BANCO:5432/BANCO
SECRET_KEY=<64 caracteres hexadecimais>
BASE_RH_CHAVE=<outros 64 caracteres hexadecimais, diferentes da SECRET_KEY>
APP_ENV=production
TIMEZONE=America/Sao_Paulo
CORS_ORIGINS=https://jornada.seudominio.com.br
COOKIE_SECURE=true
COOKIE_SAMESITE=lax
STORAGE_DIR=/app/storage
```

**3. Web** — serviço do tipo App, a partir deste repositório:

- Build: Dockerfile em `frontend/`
- Porta interna: `80`
- Build arg: `VITE_API_URL=https://api.jornada.seudominio.com.br`

Depois do primeiro deploy, crie o administrador pelo terminal do serviço da API:

```bash
python -m app.cli criar-admin
```

### Pontos de atenção

- `COOKIE_SECURE=true` exige **HTTPS**. Sem TLS, o cookie de sessão não é enviado
  e o login não se mantém.
- `VITE_API_URL` é embutida no bundle em tempo de build. Mudar o domínio da API
  exige **rebuild** do serviço web.
- Se API e web ficarem em domínios diferentes, `CORS_ORIGINS` precisa listar o
  domínio do web exatamente como ele aparece no navegador.
- O volume de `/app/storage` precisa ser persistente. Sem ele, as imagens somem
  a cada deploy.
- `VITE_API_URL` também entra na **Content-Security-Policy** do site, no build.
  Se a API não constar ali, o navegador bloqueia as chamadas em silêncio — por
  isso o build falha se a substituição não acontecer.
- O PostgreSQL **não** é publicado no host pelo Compose. Para inspecioná-lo:

```bash
docker compose exec db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"
```

- Com `APP_ENV=production`, a API recusa subir se a configuração estiver
  insegura. Veja a tabela na seção **Segurança**.

---

## Estrutura do projeto

```
backend/
  app/
    api/v1/        rotas HTTP
    core/          configuração, segurança, tempo e erros
    db/            engine, sessão e tipos portáveis
    models/        mapeamento ORM (31 tabelas)
    schemas/       contratos de entrada e saída (Pydantic)
    services/      regras de negócio (jogos/: motores das estações-jogo)
    conteudo/      conteúdo das estações da SDQ26, transcrito do pacote
    fontes/        fontes do pacote para o PNG do passaporte (com as licenças OFL)
    cli.py         comandos administrativos
  alembic/         migrações versionadas
  tests/           suíte automatizada
frontend/
  src/
    componentes/   UI reutilizável (jogos/: telas das estações-jogo)
    assets/        cenas do Perceber e carimbos do passaporte
    lib/           API, autenticação, formatação e tipos
    paginas/       telas
  nginx.conf       servidor do site em produção
  seguranca.conf   cabeçalhos e CSP, incluídos em cada rota
docker-compose.yml
.env.example
ARQUITETURA.md     decisões técnicas e modelo de dados
```

---

## Segurança

- Senhas com **Argon2id**; o hash é renovado automaticamente quando os
  parâmetros mudam.
- Token de acesso JWT curto, mantido **apenas em memória** no navegador.
- Refresh token em cookie `httpOnly`, com **rotação**: reapresentar um token já
  usado revoga todas as sessões do usuário.
- Bloqueio progressivo após tentativas de login incorretas.
- Toda autorização é verificada no servidor; o perfil é lido do banco a cada
  requisição, então um rebaixamento tem efeito imediato.
- Mensagem de erro de login idêntica para matrícula inexistente e senha errada.
- Trilha de auditoria para ações administrativas.
- Segredos somente em variáveis de ambiente. O `.env` não é versionado.
- Gabarito nunca é enviado ao navegador antes da resposta; o participante e o
  gestor recebem serializações diferentes da mesma questão.
- Estações-jogo pontuadas no servidor: o navegador manda só a jogada. Gabarito,
  relógio e pontos ficam no servidor, e cada partida guarda a trilha das
  jogadas. Os códigos das cartas do Contra o Relógio são sorteados por partida
  — não revelam qual é armadilha.
- Primeiro acesso conferido com a base do RH: data de nascimento e CPF nunca
  são gravados — só um código de conferência com chave própria
  (`BASE_RH_CHAVE`) —, com limite de tentativas por matrícula e por aparelho.
- Imagens privadas por **URL assinada** com expiração, e nenhum caminho sai da
  pasta de armazenamento.
- Respostas da API trazem `X-Content-Type-Options`, `X-Frame-Options: DENY`,
  `Referrer-Policy`, `Permissions-Policy` e `Cache-Control: no-store`; em
  produção, também `Strict-Transport-Security`.
- O site traz **Content-Security-Policy** com a origem da API embutida no
  build, além dos mesmos cabeçalhos, aplicados em todas as rotas.

### A aplicação recusa subir insegura

Com `APP_ENV=production`, a API **não inicia** se encontrar qualquer um destes
itens, e a mensagem diz exatamente qual:

| Item | Por que é bloqueante |
|---|---|
| `SECRET_KEY` de exemplo, ou com menos de 32 caracteres | Permite forjar o token de qualquer pessoa |
| `BASE_RH_CHAVE` vazia ou com menos de 32 caracteres | O primeiro acesso não funciona sem ela, e uma chave fraca enfraquece o código de conferência da data de nascimento e do CPF |
| `COOKIE_SECURE=false` | O refresh token viajaria em claro |
| `COOKIE_SAMESITE=none` sem `COOKIE_SECURE` | O navegador recusaria o cookie |
| `CORS_ORIGINS` vazio ou com `*` | Com credenciais, abriria a API para qualquer site |
| `DATABASE_URL` apontando para SQLite | Risco de perda de dados com vários workers |

Falhar na inicialização é proposital: cada um desses itens é silencioso em
funcionamento e só apareceria depois do dano.

---

## Licença e uso

Projeto interno da Mallory para a Semana da Qualidade 2026.
